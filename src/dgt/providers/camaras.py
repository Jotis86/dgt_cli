"""Cámaras de la DGT: ubicación y URL de la imagen actual."""

from __future__ import annotations

from typing import Any

from .. import sources
from ..datex import attr, descendants, first_descendant, parse_xml, point_coordinates, text_of
from ..http import Fetcher
from ..normalize import normalize_road, province_matches


def parse(root: Any) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for device in descendants(root, "device"):
        kind = text_of(device, "typeOfDevice")
        if kind and kind.casefold() != "camera":
            continue
        lat, lon = point_coordinates(first_descendant(device, "pointCoordinates"))
        location = first_descendant(device, "pointLocation")
        items.append(
            {
                "id": attr(device, "id"),
                "road": text_of(location, "roadName"),
                "road_destination": text_of(location, "roadDestination"),
                "km": _km(location),
                "province": text_of(location, "province"),
                "municipality": text_of(location, "municipality"),
                "direction": text_of(location, "tpegDirection"),
                "direction_road": text_of(location, "tpegDirectionRoad"),
                "latitude": lat,
                "longitude": lon,
                "image_url": text_of(device, "deviceUrl"),
                "updated_at": text_of(device, "lastUpdateOfDeviceInformation"),
            }
        )
    return items


def _km(location: Any) -> float | None:
    value = text_of(location, "kilometerPoint")
    if value is None:
        return None
    try:
        return float(value)
    except ValueError:
        return None


def fetch(fetcher: Fetcher) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    source = sources.source("camaras")
    fetched = fetcher.get(source.url, source=source.key, ttl=source.ttl)
    root = parse_xml(fetched.body, source=source.name)
    return parse(root), fetched.ref(source.name)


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
