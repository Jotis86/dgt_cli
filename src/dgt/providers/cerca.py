"""Consulta de proximidad: incidencias, cámaras, radares y cargadores en un radio."""

from __future__ import annotations

from typing import Any

from ..errors import UsageError
from ..http import Fetcher
from ..normalize import haversine_km, parse_latlon
from . import camaras, cargadores, incidencias, radares


def _with_distance(items: list[dict[str, Any]], lat: float, lon: float, radius: float):
    result = []
    for item in items:
        item_lat, item_lon = item.get("latitude"), item.get("longitude")
        if item_lat is None or item_lon is None:
            continue
        distance = haversine_km(lat, lon, float(item_lat), float(item_lon))
        if distance > radius:
            continue
        entry = dict(item)
        entry["distance_km"] = round(distance, 2)
        result.append(entry)
    result.sort(key=lambda item: item.get("distance_km", 9999))
    return result


def resolve_center(
    cerca: str | None, lat: float | None, lon: float | None
) -> tuple[float, float]:
    if cerca:
        parsed = parse_latlon(cerca)
        if parsed is None:
            raise UsageError("--cerca debe ser 'lat,lon'; para nombres usa --lat/--lon")
        return parsed
    if lat is None or lon is None:
        raise UsageError("indica --lat y --lon, o --cerca 'lat,lon'")
    return lat, lon


def build(
    fetcher: Fetcher,
    *,
    lat: float,
    lon: float,
    radius_km: float = 2.0,
    tipo: str | None = None,
    limit: int | None = 20,
    include_chargers: bool = True,
    progress: Any = None,
) -> dict[str, Any]:
    if radius_km <= 0:
        raise UsageError("--radio debe ser mayor que 0")
    if limit is not None and limit <= 0:
        raise UsageError("--limit debe ser mayor que 0")

    incident_items, incident_source = incidencias.fetch(fetcher)
    incident_items = incidencias.dedupe(
        incidencias.filter_items(
            incident_items, tipo=tipo, kinds={"normal", "v16", "grua"}
        )
    )
    incidents = _with_distance(incident_items, lat, lon, radius_km)

    camera_items, camera_source = camaras.fetch(fetcher)
    cameras = _with_distance(camera_items, lat, lon, radius_km)

    radar_items, radar_source = radares.fetch(fetcher)
    radars = _with_distance(radar_items, lat, lon, radius_km)

    chargers: list[dict[str, Any]] = []
    charger_source = None
    if include_chargers:
        charger_items, charger_source = cargadores.fetch(fetcher, progress=progress)
        chargers = cargadores.filter_items(
            charger_items,
            cerca=f"{lat},{lon}",
            radius_km=radius_km,
            limit=None,
        )

    totals = {
        "incidents": len(incidents),
        "cameras": len(cameras),
        "radars": len(radars),
        "chargers": len(chargers),
    }
    if limit is not None:
        incidents = incidents[:limit]
        cameras = cameras[:limit]
        radars = radars[:limit]
        chargers = chargers[:limit]

    return {
        "center": {"latitude": lat, "longitude": lon},
        "radius_km": radius_km,
        "incidents": incidents,
        "cameras": cameras,
        "radars": radars,
        "chargers": chargers,
        "counts": totals,
        "returned": {
            "incidents": len(incidents),
            "cameras": len(cameras),
            "radars": len(radars),
            "chargers": len(chargers),
        },
        "sources": [
            item
            for item in (incident_source, camera_source, radar_source, charger_source)
            if item is not None
        ],
    }
