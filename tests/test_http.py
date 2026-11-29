from __future__ import annotations

import httpx
import pytest

from dgt.cache import Cache
from dgt.errors import BlockedError, OfflineError, UpstreamError
from dgt.http import Fetcher

from .support import fixture


def test_cache_hit_and_offline(tmp_path):
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return httpx.Response(200, text="hola", request=request)

    fetcher = Fetcher(Cache(tmp_path / "cache"), transport=httpx.MockTransport(handler), pacing=0)
    first = fetcher.get("https://example.test/x", source="x", ttl=60)
    second = fetcher.get("https://example.test/x", source="x", ttl=60)
    assert first.body == b"hola"
    assert second.cached is True
    assert calls["n"] == 1

    offline = Fetcher(Cache(tmp_path / "cache"), offline=True, pacing=0)
    cached = offline.get("https://example.test/x", source="x", ttl=1)
    assert cached.body == b"hola"


def test_offline_without_cache_raises(tmp_path):
    fetcher = Fetcher(Cache(tmp_path / "cache"), offline=True, pacing=0)
    with pytest.raises(OfflineError):
        fetcher.get("https://example.test/missing", source="x", ttl=60)


def test_blocked_response(tmp_path):
    def handler(request):
        return httpx.Response(429, text="slow down", request=request)

    fetcher = Fetcher(Cache(tmp_path / "cache"), transport=httpx.MockTransport(handler), pacing=0)
    with pytest.raises(BlockedError):
        fetcher.get("https://example.test/x", source="x", ttl=60)


def test_server_error_retries_and_then_fails(tmp_path):
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return httpx.Response(503, text="down", request=request)

    fetcher = Fetcher(Cache(tmp_path / "cache"), transport=httpx.MockTransport(handler), pacing=0)
    with pytest.raises(UpstreamError):
        fetcher.get("https://example.test/x", source="x", ttl=60, retries=2)
    assert calls["n"] == 3


def test_stale_fallback_on_failure(tmp_path):
    state = {"fail": False}

    def handler(request):
        if state["fail"]:
            return httpx.Response(503, text="down", request=request)
        return httpx.Response(200, text="viejo", request=request)

    cache = Cache(tmp_path / "cache")
    fetcher = Fetcher(cache, transport=httpx.MockTransport(handler), pacing=0)
    fetcher.get("https://example.test/x", source="x", ttl=0)
    state["fail"] = True
    stale = fetcher.get("https://example.test/x", source="x", ttl=0, retries=0)
    assert stale.stale is True
    assert stale.body == b"viejo"


def test_download_streams_to_cache(tmp_path):
    def handler(request):
        return httpx.Response(200, content=fixture("cargadores.xml").encode(), request=request)

    fetcher = Fetcher(Cache(tmp_path / "cache"), transport=httpx.MockTransport(handler), pacing=0)
    fetched = fetcher.download("https://example.test/big.xml", source="big", ttl=60)
    assert fetched.path.is_file()
    assert b"energyInfrastructureSite" in fetched.path.read_bytes()
    again = fetcher.download("https://example.test/big.xml", source="big", ttl=60)
    assert again.cached is True


def test_download_binary(tmp_path):
    def handler(request):
        return httpx.Response(200, content=b"\xff\xd8\xff\xe0jpeg", request=request)

    fetcher = Fetcher(Cache(tmp_path / "cache"), transport=httpx.MockTransport(handler), pacing=0)
    target = tmp_path / "cam.jpg"
    size = fetcher.download_binary("https://example.test/cam.jpg", target)
    assert target.read_bytes() == b"\xff\xd8\xff\xe0jpeg"
    assert size == len(b"\xff\xd8\xff\xe0jpeg")


def test_download_binary_error(tmp_path):
    def handler(request):
        return httpx.Response(404, text="no", request=request)

    fetcher = Fetcher(Cache(tmp_path / "cache"), transport=httpx.MockTransport(handler), pacing=0)
    with pytest.raises(UpstreamError):
        fetcher.download_binary("https://example.test/cam.jpg", tmp_path / "cam.jpg")
    assert not (tmp_path / "cam.jpg").exists()


def test_get_404_and_empty(tmp_path):
    def not_found(request):
        return httpx.Response(404, text="no", request=request)

    fetcher = Fetcher(Cache(tmp_path / "a"), transport=httpx.MockTransport(not_found), pacing=0)
    from dgt.errors import ApiChangedError

    with pytest.raises(ApiChangedError):
        fetcher.get("https://example.test/x", source="x", ttl=60)

    def empty(request):
        return httpx.Response(200, content=b"", request=request)

    fetcher = Fetcher(Cache(tmp_path / "b"), transport=httpx.MockTransport(empty), pacing=0)
    with pytest.raises(BlockedError):
        fetcher.get("https://example.test/x", source="x", ttl=60)


def test_get_timeout_retries(tmp_path):
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        raise httpx.ConnectTimeout("timeout", request=request)

    fetcher = Fetcher(Cache(tmp_path / "cache"), transport=httpx.MockTransport(handler), pacing=0)
    with pytest.raises(UpstreamError):
        fetcher.get("https://example.test/x", source="x", ttl=60, retries=2)
    assert calls["n"] == 3


def test_download_500_raises(tmp_path):
    def handler(request):
        return httpx.Response(500, text="down", request=request)

    fetcher = Fetcher(Cache(tmp_path / "cache"), transport=httpx.MockTransport(handler), pacing=0)
    with pytest.raises(UpstreamError):
        fetcher.download("https://example.test/big.xml", source="big", ttl=60)


def test_download_binary_empty_raises(tmp_path):
    def handler(request):
        return httpx.Response(200, content=b"", request=request)

    fetcher = Fetcher(Cache(tmp_path / "cache"), transport=httpx.MockTransport(handler), pacing=0)
    with pytest.raises(UpstreamError):
        fetcher.download_binary("https://example.test/cam.jpg", tmp_path / "cam.jpg")


def test_download_reports_progress(tmp_path):
    seen = []

    def handler(request):
        return httpx.Response(200, content=b"x" * 5000, request=request)

    fetcher = Fetcher(Cache(tmp_path / "cache"), transport=httpx.MockTransport(handler), pacing=0)
    fetcher.download(
        "https://example.test/big.xml", source="big", ttl=60, progress=seen.append
    )
    assert seen and seen[-1] == 5000
