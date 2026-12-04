# MCP de `dgt`

`dgt mcp` arranca un servidor MCP por stdio con herramientas de solo lectura. Instala el extra:

```bash
uv tool install 'dgt-cli[mcp] @ git+https://github.com/Jotis86/dgt_cli'
```

Configuración para Claude Desktop (`~/Library/Application Support/Claude/claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "dgt": {
      "command": "dgt",
      "args": ["mcp"]
    }
  }
}
```

Para otros clientes, el comando es `dgt mcp` y el transporte es stdio.

## Herramientas

| Herramienta | Equivale a |
| --- | --- |
| `dgt_etiqueta(plate)` | `dgt etiqueta <matrícula>` |
| `dgt_incidencias(provincia?, carretera?, tipo?, limit?)` | `dgt incidencias` |
| `dgt_v16(provincia?, carretera?)` | `dgt v16` |
| `dgt_asistencia(provincia?, carretera?)` | `dgt asistencia` |
| `dgt_camaras(carretera?, provincia?, limit?)` | `dgt camaras` |
| `dgt_paneles(carretera?, provincia?, limit?)` | `dgt paneles` |
| `dgt_radares(carretera?, provincia?, tipo?)` | `dgt radares` |
| `dgt_tramos_motos(provincia?)` | `dgt tramos-motos` |
| `dgt_camino(tramo?, provincia?)` | `dgt camino` |
| `dgt_zbe(ciudad)` | `dgt zbe` |
| `dgt_puedo_entrar(ciudad, plate?, etiqueta?, zona?, lat?, lon?)` | `dgt puedo-entrar` |
| `dgt_cargadores(cerca?, potencia?, conector?, limit?)` | `dgt cargadores` |
| `dgt_limites(carretera?, sentido?, incluir_eliminados?)` | `dgt limites` |
| `dgt_cerca(lat, lon, radio?, tipo?, limit?, incluir_cargadores?)` | `dgt cerca` |
| `dgt_viaje(ruta, limit?)` | `dgt viaje`, resumido |

Todas devuelven un objeto JSON. Si la fuente falla, devuelven `{"error": {...}}` en lugar de
lanzar una excepción, para que el agente pueda explicar el fallo.

## Límites

- No hay herramientas de escritura.
- `dgt_watch` no está expuesta: es un bucle infinito y no encaja en una llamada MCP.
- La cache es compartida con el CLI (`~/.cache/dgt-cli`).
