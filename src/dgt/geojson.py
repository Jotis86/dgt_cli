"""Conversión de las respuestas normalizadas a GeoJSON."""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from typing import Any

LAYER_FIELDS = {
    "incidents": (
        "id",
        "kind",
        "category",
        "cause",
        "road",
        "km",
        "province",
        "municipality",
        "direction",
        "started_at",
        "updated_at",
        "description",
        "source_key",
    ),
    "vehicles": (
        "id",
        "kind",
        "category",
        "road",
        "km",
        "province",
        "municipality",
        "started_at",
        "description",
        "source_key",
    ),
    "cameras": ("id", "road", "km", "province", "image_url", "updated_at"),
    "panels": ("id", "road", "km", "province", "updated_at"),
    "radars": ("id", "kind", "road", "km", "province", "direction", "singularity"),
    "sections": ("id", "road", "km", "province", "length_m", "direction"),
    "crossings": ("id", "itinerary", "stage", "description", "road", "km", "province"),
    "chargers": (
        "id",
        "name",
        "operator",
        "address",
        "municipality",
        "province",
        "max_power_kw",
        "connector_count",
        "connector_types",
        "distance_km",
    ),
}

SINGULAR = {
    "incidents": "incident",
    "vehicles": "vehicle",
    "cameras": "camera",
    "panels": "panel",
    "radars": "radar",
    "sections": "section",
    "crossings": "crossing",
    "chargers": "charger",
    "works": "work",
    "v16": "v16",
    "assistance": "grua",
}


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _point(item: dict[str, Any], key: str) -> dict[str, Any] | None:
    latitude, longitude = item.get("latitude"), item.get("longitude")
    if latitude is None or longitude is None:
        return None
    layer = SINGULAR.get(key, key)
    if key in ("incidents", "vehicles"):
        kind = item.get("kind")
        layer = "incident" if kind == "normal" else (kind or layer)
    properties: dict[str, Any] = {"layer": layer}
    for field in LAYER_FIELDS.get(key, ()):
        value = item.get(field)
        if value not in (None, "", []):
            properties[field] = value
    if key == "panels":
        messages = item.get("messages") or []
        text = "\n".join(str(message.get("text") or "") for message in messages).strip()
        if text:
            properties["text"] = text
        pictograms = [
            url
            for message in messages
            for url in (message.get("pictograms") or [])
        ]
        if pictograms:
            properties["pictograms"] = pictograms
    return {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [longitude, latitude]},
        "properties": properties,
    }


def _zone_labels(zone: dict[str, Any], key: str) -> list[str]:
    labels = set(zone.get(key) or [])
    curated = zone.get("curated") or {}
    labels |= set(curated.get(key) or [])
    for rule in zone.get("rules") or []:
        labels |= set(rule.get(key) or [])
    return sorted(labels)


def _polygon_feature(zone: dict[str, Any]) -> list[dict[str, Any]]:
    features = []
    properties = {
        "layer": "zone",
        "id": zone.get("id"),
        "name": zone.get("name"),
        "status": zone.get("status"),
        "allowed_labels": _zone_labels(zone, "allowed_labels"),
        "banned_labels": _zone_labels(zone, "banned_labels"),
        "confidence": zone.get("confidence"),
        "url": zone.get("url"),
    }
    for polygon in zone.get("polygons") or []:
        if len(polygon) < 3:
            continue
        ring = [[longitude, latitude] for latitude, longitude in polygon]
        if ring[0] != ring[-1]:
            ring.append(ring[0])
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Polygon", "coordinates": [ring]},
                "properties": properties,
            }
        )
    return features


def _features(items: Any, key: str) -> list[dict[str, Any]]:
    if not isinstance(items, list):
        return []
    return [
        feature
        for item in items
        if isinstance(item, dict)
        for feature in [_point(item, key)]
        if feature is not None
    ]


def render(payload: dict[str, Any]) -> str:
    features: list[dict[str, Any]] = []

    if isinstance(payload.get("roads"), dict):
        for layers in payload["roads"].values():
            if not isinstance(layers, dict):
                continue
            for key, items in layers.items():
                if key == "works":
                    continue  # ya están dentro de incidents
                features.extend(_features(items, key))
    else:
        for key in LAYER_FIELDS:
            features.extend(_features(payload.get(key), key))

    for zone in payload.get("zones") or []:
        if isinstance(zone, dict):
            features.extend(_polygon_feature(zone))

    counts = Counter(feature["properties"]["layer"] for feature in features)
    metadata: dict[str, Any] = {
        "generated_at": _now(),
        "counts": dict(sorted(counts.items())),
    }
    if payload.get("center"):
        metadata["center"] = payload["center"]
    if payload.get("route"):
        metadata["route"] = payload["route"]
    if payload.get("radius_km") is not None:
        metadata["radius_km"] = payload["radius_km"]
    if payload.get("source"):
        metadata["source"] = payload["source"]

    return json.dumps(
        {"type": "FeatureCollection", "features": features, "metadata": metadata},
        ensure_ascii=False,
        separators=(",", ":"),
    )
