"""Reglas curadas para las ZBE con más tráfico.

El NAP publica DATEX, pero usa `negate` de forma inconsistente y a veces omite la lista de
etiquetas. Estas fichas corrigen lo que ya está verificado contra la fuente oficial y marcan
con `confidence` lo que sigue siendo una interpretación. No sustituyen a la ordenanza.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..normalize import norm_text

REVIEWED_AT = "2026-11-29"


@dataclass(frozen=True)
class CuratedZone:
    match: str
    allowed_labels: tuple[str, ...] | None = None
    banned_labels: tuple[str, ...] | None = None
    confidence: str = "alta"
    note: str = ""
    url: str | None = None
    reviewed_at: str = REVIEWED_AT


OVERRIDES: dict[str, list[CuratedZone]] = {
    "Madrid": [
        CuratedZone(
            match="distrito centro",
            allowed_labels=("0", "ECO"),
            banned_labels=("C", "B", "none"),
            confidence="alta",
            url="https://madrid.es/go/zbe",
            note="Distrito Centro: solo 0 y ECO, según la regla publicada.",
        ),
        CuratedZone(
            match="plaza elíptica",
            allowed_labels=("0", "ECO", "C", "B"),
            banned_labels=("none",),
            confidence="alta",
            url="https://madrid.es/go/zbe",
            note="Plaza Elíptica: prohibido circular sin distintivo.",
        ),
        CuratedZone(
            match="madrid (madrid zbe)",
            allowed_labels=("0", "ECO", "C", "B"),
            banned_labels=("none",),
            confidence="alta",
            url="https://madrid.es/go/zbe",
            note="ZBE de Madrid: prohibido circular sin distintivo.",
        ),
    ],
    "Barcelona": [
        CuratedZone(
            match="barcelona",
            allowed_labels=("0", "ECO", "B"),
            banned_labels=("C", "none"),
            confidence="alta",
            url="https://zbe.barcelona",
            note="Rondes de Barcelona: 0, ECO y B pueden circular en el horario publicado.",
        )
    ],
    "Valencia": [
        CuratedZone(
            match="valencia",
            allowed_labels=("0", "ECO", "C", "B"),
            banned_labels=("none",),
            confidence="alta",
            url="https://www.valencia.es/zbe",
            note="Valencia: prohibido circular sin distintivo.",
        )
    ],
    "SevillaCartuja": [
        CuratedZone(
            match="sevilla",
            allowed_labels=("0", "ECO", "C", "B"),
            banned_labels=("none",),
            confidence="media",
            url="https://www.sevilla.org/zbe",
            note="Sevilla Cartuja: el DATEX solo publica la prohibición de 'sin distintivo'.",
        )
    ],
    "Bilbao": [
        CuratedZone(
            match="bilbao",
            confidence="baja",
            note=(
                "El DATEX lista todas las etiquetas dentro de un grupo negado; no permite "
                "afirmar una prohibición por etiqueta. Comprueba la ordenanza municipal."
            ),
        )
    ],
}

# Ciudades que la gente busca pero que no publican ZBE en el NAP.
UNAVAILABLE = {
    "Zaragoza": "Zaragoza no aparece en el índice de ZBE del NAP (46 ciudades publicadas).",
    "Sevilla": "El NAP publica la zona 'SevillaCartuja', no el municipio completo.",
}


@dataclass
class Applied:
    zone: dict[str, Any]
    curated: CuratedZone | None
    extra: dict[str, Any] = field(default_factory=dict)


def apply(slug: str, zones: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rules = OVERRIDES.get(slug, [])
    for zone in zones:
        name = norm_text(zone.get("name") or "")
        match = next((rule for rule in rules if norm_text(rule.match) in name), None)
        if match is None:
            continue
        zone["curated"] = {
            "allowed_labels": list(match.allowed_labels) if match.allowed_labels else None,
            "banned_labels": list(match.banned_labels) if match.banned_labels else None,
            "confidence": match.confidence,
            "note": match.note,
            "url": match.url,
            "reviewed_at": match.reviewed_at,
        }
    return zones
