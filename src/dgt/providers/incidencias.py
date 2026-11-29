"""Incidencias de tráfico del NAP (DATEX II 3.7).

El mismo feed trae accidentes, obras, retenciones, meteorología y también las señales V16 y las
grúas de asistencia (prefijos V16_ y GRU_ en situationRecordCreationReference).
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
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
from ..normalize import norm_text, normalize_road, province_key, province_matches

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
    # DATEX 1.0 (SCT y Gobierno Vasco) no siempre trae causeType; usa el xsi:type.
    "Accident": "accidente",
    "MaintenanceWorks": "obras",
    "ConstructionWorks": "obras",
    "Roadworks": "obras",
    "Obstruction": "obstaculo",
    "VehicleObstruction": "obstaculo",
    "AbnormalTraffic": "retencion",
    "PoorEnvironmentConditions": "meteorologia",
    "RoadOrCarriagewayOrLaneManagement": "restriccion",
    "SpeedManagement": "restriccion",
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
    "effectOnRoadLayout",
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
        if not cause and xsi:
            cause = xsi.split(":")[-1]
        detail_type, detail = _detail(record, cause)
        management_type, management = _management(record)

        location = first_descendant(record, "locationReference")
        if location is None:
            location = first_descendant(record, "groupOfLocations")
        if location is None:
            location = first_descendant(record, "locationContainedInGroup")
        road = text_of(location, "roadName") or text_of(location, "roadNumber")
        road_destination = text_of(location, "roadDestination")
        km = to_float(text_of(location, "kilometerPoint"))
        if km is None:
            distance = to_float(text_of(location, "referencePointDistance"))
            km = round(distance / 1000, 3) if distance is not None else None
        province = text_of(location, "province") or text_of(location, "administrativeArea")
        municipality = text_of(location, "municipality")
        community = text_of(location, "autonomousCommunity")
        direction = text_of(location, "tpegDirection") or text_of(location, "directionRelative")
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

        description = _description(location, road_destination)
        if description is None:
            description = text_of(location, "referencePointDescription") or text_of(record, "comment")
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
            "description": description,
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


SOURCE_KEYS = {
    "dgt": "incidencias",
    "sct": "sct",
    "gv": "gv",
}


def fetch_source(
    fetcher: Fetcher, key: str = "dgt"
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    source_key = SOURCE_KEYS.get(key)
    if source_key is None:
        from ..errors import UsageError

        raise UsageError(f"fuente de incidencias no válida: {key!r}; usa dgt, sct o gv")
    source = sources.source(source_key)
    fetched = fetcher.get(source.url, source=source.key, ttl=source.ttl)
    root = parse_xml(fetched.body, source=source.name)
    items = parse(root)
    for item in items:
        item["source_key"] = key
    return items, fetched.ref(source.name)


def fetch(fetcher: Fetcher) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    return fetch_source(fetcher, "dgt")


def fetch_many(
    fetcher: Fetcher, keys: Iterable[str]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    items: list[dict[str, Any]] = []
    refs: list[dict[str, Any]] = []
    for key in keys:
        chunk, ref = fetch_source(fetcher, key)
        items.extend(chunk)
        refs.append(ref)
    return items, refs


def parse_since(value: str | None, now: datetime | None = None) -> datetime | None:
    if not value:
        return None
    current = now or datetime.now(timezone.utc).astimezone()
    match = re.fullmatch(r"(\d+)\s*([mhd])", value.strip().lower())
    if match:
        amount = int(match.group(1))
        unit = match.group(2)
        delta = {
            "m": timedelta(minutes=amount),
            "h": timedelta(hours=amount),
            "d": timedelta(days=amount),
        }[unit]
        return current - delta
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        from ..errors import UsageError

        raise UsageError("--desde admite 30m, 2h, 1d o una fecha ISO 8601") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc).astimezone()
    return parsed


def dedupe(items: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Une el registro normal y el V16/GRU del mismo punto cuando llegan por separado."""
    prepared = list(items)
    preferred: dict[tuple[str, float, str], dict[str, Any]] = {}
    for item in prepared:
        if item.get("kind") not in ("v16", "grua"):
            continue
        key = _dedupe_key(item)
        if key is not None:
            preferred.setdefault(key, item)
    result: list[dict[str, Any]] = []
    for item in prepared:
        if item.get("kind") in ("v16", "grua"):
            result.append(item)
            continue
        key = _dedupe_key(item)
        match = preferred.get(key) if key is not None else None
        if match is not None and _close_in_time(item, match):
            for field, value in item.items():
                if not match.get(field) and value:
                    match[field] = value
            continue
        result.append(item)
    return result


def _dedupe_key(item: dict[str, Any]) -> tuple[str, float, str] | None:
    road = item.get("road")
    km = item.get("km")
    if not road or not isinstance(km, (int, float)):
        return None
    return (
        normalize_road(str(road)),
        round(float(km), 3),
        province_key(str(item.get("province") or "")),
    )


def _parse_time(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc).astimezone()
    return parsed


def _close_in_time(left: dict[str, Any], right: dict[str, Any]) -> bool:
    left_time = _parse_time(left.get("started_at") or left.get("updated_at"))
    right_time = _parse_time(right.get("started_at") or right.get("updated_at"))
    if left_time is None or right_time is None:
        return True
    return abs((left_time - right_time).total_seconds()) <= 900


def filter_items(
    items: Iterable[dict[str, Any]],
    *,
    provincia: str | None = None,
    carretera: str | None = None,
    tipo: str | None = None,
    kinds: Iterable[str] | None = None,
    since: datetime | None = None,
    active_only: bool = False,
    text: str | None = None,
) -> list[dict[str, Any]]:
    allowed_kinds = set(kinds) if kinds is not None else {"normal"}
    category = normalize_category(tipo)
    wanted_road = normalize_road(carretera) if carretera else None
    needle = norm_text(text) if text else None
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
        if active_only and not item.get("is_active"):
            continue
        if since is not None:
            moment = _parse_time(item.get("started_at") or item.get("updated_at"))
            if moment is None or moment < since:
                continue
        if needle:
            haystack = norm_text(
                " ".join(
                    str(item.get(key) or "")
                    for key in (
                        "description",
                        "road",
                        "municipality",
                        "province",
                        "detail",
                        "management",
                        "cause",
                        "source_key",
                    )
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


def counts(items: Iterable[dict[str, Any]]) -> dict[str, int]:
    result: dict[str, int] = {}
    for item in items:
        category = item.get("category") or "otro"
        result[category] = result.get(category, 0) + 1
    return dict(sorted(result.items()))
