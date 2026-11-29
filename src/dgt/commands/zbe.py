from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

import typer

from .. import geo, holidays, sources
from ..errors import NotFoundError, UsageError
from ..normalize import clamp_limit
from ..providers import zbe as zbe_provider
from ..runtime import check, emit, fail, state_of

PageOption = Annotated[int, typer.Option("--page", help="Página de la tabla (empieza en 1).")]

def _public_zone(zone: dict[str, Any], include_geometry: bool) -> dict[str, Any]:
    polygons = zone.get("polygons") or []
    payload = {
        key: value
        for key, value in zone.items()
        if key not in {"polygons", "rules", "city_slug"}
    }
    payload["polygon_count"] = len(polygons)
    payload["bbox"] = geo.bbox(polygons)
    payload["rules"] = []
    for rule in zone.get("rules", []):
        rule_payload = {key: value for key, value in rule.items() if key != "polygons"}
        rule_payload["polygon_count"] = len(rule.get("polygons") or [])
        if include_geometry:
            rule_payload["polygons"] = rule.get("polygons") or []
        payload["rules"].append(rule_payload)
    if include_geometry:
        payload["polygons"] = polygons
    return payload

def _city_name(slug: str) -> str:
    from ..normalize import humanize_slug

    return humanize_slug(slug)

def _parse_at(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise UsageError("--at debe ser ISO 8601, por ejemplo 2026-11-29T08:30:00") from exc
    if len(value.strip()) == 10:
        parsed = parsed.replace(hour=12)
    return parsed

def register(app: typer.Typer) -> None:
    @app.command("zbe")
    def zbe_cmd(
        ctx: typer.Context,
        ciudad: Annotated[str | None, typer.Argument(help="Ciudad, por ejemplo Madrid.")] = None,
        list_cities: Annotated[
            bool, typer.Option("--list", help="Lista las ciudades con ZBE publicada.")
        ] = False,
        todas: Annotated[
            bool, typer.Option("--todas", help="Compara las reglas de todas las ciudades (lento).")
        ] = False,
        limit: Annotated[
            int | None, typer.Option("--limit", help="Con --todas, limita el número de ciudades.")
        ] = None,
        zona: Annotated[str | None, typer.Option("--zona", help="Filtra por nombre de zona.")] = None,
        geometry: Annotated[
            bool, typer.Option("--geometry", help="Incluye los polígonos completos.")
        ] = False,
        output_format: Annotated[
            str | None, typer.Option("--format", help="json (defecto), table, text o geojson.")
        ] = None,
        fields: Annotated[
            str | None, typer.Option("--fields", help="Columnas para --format table.")
        ] = None,
        page: PageOption = 1,
    ) -> None:
        """Zonas de Bajas Emisiones y sus reglas publicadas."""
        state = state_of(ctx)
        state.page = page
        if list_cities:
            def list_operation() -> dict[str, Any]:
                slugs = zbe_provider.index(state.fetcher)
                cities = [{"slug": slug, "name": _city_name(slug)} for slug in slugs]
                return {
                    "cities": cities,
                    "count": len(cities),
                    "source": {"name": "NAP DGT - ZBE", "url": sources.source("zbe_index").url},
                }

            emit(list_operation, state, output_format, fields)
            return
        if todas:
            city_limit = (
                check(lambda: clamp_limit(limit, default=46, maximum=46))
                if limit is not None
                else None
            )
            emit(
                lambda: zbe_provider.all_cities(state.fetcher, limit=city_limit),
                state,
                output_format,
                fields,
            )
            return
        if not ciudad:
            fail(UsageError("indica una ciudad o usa --list"))

        def operation() -> dict[str, Any]:
            slug, zones, source = zbe_provider.fetch_city(state.fetcher, ciudad)
            if zona:
                from ..normalize import norm_text

                needle = norm_text(zona)
                zones = [zone for zone in zones if needle in norm_text(zone.get("name") or "")]
                if not zones:
                    raise NotFoundError(
                        f"no hay ninguna zona que coincida con {zona!r} en {ciudad}",
                        extra={"city": ciudad},
                    )
            public = [_public_zone(zone, geometry) for zone in zones]
            return {
                "city": _city_name(slug),
                "slug": slug,
                "zones": public,
                "count": len(public),
                "holiday_coverage": holidays.coverage(slug),
                "source": source,
            }

        emit(operation, state, output_format, fields)

    @app.command("puedo-entrar")
    def puedo_entrar_cmd(
        ctx: typer.Context,
        matricula: Annotated[
            str | None, typer.Argument(help="Matrícula del vehículo. Opcional si usas --etiqueta.")
        ] = None,
        ciudad: Annotated[str, typer.Option("--ciudad", help="Ciudad con ZBE, por ejemplo Madrid.")] = "",
        zona: Annotated[str | None, typer.Option("--zona", help="Limita a una zona concreta.")] = None,
        etiqueta_manual: Annotated[
            str | None,
            typer.Option("--etiqueta", help="0, ECO, C, B o 'sin'. Evita consultar la matrícula."),
        ] = None,
        lat: Annotated[float | None, typer.Option("--lat", help="Latitud del punto.")] = None,
        lon: Annotated[float | None, typer.Option("--lon", help="Longitud del punto.")] = None,
        at: Annotated[
            str | None,
            typer.Option("--at", help="Fecha/hora ISO para evaluar el horario (por defecto, ahora)."),
        ] = None,
        output_format: Annotated[
            str | None, typer.Option("--format", help="json (defecto), table, text o geojson.")
        ] = None,
        fields: Annotated[
            str | None, typer.Option("--fields", help="Columnas para --format table.")
        ] = None,
        page: PageOption = 1,
    ) -> None:
        """Junta la etiqueta del vehículo con las reglas de la ZBE y responde sí, no o depende."""
        if not ciudad:
            fail(UsageError("--ciudad es obligatorio"))
        if (lat is None) != (lon is None):
            fail(UsageError("--lat y --lon deben ir juntos"))
        if not matricula and not etiqueta_manual:
            fail(UsageError("indica una matrícula o usa --etiqueta"))
        when = check(lambda: _parse_at(at))
        state = state_of(ctx)
        state.page = page

        def operation() -> dict[str, Any]:
            return zbe_provider.can_enter(
                state.fetcher,
                plate=matricula,
                city=ciudad,
                label=etiqueta_manual,
                at=when,
                zone_filter=zona,
                latitude=lat,
                longitude=lon,
            )

        emit(operation, state, output_format, fields)

