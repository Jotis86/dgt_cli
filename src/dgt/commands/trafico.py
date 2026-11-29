from __future__ import annotations

from pathlib import Path
from typing import Annotated, Any

import typer

from ..errors import DgtError, UsageError
from ..normalize import clamp_limit
from ..providers import camaras, incidencias, paneles
from ..runtime import check, emit, fail, state_of

PageOption = Annotated[int, typer.Option("--page", help="Página de la tabla (empieza en 1).")]

def _sources(values: list[str] | None) -> list[str]:
    raw = values or ["dgt"]
    keys: list[str] = []
    for value in raw:
        for part in str(value).split(","):
            key = part.strip().casefold()
            if key == "todas":
                for item in ("dgt", "sct", "gv"):
                    if item not in keys:
                        keys.append(item)
                continue
            if key not in incidencias.SOURCE_KEYS:
                fail(UsageError("--fuente debe ser dgt, sct, gv o todas"))
            if key not in keys:
                keys.append(key)
    return keys

def register(app: typer.Typer) -> None:
    @app.command("incidencias")
    def incidencias_cmd(
        ctx: typer.Context,
        provincia: Annotated[
            str | None, typer.Option("--provincia", help="Filtra por provincia (sin acentos).")
        ] = None,
        carretera: Annotated[
            str | None, typer.Option("--carretera", help="Filtra por vía, por ejemplo AP-9.")
        ] = None,
        tipo: Annotated[
            str | None,
            typer.Option(
                "--tipo",
                help="accidente, obras, retencion, restriccion, obstaculo, meteorologia u otro.",
            ),
        ] = None,
        incluir_v16: Annotated[
            bool,
            typer.Option("--incluir-v16", help="Incluye también las señales V16 y las grúas."),
        ] = False,
        fuente: Annotated[
            list[str] | None,
            typer.Option(
                "--fuente",
                help="dgt (defecto), sct, gv o todas. Repetible o separado por comas.",
            ),
        ] = None,
        desde: Annotated[
            str | None,
            typer.Option("--desde", help="Solo desde: 30m, 2h, 1d o fecha ISO."),
        ] = None,
        activas: Annotated[
            bool, typer.Option("--activas", help="Solo incidencias con estado activo.")
        ] = False,
        texto: Annotated[
            str | None, typer.Option("--texto", help="Busca en descripción, vía, municipio o causa.")
        ] = None,
        limit: Annotated[
            int | None, typer.Option("--limit", help="Máximo de incidencias a devolver.")
        ] = None,
        output_format: Annotated[
            str | None, typer.Option("--format", help="json (defecto), table, text o geojson.")
        ] = None,
        fields: Annotated[
            str | None, typer.Option("--fields", help="Columnas para --format table.")
        ] = None,
        page: PageOption = 1,
    ) -> None:
        """Accidentes, obras, retenciones, cortes y meteorología en tiempo real."""
        state = state_of(ctx)
        state.page = page
        maximum = (
            check(lambda: clamp_limit(limit, default=5000, maximum=5000))
            if limit is not None
            else None
        )
        keys = _sources(fuente)
        since = check(lambda: incidencias.parse_since(desde))

        def operation() -> dict[str, Any]:
            if len(keys) == 1:
                items, source = incidencias.fetch_source(state.fetcher, keys[0])
                refs = [source]
            else:
                items, refs = incidencias.fetch_many(state.fetcher, keys)
            kinds = {"normal", "v16", "grua"} if incluir_v16 else {"normal"}
            selected = incidencias.filter_items(
                items,
                provincia=provincia,
                carretera=carretera,
                tipo=tipo,
                kinds=kinds,
                since=since,
                active_only=activas,
                text=texto,
            )
            if incluir_v16:
                selected = incidencias.dedupe(selected)
            if maximum:
                selected = selected[:maximum]
            payload: dict[str, Any] = {
                "incidents": selected,
                "count": len(selected),
                "counts_by_category": incidencias.counts(selected),
                "filters": {
                    "provincia": provincia,
                    "carretera": carretera,
                    "tipo": tipo,
                    "incluir_v16": incluir_v16,
                    "fuente": keys,
                    "desde": desde,
                    "activas": activas,
                    "texto": texto,
                },
                "sources": refs,
            }
            if len(refs) == 1:
                payload["source"] = refs[0]
            return payload

        emit(operation, state, output_format, fields)

    @app.command()
    def v16(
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
        """Vehículos parados con la baliza V16 encendida (registros V16_ del feed DATEX)."""
        state = state_of(ctx)
        state.page = page

        def operation() -> dict[str, Any]:
            items, source = incidencias.fetch(state.fetcher)
            selected = incidencias.filter_items(
                items, provincia=provincia, carretera=carretera, kinds={"v16"}
            )
            return {
                "vehicles": selected,
                "count": len(selected),
                "filters": {"provincia": provincia, "carretera": carretera},
                "source": source,
            }

        emit(operation, state, output_format, fields)

    @app.command()
    def asistencia(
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
        """Vehículos de asistencia en carretera (grúas, registros GRU_ del feed DATEX)."""
        state = state_of(ctx)
        state.page = page

        def operation() -> dict[str, Any]:
            items, source = incidencias.fetch(state.fetcher)
            selected = incidencias.filter_items(
                items, provincia=provincia, carretera=carretera, kinds={"grua"}
            )
            return {
                "vehicles": selected,
                "count": len(selected),
                "filters": {"provincia": provincia, "carretera": carretera},
                "source": source,
            }

        emit(operation, state, output_format, fields)

    @app.command("camaras")
    def camaras_cmd(
        ctx: typer.Context,
        carretera: Annotated[str | None, typer.Option("--carretera")] = None,
        provincia: Annotated[str | None, typer.Option("--provincia")] = None,
        limit: Annotated[int | None, typer.Option("--limit")] = None,
        download: Annotated[
            Path | None, typer.Option("--download", help="Guarda las imágenes en este directorio.")
        ] = None,
        overwrite: Annotated[
            bool, typer.Option("--overwrite", help="Sobrescribe imágenes ya descargadas.")
        ] = False,
        output_format: Annotated[
            str | None, typer.Option("--format", help="json (defecto), table, text o geojson.")
        ] = None,
        fields: Annotated[
            str | None, typer.Option("--fields", help="Columnas para --format table.")
        ] = None,
        page: PageOption = 1,
    ) -> None:
        """Cámaras de la DGT con el enlace a la imagen actual."""
        state = state_of(ctx)
        state.page = page
        maximum = (
            check(lambda: clamp_limit(limit, default=5000, maximum=5000))
            if limit is not None
            else None
        )

        def operation() -> dict[str, Any]:
            items, source = camaras.fetch(state.fetcher)
            selected = camaras.filter_items(
                items,
                carretera=carretera,
                provincia=provincia,
                limit=maximum or (10 if download else None),
            )
            if download is None:
                return {
                    "cameras": selected,
                    "count": len(selected),
                    "filters": {"carretera": carretera, "provincia": provincia},
                    "source": source,
                }
            directory = download.expanduser()
            saved = []
            skipped = []
            errors = []
            for item in selected:
                url = item.get("image_url")
                if not url:
                    continue
                target = directory / f"camara_{item.get('id') or 'sin-id'}.jpg"
                if target.exists() and not overwrite:
                    skipped.append(str(target))
                    continue
                try:
                    size = state.fetcher.download_binary(str(url), target)
                    saved.append({"id": item.get("id"), "path": str(target), "bytes": size})
                except DgtError as error:
                    errors.append(
                        {"id": item.get("id"), "url": url, "error": error.to_payload()["error"]}
                    )
            return {
                "directory": str(directory),
                "saved": saved,
                "skipped": skipped,
                "errors": errors,
                "count": len(saved),
                "source": source,
            }

        emit(operation, state, output_format, fields)

    @app.command("paneles")
    def paneles_cmd(
        ctx: typer.Context,
        carretera: Annotated[str | None, typer.Option("--carretera")] = None,
        provincia: Annotated[str | None, typer.Option("--provincia")] = None,
        limit: Annotated[int | None, typer.Option("--limit")] = None,
        output_format: Annotated[
            str | None, typer.Option("--format", help="json (defecto), table, text o geojson.")
        ] = None,
        fields: Annotated[
            str | None, typer.Option("--fields", help="Columnas para --format table.")
        ] = None,

        page: PageOption = 1,
    ) -> None:
        """Lo que dicen ahora los paneles luminosos, con su ubicación."""
        state = state_of(ctx)
        state.page = page
        maximum = (
            check(lambda: clamp_limit(limit, default=5000, maximum=5000))
            if limit is not None
            else None
        )

        def operation() -> dict[str, Any]:
            items, source = paneles.fetch(state.fetcher)
            selected = paneles.filter_items(
                items, carretera=carretera, provincia=provincia, limit=maximum
            )
            return {
                "panels": selected,
                "count": len(selected),
                "filters": {"carretera": carretera, "provincia": provincia},
                "source": source,
            }

        emit(operation, state, output_format, fields)

