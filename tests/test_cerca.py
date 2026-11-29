from __future__ import annotations

from dgt.providers import cerca

from .support import fixture, make_fetcher, static_handler

INCIDENCIAS = "https://nap.dgt.es/datex2/v3/dgt/SituationPublication/datex2_v37.xml"
CAMARAS = "https://nap.dgt.es/datex2/v3/dgt/DevicePublication/camaras_datex2_v37.xml"
RADARES = "https://nap.dgt.es/datex2/dgt/PredefinedLocationsPublication/radares/content.xml"


def handler():
    return static_handler(
        {
            INCIDENCIAS: fixture("incidencias.xml"),
            CAMARAS: fixture("camaras.xml"),
            RADARES: fixture("radares.xml"),
        }
    )


def test_resolve_center():
    assert cerca.resolve_center("42.5,-8.5", None, None) == (42.5, -8.5)
    assert cerca.resolve_center(None, 42.5, -8.5) == (42.5, -8.5)


def test_build_near_ap9(tmp_path):
    fetcher = make_fetcher(tmp_path, handler())
    payload = cerca.build(
        fetcher, lat=42.5, lon=-8.5, radius_km=3, include_chargers=False, limit=10
    )
    assert payload["counts"]["incidents"] >= 1
    assert payload["counts"]["cameras"] >= 1
    assert payload["counts"]["radars"] >= 1
    assert payload["returned"] == payload["counts"]
    assert all(item["distance_km"] <= 3 for item in payload["incidents"])


def test_build_empty_area(tmp_path):
    fetcher = make_fetcher(tmp_path, handler())
    payload = cerca.build(
        fetcher, lat=28.0, lon=-15.0, radius_km=1, include_chargers=False, limit=10
    )
    assert payload["counts"] == {"incidents": 0, "cameras": 0, "radars": 0, "chargers": 0}


def test_totals_are_before_the_limit(monkeypatch):
    from dgt.providers import camaras, incidencias, radares

    incidents = [
        {
            "id": "1", "kind": "normal", "road": "AP-9", "km": 10,
            "province": "Pontevedra", "latitude": 42.5, "longitude": -8.5,
        },
        {
            "id": "2", "kind": "normal", "road": "AP-9", "km": 11,
            "province": "Pontevedra", "latitude": 42.51, "longitude": -8.51,
        },
    ]
    monkeypatch.setattr(incidencias, "fetch", lambda fetcher: (incidents, {"name": "x"}))
    monkeypatch.setattr(camaras, "fetch", lambda fetcher: ([], {"name": "x"}))
    monkeypatch.setattr(radares, "fetch", lambda fetcher: ([], {"name": "x"}))
    payload = cerca.build(
        object(), lat=42.5, lon=-8.5, radius_km=3, include_chargers=False, limit=1
    )
    assert payload["returned"]["incidents"] == 1
    assert payload["counts"]["incidents"] == 2
