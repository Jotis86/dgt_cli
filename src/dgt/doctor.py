"""`dgt doctor`: comprueba instalación, cache y fuentes."""

from __future__ import annotations

import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from . import audit as audit_module
from . import package_version, sources
from .errors import DgtError


def git_commit() -> str | None:
    root = Path(__file__).resolve().parents[2]
    if not (root / ".git").exists():
        return None
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--short", "HEAD"],
            check=False,
            capture_output=True,
            text=True,
            timeout=3,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip() or None


def _writable(directory: Path) -> tuple[bool, str]:
    try:
        directory.mkdir(parents=True, exist_ok=True)
        probe = directory / ".doctor-probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
    except OSError as exc:
        return False, f"{directory}: {exc.strerror}"
    return True, str(directory)


def run(
    state: Any, *, check: bool = False, full: bool = False, audit: bool = False
) -> dict[str, Any]:
    executable = shutil.which("dgt")
    writable, cache_detail = _writable(state.cache.root)
    checks = [
        {
            "name": "python",
            "ok": sys.version_info >= (3, 12),
            "detail": platform.python_version(),
        },
        {
            "name": "dgt en PATH",
            "ok": executable is not None,
            "detail": executable
            or "no está instalado; ejecuta `uv tool install .` desde el proyecto",
        },
        {
            "name": "cache escribible",
            "ok": writable,
            "detail": cache_detail,
        },
        {
            "name": "version",
            "ok": True,
            "detail": package_version() or "dev",
        },
        {
            "name": "commit",
            "ok": True,
            "detail": git_commit() or "sin checkout git",
        },
    ]

    source_results = []
    if check:
        for item in sources.describe():
            key = str(item["key"])
            if key == "cargadores" and not full:
                source_results.append(
                    {**item, "ok": None, "detail": "omitida; usa --full"}
                )
                continue
            try:
                fetched = state.fetcher.get(
                    str(item["url"]), source=key, ttl=int(str(item["ttl_seconds"]))
                )
                source_results.append(
                    {
                        **item,
                        "ok": True,
                        "detail": f"{len(fetched.body)} bytes",
                        "cached": fetched.cached,
                    }
                )
            except DgtError as error:
                source_results.append(
                    {**item, "ok": False, "detail": error.to_payload()["error"]["message"]}
                )
        checks.append(
            {
                "name": "fuentes",
                "ok": all(item.get("ok") is not False for item in source_results),
                "detail": f"{sum(1 for item in source_results if item.get('ok') is True)}"
                f"/{len(source_results)} responden",
            }
        )

    audit_payload = None
    if audit:
        audit_payload = audit_module.run(state.fetcher, include_chargers=full)
        checks.append(
            {
                "name": "auditoría de campos",
                "ok": audit_payload["ok"],
                "detail": f"{sum(1 for item in audit_payload['sources'] if item['ok'])}"
                f"/{audit_payload['count']} fuentes completas",
            }
        )

    return {
        "ok": all(bool(check["ok"]) for check in checks),
        "version": package_version() or "dev",
        "commit": git_commit(),
        "python": platform.python_version(),
        "cache_dir": str(state.cache.root),
        "checks": checks,
        "sources": source_results,
        "audit": audit_payload,
    }
