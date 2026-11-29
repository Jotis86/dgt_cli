from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from dgt.datex import parse_xml
from dgt.errors import NotFoundError, UsageError
from dgt.providers import zbe

from .support import fixture, make_fetcher, static_handler

MADRID = "https://nap.dgt.es/datex2/v3/dgt/zbe/ControledZonePublication/Madrid.xml"
BARCELONA = "https://nap.dgt.es/datex2/v3/dgt/zbe/ControledZonePublication/Barcelona.xml"
INDEX = "https://nap.dgt.es/datex2/v3/dgt/zbe/ControledZonePublication/"
MONDAY = datetime(2026, 11, 30, 10, 0, tzinfo=ZoneInfo("Europe/Madrid"))


def handler():
    return static_handler(
        {
            MADRID: fixture("zbe_madrid.xml"),
            BARCELONA: fixture("zbe_barcelona.xml"),
            INDEX: fixture("zbe_index.html"),
            "distintivo-ambiental": fixture("etiqueta_b.html"),
        }
    )


def test_index_unquotes_and_sorts(tmp_path):
    fetcher = make_fetcher(tmp_path, handler())
    slugs = zbe.index(fetcher)
    assert "ACoruña" in slugs
    assert slugs == sorted(slugs)


def test_parse_madrid_uses_heuristic_correctly():
    zones = zbe.parse(parse_xml(fixture("zbe_madrid.xml"), source="test"))
    assert len(zones) == 2
    general, centro = zones
    assert general["rules"][0]["allowed_labels"] == ["0", "ECO", "C", "B"]
    assert general["rules"][0]["banned_labels"] == ["none"]
    assert general["rules"][0]["label_inference"] == "heuristic"
    assert centro["rules"][0]["allowed_labels"] == ["0", "ECO"]
    assert centro["rules"][0]["banned_labels"] == ["C", "B", "none"]


def test_barcelona_allows_clean_labels_and_bans_rest():
    zones = zbe.parse(parse_xml(fixture("zbe_barcelona.xml"), source="test"))
    rule = zones[0]["rules"][0]
    assert rule["allowed_labels"] == ["0", "ECO", "B"]
    assert rule["banned_labels"] == ["C", "none"]


def test_can_enter_madrid_depends_without_coordinates(tmp_path):
    fetcher = make_fetcher(tmp_path, handler())
    result = zbe.can_enter(fetcher, plate=None, city="madrid", label="B", at=MONDAY)
    assert result["answer"] == "depende"
    assert result["can_enter"] is None
    assert {zone["name"]: zone["can_enter"] for zone in result["zones"]} == {
        "Madrid (Madrid ZBE)": True,
        "Distrito Centro": False,
    }


def test_can_enter_madrid_zero_label(tmp_path):
    fetcher = make_fetcher(tmp_path, handler())
    result = zbe.can_enter(fetcher, plate=None, city="Madrid", label="0", at=MONDAY)
    assert result["answer"] == "si"
    assert result["can_enter"] is True


def test_can_enter_madrid_no_label(tmp_path):
    fetcher = make_fetcher(tmp_path, handler())
    result = zbe.can_enter(fetcher, plate=None, city="Madrid", label="sin", at=MONDAY)
    assert result["answer"] == "no"
    assert result["can_enter"] is False


def test_can_enter_with_coordinates_inside_centro(tmp_path):
    fetcher = make_fetcher(tmp_path, handler())
    result = zbe.can_enter(
        fetcher,
        plate=None,
        city="Madrid",
        label="B",
        at=MONDAY,
        latitude=40.415,
        longitude=-3.707,
    )
    assert result["answer"] == "no"
    assert result["inside_zbe"] is True
    assert "Distrito Centro" in [zone["name"] for zone in result["zones"]]


def test_can_enter_with_coordinates_outside(tmp_path):
    fetcher = make_fetcher(tmp_path, handler())
    result = zbe.can_enter(
        fetcher,
        plate=None,
        city="Madrid",
        label="B",
        at=MONDAY,
        latitude=41.50,
        longitude=-3.70,
    )
    assert result["answer"] == "si"
    assert result["inside_zbe"] is False
    assert result["zones"] == []


def test_barcelona_before_restricted_hours(tmp_path):
    fetcher = make_fetcher(tmp_path, handler())
    early = datetime(2026, 11, 30, 7, 0, tzinfo=ZoneInfo("Europe/Madrid"))
    result = zbe.can_enter(fetcher, plate=None, city="Barcelona", label="C", at=early)
    assert result["answer"] == "si"


def test_barcelona_during_restricted_hours(tmp_path):
    fetcher = make_fetcher(tmp_path, handler())
    result = zbe.can_enter(fetcher, plate=None, city="Barcelona", label="C", at=MONDAY)
    assert result["answer"] == "no"
    result_b = zbe.can_enter(fetcher, plate=None, city="Barcelona", label="B", at=MONDAY)
    assert result_b["answer"] == "si"


def test_zone_filter_and_unknown_city(tmp_path):
    fetcher = make_fetcher(tmp_path, handler())
    result = zbe.can_enter(
        fetcher, plate=None, city="Madrid", label="B", at=MONDAY, zone_filter="Centro"
    )
    assert [zone["name"] for zone in result["zones"]] == ["Distrito Centro"]
    with pytest.raises(NotFoundError):
        zbe.can_enter(fetcher, plate=None, city="Valencia", label="B", at=MONDAY)


def test_invalid_label():
    with pytest.raises(UsageError):
        zbe.normalize_label("Z")


def test_can_enter_with_plate_looks_up_label(tmp_path):
    fetcher = make_fetcher(tmp_path, handler())
    result = zbe.can_enter(fetcher, plate="B1234AB", city="Madrid", at=MONDAY)
    assert result["vehicle"]["label"] == "B"
    assert result["answer"] == "depende"


def test_zone_filter_no_match_raises(tmp_path):
    fetcher = make_fetcher(tmp_path, handler())
    with pytest.raises(NotFoundError):
        zbe.can_enter(
            fetcher, plate=None, city="Madrid", label="B", at=MONDAY, zone_filter="NoExiste"
        )


def test_invalid_manual_label(tmp_path):
    fetcher = make_fetcher(tmp_path, handler())
    with pytest.raises(UsageError):
        zbe.can_enter(fetcher, plate=None, city="Madrid", label="Z", at=MONDAY)
