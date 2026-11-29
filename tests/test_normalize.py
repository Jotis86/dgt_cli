from __future__ import annotations

import pytest

from dgt.errors import UsageError
from dgt.normalize import (
    city_key,
    humanize_slug,
    normalize_plate,
    normalize_road,
    parse_latlon,
    province_matches,
    resolve_city,
)

SLUGS = ["ACoruña", "Barcelona", "Madrid", "SevillaCartuja", "Terrasa", "VitoriaGasteiz"]


def test_plate_normalization_and_validation():
    assert normalize_plate(" 1234 abc ") == "1234ABC"
    assert normalize_plate("m-1234-ab") == "M1234AB"
    with pytest.raises(UsageError):
        normalize_plate("")
    with pytest.raises(UsageError):
        normalize_plate("!!!")


def test_road_normalization():
    assert normalize_road("ap9") == "AP-9"
    assert normalize_road("N 400") == "N-400"
    assert normalize_road("A-6") == "A-6"
    assert normalize_road(" z-40 ") == "Z-40"


def test_province_matches_handles_inverted_names():
    assert province_matches("CORUÑA, A", "a coruña")
    assert province_matches("PONTEVEDRA", "pontevedra")
    assert province_matches("BALEARS, ILLES", "baleares")
    assert not province_matches("Lugo", "pontevedra")


def test_city_resolution_with_aliases():
    assert resolve_city("madrid", SLUGS) == "Madrid"
    assert resolve_city("Sevilla", SLUGS) == "SevillaCartuja"
    assert resolve_city("Terrassa", SLUGS) == "Terrasa"
    assert resolve_city("A Coruña", SLUGS) == "ACoruña"
    assert resolve_city("Vitoria", SLUGS) == "VitoriaGasteiz"
    assert resolve_city("Valencia", SLUGS) is None


def test_city_key_keeps_lowercase_letters():
    assert city_key("A Coruña") == "acoruna"
    assert city_key("Sant Joan Despí") == "santjoandespi"


def test_humanize_slug():
    assert humanize_slug("ACoruña") == "A Coruña"
    assert humanize_slug("Terrasa") == "Terrassa"
    assert humanize_slug("SevillaCartuja") == "Sevilla (Cartuja)"
    assert humanize_slug("Sabadell") == "Sabadell"


def test_parse_latlon():
    assert parse_latlon("41.65,-0.88") == (41.65, -0.88)
    assert parse_latlon("41.65 -0.88") == (41.65, -0.88)
    assert parse_latlon("Vigo") is None
