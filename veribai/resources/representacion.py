"""Representation mandate: ``/v1/clientes/{nif}/representacion/*``.

The document by which a secondary client authorises you to file on its behalf.
On **LIVE** it is a gate, not paperwork: until ``estadoRepresentacion`` reads
``firmado``, altas for that emisor answer ``403 REPRESENTATION_PENDING``.
"""

from __future__ import annotations

import base64
from typing import Any, Dict, Optional, Union
from urllib.parse import quote

from ..serialization import limpiar
from ._base import Recurso


class RepresentacionRecurso(Recurso):
    """Generate, sign and check the representation document for one client."""

    def generar(self, nif: str) -> Dict[str, Any]:
        """Produce the unsigned PDF and a signed download URL.

        The document type follows the client's ``hacienda``. If the client row is
        missing data the form needs, the ``400`` names the gaps in
        ``camposFaltantes`` using public field paths (``direccion.calle``), so it
        tells you what to fix rather than that something is wrong.
        """
        return dict(self._get(f"/v1/clientes/{_nif(nif)}/representacion/generar").datos)

    def firmar(
        self,
        nif: str,
        *,
        pdf: Union[bytes, str],
        certificado: Union[bytes, str],
        password: str,
    ) -> Dict[str, Any]:
        """Cloud-sign the document with a PKCS#12 certificate.

        Args:
            pdf: the unsigned PDF, as bytes or base64 text.
            certificado: the signer's ``.p12``, as bytes or base64 text.
            password: the ``.p12`` password.

        The certificate and its password travel to VeriBai over TLS to be used
        for this one signature. If that is not acceptable to the client (and for
        many it will not be) sign the PDF on their own machine and upload the
        result with :meth:`verificar` instead; the two paths end in the same
        stored mandate.
        """
        cuerpo = {
            "pdf": _b64(pdf),
            "certificado": _b64(certificado),
            "password": password,
        }
        return dict(
            self._post(f"/v1/clientes/{_nif(nif)}/representacion/firmar", json=cuerpo).datos
        )

    def verificar(self, nif: str, *, pdf_firmado: Union[bytes, str]) -> Dict[str, Any]:
        """Upload a document signed elsewhere, for verification and storage."""
        return dict(
            self._post(
                f"/v1/clientes/{_nif(nif)}/representacion/verificar",
                json={"pdfFirmado": _b64(pdf_firmado)},
            ).datos
        )

    def firmar_identidad(
        self,
        nif: str,
        *,
        canal: Optional[str] = None,
        url_retorno: Optional[str] = None,
        acepta_cobro_si_falla: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """Start a «Firma online»: signing with an ID document and a selfie.

        For **autónomos without a digital certificate**. Nothing is signed in this
        call: it answers a ``url`` to send to the signer, who opens it on a phone
        (photo of the ID, selfie, a code, the signature). The unsigned document is
        rendered if missing, so :meth:`generar` is not needed first. Read the
        outcome from :meth:`estado` (``sesionIdentidad``) or from the
        ``representacion.*`` webhook events.

        Args:
            canal: how the signer receives the code of the signature. Always
                their phone: ``"sms"`` is the only value and the API's default,
                so it can be left out. Any other value answers
                ``400 VALIDATION_ERROR`` and opens nothing.
            url_retorno: an ``https`` URL of yours where the signer lands afterwards.
            acepta_cobro_si_falla: must be ``True`` once the client has had 2
                refused sessions, because from then on a session is charged even
                if it is refused. Without it the API opens nothing and answers
                ``409 PAID_ATTEMPT_NOT_ACCEPTED``. Ignored before that point.

        Three things set this apart from the other representation calls:

        * **It costs money**, where signing with a certificate is free. A session
          that ends ``completada`` is charged on the account's monthly invoice.
        * **LIVE only**, because it is charged: an account has a card on file
          only once its LIVE environment is active, so there is no sandbox
          version. A TEST key, or an account not yet in production, answers
          ``409 PRODUCTION_REQUIRED``. The signed document then counts for the
          client on both environments.
          ``cobro`` in the answer says the price and whether a refused session
          would be charged too (``seCobraSiFalla``), before anybody is verified.
        * **``url`` is a bearer link**: whoever holds it can sign as the client.
          Send it to the signer and keep it out of logs.

        One link per client: while a session is open, calling again opens nothing
        and answers that same session with ``yaExistente: true`` (``canal`` and
        ``url_retorno`` are then ignored). That is also what makes the call safe
        to retry after a network error, so the client does. To get a new link
        before ``caducaEn``, end the open session with :meth:`cancelar_firma`.

        The account has to be enabled for it (``403 IDENTITY_SIGNING_NOT_ENABLED``
        otherwise) and the client must be an autónomo
        (``400 IDENTITY_SIGNING_ONLY_AUTONOMOS``). After 2 refused sessions on the
        same day no new one opens until the next
        (``409 IDENTITY_SIGNING_DAILY_LIMIT``, with ``nuevaSesionDesde`` in
        ``exc.payload``). While the account owes a payment no new session opens
        (``409 PAYMENT_PENDING``); an open one is still answered with its link.
        Branch on ``exc.code``.
        """
        cuerpo = limpiar(
            {
                "canal": canal,
                "urlRetorno": url_retorno,
                "aceptaCobroSiFalla": acepta_cobro_si_falla,
            }
        )
        return dict(
            self._post(
                f"/v1/clientes/{_nif(nif)}/representacion/firmar-identidad",
                json=cuerpo,
                idempotente=True,
            ).datos
        )

    def estado(self, nif: str) -> Dict[str, Any]:
        """Current mandate status.

        ``firmaEnCurso`` is true while a generated document is waiting for its
        ``verificar``: a document is out in the world, unreturned.

        ``sesionIdentidad`` is present once a :meth:`firmar_identidad` was started
        for the client. Its ``estado`` is ``abierta``, ``completada``,
        ``rechazada`` or ``caducada``, with a ``motivo`` code when there is
        something to explain. Polling this while a session is ``abierta`` also
        makes VeriBai look at it, so the result shows up here without a webhook.
        """
        return dict(self._get(f"/v1/clientes/{_nif(nif)}/representacion/estado").datos)

    def cancelar_firma(self, nif: str) -> Dict[str, Any]:
        """Abandon an in-flight signing, so a fresh document can be generated.

        Also ends an open :meth:`firmar_identidad` session: its link stops working
        at once, nothing is charged and no webhook event follows.
        """
        return dict(self._delete(f"/v1/clientes/{_nif(nif)}/representacion/firma-en-curso").datos)


def _b64(valor: Union[bytes, str]) -> str:
    """Accept raw bytes or text that is already base64."""
    if isinstance(valor, (bytes, bytearray)):
        return base64.b64encode(bytes(valor)).decode("ascii")
    return valor


def _nif(nif: str) -> str:
    return quote(str(nif), safe="")


__all__ = ["RepresentacionRecurso"]
