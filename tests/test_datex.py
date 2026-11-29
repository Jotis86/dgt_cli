from __future__ import annotations

from dgt.datex import (
    child,
    descriptor_values,
    local,
    parse_xml,
    point_coordinates,
    text,
    text_of,
    values,
)


def test_local_name_ignores_namespace():
    elem = parse_xml(b'<a xmlns="urn:x"><b>hola</b></a>', source="test")
    assert local(elem.tag) == "a"
    assert text_of(elem, "b") == "hola"


def test_values_and_descriptor_values():
    elem = parse_xml(
        b'<x xmlns="urn:x"><values><value lang="es">A-52</value>'
        b"<value>PONTEVEDRA</value></values></x>",
        source="test",
    )
    assert values(elem) == ["A-52", "PONTEVEDRA"]

    legacy = parse_xml(
        b"<x><descriptor><value>AP-9</value></descriptor></x>", source="test"
    )
    assert descriptor_values(legacy) == ["AP-9"]


def test_text_collapses_whitespace_and_nested_tags():
    elem = parse_xml(b"<x><y>  hola \n  mundo </y></x>", source="test")
    assert text(child(elem, "y")) == "hola mundo"


def test_point_coordinates_swaps_inverted_values():
    elem = parse_xml(
        b"<x><pointCoordinates><latitude>-7.612068</latitude>"
        b"<longitude>42.80107</longitude></pointCoordinates></x>",
        source="test",
    )
    lat, lon = point_coordinates(elem)
    assert round(lat or 0, 3) == 42.801
    assert round(lon or 0, 3) == -7.612


def test_point_coordinates_keeps_canary_islands():
    elem = parse_xml(
        b"<x><pointCoordinates><latitude>28.09</latitude>"
        b"<longitude>-15.55</longitude></pointCoordinates></x>",
        source="test",
    )
    assert point_coordinates(elem) == (28.09, -15.55)
