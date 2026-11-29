"""Puntos de recarga para vehículos eléctricos (DATEX II 3, MITERD).

El fichero ronda los 84 MB y 12.000 sitios. Se descarga una vez, se parsea en streaming y se
guarda un índice normalizado para que las siguientes consultas sean instantáneas.
"""

from __future__ import annotations

import io
import re
from datetime import datetime, time
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

from .. import sources
from ..datex import (
    attr,
    descendants,
    first_descendant,
    local,
    text_of,
    to_float,
    values,
)
from ..errors import ApiChangedError, UsageError
from ..http import Fetcher
from ..normalize import haversine_km, norm_text, parse_latlon, province_matches

MADRID_TZ = ZoneInfo("Europe/Madrid")
DAYS = {
    "lunes": 0,
    "martes": 1,
    "miercoles": 2,
    "miércoles": 2,
    "jueves": 3,
    "viernes": 4,
    "sabado": 5,
    "sábado": 5,
    "domingo": 6,
}
_DAY_BLOCK = re.compile(r"([A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+)\s*\(([^)]*)\)")
_RANGE = re.compile(r"(\d{1,2}:\d{2})\s*-\s*(\d{1,2}:\d{2})")

CONNECTOR_NAMES = {
    "iec62196t2combo": "CCS",
    "iec62196t2": "Type 2",
    "chademo": "CHAdeMO",
    "tesla": "Tesla",
    "schuko": "Schuko",
    "type2": "Type 2",
}


def _connector_name(raw: str | None) -> str:
    if not raw:
        return "desconocido"
    return CONNECTOR_NAMES.get(raw.casefold(), raw)


def _power_kw(value: str | None) -> float | None:
    watts = to_float(value)
    return round(watts / 1000, 1) if watts is not None else None


def _address(site: ET.Element) -> dict[str, str | None]:
    lines: list[str] = []
    for address_line in descendants(site, "addressLine"):
        for value in values(first_descendant(address_line, "text")):
            lines.append(value.strip())
    fields: dict[str, str | None] = {
        "address": None,
        "municipality": None,
        "province": None,
        "community": None,
    }
    for text_line in lines:
        lowered = text_line.casefold()
        if lowered.startswith("dirección:") or lowered.startswith("direccion:"):
            fields["address"] = text_line.split(":", 1)[1].strip()
        elif lowered.startswith("municipio:"):
            fields["municipality"] = text_line.split(":", 1)[1].strip()
        elif lowered.startswith("provincia:"):
            fields["province"] = text_line.split(":", 1)[1].strip()
        elif lowered.startswith("comunidad autónoma:") or lowered.startswith(
            "comunidad autonoma:"
        ):
            fields["community"] = text_line.split(":", 1)[1].strip()
    if fields["address"] is None and lines:
        fields["address"] = lines[0]
    fields["postcode"] = text_of(site, "postcode")
    return fields


def parse_site(site: ET.Element) -> dict[str, Any]:
    connectors = []
    for connector in descendants(site, "connector"):
        connectors.append(
            {
                "type": _connector_name(text_of(connector, "connectorType")),
                "raw_type": text_of(connector, "connectorType"),
                "power_kw": _power_kw(text_of(connector, "maxPowerAtSocket")),
                "format": text_of(connector, "connectorFormat"),
                "charging_mode": text_of(connector, "chargingMode"),
                "voltage": to_float(text_of(connector, "voltage")),
                "current": to_float(text_of(connector, "maximumCurrent")),
            }
        )
    powers = [item["power_kw"] for item in connectors if item["power_kw"] is not None]
    station_ids = {
        attr(station, "id")
        for station in descendants(site, "energyInfrastructureStation")
        if attr(station, "id")
    }
    address = _address(site)
    latitude = to_float(text_of(site, "latitude"))
    longitude = to_float(text_of(site, "longitude"))
    name = " ".join(values(first_descendant(site, "name"))) or None
    operator = None
    op = first_descendant(site, "operator")
    if op is not None:
        operator = " ".join(values(first_descendant(op, "name"))) or None
    return {
        "id": attr(site, "id"),
        "name": name,
        "operator": operator,
        "address": address["address"],
        "municipality": address["municipality"],
        "province": address["province"],
        "community": address["community"],
        "postcode": address["postcode"],
        "latitude": latitude,
        "longitude": longitude,
        "max_power_kw": max(powers) if powers else None,
        "connector_count": len(connectors),
        "station_count": len(station_ids) or None,
        "connector_types": sorted({item["type"] for item in connectors}),
        "connectors": connectors,
        "access": "publico" if text_of(site, "accessibility") in (None, "true") else "restringido",
        "last_updated": text_of(site, "lastUpdated"),
        "schedule": text_of(site, "label"),
        "type_of_site": text_of(site, "typeOfSite"),
    }


def _parse_stream(stream: Any) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    try:
        context = ET.iterparse(stream, events=("end",))
        for _, elem in context:
            if local(elem.tag) == "energyInfrastructureSite":
                items.append(parse_site(elem))
                elem.clear()
    except ET.ParseError as exc:
        raise ApiChangedError(
            "el fichero de cargadores no es XML válido; la fuente puede haber cambiado",
            extra={"source": "cargadores"},
        ) from exc
    return items


def parse(path: Path) -> list[dict[str, Any]]:
    return _parse_stream(path)


def parse_from_bytes(data: bytes) -> list[dict[str, Any]]:
    return _parse_stream(io.BytesIO(data))


def fetch(
    fetcher: Fetcher, *, progress: Any = None
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    source = sources.source("cargadores")
    fetched = fetcher.download(
        source.url, source=source.key, ttl=source.ttl, progress=progress
    )
    fetched_at = fetched.meta.get("fetched_at")
    derived = fetcher.cache.get_derived("cargadores", source.ttl)
    if derived is not None:
        data, meta = derived
        if meta.get("source_fetched_at") == fetched_at:
            return data, fetched.ref(source.name)
    items = parse(fetched.path)
    fetcher.cache.put_derived(
        "cargadores",
        items,
        {"source_fetched_at": fetched_at, "url": source.url},
    )
    return items, fetched.ref(source.name)


def _connector_matches(item: dict[str, Any], wanted: str | None) -> bool:
    if not wanted:
        return True
    needle = norm_text(wanted)
    for connector in item.get("connectors", []):
        name = norm_text(connector.get("type"))
        raw = norm_text(connector.get("raw_type"))
        if needle in ("ccs", "combo"):
            if "ccs" in name or "combo" in raw:
                return True
        elif needle in ("type2", "tipo2", "type 2", "tipo 2"):
            if name == "type 2" or raw == "iec62196t2":
                return True
        elif needle == "chademo":
            if "chademo" in name or "chademo" in raw:
                return True
        elif needle in name or needle in raw:
            return True
    return False


def filter_items(
    items: list[dict[str, Any]],
    *,
    cerca: str | None = None,
    provincia: str | None = None,
    potencia: float | None = None,
    conector: str | None = None,
    operador: str | None = None,
    min_connectors: int | None = None,
    open_now: bool = False,
    include_unknown_hours: bool = False,
    radius_km: float = 10.0,
    limit: int | None = 20,
) -> list[dict[str, Any]]:
    if radius_km <= 0:
        raise UsageError("--radio debe ser mayor que 0")
    coordinates = parse_latlon(cerca) if cerca else None
    needle = norm_text(cerca) if cerca and not coordinates else None
    result = []
    for item in items:
        if potencia is not None:
            power = item.get("max_power_kw")
            if power is None or power < potencia:
                continue
        if provincia and not province_matches(item.get("province"), provincia):
            continue
        if not _connector_matches(item, conector):
            continue
        if operador and norm_text(operador) not in norm_text(
            f"{item.get('operator') or ''} {item.get('name') or ''}"
        ):
            continue
        if min_connectors is not None and (item.get("connector_count") or 0) < min_connectors:
            continue
        if open_now:
            opened = is_open_now(item)
            if opened is None and not include_unknown_hours:
                continue
            if opened is False:
                continue
        distance = None
        if coordinates:
            lat, lon = item.get("latitude"), item.get("longitude")
            if lat is None or lon is None:
                continue
            distance = haversine_km(coordinates[0], coordinates[1], lat, lon)
            if distance > radius_km:
                continue
        elif needle:
            haystack = norm_text(
                " ".join(
                    str(item.get(key) or "")
                    for key in ("name", "operator", "address", "municipality", "province")
                )
            )
            if needle not in haystack:
                continue
        entry = dict(item)
        if entry.get("schedule"):
            entry["is_open_now"] = is_open_now(item)
        if distance is not None:
            entry["distance_km"] = round(distance, 2)
        result.append(entry)
    if coordinates:
        result.sort(key=lambda item: item.get("distance_km", 9999))
    else:
        result.sort(key=lambda item: (-(item.get("max_power_kw") or 0), item.get("name") or ""))
    return result[:limit] if limit else result


def parse_schedule(label: str | None) -> dict[int, list[tuple[time, time]]]:
    if not label:
        return {}
    schedule: dict[int, list[tuple[time, time]]] = {}
    for block in _DAY_BLOCK.finditer(label):
        day = DAYS.get(block.group(1).casefold())
        if day is None:
            continue
        for start, end in _RANGE.findall(block.group(2)):
            try:
                schedule.setdefault(day, []).append(
                    (time.fromisoformat(start), time.fromisoformat(end))
                )
            except ValueError:
                continue
    return schedule


def is_open_now(item: dict[str, Any], now: datetime | None = None) -> bool | None:
    schedule = parse_schedule(item.get("schedule"))
    if not schedule:
        return None
    current = (now or datetime.now(MADRID_TZ)).astimezone(MADRID_TZ)
    ranges = schedule.get(current.weekday(), [])
    if not ranges:
        return False
    clock = current.time().replace(tzinfo=None)
    for start, end in ranges:
        if start <= end and start <= clock <= end:
            return True
        if start > end and (clock >= start or clock <= end):
            return True
    return False


def validate_power(value: float | None) -> float | None:
    if value is None:
        return None
    if value <= 0:
        raise UsageError("--potencia debe ser mayor que 0")
    return value
