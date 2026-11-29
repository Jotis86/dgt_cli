from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from dgt.providers import cargadores

from .support import fixture

MADRID = ZoneInfo("Europe/Madrid")


def test_parse_schedule_and_open_now():
    label = "Jueves (08:30 - 17:30) Lunes (09:00 - 20:00) Domingo (10:30 - 13:00)"
    schedule = cargadores.parse_schedule(label)
    assert 0 in schedule
    assert 3 in schedule
    assert 6 in schedule

    item = {"schedule": label}
    assert cargadores.is_open_now(item, datetime(2026, 11, 30, 10, 0, tzinfo=MADRID)) is True
    assert cargadores.is_open_now(item, datetime(2026, 11, 30, 22, 0, tzinfo=MADRID)) is False
    assert cargadores.is_open_now({"schedule": "sin horario"}) is None


def test_filter_operator_and_connectors():
    items = cargadores.parse_from_bytes(fixture("cargadores.xml").encode())
    assert [item["id"] for item in cargadores.filter_items(items, operador="porsche")] == [
        "site-1"
    ]
    assert [item["id"] for item in cargadores.filter_items(items, min_connectors=2)] == []
    assert [item["id"] for item in cargadores.filter_items(items, min_connectors=1)] == [
        "site-1",
        "site-2",
    ]


def test_validate_power_and_schedule_edges():
    import pytest

    from dgt.errors import UsageError

    assert cargadores.validate_power(None) is None
    with pytest.raises(UsageError):
        cargadores.validate_power(0)
    assert cargadores.parse_schedule(None) == {}
    assert cargadores.parse_schedule("sin horario") == {}
    overnight = {"schedule": "Lunes (22:00 - 02:00)"}
    assert (
        cargadores.is_open_now(overnight, datetime(2026, 11, 30, 23, 0, tzinfo=MADRID))
        is True
    )
    assert (
        cargadores.is_open_now(overnight, datetime(2026, 11, 30, 1, 0, tzinfo=MADRID))
        is True
    )
    assert (
        cargadores.is_open_now(overnight, datetime(2026, 11, 30, 12, 0, tzinfo=MADRID))
        is False
    )


def test_unknown_connector_filter():
    items = cargadores.parse_from_bytes(fixture("cargadores.xml").encode())
    assert cargadores.filter_items(items, conector="NACS") == []


def test_parse_site_without_prefixed_address():
    from dgt.datex import parse_xml

    site = parse_xml(
        b"""<energyInfrastructureSite id="x"><name><values><value>Cargador</value></values></name>
        <locationReference><_locationReferenceExtension><facilityLocation><address>
        <addressLine><text><values><value>Calle Mayor 1</value></values></text></addressLine>
        </address></facilityLocation></_locationReferenceExtension>
        <coordinatesForDisplay><latitude>40.0</latitude><longitude>-3.0</longitude></coordinatesForDisplay>
        </locationReference>
        <energyInfrastructureStation id="s"><refillPoint><connector>
        <connectorType>desconocidoXYZ</connectorType><maxPowerAtSocket>1000</maxPowerAtSocket>
        </connector></refillPoint></energyInfrastructureStation>
        </energyInfrastructureSite>""",
        source="test",
    )
    parsed = cargadores.parse_site(site)
    assert parsed["address"] == "Calle Mayor 1"
    assert parsed["max_power_kw"] == 1.0
    assert parsed["connector_types"] == ["desconocidoXYZ"]
