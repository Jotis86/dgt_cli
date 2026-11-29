"""Consulta del distintivo ambiental en la Sede Electrónica de la DGT.

Es un GET normal, sin Cl@ve ni JavaScript. La sede responde 200 incluso cuando la matrícula no
existe, así que la respuesta se interpreta por el bloque de aviso.
"""

from __future__ import annotations

import concurrent.futures
import html
import re
from typing import Any

from .. import config, sources
from ..errors import ApiChangedError, DgtError, NotFoundError
from ..http import Fetcher
from ..normalize import normalize_plate

LABELS = {
    "0": "0 emisiones (azul)",
    "ECO": "ECO (azul y verde)",
    "C": "C (verde)",
    "B": "B (amarilla)",
    "none": "Sin distintivo",
}

_ALERT = re.compile(
    r'<div class="alert alert-(?P<kind>[a-z]+)[^"]*"[^>]*>(?P<body>.*?)</div>',
    re.IGNORECASE | re.DOTALL,
)
_TAG = re.compile(r"<[^>]+>")
_LABEL = re.compile(
    r"\b(?:etiqueta|distintivo)\s*(?:ambiental\s*)?:?\s*"
    r"(?P<label>0|cero|eco|b|c)\b",
    re.IGNORECASE,
)
_IMAGE_LABEL = re.compile(r"distintivo_(?P<label>0|cero|eco|b|c)(?:_|\.)", re.IGNORECASE)
_RESULT_START = re.compile(
    r'<script>\$\("#matricula"\)\.val\("[^"]*"\);?</script>', re.IGNORECASE
)
_SPACES = re.compile(r"\s+")


def _clean(fragment: str) -> str:
    plain = html.unescape(_TAG.sub(" ", fragment))
    return _SPACES.sub(" ", plain).strip(" \t\r\n:;-")


def _normalize_label(value: str) -> str:
    label = value.upper()
    return "0" if label == "CERO" else label


def _result_fragment(page: str) -> str:
    """Aísla el bloque que hay entre el formulario y su script de cierre.

    Así no confundimos la respuesta con el texto estático de la FAQ, que también menciona
    "Etiqueta B" y "Etiqueta C".
    """
    start = _RESULT_START.search(page)
    if start is None:
        return page
    tail = page[start.end() :]
    end = re.search(r'<script type="text/javascript">', tail, re.IGNORECASE)
    return tail[: end.start()] if end is not None else tail


def _label_from_text(fragment: str) -> str | None:
    match = _LABEL.search(fragment)
    return _normalize_label(match.group("label")) if match is not None else None


def _label_from_image(fragment: str) -> str | None:
    match = _IMAGE_LABEL.search(fragment)
    return _normalize_label(match.group("label")) if match is not None else None


def parse_page(page: str, *, plate: str, url: str) -> dict[str, Any]:
    fragment = _result_fragment(page)
    match = _ALERT.search(fragment)
    if match is not None:
        kind = match.group("kind").casefold()
        message = _clean(match.group("body"))
        if kind == "danger" or "no se ha encontrado" in message.casefold():
            raise NotFoundError(
                "la DGT no encuentra esa matrícula; puede ser muy reciente o no existir",
                extra={"source": "etiqueta", "plate": plate},
            )
        if any(
            phrase in message.casefold()
            for phrase in ("sin distintivo", "no tiene derecho", "no cumple los requisitos")
        ):
            label: str | None = None
        else:
            label = _label_from_text(message) or _label_from_image(fragment)
            if label is None:
                raise ApiChangedError(
                    "la sede devolvió un aviso que no contiene una etiqueta reconocible",
                    extra={"source": "etiqueta", "plate": plate, "message": message[:200]},
                )
        return _payload(plate, label, message, url)

    # Cuando el vehículo sí tiene etiqueta la sede usa un bloque border-success, no un aviso.
    success = re.search(
        r'<div class="[^"]*border-success[^"]*".*?(?=<script|$)',
        fragment,
        re.IGNORECASE | re.DOTALL,
    )
    block = success.group(0) if success is not None else fragment
    message = _clean(block)
    label = _label_from_text(message) or _label_from_image(block)
    if label is not None and (
        success is not None or "cumple con los requisitos" in message.casefold()
    ):
        return _payload(plate, label, message, url)
    raise ApiChangedError(
        "la sede de la DGT no devolvió el bloque de resultado esperado",
        extra={
            "source": "etiqueta",
            "url": url,
            "plate": plate,
            "snippet": _clean(fragment)[:300],
        },
    )


def _payload(plate: str, label: str | None, message: str, url: str) -> dict[str, Any]:
    return {
        "plate": plate,
        "found": True,
        "label": label,
        "label_name": LABELS[label] if label else LABELS["none"],
        "message": message,
        "source": {
            "name": "Sede Electrónica DGT",
            "url": url,
            "fetched_at": None,
            "cached": False,
        },
    }


def fetch(fetcher: Fetcher, plate: str) -> dict[str, Any]:
    normalized = normalize_plate(plate)
    source = sources.source("etiqueta")
    fetched = fetcher.get(
        source.url,
        source=source.key,
        ttl=source.ttl,
        params={"matricula": normalized},
    )
    payload = parse_page(fetched.text, plate=normalized, url=fetched.url)
    payload["source"] = fetched.ref("Sede Electrónica DGT")
    return payload


def fetch_many(
    fetcher: Fetcher, plates: list[str], *, workers: int = config.DEFAULT_WORKERS
) -> dict[str, Any]:
    unique: list[str] = []
    seen: set[str] = set()
    invalid: list[dict[str, Any]] = []
    for raw in plates:
        candidate = (raw or "").strip()
        if not candidate:
            continue
        try:
            normalized = normalize_plate(candidate)
        except DgtError as error:
            invalid.append({"input": candidate, **error.to_payload()["error"]})
            continue
        if normalized not in seen:
            seen.add(normalized)
            unique.append(normalized)

    results: dict[str, dict[str, Any]] = {}

    def work(plate: str) -> dict[str, Any]:
        try:
            return fetch(fetcher, plate)
        except DgtError as error:
            return {"plate": plate, "error": error.to_payload()["error"]}

    workers = max(1, min(workers, config.MAX_WORKERS))
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        for payload in pool.map(work, unique):
            results[payload["plate"]] = payload

    items = [results[plate] for plate in unique]
    found = sum(1 for item in items if item.get("found"))
    return {
        "results": items,
        "count": len(items),
        "found_count": found,
        "not_found_count": sum(1 for item in items if item.get("error", {}).get("type") == "not_found"),
        "error_count": sum(1 for item in items if "error" in item),
        "invalid": invalid,
        "invalid_count": len(invalid),
    }


def to_csv(payload: dict[str, Any]) -> str:
    """CSV de salida para flotas: matricula,etiqueta,encontrada,error."""
    lines = ["matricula,etiqueta,etiqueta_nombre,encontrada,error"]
    for item in payload.get("results", []):
        error = item.get("error", {})
        if error:
            label = ""
            name = ""
        else:
            label = item.get("label") or "SIN_ETIQUETA"
            name = item.get("label_name") or ""
        found = "true" if item.get("found") else "false"
        message = error.get("message", "") if error else ""
        message = message.replace('"', '""')
        lines.append(
            f'{item.get("plate", "")},{label},"{name}",{found},"{message}"'
        )
    for item in payload.get("invalid", []):
        message = str(item.get("message", "")).replace('"', '""')
        lines.append(f'{item.get("input", "")},,,"false","{message}"')
    return "\n".join(lines) + "\n"
