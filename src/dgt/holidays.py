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

REGION_BY_CITY: dict[str, str] = {
    "acoruna": "galicia",
    "alcaladehenares": "madrid",
    "alicante": "valencia",
    "avila": "castillaleon",
    "barcelona": "cataluna",
    "benidorm": "valencia",
    "bilbao": "paisvasco",
    "cartagena": "murcia",
    "castellon": "valencia",
    "cerdanyoladelvalles": "cataluna",
    "donostiasansebastian": "paisvasco",
    "doshermanas": "andalucia",
    "elpratdellobregat": "cataluna",
    "fuenlabrada": "madrid",
    "gava": "cataluna",
    "girona": "cataluna",
    "granada": "andalucia",
    "granollers": "cataluna",
    "lasrozas": "madrid",
    "lleida": "cataluna",
    "madrid": "madrid",
    "malaga": "andalucia",
    "manlleu": "cataluna",
    "mataro": "cataluna",
    "molinadesegura": "murcia",
    "motril": "andalucia",
    "oviedo": "asturias",
    "palma": "baleares",
    "pamplonaensanche": "navarra",
    "pontevedra": "galicia",
    "reus": "cataluna",
    "rondasdebarcelona": "cataluna",
    "rubi": "cataluna",
    "sabadell": "cataluna",
    "salamanca": "castillaleon",
    "santboidellobregat": "cataluna",
    "santcugatdelvalles": "cataluna",
    "santjoandespi": "cataluna",
    "sevillacartuja": "andalucia",
    "sevilla": "andalucia",
    "tarragona": "cataluna",
    "terrasa": "cataluna",
    "torremolinos": "andalucia",
    "valencia": "valencia",
    "valladolid": "castillaleon",
    "viladecans": "cataluna",
    "vitoriagasteiz": "paisvasco",
}

# Festivos autonómicos estables. Los locales variables se revisan a mano.
REGIONAL: dict[str, set[date]] = {
    "madrid": {date(2025, 5, 2), date(2026, 5, 2), date(2027, 5, 2)},
    "cataluna": {
        date(2025, 6, 24), date(2025, 9, 11), date(2025, 12, 26),
        date(2026, 6, 24), date(2026, 9, 11), date(2026, 12, 26),
        date(2027, 6, 24), date(2027, 9, 11), date(2027, 12, 26),
    },
    "valencia": {
        date(2025, 3, 19), date(2025, 10, 9),
        date(2026, 3, 19), date(2026, 10, 9),
        date(2027, 3, 19), date(2027, 10, 9),
    },
    "andalucia": {
        date(2025, 2, 28), date(2026, 2, 28), date(2027, 2, 28),
    },
    "galicia": {date(2025, 7, 25), date(2026, 7, 25), date(2027, 7, 25)},
    "asturias": {date(2025, 9, 8), date(2026, 9, 8), date(2027, 9, 8)},
    "baleares": {date(2025, 3, 1), date(2026, 3, 1), date(2027, 3, 1)},
    "navarra": {date(2025, 12, 3), date(2026, 12, 3), date(2027, 12, 3)},
    "castillaleon": {date(2025, 4, 23), date(2026, 4, 23), date(2027, 4, 23)},
    "murcia": {date(2025, 6, 9), date(2026, 6, 9), date(2027, 6, 9)},
    "paisvasco": {date(2025, 7, 25), date(2026, 7, 25), date(2027, 7, 25)},
}

# Festivos estrictamente locales y estables.
LOCAL: dict[str, set[date]] = {
    "barcelona": {date(2025, 9, 24), date(2026, 9, 24), date(2027, 9, 24)},
    "sevilla": {date(2026, 6, 4)},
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


def region_for(city: str | None = None) -> str | None:
    key = city_key(city)
    return REGION_BY_CITY.get(key or "")


def is_holiday(day: date, city: str | None = None) -> bool:
    if day in NATIONAL.get(day.year, set()):
        return True
    key = city_key(city)
    region = region_for(key)
    if region and day in REGIONAL.get(region, set()):
        return True
    if key and day in LOCAL.get(key, set()):
        return True
    return False


def coverage(city: str | None = None) -> str:
    key = city_key(city)
    region = region_for(key)
    if region and key in LOCAL:
        return "nacional+regional+local"
    if region:
        return "nacional+regional"
    return "nacional"
