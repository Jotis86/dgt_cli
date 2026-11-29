"""Cliente HTTP con cache, pacing y reintentos limitados.

Las fuentes son públicas. Se manda gzip, un User-Agent honesto y como máximo un reintento en
errores transitorios. Nunca se reintenta un 4xx.
"""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import httpx

from . import config
from .cache import Cache
from .errors import ApiChangedError, BlockedError, OfflineError, UpstreamError

_DEFAULT_TRANSPORT: httpx.BaseTransport | None = None
_PACE_LOCK = threading.Lock()
_LAST_REQUEST = 0.0


def set_default_transport(transport: httpx.BaseTransport | None) -> None:
    """Hook para tests: sustituye la red por un httpx.MockTransport."""
    global _DEFAULT_TRANSPORT
    _DEFAULT_TRANSPORT = transport


def _pace(seconds: float) -> None:
    if seconds <= 0:
        return
    global _LAST_REQUEST
    with _PACE_LOCK:
        elapsed = time.monotonic() - _LAST_REQUEST
        if elapsed < seconds:
            time.sleep(seconds - elapsed)
        _LAST_REQUEST = time.monotonic()


def _iso_now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


@dataclass
class Fetched:
    source: str
    url: str
    body: bytes
    meta: dict[str, Any]
    cached: bool
    stale: bool
    age_seconds: float
    content_type: str | None

    @property
    def text(self) -> str:
        return self.body.decode("utf-8", "replace")

    def ref(self, name: str | None = None) -> dict[str, Any]:
        ref: dict[str, Any] = {
            "name": name or self.source,
            "url": self.url,
            "fetched_at": self.meta.get("fetched_at"),
            "cached": self.cached,
        }
        if self.stale:
            ref["stale"] = True
            ref["age_seconds"] = round(self.age_seconds, 1)
        return ref


@dataclass
class FetchedFile:
    source: str
    url: str
    path: Path
    meta: dict[str, Any]
    cached: bool
    stale: bool
    age_seconds: float

    def ref(self, name: str | None = None) -> dict[str, Any]:
        ref: dict[str, Any] = {
            "name": name or self.source,
            "url": self.url,
            "fetched_at": self.meta.get("fetched_at"),
            "cached": self.cached,
        }
        if self.stale:
            ref["stale"] = True
            ref["age_seconds"] = round(self.age_seconds, 1)
        return ref


class Fetcher:
    def __init__(
        self,
        cache: Cache,
        *,
        refresh: bool = False,
        offline: bool = False,
        timeout: float | None = None,
        pacing: float | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.cache = cache
        self.refresh = refresh
        self.offline = offline
        self.timeout = config.TIMEOUT_SECONDS if timeout is None else timeout
        self.pacing = config.PACING_SECONDS if pacing is None else pacing
        self._transport = transport if transport is not None else _DEFAULT_TRANSPORT
        self._http = httpx.Client(
            timeout=httpx.Timeout(self.timeout),
            follow_redirects=True,
            transport=self._transport,
            headers={
                "User-Agent": config.USER_AGENT,
                "Accept": "application/json, application/xml, text/xml;q=0.9, "
                "text/html;q=0.8, */*;q=0.7",
                "Accept-Language": "es-ES,es;q=0.9",
            },
        )

    def __enter__(self) -> Fetcher:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        self._http.close()

    # ------------------------------------------------------------------ helpers

    def _key(self, source: str, url: str, params: dict[str, Any] | None) -> str:
        return self.cache.key(source, url, params)

    def _cached(
        self, key: str, ttl: float, *, allow_stale_in_offline: bool = True
    ) -> Fetched | None:
        entry = self.cache.get(key, ttl, allow_stale=self.offline and allow_stale_in_offline)
        if entry is None:
            return None
        meta = entry.meta
        return Fetched(
            source=str(meta.get("source") or ""),
            url=str(meta.get("url") or ""),
            body=entry.body,
            meta=meta,
            cached=True,
            stale=not entry.fresh,
            age_seconds=entry.age_seconds,
            content_type=meta.get("content_type"),
        )

    def get(
        self,
        url: str,
        *,
        source: str,
        ttl: float,
        params: dict[str, Any] | None = None,
        timeout: float | None = None,
        retries: int = 1,
    ) -> Fetched:
        key = self._key(source, url, params)
        if not self.refresh and not self.offline:
            cached = self._cached(key, ttl)
            if cached is not None:
                cached.source = source
                return cached
        if self.offline:
            cached = self._cached(key, ttl, allow_stale_in_offline=True)
            if cached is None:
                raise OfflineError(
                    f"modo offline: no hay copia de {source} en cache", extra={"source": source}
                )
            cached.source = source
            return cached

        query = f"?{urlencode(params, doseq=True)}" if params else ""
        full_url = url + query
        last_error: Exception | None = None
        for attempt in range(retries + 1):
            try:
                _pace(self.pacing)
                response = self._http.get(full_url, timeout=timeout or self.timeout)
                body = response.content
                status = response.status_code
                if status in (403, 429):
                    raise BlockedError(http_status=status, extra={"source": source})
                if status >= 500:
                    raise UpstreamError(
                        f"{source} devolvió HTTP {status}", http_status=status
                    )
                if status == 404:
                    raise ApiChangedError(
                        f"{source} devolvió 404; el endpoint puede haber cambiado",
                        http_status=status,
                    )
                if status >= 400:
                    raise UpstreamError(
                        f"{source} devolvió HTTP {status}", http_status=status
                    )
                if not body:
                    raise BlockedError(
                        f"{source} devolvió una respuesta vacía (posible bloqueo)",
                        http_status=status,
                    )
                meta = {
                    "source": source,
                    "url": full_url,
                    "fetched_at": _iso_now(),
                    "content_type": response.headers.get("content-type"),
                }
                self.cache.put(key, body, meta)
                return Fetched(
                    source=source,
                    url=full_url,
                    body=body,
                    meta=meta,
                    cached=False,
                    stale=False,
                    age_seconds=0.0,
                    content_type=meta["content_type"],
                )
            except (httpx.TimeoutException, UpstreamError) as exc:
                last_error = exc
                if attempt < retries:
                    time.sleep(1.0 + attempt)
                    continue
            except httpx.HTTPError as exc:
                last_error = exc
                if attempt < retries:
                    time.sleep(1.0 + attempt)
                    continue

        # Si hay una copia antigua, es mejor devolverla marcada como stale que fallar sin datos.
        stale = self.cache.get(key, ttl, allow_stale=True)
        if stale is not None and stale.age_seconds <= max(ttl * 20, 3600):
            meta = stale.meta
            return Fetched(
                source=source,
                url=str(meta.get("url") or full_url),
                body=stale.body,
                meta=meta,
                cached=True,
                stale=True,
                age_seconds=stale.age_seconds,
                content_type=meta.get("content_type"),
            )
        if isinstance(last_error, UpstreamError):
            raise last_error
        raise UpstreamError(
            f"no se pudo conectar con {source}", extra={"source": source}
        ) from last_error

    def get_text(self, url: str, **kwargs: Any) -> Fetched:
        return self.get(url, **kwargs)

    def download_binary(
        self, url: str, destination: Path, *, timeout: float | None = None
    ) -> int:
        """Descarga una imagen u otro binario a destination, sin pasar por la cache."""
        destination.parent.mkdir(parents=True, exist_ok=True)
        tmp = destination.with_name(destination.name + ".part")
        try:
            _pace(self.pacing)
            with self._http.stream(
                "GET", url, timeout=timeout or self.timeout
            ) as response:
                status = response.status_code
                if status in (403, 429):
                    raise BlockedError(http_status=status, extra={"url": url})
                if status >= 500:
                    raise UpstreamError(f"la imagen devolvió HTTP {status}", http_status=status)
                if status >= 400:
                    raise UpstreamError(f"la imagen devolvió HTTP {status}", http_status=status)
                with tmp.open("wb") as handle:
                    for chunk in response.iter_bytes():
                        handle.write(chunk)
            if tmp.stat().st_size == 0:
                raise UpstreamError("la imagen llegó vacía")
            os.replace(tmp, destination)
            return destination.stat().st_size
        except (httpx.TimeoutException, httpx.HTTPError) as exc:
            raise UpstreamError("no se pudo descargar la imagen") from exc
        finally:
            tmp.unlink(missing_ok=True)

    # ------------------------------------------------------------------ ficheros grandes

    def download(
        self,
        url: str,
        *,
        source: str,
        ttl: float,
        timeout: float | None = None,
        progress: Callable[[int], None] | None = None,
    ) -> FetchedFile:
        key = self._key(source, url, None)
        if not self.refresh and not self.offline:
            entry = self.cache.get(key, ttl)
            if entry is not None:
                path = self.cache.body_path(key)
                if path.is_file():
                    return FetchedFile(
                        source=source,
                        url=str(entry.meta.get("url") or url),
                        path=path,
                        meta=entry.meta,
                        cached=True,
                        stale=False,
                        age_seconds=entry.age_seconds,
                    )
        if self.offline:
            entry = self.cache.get(key, ttl, allow_stale=True)
            path = self.cache.body_path(key)
            if entry is not None and path.is_file():
                return FetchedFile(
                    source=source,
                    url=str(entry.meta.get("url") or url),
                    path=path,
                    meta=entry.meta,
                    cached=True,
                    stale=not entry.fresh,
                    age_seconds=entry.age_seconds,
                )
            raise OfflineError(
                f"modo offline: no hay copia de {source} en cache", extra={"source": source}
            )

        _pace(self.pacing)
        tmp_dir = self.cache.root / "tmp"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        tmp_path = tmp_dir / f".{abs(hash((source, url, time.time())))!s}.part"
        try:
            with self._http.stream(
                "GET", url, timeout=timeout or config.LARGE_TIMEOUT_SECONDS
            ) as response:
                status = response.status_code
                if status in (403, 429):
                    raise BlockedError(http_status=status, extra={"source": source})
                if status >= 500:
                    raise UpstreamError(
                        f"{source} devolvió HTTP {status}", http_status=status
                    )
                if status >= 400:
                    raise UpstreamError(
                        f"{source} devolvió HTTP {status}", http_status=status
                    )
                downloaded = 0
                with tmp_path.open("wb") as handle:
                    for chunk in response.iter_bytes():
                        handle.write(chunk)
                        downloaded += len(chunk)
                        if progress is not None:
                            progress(downloaded)
            if tmp_path.stat().st_size == 0:
                raise BlockedError(
                    f"{source} devolvió una respuesta vacía (posible bloqueo)",
                    http_status=200,
                )
            meta = {
                "source": source,
                "url": url,
                "fetched_at": _iso_now(),
                "content_type": "application/xml",
            }
            final_path = self.cache.put_file(key, tmp_path, meta)
            return FetchedFile(
                source=source,
                url=url,
                path=final_path,
                meta=meta,
                cached=False,
                stale=False,
                age_seconds=0.0,
            )
        except (httpx.TimeoutException, httpx.HTTPError) as exc:
            stale = self.cache.get(key, ttl, allow_stale=True)
            path = self.cache.body_path(key)
            if stale is not None and path.is_file() and stale.age_seconds <= 7 * 86400:
                return FetchedFile(
                    source=source,
                    url=str(stale.meta.get("url") or url),
                    path=path,
                    meta=stale.meta,
                    cached=True,
                    stale=True,
                    age_seconds=stale.age_seconds,
                )
            raise UpstreamError(
                f"no se pudo conectar con {source}", extra={"source": source}
            ) from exc
        finally:
            tmp_path.unlink(missing_ok=True)
