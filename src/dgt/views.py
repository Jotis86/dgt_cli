"""Salidas humanas para terminal: tablas, texto y panel de inicio.

El JSON sigue siendo el formato por defecto. `--format table` y `--format text` son ayudas
para leer el resultado a mano; nunca cambian los datos, solo su presentación.
"""

from __future__ import annotations

import os
import shutil
from typing import Any, Callable

from .errors import UsageError
from .normalize import norm_text
from .output import render

Getter = str | Callable[[dict[str, Any]], Any]
Column = tuple[str, str, Getter]
Spec = tuple[str, str, list[Column]]


def _get(item: dict[str, Any], key: str) -> Any:
    current: Any = item
    for part in key.split("."):
        if not isinstance(current, dict):
            return None
        current = current.get(part)
    return current


def _value(item: dict[str, Any], getter: Getter) -> Any:
    return getter(item) if callable(getter) else _get(item, getter)


LABEL_ORDER = {"0": 0, "ECO": 1, "C": 2, "B": 3, "none": 4}


def _zone_labels(item: dict[str, Any], key: str) -> str:
    labels = {
        label
        for rule in item.get("rules", [])
        for label in (rule.get(key) or [])
    }
    curated = item.get("curated") or {}
    labels |= set(curated.get(key) or [])
    return ", ".join(sorted(labels, key=lambda value: LABEL_ORDER.get(value, 9))) or "—"


def _panel_text(item: dict[str, Any]) -> str:
    messages = item.get("messages") or []
    if not messages:
        return "—"
    return messages[0].get("text") or "—"


def _charger_power(item: dict[str, Any]) -> str:
    power = item.get("max_power_kw")
    return f"{power:g} kW" if isinstance(power, (int, float)) else "—"


def _chargers(item: dict[str, Any]) -> str:
    return ", ".join(item.get("connector_types") or []) or "—"


def _result_label(item: dict[str, Any]) -> str:
    if item.get("error"):
        return item["error"].get("type", "error")
    return item.get("label") or "sin distintivo"


def _result_error(item: dict[str, Any]) -> str:
    return (item.get("error") or {}).get("message", "")


def _source_status(item: dict[str, Any]) -> str:
    if "ok" not in item:
        return "sin comprobar"
    if item.get("ok") is True:
        return "ok"
    if item.get("ok") is False:
        return "falla"
    return "omitida"


def _check_status(item: dict[str, Any]) -> str:
    return "ok" if item.get("ok") else "falla"


MAX_ROWS = {
    "zones": 100,
    "rows": 100,
    "results": 100,
    "cities": 50,
    "sources": 50,
    "checks": 50,
}
DEFAULT_ROWS = 20


COLUMNS: dict[str, Spec] = {
    "incidents": (
        "incidencias",
        "incidents",
        [
            ("category", "tipo", "category"),
            ("road", "vía", "road"),
            ("km", "km", "km"),
            ("province", "provincia", "province"),
            ("started_at", "inicio", "started_at"),
            ("description", "detalle", "description"),
        ],
    ),
    "vehicles": (
        "vehículos",
        "vehicles",
        [
            ("kind", "tipo", "kind"),
            ("road", "vía", "road"),
            ("km", "km", "km"),
            ("province", "provincia", "province"),
            ("started_at", "inicio", "started_at"),
            ("description", "detalle", "description"),
        ],
    ),
    "cameras": (
        "cámaras",
        "cameras",
        [
            ("road", "vía", "road"),
            ("km", "km", "km"),
            ("province", "provincia", "province"),
            ("image_url", "imagen", "image_url"),
        ],
    ),
    "panels": (
        "paneles",
        "panels",
        [
            ("road", "vía", "road"),
            ("km", "km", "km"),
            ("province", "provincia", "province"),
            ("text", "mensaje", _panel_text),
        ],
    ),
    "radars": (
        "radares",
        "radars",
        [
            ("kind", "tipo", "kind"),
            ("road", "vía", "road"),
            ("km", "km", "km"),
            ("province", "provincia", "province"),
            ("direction", "sentido", "direction"),
        ],
    ),
    "sections": (
        "tramos",
        "sections",
        [
            ("road", "vía", "road"),
            ("km", "km", "km"),
            ("province", "provincia", "province"),
            ("length_m", "longitud m", "length_m"),
        ],
    ),
    "crossings": (
        "cruces",
        "crossings",
        [
            ("road", "vía", "road"),
            ("km", "km", "km"),
            ("province", "provincia", "province"),
            ("stage", "etapa", "stage"),
            ("description", "cruce", "description"),
        ],
    ),
    "chargers": (
        "cargadores",
        "chargers",
        [
            ("name", "nombre", "name"),
            ("municipality", "municipio", "municipality"),
            ("power", "potencia", _charger_power),
            ("connectors", "conectores", _chargers),
            ("distance_km", "distancia km", "distance_km"),
        ],
    ),
    "segments": (
        "límites",
        "segments",
        [
            ("road", "vía", "road"),
            ("direction", "sentido", "direction"),
            ("from_m", "desde m", "from_m"),
            ("to_m", "hasta m", "to_m"),
            ("limit_kmh", "km/h", "limit_kmh"),
            ("action", "acción", "action"),
        ],
    ),
    "zones": (
        "zonas",
        "zones",
        [
            ("name", "zona", "name"),
            ("allowed", "permite", lambda item: _zone_labels(item, "allowed_labels")),
            ("banned", "prohíbe", lambda item: _zone_labels(item, "banned_labels")),
            ("polygons", "polígonos", "polygon_count"),
            ("confidence", "confianza", "confidence"),
        ],
    ),
    "results": (
        "matrículas",
        "results",
        [
            ("plate", "matrícula", "plate"),
            ("label", "etiqueta", _result_label),
            ("message", "detalle", _result_error),
        ],
    ),
    "rows": (
        "reglas ZBE",
        "rows",
        [
            ("city", "ciudad", "city"),
            ("zone", "zona", "zone"),
            ("allowed", "permite", "allowed"),
            ("banned", "prohíbe", "banned"),
            ("confidence", "confianza", "confidence"),
        ],
    ),
    "cities": (
        "ciudades",
        "cities",
        [
            ("name", "ciudad", "name"),
            ("slug", "slug", "slug"),
        ],
    ),
    "sources": (
        "fuentes",
        "sources",
        [
            ("key", "clave", "key"),
            ("name", "nombre", "name"),
            ("status", "estado", _source_status),
            ("ttl_seconds", "ttl s", "ttl_seconds"),
        ],
    ),
    "checks": (
        "comprobaciones",
        "checks",
        [
            ("name", "comprobación", "name"),
            ("status", "estado", _check_status),
            ("detail", "detalle", "detail"),
        ],
    ),
}


def _use_color(explicit: bool | None) -> bool:
    if explicit is False or os.environ.get("NO_COLOR"):
        return False
    return True


def _fmt(value: Any, limit: int = 52) -> str:
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "sí" if value else "no"
    text = " · ".join(str(value).replace("\r", "").splitlines())
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _select_columns(spec: Spec, fields: str | None) -> list[Column]:
    columns = spec[2]
    if not fields:
        return columns
    wanted = [norm_text(part) for part in fields.split(",") if part.strip()]
    selected = []
    for key, label, getter in columns:
        if norm_text(key) in wanted or norm_text(label) in wanted:
            selected.append((key, label, getter))
    if not selected:
        raise UsageError(
            f"ninguna columna coincide con {fields!r}; disponibles: "
            + ", ".join(key for key, _, _ in columns)
        )
    return selected


def _table(
    payload: dict[str, Any],
    spec: Spec,
    fields: str | None,
    color: bool,
    page: int = 1,
) -> str:
    title, key, columns = spec
    all_items = [item for item in payload.get(key) or [] if isinstance(item, dict)]
    total = len(all_items)
    limit = MAX_ROWS.get(key, DEFAULT_ROWS)
    pages = max(1, (total + limit - 1) // limit)
    if page < 1:
        raise UsageError("--page debe ser mayor que 0")
    page = min(page, pages)
    start = (page - 1) * limit
    items = all_items[start : start + limit]
    columns = _select_columns(spec, fields)
    rows = [[_fmt(_value(item, getter)) for _, _, getter in columns] for item in items]
    widths = [
        min(52, max(len(label), *(len(row[index]) for row in rows)))
        if rows
        else len(label)
        for index, (_, label, _) in enumerate(columns)
    ]
    header = "  ".join(label.ljust(widths[index]) for index, (_, label, _) in enumerate(columns))
    page_note = f" (página {page}/{pages})" if pages > 1 else ""
    lines = [f"# {total} {title}{page_note}"]
    if color:
        lines.append("\033[1m" + header + "\033[0m")
    else:
        lines.append(header)
    lines.append("  ".join("-" * width for width in widths))
    for row in rows:
        lines.append("  ".join(cell.ljust(widths[index]) for index, cell in enumerate(row)))
    if pages > 1:
        lines.append(f"página {page}/{pages}; usa --page N para moverte")
    return "\n".join(lines)


def render_table(
    payload: dict[str, Any],
    fields: str | None = None,
    *,
    color: bool | None = None,
    page: int = 1,
) -> str:
    if "answer" in payload or "center" in payload or ("plate" in payload and "label" in payload):
        return render_text(payload, color=color)
    if "checks" in payload and "version" in payload:
        return _table(payload, COLUMNS["checks"], fields, _use_color(color), page)
    candidates = [
        (key, spec)
        for key, spec in COLUMNS.items()
        if isinstance(payload.get(key), list)
    ]
    for key, spec in candidates:
        if payload.get(key):
            return _table(payload, spec, fields, _use_color(color), page)
    if candidates:
        key, spec = candidates[0]
        return _table(payload, spec, fields, _use_color(color), page)
    return render_text(payload, color=color)


def render_text(payload: dict[str, Any], *, color: bool | None = None) -> str:
    if "answer" in payload and "zones" in payload:
        return _text_can_enter(payload, color=_use_color(color))
    if "plate" in payload and "label" in payload:
        label = payload.get("label_name") or "Sin distintivo"
        return f"{payload['plate']}: {label}"
    if "checks" in payload:
        return _text_doctor(payload)
    if "roads" in payload and "summary" in payload:
        return _text_viaje(payload)
    if "center" in payload and "counts" in payload:
        return _text_cerca(payload)
    if "cities" in payload and "rows" in payload:
        return _text_zbe_all(payload)
    if "error" in payload:
        return render(payload)
    return render(payload)


def _text_can_enter(payload: dict[str, Any], *, color: bool) -> str:
    label = (payload.get("vehicle") or {}).get("label") or "sin distintivo"
    lines = [
        f"{payload.get('city')} — etiqueta {label} — {payload.get('answer')}",
    ]
    for zone in payload.get("zones") or []:
        verdict = zone.get("can_enter")
        mark = "sí" if verdict is True else "no" if verdict is False else "?"
        lines.append(f"- {zone.get('name')}: {mark} — {zone.get('reason')}")
    if payload.get("holiday"):
        lines.append("Hoy es festivo: se ha aplicado el calendario de festivos.")
    if payload.get("disclaimer"):
        lines.append(payload["disclaimer"])
    return "\n".join(lines)


def _text_doctor(payload: dict[str, Any]) -> str:
    lines = [f"dgt {payload.get('version')} — {'ok' if payload.get('ok') else 'revisar'}"]
    for check in payload.get("checks") or []:
        mark = "ok" if check.get("ok") else "falla"
        lines.append(f"- {check.get('name')}: {mark} — {check.get('detail')}")
    return "\n".join(lines)


def _text_zbe_all(payload: dict[str, Any]) -> str:
    lines = [f"{payload.get('count', 0)} ciudades con ZBE publicada"]
    for city in payload.get("cities") or []:
        for zone in city.get("zones") or []:
            lines.append(
                f"- {city.get('city')} · {zone.get('name')}: "
                f"permite {', '.join(zone.get('allowed_labels') or []) or '—'}; "
                f"prohíbe {', '.join(zone.get('banned_labels') or []) or '—'}"
            )
    if payload.get("error_count"):
        lines.append(f"{payload['error_count']} ciudades no se pudieron leer")
    return "\n".join(lines)


def _text_cerca(payload: dict[str, Any]) -> str:
    center = payload.get("center") or {}
    counts = payload.get("counts") or {}
    names = {
        "incidents": "incidencias",
        "cameras": "cámaras",
        "radars": "radares",
        "chargers": "cargadores",
    }
    lines = [
        f"Radio {payload.get('radius_km')} km de {center.get('latitude')}, {center.get('longitude')}",
        ", ".join(f"{value} {names.get(key, key)}" for key, value in counts.items()),
    ]
    for key, label in (
        ("incidents", "incidencia"),
        ("cameras", "cámara"),
        ("radars", "radar"),
        ("chargers", "cargador"),
    ):
        for item in (payload.get(key) or [])[:8]:
            detail = item.get("road") or item.get("name") or ""
            km = f" km {item['km']}" if item.get("km") is not None else ""
            distance = item.get("distance_km")
            lines.append(
                f"- {label}: {detail}{km} ({distance} km)"
            )
    return "\n".join(lines)


def _text_viaje(payload: dict[str, Any]) -> str:
    summary = payload.get("summary") or {}
    lines = [
        f"Ruta {' → '.join(payload.get('route') or [])}",
        (
            f"{summary.get('incidents', 0)} incidencias, {summary.get('works', 0)} obras, "
            f"{summary.get('v16', 0)} V16, {summary.get('assistance', 0)} grúas, "
            f"{summary.get('radars', 0)} radares, {summary.get('cameras', 0)} cámaras, "
            f"{summary.get('panels', 0)} paneles"
        ),
    ]
    names = {
        "incidents": "incidencias",
        "works": "obras",
        "v16": "V16",
        "assistance": "grúas",
        "radars": "radares",
        "cameras": "cámaras",
        "panels": "paneles",
    }
    for road, data in (payload.get("roads") or {}).items():
        counts = ", ".join(
            f"{len(value)} {names.get(key, key)}" for key, value in data.items()
        )
        lines.append(f"- {road}: {counts}")
    return "\n".join(lines)


def dashboard(state: Any) -> str:
    entries = state.cache.entries()
    total = sum(int(item.get("size") or 0) for item in entries)
    last = max(
        (entry.get("fetched_at") for entry in entries if entry.get("fetched_at")),
        default="sin datos",
    )
    return "\n".join(
        [
            "dgt — datos públicos de la DGT",
            f"cache: {state.cache.root} ({len(entries)} entradas, {total / 1024 / 1024:.1f} MB)",
            f"última descarga: {last}",
            "",
            "Ejemplos:",
            "  dgt etiqueta 1234ABC",
            "  dgt incidencias --carretera AP-9",
            "  dgt puedo-entrar 1234ABC --ciudad madrid",
            "  dgt viaje --ruta AP-9,A-52",
            "",
            "dgt --help para ver todos los comandos.",
        ]
    )


def render_payload(
    payload: Any,
    fmt: str = "json",
    fields: str | None = None,
    *,
    color: bool | None = None,
    page: int = 1,
) -> str:
    if fmt in (None, "json"):
        return render(payload)
    if not isinstance(payload, dict):
        return render(payload)
    if fmt == "table":
        return render_table(payload, fields, color=color, page=page)
    if fmt == "text":
        return render_text(payload, color=color)
    if fmt == "geojson":
        from . import geojson

        return geojson.render(payload)
    raise UsageError("--format debe ser json, table, text o geojson")


def terminal_width() -> int:
    return shutil.get_terminal_size((100, 24)).columns
