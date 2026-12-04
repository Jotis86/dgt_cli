from __future__ import annotations

import pytest

from dgt.errors import UsageError
from dgt.providers import viaje

from .support import fixture, make_fetcher, static_handler

INCIDENCIAS = "https://nap.dgt.es/datex2/v3/dgt/SituationPublication/datex2_v37.xml"
CAMARAS = "https://nap.dgt.es/datex2/v3/dgt/DevicePublication/camaras_datex2_v37.xml"
VMS_LOC = "https://nap.dgt.es/datex2/v3/dgt/DevicePublication/vms_datex2_v37.xml"
VMS_CUR = "https://nap.dgt.es/datex2/v3/dgt/VmsPublication/datex2_v37.xml"
RADARES = "https://nap.dgt.es/datex2/dgt/PredefinedLocationsPublication/radares/content.xml"


def handler():
    return static_handler(
        {
            INCIDENCIAS: fixture("incidencias.xml"),
            CAMARAS: fixture("camaras.xml"),
            VMS_LOC: fixture("vms_locations.xml"),
            VMS_CUR: fixture("vms_current.xml"),
            RADARES: fixture("radares.xml"),
        }
    )


def test_viaje_groups_by_road(tmp_path):
    fetcher = make_fetcher(tmp_path, handler())
    payload = viaje.build(fetcher, ["AP9", "A-52"])
    assert payload["route"] == ["AP-9", "A-52"]
    assert payload["summary"]["incidents"] == 2
    assert payload["summary"]["v16"] == 1
    assert payload["summary"]["radars"] == 1
    assert len(payload["roads"]["AP-9"]["cameras"]) == 1
    assert len(payload["roads"]["AP-9"]["panels"]) == 1
    assert len(payload["sources"]) == 4


def test_viaje_rejects_empty_route(tmp_path):
    fetcher = make_fetcher(tmp_path, handler())
    with pytest.raises(UsageError):
        viaje.build(fetcher, [])


def test_brief_is_short_and_reports_what_it_omits():
    incident = {"category": "obras", "km": 1.0, "latitude": 42.0, "description": None}
    crash = {"category": "accidente", "km": 9.0, "municipality": "Vigo"}
    panel = {"km": 2.0, "messages": [{"text": "PRECAUCIÓN"}, {"text": ""}]}
    payload = {
        "route": ["AP-9"],
        "summary": {"incidents": 4},
        "roads": {
            "AP-9": {
                "incidents": [incident, incident, incident, crash],
                "v16": [],
                "radars": [{"kind": "cinemometro", "km": 3.0}],
                "panels": [panel, {"km": 4.0, "messages": []}],
            }
        },
        "sources": [{"name": "DGT", "url": "https://example.test", "fetched_at": "hoy"}],
    }
    road = viaje.brief(payload, limit=2)["roads"]["AP-9"]
    assert road["incidents"] == [
        {"category": "accidente", "km": 9.0, "municipality": "Vigo"},
        {"category": "obras", "km": 1.0},
    ]
    assert road["panels"] == [{"km": 2.0, "text": "PRECAUCIÓN"}]
    assert road["omitted"] == {"incidents": 2}


def test_brief_accepts_a_real_payload(tmp_path):
    payload = viaje.build(make_fetcher(tmp_path, handler()), ["AP-9", "A-52"])
    short = viaje.brief(payload)
    assert short["summary"] == payload["summary"]
    assert set(short["roads"]) == {"AP-9", "A-52"}
