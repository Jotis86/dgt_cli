from __future__ import annotations

from typing import Annotated

import typer

from .. import doctor, sources, views
from ..errors import DgtError, UsageError
from ..output import render
from ..runtime import emit, fail, state_of

PageOption = Annotated[int, typer.Option("--page", help="Página de la tabla (empieza en 1).")]

def register(app: typer.Typer, cache_app: typer.Typer) -> None:
    @app.command("doctor")
    def doctor_cmd(
        ctx: typer.Context,
        check: Annotated[
            bool, typer.Option("--check", help="Comprueba también que las fuentes responden.")
        ] = False,
        full: Annotated[
            bool, typer.Option("--full", help="Incluye el fichero grande de cargadores.")
        ] = False,
        audit: Annotated[
            bool, typer.Option("--audit", help="Audita campos nulos en las fuentes reales.")
        ] = False,
        output_format: Annotated[
            str | None, typer.Option("--format", help="json (defecto), table, text o geojson.")
        ] = None,
        fields: Annotated[
            str | None, typer.Option("--fields", help="Columnas para --format table.")
        ] = None,
        page: PageOption = 1,
    ) -> None:
        """Comprueba la instalación, la cache y, opcionalmente, las fuentes."""
        state = state_of(ctx)
        state.page = page
        emit(
            lambda: doctor.run(state, check=check, full=full, audit=audit),
            state,
            output_format,
            fields,
        )

    @app.command("sources")
    def sources_cmd(
        ctx: typer.Context,
        check: Annotated[
            bool, typer.Option("--check", help="Comprueba que las fuentes responden.")
        ] = False,
        full: Annotated[
            bool, typer.Option("--full", help="Incluye también el fichero grande de cargadores.")
        ] = False,
        output_format: Annotated[
            str | None, typer.Option("--format", help="json (defecto), table, text o geojson.")
        ] = None,
        fields: Annotated[
            str | None, typer.Option("--fields", help="Columnas para --format table.")
        ] = None,
        page: PageOption = 1,
    ) -> None:
        """Lista las fuentes, sus URLs y su estado."""
        state = state_of(ctx)
        state.page = page
        listing = sources.describe()
        fmt = output_format or state.output_format
        if not check:
            typer.echo(
                views.render_payload(
                    {"sources": listing, "count": len(listing)}, fmt, fields, color=state.color
                )
            )
            return

        results = []
        for item in listing:
            key = str(item["key"])
            if key == "cargadores" and not full:
                results.append({**item, "ok": None, "skipped": "usa --full para descargar 84 MB"})
                continue
            try:
                fetched = state.fetcher.get(
                    str(item["url"]), source=key, ttl=int(str(item["ttl_seconds"]))
                )
                results.append(
                    {
                        **item,
                        "ok": True,
                        "bytes": len(fetched.body),
                        "fetched_at": fetched.meta.get("fetched_at"),
                        "cached": fetched.cached,
                    }
                )
            except DgtError as error:
                results.append({**item, "ok": False, "error": error.to_payload()["error"]})
        ok = all(item.get("ok") is not False for item in results)
        typer.echo(
            views.render_payload(
                {"sources": results, "count": len(results), "ok": ok},
                fmt,
                fields,
                color=state.color,
            )
        )

    @cache_app.command("info")
    def cache_info(ctx: typer.Context) -> None:
        """Entradas de cache, tamaño y antigüedad."""
        state = state_of(ctx)
        entries = state.cache.entries()
        typer.echo(
            render(
                {
                    "cache_dir": str(state.cache.root),
                    "entries": entries,
                    "count": len(entries),
                    "total_bytes": sum(int(item.get("size") or 0) for item in entries),
                }
            )
        )

    @cache_app.command("clear")
    def cache_clear(
        ctx: typer.Context,
        source: Annotated[
            str | None, typer.Option("--source", help="Limpia solo esta fuente (etiqueta, incidencias…).")
        ] = None,
    ) -> None:
        """Borra la cache completa o la de una fuente."""
        state = state_of(ctx)
        removed = state.cache.clear(source)
        typer.echo(render({"removed": removed, "source": source}))

    @app.command()
    def mcp(
        ctx: typer.Context,
    ) -> None:
        """Arranca el servidor MCP por stdio (requiere dgt-cli[mcp])."""
        state = state_of(ctx)
        try:
            from ..mcp import run_server

            run_server(state)
        except ImportError:
            fail(
                UsageError(
                    "falta el SDK de MCP: instala con `uv tool install 'dgt-cli[mcp]'`"
                )
            )

