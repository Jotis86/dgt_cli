from __future__ import annotations

from dgt.cache import Cache


def test_cache_put_get_and_clear(tmp_path):
    cache = Cache(tmp_path / "cache")
    key = cache.key("demo", "https://example.test/x", {"a": "1"})
    cache.put(key, b"hola", {"url": "https://example.test/x?a=1", "source": "demo"})
    entry = cache.get(key, 60)
    assert entry is not None
    assert entry.body == b"hola"
    assert cache.get(key, 0) is None
    assert cache.get(key, 0, allow_stale=True) is not None
    entries = cache.entries()
    assert entries and entries[0]["url"] == "https://example.test/x?…"
    assert cache.clear("demo") == 2
    assert cache.get(key, 60) is None


def test_derived_cache(tmp_path):
    cache = Cache(tmp_path / "cache")
    cache.put_derived("demo", {"a": 1}, {"url": "https://example.test"})
    got = cache.get_derived("demo", 60)
    assert got is not None
    assert got[0] == {"a": 1}
    assert cache.get_derived("demo", 0) is None
    assert cache.clear("demo") >= 1


def test_cache_clear_all(tmp_path):
    cache = Cache(tmp_path / "cache")
    cache.put(cache.key("a", "https://a"), b"a", {"url": "https://a"})
    cache.put_derived("b", {"b": 1}, {"url": "https://b"})
    assert cache.clear() >= 2
    assert cache.entries() == []


def test_large_bodies_are_compressed(tmp_path):
    cache = Cache(tmp_path / "cache")
    key = cache.key("big", "https://example.test/big")
    body = b"x" * 300_000
    cache.put(key, body, {"url": "https://example.test/big"})
    entry = cache.get(key, 60)
    assert entry is not None
    assert entry.body == body
    assert entry.meta["compressed"] is True
    assert cache.body_path(key).stat().st_size < len(body)
