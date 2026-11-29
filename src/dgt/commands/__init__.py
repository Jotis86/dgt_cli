"""Registro de comandos Typer."""

from __future__ import annotations

import typer

from . import admin, combos, etiqueta, red, trafico, zbe


def register(app: typer.Typer, cache_app: typer.Typer) -> None:
    etiqueta.register(app)
    trafico.register(app)
    red.register(app)
    zbe.register(app)
    combos.register(app)
    admin.register(app, cache_app)
