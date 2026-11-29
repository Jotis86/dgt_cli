from __future__ import annotations

from dgt.datex import parse_xml
from dgt.providers import ubicaciones

from .support import fixture


def test_motos_parse_and_filter():
    items = ubicaciones.parse_motos(parse_xml(fixture("motos.xml"), source="test"))
    assert len(items) == 1
    assert items[0]["road"] == "AP-9"
    assert items[0]["province"] == "Pontevedra"
    assert items[0]["length_m"] == 1500.0
    assert len(ubicaciones.filter_sections(items, provincia="pontevedra")) == 1


def test_camino_swaps_inverted_coordinates_and_parses_km():
    items = ubicaciones.parse_camino(parse_xml(fixture("camino.xml"), source="test"))
    assert len(items) == 1
    item = items[0]
    assert round(item["latitude"], 3) == 42.801
    assert round(item["longitude"], 3) == -7.612
    assert item["km"] == 0.32
    assert item["stage"].startswith("28.")
    assert item["province"] == "LUGO"
    assert len(ubicaciones.filter_sections(items, tramo="sarria")) == 1
