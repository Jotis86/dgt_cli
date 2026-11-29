"""Radares fijos (DATEX 1.0) del NAP.

Ojo: este feed no usa DATEX 3. El identificador distingue cabinas de cinemómetro
(CABINACINEMOMETRO) de los tramos de velocidad media (CVM).
"""

from __future__ import annotations

from typing import Any

from .. import sources
from ..datex import (
    attr,
    child,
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


def _kind(identifier: str | None) -> str:
    value = (identifier or "").upper()
    if "CABINACINEMOMETRO" in value:
        return "cinemometro"
    if "_CVM_" in value or value.endswith("_CVM") or "CVM" in value:
        return "velocidad_media"
    return "otro"


def parse(root: Any) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    for location in descendants(root, "predefinedLocation"):
        identifier = attr(location, "id")
        if not identifier or identifier in seen:
            continue
        seen.add(identifier)
        inner = child(location, "predefinedLocation")
        body = inner if inner is not None else location
        point = first_descendant(body, "tpegpointLocation") or body
        lat, lon = point_coordinates(first_descendant(point, "pointCoordinates"))
        reference = first_descendant(body, "referencePoint") or body
        road = text_of(reference, "roadNumber") or " ".join(
            values(first_descendant(reference, "roadName"))
            or descriptor_values(first_descendant(reference, "roadName"))
        )
        direction = text_of(reference, "directionRelative") or text_of(
            reference, "directionNamed"
        )
        province = " ".join(
            values(first_descendant(reference, "administrativeArea"))
            or descriptor_values(first_descendant(reference, "administrativeArea"))
        )
        distance = to_float(text_of(reference, "referencePointDistance"))
        singularity = text_of(first_descendant(reference, "ExtendedReferencePoint"), "singularity")
        location_type = ""
        if inner is not None:
            location_type = next(
                (value.split(":")[-1] for key, value in inner.attrib.items() if key.endswith("type")),
                "",
            )
        items.append(
            {
                "id": identifier,
                "kind": _kind(identifier),
                "location_type": location_type or None,
                "road": road or None,
                "km": round(distance / 1000, 3) if distance is not None else None,
                "province": province or None,
                "direction": direction,
                "singularity": singularity,
                "latitude": lat,
                "longitude": lon,
            }
        )
    return items


def fetch(fetcher: Fetcher) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    source = sources.source("radares")
    fetched = fetcher.get(source.url, source=source.key, ttl=source.ttl)
    root = parse_xml(fetched.body, source=source.name)
    return parse(root), fetched.ref(source.name)


def filter_items(
    items: list[dict[str, Any]],
    *,
    carretera: str | None = None,
    provincia: str | None = None,
    tipo: str | None = None,
) -> list[dict[str, Any]]:
    wanted = normalize_road(carretera) if carretera else None
    kind = None
    if tipo:
        key = tipo.strip().casefold()
        kind = {
            "cinemometro": "cinemometro",
            "cinemómetro": "cinemometro",
            "fijo": "cinemometro",
            "velocidad-media": "velocidad_media",
            "velocidad_media": "velocidad_media",
            "cvm": "velocidad_media",
            "tramo": "velocidad_media",
        }.get(key)
        if kind is None:
            from ..errors import UsageError

            raise UsageError("--tipo debe ser cinemometro o velocidad-media")
    result = []
    for item in items:
        if wanted and normalize_road(item.get("road") or "") != wanted:
            continue
        if provincia and not province_matches(item.get("province"), provincia):
            continue
        if kind and item.get("kind") != kind:
            continue
        result.append(item)
    result.sort(
        key=lambda item: (
            item.get("road") or "",
            item.get("km") if item.get("km") is not None else 9999,
        )
    )
    return result
