"""Paneles de mensaje variable: ubicaciones y texto en tiempo real.

La publicación de tiempo real referencia el controlador por id; la de localizaciones usa ese
mismo id en el dispositivo, así que el join es directo.
"""

from __future__ import annotations

from typing import Any

from .. import sources
from ..datex import (
    attr,
    descendants,
    first_descendant,
    parse_xml,
    point_coordinates,
    text,
    text_of,
)
from ..http import Fetcher
from ..normalize import normalize_road, province_matches


def parse_locations(root: Any) -> dict[str, dict[str, Any]]:
    locations: dict[str, dict[str, Any]] = {}
    for device in descendants(root, "device"):
        device_id = attr(device, "id")
        if not device_id:
            continue
        lat, lon = point_coordinates(first_descendant(device, "pointCoordinates"))
        location = first_descendant(device, "pointLocation")
        locations[device_id] = {
            "road": text_of(location, "roadName"),
            "road_destination": text_of(location, "roadDestination"),
            "km": _to_float(text_of(location, "kilometerPoint")),
            "province": text_of(location, "province"),
            "municipality": text_of(location, "municipality"),
            "direction": text_of(location, "tpegDirection"),
            "direction_road": text_of(location, "tpegDirectionRoad"),
            "latitude": lat,
            "longitude": lon,
        }
    return locations


def parse_current(root: Any) -> list[dict[str, Any]]:
    panels: list[dict[str, Any]] = []
    for controller in descendants(root, "vmsControllerStatus"):
        reference = first_descendant(controller, "vmsControllerReference")
        panel_id = attr(reference, "id") if reference is not None else None
        messages = []
        for message in descendants(controller, "vmsMessage"):
            last_set = text_of(message, "timeLastSet")
            lines = []
            for line in descendants(message, "textLine"):
                if len(line) == 0:
                    value = text(line)
                    if value and value not in lines:
                        lines.append(value)
            pictograms = []
            for url in descendants(message, "pictogramDisplayUrl"):
                value = text(url)
                if value and value not in pictograms:
                    pictograms.append(value)
            entry = {
                "text": "\n".join(lines) if lines else None,
                "pictograms": pictograms,
                "last_set": last_set,
            }
            if (lines or pictograms) and entry not in messages:
                messages.append(entry)
        if not messages:
            continue
        messages.sort(key=lambda item: item.get("last_set") or "", reverse=True)
        latest = next((m.get("last_set") for m in messages if m.get("last_set")), None)
        panels.append(
            {
                "id": panel_id,
                "messages": messages,
                "updated_at": latest,
            }
        )
    return panels


def fetch(fetcher: Fetcher) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    loc_source = sources.source("paneles_localizaciones")
    cur_source = sources.source("paneles_tiempo_real")
    loc_fetched = fetcher.get(loc_source.url, source=loc_source.key, ttl=loc_source.ttl)
    cur_fetched = fetcher.get(cur_source.url, source=cur_source.key, ttl=cur_source.ttl)
    locations = parse_locations(parse_xml(loc_fetched.body, source=loc_source.name))
    current = parse_current(parse_xml(cur_fetched.body, source=cur_source.name))

    merged = []
    for panel in current:
        location = locations.get(panel.get("id") or "", {})
        merged.append({**location, **panel})
    return merged, cur_fetched.ref(cur_source.name)


def filter_items(
    items: list[dict[str, Any]],
    *,
    carretera: str | None = None,
    provincia: str | None = None,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    wanted = normalize_road(carretera) if carretera else None
    result = []
    for item in items:
        if wanted and normalize_road(item.get("road") or "") != wanted:
            continue
        if provincia and not province_matches(item.get("province"), provincia):
            continue
        result.append(item)
    result.sort(
        key=lambda item: (
            item.get("road") or "",
            item.get("km") if item.get("km") is not None else 9999,
        )
    )
    return result[:limit] if limit else result


def _to_float(value: str | None) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except ValueError:
        return None
