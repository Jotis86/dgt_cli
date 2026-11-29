"""Utilidades para DATEX II sin depender de prefijos de namespace.

La DGT publica DATEX 3.7, 3.6, 3.0 y hasta 1.0. Los prefijos y namespaces cambian; comparar por
nombre local es lo único estable entre feeds.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from xml.etree import ElementTree as ET

from .errors import ApiChangedError

XSI_TYPE = "{http://www.w3.org/2001/XMLSchema-instance}type"


def local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_xml(data: bytes | str, *, source: str) -> ET.Element:
    try:
        if isinstance(data, str):
            return ET.fromstring(data)
        return ET.fromstring(data)
    except ET.ParseError as exc:
        raise ApiChangedError(
            f"{source} no ha devuelto XML válido; la fuente puede haber cambiado",
            extra={"source": source},
        ) from exc


def parse_xml_file(path: Path, *, source: str) -> ET.Element:
    try:
        return ET.parse(path).getroot()
    except (ET.ParseError, OSError) as exc:
        raise ApiChangedError(
            f"{source} no ha devuelto XML válido; la fuente puede haber cambiado",
            extra={"source": source},
        ) from exc


def children(elem: ET.Element, name: str) -> list[ET.Element]:
    return [child for child in elem if local(child.tag) == name]


def child(elem: ET.Element, name: str) -> ET.Element | None:
    for item in elem:
        if local(item.tag) == name:
            return item
    return None


def descendants(elem: ET.Element, name: str) -> Iterator[ET.Element]:
    for item in elem.iter():
        if local(item.tag) == name:
            yield item


def first_descendant(elem: ET.Element | None, name: str) -> ET.Element | None:
    if elem is None:
        return None
    for item in elem.iter():
        if local(item.tag) == name:
            return item
    return None


def text(elem: ET.Element | None) -> str | None:
    if elem is None:
        return None
    value = " ".join(" ".join(elem.itertext()).split())
    return value or None


def text_of(elem: ET.Element | None, name: str) -> str | None:
    if elem is None:
        return None
    return text(first_descendant(elem, name))


def child_text(elem: ET.Element | None, name: str) -> str | None:
    if elem is None:
        return None
    return text(child(elem, name))


def values(elem: ET.Element | None) -> list[str]:
    """Lee <values><value>…</value></values> de DATEX 3."""
    if elem is None:
        return []
    found: list[str] = []
    for block in descendants(elem, "values"):
        for item in children(block, "value"):
            value = text(item)
            if value and value not in found:
                found.append(value)
    if not found:
        for item in children(elem, "value"):
            value = text(item)
            if value and value not in found:
                found.append(value)
    return found


def descriptor_values(elem: ET.Element | None) -> list[str]:
    """Lee <descriptor><value>…</value></descriptor> de DATEX 1.0/3."""
    if elem is None:
        return []
    found: list[str] = []
    for desc in descendants(elem, "descriptor"):
        for item in children(desc, "value"):
            value = text(item)
            if value and value not in found:
                found.append(value)
    return found


def xsi_type(elem: ET.Element | None) -> str | None:
    if elem is None:
        return None
    return elem.attrib.get(XSI_TYPE)


def attr(elem: ET.Element, name: str) -> str | None:
    if name in elem.attrib:
        value = elem.attrib[name]
        return value or None
    for key, value in elem.attrib.items():
        if local(key) == name and value:
            return value
    return None


def to_float(value: str | None) -> float | None:
    if value is None:
        return None
    try:
        return float(value.strip().replace(",", "."))
    except (TypeError, ValueError):
        return None


def to_int(value: str | None) -> int | None:
    if value is None:
        return None
    try:
        return int(float(value.strip().replace(",", ".")))
    except (TypeError, ValueError):
        return None


def point_coordinates(elem: ET.Element | None) -> tuple[float | None, float | None]:
    if elem is None:
        return None, None
    lat = to_float(text_of(elem, "latitude"))
    lon = to_float(text_of(elem, "longitude"))
    # Algunos registros del Camino de Santiago traen lat/lon invertidas. En España una
    # latitud nunca está por debajo de 20 y una longitud nunca supera 20 en valor absoluto.
    if lat is not None and lon is not None and abs(lat) < 20 and abs(lon) > 20:
        lat, lon = lon, lat
    if lat is not None and lon is not None and abs(lat) > 90:
        return None, None
    return lat, lon
