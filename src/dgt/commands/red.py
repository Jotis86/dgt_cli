from __future__ import annotations

from collections.abc import Iterable
from typing import Annotated, Any

import typer

from ..errors import UsageError
from ..normalize import clamp_limit, normalize_road
from ..providers import cargadores, limites, radares, ubicaciones
from ..runtime import check, emit, fail, progress, state_of

PageOption = Annotated[int, typer.Option("--page", help="Página de la tabla (empieza en 1).")]

def _counts(items: Iterable[dict[str, Any]], key: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for item in items:
        value = str(item.get(key) or "desconocido")
        counts[value] = counts.get(value, 0) + 1
    return dict(sorted(counts.items()))

def register(app: typer.Typer) -> None:
    @app.command("radares")
    def radares_cmd(
        ctx: typer.Context,
        carretera: Annotated[str | None, typer.Option("--carretera")] = None,
        provincia: Annotated[str | None, typer.Option("--provincia")] = None,
        tipo: Annotated[
            str | None, typer.Option("--tipo", help="cinemometro (fijo) o velocidad-media (CVM).")
        ] = None,
        output_format: Annotated[
            str | None, typer.Option("--format", help="json (defecto), table, text o geojson.")
        ] = None,
        fields: Annotated[
            str | None, typer.Option("--fields", help="Columnas para --format table.")
        ] = None,

        page: PageOption = 1,
    ) -> None:
        """Radares fijos y tramos de velocidad media."""
        state = state_of(ctx)
        state.page = page

        def operation() -> dict[str, Any]:
            items, source = radares.fetch(state.fetcher)
            selected = radares.filter_items(
                items, carretera=carretera, provincia=provincia, tipo=tipo
            )
            return {
                "radars": selected,
                "count": len(selected),
                "counts_by_kind": _counts(selected, "kind"),
                "filters": {"carretera": carretera, "provincia": provincia, "tipo": tipo},
                "source": source,
            }

        emit(operation, state, output_format, fields)

    @app.command("tramos-motos")
    def tramos_motos_cmd(
        ctx: typer.Context,
        provincia: Annotated[str | None, typer.Option("--provincia")] = None,
        carretera: Annotated[str | None, typer.Option("--carretera")] = None,
        output_format: Annotated[
            str | None, typer.Option("--format", help="json (defecto), table, text o geojson.")
        ] = None,
        fields: Annotated[
            str | None, typer.Option("--fields", help="Columnas para --format table.")
        ] = None,

        page: PageOption = 1,
    ) -> None:
        """Tramos de alto riesgo para motoristas."""
        state = state_of(ctx)
        state.page = page

        def operation() -> dict[str, Any]:
            items, source = ubicaciones.fetch_motos(state.fetcher)
            selected = ubicaciones.filter_sections(
                items, carretera=carretera, provincia=provincia
            )
            return {
                "sections": selected,
                "count": len(selected),
                "filters": {"carretera": carretera, "provincia": provincia},
                "source": source,
            }

        emit(operation, state, output_format, fields)

    @app.command()
    def camino(
        ctx: typer.Context,
        tramo: Annotated[
            str | None, typer.Option("--tramo", help="Texto libre: etapa, cruce, carretera o provincia.")
        ] = None,
        provincia: Annotated[str | None, typer.Option("--provincia")] = None,
        carretera: Annotated[str | None, typer.Option("--carretera")] = None,
        output_format: Annotated[
            str | None, typer.Option("--format", help="json (defecto), table, text o geojson.")
        ] = None,
        fields: Annotated[
            str | None, typer.Option("--fields", help="Columnas para --format table.")
        ] = None,

        page: PageOption = 1,
    ) -> None:
        """Cruces peligrosos del Camino de Santiago."""
        state = state_of(ctx)
        state.page = page

        def operation() -> dict[str, Any]:
            items, source = ubicaciones.fetch_camino(state.fetcher)
            selected = ubicaciones.filter_sections(
                items, carretera=carretera, provincia=provincia, tramo=tramo
            )
            return {
                "crossings": selected,
                "count": len(selected),
                "filters": {"carretera": carretera, "provincia": provincia, "tramo": tramo},
                "source": source,
            }

        emit(operation, state, output_format, fields)

    @app.command("limites")
    def limites_cmd(
        ctx: typer.Context,
        carretera: Annotated[str | None, typer.Option("--carretera")] = None,
        sentido: Annotated[
            str | None,
            typer.Option(
                "--sentido",
                help="increasing, decreasing, both o unknown.",
            ),
        ] = None,
        incluir_eliminados: Annotated[
            bool,
            typer.Option(
                "--incluir-eliminados",
                help="Incluye registros Remove del fichero TN-ITS.",
            ),
        ] = False,
        output_format: Annotated[
            str | None, typer.Option("--format", help="json (defecto), table o text.")
        ] = None,
        fields: Annotated[
            str | None, typer.Option("--fields", help="Columnas para --format table.")
        ] = None,
        page: PageOption = 1,
    ) -> None:
        """Límites de velocidad por tramo y sentido (TN-ITS)."""
        state = state_of(ctx)
        state.page = page
        if (output_format or state.output_format) == "geojson":
            fail(UsageError("--format geojson no está disponible para límites: el TN-ITS no trae coordenadas WGS84"))

        def operation() -> dict[str, Any]:
            items, source = limites.fetch(state.fetcher)
            selected = limites.filter_items(
                items,
                carretera=carretera,
                sentido=sentido,
                include_removed=incluir_eliminados,
            )
            payload: dict[str, Any] = {
                "segments": selected,
                "count": len(selected),
                "filters": {
                    "carretera": carretera,
                    "sentido": sentido,
                    "incluir_eliminados": incluir_eliminados,
                },
                "source": source,
            }
            if carretera:
                payload["road"] = normalize_road(carretera)
            note = limites.empty_note(items, selected, carretera)
            if note:
                payload["note"] = note
            return payload

        emit(operation, state, output_format, fields)


    @app.command("cargadores")
    def cargadores_cmd(
        ctx: typer.Context,
        cerca: Annotated[
            str | None,
            typer.Option("--cerca", help="Municipio, provincia, dirección o 'lat,lon'."),
        ] = None,
        provincia: Annotated[str | None, typer.Option("--provincia")] = None,
        potencia: Annotated[
            float | None, typer.Option("--potencia", help="Potencia mínima en kW.")
        ] = None,
        conector: Annotated[
            str | None, typer.Option("--conector", help="CCS, Type 2, CHAdeMO…")
        ] = None,
        operador: Annotated[
            str | None, typer.Option("--operador", help="Filtra por operador o nombre.")
        ] = None,
        min_connectors: Annotated[
            int | None, typer.Option("--min-conectores", help="Mínimo de conectores.")
        ] = None,
        abierto: Annotated[
            bool, typer.Option("--abierto-ahora", help="Solo los que están abiertos ahora.")
        ] = False,
        sin_horario: Annotated[
            bool,
            typer.Option("--incluir-sin-horario", help="Con --abierto-ahora, incluye horario desconocido."),
        ] = False,
        radio: Annotated[
            float, typer.Option("--radio", help="Radio en km cuando --cerca es 'lat,lon'.")
        ] = 10.0,
        limit: Annotated[int, typer.Option("--limit")] = 20,
        all_items: Annotated[
            bool, typer.Option("--all", help="Devuelve todos los resultados (puede ser grande).")
        ] = False,
        output_format: Annotated[
            str | None, typer.Option("--format", help="json (defecto), table, text o geojson.")
        ] = None,
        fields: Annotated[
            str | None, typer.Option("--fields", help="Columnas para --format table.")
        ] = None,

        page: PageOption = 1,
    ) -> None:
        """Puntos de recarga para coches eléctricos."""
        state = state_of(ctx)
        state.page = page
        minimum = check(lambda: cargadores.validate_power(potencia))
        progress_cb, seen = progress("cargadores")

        def operation() -> dict[str, Any]:
            items, source = cargadores.fetch(state.fetcher, progress=progress_cb)
            matched = cargadores.filter_items(
                items,
                cerca=cerca,
                provincia=provincia,
                potencia=minimum,
                conector=conector,
                operador=operador,
                min_connectors=min_connectors,
                open_now=abierto,
                include_unknown_hours=sin_horario,
                radius_km=radio,
                limit=None,
            )
            selected = matched if all_items else matched[: clamp_limit(limit, default=20)]
            return {
                "chargers": selected,
                "count": len(selected),
                "matched": len(matched),
                "total": len(items),
                "filters": {
                    "cerca": cerca,
                    "provincia": provincia,
                    "potencia_min_kw": minimum,
                    "conector": conector,
                    "operador": operador,
                    "min_conectores": min_connectors,
                    "abierto_ahora": abierto,
                    "radio_km": radio if cerca else None,
                },
                "source": source,
            }

        emit(operation, state, output_format, fields)
        if seen["shown"]:
            typer.echo("", err=True)

