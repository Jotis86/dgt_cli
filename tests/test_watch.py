from __future__ import annotations

from dgt.datex import parse_xml
from dgt.providers import incidencias, watch

from .support import fixture


def items():
    return incidencias.parse(parse_xml(fixture("incidencias.xml"), source="test"))


def test_diff_detects_new_changed_and_removed():
    current = items()
    diff = watch.diff({"seen": {}}, current)
    assert len(diff[0]) == 6
    assert diff[1] == []

    state = watch.next_state({"seen": {}}, current)
    changed = [dict(item) for item in current]
    changed[0]["updated_at"] = "2026-11-29T12:00:00+01:00"
    new, updated, removed = watch.diff(state, changed)
    assert new == []
    assert [item["id"] for item in updated] == ["acc1"]
    assert removed == []

    new, updated, removed = watch.diff(state, current[:-1])
    assert [item["id"] for item in removed] == ["ret1"]


def test_run_once_emits_new_then_nothing(tmp_path, capsys):
    class DummyFetcher:
        cache = type("C", (), {"root": tmp_path})()

    # Reutiliza el parse puro para no depender de red: parcheamos fetch.
    original = incidencias.fetch
    incidencias.fetch = lambda fetcher: (items(), {"name": "test"})
    try:
        watch.run(
            DummyFetcher(),
            carretera="AP-9",
            once=True,
            state_dir=tmp_path / "watch",
        )
        first = capsys.readouterr().out.strip().splitlines()
        assert len(first) == 2
        assert all('"event":"new"' in line for line in first)

        watch.run(
            DummyFetcher(),
            carretera="AP-9",
            once=True,
            state_dir=tmp_path / "watch",
        )
        second = capsys.readouterr().out.strip()
        assert second == ""
    finally:
        incidencias.fetch = original
