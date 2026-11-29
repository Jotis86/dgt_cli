from __future__ import annotations

from dgt.geo import bbox, point_in_polygon, point_in_polygons

SQUARE = [(40.0, -4.0), (40.0, -3.0), (41.0, -3.0), (41.0, -4.0)]


def test_point_in_polygon():
    assert point_in_polygon(40.5, -3.5, SQUARE)
    assert not point_in_polygon(42.0, -3.5, SQUARE)
    assert not point_in_polygon(40.5, -5.0, SQUARE)


def test_point_in_polygons():
    second = [(39.0, -5.0), (39.0, -4.5), (39.5, -4.5), (39.5, -5.0)]
    assert point_in_polygons(39.2, -4.7, [SQUARE, second])
    assert not point_in_polygons(42.0, -4.7, [SQUARE, second])


def test_bbox():
    assert bbox([SQUARE]) == {
        "min_latitude": 40.0,
        "min_longitude": -4.0,
        "max_latitude": 41.0,
        "max_longitude": -3.0,
    }
    assert bbox([]) is None
