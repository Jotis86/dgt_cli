# dgt-cli

CLI de solo lectura para datos públicos de la DGT. Lee `README.md` antes de cambiar
comportamiento.

## Comandos

- Ejecuta el CLI desde el checkout con `./scripts/run.sh ...` (pone `src/` en `PYTHONPATH`).
- No uses `uv run dgt` para desarrollo: en macOS el `.pth` editable puede llevar `UF_HIDDEN` y
  Python 3.12+ lo ignora. Usa `./scripts/run.sh` o `./scripts/fix-venv.sh`.
- Prefiere `./scripts/sync.sh` a `uv sync`.
- Tests y lint: `./scripts/check.sh`.
- Instalación local estable: `uv tool install .` (wheel, sin `.pth` editable).

## Seguridad y ética

- Todo es público y de solo lectura: no hay login, tokens ni Cl@ve.
- No añadas comandos de multas, puntos, pagos ni trámites: requieren Cl@ve.
- No publiques nada en DGT 3.0 ni en el NAP. V16 y grúas se **leen** del feed de incidencias.
- Mantén el User-Agent honesto y el pacing. No subas workers ni quites la cache sin medir el
  impacto en la sede y en el NAP.
- La cache local puede contener matrículas consultadas. No la commitees y no la subas a issues.
- No inventes datos de ZBE: si DATEX no permite decidir, la respuesta es `depende` o
  `desconocido`, con el aviso de condiciones no interpretables.

## Estructura

- `src/dgt/providers/`: un módulo por fuente. Los parsers reciben XML y devuelven dicts
  normalizados; los filtros son funciones puras.
- `src/dgt/datex.py`: helpers namespace-agnostic. No uses prefijos fijos: conviven DATEX 3.7,
  3.0 y 1.0.
- `src/dgt/http.py`: cache, gzip, reintentos limitados y errores tipados.
- `src/dgt/views.py`: tablas/texto/dashboard. El JSON sigue siendo el defecto.
- `src/dgt/doctor.py`, `holidays.py` y `providers/zbe_overrides.py`: instalación, festivos y
  fichas curadas de ZBE.
- `src/dgt/cli.py`: app Typer, opciones globales y registro. Los comandos viven en
  `src/dgt/commands/`; el estado y la salida, en `runtime.py` y `views.py`.
- `tests/fixtures/`: XML/HTML recortados. Los tests live son opt-in con `DGT_LIVE=1`.

## Al añadir una fuente

1. Añade la entrada en `sources.py` con URL y TTL.
2. Crea el parser con `datex.py` y un filtro puro.
3. Añade fixture y tests offline.
4. Documenta el comando en README y en `skills/dgt/SKILL.md`.
5. Comprueba `dgt doctor --check` y `dgt sources --check`.

## Calidad

- `./scripts/check.sh` ejecuta ruff, mypy y pytest con cobertura. La cobertura no debe bajar del
  85 % (el adaptador MCP opcional está excluido).
- `dgt doctor --audit` revisa campos nulos de las fuentes reales; úsalo antes de un release.
- Los tests live (`DGT_LIVE=1 pytest -m live`) comprueban que las fuentes siguen respondiendo y
  que los campos mínimos no desaparecen.
- No añadas dependencias pesadas para tablas: `views.py` usa texto y ANSI.
