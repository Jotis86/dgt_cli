from __future__ import annotations

from dgt.datex import parse_xml
from dgt.providers import ubicaciones

from .support import fixture


def test_motos_parse_and_filter():
    items = ubicaciones.parse_motos(parse_xml(fixture("motos.xml"), source="test"))
    assert len(items) == 1
    assert items[0]["road"] == "AP-9"
    assert items[0]["province"] == "Pontevedra"
    assert items[0]["length_m"] == 1500.0
    assert len(ubicaciones.filter_sections(items, provincia="pontevedra")) == 1


def test_camino_swaps_inverted_coordinates_and_parses_km():
    items = ubicaciones.parse_camino(parse_xml(fixture("camino.xml"), source="test"))
    assert len(items) == 1
    item = items[0]
    assert round(item["latitude"], 3) == 42.801
    assert round(item["longitude"], 3) == -7.612
    assert item["km"] == 0.32
    assert item["stage"].startswith("28.")
    assert item["province"] == "LUGO"
    assert len(ubicaciones.filter_sections(items, tramo="sarria")) == 1


def test_camino_km_without_parentheses():
    page = """<payload xmlns="http://datex2.eu/schema/3/d2Payload">
      <predefinedLocationReference id="NORTE" xsi:type="loc:PredefinedItinerary"
        xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
        <predefinedLocation id="AS-17_010+800">
          <location>
            <externalReferencing>
              <externalLocationCode>NORTE_20.- OVIEDO-AVILÉS_-</externalLocationCode>
            </externalReferencing>
            <pointAlongLinearElement>
              <administrativeAreaOfPoint><values><value>ASTURIAS</value></values></administrativeAreaOfPoint>
              <linearElement><roadName><values><value>AS-17</value></values></roadName></linearElement>
            </pointAlongLinearElement>
            <tpegPointLocation><point><pointCoordinates>
              <latitude>43.48789</latitude><longitude>-5.8451705</longitude>
            </pointCoordinates></point></tpegPointLocation>
          </location>
        </predefinedLocation>
      </predefinedLocationReference>
    </payload>"""
    items = ubicaciones.parse_camino(parse_xml(page, source="test"))
    assert len(items) == 1
    assert items[0]["km"] == 10.8
    assert items[0]["road"] == "AS-17"
    assert items[0]["province"] == "ASTURIAS"
