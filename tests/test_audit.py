from __future__ import annotations

from dgt import audit


def fake_fetch(items):
    return lambda fetcher: (items, {"name": "fake"})


def test_audit_complete_and_incomplete(monkeypatch):
    complete = [
        {
            "road": "AP-9",
            "province": "Pontevedra",
            "km": 1,
            "latitude": 42.5,
            "longitude": -8.5,
            "started_at": "2026-01-01T00:00:00+01:00",
            "image_url": "https://example.test/x.jpg",
            "messages": [{"text": "hola"}],
        }
    ]
    monkeypatch.setattr(audit.incidencias, "fetch", fake_fetch(complete))
    monkeypatch.setattr(audit.camaras, "fetch", fake_fetch(complete))
    monkeypatch.setattr(audit.paneles, "fetch", fake_fetch(complete))
    monkeypatch.setattr(audit.radares, "fetch", fake_fetch(complete))
    monkeypatch.setattr(audit.ubicaciones, "fetch_motos", fake_fetch(complete))
    monkeypatch.setattr(audit.ubicaciones, "fetch_camino", fake_fetch(complete))

    result = audit.run(None)
    assert result["ok"] is True
    assert result["count"] == 6

    incomplete = [dict(complete[0], province=None)]
    monkeypatch.setattr(audit.incidencias, "fetch", fake_fetch(incomplete))
    result = audit.run(None)
    assert result["ok"] is False
    incidencias = next(item for item in result["sources"] if item["name"] == "incidencias")
    assert incidencias["fields"]["province"]["missing"] == 1
