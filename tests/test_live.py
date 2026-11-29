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
    for item in items[:10]:
        assert {"id", "kind", "category", "road", "province", "is_active"} <= set(item)


def test_camaras_live(fetcher):
    items, _ = camaras.fetch(fetcher)
    assert len(items) > 100
    assert items[0]["image_url"].startswith("http")
    assert {"id", "road", "image_url"} <= set(items[0])


def test_paneles_live(fetcher):
    items, _ = paneles.fetch(fetcher)
    assert items
    assert any(panel.get("messages") for panel in items)
    assert {"id", "messages", "road"} <= set(items[0])


def test_radares_live(fetcher):
    items, _ = radares.fetch(fetcher)
    assert len(items) > 100
    assert {item["kind"] for item in items} >= {"cinemometro", "velocidad_media"}
    assert {"id", "road", "km", "kind"} <= set(items[0])


def test_etiqueta_live(fetcher):
    from dgt.providers import etiqueta

    payload = etiqueta.fetch(fetcher, "B1234AB")
    assert payload["found"] is True
    assert payload["label"] in (None, "0", "ECO", "C", "B")

    labeled = etiqueta.fetch(fetcher, "9999ZZZ")
    assert labeled["found"] is True
    assert labeled["label"] in ("0", "ECO", "C", "B")


def test_zbe_index_live(fetcher):
    from dgt.providers import zbe

    slugs = zbe.index(fetcher)
    assert len(slugs) >= 40
    assert "Madrid" in slugs


def test_motos_and_camino_live(fetcher):
    from dgt.providers import ubicaciones

    motos, _ = ubicaciones.fetch_motos(fetcher)
    assert len(motos) > 50
    assert {"id", "road", "province"} <= set(motos[0])
    camino, _ = ubicaciones.fetch_camino(fetcher)
    assert len(camino) > 100
    assert {"id", "stage", "province"} <= set(camino[0])
