from __future__ import annotations

import csv
import io
from pathlib import Path
from typing import Annotated

import typer

from .. import config, views
from ..errors import UsageError
from ..output import render
from ..providers import etiqueta
from ..runtime import check, fail, produce, state_of, write

PageOption = Annotated[int, typer.Option("--page", help="Página de la tabla (empieza en 1).")]

def _read_plates(path: Path) -> list[str]:
    try:
        raw = path.read_text("utf-8-sig")
    except OSError as exc:
        raise UsageError(f"no se puede leer {path}: {exc.strerror}") from exc
    if not raw.strip():
        raise UsageError(f"{path} está vacío")
    sample = raw[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    rows = list(csv.reader(io.StringIO(raw), dialect))
    if not rows:
        raise UsageError(f"{path} no contiene filas")
    header = [cell.strip().casefold() for cell in rows[0]]
    index = next(
        (
            position
            for position, cell in enumerate(header)
            if cell in {"matricula", "matrícula", "plate", "placa"}
        ),
        None,
    )
    if index is not None:
        rows = rows[1:]
    else:
        index = 0
    plates = [row[index].strip() for row in rows if len(row) > index and row[index].strip()]
    if not plates:
        raise UsageError(f"{path} no contiene matrículas")
    return plates

def register(app: typer.Typer) -> None:
    @app.command("etiqueta")
    def etiqueta_cmd(
        ctx: typer.Context,
        matricula: Annotated[
            str | None, typer.Argument(help="Matrícula, por ejemplo 1234ABC o M1234AB.")
        ] = None,
        file: Annotated[
            Path | None,
            typer.Option("--file", help="CSV de matrículas (columna matricula o la primera)."),
        ] = None,
        workers: Annotated[
            int,
            typer.Option("--workers", help=f"Consultas simultáneas en lote (1-{config.MAX_WORKERS})."),
        ] = config.DEFAULT_WORKERS,
        output_format: Annotated[
            str | None, typer.Option("--format", help="json (defecto), csv, table o text.")
        ] = None,
        fields: Annotated[
            str | None, typer.Option("--fields", help="Columnas para --format table.")
        ] = None,
        out: Annotated[
            Path | None, typer.Option("--out", help="Escribe el resultado en este fichero.")
        ] = None,
        page: PageOption = 1,
    ) -> None:
        """Etiqueta ambiental (0, ECO, C, B o sin distintivo) de una o varias matrículas."""
        if matricula and file:
            fail(UsageError("usa una matrícula o --file, no ambos"))
        if not matricula and not file:
            fail(UsageError("indica una matrícula o --file"))
        state = state_of(ctx)
        state.page = page
        fmt = output_format or state.output_format
        if fmt not in ("json", "csv", "table", "text"):
            fail(UsageError("--format debe ser json, csv, table o text"))

        if file:
            plates = check(lambda: _read_plates(file.expanduser()))
            payload = produce(
                lambda: etiqueta.fetch_many(state.fetcher, plates, workers=workers)
            )
            if fmt == "csv":
                text = etiqueta.to_csv(payload)
            else:
                text = views.render_payload(payload, fmt, fields, color=state.color)
            if out:
                write(out, text if text.endswith("\n") else text + "\n")
                typer.echo(render({"written": str(out), "count": payload["count"]}))
            else:
                typer.echo(text, nl=not text.endswith("\n"))
            return

        payload = produce(lambda: etiqueta.fetch(state.fetcher, matricula or ""))
        if fmt == "csv":
            text = etiqueta.to_csv({"results": [payload], "count": 1})
        else:
            text = views.render_payload(payload, fmt, fields, color=state.color)
        if out:
            write(out, text if text.endswith("\n") else text + "\n")
            typer.echo(render({"written": str(out), "count": 1}))
        else:
            typer.echo(text, nl=not text.endswith("\n"))

