"""Vigilancia de una carretera o tramo, sin servidor: estado local + NDJSON.

`watch` no promete entrega exactly-once. Guarda los ids vistos y emite solo lo nuevo o lo que
cambia de versión. Si el proceso se cae, el estado queda en disco y continúa donde lo dejó.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from ..errors import UsageError
from ..http import Fetcher
from ..normalize import norm_text, normalize_road
from ..output import render_line
from . import incidencias


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _state_path(directory: Path, road: str, tramo: str | None) -> Path:
    digest = hashlib.sha256(f"{road}|{tramo or ''}".encode("utf-8")).hexdigest()[:12]
    return directory / f"{road.replace('/', '-')}-{digest}.json"


def _load(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"seen": {}}
    try:
        data = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return {"seen": {}}
    return data if isinstance(data, dict) else {"seen": {}}


def _save(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".watch-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _fingerprint(item: dict[str, Any]) -> str:
    return "|".join(
        str(item.get(key) or "")
        for key in ("updated_at", "category", "management", "detail", "road", "km", "status")
    )


def diff(
    previous: dict[str, Any], items: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    seen = previous.get("seen", {})
    current_ids = set()
    new: list[dict[str, Any]] = []
    changed: list[dict[str, Any]] = []
    for item in items:
        identifier = str(item.get("id") or "")
        if not identifier:
            continue
        current_ids.add(identifier)
        fingerprint = _fingerprint(item)
        if identifier not in seen:
            new.append(item)
        elif seen[identifier].get("fingerprint") != fingerprint:
            changed.append(item)
    removed = [
        {"id": identifier, **meta}
        for identifier, meta in seen.items()
        if identifier not in current_ids
    ]
    return new, changed, removed


def next_state(previous: dict[str, Any], items: list[dict[str, Any]]) -> dict[str, Any]:
    old = previous.get("seen", {})
    now = _now()
    seen = {}
    for item in items:
        identifier = str(item.get("id") or "")
        if not identifier:
            continue
        meta = old.get(identifier, {})
        seen[identifier] = {
            "fingerprint": _fingerprint(item),
            "first_seen": meta.get("first_seen", now),
            "last_seen": now,
            "road": item.get("road"),
            "km": item.get("km"),
            "category": item.get("category"),
        }
    return {"seen": seen, "updated_at": now}


def _notify(message: str) -> None:
    if platform.system() == "Darwin":
        try:
            subprocess.run(
                ["osascript", "-e", f'display notification {json.dumps(message)} with title "dgt"'],
                check=False,
                timeout=5,
                capture_output=True,
            )
            return
        except (OSError, subprocess.SubprocessError):
            pass
    print(f"[dgt watch] {message}", file=sys.stderr)


def _webhook(url: str, payload: dict[str, Any]) -> None:
    try:
        httpx.post(url, json=payload, timeout=10)
    except httpx.HTTPError as exc:
        print(f"[dgt watch] webhook falló: {type(exc).__name__}", file=sys.stderr)


def run(
    fetcher: Fetcher,
    *,
    carretera: str,
    tramo: str | None = None,
    interval: int = 300,
    once: bool = False,
    state_dir: Path | None = None,
    notify: bool = False,
    webhook: str | None = None,
) -> None:
    road = normalize_road(carretera)
    if not road:
        raise UsageError("--carretera no puede estar vacía")
    if interval < 30:
        raise UsageError("--interval debe ser al menos 30 segundos")
    directory = (state_dir or fetcher.cache.root / "watch").expanduser()
    path = _state_path(directory, road, tramo)
    needle = norm_text(tramo) if tramo else None

    while True:
        items, _source = incidencias.fetch(fetcher)
        selected = incidencias.dedupe(
            incidencias.filter_items(items, carretera=road, kinds={"normal", "v16", "grua"})
        )
        if needle:
            tokens = [token for token in re.split(r"[\s/\-]+", needle) if len(token) > 2]
            selected = [
                item
                for item in selected
                if all(
                    token
                    in norm_text(
                        " ".join(
                            str(item.get(key) or "")
                            for key in (
                                "municipality",
                                "description",
                                "road_destination",
                                "province",
                            )
                        )
                    )
                    for token in tokens
                )
            ]
        previous = _load(path)
        new, changed, removed = diff(previous, selected)
        for item in new:
            print(render_line({"event": "new", "detected_at": _now(), "incident": item}))
        for item in changed:
            print(render_line({"event": "updated", "detected_at": _now(), "incident": item}))
        for item in removed:
            print(
                render_line(
                    {
                        "event": "removed",
                        "detected_at": _now(),
                        "incident": {key: item.get(key) for key in ("id", "road", "km")},
                    }
                )
            )
        if new or changed:
            _notify(
                f"{len(new) + len(changed)} novedad(es) en {road}"
                + (f" ({tramo})" if tramo else "")
            )
            if webhook:
                _webhook(
                    webhook,
                    {
                        "event": "dgt.watch",
                        "road": road,
                        "tramo": tramo,
                        "new": new,
                        "updated": changed,
                    },
                )
        _save(path, next_state(previous, selected))
        if once:
            return
        time.sleep(interval)
