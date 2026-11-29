from __future__ import annotations

from datetime import datetime, timezone

import pytest

from dgt.datex import parse_xml
from dgt.errors import UsageError
from dgt.providers import incidencias

from .support import fixture, make_fetcher, static_handler


def test_dat_ex_1_0_record_parses():
    items = incidencias.parse(parse_xml(fixture("incidencias_v1.xml"), source="test"))
    assert len(items) == 1
    item = items[0]
    assert item["road"] == "BV-4023"
    assert item["km"] == 15.0
    assert item["province"] == "Barcelona"
    assert item["category"] == "obras"
    assert item["direction"] == "bothWays"


def test_parse_since_relative_and_iso():
    now = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)
    assert incidencias.parse_since("2h", now) == datetime(2026, 11, 29, 10, 0, tzinfo=timezone.utc)
    assert incidencias.parse_since("30m", now) == datetime(2026, 11, 29, 11, 30, tzinfo=timezone.utc)
    assert incidencias.parse_since("2026-11-29T08:00:00+00:00", now).hour == 8
    with pytest.raises(UsageError):
        incidencias.parse_since("ayer")


def test_filter_by_since_active_and_text():
    items = incidencias.parse(parse_xml(fixture("incidencias.xml"), source="test"))
    since = datetime(2026, 11, 29, 9, 30, tzinfo=timezone.utc)
    selected = incidencias.filter_items(items, since=since, kinds={"normal", "v16", "grua"})
    assert all(item["id"] != "works1" for item in selected)
    assert [
        item["id"]
        for item in incidencias.filter_items(
            items, text="betanzos", kinds={"normal", "v16", "grua"}
        )
    ] == ["v16-1"]
    assert all(
        item["is_active"] for item in incidencias.filter_items(items, active_only=True)
    )


def test_dedupe_merges_v16_and_normal():
    normal = {
        "id": "n1",
        "kind": "normal",
        "road": "AP-9",
        "km": 16.579,
        "province": "A Coruña",
        "started_at": "2026-11-29T10:00:00+01:00",
        "description": None,
    }
    v16 = {
        "id": "v1",
        "kind": "v16",
        "road": "AP-9",
        "km": 16.579,
        "province": "A Coruña",
        "started_at": "2026-11-29T10:05:00+01:00",
        "description": "vehículo parado",
    }
    result = incidencias.dedupe([normal, v16])
    assert len(result) == 1
    assert result[0]["id"] == "v1"
    assert result[0]["description"] == "vehículo parado"


def test_fetch_many_sources(tmp_path):
    mapping = {
        "SituationPublication/datex2_v37.xml": fixture("incidencias.xml"),
        "sct/SituationPublication": fixture("incidencias.xml"),
        "dt-gv/SituationPublication": fixture("incidencias.xml"),
    }
    fetcher = make_fetcher(tmp_path, static_handler(mapping))
    items, refs = incidencias.fetch_many(fetcher, ["dgt", "sct", "gv"])
    assert len(items) == 18
    assert {item["source_key"] for item in items} == {"dgt", "sct", "gv"}
    assert len(refs) == 3
