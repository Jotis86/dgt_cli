from __future__ import annotations

import json

from dgt import geojson
from dgt.views import render_payload

INCIDENTS = [
    {
        "id": "1",
        "kind": "normal",
        "category": "accidente",
        "road": "AP-9",
        "km": 12.3,
        "province": "Pontevedra",
        "latitude": 42.5,
        "longitude": -8.5,
        "started_at": "2026-11-29T08:00:00+01:00",
    },
    {
        "id": "2",
        "kind": "v16",
        "category": "v16",
        "road": "AP-9",
        "km": 16.0,
        "province": "A Coruña",
        "latitude": None,
        "longitude": None,
    },
]

PANELS = [
    {
        "id": "p1",
        "road": "AP-9",
        "km": 5.5,
        "province": "A Coruña",
        "latitude": 43.3,
        "longitude": -8.3,
        "messages": [{"text": "NIEBLA", "pictograms": ["https://x/p.png"]}],
    }
]

ZONES = [
    {
        "id": "z1",
        "name": "Centro",
        "status": "active",
        "allowed_labels": ["0", "ECO"],
        "banned_labels": ["B", "C"],
        "confidence": "alta",
        "url": "https://example.test",
        "polygons": [[(40.0, -3.0), (40.0, -2.0), (41.0, -2.0)]],
    }
]


def test_geojson_points_and_layers():
    payload = geojson.render(
        {"incidents": INCIDENTS, "panels": PANELS, "count": 3}
    )
    data = json.loads(payload)
    assert data["type"] == "FeatureCollection"
    assert len(data["features"]) == 2  # el V16 sin coordenadas se omite
    incident = next(f for f in data["features"] if f["properties"]["layer"] == "incident")
    assert incident["geometry"]["coordinates"] == [-8.5, 42.5]
    panel = next(f for f in data["features"] if f["properties"]["layer"] == "panel")
    assert panel["properties"]["text"] == "NIEBLA"
    assert panel["properties"]["pictograms"] == ["https://x/p.png"]


def test_geojson_route_and_zones():
    payload = {
        "route": ["AP-9"],
        "roads": {
            "AP-9": {
                "incidents": INCIDENTS,
                "cameras": [],
                "radars": [],
                "panels": PANELS,
            }
        },
        "zones": ZONES,
    }
    data = json.loads(geojson.render(payload))
    assert data["metadata"]["route"] == ["AP-9"]
    assert any(f["geometry"]["type"] == "Polygon" for f in data["features"])
    polygon = next(f for f in data["features"] if f["geometry"]["type"] == "Polygon")
    ring = polygon["geometry"]["coordinates"][0]
    assert ring[0] == ring[-1]
    assert ring[0] == [-3.0, 40.0]


def test_render_payload_geojson():
    text = render_payload({"incidents": INCIDENTS, "count": 2}, "geojson")
    assert json.loads(text)["type"] == "FeatureCollection"
