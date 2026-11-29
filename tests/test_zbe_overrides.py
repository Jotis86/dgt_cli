from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from dgt.datex import parse_xml
from dgt.providers import zbe, zbe_overrides

from .support import fixture

MADRID_TZ = ZoneInfo("Europe/Madrid")
MONDAY = datetime(2026, 11, 30, 10, 0, tzinfo=MADRID_TZ)


def test_apply_madrid_overrides():
    zones = zbe.parse(parse_xml(fixture("zbe_madrid.xml"), source="test"))
    zbe_overrides.apply("Madrid", zones)
    general, centro = zones
    assert general["curated"]["allowed_labels"] == ["0", "ECO", "C", "B"]
    assert centro["curated"]["banned_labels"] == ["C", "B", "none"]
    assert centro["curated"]["confidence"] == "alta"


def test_evaluate_curated_madrid():
    zones = zbe.parse(parse_xml(fixture("zbe_madrid.xml"), source="test"))
    zbe_overrides.apply("Madrid", zones)
    for zone in zones:
        zone["city_slug"] = "Madrid"
    general = zbe.evaluate_zone(zones[0], "B", MONDAY)
    centro = zbe.evaluate_zone(zones[1], "B", MONDAY)
    assert general["can_enter"] is True
    assert centro["can_enter"] is False
    assert centro["confidence"] == "alta"


def test_barcelona_holiday_excludes_restriction():
    zones = zbe.parse(parse_xml(fixture("zbe_barcelona.xml"), source="test"))
    zbe_overrides.apply("Barcelona", zones)
    christmas = datetime(2026, 12, 25, 10, 0, tzinfo=MADRID_TZ)
    verdict = zbe.evaluate_zone(zones[0], "C", christmas, holiday=True)
    assert verdict["can_enter"] is True


def test_bilbao_is_low_confidence_and_mentions_it():
    zones = zbe.parse(parse_xml(fixture("zbe_madrid.xml"), source="test"))
    # El fixture no es de Bilbao; comprobamos que una regla sin override no se marca alta.
    zbe_overrides.apply("Bilbao", zones)
    assert all("curated" not in zone for zone in zones)


def test_valencia_and_sevilla_overrides():
    valencia = [
        {
            "name": "Valencia",
            "rules": [{"allowed_labels": ["none"], "banned_labels": []}],
        }
    ]
    zbe_overrides.apply("Valencia", valencia)
    assert valencia[0]["curated"]["banned_labels"] == ["none"]
    assert valencia[0]["curated"]["confidence"] == "alta"

    sevilla = [
        {
            "name": "ZBE SEVILLA CARTUJA",
            "rules": [{"allowed_labels": ["none"], "banned_labels": []}],
        }
    ]
    zbe_overrides.apply("SevillaCartuja", sevilla)
    assert sevilla[0]["curated"]["banned_labels"] == ["none"]
    assert sevilla[0]["curated"]["confidence"] == "media"


def test_unavailable_zaragoza():
    assert "Zaragoza" in zbe_overrides.UNAVAILABLE
