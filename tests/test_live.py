"""Tests live: solo con DGT_LIVE=1. Comprueban que las fuentes siguen respondiendo."""

from __future__ import annotations

import os

import pytest

from dgt import config
from dgt.cache import Cache
from dgt.http import Fetcher
from dgt.providers import camaras, incidencias, paneles, radares

pytestmark = pytest.mark.live

if os.environ.get("DGT_LIVE") != "1":
    pytest.skip("usa DGT_LIVE=1 para tests live", allow_module_level=True)


@pytest.fixture()
def fetcher(tmp_path):
    return Fetcher(Cache(tmp_path / "cache"), timeout=90)


def test_incidencias_live(fetcher):
    items, source = incidencias.fetch(fetcher)
    assert items
    assert source["url"].startswith(config.NAP_BASE_URL)
    assert all("id" in item for item in items[:10])


def test_camaras_live(fetcher):
    items, _ = camaras.fetch(fetcher)
    assert len(items) > 100
    assert items[0]["image_url"].startswith("http")


def test_paneles_live(fetcher):
    items, _ = paneles.fetch(fetcher)
    assert items
    assert any(panel.get("messages") for panel in items)


def test_radares_live(fetcher):
    items, _ = radares.fetch(fetcher)
    assert len(items) > 100
    assert {item["kind"] for item in items} >= {"cinemometro", "velocidad_media"}


def test_etiqueta_live(fetcher):
    from dgt.providers import etiqueta

    payload = etiqueta.fetch(fetcher, "B1234AB")
    assert payload["found"] is True
    assert payload["label"] in (None, "0", "ECO", "C", "B")


def test_zbe_index_live(fetcher):
    from dgt.providers import zbe

    slugs = zbe.index(fetcher)
    assert len(slugs) >= 40
    assert "Madrid" in slugs
