"""Verifying and parsing the webhook deliveries VeriBai POSTs to your endpoint.

This is the part integrators most often get wrong, and the failure is silent:
the signature is computed over the **raw request bytes**, so deserializing the
JSON and re-serializing it (which almost every framework tempts you into)
produces a different byte string and a signature that will never match.

Delivery is **at-least-once**, and duplicates are normal rather than
exceptional: an endpoint that answers after the 10-second timeout is scored as
failed and retried. Every retry carries a byte-identical body and the same
``idEntrega``, which is deterministic and never random: a UUIDv5 of the webhook,
the invoice and the event, plus the record for a rejection, a cancellation or an
acceptance with errors. So ``idEntrega`` is a sound deduplication key, and the only
one you need.

**A delivery can be lost.** There are 3 attempts, about 60 seconds apart, and then
the event is not sent again. 20 consecutive failures suspend the webhook, and what
happens while it is suspended or inactive is not sent later either. Recover it with
:meth:`~veribai.resources.registros.RegistrosRecurso.cambios_desde`.

Events can arrive in any order, also those of one invoice: use ``timestamp`` and the
invoice's own state, not the order of arrival.

Typical use, framework-agnostic::

    entrega = veribai.webhooks.parse_entrega(
        cuerpo=request.body,          # RAW bytes, before any JSON parsing
        cabeceras=request.headers,
        secreto=os.environ["VERIBAI_WEBHOOK_SECRET"],
    )
    if ya_procesado(entrega.id_entrega):   # at-least-once: dedup is your job
        return 200
    ...
"""

from __future__ import annotations

import hmac
import json as _json
from dataclasses import dataclass
from hashlib import sha256
from typing import Any, Dict, Mapping, Optional, Tuple, Union

from .errors import WebhookSignatureError

CABECERA_FIRMA = "X-VeriBai-Signature"
CABECERA_EVENTO = "X-VeriBai-Event"
CABECERA_ENTREGA = "X-VeriBai-Delivery-Id"
CABECERA_TIMESTAMP = "X-VeriBai-Timestamp"
CABECERA_IDEMPOTENCIA = "Idempotency-Key"

PREFIJO_FIRMA = "sha256="

EVENTOS = (
    "factura.registrada",
    "factura.rechazada",
    "factura.anulada",
    "factura.aceptada_con_errores",
    "representacion.firmada",
    "representacion.en_revision",
    "representacion.rechazada",
)


@dataclass(frozen=True)
class MotivoRechazo:
    """The tax authority's own verdict on a rejected record, not VeriBai's.

    Act on ``codigo``: fix the data and resubmit through ``subsanar``. VeriBai
    never auto-retries a rejected record, because the correction is a fiscal
    decision.
    """

    codigo: str
    descripcion: str
    motivos_adicionales: Tuple[MotivoRechazo, ...] = ()

    @classmethod
    def desde(cls, datos: Mapping[str, Any]) -> MotivoRechazo:
        adicionales = datos.get("motivosAdicionales") or []
        return cls(
            codigo=str(datos.get("codigo", "")),
            descripcion=str(datos.get("descripcion", "")),
            motivos_adicionales=tuple(
                cls(codigo=str(m.get("codigo", "")), descripcion=str(m.get("descripcion", "")))
                for m in adicionales
                if isinstance(m, Mapping)
            ),
        )


@dataclass(frozen=True)
class MotivoErrores:
    """The AEAT's own code and text for a record it accepted with errors.

    Both are empty strings when the AEAT sent none.
    """

    codigo: str
    descripcion: str

    @classmethod
    def desde(cls, datos: Mapping[str, Any]) -> MotivoErrores:
        return cls(
            codigo=str(datos.get("codigo", "")),
            descripcion=str(datos.get("descripcion", "")),
        )


@dataclass(frozen=True)
class Entrega:
    """One verified webhook delivery.

    Branch on :attr:`evento` (or the properties below), and treat an event you did
    not subscribe to as something to ignore rather than reject: a webhook receives
    the events in its ``eventos`` subscription, one with no stored subscription
    receives all of them, and a subscription can change without your handler being
    redeployed. Answering 4xx to an unexpected event only earns a retry, and 20
    consecutive failures suspend the webhook.

    Two families share this envelope. The ``factura.*`` events carry an invoice;
    the ``representacion.*`` events carry a client's representation document and
    nothing about invoices, so :attr:`id_factura` and :attr:`nif_emisor` are
    ``None`` on them and the client is in :attr:`nif`.
    """

    evento: str
    id_entrega: str
    timestamp: str
    datos: Dict[str, Any]
    cuerpo: bytes

    @property
    def clave_dedup(self) -> str:
        """The key to deduplicate on. Identical across every retry of this delivery."""
        return self.id_entrega

    @property
    def nif_emisor(self) -> Optional[str]:
        valor = self.datos.get("nifEmisor")
        return str(valor) if valor is not None else None

    @property
    def id_factura(self) -> Optional[str]:
        valor = self.datos.get("idFactura")
        return str(valor) if valor is not None else None

    @property
    def sistema_fiscal(self) -> Optional[str]:
        valor = self.datos.get("sistemaFiscal")
        return str(valor) if valor is not None else None

    @property
    def registrada(self) -> bool:
        """The authority accepted the invoice **for the first time**.

        Sent once per invoice. When a subsanación of an invoice that is already
        registered is accepted, no event is sent: read its verdict with
        :meth:`~veribai.resources.facturas.FacturasRecurso.obtener`.
        """
        return self.evento == "factura.registrada"

    @property
    def rechazada(self) -> bool:
        """The authority REJECTED the record terminally: it is **not** filed.

        Read ``datos["tipoRegistro"]`` before you mark the invoice as rejected. With
        ``"anulacion"`` it is a **cancellation** that was rejected, and the invoice is
        still registered. ``tipoFactura``, ``importeTotal`` and ``cuotaTotal`` are
        then empty strings, as they are on :attr:`anulada`.

        Invoices only: a refused signing is :attr:`representacion_rechazada`.

        The filing obligation is the taxpayer's, which is why this event cannot
        be excluded from a webhook subscription.
        """
        return self.evento == "factura.rechazada"

    @property
    def anulada(self) -> bool:
        """A cancellation was accepted."""
        return self.evento == "factura.anulada"

    @property
    def aceptada_con_errores(self) -> bool:
        """The AEAT accepted the record WITH ERRORS: it is filed, and must be corrected.

        VeriFactu only; TicketBAI never sends it. This is not a rejection, so
        :attr:`rechazada` is ``False`` and no ``factura.registrada`` is sent for
        this record. Read :attr:`motivo_errores`, fix the data and send it through
        ``subsanar``: ``factura.registrada`` follows when the correction is
        accepted, or this event again if it is accepted with errors too.
        """
        return self.evento == "factura.aceptada_con_errores"

    @property
    def nif(self) -> Optional[str]:
        """The client's NIF, on the ``representacion.*`` events."""
        valor = self.datos.get("nif")
        return str(valor) if valor is not None else None

    @property
    def estado_representacion(self) -> Optional[str]:
        """The document's state after the change, on the ``representacion.*`` events."""
        valor = self.datos.get("estadoRepresentacion")
        return str(valor) if valor is not None else None

    @property
    def representacion_firmada(self) -> bool:
        """The client's representation document is ``firmado``: the LIVE gate is open.

        ``datos["via"]`` says how: ``certificado``, or ``identidad`` for a
        signing with an ID document and a selfie.
        """
        return self.evento == "representacion.firmada"

    @property
    def representacion_en_revision(self) -> bool:
        """Signed, but a person at VeriBai must confirm it; another event follows."""
        return self.evento == "representacion.en_revision"

    @property
    def representacion_rechazada(self) -> bool:
        """The signing did not stand. :attr:`estado_representacion` says which case.

        ``rechazado``: VeriBai's reviewer rejected the document, and
        ``datos["motivo"]`` is the reviewer's own words. ``pendiente``: an identity
        signing was refused or expired, ``datos["motivo"]`` is a short code and a
        new session can be started.
        """
        return self.evento == "representacion.rechazada"

    @property
    def motivo_rechazo(self) -> Optional[MotivoRechazo]:
        """Why the authority rejected it, present on ``factura.rechazada`` only."""
        crudo = self.datos.get("motivoRechazo")
        if isinstance(crudo, Mapping):
            return MotivoRechazo.desde(crudo)
        return None

    @property
    def motivo_errores(self) -> Optional[MotivoErrores]:
        """What the AEAT objected to, present on ``factura.aceptada_con_errores`` only."""
        crudo = self.datos.get("motivoErrores")
        if isinstance(crudo, Mapping):
            return MotivoErrores.desde(crudo)
        return None


def _a_bytes(cuerpo: Union[bytes, bytearray, str]) -> bytes:
    if isinstance(cuerpo, (bytes, bytearray)):
        return bytes(cuerpo)
    if isinstance(cuerpo, str):
        # Accepted as a convenience, but only the bytes your framework received
        # are guaranteed to verify: a JSON round-trip changes them.
        return cuerpo.encode("utf-8")
    raise WebhookSignatureError(
        f"the body must be the raw bytes of the request, got {type(cuerpo).__name__}"
    )


def firma_esperada(secreto: str, cuerpo: Union[bytes, str]) -> str:
    """Compute the signature VeriBai would send for this body.

    Exposed mainly so tests can build a valid delivery without hand-rolling HMAC.
    """
    digest = hmac.new(secreto.encode("utf-8"), _a_bytes(cuerpo), sha256).hexdigest()
    return f"{PREFIJO_FIRMA}{digest}"


def verificar_firma(secreto: str, cuerpo: Union[bytes, str], firma: Optional[str]) -> None:
    """Verify ``X-VeriBai-Signature`` over the raw body.

    Raises:
        WebhookSignatureError: if the header is absent, malformed, or does not
            match. Comparison is constant-time.
    """
    if not secreto:
        raise WebhookSignatureError("a webhook secret is required to verify a delivery")
    if not firma:
        raise WebhookSignatureError(f"missing {CABECERA_FIRMA} header")
    if not firma.startswith(PREFIJO_FIRMA):
        raise WebhookSignatureError(
            f"malformed signature {firma!r}: expected '{PREFIJO_FIRMA}<64 hex chars>'"
        )
    if not hmac.compare_digest(firma_esperada(secreto, cuerpo), firma):
        raise WebhookSignatureError(
            "signature mismatch: either the secret is wrong, or the body was "
            "re-serialized before verification (the HMAC covers the RAW bytes, so a "
            "json.loads/json.dumps round-trip invalidates it)"
        )


def _buscar(cabeceras: Mapping[str, Any], nombre: str) -> Optional[str]:
    """Case-insensitive header lookup that works with plain dicts too."""
    obtener = getattr(cabeceras, "get", None)
    if obtener is not None:
        valor = obtener(nombre)
        if valor is not None:
            return str(valor)
    objetivo = nombre.lower()
    for clave, valor in cabeceras.items():
        if str(clave).lower() == objetivo:
            return str(valor)
    return None


def parse_entrega(
    cuerpo: Union[bytes, str],
    cabeceras: Mapping[str, Any],
    *,
    secreto: str,
) -> Entrega:
    """Verify a delivery and return it parsed.

    Args:
        cuerpo: the **raw** request body. Pass the bytes your framework received,
            not a re-serialized dict.
        cabeceras: the request headers (any case-insensitive or plain mapping).
        secreto: the ``secreto`` you set on the webhook.

    Raises:
        WebhookSignatureError: verification failed, or the body is not the JSON
            object VeriBai sends. Nothing is parsed before the signature is
            checked.
    """
    crudo = _a_bytes(cuerpo)
    verificar_firma(secreto, crudo, _buscar(cabeceras, CABECERA_FIRMA))

    try:
        datos = _json.loads(crudo.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise WebhookSignatureError(f"delivery body is not valid JSON: {exc}") from exc
    if not isinstance(datos, dict):
        raise WebhookSignatureError("delivery body is not a JSON object")

    return Entrega(
        evento=str(datos.get("evento", "")),
        id_entrega=str(datos.get("idEntrega", "")),
        timestamp=str(datos.get("timestamp", "")),
        datos=dict(datos.get("datos") or {}),
        cuerpo=crudo,
    )


__all__ = [
    "CABECERA_ENTREGA",
    "CABECERA_EVENTO",
    "CABECERA_FIRMA",
    "CABECERA_IDEMPOTENCIA",
    "CABECERA_TIMESTAMP",
    "EVENTOS",
    "Entrega",
    "MotivoErrores",
    "MotivoRechazo",
    "firma_esperada",
    "parse_entrega",
    "verificar_firma",
]
