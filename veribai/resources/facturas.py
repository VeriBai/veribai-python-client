"""The invoice read surface: ``GET /v1/facturas*`` on the Invoicing API."""

from __future__ import annotations

import base64
import binascii
import os
import time
from typing import Any, Dict, Iterator, Optional, Union
from urllib.parse import quote

from ..errors import VerdictTimeout, VeriBaiError
from ..models import Verdicto
from ..pagination import Pagina, construir_pagina, iterar_paginas
from ..serialization import fecha as _fecha
from ..serialization import limpiar
from ._base import Recurso

_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


class FacturasRecurso(Recurso):
    """Read registered invoices, their status, their QR and their fiscal XML.

    Every read is emisor-scoped: ``nif_emisor`` is required, and a NIF that is
    not yours answers ``403`` with a body byte-identical to the one you would get
    for a NIF that does not exist. That sameness is deliberate anti-enumeration,
    do not try to tell the cases apart.
    """

    def listar(
        self,
        nif_emisor: str,
        *,
        fecha_inicio: Optional[str] = None,
        fecha_fin: Optional[str] = None,
        estado: Optional[str] = None,
        sistema_fiscal: Optional[str] = None,
        limite: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> Pagina:
        """One page of registered invoices (``GET /v1/facturas``).

        ``fecha_inicio``/``fecha_fin`` are inclusive bounds on ``fechaRegistro``, the
        moment VeriBai received the invoice, not its issue date. Send **UTC instants**
        with a ``Z``: ``2026-06-19T00:00:00Z`` to ``2026-06-19T23:59:59Z`` is that
        whole day.

        A value above the maximum ``limite`` is capped rather than refused; a
        non-integer or non-positive one is a 400. With ``estado`` or
        ``sistema_fiscal`` a page can be short, **even empty**, and still have a next
        one: only a ``None`` ``proxima_pagina`` is the end.

        A row carries ``documentoDisponible: true`` only for an invoice VeriBai
        issued (from the dashboard, or with ``POST /v1/documentos/emitir``) whose PDF
        is stored; otherwise the key is absent, never ``false``. The PDF is at
        ``GET /v1/documentos/{idFactura}``.
        """
        params = limpiar(
            {
                "nifEmisor": nif_emisor,
                "fechaInicio": fecha_inicio,
                "fechaFin": fecha_fin,
                "estado": estado,
                "sistemaFiscal": sistema_fiscal,
                "limite": limite,
                "cursor": cursor,
            }
        )
        return construir_pagina(self._get("/v1/facturas", params=params).datos, "facturas")

    def iterar(
        self,
        nif_emisor: str,
        *,
        max_paginas: Optional[int] = None,
        **filtros: Any,
    ) -> Iterator[Dict[str, Any]]:
        """Walk every page of :meth:`listar`, yielding invoices.

        Remember the monthly quota is per API key: one page is one call.
        """
        return iterar_paginas(
            lambda cursor: self.listar(nif_emisor, cursor=cursor, **filtros),
            max_paginas=max_paginas,
        )

    def obtener(self, id_factura: str, *, nif_emisor: str) -> Dict[str, Any]:
        """One invoice with all its submission records (``GET /v1/facturas/{id}``).

        For TicketBAI, ``idTbai`` is the identifier of the record **in force**, the
        accepted one that ``idRegistroActual`` names. In Araba and Bizkaia an accepted
        subsanación brings a new one; in Gipuzkoa the original stays. A rejected
        record never changes it, and each alta/subsanación record keeps its own
        ``idTbai``. Cancellation records carry none, and VeriFactu invoices
        have none at all: the key is absent, never ``None``, so read it with
        ``.get``. ``idRegistroTbai`` is the hacienda's receipt reference, not the
        identifier.

        ``factura.documentoDisponible`` is ``true`` only for an invoice VeriBai issued
        and whose PDF is stored; invoices sent with ``crear`` omit the key. Its
        absence means no document, not an error.
        """
        return dict(
            self._get(
                f"/v1/facturas/{quote(str(id_factura), safe='')}",
                params={"nifEmisor": nif_emisor},
            ).datos
        )

    def buscar(
        self,
        *,
        nif_emisor: str,
        numero: str,
        fecha_expedicion: Any,
        serie: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Find an invoice from its identity when you no longer hold ``idFactura``.

        Losing ``idFactura`` otherwise locks you out of ``/qr``, ``/xml``,
        ``/estado`` and the records. This is the way back in, and it returns the
        same envelope as :meth:`obtener`.

        Send ``serie`` and ``numero`` separately, never pre-joined: responses
        report ``numSerieFactura`` as their concatenation, so ``serie="A", numero="12"``
        and ``serie="A1", numero="2"`` both read as ``A12`` there while addressing
        different invoices.
        """
        params = limpiar(
            {
                "nifEmisor": nif_emisor,
                "numero": numero,
                "fechaExpedicion": _fecha(fecha_expedicion, campo="fecha_expedicion"),
                "serie": serie,
            }
        )
        return dict(self._get("/v1/facturas/buscar", params=params).datos)

    def estado(self, id_factura: str, *, nif_emisor: str) -> Dict[str, Any]:
        """Current status (``GET /v1/facturas/{id}/estado``), the polling endpoint."""
        return dict(
            self._get(
                f"/v1/facturas/{quote(str(id_factura), safe='')}/estado",
                params={"nifEmisor": nif_emisor},
            ).datos
        )

    def verdicto(self, id_factura: str, *, nif_emisor: str) -> Verdicto:
        """The status, read as an outcome rather than a bag of fields."""
        return Verdicto.desde(self.estado(id_factura, nif_emisor=nif_emisor))

    def esperar_verdicto(
        self,
        id_factura: str,
        *,
        nif_emisor: str,
        timeout: float = 180.0,
        intervalo: float = 5.0,
        con_detalle: bool = False,
    ) -> Verdicto:
        """Poll until the tax authority has answered.

        A ``200`` from ``crear`` means *accepted for processing*. This waits for
        the real outcome: VeriFactu is submitted by a minute-tick pipeline, so
        allow at least a couple of minutes; TicketBAI usually answers in seconds,
        unless the foral is down, in which case the record stays in flight while
        the API re-sends it (for up to about a day) and this call times out.

        **Not for a subsanación of an invoice that is already registered.** The invoice
        keeps reading ``registrada`` while the correction is in flight, so this returns
        at once with the old verdict. Read the correction's own record instead, in
        ``registros`` of :meth:`obtener` or with ``client.registros.obtener``.

        Args:
            timeout: seconds to wait before giving up. Giving up is not a
                failure of the invoice, see :class:`~veribai.errors.VerdictTimeout`.
            intervalo: seconds between polls. Each poll is one API call against
                your monthly quota, so prefer a webhook for volume.
            con_detalle: also fetch the full invoice, so a rejection arrives with
                the authority's own code and description attached
                (``Verdicto.detalle``). Costs one extra call, and only on the
                terminal poll.

        Raises:
            VerdictTimeout: nothing had been decided yet. ``ultimo_estado``
                carries the last payload so you can resume polling later.
        """
        if intervalo <= 0:
            raise ValueError("intervalo must be positive")
        limite = time.monotonic() + timeout
        ultimo: Dict[str, Any] = {}
        while True:
            ultimo = self.estado(id_factura, nif_emisor=nif_emisor)
            verdicto = Verdicto.desde(ultimo)
            if verdicto.terminal:
                if con_detalle:
                    detalle = self.obtener(id_factura, nif_emisor=nif_emisor)
                    return Verdicto.desde(ultimo, detalle=detalle)
                return verdicto
            restante = limite - time.monotonic()
            if restante <= 0:
                raise VerdictTimeout(
                    f"no authority verdict for {id_factura} after {timeout:.0f}s. "
                    f"last seen estadoEnvio={ultimo.get('estadoEnvio')!r}. The invoice "
                    f"is accepted and still in flight; resume polling later.",
                    ultimo_estado=ultimo,
                )
            time.sleep(min(intervalo, restante))

    def qr(self, id_factura: str, *, nif_emisor: str) -> bytes:
        """The invoice QR as PNG **bytes** (``GET /v1/facturas/{id}/qr``).

        The API answers JSON, ``{"qrBase64": ..., "urlValidacion": ...}``; this
        decodes ``qrBase64`` so you get bytes you can write to disk. The image is
        rendered on demand from the invoice's stored validation URL and is
        byte-identical to the ``qrBase64`` returned when the invoice was created.

        Raises:
            VeriBaiError: ``qrBase64`` is missing or does not decode to a PNG.
        """
        respuesta = self._get(
            f"/v1/facturas/{quote(str(id_factura), safe='')}/qr",
            params={"nifEmisor": nif_emisor},
        )
        datos = respuesta.datos if isinstance(respuesta.datos, dict) else {}
        return _decodificar_png(datos.get("qrBase64"))

    def guardar_qr(
        self, id_factura: str, *, nif_emisor: str, ruta: Union[str, os.PathLike[str]]
    ) -> str:
        """Fetch the QR and write it to ``ruta``. Returns the path written."""
        datos = self.qr(id_factura, nif_emisor=nif_emisor)
        with open(ruta, "wb") as fh:
            fh.write(datos)
        return os.fspath(ruta)

    def xml(self, id_factura: str, *, nif_emisor: str) -> str:
        """The fiscal record as the tax authority received it (``GET …/xml``).

        This is the **evidence copy**, with its transport envelope removed and
        nothing else changed. For TicketBAI the signed document including its
        XAdES signature, for VeriFactu this invoice's registro lifted out of the
        SOAP batch. There is deliberately no fallback to the pre-submission
        working copy, so the answer never depends on *when* you ask.

        It is always an alta or a subsanación, the newest one accepted without errors:
        an annulled invoice still answers its alta. The document of a cancellation, or
        of any other attempt, is at ``GET /v1/registros/{idRegistro}/xml``, which has
        no method in this client yet.

        While a submission is in flight there is nothing to serve yet and the API
        answers ``404 SUBMISSION_IN_PROGRESS``, raised here as
        :class:`~veribai.errors.SubmissionInProgressError`, a distinct class
        precisely because it does not mean the invoice is missing.
        """
        respuesta = self._get(
            f"/v1/facturas/{quote(str(id_factura), safe='')}/xml",
            params={"nifEmisor": nif_emisor},
            accept="application/xml",
            binario=True,
        )
        return bytes(respuesta.datos).decode("utf-8")


def _decodificar_png(qr_base64: Any) -> bytes:
    """Decode ``qrBase64`` and check it really is a PNG."""
    if not isinstance(qr_base64, str) or not qr_base64:
        raise VeriBaiError("the QR response carries no qrBase64")
    try:
        png = base64.b64decode(qr_base64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise VeriBaiError("qrBase64 is not valid base64") from exc
    if not png.startswith(_PNG_MAGIC):
        raise VeriBaiError("qrBase64 does not decode to a PNG")
    return png


__all__ = ["FacturasRecurso"]
