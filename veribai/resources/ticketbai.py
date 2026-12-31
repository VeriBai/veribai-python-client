"""TicketBAI submission: ``POST/PUT /v1/ticketbai/*`` on the Invoicing API."""

from __future__ import annotations

from typing import Any, Dict, Mapping

from ..serialization import preparar
from ._base import Recurso

PROVINCIAS = ("araba", "bizkaia", "gipuzkoa")


class TicketbaiRecurso(Recurso):
    """Alta, subsanación and anulación of TicketBAI records.

    TicketBAI differs from VeriFactu in a way that matters to a caller:
    **it signs at ingress**. By the time ``crear`` returns, the invoice has been
    signed with the taxpayer's certificate, the hash chain has permanently
    advanced, and the response already carries the official ``idTbai`` and its
    QR. Only the submission to the foral hacienda is asynchronous.

    Two consequences. First, the payload is flatter than VeriFactu's: ``serie``,
    ``numero``, ``fechaExpedicion``, ``tipoFactura`` and ``importeTotal`` sit at
    the top level, with no ``cabecera``/``totales`` nesting. Flatter, not flat:
    :meth:`crear` still requires a nested ``emisor`` object (``nif`` and
    ``nombre``) and a ``desglose`` list, whose lines are ``baseImponible`` /
    ``tipoImpositivo`` / ``cuota``, not VeriFactu's ``detalleDesglose`` /
    ``cuotaRepercutida``. Only :meth:`anular` is genuinely flat, with
    ``nifEmisor`` at the top level. Second, ``provincia`` is
    mandatory and must match the emisor's registered hacienda, or the call is a
    ``400 PROVINCE_MISMATCH``.
    """

    def crear(self, factura: Mapping[str, Any]) -> Dict[str, Any]:
        """Sign and register an invoice (``POST /v1/ticketbai/crear``).

        Returns ``estado: en_cola`` with ``idTbai``, ``urlValidacion`` and
        ``qrBase64`` already populated, and those are final and stable across
        retries, because a duplicate is replayed rather than re-signed.

        Every duplicate replay carries ``yaExistente: true`` and the stored identity:
        nothing was signed again. The replay of a **registered** invoice also brings
        ``urlValidacion`` and ``qrBase64``; the replay of one still in flight, or
        rejected, has no ``qrBase64``. Read these keys with ``.get``. A new invoice has
        no ``yaExistente``.

        Note ``lineas`` is **required for Araba and Gipuzkoa**, whose haciendas
        reject altas without detail lines, and optional for Bizkaia; we recommend
        always sending it. In those two provinces a missing, ``None``, empty or
        non-list ``lineas`` is a ``400 VALIDATION_ERROR``, here and in
        :meth:`subsanar`, and nothing is signed. When you do send it, every
        line needs ``descripcion``, ``importeUnitario`` and ``importeTotal`` in
        every province; ``cantidad`` (default ``"1"``) and ``descuento`` are
        optional. All four amounts take up to 12 integer digits and 8 decimals,
        and ``Decimal`` values keep that precision on the way out. Read them as:

        * ``importeUnitario``: list price **without** VAT;
        * ``descuento``: discount **in euros** for the whole line, not a
          percentage, and never negative;
        * ``importeTotal``: line total **with** VAT (and recargo), after the
          discount.

        For R1–R5, ``rectificativa.importes`` (``baseRectificada``,
        ``cuotaRectificada``, optional ``cuotaRecargoRectificada``) is required
        with ``tipo: "S"`` and must be absent with ``tipo: "I"``.
        ``facturasRectificadas`` (and F3's ``facturasSustituidas``) holds at most
        100 references, each ``serie``/``numero`` at most 20 characters. Longer
        values are a ``400``, never truncated.

        This client checks none of that; the API answers with a field-named
        ``400`` before signing, so nothing is chained on a bad payload.
        """
        return dict(
            self._post("/v1/ticketbai/crear", json=preparar(factura), idempotente=True).datos
        )

    def subsanar(self, factura: Mapping[str, Any]) -> Dict[str, Any]:
        """Correct a **rejected** invoice (``PUT /v1/ticketbai/subsanar``).

        Same flat body as :meth:`crear`, with ``subsanacion: True``.

        Only a rejected invoice can be corrected this way. One that is already
        registered is ``409 ALREADY_REGISTERED_USE_RECTIFICATIVA``: issue a
        rectificativa or cancel it. One whose alta has no answer yet is
        ``409 SUBMISSION_IN_PROGRESS``
        (:class:`~veribai.errors.SubmissionInProgressConflictError`): wait for the
        verdict. Nothing is signed in either case.

        Gipuzkoa is the special case, and the difference is visible in the
        response. Where the hacienda rejected the record for its **content**, the
        correction goes through their ZUZENDU service as an unsigned file
        referencing the original, so the reply carries ``viaZuzendu: true`` and
        keeps the **original** ``idTbai``, validation URL and QR. That is
        deliberate: the customer already has that QR on their invoice, and
        re-signing would invalidate a document already in their hands.

        Where the rejection was about the certificate instead (``001``/``007``),
        the correct action is to resend unmodified, and the API says so with
        ``409 RESEND_UNMODIFIED_REQUIRED`` rather than guessing. A foral that was
        merely unavailable (``006``) never rejects the record: the API re-sends
        it by itself, and the record shows that history (see
        :meth:`~veribai.resources.registros.RegistrosRecurso.listar`).
        """
        return dict(
            self._put("/v1/ticketbai/subsanar", json=preparar(factura), idempotente=True).datos
        )

    def anular(self, anulacion: Mapping[str, Any]) -> Dict[str, Any]:
        """Cancel an invoice (``POST /v1/ticketbai/anular``).

        Flat body: ``nifEmisor``, ``serie``/``numero``/``fechaExpedicion`` and
        ``provincia`` at the top level. Signed at ingress like an alta, but **not
        chained**: a cancellation is not a link of the hash chain.

        The invoice must be registered. ``404 INVOICE_NOT_FOUND`` is also the answer
        while its alta is still in flight, or when the hacienda rejected it.

        An already-registered or in-flight cancellation replays with ``200`` and
        ``yaAnulada: true``, the same rule as VeriFactu.

        The response carries ``idRegistro``, the id of the anulación's record:
        pass it to ``client.registros.obtener(id_registro, nif_emisor=...,
        id_factura=...)`` to read the foral verdict. On a replay it is the
        existing anulación's. ``idAnulacion`` is deprecated: it holds the same
        value, so read ``idRegistro``.

        An invoice with rectificativas cannot be cancelled until they are:
        ``409 INVOICE_HAS_RECTIFICATIVAS`` (a :class:`~veribai.errors.ConflictError`),
        with ``idFactura``, ``numSerieFactura``, ``serie``, ``numero``,
        ``fechaExpedicion`` and ``rectificativas`` in ``details``.
        """
        return dict(
            self._post("/v1/ticketbai/anular", json=preparar(anulacion), idempotente=True).datos
        )


__all__ = ["PROVINCIAS", "TicketbaiRecurso"]
