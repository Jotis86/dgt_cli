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
    for item in items:
        assert {"id", "kind", "category", "road", "province", "is_active"} <= set(item)
        assert item["road"] and item["province"]
        assert item["km"] is not None
        assert item["latitude"] is not None and item["longitude"] is not None


def test_camaras_live(fetcher):
    items, _ = camaras.fetch(fetcher)
    assert len(items) > 100
    assert items[0]["image_url"].startswith("http")
    assert all(
        item["road"] and item["province"] and item["km"] is not None
        and item["latitude"] is not None and item["longitude"] is not None
        and item["image_url"]
        for item in items
    )


def test_paneles_live(fetcher):
    items, _ = paneles.fetch(fetcher)
    assert items
    assert any(panel.get("messages") for panel in items)
    assert all(item["messages"] and item["road"] and item["province"] for item in items)


def test_radares_live(fetcher):
    items, _ = radares.fetch(fetcher)
    assert len(items) > 100
    assert {item["kind"] for item in items} >= {"cinemometro", "velocidad_media"}
    assert all(
        item["road"] and item["province"] and item["km"] is not None
        and item["latitude"] is not None and item["longitude"] is not None
        for item in items
    )


def test_etiqueta_live(fetcher):
    from dgt.providers import etiqueta

    payload = etiqueta.fetch(fetcher, "B1234AB")
    assert payload["found"] is True
    assert payload["label"] in (None, "0", "ECO", "C", "B")

    # Una matrícula real con distintivo: no se guarda en el repositorio.
    plate = os.environ.get("DGT_LIVE_PLATE")
    if not plate:
        return
    labeled = etiqueta.fetch(fetcher, plate)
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
    assert all(m["road"] and m["province"] and m["km"] is not None for m in motos)
    camino, _ = ubicaciones.fetch_camino(fetcher)
    assert len(camino) > 100
    with_road = sum(1 for c in camino if c["road"] and c["province"])
    assert with_road / len(camino) >= 0.9


def test_sct_and_gv_contract(fetcher):
    from dgt.providers import incidencias

    for key in ("sct", "gv"):
        items, _ = incidencias.fetch_source(fetcher, key)
        assert items
        assert all(i["road"] and i["province"] and i["km"] is not None for i in items[:20])


def test_zbe_curated_cities_live(fetcher):
    from dgt.providers import zbe

    for city in ("Madrid", "Barcelona", "Valencia", "Bilbao", "SevillaCartuja"):
        slug, zones, _ = zbe.fetch_city(fetcher, city)
        assert zones, city
        assert all(zone.get("confidence") for zone in zones), city


def test_limites_live(fetcher):
    from dgt.providers import limites

    items, _ = limites.fetch(fetcher)
    assert len(items) > 100
    assert all(item["road"] and item["limit_kmh"] is not None for item in items)
