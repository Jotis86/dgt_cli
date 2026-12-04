"""Límites de velocidad publicados en el NAP (TN-ITS, no DATEX)."""

from __future__ import annotations

from typing import Any
from xml.etree import ElementTree as ET

from .. import sources
from ..datex import (
    attr,
    child_text,
    descendants,
    first_descendant,
    parse_xml,
    text,
    text_of,
    to_float,
)
from ..errors import UsageError
from ..http import Fetcher
from ..normalize import normalize_road

_DIRECTIONS = {
    "increasing": "increasing",
    "decreasing": "decreasing",
    "both": "both",
    "unknown": "unknown",
    "creciente": "increasing",
    "decreciente": "decreasing",
    "ambos": "both",
    "desconocido": "unknown",
}


def _direction(value: str | None) -> str:
    return _DIRECTIONS.get((value or "").strip().casefold(), "unknown")


def _speed(properties: ET.Element | None) -> float | None:
    if properties is None:
        return None
    measure = first_descendant(properties, "measure")
    if measure is None:
        return None
    value = to_float(text(measure))
    if value is None:
        return None
    unit = (attr(measure, "uom") or "kmph").casefold()
    if unit in ("mph", "mi/h"):
        value *= 1.609344
    return round(value, 1)


def parse(root: ET.Element, *, include_removed: bool = False) -> list[dict[str, Any]]:
    items = []
    for feature in descendants(root, "GenericSafetyFeature"):
        feature_type = child_text(feature, "type")
        if feature_type and feature_type.casefold() != "speedlimit":
            continue
        update = first_descendant(feature, "UpdateInfo")
        action = text_of(update, "type") or "Add"
        if action.casefold() == "remove" and not include_removed:
            continue
        reference = first_descendant(feature, "SimpleLinearReference")
        if reference is None:
            continue
        road = text_of(reference, "road")
        if not road:
            continue
        speed = _speed(first_descendant(feature, "SafetyFeaturePropertyValue"))
        if speed is None:
            continue
        provider = text_of(first_descendant(feature, "SafetyFeatureId"), "providerId")
        items.append(
            {
                "id": attr(feature, "id"),
                "road": road,
                "direction": _direction(text_of(reference, "applicableDirection")),
                "from_m": to_float(text_of(reference, "fromPosition")),
                "to_m": to_float(text_of(reference, "toPosition")),
                "limit_kmh": speed,
                "action": action,
                "caracter": text_of(reference, "caracter"),
                "provider": provider,
            }
        )
    return items


def fetch(fetcher: Fetcher) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    source = sources.source("limites")
    fetched = fetcher.get(source.url, source=source.key, ttl=source.ttl)
    root = parse_xml(fetched.body, source=source.name)
    return parse(root, include_removed=True), fetched.ref(source.name)


def filter_items(
    items: list[dict[str, Any]],
    *,
    carretera: str | None = None,
    sentido: str | None = None,
    include_removed: bool = False,
) -> list[dict[str, Any]]:
    wanted = normalize_road(carretera) if carretera else None
    direction = None
    if sentido:
        direction = _DIRECTIONS.get(sentido.strip().casefold())
        if direction is None:
            raise UsageError(
                "--sentido debe ser increasing, decreasing, both o unknown"
            )
    result = []
    for item in items:
        if item.get("action", "").casefold() == "remove" and not include_removed:
            continue
        if wanted and normalize_road(item.get("road") or "") != wanted:
            continue
        if direction and item.get("direction") != direction:
            continue
        result.append(item)
    result.sort(
        key=lambda item: (
            item.get("road") or "",
            item.get("direction") or "",
            item.get("from_m") if item.get("from_m") is not None else 999999,
        )
    )
    return result


def empty_note(
    items: list[dict[str, Any]], selected: list[dict[str, Any]], carretera: str | None
) -> str | None:
    """Aviso para que una lista vacía no se lea como «esta vía no tiene límite»."""
    if selected or not carretera:
        return None
    road = normalize_road(carretera)
    if any(normalize_road(item.get("road") or "") == road for item in items):
        return f"No hay tramos de {road} con esos filtros."
    return (
        f"El fichero de la DGT no incluye límites de {road}. "
        "No significa que la vía no tenga límite de velocidad."
    )
