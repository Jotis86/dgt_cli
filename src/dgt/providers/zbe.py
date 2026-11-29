"""Zonas de Bajas Emisiones (ZBE) y respuesta a "¿puedo entrar?".

DATEX codifica la prohibición como `noEntry` + condiciones de etiqueta (`stickerCondition`) y
ventanas de validez. No codifica permisos de residentes, categorías de vehículo ni excepciones
municipales: eso se marca como condición desconocida y se avisa en la respuesta.
"""

from __future__ import annotations

import concurrent.futures
import re
from datetime import datetime, time
from typing import Any
from urllib.parse import unquote
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

from .. import geo, holidays, sources
from ..datex import (
    attr,
    children,
    descendants,
    first_descendant,
    parse_xml,
    text_of,
    to_float,
    values,
)
from ..errors import NotFoundError, UsageError
from ..http import Fetcher
from ..normalize import humanize_slug, norm_text, resolve_city
from . import zbe_overrides

MADRID_TZ = ZoneInfo("Europe/Madrid")
UNIVERSE = ["0", "ECO", "C", "B", "none"]
WEEKDAYS = {0: "L", 1: "M", 2: "X", 3: "J", 4: "V", 5: "S", 6: "D"}

_LINK = re.compile(r'href="(?P<href>[^"]+\.xml)"', re.IGNORECASE)


def normalize_label(value: str | None) -> str:
    if value is None:
        return "none"
    key = value.strip().casefold()
    if key in ("", "sin", "sin distintivo", "ninguna", "ninguno", "none"):
        return "none"
    if key in ("0", "cero", "cero emisiones"):
        return "0"
    if key == "eco":
        return "ECO"
    if key == "c":
        return "C"
    if key == "b":
        return "B"
    raise UsageError("etiqueta no válida: usa 0, ECO, C, B o 'sin'")


def _label_values(elem: ET.Element) -> list[str]:
    labels = []
    for raw in values(elem):
        cleaned = raw.strip()
        if not cleaned:
            continue
        if cleaned.casefold() == "sin distintivo":
            labels.append("none")
        elif cleaned.upper() in ("0", "ECO", "C", "B"):
            labels.append(cleaned.upper())
    return labels


def _polygons(regulation: ET.Element) -> list[list[tuple[float, float]]]:
    polygons = []
    for corners in descendants(regulation, "openlrPolygonCorners"):
        points = []
        for coordinate in descendants(corners, "openlrCoordinates"):
            lat = to_float(text_of(coordinate, "latitude"))
            lon = to_float(text_of(coordinate, "longitude"))
            if lat is not None and lon is not None:
                points.append((lat, lon))
        if len(points) >= 3:
            polygons.append(points)
    return polygons


def _schedule(regulation: ET.Element) -> tuple[list[dict[str, Any]], bool, str | None, str | None]:
    windows: list[dict[str, Any]] = []
    excludes_holidays = False
    valid_from: str | None = None
    valid_to: str | None = None
    for spec in descendants(regulation, "validityTimeSpecification"):
        start = text_of(spec, "overallStartTime")
        end = text_of(spec, "overallEndTime")
        if start and (valid_from is None or start < valid_from):
            valid_from = start
        if end and (valid_to is None or end > valid_to):
            valid_to = end
        for period in children(spec, "validPeriod"):
            days = values(first_descendant(period, "periodName"))
            window = first_descendant(period, "recurringTimePeriodOfDay")
            start = text_of(window, "startTimeOfPeriod")
            end = text_of(window, "endTimeOfPeriod")
            holidays = first_descendant(period, "recurringSpecialDay")
            if holidays is not None:
                if text_of(holidays, "specialDayType") == "publicHoliday":
                    intersect = text_of(holidays, "intersectWithApplicableDays")
                    if intersect == "false":
                        excludes_holidays = True
            for day in days:
                windows.append(
                    {
                        "day": day,
                        "start": (start or "00:00:00").removesuffix("Z"),
                        "end": (end or "23:59:59").removesuffix("Z"),
                    }
                )
    return windows, excludes_holidays, valid_from, valid_to


def _parent_map(root: ET.Element) -> dict[ET.Element, ET.Element]:
    return {child: parent for parent in root.iter() for child in parent}


def _rule(regulation: ET.Element, parent_map: dict[ET.Element, ET.Element]) -> dict[str, Any]:
    access = text_of(regulation, "accessRestrictionType")
    allowed, banned, unknown, heuristic = _sticker_rules_with_map(regulation, parent_map)
    windows, excludes_holidays, valid_from, valid_to = _schedule(regulation)
    polygons = _polygons(regulation)
    return {
        "access": access,
        "allowed_labels": sorted(allowed, key=_label_order),
        "banned_labels": sorted(banned, key=_label_order),
        "label_inference": "heuristic" if heuristic else "direct",
        "schedule": windows,
        "valid_from": valid_from,
        "valid_to": valid_to,
        "excludes_public_holidays": excludes_holidays,
        "polygons": polygons,
        "unknown_conditions": unknown or access not in (None, "noEntry"),
    }


def _sticker_rules_with_map(
    regulation: ET.Element, parent_map: dict[ET.Element, ET.Element]
) -> tuple[set[str], set[str], bool, bool]:
    banned: set[str] = set()
    allowed: set[str] = set()
    negated_labels: set[str] = set()
    unknown = False
    for group in descendants(regulation, "conditions"):
        kind = text_of(group, "type")
        if kind is None:
            continue
        if kind != "stickerCondition":
            unknown = True
            continue
        labels = set(_label_values(group))
        if not labels:
            continue
        negated = False
        parent = parent_map.get(group)
        while parent is not None and parent is not regulation:
            if text_of(parent, "negate") == "true":
                negated = True
                break
            parent = parent_map.get(parent)
        if negated:
            negated_labels |= labels
        else:
            allowed |= labels

    # Los ayuntamientos usan `negate` de forma inconsistente. La heurística que mejor encaja
    # con Madrid, Barcelona, Valencia y Bilbao: negar "sin distintivo" es prohibirlo; negar
    # etiquetas limpias (0/ECO/B) es una lista de excepción; negar todas no restringe.
    heuristic = bool(negated_labels)
    if negated_labels:
        if negated_labels == set(UNIVERSE):
            allowed |= set(UNIVERSE)
        elif "none" in negated_labels:
            banned |= negated_labels
        else:
            allowed |= negated_labels

    if banned:
        allowed = set(UNIVERSE) - banned
    elif allowed:
        banned = set(UNIVERSE) - allowed
    return allowed, banned, unknown, heuristic


def _label_order(value: str) -> int:
    order = {"0": 0, "ECO": 1, "C": 2, "B": 3, "none": 4}
    return order.get(value, 9)


def parse(root: ET.Element) -> list[dict[str, Any]]:
    zones = []
    for zone in descendants(root, "controlledZone"):
        parent_map = _parent_map(zone)
        rules = []
        for order in descendants(zone, "trafficRegulationOrder"):
            for regulation in descendants(order, "trafficRegulation"):
                rules.append(_rule(regulation, parent_map))
        polygons = [polygon for rule in rules for polygon in rule["polygons"]]
        schedules = []
        for rule in rules:
            if rule["schedule"]:
                schedules.extend(rule["schedule"])
        zones.append(
            {
                "id": attr(zone, "id"),
                "name": " ".join(values(first_descendant(zone, "name"))) or attr(zone, "id"),
                "description": " ".join(
                    values(first_descendant(zone, "controlledZoneDescription"))
                )
                or None,
                "url": text_of(zone, "urlForFurtherInformation"),
                "status": text_of(zone, "status"),
                "updated_at": text_of(zone, "controlledZoneRecordVersionTime"),
                "rules": rules,
                "polygons": polygons,
                "schedule": schedules,
                "unknown_conditions": any(rule["unknown_conditions"] for rule in rules),
            }
        )
    return zones


def index(fetcher: Fetcher) -> list[str]:
    source = sources.source("zbe_index")
    fetched = fetcher.get(source.url, source=source.key, ttl=source.ttl)
    slugs = []
    for match in _LINK.finditer(fetched.text):
        name = unquote(match.group("href")).rsplit("/", 1)[-1]
        if name.lower().endswith(".xml"):
            slug = name[:-4]
            if slug not in slugs:
                slugs.append(slug)
    return sorted(slugs)


def fetch_city(
    fetcher: Fetcher, city: str, *, slugs: list[str] | None = None
) -> tuple[str, list[dict[str, Any]], dict[str, Any]]:
    available = slugs if slugs is not None else index(fetcher)
    slug = resolve_city(city, available)
    if slug is None:
        extra: dict[str, Any] = {"city": city, "available_count": len(available)}
        note = zbe_overrides.UNAVAILABLE.get(city.strip().title())
        if note:
            extra["note"] = note
        raise NotFoundError(f"no hay ZBE publicada para {city!r}", extra=extra)
    url = sources.zbe_city_url(slug)
    fetched = fetcher.get(url, source="zbe", ttl=sources.source("zbe_index").ttl)
    zones = parse(parse_xml(fetched.body, source=f"ZBE {slug}"))
    zones = zbe_overrides.apply(slug, zones)
    for zone in zones:
        curated = zone.get("curated") or {}
        confidence, reason = _zone_confidence(zone, curated)
        zone["confidence"] = confidence
        zone["confidence_reason"] = reason
        zone["city_slug"] = slug
    return slug, zones, fetched.ref(f"ZBE {humanize_slug(slug)}")


def _zone_confidence(zone: dict[str, Any], curated: dict[str, Any]) -> tuple[str, str]:
    if curated.get("confidence"):
        return str(curated["confidence"]), curated.get("note") or "ficha curada"
    rules = [
        rule
        for rule in zone.get("rules", [])
        if rule.get("allowed_labels") or rule.get("banned_labels")
    ]
    if not rules:
        return "baja", "la zona no publica condiciones de etiqueta"
    if all(rule.get("label_inference") == "heuristic" for rule in rules):
        banned = [set(rule.get("banned_labels") or []) for rule in rules]
        if all(item == {"none"} for item in banned):
            return "media", "heurística negate con 'sin distintivo'"
        if any("none" in item and item != {"none"} for item in banned):
            return "media", "heurística de etiquetas limpias como excepción"
        return "baja", "heurística ambigua sobre negate"
    return "media", "regla DATEX directa"


# ---------------------------------------------------------------------- evaluación


def all_cities(
    fetcher: Fetcher, *, limit: int | None = None, workers: int = 3
) -> dict[str, Any]:
    slugs = index(fetcher)
    selected = slugs[:limit] if limit else slugs
    rows: list[dict[str, Any]] = []
    cities: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []

    def one(slug: str) -> dict[str, Any]:
        try:
            _, zones, source = fetch_city(fetcher, slug, slugs=slugs)
        except Exception as error:  # noqa: BLE001
            message = getattr(error, "message", type(error).__name__)
            return {"slug": slug, "error": message}
        summary = []
        for zone in zones:
            curated = zone.get("curated") or {}
            allowed = curated.get("allowed_labels") or sorted(
                {
                    label
                    for rule in zone.get("rules", [])
                    for label in rule.get("allowed_labels", [])
                },
                key=_label_order,
            )
            banned = curated.get("banned_labels") or sorted(
                {
                    label
                    for rule in zone.get("rules", [])
                    for label in rule.get("banned_labels", [])
                },
                key=_label_order,
            )
            entry = {
                "name": zone.get("name"),
                "allowed_labels": allowed,
                "banned_labels": banned,
                "confidence": zone.get("confidence"),
                "url": zone.get("url"),
            }
            summary.append(entry)
            rows.append(
                {
                    "city": humanize_slug(slug),
                    "zone": zone.get("name"),
                    "allowed": ", ".join(allowed) or "—",
                    "banned": ", ".join(banned) or "—",
                    "confidence": zone.get("confidence"),
                }
            )
        return {"slug": slug, "city": humanize_slug(slug), "zones": summary, "source": source}

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(workers, 4))) as pool:
        for result in pool.map(one, selected):
            if "error" in result:
                errors.append(result)
            else:
                cities.append(result)
    return {
        "cities": cities,
        "rows": rows,
        "errors": errors,
        "count": len(cities),
        "error_count": len(errors),
    }


def _day_matches(
    window: dict[str, Any], at: datetime, *, laborable_style: bool, holiday: bool
) -> bool:
    day = window.get("day")
    if day in (None, "", "todos"):
        return True
    day = str(day).replace("-", "")
    if laborable_style:
        if "F" in day:
            return at.weekday() >= 5 or holiday
        if "L" in day:
            return at.weekday() < 5 and not holiday
        return WEEKDAYS[at.weekday()] in day
    return WEEKDAYS[at.weekday()] in day


def _time_matches(window: dict[str, Any], at: datetime) -> bool:
    try:
        start = time.fromisoformat(str(window.get("start") or "00:00:00"))
        end = time.fromisoformat(str(window.get("end") or "23:59:59"))
    except ValueError:
        return True
    current = at.time().replace(tzinfo=None)
    if start <= end:
        return start <= current <= end
    return current >= start or current <= end


def rule_applies(rule: dict[str, Any], at: datetime, *, holiday: bool = False) -> bool:
    if holiday and rule.get("excludes_public_holidays"):
        return False
    for key, after in (("valid_from", True), ("valid_to", False)):
        raw = rule.get(key)
        if not raw:
            continue
        try:
            moment = datetime.fromisoformat(str(raw))
        except ValueError:
            continue
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=MADRID_TZ)
        if after and at < moment:
            return False
        if not after and at > moment:
            return False
    windows = rule.get("schedule") or []
    if not windows:
        return True
    tokens = {str(window.get("day")) for window in windows if window.get("day")}
    # En DATEX español "L"/"F" puede significar laborables/festivos, no lunes/viernes.
    laborable_style = bool(tokens) and not (tokens & {"M", "X", "J", "V"}) and bool(
        tokens & {"L", "S", "D", "F"}
    )
    return any(
        _day_matches(window, at, laborable_style=laborable_style, holiday=holiday)
        and _time_matches(window, at)
        for window in windows
    )


def _warnings(zone: dict[str, Any]) -> list[str]:
    warnings = []
    rules = zone.get("rules", [])
    if any(
        any(str(window.get("day")) == "F" for window in (rule.get("schedule") or []))
        for rule in rules
    ):
        warnings.append(
            "F se interpreta como sábados, domingos y festivos con el calendario nacional/local"
        )
    curated = zone.get("curated") or {}
    if curated.get("note"):
        warnings.append(curated["note"])
    if curated.get("confidence") not in (None, "alta"):
        warnings.append(
            f"confianza {curated.get('confidence')}: el DATEX no permite una respuesta concluyente"
        )
    if not curated and any(rule.get("label_inference") == "heuristic" for rule in rules):
        warnings.append(
            "La lista de etiquetas se ha interpretado con una heurística: el NAP usa negate "
            "de forma inconsistente entre ayuntamientos"
        )
    if holidays.coverage(zone.get("city_slug")) == "nacional":
        warnings.append("festivos: solo se validan los nacionales")
    if zone.get("confidence") == "baja" and not curated:
        warnings.append(
            f"confianza baja: {zone.get('confidence_reason') or 'regla ambigua'}"
        )
    if rules and not curated and not any(
        rule.get("allowed_labels") or rule.get("banned_labels") for rule in rules
    ):
        warnings.append(
            "la zona no publica condiciones de etiqueta; no se puede decidir"
        )
    return warnings


def evaluate_zone(
    zone: dict[str, Any],
    label: str,
    at: datetime,
    *,
    inside: bool | None = None,
    holiday: bool = False,
) -> dict[str, Any]:
    curated = zone.get("curated") or {}
    curated_allowed = set(curated.get("allowed_labels") or [])
    curated_banned = set(curated.get("banned_labels") or [])
    unknown = bool(zone.get("unknown_conditions"))
    verdicts: list[bool] = []
    reasons: list[str] = []

    if curated_allowed or curated_banned:
        active = any(
            rule_applies(rule, at, holiday=holiday) for rule in zone.get("rules", [])
        )
        if not active:
            can_enter: bool | None = True
            reason = "fuera del horario restringido"
        elif label in curated_banned:
            can_enter = False
            reason = (
                f"la etiqueta {label.upper() if label != 'none' else 'sin distintivo'} "
                "está prohibida en la ficha curada"
            )
        elif label in curated_allowed:
            can_enter = True
            reason = "permitido en la ficha curada"
        else:
            can_enter = None
            reason = "la ficha curada no cubre esta etiqueta"
    else:
        for rule in zone.get("rules", []):
            if not rule_applies(rule, at, holiday=holiday):
                continue
            allowed = set(rule.get("allowed_labels") or [])
            banned = set(rule.get("banned_labels") or [])
            if not allowed and not banned:
                unknown = True
                continue
            if label in banned:
                verdicts.append(False)
                reasons.append(
                    f"la etiqueta {label.upper() if label != 'none' else 'sin distintivo'} "
                    "está prohibida en la regla publicada"
                )
            elif label in allowed:
                verdicts.append(True)
            else:
                unknown = True

        if False in verdicts:
            can_enter = False
            reason = reasons[0] if reasons else "prohibido por la regla publicada"
        elif verdicts and all(verdicts):
            can_enter = True
            reason = "permitido por la regla publicada"
        elif unknown:
            can_enter = None
            reason = "la regla publicada no permite decidirlo (hay condiciones no interpretables)"
        else:
            can_enter = True
            reason = "fuera del horario restringido"

    allowed = curated_allowed or {
        item for rule in zone.get("rules", []) for item in rule.get("allowed_labels", [])
    }
    banned = curated_banned or {
        item for rule in zone.get("rules", []) for item in rule.get("banned_labels", [])
    }
    return {
        "can_enter": can_enter,
        "reason": reason,
        "allowed_labels": sorted(allowed, key=_label_order),
        "banned_labels": sorted(banned, key=_label_order),
        "unknown_conditions": unknown,
        "inside": inside,
        "confidence": curated.get("confidence") or zone.get("confidence", "media"),
        "warnings": _warnings(zone),
    }


def summarize(zones: list[dict[str, Any]]) -> tuple[str, bool | None]:
    values = [zone.get("can_enter") for zone in zones]
    if not values:
        return "desconocido", None
    if all(value is False for value in values):
        return "no", False
    if all(value is True for value in values):
        return "si", True
    if all(value is None for value in values):
        return "desconocido", None
    return "depende", None


def summarize_point(zones: list[dict[str, Any]]) -> tuple[str, bool | None]:
    """Con un punto concreto, si cualquier zona aplicable prohíbe, no se puede entrar."""
    if not zones:
        return "si", True
    values = [zone.get("can_enter") for zone in zones]
    if any(value is False for value in values):
        return "no", False
    if all(value is True for value in values):
        return "si", True
    return "desconocido", None


def can_enter(
    fetcher: Fetcher,
    *,
    plate: str | None,
    city: str,
    label: str | None = None,
    at: datetime | None = None,
    zone_filter: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
) -> dict[str, Any]:
    from . import etiqueta

    when = at or datetime.now(MADRID_TZ)
    if when.tzinfo is None:
        when = when.replace(tzinfo=MADRID_TZ)
    else:
        when = when.astimezone(MADRID_TZ)

    vehicle: dict[str, Any] = {"label": None, "label_name": None, "plate": None}
    if label is not None:
        vehicle["label"] = normalize_label(label)
        vehicle["label_name"] = etiqueta.LABELS.get(vehicle["label"], vehicle["label"])
    else:
        if not plate:
            raise UsageError("indica una matrícula o pasa --etiqueta")
        result = etiqueta.fetch(fetcher, plate)
        vehicle = {
            "plate": result["plate"],
            "label": result["label"] or "none",
            "label_name": result["label_name"],
        }

    slug, zones, source = fetch_city(fetcher, city)
    if not zones:
        raise NotFoundError(f"la ZBE de {city!r} no contiene zonas publicadas")

    if zone_filter:
        needle = norm_text(zone_filter)
        zones = [zone for zone in zones if needle in norm_text(zone.get("name") or "")]
        if not zones:
            raise NotFoundError(
                f"no hay ninguna zona que coincida con {zone_filter!r} en {city}",
                extra={"city": city},
            )

    holiday = holidays.is_holiday(when.date(), slug)
    evaluated = []
    for zone in zones:
        inside = None
        if latitude is not None and longitude is not None:
            inside = geo.point_in_polygons(latitude, longitude, zone.get("polygons") or [])
            if not inside:
                continue
        verdict = evaluate_zone(
            zone, vehicle["label"], when, inside=inside, holiday=holiday
        )
        evaluated.append(
            {
                "id": zone.get("id"),
                "name": zone.get("name"),
                "status": zone.get("status"),
                "url": zone.get("url"),
                "updated_at": zone.get("updated_at"),
                "polygon_count": len(zone.get("polygons") or []),
                "bbox": geo.bbox(zone.get("polygons") or []),
                "curated": zone.get("curated"),
                "schedule": zone.get("schedule"),
                "confidence_reason": zone.get("confidence_reason"),
                **verdict,
            }
        )

    inside_any = None
    if latitude is not None and longitude is not None:
        inside_any = bool(evaluated)
        answer, value = summarize_point(evaluated)
    else:
        answer, value = summarize(evaluated)

    return {
        "plate": vehicle.get("plate"),
        "vehicle": {
            "label": vehicle["label"],
            "label_name": vehicle["label_name"],
        },
        "city": humanize_slug(slug),
        "slug": slug,
        "at": when.isoformat(timespec="seconds"),
        "answer": answer,
        "can_enter": value,
        "inside_zbe": inside_any,
        "zones": evaluated,
        "holiday": holiday,
        "holiday_coverage": holidays.coverage(slug),
        "unknown_conditions": any(zone["unknown_conditions"] for zone in evaluated),
        "disclaimer": (
            "Calculado con las reglas publicadas en DATEX. No incluye permisos de residentes, "
            "categorías de vehículo ni excepciones municipales. Comprueba la fuente oficial."
        ),
        "source": source,
    }
