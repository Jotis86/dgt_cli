"""Información fija de la red: tramos de riesgo para motos y Camino de Santiago."""

from __future__ import annotations

import re
from typing import Any

from .. import sources
from ..datex import (
    attr,
    descendants,
    descriptor_values,
    first_descendant,
    parse_xml,
    point_coordinates,
    text_of,
    to_float,
    values,
)
from ..http import Fetcher
from ..normalize import normalize_road, province_matches


def _administrative_area(elem: Any) -> str | None:
    for other in descendants(elem, "otherName"):
        kind = text_of(other, "tpegOtherPointDescriptorType")
        if kind == "administrativeAreaName":
            joined = " ".join(descriptor_values(other))
            if joined:
                return joined
    return None


def parse_motos(root: Any) -> list[dict[str, Any]]:
    items = []
    for location in descendants(root, "predefinedLocationReference"):
        identifier = attr(location, "id")
        if not identifier:
            continue
        body = first_descendant(location, "location")
        if body is None:
            continue
        parts = identifier.split("_")
        province = parts[0] if parts else None
        road = parts[1] if len(parts) > 1 else None
        km = to_float(parts[2]) if len(parts) > 2 else None
        if km is not None:
            km = round(km / 1000, 3)
        lat, lon = point_coordinates(first_descendant(body, "pointCoordinates"))
        area = _administrative_area(body) or province
        items.append(
            {
                "id": identifier,
                "province": area,
                "road": road or text_of(body, "roadName"),
                "km": km,
                "length_m": to_float(text_of(body, "lengthAffected")),
                "direction": text_of(body, "tpegDirection"),
                "latitude": lat,
                "longitude": lon,
            }
        )
    return items


def parse_camino(root: Any) -> list[dict[str, Any]]:
    items = []
    for itinerary in descendants(root, "predefinedLocationReference"):
        itinerary_id = attr(itinerary, "id")
        for location in descendants(itinerary, "predefinedLocation"):
            identifier = attr(location, "id")
            if not identifier:
                continue
            external = text_of(location, "externalLocationCode")
            stage = None
            km = None
            if external:
                bits = external.split("_", 2)
                if len(bits) >= 2:
                    stage = bits[1].strip()
            marker = re.search(r"\((\d+)\+(\d+)\)", identifier)
            if marker:
                km = round(int(marker.group(1)) + int(marker.group(2)) / 1000, 3)
            description = " ".join(values(first_descendant(location, "locationDescription")))
            area = " ".join(values(first_descendant(location, "administrativeAreaOfPoint")))
            lat, lon = point_coordinates(first_descendant(location, "pointCoordinates"))
            distance = to_float(text_of(location, "distanceAlong"))
            items.append(
                {
                    "id": identifier,
                    "itinerary": itinerary_id,
                    "stage": stage,
                    "description": description or None,
                    "province": area or None,
                    "road": text_of(location, "roadName"),
                    "km": km,
                    "distance_along_m": distance,
                    "latitude": lat,
                    "longitude": lon,
                }
            )
    return items


def fetch_motos(fetcher: Fetcher) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    source = sources.source("tramos_motos")
    fetched = fetcher.get(source.url, source=source.key, ttl=source.ttl)
    return parse_motos(parse_xml(fetched.body, source=source.name)), fetched.ref(source.name)


def fetch_camino(fetcher: Fetcher) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    source = sources.source("camino")
    fetched = fetcher.get(source.url, source=source.key, ttl=source.ttl)
    return parse_camino(parse_xml(fetched.body, source=source.name)), fetched.ref(source.name)


def filter_sections(
    items: list[dict[str, Any]],
    *,
    carretera: str | None = None,
    provincia: str | None = None,
    tramo: str | None = None,
) -> list[dict[str, Any]]:
    from ..normalize import norm_text

    wanted = normalize_road(carretera) if carretera else None
    needle = norm_text(tramo) if tramo else None
    result = []
    for item in items:
        if wanted and normalize_road(item.get("road") or "") != wanted:
            continue
        if provincia and not province_matches(item.get("province"), provincia):
            continue
        if needle:
            haystack = norm_text(
                " ".join(
                    str(item.get(key) or "")
                    for key in ("description", "stage", "road", "province", "itinerary")
                )
            )
            if needle not in haystack:
                continue
        result.append(item)
    result.sort(
        key=lambda item: (
            item.get("province") or "",
            item.get("road") or "",
            item.get("km") if item.get("km") is not None else 9999,
        )
    )
    return result
