"""Auditoría de campos nulos sobre las fuentes reales.

No sustituye a los tests live, pero detecta deriva de datos: si un parser deja de rellenar la vía,
la provincia o las coordenadas, aquí se ve el porcentaje antes de que un usuario lo reporte.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from .errors import DgtError
from .http import Fetcher
from .providers import camaras, cargadores, incidencias, paneles, radares, ubicaciones


@dataclass(frozen=True)
class Spec:
    name: str
    fields: tuple[str, ...]
    loader: Callable[[], list[dict[str, Any]]]
    threshold: float = 0.0


def _missing(item: dict[str, Any], field: str) -> bool:
    value = item.get(field)
    if value is None or value == "":
        return True
    if isinstance(value, (list, tuple, dict)) and not value:
        return True
    return False


def run(fetcher: Fetcher, *, include_chargers: bool = False) -> dict[str, Any]:
    specs = [
        Spec(
            "incidencias",
            ("road", "province", "km", "latitude", "longitude", "started_at"),
            lambda: incidencias.fetch(fetcher)[0],
        ),
        Spec(
            "camaras",
            ("road", "province", "km", "image_url", "latitude", "longitude"),
            lambda: camaras.fetch(fetcher)[0],
        ),
        Spec(
            "paneles",
            ("road", "province", "km", "messages"),
            lambda: paneles.fetch(fetcher)[0],
        ),
        Spec(
            "radares",
            ("road", "province", "km", "latitude", "longitude"),
            lambda: radares.fetch(fetcher)[0],
        ),
        Spec(
            "tramos_motos",
            ("road", "province", "km", "latitude", "longitude"),
            lambda: ubicaciones.fetch_motos(fetcher)[0],
        ),
        Spec(
            "camino",
            ("road", "province", "km"),
            lambda: ubicaciones.fetch_camino(fetcher)[0],
            threshold=0.1,
        ),
    ]
    if include_chargers:
        specs.append(
            Spec(
                "cargadores",
                (
                    "name",
                    "municipality",
                    "province",
                    "latitude",
                    "longitude",
                    "max_power_kw",
                ),
                lambda: cargadores.fetch(fetcher)[0],
            )
        )

    results = []
    for spec in specs:
        try:
            items = spec.loader()
        except DgtError as error:
            results.append(
                {
                    "name": spec.name,
                    "ok": False,
                    "count": 0,
                    "error": error.to_payload()["error"],
                }
            )
            continue
        total = len(items)
        fields = {}
        ok = True
        for field in spec.fields:
            missing = sum(1 for item in items if _missing(item, field))
            rate = (missing / total) if total else 1.0
            passed = rate <= spec.threshold
            ok = ok and passed
            fields[field] = {
                "missing": missing,
                "rate": round(rate, 4),
                "ok": passed,
            }
        results.append(
            {
                "name": spec.name,
                "ok": ok,
                "count": total,
                "fields": fields,
            }
        )

    return {
        "ok": all(item["ok"] for item in results),
        "sources": results,
        "count": len(results),
    }
