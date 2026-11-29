"""Incidencias de tráfico del NAP (DATEX II 3.7).

El mismo feed trae accidentes, obras, retenciones, meteorología y también las señales V16 y las
grúas de asistencia (prefijos V16_ y GRU_ en situationRecordCreationReference).
"""

from __future__ import annotations

import re
from typing import Any, Iterable
from xml.etree import ElementTree as ET

from .. import sources
from ..datex import (
    attr,
    descendants,
    first_descendant,
    local,
    parse_xml,
    point_coordinates,
    text,
    text_of,
    to_float,
)
from ..http import Fetcher
from ..normalize import normalize_road, province_matches

KINDS = ("normal", "v16", "grua")

CATEGORIES = {
    "accidente": "accidente",
    "accidentes": "accidente",
    "obras": "obras",
    "obra": "obras",
    "retencion": "retencion",
    "retenciones": "retencion",
    "atasco": "retencion",
    "corte": "restriccion",
    "cortes": "restriccion",
    "restriccion": "restriccion",
    "restricciones": "restriccion",
    "obstaculo": "obstaculo",
    "obstaculos": "obstaculo",
    "meteorologia": "meteorologia",
    "clima": "meteorologia",
    "otro": "otro",
    "otros": "otro",
}

_CAUSE_CATEGORY = {
    "accident": "accidente",
    "roadMaintenance": "obras",
    "abnormalTraffic": "retencion",
    "poorEnvironment": "meteorologia",
    "roadOrCarriagewayOrLaneManagement": "restriccion",
    "speedManagement": "restriccion",
    "obstruction": "obstaculo",
    "vehicleObstruction": "obstaculo",
    "infrastructureDamageObstruction": "obstaculo",
    "environmentalObstruction": "obstaculo",
}

_MANAGEMENT_TAGS = (
    "roadOrCarriagewayOrLaneManagementType",
    "speedManagementType",
    "poorEnvironmentType",
    "obstructionType",
    "vehicleObstructionType",
    "abnormalTrafficType",
    "generalObstructionType",
    "winterDrivingManagementType",
)

_DETAIL_TAGS = (
    "accidentType",
    "roadMaintenanceType",
    "vehicleObstructionType",
    "obstructionType",
    "poorEnvironmentType",
    "abnormalTrafficType",
    "speedManagementType",
    "roadOrCarriagewayOrLaneManagementType",
)


def normalize_category(value: str | None) -> str | None:
    if not value:
        return None
    key = value.strip().casefold()
    if key not in CATEGORIES:
        from ..errors import UsageError

        raise UsageError(
            f"tipo de incidencia no válido: {value!r}. "
            f"Usa: {', '.join(sorted(set(CATEGORIES.values())))}"
        )
    return CATEGORIES[key]


def _record_kind(creation_ref: str | None) -> str:
    ref = (creation_ref or "").upper()
    if ref.startswith("V16_"):
        return "v16"
    if ref.startswith("GRU_") or "CON_GRU" in ref:
        return "grua"
    return "normal"


def _record_category(kind: str, cause: str | None, xsi: str | None) -> str:
    if kind == "v16":
        return "v16"
    if kind == "grua":
        return "asistencia"
    if cause and cause in _CAUSE_CATEGORY:
        return _CAUSE_CATEGORY[cause]
    if cause:
        return "otro"
    if xsi and "SpeedManagement" in xsi:
        return "restriccion"
    return "otro"


def _detail(record: ET.Element, cause: str | None) -> tuple[str | None, str | None]:
    detailed = first_descendant(record, "detailedCauseType")
    if detailed is None:
        return None, None
    for item in detailed:
        name = local(item.tag)
        if name in _DETAIL_TAGS:
            value = text(item)
            if value:
                return name, value
    return None, None


def _management(record: ET.Element) -> tuple[str | None, str | None]:
    for name in _MANAGEMENT_TAGS:
        for item in descendants(record, name):
            value = text(item)
            if value:
                return name, value
    return None, None


def _leaf(elem: ET.Element | None, name: str) -> str | None:
    if elem is None:
        return None
    for item in descendants(elem, name):
        if len(item) == 0:
            value = text(item)
            if value:
                return value
    return None


def _description(location: ET.Element | None, road_destination: str | None) -> str | None:
    if location is not None:
        described = first_descendant(location, "locationDescription")
        if described is not None:
            from ..datex import values

            joined = " ".join(values(described))
            if joined:
                return joined
    # roadDestination suele ser el destino (BURGOS) o, en DGT, una descripción libre.
    if road_destination and len(road_destination) > 20 and " " in road_destination:
        if "." in road_destination or re.search(r"[a-záéíóúñ]", road_destination[1:]):
            return road_destination
    return None


def parse(root: ET.Element) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for record in descendants(root, "situationRecord"):
        creation_ref = text_of(record, "situationRecordCreationReference")
        kind = _record_kind(creation_ref)
        cause = text_of(record, "causeType")
        xsi = next((v for k, v in record.attrib.items() if k.endswith("type")), None)
        detail_type, detail = _detail(record, cause)
        management_type, management = _management(record)

        location = first_descendant(record, "locationReference")
        road = text_of(location, "roadName")
        road_destination = text_of(location, "roadDestination")
        km = to_float(text_of(location, "kilometerPoint"))
        province = text_of(location, "province")
        municipality = text_of(location, "municipality")
        community = text_of(location, "autonomousCommunity")
        direction = text_of(location, "tpegDirection")
        carriageway = _leaf(location, "carriageway")
        lanes = []
        for lane in descendants(location, "laneUsage") if location is not None else []:
            value = text(lane)
            if value and value not in lanes:
                lanes.append(value)
        lat, lon = point_coordinates(first_descendant(location, "pointCoordinates"))

        validity = first_descendant(record, "validity")
        validity_status = text_of(validity, "validityStatus")
        started_at = text_of(validity, "overallStartTime")
        ended_at = text_of(validity, "overallEndTime")

        item = {
            "id": attr(record, "id"),
            "kind": kind,
            "category": _record_category(kind, cause, xsi),
            "record_type": (xsi or "").split(":")[-1] or None,
            "cause": cause,
            "detail_type": detail_type,
            "detail": detail,
            "management_type": management_type,
            "management": management,
            "road": road,
            "road_destination": road_destination,
            "description": _description(location, road_destination),
            "km": km,
            "province": province,
            "municipality": municipality,
            "autonomous_community": community,
            "direction": direction,
            "carriageway": carriageway,
            "lanes": lanes,
            "latitude": lat,
            "longitude": lon,
            "started_at": started_at,
            "updated_at": text_of(record, "situationRecordVersionTime"),
            "ended_at": ended_at,
            "status": validity_status,
            "is_active": validity_status == "active",
            "creation_reference": creation_ref,
        }
        items.append(item)
    return items


def fetch(fetcher: Fetcher) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    source = sources.source("incidencias")
    fetched = fetcher.get(source.url, source=source.key, ttl=source.ttl)
    root = parse_xml(fetched.body, source=source.name)
    return parse(root), fetched.ref(source.name)


def filter_items(
    items: Iterable[dict[str, Any]],
    *,
    provincia: str | None = None,
    carretera: str | None = None,
    tipo: str | None = None,
    kinds: Iterable[str] | None = None,
) -> list[dict[str, Any]]:
    allowed_kinds = set(kinds) if kinds is not None else {"normal"}
    category = normalize_category(tipo)
    wanted_road = normalize_road(carretera) if carretera else None
    result = []
    for item in items:
        if item.get("kind") not in allowed_kinds:
            continue
        if category and item.get("category") != category:
            continue
        if wanted_road and normalize_road(item.get("road") or "") != wanted_road:
            continue
        if provincia and not province_matches(item.get("province"), provincia):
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


def counts(items: Iterable[dict[str, Any]]) -> dict[str, int]:
    result: dict[str, int] = {}
    for item in items:
        category = item.get("category") or "otro"
        result[category] = result.get(category, 0) + 1
    return dict(sorted(result.items()))
