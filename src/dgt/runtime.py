"""Estado compartido, errores y salida de los comandos."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, NoReturn

import typer

from . import config, views
from .cache import Cache
from .errors import DgtError, InternalError
from .http import Fetcher
from .output import render_error


@dataclass
class State:
    cache: Cache
    refresh: bool = False
    offline: bool = False
    timeout: float = config.TIMEOUT_SECONDS
    output_format: str = "json"
    fields: str | None = None
    color: bool = True
    page: int = 1
    _fetcher: Fetcher | None = field(default=None, repr=False)

    @property
    def fetcher(self) -> Fetcher:
        if self._fetcher is None:
            self._fetcher = Fetcher(
                self.cache,
                refresh=self.refresh,
                offline=self.offline,
                timeout=self.timeout,
            )
        return self._fetcher


def fail(error: DgtError) -> NoReturn:
    typer.echo(render_error(error), err=True)
    raise typer.Exit(error.exit_code)


def emit(
    produce: Callable[[], Any],
    state: State | None = None,
    fmt: str | None = None,
    fields: str | None = None,
) -> Any:
    try:
        payload = produce()
        text = views.render_payload(
            payload,
            fmt or (state.output_format if state else "json"),
            fields or (state.fields if state else None),
            color=(state.color if state else None),
            page=(state.page if state else 1),
        )
    except (typer.Exit, typer.Abort):
        raise
    except DgtError as error:
        fail(error)
    except Exception as exc:  # noqa: BLE001 - no filtrar valores de la respuesta
        fail(InternalError(f"error interno inesperado: {type(exc).__name__}"))
    typer.echo(text)
    return payload


def check(action: Callable[[], Any]) -> Any:
    try:
        return action()
    except DgtError as error:
        fail(error)


def produce(action: Callable[[], Any]) -> Any:
    """Como emit, pero sin escribir el resultado (para comandos con --out)."""
    try:
        return action()
    except (typer.Exit, typer.Abort):
        raise
    except DgtError as error:
        fail(error)
    except Exception as exc:  # noqa: BLE001
        fail(InternalError(f"error interno inesperado: {type(exc).__name__}"))


def state_of(ctx: typer.Context) -> State:
    return ctx.obj


def progress(label: str):
    seen = {"shown": False, "mb": -1}

    def callback(total: int) -> None:
        seen["shown"] = True
        megabyte = total // (1024 * 1024)
        if megabyte == seen["mb"]:
            return
        seen["mb"] = megabyte
        typer.echo(f"\r{label}: {total / 1024 / 1024:.1f} MB", err=True, nl=False)

    return callback, seen


def write(path: Path, text: str) -> None:
    target = path.expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
