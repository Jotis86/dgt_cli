from __future__ import annotations

import pytest

from dgt.datex import parse_xml
from dgt.errors import UsageError
from dgt.providers import incidencias

from .support import fixture


def parsed():
    return incidencias.parse(parse_xml(fixture("incidencias.xml"), source="test"))


def test_parse_fixture():
    items = parsed()
    assert len(items) == 6
    by_id = {item["id"]: item for item in items}
    assert by_id["acc1"]["category"] == "accidente"
    assert by_id["works1"]["category"] == "obras"
    assert by_id["v16-1"]["kind"] == "v16"
    assert by_id["grua-1"]["kind"] == "grua"
    assert by_id["weather1"]["category"] == "meteorologia"
    assert by_id["ret1"]["category"] == "retencion"


def test_carriageway_is_a_leaf_and_lanes_are_collected():
    accident = next(item for item in parsed() if item["id"] == "acc1")
    assert accident["carriageway"] == "unspecifiedCarriageway"
    assert accident["lanes"] == ["rightLane"]
    assert accident["road"] == "AP-9"
    assert accident["km"] == 12.3


def test_description_only_when_prose():
    retention = next(item for item in parsed() if item["id"] == "ret1")
    assert "AVERÍA" in retention["description"]


def test_filter_by_road_and_type():
    items = parsed()
    assert [item["id"] for item in incidencias.filter_items(items, carretera="AP9")] == ["acc1"]
    assert [item["id"] for item in incidencias.filter_items(items, tipo="obras")] == ["works1"]
    assert incidencias.filter_items(items, kinds={"v16"})[0]["id"] == "v16-1"


def test_filter_by_province_alias():
    items = parsed()
    assert [item["id"] for item in incidencias.filter_items(items, provincia="a coruña", kinds={"normal", "v16", "grua"})] == [
        "v16-1"
    ]
    assert [item["id"] for item in incidencias.filter_items(items, provincia="baleares")] == []


def test_unknown_type_is_usage_error():
    with pytest.raises(UsageError):
        incidencias.filter_items(parsed(), tipo="inventado")


def test_counts():
    items = incidencias.filter_items(parsed(), kinds={"normal"})
    counts = incidencias.counts(items)
    assert counts["accidente"] == 1
    assert counts["obras"] == 1
    assert sum(counts.values()) == len(items)
