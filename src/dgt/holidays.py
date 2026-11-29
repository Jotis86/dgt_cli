"""Festivos para evaluar los horarios de las ZBE.

No pretende ser un calendario laboral completo: cubre los festivos nacionales y los locales
más estables de las ciudades con ZBE publicada. Las reglas DATEX que excluyen festivos se
evalúan con esta tabla; el resto se marca como no verificado.
"""

from __future__ import annotations

from datetime import date

from .normalize import norm_text

NATIONAL: dict[int, set[date]] = {
    2025: {
        date(2025, 1, 1),
        date(2025, 1, 6),
        date(2025, 4, 18),
        date(2025, 5, 1),
        date(2025, 8, 15),
        date(2025, 10, 12),
        date(2025, 12, 8),
        date(2025, 12, 25),
    },
    2026: {
        date(2026, 1, 1),
        date(2026, 1, 6),
        date(2026, 4, 3),
        date(2026, 5, 1),
        date(2026, 8, 15),
        date(2026, 10, 12),
        date(2026, 11, 2),
        date(2026, 12, 8),
        date(2026, 12, 25),
    },
    2027: {
        date(2027, 1, 1),
        date(2027, 1, 6),
        date(2027, 3, 26),
        date(2027, 5, 1),
        date(2027, 8, 15),
        date(2027, 10, 12),
        date(2027, 12, 8),
        date(2027, 12, 25),
    },
}

# Festivos autonómicos/locales estables. Los variables (Corpus, fallas, etc.) se revisan a mano.
LOCAL: dict[str, set[date]] = {
    "madrid": {date(2026, 5, 2)},
    "barcelona": {
        date(2025, 6, 24),
        date(2025, 9, 11),
        date(2025, 9, 24),
        date(2026, 6, 24),
        date(2026, 9, 11),
        date(2026, 9, 24),
    },
    "valencia": {
        date(2025, 3, 19),
        date(2025, 10, 9),
        date(2026, 3, 19),
        date(2026, 10, 9),
    },
    "sevilla": {date(2026, 6, 4)},
    "bilbao": set(),
}

ALIASES = {
    "sevillacartuja": "sevilla",
    "sevilla": "sevilla",
    "madrid": "madrid",
    "barcelona": "barcelona",
    "valencia": "valencia",
    "bilbao": "bilbao",
}


def city_key(slug: str | None) -> str | None:
    if not slug:
        return None
    key = norm_text(slug).replace("-", "").replace(" ", "")
    return ALIASES.get(key, key)


def is_holiday(day: date, city: str | None = None) -> bool:
    if day in NATIONAL.get(day.year, set()):
        return True
    key = city_key(city)
    if key and day in LOCAL.get(key, set()):
        return True
    return False


def coverage(city: str | None = None) -> str:
    key = city_key(city)
    if key in LOCAL:
        return "nacional+local"
    return "nacional"
