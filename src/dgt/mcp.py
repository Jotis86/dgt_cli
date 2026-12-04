"""Servidor MCP (stdio) que expone los comandos como herramientas read-only.

Requiere el extra opcional `mcp` (ver `config.MCP_INSTALL`).
"""

from __future__ import annotations

import sys
from typing import Any

from . import config
from .cache import Cache
from .errors import DgtError
from .http import Fetcher
from .normalize import clamp_limit
from .providers import (
    camaras,
    cargadores,
    etiqueta,
    incidencias,
    limites,
    paneles,
    radares,
    ubicaciones,
)
from .providers import cerca as cerca_provider
from .providers import viaje as viaje_provider
from .providers import zbe as zbe_provider

_FETCHER: Fetcher | None = None


def _fetcher() -> Fetcher:
    global _FETCHER
    if _FETCHER is None:
        _FETCHER = Fetcher(Cache(config.default_cache_dir()))
    return _FETCHER


def _safe(fn: Any) -> Any:
    try:
        return fn()
    except DgtError as error:
        return error.to_payload()
    except Exception as exc:  # noqa: BLE001
        return {"error": {"type": "internal", "message": type(exc).__name__}}


def _build() -> Any:
    # mcp 1.x se llama FastMCP; mcp 2.x lo renombró a MCPServer con la misma API de decoradores.
    try:
        from mcp.server.fastmcp import FastMCP as Server
    except ImportError:
        from mcp.server.mcpserver import MCPServer as Server

    server = Server("dgt")

    @server.tool()
    def dgt_etiqueta(plate: str) -> dict[str, Any]:
        """Etiqueta ambiental (0, ECO, C, B o sin distintivo) de una matrícula española."""
        return _safe(lambda: etiqueta.fetch(_fetcher(), plate))

    @server.tool()
    def dgt_incidencias(
        provincia: str | None = None,
        carretera: str | None = None,
        tipo: str | None = None,
        limit: int = 50,
    ) -> dict[str, Any]:
        """Incidencias de tráfico: accidentes, obras, retenciones, cortes y meteorología."""

        def run() -> dict[str, Any]:
            items, source = incidencias.fetch(_fetcher())
            selected = incidencias.filter_items(
                items, provincia=provincia, carretera=carretera, tipo=tipo
            )[: clamp_limit(limit, default=50)]
            return {"incidents": selected, "count": len(selected), "source": source}

        return _safe(run)

    @server.tool()
    def dgt_v16(provincia: str | None = None, carretera: str | None = None) -> dict[str, Any]:
        """Vehículos parados con la baliza V16 encendida."""

        def run() -> dict[str, Any]:
            items, source = incidencias.fetch(_fetcher())
            selected = incidencias.filter_items(
                items, provincia=provincia, carretera=carretera, kinds={"v16"}
            )
            return {"vehicles": selected, "count": len(selected), "source": source}

        return _safe(run)

    @server.tool()
    def dgt_asistencia(provincia: str | None = None, carretera: str | None = None) -> dict[str, Any]:
        """Vehículos de asistencia en carretera (grúas)."""

        def run() -> dict[str, Any]:
            items, source = incidencias.fetch(_fetcher())
            selected = incidencias.filter_items(
                items, provincia=provincia, carretera=carretera, kinds={"grua"}
            )
            return {"vehicles": selected, "count": len(selected), "source": source}

        return _safe(run)

    @server.tool()
    def dgt_camaras(
        carretera: str | None = None, provincia: str | None = None, limit: int = 20
    ) -> dict[str, Any]:
        """Cámaras DGT con la URL de la imagen actual."""

        def run() -> dict[str, Any]:
            items, source = camaras.fetch(_fetcher())
            selected = camaras.filter_items(
                items,
                carretera=carretera,
                provincia=provincia,
                limit=clamp_limit(limit, default=20),
            )
            return {"cameras": selected, "count": len(selected), "source": source}

        return _safe(run)

    @server.tool()
    def dgt_paneles(
        carretera: str | None = None, provincia: str | None = None, limit: int = 20
    ) -> dict[str, Any]:
        """Texto y pictogramas que muestran ahora los paneles de mensaje variable."""

        def run() -> dict[str, Any]:
            items, source = paneles.fetch(_fetcher())
            selected = paneles.filter_items(
                items,
                carretera=carretera,
                provincia=provincia,
                limit=clamp_limit(limit, default=20),
            )
            return {"panels": selected, "count": len(selected), "source": source}

        return _safe(run)

    @server.tool()
    def dgt_radares(
        carretera: str | None = None,
        provincia: str | None = None,
        tipo: str | None = None,
    ) -> dict[str, Any]:
        """Radares fijos (cinemómetro) y tramos de velocidad media."""

        def run() -> dict[str, Any]:
            items, source = radares.fetch(_fetcher())
            selected = radares.filter_items(
                items, carretera=carretera, provincia=provincia, tipo=tipo
            )
            return {"radars": selected, "count": len(selected), "source": source}

        return _safe(run)

    @server.tool()
    def dgt_tramos_motos(provincia: str | None = None) -> dict[str, Any]:
        """Tramos de elevado riesgo para motoristas."""

        def run() -> dict[str, Any]:
            items, source = ubicaciones.fetch_motos(_fetcher())
            selected = ubicaciones.filter_sections(items, provincia=provincia)
            return {"sections": selected, "count": len(selected), "source": source}

        return _safe(run)

    @server.tool()
    def dgt_camino(tramo: str | None = None, provincia: str | None = None) -> dict[str, Any]:
        """Cruces peligrosos del Camino de Santiago."""

        def run() -> dict[str, Any]:
            items, source = ubicaciones.fetch_camino(_fetcher())
            selected = ubicaciones.filter_sections(
                items, provincia=provincia, tramo=tramo
            )
            return {"crossings": selected, "count": len(selected), "source": source}

        return _safe(run)

    @server.tool()
    def dgt_zbe(ciudad: str) -> dict[str, Any]:
        """Zonas de Bajas Emisiones publicadas para una ciudad."""

        def run() -> dict[str, Any]:
            slug, zones, source = zbe_provider.fetch_city(_fetcher(), ciudad)
            public = []
            for zone in zones:
                public.append(
                    {
                        "name": zone.get("name"),
                        "status": zone.get("status"),
                        "url": zone.get("url"),
                        "polygon_count": len(zone.get("polygons") or []),
                        "rules": [
                            {
                                "allowed_labels": rule.get("allowed_labels"),
                                "banned_labels": rule.get("banned_labels"),
                                "schedule": rule.get("schedule"),
                                "unknown_conditions": rule.get("unknown_conditions"),
                            }
                            for rule in zone.get("rules", [])
                        ],
                    }
                )
            return {"city": slug, "zones": public, "count": len(public), "source": source}

        return _safe(run)

    @server.tool()
    def dgt_puedo_entrar(
        ciudad: str,
        plate: str | None = None,
        etiqueta: str | None = None,
        zona: str | None = None,
        lat: float | None = None,
        lon: float | None = None,
    ) -> dict[str, Any]:
        """Responde si un vehículo puede entrar en la ZBE de una ciudad, con el motivo."""
        return _safe(
            lambda: zbe_provider.can_enter(
                _fetcher(),
                plate=plate,
                city=ciudad,
                label=etiqueta,
                zone_filter=zona,
                latitude=lat,
                longitude=lon,
            )
        )

    @server.tool()
    def dgt_cargadores(
        cerca: str | None = None,
        potencia: float | None = None,
        conector: str | None = None,
        limit: int = 10,
    ) -> dict[str, Any]:
        """Puntos de recarga, filtrados por municipio, potencia mínima o tipo de conector."""

        def run() -> dict[str, Any]:
            items, source = cargadores.fetch(_fetcher())
            selected = cargadores.filter_items(
                items,
                cerca=cerca,
                potencia=potencia,
                conector=conector,
                limit=clamp_limit(limit, default=10),
            )
            return {"chargers": selected, "count": len(selected), "source": source}

        return _safe(run)

    @server.tool()
    def dgt_limites(
        carretera: str | None = None,
        sentido: str | None = None,
        incluir_eliminados: bool = False,
    ) -> dict[str, Any]:
        """Límites de velocidad por tramo y sentido (TN-ITS)."""

        def run() -> dict[str, Any]:
            items, source = limites.fetch(_fetcher())
            selected = limites.filter_items(
                items,
                carretera=carretera,
                sentido=sentido,
                include_removed=incluir_eliminados,
            )
            payload: dict[str, Any] = {
                "segments": selected,
                "count": len(selected),
                "source": source,
            }
            note = limites.empty_note(items, selected, carretera)
            if note:
                payload["note"] = note
            return payload

        return _safe(run)

    @server.tool()
    def dgt_cerca(
        lat: float,
        lon: float,
        radio: float = 2.0,
        tipo: str | None = None,
        limit: int = 10,
        incluir_cargadores: bool = False,
    ) -> dict[str, Any]:
        """Incidencias, cámaras, radares y (opcional) cargadores alrededor de un punto."""
        return _safe(
            lambda: cerca_provider.build(
                _fetcher(),
                lat=lat,
                lon=lon,
                radius_km=radio,
                tipo=tipo,
                limit=clamp_limit(limit, default=10),
                include_chargers=incluir_cargadores,
            )
        )

    @server.tool()
    def dgt_viaje(ruta: list[str], limit: int = 5) -> dict[str, Any]:
        """Resumen de una ruta: totales y lo más importante de cada carretera.

        `ruta` es una lista de carreteras, por ejemplo ["AP-9", "A-52"].
        """
        return _safe(
            lambda: viaje_provider.brief(
                viaje_provider.build(_fetcher(), ruta), limit=clamp_limit(limit, default=5)
            )
        )

    return server


def run_server(state: Any = None) -> None:
    global _FETCHER
    if state is not None:
        _FETCHER = state.fetcher
    _build().run()


def main() -> None:
    try:
        run_server()
    except ImportError:
        print(
            f"falta el SDK de MCP: instala con `{config.MCP_INSTALL}`",
            file=sys.stderr,
        )
        raise SystemExit(2) from None
