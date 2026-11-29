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
