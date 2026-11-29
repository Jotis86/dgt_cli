from __future__ import annotations

from dgt import doctor
from dgt.cache import Cache
from dgt.cli import State


def test_doctor_reports_checks(tmp_path):
    state = State(cache=Cache(tmp_path / "cache"))
    payload = doctor.run(state)
    assert payload["version"]
    names = {check["name"] for check in payload["checks"]}
    assert {"python", "cache escribible", "version", "commit"} <= names
    assert payload["cache_dir"] == str(tmp_path / "cache")


def test_git_commit_is_read_when_available():
    # En un checkout normal hay commit; si se ejecuta desde un wheel, devuelve None.
    value = doctor.git_commit()
    assert value is None or isinstance(value, str)


def test_doctor_check_sources(monkeypatch, tmp_path):
    from tests.support import make_fetcher, static_handler

    monkeypatch.setattr(
        doctor.sources,
        "describe",
        lambda: [{"key": "x", "name": "X", "url": "https://example.test/x", "ttl_seconds": 60}],
    )
    state = State(cache=Cache(tmp_path / "cache"))
    state._fetcher = make_fetcher(
        tmp_path, static_handler({"https://example.test/x": "<payload/>"})
    )
    payload = doctor.run(state, check=True)
    assert payload["sources"][0]["ok"] is True
    assert next(check for check in payload["checks"] if check["name"] == "fuentes")["ok"] is True


def test_doctor_check_reports_failure(monkeypatch, tmp_path):
    from tests.support import make_fetcher

    monkeypatch.setattr(
        doctor.sources,
        "describe",
        lambda: [{"key": "x", "name": "X", "url": "https://example.test/x", "ttl_seconds": 60}],
    )
    state = State(cache=Cache(tmp_path / "cache"))
    state._fetcher = make_fetcher(tmp_path, lambda request: __import__("httpx").Response(500, request=request))
    payload = doctor.run(state, check=True)
    assert payload["sources"][0]["ok"] is False
    assert payload["ok"] is False
