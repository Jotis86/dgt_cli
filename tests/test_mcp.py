from __future__ import annotations

import asyncio

import pytest


def test_mcp_registers_all_tools():
    pytest.importorskip("mcp")
    from dgt.mcp import _build

    server = _build()
    tools = asyncio.run(server.list_tools())
    names = {tool.name for tool in tools}
    assert names == {
        "dgt_etiqueta",
        "dgt_incidencias",
        "dgt_v16",
        "dgt_asistencia",
        "dgt_camaras",
        "dgt_paneles",
        "dgt_radares",
        "dgt_tramos_motos",
        "dgt_camino",
        "dgt_zbe",
        "dgt_puedo_entrar",
        "dgt_cargadores",
        "dgt_limites",
        "dgt_cerca",
        "dgt_viaje",
    }
