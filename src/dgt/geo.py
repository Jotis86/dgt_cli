"""Geometría mínima: distancia y punto en polígono."""

from __future__ import annotations

Point = tuple[float, float]
Polygon = list[Point]


def point_in_polygon(lat: float, lon: float, polygon: Polygon) -> bool:
    """Ray casting. Un punto justo en el borde puede caer a cualquiera de los dos lados."""
    if len(polygon) < 3:
        return False
    inside = False
    j = len(polygon) - 1
    for i in range(len(polygon)):
        yi, xi = polygon[i]
        yj, xj = polygon[j]
        if (xi > lon) != (xj > lon):
            slope = (yj - yi) / (xj - xi) if xj != xi else 0.0
            if lat < yi + (lon - xi) * slope:
                inside = not inside
        j = i
    return inside


def point_in_polygons(lat: float, lon: float, polygons: list[Polygon]) -> bool:
    return any(point_in_polygon(lat, lon, polygon) for polygon in polygons)


def bbox(polygons: list[Polygon]) -> dict[str, float] | None:
    points = [point for polygon in polygons for point in polygon]
    if not points:
        return None
    lats = [p[0] for p in points]
    lons = [p[1] for p in points]
    return {
        "min_latitude": round(min(lats), 6),
        "min_longitude": round(min(lons), 6),
        "max_latitude": round(max(lats), 6),
        "max_longitude": round(max(lons), 6),
    }
