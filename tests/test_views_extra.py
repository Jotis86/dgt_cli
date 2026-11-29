from __future__ import annotations

from dgt.views import render_payload, render_table, render_text


def test_table_for_zones_panels_chargers_results_sources_and_checks():
    zones = {
        "zones": [
            {
                "name": "Centro",
                "polygon_count": 2,
                "confidence": "alta",
                "rules": [{"allowed_labels": ["0", "ECO"], "banned_labels": ["B", "C"]}],
                "curated": {"allowed_labels": ["0", "ECO"], "banned_labels": ["B", "C"]},
            }
        ],
        "count": 1,
    }
    text = render_table(zones, color=False)
    assert "Centro" in text
    assert "0, ECO" in text

    panels = {
        "panels": [
            {
                "road": "AP-9",
                "km": 5.5,
                "province": "A Coruña",
                "messages": [{"text": "NIEBLA"}],
            }
        ],
        "count": 1,
    }
    assert "NIEBLA" in render_table(panels, color=False)

    chargers = {
        "chargers": [
            {
                "name": "Cargador",
                "municipality": "Vigo",
                "max_power_kw": 150.0,
                "connector_types": ["CCS", "Type 2"],
                "distance_km": 1.2,
            }
        ],
        "count": 1,
    }
    charger_text = render_table(chargers, color=False)
    assert "150 kW" in charger_text
    assert "CCS, Type 2" in charger_text

    results = {
        "results": [
            {"plate": "B1234AB", "label": "B", "found": True},
            {"plate": "M1", "error": {"type": "not_found", "message": "no existe"}},
        ],
        "count": 2,
    }
    result_text = render_table(results, color=False)
    assert "B1234AB" in result_text
    assert "not_found" in result_text

    sources = {
        "sources": [
            {"key": "a", "name": "A", "ok": True, "ttl_seconds": 60},
            {"key": "b", "name": "B", "ok": False, "ttl_seconds": 60},
            {"key": "c", "name": "C", "ok": None, "ttl_seconds": 60},
        ],
        "count": 3,
    }
    source_text = render_table(sources, color=False)
    assert "ok" in source_text and "falla" in source_text and "omitida" in source_text

    checks = {
        "checks": [
            {"name": "python", "ok": True, "detail": "3.12"},
            {"name": "path", "ok": False, "detail": "falta"},
        ]
    }
    check_text = render_table(checks, color=False)
    assert "python" in check_text and "falla" in check_text


def test_empty_table_and_color():
    text = render_table({"incidents": [], "count": 0}, color=False)
    assert "# 0 incidencias" in text
    assert "\033[" not in text
    colored = render_table({"incidents": [], "count": 0}, color=True)
    assert "\033[" in colored


def test_text_doctor_viaje_zbe_all_and_cerca():
    doctor_payload = {
        "version": "0.1.0",
        "ok": True,
        "checks": [{"name": "python", "ok": True, "detail": "3.12"}],
    }
    assert "dgt 0.1.0" in render_text(doctor_payload)

    viaje_payload = {
        "route": ["AP-9", "A-52"],
        "summary": {"incidents": 2, "works": 1},
        "roads": {"AP-9": {"incidents": [1], "works": []}},
    }
    viaje_text = render_text(viaje_payload)
    assert "AP-9" in viaje_text
    assert "1 incidencias" in viaje_text

    zbe_payload = {
        "cities": [
            {
                "city": "Madrid",
                "zones": [
                    {
                        "name": "Centro",
                        "allowed_labels": ["0", "ECO"],
                        "banned_labels": ["B", "C"],
                    }
                ],
            }
        ],
        "rows": [{"city": "Madrid"}],
        "count": 1,
        "error_count": 0,
    }
    zbe_text = render_text(zbe_payload)
    assert "Madrid" in zbe_text
    assert "permite 0, ECO" in zbe_text

    cerca_payload = {
        "center": {"latitude": 42.5, "longitude": -8.5},
        "radius_km": 2,
        "counts": {"incidents": 1, "cameras": 0, "radars": 0, "chargers": 0},
        "incidents": [{"road": "AP-9", "km": 12.3, "distance_km": 0.5}],
    }
    cerca_text = render_text(cerca_payload)
    assert "Radio 2 km" in cerca_text
    assert "AP-9" in cerca_text


def test_render_payload_table_and_text():
    payload = {"incidents": [{"category": "obras", "road": "AP-9"}], "count": 1}
    assert "AP-9" in render_payload(payload, "table", color=False)
    assert "B1234AB" in render_payload({"plate": "B1234AB", "label": "B"}, "text")
    assert "incidents" in render_payload({"incidents": []}, "text")


def test_table_paginates_rows():
    incidents = [
        {"category": "obras", "road": f"A-{index}", "km": index} for index in range(25)
    ]
    first = render_table({"incidents": incidents, "count": 25}, color=False)
    assert "(página 1/2)" in first
    assert "A-19" in first
    assert "A-20" not in first
    second = render_table({"incidents": incidents, "count": 25}, color=False, page=2)
    assert "A-20" in second
    assert "A-19" not in second
