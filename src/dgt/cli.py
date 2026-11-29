"""`dgt` CLI. JSON en stdout; errores como {"error": {...}} en stderr.

Códigos de salida: 0 éxito, 1 interno, 2 uso, 4 no encontrado, 5 fuente no disponible, 7 API
cambiada. `puedo-entrar` responde "no" con código 0: es una respuesta válida, no un error.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any, NoReturn

import typer

from . import config, doctor, geo, holidays, sources, views
from .cache import Cache
from .errors import (
    DgtError,
    InternalError,
    NotFoundError,
    UsageError,
)
from .http import Fetcher
from .normalize import clamp_limit
from .output import render, render_error
from .providers import camaras, cargadores, etiqueta, incidencias, paneles, radares, ubicaciones
from .providers import cerca as cerca_provider
from .providers import viaje as viaje_provider
from .providers import watch as watch_provider
from .providers import zbe as zbe_provider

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


@dataclass
class State:
    cache: Cache
    refresh: bool = False
    offline: bool = False
    timeout: float = config.TIMEOUT_SECONDS
    output_format: str = "json"
    fields: str | None = None
    color: bool = True
    page: int = 1
    _fetcher: Fetcher | None = field(default=None, repr=False)

    @property
    def fetcher(self) -> Fetcher:
        if self._fetcher is None:
            self._fetcher = Fetcher(
                self.cache,
                refresh=self.refresh,
                offline=self.offline,
                timeout=self.timeout,
            )
        return self._fetcher


def _fail(error: DgtError) -> NoReturn:
    typer.echo(render_error(error), err=True)
    raise typer.Exit(error.exit_code)


def _emit(
    produce: Callable[[], Any],
    state: State | None = None,
    fmt: str | None = None,
    fields: str | None = None,
) -> Any:
    try:
        payload = produce()
        text = views.render_payload(
            payload,
            fmt or (state.output_format if state else "json"),
            fields or (state.fields if state else None),
            color=(state.color if state else None),
            page=(state.page if state else 1),
        )
    except (typer.Exit, typer.Abort):
        raise
    except DgtError as error:
        _fail(error)
    except Exception as exc:  # noqa: BLE001 - no filtrar valores de la respuesta
        _fail(InternalError(f"error interno inesperado: {type(exc).__name__}"))
    typer.echo(text)
    return payload


def _check(action: Callable[[], Any]) -> Any:
    try:
        return action()
    except DgtError as error:
        _fail(error)


def _produce(produce: Callable[[], Any]) -> Any:
    """Como _emit, pero sin escribir el resultado (para comandos con --out)."""
    try:
        return produce()
    except (typer.Exit, typer.Abort):
        raise
    except DgtError as error:
        _fail(error)
    except Exception as exc:  # noqa: BLE001
        _fail(InternalError(f"error interno inesperado: {type(exc).__name__}"))


def _state(ctx: typer.Context) -> State:
    return ctx.obj


def _progress(label: str):
    seen = {"shown": False, "mb": -1}

    def callback(total: int) -> None:
        seen["shown"] = True
        megabyte = total // (1024 * 1024)
        if megabyte == seen["mb"]:
            return
        seen["mb"] = megabyte
        typer.echo(f"\r{label}: {total / 1024 / 1024:.1f} MB", err=True, nl=False)

    return callback, seen


def _print_version(value: bool) -> None:
    if value:
        from . import package_version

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
        typer.Option("--format", help="json (defecto), table o text."),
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
    if output_format is not None and output_format not in ("json", "table", "text"):
        _fail(UsageError("--format debe ser json, table o text"))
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


# ---------------------------------------------------------------------- etiqueta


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
) -> None:
    """Etiqueta ambiental (0, ECO, C, B o sin distintivo) de una o varias matrículas."""
    if matricula and file:
        _fail(UsageError("usa una matrícula o --file, no ambos"))
    if not matricula and not file:
        _fail(UsageError("indica una matrícula o --file"))
    state = _state(ctx)
    fmt = output_format or state.output_format
    if fmt not in ("json", "csv", "table", "text"):
        _fail(UsageError("--format debe ser json, csv, table o text"))

    if file:
        plates = _check(lambda: _read_plates(file.expanduser()))
        payload = _produce(
            lambda: etiqueta.fetch_many(state.fetcher, plates, workers=workers)
        )
        if fmt == "csv":
            text = etiqueta.to_csv(payload)
        else:
            text = views.render_payload(payload, fmt, fields, color=state.color)
        if out:
            _write(out, text if text.endswith("\n") else text + "\n")
            typer.echo(render({"written": str(out), "count": payload["count"]}))
        else:
            typer.echo(text, nl=not text.endswith("\n"))
        return

    payload = _produce(lambda: etiqueta.fetch(state.fetcher, matricula or ""))
    if fmt == "csv":
        text = etiqueta.to_csv({"results": [payload], "count": 1})
    else:
        text = views.render_payload(payload, fmt, fields, color=state.color)
    if out:
        _write(out, text if text.endswith("\n") else text + "\n")
        typer.echo(render({"written": str(out), "count": 1}))
    else:
        typer.echo(text, nl=not text.endswith("\n"))


def _write(path: Path, text: str) -> None:
    target = path.expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


# ---------------------------------------------------------------------- tráfico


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
        str | None, typer.Option("--format", help="json (defecto), table o text.")
    ] = None,
    fields: Annotated[
        str | None, typer.Option("--fields", help="Columnas para --format table.")
    ] = None,
) -> None:
    """Accidentes, obras, retenciones, cortes y meteorología en tiempo real."""
    state = _state(ctx)
    maximum = (
        _check(lambda: clamp_limit(limit, default=5000, maximum=5000))
        if limit is not None
        else None
    )
    keys = _sources(fuente)
    since = _check(lambda: incidencias.parse_since(desde))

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

    _emit(operation, state, output_format, fields)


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
                _fail(UsageError("--fuente debe ser dgt, sct, gv o todas"))
            if key not in keys:
                keys.append(key)
    return keys


@app.command()
def v16(
    ctx: typer.Context,
    provincia: Annotated[str | None, typer.Option("--provincia")] = None,
    carretera: Annotated[str | None, typer.Option("--carretera")] = None,
    output_format: Annotated[
        str | None, typer.Option("--format", help="json (defecto), table o text.")
    ] = None,
    fields: Annotated[
        str | None, typer.Option("--fields", help="Columnas para --format table.")
    ] = None,

) -> None:
    """Vehículos parados con la baliza V16 encendida (registros V16_ del feed DATEX)."""
    state = _state(ctx)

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

    _emit(operation, state, output_format, fields)


@app.command()
def asistencia(
    ctx: typer.Context,
    provincia: Annotated[str | None, typer.Option("--provincia")] = None,
    carretera: Annotated[str | None, typer.Option("--carretera")] = None,
    output_format: Annotated[
        str | None, typer.Option("--format", help="json (defecto), table o text.")
    ] = None,
    fields: Annotated[
        str | None, typer.Option("--fields", help="Columnas para --format table.")
    ] = None,

) -> None:
    """Vehículos de asistencia en carretera (grúas, registros GRU_ del feed DATEX)."""
    state = _state(ctx)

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

    _emit(operation, state, output_format, fields)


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
        str | None, typer.Option("--format", help="json (defecto), table o text.")
    ] = None,
    fields: Annotated[
        str | None, typer.Option("--fields", help="Columnas para --format table.")
    ] = None,
) -> None:
    """Cámaras de la DGT con el enlace a la imagen actual."""
    state = _state(ctx)
    maximum = (
        _check(lambda: clamp_limit(limit, default=5000, maximum=5000))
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

    _emit(operation, state, output_format, fields)


@app.command("paneles")
def paneles_cmd(
    ctx: typer.Context,
    carretera: Annotated[str | None, typer.Option("--carretera")] = None,
    provincia: Annotated[str | None, typer.Option("--provincia")] = None,
    limit: Annotated[int | None, typer.Option("--limit")] = None,
    output_format: Annotated[
        str | None, typer.Option("--format", help="json (defecto), table o text.")
    ] = None,
    fields: Annotated[
        str | None, typer.Option("--fields", help="Columnas para --format table.")
    ] = None,

) -> None:
    """Lo que dicen ahora los paneles luminosos, con su ubicación."""
    state = _state(ctx)
    maximum = (
        _check(lambda: clamp_limit(limit, default=5000, maximum=5000))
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

    _emit(operation, state, output_format, fields)


# ---------------------------------------------------------------------- red fija


@app.command("radares")
def radares_cmd(
    ctx: typer.Context,
    carretera: Annotated[str | None, typer.Option("--carretera")] = None,
    provincia: Annotated[str | None, typer.Option("--provincia")] = None,
    tipo: Annotated[
        str | None, typer.Option("--tipo", help="cinemometro (fijo) o velocidad-media (CVM).")
    ] = None,
    output_format: Annotated[
        str | None, typer.Option("--format", help="json (defecto), table o text.")
    ] = None,
    fields: Annotated[
        str | None, typer.Option("--fields", help="Columnas para --format table.")
    ] = None,

) -> None:
    """Radares fijos y tramos de velocidad media."""
    state = _state(ctx)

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

    _emit(operation, state, output_format, fields)


@app.command("tramos-motos")
def tramos_motos_cmd(
    ctx: typer.Context,
    provincia: Annotated[str | None, typer.Option("--provincia")] = None,
    carretera: Annotated[str | None, typer.Option("--carretera")] = None,
    output_format: Annotated[
        str | None, typer.Option("--format", help="json (defecto), table o text.")
    ] = None,
    fields: Annotated[
        str | None, typer.Option("--fields", help="Columnas para --format table.")
    ] = None,

) -> None:
    """Tramos de alto riesgo para motoristas."""
    state = _state(ctx)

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

    _emit(operation, state, output_format, fields)


@app.command()
def camino(
    ctx: typer.Context,
    tramo: Annotated[
        str | None, typer.Option("--tramo", help="Texto libre: etapa, cruce, carretera o provincia.")
    ] = None,
    provincia: Annotated[str | None, typer.Option("--provincia")] = None,
    carretera: Annotated[str | None, typer.Option("--carretera")] = None,
    output_format: Annotated[
        str | None, typer.Option("--format", help="json (defecto), table o text.")
    ] = None,
    fields: Annotated[
        str | None, typer.Option("--fields", help="Columnas para --format table.")
    ] = None,

) -> None:
    """Cruces peligrosos del Camino de Santiago."""
    state = _state(ctx)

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

    _emit(operation, state, output_format, fields)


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
        str | None, typer.Option("--format", help="json (defecto), table o text.")
    ] = None,
    fields: Annotated[
        str | None, typer.Option("--fields", help="Columnas para --format table.")
    ] = None,

) -> None:
    """Puntos de recarga para coches eléctricos."""
    state = _state(ctx)
    minimum = _check(lambda: cargadores.validate_power(potencia))
    progress, seen = _progress("cargadores")

    def operation() -> dict[str, Any]:
        items, source = cargadores.fetch(state.fetcher, progress=progress)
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

    _emit(operation, state, output_format, fields)
    if seen["shown"]:
        typer.echo("", err=True)


# ---------------------------------------------------------------------- ZBE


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
        str | None, typer.Option("--format", help="json (defecto), table o text.")
    ] = None,
    fields: Annotated[
        str | None, typer.Option("--fields", help="Columnas para --format table.")
    ] = None,
) -> None:
    """Zonas de Bajas Emisiones y sus reglas publicadas."""
    state = _state(ctx)
    if list_cities:
        def list_operation() -> dict[str, Any]:
            slugs = zbe_provider.index(state.fetcher)
            cities = [{"slug": slug, "name": _city_name(slug)} for slug in slugs]
            return {
                "cities": cities,
                "count": len(cities),
                "source": {"name": "NAP DGT - ZBE", "url": sources.source("zbe_index").url},
            }

        _emit(list_operation, state, output_format, fields)
        return
    if todas:
        city_limit = (
            _check(lambda: clamp_limit(limit, default=46, maximum=46))
            if limit is not None
            else None
        )
        _emit(
            lambda: zbe_provider.all_cities(state.fetcher, limit=city_limit),
            state,
            output_format,
            fields,
        )
        return
    if not ciudad:
        _fail(UsageError("indica una ciudad o usa --list"))

    def operation() -> dict[str, Any]:
        slug, zones, source = zbe_provider.fetch_city(state.fetcher, ciudad)
        if zona:
            from .normalize import norm_text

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

    _emit(operation, state, output_format, fields)


def _city_name(slug: str) -> str:
    from .normalize import humanize_slug

    return humanize_slug(slug)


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
        str | None, typer.Option("--format", help="json (defecto), table o text.")
    ] = None,
    fields: Annotated[
        str | None, typer.Option("--fields", help="Columnas para --format table.")
    ] = None,
) -> None:
    """Junta la etiqueta del vehículo con las reglas de la ZBE y responde sí, no o depende."""
    if not ciudad:
        _fail(UsageError("--ciudad es obligatorio"))
    if (lat is None) != (lon is None):
        _fail(UsageError("--lat y --lon deben ir juntos"))
    if not matricula and not etiqueta_manual:
        _fail(UsageError("indica una matrícula o usa --etiqueta"))
    when = _check(lambda: _parse_at(at))
    state = _state(ctx)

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

    _emit(operation, state, output_format, fields)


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


# ---------------------------------------------------------------------- combinaciones


@app.command()
def viaje(
    ctx: typer.Context,
    ruta: Annotated[
        list[str],
        typer.Option("--ruta", help="Carreteras separadas por comas. Repetible."),
    ],
    output_format: Annotated[
        str | None, typer.Option("--format", help="json (defecto), table o text.")
    ] = None,
    fields: Annotated[
        str | None, typer.Option("--fields", help="Columnas para --format table.")
    ] = None,
) -> None:
    """Incidencias, obras, V16, grúas, radares, cámaras y paneles de toda la ruta."""
    state = _state(ctx)
    _emit(lambda: viaje_provider.build(state.fetcher, ruta), state, output_format, fields)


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
        str | None, typer.Option("--format", help="json (defecto), table o text.")
    ] = None,
    fields: Annotated[
        str | None, typer.Option("--fields", help="Columnas para --format table.")
    ] = None,
) -> None:
    """Incidencias, cámaras, radares y cargadores alrededor de un punto."""
    state = _state(ctx)
    center = _check(lambda: cerca_provider.resolve_center(punto, lat, lon))
    progress, seen = _progress("cargadores")
    _emit(
        lambda: cerca_provider.build(
            state.fetcher,
            lat=center[0],
            lon=center[1],
            radius_km=radio,
            tipo=tipo,
            limit=limit,
            include_chargers=not sin_cargadores,
            progress=progress,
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
    state = _state(ctx)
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


# ---------------------------------------------------------------------- administración


@app.command("doctor")
def doctor_cmd(
    ctx: typer.Context,
    check: Annotated[
        bool, typer.Option("--check", help="Comprueba también que las fuentes responden.")
    ] = False,
    full: Annotated[
        bool, typer.Option("--full", help="Incluye el fichero grande de cargadores.")
    ] = False,
    output_format: Annotated[
        str | None, typer.Option("--format", help="json (defecto), table o text.")
    ] = None,
    fields: Annotated[
        str | None, typer.Option("--fields", help="Columnas para --format table.")
    ] = None,
) -> None:
    """Comprueba la instalación, la cache y, opcionalmente, las fuentes."""
    state = _state(ctx)
    _emit(lambda: doctor.run(state, check=check, full=full), state, output_format, fields)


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
        str | None, typer.Option("--format", help="json (defecto), table o text.")
    ] = None,
    fields: Annotated[
        str | None, typer.Option("--fields", help="Columnas para --format table.")
    ] = None,
) -> None:
    """Lista las fuentes, sus URLs y su estado."""
    state = _state(ctx)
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
    state = _state(ctx)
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
    state = _state(ctx)
    removed = state.cache.clear(source)
    typer.echo(render({"removed": removed, "source": source}))


@app.command()
def mcp(
    ctx: typer.Context,
) -> None:
    """Arranca el servidor MCP por stdio (requiere dgt-cli[mcp])."""
    state = _state(ctx)
    try:
        from .mcp import run_server

        run_server(state)
    except ImportError:
        _fail(
            UsageError(
                "falta el SDK de MCP: instala con `uv tool install 'dgt-cli[mcp]'`"
            )
        )


def _counts(items: Iterable[dict[str, Any]], key: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for item in items:
        value = str(item.get(key) or "desconocido")
        counts[value] = counts.get(value, 0) + 1
    return dict(sorted(counts.items()))


def main() -> None:
    app()
