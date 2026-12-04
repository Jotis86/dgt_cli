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


# De lo que más puede afectar a un viaje a lo que menos.
_PRIORITY = ("accidente", "restriccion", "retencion", "meteorologia", "obstaculo", "obras", "otro")
_INCIDENT_FIELDS = ("category", "management", "km", "municipality", "direction", "description", "started_at")


def _pick(item: dict[str, Any], fields: Iterable[str]) -> dict[str, Any]:
    return {key: item[key] for key in fields if item.get(key) not in (None, "", [])}


def _rank(item: dict[str, Any]) -> int:
    category = item.get("category")
    return _PRIORITY.index(category) if category in _PRIORITY else len(_PRIORITY)


def brief(payload: dict[str, Any], *, limit: int = 5) -> dict[str, Any]:
    """Resumen de `build` que cabe en el contexto de un agente.

    Ordena las incidencias por importancia, recorta cada lista a `limit` e indica en `omitted`
    cuántos elementos se han quedado fuera.
    """
    roads: dict[str, Any] = {}
    for road, data in payload["roads"].items():
        panels = []
        for panel in data["panels"]:
            text = " / ".join(m["text"] for m in panel.get("messages") or [] if m.get("text"))
            if text:
                panels.append({**_pick(panel, ("km", "road_destination")), "text": text})
        lists = {
            "incidents": [_pick(i, _INCIDENT_FIELDS) for i in sorted(data["incidents"], key=_rank)],
            "v16": [_pick(i, ("km", "municipality", "direction", "started_at")) for i in data["v16"]],
            "radars": [_pick(i, ("kind", "km", "direction")) for i in data["radars"]],
            "panels": panels,
        }
        entry: dict[str, Any] = {name: items[:limit] for name, items in lists.items()}
        entry["omitted"] = {
            name: len(items) - limit for name, items in lists.items() if len(items) > limit
        }
        roads[road] = entry
    return {
        "route": payload["route"],
        "summary": payload["summary"],
        "roads": roads,
        "sources": [_pick(s, ("name", "fetched_at", "stale")) for s in payload["sources"]],
        "hint": "Para ver más, usa dgt_incidencias, dgt_radares, dgt_paneles o dgt_camaras "
        "con la carretera.",
    }
