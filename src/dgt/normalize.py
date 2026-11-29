"""Normalización de matrículas, carreteras, provincias y ciudades."""

from __future__ import annotations

import math
import re
import unicodedata
from typing import Iterable

from .errors import UsageError

_PLATE_CHARS = re.compile(r"[^A-Z0-9]")
_PLATE_OK = re.compile(r"^[A-Z0-9]{4,12}$")
_NEW_PLATE = re.compile(r"^\d{4}[BCDFGHJKLMNPRSTVWXYZ]{3}$")
_OLD_PLATE = re.compile(r"^[A-Z]{1,2}\d{4}[A-Z]{1,2}$")
_SPECIAL_PLATE = re.compile(r"^[CP]\d{4}[A-Z]{3}$")


def strip_accents(value: str) -> str:
    decomposed = unicodedata.normalize("NFD", value)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def norm_text(value: str) -> str:
    return strip_accents(value or "").casefold().strip()


def normalize_plate(value: str) -> str:
    plate = _PLATE_CHARS.sub("", (value or "").upper())
    if not plate:
        raise UsageError("la matrícula no puede estar vacía")
    if not _PLATE_OK.match(plate):
        raise UsageError(
            f"matrícula no válida: {value!r}. Ejemplos: 1234ABC, M1234AB, C1234ABC"
        )
    return plate


def plate_kind(plate: str) -> str:
    if _NEW_PLATE.match(plate):
        return "nueva"
    if _OLD_PLATE.match(plate):
        return "antigua"
    if _SPECIAL_PLATE.match(plate):
        return "especial"
    return "desconocida"


def normalize_road(value: str) -> str:
    road = (value or "").upper().replace(" ", "").replace("_", "")
    if not road:
        return ""
    # AP9 -> AP-9, N400 -> N-400, M30 -> M-30. Respeta A-6, AP-9, Z-40.
    match = re.match(r"^([A-Z]{1,3})(\d+)(.*)$", road)
    if match and "-" not in road:
        return f"{match.group(1)}-{match.group(2)}{match.group(3)}"
    return road


def road_matches(record_road: str | None, wanted: str | None) -> bool:
    if not wanted:
        return True
    if not record_road:
        return False
    return normalize_road(record_road) == normalize_road(wanted)


# Provincias y alias que no coinciden por simple substring.
PROVINCE_ALIASES: dict[str, str] = {
    "coruna": "a coruna",
    "la coruna": "a coruna",
    "acoruna": "a coruna",
    "orense": "ourense",
    "alava": "araba",
    "araba": "araba",
    "baleares": "illes balears",
    "islas baleares": "illes balears",
    "balears": "illes balears",
    "castellon": "castellon",
    "rioja": "la rioja",
    "madriz": "madrid",
    "gipuzkoa": "gipuzkoa",
    "guipuzcoa": "gipuzkoa",
    "bizkaia": "bizkaia",
    "vizcaya": "bizkaia",
    "asturias": "asturias",
    "principado de asturias": "asturias",
}


def province_key(value: str) -> str:
    key = norm_text(value)
    # El NAP a veces invierte el nombre: "CORUÑA, A", "RIOJA, LA", "BALEARS, ILLES".
    if "," in key:
        left, right = (part.strip() for part in key.split(",", 1))
        key = f"{right} {left}".strip()
    return PROVINCE_ALIASES.get(key, key)


def province_matches(record_province: str | None, wanted: str | None) -> bool:
    if not wanted:
        return True
    if not record_province:
        return False
    record_key = province_key(record_province)
    wanted_key = province_key(wanted)
    return wanted_key == record_key or wanted_key in record_key or record_key in wanted_key


CITY_ALIASES: dict[str, str] = {
    "sevilla": "sevillacartuja",
    "terrassa": "terrasa",
    "coruna": "acoruna",
    "a coruna": "acoruna",
    "la coruna": "acoruna",
    "san sebastian": "donostiasansebastian",
    "donostia": "donostiasansebastian",
    "vitoria": "vitoriagasteiz",
    "gasteiz": "vitoriagasteiz",
    "palma de mallorca": "palma",
    "palma": "palma",
    "alicante": "alicante",
    "alacant": "alicante",
    "castellon": "castellon",
    "castello": "castellon",
    "lleida": "lleida",
    "lerida": "lleida",
    "girona": "girona",
    "gerona": "girona",
    "oviedo": "oviedo",
    "sabadell": "sabadell",
    "alcala de henares": "alcaladehenares",
    "las rozas": "lasrozas",
    "el prat": "elpratdellobregat",
    "el prat de llobregat": "elpratdellobregat",
    "sant boi": "santboidellobregat",
    "sant joan despi": "santjoandespi",
    "sant cugat": "santcugatdelvalles",
    "cerdanyola": "cerdanyoladelvalles",
    "molina de segura": "molinadesegura",
    "dos hermanas": "doshermanas",
    "benidorm": "benidorm",
    "tarragona": "tarragona",
    "valencia": "valencia",
    "valladolid": "valladolid",
    "viladecans": "viladecans",
    "manlleu": "manlleu",
    "mataro": "mataro",
    "rubi": "rubi",
    "reus": "reus",
    "granollers": "granollers",
    "gava": "gava",
    "fuenlabrada": "fuenlabrada",
    "cartagena": "cartagena",
    "motril": "motril",
    "malaga": "malaga",
    "granada": "granada",
    "salamanca": "salamanca",
    "avila": "avila",
    "pontevedra": "pontevedra",
    "pamplona": "pamplonaensanche",
    "ensanche": "pamplonaensanche",
    "bilbao": "bilbao",
    "madrid": "madrid",
    "barcelona": "barcelona",
    "rondas de barcelona": "rondasdebarcelona",
}


def city_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", norm_text(value))


def resolve_city(query: str, slugs: Iterable[str]) -> str | None:
    """Devuelve el slug exacto del NAP para una ciudad escrita por un humano."""
    available = list(slugs)
    key = city_key(query)
    if not key:
        return None
    alias = CITY_ALIASES.get(norm_text(query))
    if alias:
        for slug in available:
            if city_key(slug) == alias:
                return slug
    for slug in available:
        if city_key(slug) == key:
            return slug
    for slug in available:
        if key in city_key(slug) or city_key(slug) in key:
            return slug
    return None


def humanize_slug(slug: str) -> str:
    special = {
        "ACoruña": "A Coruña",
        "AlcalaDeHenares": "Alcalá de Henares",
        "Donostia-SanSebastian": "Donostia-San Sebastián",
        "ElPratDeLlobregat": "El Prat de Llobregat",
        "LasRozas": "Las Rozas",
        "PamplonaEnsanche": "Pamplona (Ensanche)",
        "RondasDeBarcelona": "Rondas de Barcelona",
        "SantBoiDeLlobregat": "Sant Boi de Llobregat",
        "SantCugatDelValles": "Sant Cugat del Vallès",
        "SantJoanDespi": "Sant Joan Despí",
        "SevillaCartuja": "Sevilla (Cartuja)",
        "Terrasa": "Terrassa",
        "VitoriaGasteiz": "Vitoria-Gasteiz",
        "CerdanyolaDelValles": "Cerdanyola del Vallès",
        "MolinaDeSegura": "Molina de Segura",
        "DosHermanas": "Dos Hermanas",
        "Castellon": "Castellón",
        "Avila": "Ávila",
        "Malaga": "Málaga",
        "Lleida": "Lleida",
    }
    if slug in special:
        return special[slug]
    parts = re.findall(r"[A-ZÁÉÍÓÚÑ][a-záéíóúñü]*|[A-Z]+(?![a-z])", slug)
    return " ".join(parts) if parts else slug


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6371.0088
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = phi2 - phi1
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(a))


def parse_latlon(value: str) -> tuple[float, float] | None:
    match = re.match(r"^\s*(-?\d+(?:\.\d+)?)\s*[,; ]\s*(-?\d+(?:\.\d+)?)\s*$", value or "")
    if not match:
        return None
    return float(match.group(1)), float(match.group(2))


def clamp_limit(value: int | None, default: int = 50, maximum: int = 5000) -> int:
    if value is None:
        return default
    if value <= 0:
        raise UsageError("--limit debe ser mayor que 0")
    return min(value, maximum)
