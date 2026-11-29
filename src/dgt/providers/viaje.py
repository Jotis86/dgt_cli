"""Vista de viaje: cruza incidencias, obras, V16, grúas, radares, cámaras y paneles por vía."""

from __future__ import annotations

import concurrent.futures
from typing import Any, Iterable

from ..errors import UsageError
from ..http import Fetcher
from ..normalize import normalize_road
from . import camaras, incidencias, paneles, radares


def _roads(value: Iterable[str]) -> list[str]:
    roads: list[str] = []
    for raw in value:
        for part in str(raw).split(","):
            road = normalize_road(part)
            if road and road not in roads:
                roads.append(road)
    if not roads:
        raise UsageError("--ruta necesita al menos una carretera, por ejemplo: --ruta AP-9,A-52")
    return roads


def build(fetcher: Fetcher, route: Iterable[str]) -> dict[str, Any]:
    roads = _roads(route)

    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        incident_future = pool.submit(incidencias.fetch, fetcher)
        cameras_future = pool.submit(camaras.fetch, fetcher)
        panels_future = pool.submit(paneles.fetch, fetcher)
        radars_future = pool.submit(radares.fetch, fetcher)

        incidents, incidents_source = incident_future.result()
        camera_items, cameras_source = cameras_future.result()
        panel_items, panels_source = panels_future.result()
        radar_items, radars_source = radars_future.result()

    result: dict[str, Any] = {}
    summary = {
        "incidents": 0,
        "works": 0,
        "v16": 0,
        "assistance": 0,
        "radars": 0,
        "cameras": 0,
        "panels": 0,
    }
    for road in roads:
        merged = incidencias.dedupe(
            incidencias.filter_items(
                incidents, carretera=road, kinds={"normal", "v16", "grua"}
            )
        )
        normal = [item for item in merged if item.get("kind") == "normal"]
        works = [item for item in normal if item.get("category") == "obras"]
        v16 = [item for item in merged if item.get("kind") == "v16"]
        gruas = [item for item in merged if item.get("kind") == "grua"]
        radars = radares.filter_items(radar_items, carretera=road)
        cameras = camaras.filter_items(camera_items, carretera=road)
        panels = paneles.filter_items(panel_items, carretera=road)
        result[road] = {
            "incidents": normal,
            "works": works,
            "v16": v16,
            "assistance": gruas,
            "radars": radars,
            "cameras": cameras,
            "panels": panels,
        }
        summary["incidents"] += len(normal)
        summary["works"] += len(works)
        summary["v16"] += len(v16)
        summary["assistance"] += len(gruas)
        summary["radars"] += len(radars)
        summary["cameras"] += len(cameras)
        summary["panels"] += len(panels)

    return {
        "route": roads,
        "summary": summary,
        "roads": result,
        "sources": [
            incidents_source,
            cameras_source,
            panels_source,
            radars_source,
        ],
    }
