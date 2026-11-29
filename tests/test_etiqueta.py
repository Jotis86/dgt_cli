from __future__ import annotations

import pytest

from dgt.errors import ApiChangedError, NotFoundError
from dgt.providers import etiqueta

from .support import etiqueta_handler, fixture, make_fetcher


def test_parse_label_b():
    payload = etiqueta.parse_page(
        fixture("etiqueta_b.html"), plate="1234ABC", url="https://example.test"
    )
    assert payload["found"] is True
    assert payload["label"] == "B"
    assert payload["label_name"].startswith("B")


def test_parse_sin_distintivo():
    payload = etiqueta.parse_page(
        fixture("etiqueta_none.html"), plate="B1234AB", url="https://example.test"
    )
    assert payload["found"] is True
    assert payload["label"] is None
    assert payload["label_name"] == "Sin distintivo"


def test_parse_not_found_raises():
    with pytest.raises(NotFoundError) as info:
        etiqueta.parse_page(
            fixture("etiqueta_notfound.html"), plate="0000BBB", url="https://example.test"
        )
    assert info.value.to_payload()["error"]["plate"] == "0000BBB"


def test_parse_unexpected_page_raises_api_changed():
    with pytest.raises(ApiChangedError):
        etiqueta.parse_page("<html><body>captcha</body></html>", plate="1", url="x")


def test_fetch_uses_cache(tmp_path):
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return etiqueta_handler({"B1234AB": fixture("etiqueta_b.html")})(request)

    fetcher = make_fetcher(tmp_path, handler)
    first = etiqueta.fetch(fetcher, "b1234ab")
    second = etiqueta.fetch(fetcher, "B1234AB")
    assert first["label"] == "B"
    assert second["source"]["cached"] is True
    assert calls["n"] == 1


def test_fetch_many_deduplicates_and_reports_errors(tmp_path):
    handler = etiqueta_handler({"B1234AB": fixture("etiqueta_b.html")})
    fetcher = make_fetcher(tmp_path, handler)
    payload = etiqueta.fetch_many(fetcher, ["B1234AB", "b1234ab", "M1234AB", "!!!"])
    assert payload["count"] == 2
    assert payload["found_count"] == 1
    assert payload["not_found_count"] == 1
    assert payload["invalid_count"] == 1


def test_csv_output(tmp_path):
    handler = etiqueta_handler({"B1234AB": fixture("etiqueta_b.html")})
    fetcher = make_fetcher(tmp_path, handler)
    payload = etiqueta.fetch_many(fetcher, ["B1234AB"])
    text = etiqueta.to_csv(payload)
    assert text.splitlines()[0] == "matricula,etiqueta,etiqueta_nombre,encontrada,error"
    assert "B1234AB,B" in text
