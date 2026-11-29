from __future__ import annotations

from dgt.datex import parse_xml
from dgt.providers import camaras, paneles

from .support import fixture


def test_cameras_parse_and_filter():
    items = camaras.parse(parse_xml(fixture("camaras.xml"), source="test"))
    assert len(items) == 2
    assert items[0]["image_url"].endswith("101.jpg")
    assert camaras.filter_items(items, carretera="a52")[0]["id"] == "102"
    assert len(camaras.filter_items(items, provincia="pontevedra")) == 1


def test_panels_join_locations_and_dedupe_messages():
    locations = paneles.parse_locations(parse_xml(fixture("vms_locations.xml"), source="test"))
    current = paneles.parse_current(parse_xml(fixture("vms_current.xml"), source="test"))
    assert locations["5001"]["road"] == "AP-9"
    assert current[0]["id"] == "5001"
    assert len(current[0]["messages"]) == 1
    assert "PLZ. OURENSE" in current[0]["messages"][0]["text"]
    assert current[0]["messages"][0]["pictograms"][0].endswith("P33I.png")


def test_panels_filter_by_road():
    locations = paneles.parse_locations(parse_xml(fixture("vms_locations.xml"), source="test"))
    current = paneles.parse_current(parse_xml(fixture("vms_current.xml"), source="test"))
    merged = [{**locations.get(panel["id"], {}), **panel} for panel in current]
    selected = paneles.filter_items(merged, carretera="A-52")
    assert len(selected) == 1
    assert selected[0]["id"] == "5002"
    assert "NIEBLA" in selected[0]["messages"][0]["text"]
