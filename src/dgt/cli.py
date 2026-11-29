"""`dgt` CLI. JSON en stdout; errores como {"error": {...}} en stderr.

Códigos de salida: 0 éxito, 1 interno, 2 uso, 4 no encontrado, 5 fuente no disponible, 7 API
cambiada. `puedo-entrar` responde "no" con código 0: es una respuesta válida, no un error.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from . import config, package_version, views
from .cache import Cache
from .commands import register
from .errors import UsageError
from .runtime import State, fail

app = typer.Typer(
    name="dgt",
    help="Datos públicos de la DGT: etiqueta ambiental, tráfico, cámaras, paneles, radares y ZBE. Salida JSON.",
    no_args_is_help=False,
    add_completion=True,
    invoke_without_command=True,
    pretty_exceptions_enable=False,
)
cache_app = typer.Typer(help="Consulta y limpia la cache local.", no_args_is_help=True)
app.add_typer(cache_app, name="cache")


def _print_version(value: bool) -> None:
    if value:
        typer.echo(package_version() or "dev")
        raise typer.Exit()


@app.callback()
def _root(
    ctx: typer.Context,
    cache_dir: Annotated[
        Path | None,
        typer.Option(
            "--cache-dir",
            help="Directorio de cache (por defecto $DGT_CACHE_DIR o ~/.cache/dgt-cli).",
        ),
    ] = None,
    refresh: Annotated[
        bool,
        typer.Option("--refresh", help="Ignora la cache y vuelve a descargar."),
    ] = False,
    offline: Annotated[
        bool,
        typer.Option("--offline", help="No hace red; usa la cache aunque esté caducada."),
    ] = False,
    timeout: Annotated[
        float | None,
        typer.Option("--timeout", help="Timeout HTTP en segundos."),
    ] = None,
    output_format: Annotated[
        str | None,
        typer.Option("--format", help="json (defecto), table, text o geojson."),
    ] = None,
    fields: Annotated[
        str | None,
        typer.Option("--fields", help="Columnas para --format table, separadas por comas."),
    ] = None,
    no_color: Annotated[
        bool,
        typer.Option("--no-color", help="Sin color en las tablas."),
    ] = False,
    page: Annotated[
        int,
        typer.Option("--page", help="Página de la tabla (empieza en 1)."),
    ] = 1,
    version: Annotated[
        bool,
        typer.Option("--version", callback=_print_version, is_eager=True, help="Muestra la versión."),
    ] = False,
) -> None:
    if output_format is not None and output_format not in ("json", "table", "text", "geojson"):
        fail(UsageError("--format debe ser json, table, text o geojson"))
    directory = (cache_dir or config.default_cache_dir()).expanduser()
    state = State(
        cache=Cache(directory),
        refresh=refresh,
        offline=offline,
        timeout=timeout or config.TIMEOUT_SECONDS,
        output_format=output_format or "json",
        fields=fields,
        color=not no_color,
        page=page,
    )
    ctx.obj = state
    if ctx.invoked_subcommand is None:
        typer.echo(views.dashboard(state))
        raise typer.Exit()


register(app, cache_app)


def main() -> None:
    app()
