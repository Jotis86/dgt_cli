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
    with pytest.raises(ApiChangedError) as info:
        etiqueta.parse_page("<html><body>captcha</body></html>", plate="1", url="x")
    assert "snippet" in info.value.extra
    assert "captcha" in info.value.extra["snippet"]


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


def test_parse_real_success_block_with_label_b():
    payload = etiqueta.parse_page(
        fixture("etiqueta_b_label.html"), plate="9999ZZZ", url="https://example.test"
    )
    assert payload["found"] is True
    assert payload["label"] == "B"
    assert "9999ZZZ" in payload["message"]


def test_parse_success_label_from_image_when_text_is_changed():
    page = fixture("etiqueta_b_label.html").replace("Distintivo Ambiental B", "Distintivo Ambiental")
    payload = etiqueta.parse_page(page, plate="9999ZZZ", url="https://example.test")
    assert payload["label"] == "B"


def test_parse_success_labels_variants():
    template = fixture("etiqueta_b_label.html")
    cases = {
        "0": ("Distintivo Ambiental B", "Distintivo Ambiental 0", "distintivo_B_sin_fondo.svg", "distintivo_0_sin_fondo.svg"),
        "ECO": ("Distintivo Ambiental B", "Distintivo Ambiental ECO", "distintivo_B_sin_fondo.svg", "distintivo_ECO_sin_fondo.svg"),
        "C": ("Distintivo Ambiental B", "Distintivo Ambiental C", "distintivo_B_sin_fondo.svg", "distintivo_C_sin_fondo.svg"),
    }
    for expected, (old_text, new_text, old_image, new_image) in cases.items():
        page = template.replace(old_text, new_text).replace(old_image, new_image)
        payload = etiqueta.parse_page(page, plate="9999ZZZ", url="https://example.test")
        assert payload["label"] == expected


def test_label_search_ignores_static_faq_text():
    page = (
        "<p>Etiqueta B, Amarilla y Etiqueta C, Verde son distintivos.</p>"
        + fixture("etiqueta_b_label.html")
    )
    payload = etiqueta.parse_page(page, plate="9999ZZZ", url="https://example.test")
    assert payload["label"] == "B"


def test_fetch_labeled_plate_uses_success_block(tmp_path):
    handler = etiqueta_handler({"9999ZZZ": fixture("etiqueta_b_label.html")})
    fetcher = make_fetcher(tmp_path, handler)
    payload = etiqueta.fetch(fetcher, "9999ZZZ")
    assert payload["label"] == "B"
    assert payload["label_name"].startswith("B")


def test_fetch_many_includes_labeled_plate(tmp_path):
    handler = etiqueta_handler(
        {
            "9999ZZZ": fixture("etiqueta_b_label.html"),
            "B1234AB": fixture("etiqueta_none.html"),
        }
    )
    fetcher = make_fetcher(tmp_path, handler)
    payload = etiqueta.fetch_many(fetcher, ["9999ZZZ", "B1234AB"])
    by_plate = {item["plate"]: item for item in payload["results"]}
    assert by_plate["9999ZZZ"]["label"] == "B"
    assert by_plate["B1234AB"]["label"] is None
    assert payload["found_count"] == 2
