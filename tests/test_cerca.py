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
    assert all(item["distance_km"] <= 3 for item in payload["incidents"])


def test_build_empty_area(tmp_path):
    fetcher = make_fetcher(tmp_path, handler())
    payload = cerca.build(
        fetcher, lat=28.0, lon=-15.0, radius_km=1, include_chargers=False, limit=10
    )
    assert payload["counts"] == {"incidents": 0, "cameras": 0, "radars": 0, "chargers": 0}
