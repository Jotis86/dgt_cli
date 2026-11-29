from __future__ import annotations

import pytest

from dgt.cache import Cache
from dgt.cli import State
from dgt.errors import UsageError
from dgt.views import dashboard, render_payload, render_table, render_text

INCIDENTS = [
    {
        "category": "obras",
        "road": "AP-9",
        "km": 12.3,
        "province": "Pontevedra",
        "started_at": "2026-11-29T08:00:00+01:00",
        "description": "corte parcial",
    }
]


def test_table_and_fields():
    text = render_table({"incidents": INCIDENTS, "count": 1}, color=False)
    assert "# 1 incidencias" in text
    assert "AP-9" in text
    filtered = render_table(
        {"incidents": INCIDENTS, "count": 1}, fields="via,km", color=False
    )
    assert "AP-9" in filtered
    assert "provincia" not in filtered


def test_unknown_field_is_usage_error():
    with pytest.raises(UsageError):
        render_table({"incidents": INCIDENTS, "count": 1}, fields="inventada")


def test_text_for_can_enter():
    payload = {
        "city": "Madrid",
        "answer": "no",
        "vehicle": {"label": "B"},
        "zones": [
            {"name": "Centro", "can_enter": False, "reason": "prohibida"},
        ],
        "disclaimer": "orientativo",
    }
    text = render_text(payload)
    assert "Madrid" in text
    assert "Centro" in text
    assert "orientativo" in text


def test_render_payload_json_and_invalid():
    assert render_payload({"a": 1}) == '{\n  "a": 1\n}'
    with pytest.raises(UsageError):
        render_payload({"a": 1}, "yaml")


def test_dashboard(tmp_path):
    state = State(cache=Cache(tmp_path))
    text = dashboard(state)
    assert "dgt" in text
    assert "Ejemplos" in text
    assert str(tmp_path) in text
