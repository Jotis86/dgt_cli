"""URLs, tiempos de cache y configuración del entorno.

Todas las fuentes son públicas y no requieren autenticación. El cliente se identifica con un
User-Agent honesto: no hay que camuflarse ante el NAP ni ante la sede de la DGT.
"""

from __future__ import annotations

import os
from pathlib import Path

from . import package_version

NAP_BASE_URL = os.environ.get("DGT_NAP_URL", "https://nap.dgt.es").rstrip("/")
SEDE_BASE_URL = os.environ.get("DGT_SEDE_URL", "https://sede.dgt.gob.es").rstrip("/")

ETIQUETA_PATH = "/es/vehiculos/informacion-de-vehiculos/distintivo-ambiental/index.html"

TIMEOUT_SECONDS = float(os.environ.get("DGT_TIMEOUT", "45"))
LARGE_TIMEOUT_SECONDS = float(os.environ.get("DGT_TIMEOUT_LARGE", "180"))
PACING_SECONDS = float(os.environ.get("DGT_PACING", "0.4"))

_USER_AGENT_VERSION = package_version() or "dev"
USER_AGENT = os.environ.get(
    "DGT_USER_AGENT",
    f"dgt-cli/{_USER_AGENT_VERSION} (+https://github.com/Jotis86/dgt_cli)",
)

DEFAULT_WORKERS = 2
MAX_WORKERS = 4

# Segundos. Las fuentes de tráfico en vivo caducan rápido; las fijas, una vez al día.
TTL_LIVE = int(os.environ.get("DGT_TTL_LIVE", "60"))
TTL_NEAR_LIVE = int(os.environ.get("DGT_TTL_NEAR_LIVE", "600"))
TTL_STATIC = int(os.environ.get("DGT_TTL_STATIC", "86400"))
TTL_CHARGERS = int(os.environ.get("DGT_TTL_CHARGERS", str(7 * 86400)))
TTL_PLATE = int(os.environ.get("DGT_TTL_PLATE", "86400"))

CACHE_DIR_ENV = "DGT_CACHE_DIR"


def default_cache_dir() -> Path:
    env = os.environ.get(CACHE_DIR_ENV)
    if env:
        return Path(env).expanduser()
    xdg = os.environ.get("XDG_CACHE_HOME")
    base = Path(xdg).expanduser() if xdg else Path.home() / ".cache"
    return base / "dgt-cli"


def etiqueta_url() -> str:
    return SEDE_BASE_URL + ETIQUETA_PATH


def nap(path: str) -> str:
    return NAP_BASE_URL + "/" + path.lstrip("/")

MCP_INSTALL = (
    "uv tool install 'dgt-cli[mcp] @ git+https://github.com/Jotis86/dgt_cli'"
)
