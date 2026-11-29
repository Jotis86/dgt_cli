from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from dgt.datex import parse_xml
from dgt.errors import NotFoundError, UsageError
from dgt.providers import zbe

from .support import fixture, make_fetcher, static_handler

INDEX = "https://nap.dgt.es/datex2/v3/dgt/zbe/ControledZonePublication/"
MADRID = INDEX + "Madrid.xml"
BARCELONA = INDEX + "Barcelona.xml"
MONDAY = datetime(2026, 11, 30, 10, 0, tzinfo=ZoneInfo("Europe/Madrid"))


TWO_CITIES = '<a href="Madrid.xml">Madrid</a><a href="Barcelona.xml">Barcelona</a>'


def handler():
    return static_handler(
        {
            MADRID: fixture("zbe_madrid.xml"),
            BARCELONA: fixture("zbe_barcelona.xml"),
            INDEX: TWO_CITIES,
        }
    )


def test_all_cities(tmp_path):
    fetcher = make_fetcher(tmp_path, handler())
    payload = zbe.all_cities(fetcher, limit=2)
    assert payload["count"] == 2
    assert payload["error_count"] == 0
    assert payload["rows"]
    assert {city["city"] for city in payload["cities"]} == {"Madrid", "Barcelona"}


def test_all_cities_reports_failed_city(tmp_path):
    mapping = {MADRID: fixture("zbe_madrid.xml"), INDEX: TWO_CITIES}
    fetcher = make_fetcher(tmp_path, static_handler(mapping))
    payload = zbe.all_cities(fetcher, limit=2)
    assert payload["error_count"] == 1
    assert payload["errors"][0]["slug"] == "Barcelona"


def test_unknown_zone_and_outside_schedule():
    zone = {
        "name": "Z",
        "rules": [{"schedule": [], "allowed_labels": [], "banned_labels": []}],
        "unknown_conditions": False,
        "city_slug": "Lugo",
    }
    verdict = zbe.evaluate_zone(zone, "B", MONDAY)
    assert verdict["can_enter"] is None

    outside = {
        "name": "Z",
        "rules": [
            {
                "schedule": [{"day": "L", "start": "08:00:00", "end": "09:00:00"}],
                "allowed_labels": ["0"],
                "banned_labels": ["B"],
            }
        ],
        "unknown_conditions": False,
        "city_slug": "Madrid",
    }
    assert zbe.evaluate_zone(outside, "B", MONDAY)["can_enter"] is True


def test_rule_validity_window():
    rule = {
        "schedule": [],
        "valid_from": "2027-01-01T00:00:00+01:00",
        "valid_to": None,
    }
    assert zbe.rule_applies(rule, MONDAY) is False


def test_summaries():
    assert zbe.summarize([]) == ("desconocido", None)
    assert zbe.summarize([{"can_enter": False}, {"can_enter": False}]) == ("no", False)
    assert zbe.summarize([{"can_enter": True}, {"can_enter": True}]) == ("si", True)
    assert zbe.summarize([{"can_enter": True}, {"can_enter": False}]) == ("depende", None)
    assert zbe.summarize([{"can_enter": None}, {"can_enter": None}]) == ("desconocido", None)
    assert zbe.summarize_point([]) == ("si", True)
    assert zbe.summarize_point([{"can_enter": False}, {"can_enter": True}]) == ("no", False)


def test_invalid_label_and_unavailable_city(tmp_path):
    with pytest.raises(UsageError):
        zbe.normalize_label("Z")
    fetcher = make_fetcher(tmp_path, handler())
    with pytest.raises(NotFoundError) as info:
        zbe.fetch_city(fetcher, "Zaragoza")
    assert "note" in info.value.to_payload()["error"]


def test_zone_labels_are_parsed():
    zones = zbe.parse(parse_xml(fixture("zbe_barcelona.xml"), source="test"))
    assert zones[0]["rules"][0]["label_inference"] == "heuristic"
    assert zones[0]["polygons"]


def test_zone_without_label_conditions_warns():
    zone = {
        "name": "Anillo 1",
        "rules": [{"schedule": [], "allowed_labels": [], "banned_labels": []}],
        "unknown_conditions": False,
        "city_slug": "Alicante",
    }
    verdict = zbe.evaluate_zone(zone, "B", MONDAY)
    assert verdict["can_enter"] is None
    assert any("no publica condiciones de etiqueta" in warning for warning in verdict["warnings"])


def test_confidence_for_uncurated_rules():
    zone = {
        "name": "Z",
        "rules": [
            {
                "schedule": [],
                "allowed_labels": ["0", "ECO", "C", "B"],
                "banned_labels": ["none"],
                "label_inference": "heuristic",
            }
        ],
    }
    confidence, reason = zbe._zone_confidence(zone, {})
    assert confidence == "media"
    assert "sin distintivo" in reason

    clean = {
        "name": "Z",
        "rules": [
            {
                "allowed_labels": ["0", "ECO"],
                "banned_labels": ["C", "B", "none"],
                "label_inference": "heuristic",
            }
        ],
    }
    confidence, reason = zbe._zone_confidence(clean, {})
    assert confidence == "media"
    assert "etiquetas limpias" in reason

    empty = {"name": "Z", "rules": [{"allowed_labels": [], "banned_labels": []}]}
    confidence, reason = zbe._zone_confidence(empty, {})
    assert confidence == "baja"
    assert "no publica" in reason
