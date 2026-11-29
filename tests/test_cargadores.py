from __future__ import annotations

from dgt.providers import cargadores

from .support import fixture, make_fetcher, static_handler

URL = "https://nap.dgt.es/datex2/v3/miterd/EnergyInfrastructureTablePublication/electrolineras.xml"


def test_parse_chargers_converts_watts_to_kw():
    items = cargadores.parse_from_bytes(fixture("cargadores.xml").encode())
    assert len(items) == 2
    vigo = items[0]
    assert vigo["municipality"] == "Vigo"
    assert vigo["max_power_kw"] == 350.0
    assert vigo["connector_types"] == ["CCS"]
    assert vigo["connectors"][0]["current"] == 348.0
    madrid = items[1]
    assert madrid["max_power_kw"] == 22.0
    assert madrid["connector_types"] == ["Type 2"]


def test_filter_by_place_power_and_connector():
    items = cargadores.parse_from_bytes(fixture("cargadores.xml").encode())
    assert [item["id"] for item in cargadores.filter_items(items, cerca="Vigo")] == ["site-1"]
    assert [item["id"] for item in cargadores.filter_items(items, potencia=50)] == ["site-1"]
    assert [item["id"] for item in cargadores.filter_items(items, conector="CCS")] == ["site-1"]
    assert [item["id"] for item in cargadores.filter_items(items, conector="type2")] == ["site-2"]
    assert [item["id"] for item in cargadores.filter_items(items, provincia="madrid")] == [
        "site-2"
    ]


def test_filter_by_coordinates_and_radius():
    items = cargadores.parse_from_bytes(fixture("cargadores.xml").encode())
    near = cargadores.filter_items(items, cerca="42.2165,-8.6872", radius_km=1)
    assert [item["id"] for item in near] == ["site-1"]
    assert near[0]["distance_km"] == 0.0


def test_fetch_builds_and_reuses_derived_index(tmp_path):
    calls = {"n": 0}

    def counting(request):
        calls["n"] += 1
        return static_handler({URL: fixture("cargadores.xml")})(request)

    fetcher = make_fetcher(tmp_path, counting)
    first, _ = cargadores.fetch(fetcher)
    second, _ = cargadores.fetch(fetcher)
    assert len(first) == 2
    assert len(second) == 2
    assert calls["n"] == 1
