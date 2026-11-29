from __future__ import annotations

from dgt.datex import parse_xml
from dgt.providers import radares

from .support import fixture


def test_radares_parse():
    items = radares.parse(parse_xml(fixture("radares.xml"), source="test"))
    assert len(items) == 2
    kinds = {item["kind"] for item in items}
    assert kinds == {"cinemometro", "velocidad_media"}
    first = next(item for item in items if item["kind"] == "cinemometro")
    assert first["road"] == "AP-9"
    assert first["km"] == 12.3
    assert first["province"] == "PONTEVEDRA"


def test_radares_filter():
    items = radares.parse(parse_xml(fixture("radares.xml"), source="test"))
    assert len(radares.filter_items(items, carretera="Z-40")) == 1
    assert radares.filter_items(items, carretera="Z-40")[0]["kind"] == "velocidad_media"
    assert len(radares.filter_items(items, provincia="pontevedra")) == 1
