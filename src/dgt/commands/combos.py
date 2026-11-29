from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from ..providers import cerca as cerca_provider
from ..providers import viaje as viaje_provider
from ..providers import watch as watch_provider
from ..runtime import check, emit, progress, state_of

PageOption = Annotated[int, typer.Option("--page", help="Página de la tabla (empieza en 1).")]

def register(app: typer.Typer) -> None:
    @app.command()
    def viaje(
        ctx: typer.Context,
        ruta: Annotated[
            list[str],
            typer.Option("--ruta", help="Carreteras separadas por comas. Repetible."),
        ],
        output_format: Annotated[
            str | None, typer.Option("--format", help="json (defecto), table, text o geojson.")
        ] = None,
        fields: Annotated[
            str | None, typer.Option("--fields", help="Columnas para --format table.")
        ] = None,
        page: PageOption = 1,
    ) -> None:
        """Incidencias, obras, V16, grúas, radares, cámaras y paneles de toda la ruta."""
        state = state_of(ctx)
        state.page = page
        emit(lambda: viaje_provider.build(state.fetcher, ruta), state, output_format, fields)

    @app.command("cerca")
    def cerca_cmd(
        ctx: typer.Context,
        lat: Annotated[float | None, typer.Option("--lat", help="Latitud del centro.")] = None,
        lon: Annotated[float | None, typer.Option("--lon", help="Longitud del centro.")] = None,
        punto: Annotated[
            str | None, typer.Option("--cerca", help="Centro como 'lat,lon'.")
        ] = None,
        radio: Annotated[float, typer.Option("--radio", help="Radio en km.")] = 2.0,
        tipo: Annotated[
            str | None, typer.Option("--tipo", help="Filtra incidencias por tipo.")
        ] = None,
        limit: Annotated[int, typer.Option("--limit", help="Máximo por sección.")] = 20,
        sin_cargadores: Annotated[
            bool, typer.Option("--sin-cargadores", help="No consulta el fichero de cargadores.")
        ] = False,
        output_format: Annotated[
            str | None, typer.Option("--format", help="json (defecto), table, text o geojson.")
        ] = None,
        fields: Annotated[
            str | None, typer.Option("--fields", help="Columnas para --format table.")
        ] = None,
        page: PageOption = 1,
    ) -> None:
        """Incidencias, cámaras, radares y cargadores alrededor de un punto."""
        state = state_of(ctx)
        state.page = page
        center = check(lambda: cerca_provider.resolve_center(punto, lat, lon))
        progress_cb, seen = progress("cargadores")
        emit(
            lambda: cerca_provider.build(
                state.fetcher,
                lat=center[0],
                lon=center[1],
                radius_km=radio,
                tipo=tipo,
                limit=limit,
                include_chargers=not sin_cargadores,
                progress=progress_cb,
            ),
            state,
            output_format,
            fields,
        )
        if seen["shown"]:
            typer.echo("", err=True)

    @app.command()
    def watch(
        ctx: typer.Context,
        carretera: Annotated[str, typer.Option("--carretera", help="Vía a vigilar.")],
        tramo: Annotated[
            str | None, typer.Option("--tramo", help="Texto libre: municipio o descripción.")
        ] = None,
        interval: Annotated[int, typer.Option("--interval", help="Segundos entre consultas.")] = 300,
        once: Annotated[
            bool, typer.Option("--once", help="Una sola pasada y termina (para cron).")
        ] = False,
        notify: Annotated[
            bool, typer.Option("--notify", help="Notificación del sistema en macOS.")
        ] = False,
        webhook: Annotated[
            str | None, typer.Option("--webhook", help="POST JSON a esta URL cuando haya novedades.")
        ] = None,
        state_dir: Annotated[
            Path | None, typer.Option("--state-dir", help="Directorio del estado de vigilancia.")
        ] = None,
    ) -> None:
        """Vigila una vía y emite NDJSON solo con las incidencias nuevas o cambiadas."""
        state = state_of(ctx)
        try:
            watch_provider.run(
                state.fetcher,
                carretera=carretera,
                tramo=tramo,
                interval=interval,
                once=once,
                state_dir=state_dir,
                notify=notify,
                webhook=webhook,
            )
        except KeyboardInterrupt:
            raise typer.Exit(0) from None

