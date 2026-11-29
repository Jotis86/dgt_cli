# Cómo calcula `dgt` las ZBE

`dgt zbe` y `dgt puedo-entrar` trabajan con el fichero DATEX de cada ciudad publicado en el NAP.
No hay una base de datos propia de ordenanzas: se interpreta lo que el ayuntamiento publica.

## Flujo

1. Se descarga `ControledZonePublication/<Ciudad>.xml` y se cachea 24 h.
2. Se leen las `controlledZone`.
3. Por cada `trafficRegulation` se extrae:
   - `accessRestrictionType` (`noEntry`);
   - condiciones `stickerCondition`;
   - polígonos `openlrPolygonCorners`;
   - ventanas `validityTimeSpecification` (`L` = laborables, `F` = sábados/domingos/festivos).
4. `puedo-entrar` obtiene la etiqueta (sede DGT o `--etiqueta`) y evalúa:
   - si la etiqueta está permitida o prohibida;
   - si el horario aplica en `--at`;
   - si `--lat/--lon` cae dentro del polígono;
   - si el día es festivo nacional, autonómico o local.

## Heurística de `negate`

El NAP usa `negate` de forma inconsistente entre ayuntamientos. La heurística validada con
Madrid, Barcelona, Valencia, Bilbao y Sevilla es:

| DATEX | Interpretación |
|---|---|
| `negate=true` + `Sin distintivo` | Se prohíbe circular sin distintivo |
| `negate=true` + `0/ECO/B` | Es una lista de excepción: esas etiquetas pueden circular |
| `negate=true` + todas las etiquetas | No hay prohibición clara; confianza baja |

Cada regla expone `label_inference` (`heuristic` o `direct`).

## Fichas curadas

Hay fichas revisadas a mano en `providers/zbe_overrides.py` para:

- Madrid: zona general, Plaza Elíptica y Distrito Centro.
- Barcelona.
- Valencia.
- Sevilla Cartuja.
- Bilbao: confianza baja; el DATEX no permite concluir una prohibición.

Cada ficha lleva `confidence`, `note`, `url` y `reviewed_at`. No sustituyen a la ordenanza: solo
fijan lo que ya está verificado.

## Festivos

`holidays.py` cubre:

- festivos nacionales 2025–2027;
- festivos autonómicos de las comunidades con ZBE publicada;
- festivos locales estables (Barcelona, Sevilla).

Cada respuesta indica `holiday_coverage`:

- `nacional`
- `nacional+regional`
- `nacional+regional+local`

Los festivos locales variables (Fallas, Corpus, San Fermín…) se revisan a mano. Si no están
cargados, el CLI lo dice en lugar de asumir que no son festivos.

## Confianza

| Nivel | Significado |
|---|---|
| `alta` | Ficha curada y contrastada |
| `media` | Regla DATEX directa o heurística con `Sin distintivo` |
| `baja` | El DATEX no publica etiquetas o la interpretación es ambigua |

`puedo-entrar` devuelve `desconocido` cuando la confianza es baja y no hay una regla clara.

## Límites

DATEX no contiene:

- permisos de residentes;
- autorizaciones puntuales;
- categorías de vehículo;
- excepciones municipales;
- calendario local completo.

Por eso la respuesta es orientativa y siempre incluye un `disclaimer`. Para una decisión legal,
consulta la ordenanza y la web oficial del ayuntamiento.
