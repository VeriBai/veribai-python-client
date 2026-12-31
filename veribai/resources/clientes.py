"""Secondary clients: ``/v1/clientes*`` on the Management API."""

from __future__ import annotations

from typing import Any, Dict, Iterator, Mapping, Optional
from urllib.parse import quote

from ..pagination import construir_pagina, iterar_paginas
from ..serialization import limpiar, preparar
from ._base import Recurso


class ClientesRecurso(Recurso):
    """The businesses you issue invoices for.

    Two fields are worth reading twice before you create one, because neither is
    recoverable through the API: ``hacienda`` is **immutable**, and a self-emisor
    (a client whose NIF is your own) cannot be deactivated, in TEST or in LIVE. No
    route of the API deletes a client. Pick the tax authority deliberately.
    """

    def listar(
        self,
        *,
        incluir_eliminados: bool = False,
        limite: Optional[int] = None,
        cursor: Optional[str] = None,
    ) -> Dict[str, Any]:
        """**One page** of your secondary clients, plus the plan's seat figures.

        The API returns 20 clients unless you ask for more with ``limite`` (up to
        100; a larger value is cut to 100). When there are more, the answer carries
        ``proximaPagina``: pass it back as ``cursor``. The key is absent on the last
        page, so read it with ``.get``. ``total`` counts the rows of this page. Use
        :meth:`iterar` to read them all.

        ``clientesUsados`` counts **active** clients, not rows: deactivating or
        soft-deleting one decrements it. So an account with inactive rows reports
        fewer used seats than the list has entries, and that is correct.

        The three seat fields are all-or-nothing and **absent** (never ``0``)
        when the org has no cap or the figure could not be read. Treat a missing
        ``limitePlan`` as "no cap known", because ``0`` means "you are at your cap"
        and would hide a create button from an account that has none.
        """
        params = limpiar(
            {
                "incluirEliminados": _bool(incluir_eliminados),
                "limite": limite,
                "cursor": cursor,
            }
        )
        return dict(self._get("/v1/clientes", params=params).datos)

    def iterar(
        self,
        *,
        incluir_eliminados: bool = False,
        limite: Optional[int] = None,
        max_paginas: Optional[int] = None,
    ) -> Iterator[Dict[str, Any]]:
        """Walk every page of :meth:`listar`, yielding clients.

        One page is one call against the monthly quota, so ``limite=100`` costs the
        fewest calls.
        """
        return iterar_paginas(
            lambda cursor: construir_pagina(
                self.listar(incluir_eliminados=incluir_eliminados, limite=limite, cursor=cursor),
                "clientes",
            ),
            max_paginas=max_paginas,
        )

    def asientos(self) -> Dict[str, Optional[int]]:
        """Just the seat figures, as ``{limite, usados, disponibles}``.

        Each is ``None`` when the API omitted it. Never derive the cap from the
        plan tier: it is overridable per organisation.
        """
        datos = self.listar()
        return {
            "limite": datos.get("limitePlan"),
            "usados": datos.get("clientesUsados"),
            "disponibles": datos.get("clientesDisponibles"),
        }

    def crear(self, cliente: Mapping[str, Any]) -> Dict[str, Any]:
        """Register a secondary client (``POST /v1/clientes/crear``).

        Returns ``201`` normally. Two special cases involve your **own** NIF:
        re-creating your own existing emisor returns ``200`` with the existing row
        (an idempotent replay), and your own NIF held by another account is
        ``409 SELF_CLIENT_CONFLICT``. A third-party NIF that is taken stays an
        opaque ``400`` in both cases, and that opacity is what stops this endpoint
        being an ownership oracle, so do not read a 400 here as "already exists".

        ``representante`` is required for ``tipoUsuario="empresa"``. ``epigrafeIAE``
        is required under ``tbai-bizkaia`` for every client that files the LROE
        140: an autónomo, and an ``empresa`` whose NIF starts with ``E`` or ``J``
        (an entidad en atribución de rentas); any other ``empresa`` may not carry
        it. A TicketBAI alta for such an emisor without it is a ``400`` before
        anything is signed.

        ``direccion`` is required, and ``hacienda`` must be the one of its
        ``codigoPostal``: ``01``, ``20`` and ``48`` take the TicketBAI hacienda of
        that province, any other takes ``verifactu``. ``tipoUsuario`` must match the
        form of the NIF. Each of these is a ``400 VALIDATION_ERROR`` from the API.

        ``409`` has four codes, so branch on ``code``: ``CLIENT_LIMIT_REACHED``,
        ``SELF_CLIENT_CONFLICT``, ``PAYMENT_PENDING`` (LIVE only: the account owes a
        payment) and ``CLIENT_CREATE_CONFLICT`` (another creation was being written
        at that instant: send the same request again).

        On your **own** NIF, ``direccion`` is also the account's fiscal address
        (always in LIVE; in TEST only while the account has no LIVE emisor). If
        that copy failed, the response carries ``aviso``.
        """
        return dict(self._post("/v1/clientes/crear", json=preparar(cliente)).datos)

    def obtener(self, nif: str, *, incluir_eliminados: bool = False) -> Dict[str, Any]:
        """One client (``GET /v1/clientes/{nif}``), wrapped as ``{"cliente": …}``."""
        params = limpiar({"incluirEliminados": _bool(incluir_eliminados)})
        return dict(self._get(f"/v1/clientes/{_nif(nif)}", params=params).datos)

    def modificar(self, nif: str, cambios: Mapping[str, Any]) -> Dict[str, Any]:
        """Partial update (``PATCH /v1/clientes/{nif}``).

        ``nombre``, ``direccion``, ``representante``, ``epigrafeIAE`` and
        ``portalHabilitado`` only. ``hacienda``, ``tipoUsuario``, ``estado`` and
        ``nif`` are **ignored without an error**: the answer is a ``200`` with the
        stored values, so check them there. A body with nothing else is a ``400``.

        While a representation document is being signed, changing ``nombre``,
        ``direccion`` or ``representante`` is ``409 SIGNING_IN_PROGRESS``
        (:class:`~veribai.errors.RepresentationSigningError`), with
        ``camposBloqueados`` in ``exc.payload``.

        ``epigrafeIAE`` follows the same rule as
        :meth:`crear` (autónomos and ``E``/``J`` empresas under ``tbai-bizkaia``),
        and a ``direccion`` change on your own NIF also moves the account's
        fiscal address (``aviso`` if that copy failed).
        """
        return dict(
            self._patch(f"/v1/clientes/{_nif(nif)}", json=preparar(cambios), idempotente=True).datos
        )

    def cambiar_estado(self, nif: str, estado: str) -> Dict[str, Any]:
        """Activate or deactivate (``PATCH /v1/clientes/{nif}/estado``).

        Adjusts the org's seat counter atomically, so reactivation can be refused
        with ``409 CLIENT_LIMIT_REACHED`` if the plan is now full.

        It does **not** undelete: a soft-deleted client answers
        ``409 CLIENT_DELETED``, because only the restore path checks the 30-day
        window and clears the deletion markers. That path is in the dashboard; an
        API key has no restore route.

        The other ``409`` codes: ``SELF_CLIENT_PROTECTED`` (your own NIF cannot be
        toggled), ``PAYMENT_PENDING`` (reactivating in LIVE while the account owes a
        payment), ``CLIENT_STATUS_INVALID``, and ``STATUS_CONFLICT`` (another write
        was in the way; nothing changed, retry).

        Note ``entorno`` is present on a real state change and absent when the
        call was a no-op, so do not read it unconditionally.
        """
        if estado not in ("activo", "inactivo"):
            raise ValueError(f"estado must be 'activo' or 'inactivo', got {estado!r}")
        return dict(
            self._patch(
                f"/v1/clientes/{_nif(nif)}/estado", json={"estado": estado}, idempotente=True
            ).datos
        )

    def promover(self, nif: str) -> Dict[str, Any]:
        """Copy a TEST client to LIVE (``POST /v1/clientes/{nif}/promover``).

        Copies the fiscal identity only (``hacienda``, ``tipoUsuario``, ``nombre``,
        ``direccion``, ``representante``, ``epigrafeIAE``); a mandate signed in
        TEST is the same mandate in LIVE. Source and target are fixed, so either of
        the account's keys works and the key's environment is ignored.

        Consumes a LIVE seat like :meth:`crear`. Answers ``201`` when copied and
        ``200`` with the existing LIVE client when it is already there (no seat
        consumed), so a retry is safe. Returns ``{message, origen, entorno,
        cliente}``.

        ``404 SECONDARY_CLIENT_NOT_FOUND`` covers missing, not yours and
        soft-deleted in TEST alike. ``409`` has five codes, so branch on ``code``:
        ``LIVE_NOT_PROVISIONED`` (no LIVE environment yet), ``CLIENT_DELETED_IN_LIVE``
        (restore it in LIVE instead), ``CLIENT_LIMIT_REACHED``, ``PAYMENT_PENDING``
        (the account owes a payment) and ``CONFLICT`` (another creation was being
        written at that instant: send the request again).
        """
        return dict(self._post(f"/v1/clientes/{_nif(nif)}/promover", idempotente=True).datos)

    def activar(self, nif: str) -> Dict[str, Any]:
        """Shorthand for :meth:`cambiar_estado` with ``activo``."""
        return self.cambiar_estado(nif, "activo")

    def desactivar(self, nif: str) -> Dict[str, Any]:
        """Shorthand for :meth:`cambiar_estado` with ``inactivo``."""
        return self.cambiar_estado(nif, "inactivo")


def _nif(nif: str) -> str:
    return quote(str(nif), safe="")


def _bool(valor: bool) -> Optional[str]:
    return "true" if valor else None


__all__ = ["ClientesRecurso"]
