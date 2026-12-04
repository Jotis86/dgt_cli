# Issue #271 — MCP de la DGT para agentes

Borrador listo para pegar en Reforma Digital.

## Título

MCP `dgt`: tráfico, etiqueta ambiental y ZBE para agentes

## Contexto

Los datos públicos de la DGT están repartidos entre la Sede Electrónica (etiqueta ambiental) y el
Punto de Acceso Nacional (incidencias, cámaras, paneles, radares, ZBE). Ninguno requiere Cl@ve,
pero cada fuente tiene un formato distinto: HTML en la sede, DATEX II 3.7 para el tráfico,
DATEX 1.0 para radares y DATEX 3 para ZBE.

El CLI `dgt` normaliza todo a JSON y añade las combinaciones que no existen en las webs:
`puedo-entrar` cruza la etiqueta con las reglas de la ZBE, `viaje` cruza una ruta con todas las
fuentes y `watch` vigila una vía.

## Propuesta

Publicar `dgt mcp` como servidor MCP de solo lectura. Cada comando es una herramienta:

- `dgt_etiqueta(plate)`
- `dgt_incidencias(provincia?, carretera?, tipo?, limit?)`
- `dgt_v16(provincia?, carretera?)`
- `dgt_asistencia(provincia?, carretera?)`
- `dgt_camaras(carretera?, provincia?, limit?)`
- `dgt_paneles(carretera?, provincia?, limit?)`
- `dgt_radares(carretera?, provincia?, tipo?)`
- `dgt_tramos_motos(provincia?)`
- `dgt_camino(tramo?, provincia?)`
- `dgt_zbe(ciudad)`
- `dgt_puedo_entrar(ciudad, plate?, etiqueta?, zona?, lat?, lon?)`
- `dgt_cargadores(cerca?, potencia?, conector?, limit?)`
- `dgt_limites(carretera?, sentido?, incluir_eliminados?)`
- `dgt_cerca(lat, lon, radio?, tipo?, limit?, incluir_cargadores?)`
- `dgt_viaje(ruta)`

Todas devuelven JSON y fallan con `{"error": {...}}` sin lanzar excepciones.

## Ejemplos de uso

- "¿Hay algo en la AP-9 ahora mismo?"
- "Mi coche es diésel de 2008, ¿puedo entrar en Barcelona?"
- "Voy a Madrid el viernes, ¿qué me encuentro por la A-6?"
- "¿Dónde cargo cerca de Vigo a 50 kW o más?"

## Instalación

```bash
uv tool install 'dgt-cli[mcp] @ git+https://github.com/Jotis86/dgt_cli'
dgt mcp
```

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

## Alcance

Incluido:

- Etiqueta ambiental, incidencias, V16, grúas, cámaras, paneles, radares, tramos de motos, Camino
  de Santiago, cargadores, ZBE, `puedo-entrar` y `viaje`.
- Cache local con TTL por fuente y modo offline.
- Tests offline con fixtures y tests live opt-in.

Fuera de alcance:

- Multas, puntos, informes de conductor y trámites: requieren Cl@ve.
- Publicación en DGT 3.0 (V16, grúas, conos): requiere certificados.
- Parkings municipales: el endpoint de DGT 3.0 no respondió en las pruebas.
- ZBE con permisos de residentes o excepciones municipales: DATEX no los publica.

## Criterios de aceptación

1. `dgt mcp` arranca por stdio y lista las 15 herramientas.
2. Cada herramienta responde con JSON válido y no escribe en disco salvo la cache.
3. `puedo-entrar` devuelve `si`, `no`, `depende` o `desconocido` con el motivo y el aviso legal.
4. `dgt sources --check` valida las fuentes y `dgt cache clear` limpia la cache.
5. README, skill y `docs/mcp.md` documentan instalación, límites y códigos de salida.

## Riesgos

- DATEX y el HTML de la sede pueden cambiar: el CLI devuelve `api_changed` (código 7) y los tests
  live detectan la deriva.
- La ZBE es orientativa: se documenta y se devuelve `unknown_conditions` cuando aplica.
- La sede puede limitar el lote de matrículas: pacing, 2 workers y cache de 24 h.
