"""Utilidades compartidas por los tests offline."""

from __future__ import annotations

import json
from pathlib import Path

import httpx

from dgt.cache import Cache
from dgt.http import Fetcher

FIXTURES = Path(__file__).parent / "fixtures"


def fixture(name: str) -> str:
    return (FIXTURES / name).read_text("utf-8")


def make_fetcher(tmp_path: Path, handler, **kwargs) -> Fetcher:
    return Fetcher(
        Cache(tmp_path / "cache"),
        transport=httpx.MockTransport(handler),
        pacing=0,
        timeout=5,
        **kwargs,
    )


def static_handler(mapping: dict[str, str], *, default_status: int = 404):
    """Devuelve un handler que sirve los textos cuyo fragmento de URL coincide."""

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        for fragment, body in mapping.items():
            if fragment in url:
                content_type = "text/html" if body.lstrip().startswith("<html") else "application/xml"
                return httpx.Response(
                    200, text=body, headers={"content-type": content_type}, request=request
                )
        return httpx.Response(default_status, text="not found", request=request)

    return handler


def etiqueta_handler(plates: dict[str, str]):
    """Sirve la página de la sede según el parámetro matricula."""

    def handler(request: httpx.Request) -> httpx.Response:
        if "distintivo-ambiental" not in str(request.url):
            return httpx.Response(404, text="not found", request=request)
        plate = request.url.params.get("matricula", "")
        body = plates.get(plate)
        if body is None:
            body = fixture("etiqueta_notfound.html")
        return httpx.Response(
            200, text=body, headers={"content-type": "text/html; charset=utf-8"}, request=request
        )

    return handler


def json_text(payload) -> str:
    return json.dumps(payload, ensure_ascii=False)
