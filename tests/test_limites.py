from __future__ import annotations

import pytest

from dgt.datex import parse_xml
from dgt.errors import UsageError
from dgt.providers import limites

from .support import fixture, make_fetcher, static_handler

URL = "https://nap.dgt.es/tnits/limitesVelocidad.xml"


def parsed():
    return limites.parse(parse_xml(fixture("limites.xml"), source="test"))


def test_parse_excludes_remove_by_default():
    items = parsed()
    assert len(items) == 3
    assert all(item["action"] != "Remove" for item in items)
    assert len(limites.parse(parse_xml(fixture("limites.xml"), source="test"), include_removed=True)) == 4


def test_filter_by_road_direction_and_removed():
    items = limites.parse(
        parse_xml(fixture("limites.xml"), source="test"), include_removed=True
    )
    assert len(limites.filter_items(items, carretera="A1")) == 2
    assert len(limites.filter_items(items, carretera="A1", include_removed=True)) == 3
    assert len(limites.filter_items(items, sentido="increasing")) == 1
    assert limites.filter_items(items, carretera="AP-9")[0]["limit_kmh"] == 60.0
    with pytest.raises(UsageError):
        limites.filter_items(items, sentido="inventado")


def test_fetch(tmp_path):
    fetcher = make_fetcher(tmp_path, static_handler({URL: fixture("limites.xml")}))
    items, source = limites.fetch(fetcher)
    assert len(items) == 4
    assert source["url"] == URL


def test_empty_note_explains_missing_roads():
    items = parsed()
    assert limites.empty_note(items, limites.filter_items(items, carretera="A1"), "A1") is None
    assert "no incluye límites de A-52" in (limites.empty_note(items, [], "A52") or "")
    assert "con esos filtros" in (limites.empty_note(items, [], "A1") or "")
    assert limites.empty_note(items, [], None) is None
