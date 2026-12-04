# dgt-cli

Pregúntale a tu asistente de IA por el tráfico en España y que responda con **datos reales de la DGT**.

*An MCP server and JSON CLI for Spanish traffic data: incidents, low-emission zones and routes. No API key needed.*

> **Tú:** ¿Cómo está la AP-9?
>
> **Claude:** Hay dos vehículos parados: uno en el km 12, en Cambre, y otro en el km 72, en Santiago. También hay carriles cortados por obras en los km 128,8 y 129,6, en Pontevedra.

> **Tú:** ¿Puedo entrar en Madrid con etiqueta B?
>
> **Claude:** En la ciudad sí, pero no en el Distrito Centro. Es orientativo: no tiene en cuenta permisos de residentes ni excepciones, así que compruébalo en la web del ayuntamiento.

<sub>Datos consultados el 4 de diciembre de 2026 con `dgt_viaje` y `dgt_puedo_entrar`.</sub>

## Para qué sirve

- **Antes de salir:** accidentes, obras, vehículos parados y radares de tu ruta.
- **Antes de entrar en una ciudad:** si tu etiqueta ambiental te lo permite.
- **En ruta:** cámaras, paneles luminosos y puntos de recarga cercanos.

Todo sale de fuentes abiertas: la Sede Electrónica de la DGT y el Punto de Acceso Nacional
(NAP). No hay login, claves ni Cl@ve, y solo se leen datos.

> Proyecto no oficial, sin relación con la DGT. Revisa la licencia y el aviso legal de los datos
> antes de redistribuirlos.

## Instalación

Necesitas [uv](https://docs.astral.sh/uv/):

```bash
uv tool install 'dgt-cli[mcp]'
dgt doctor
```

Con Homebrew, si solo quieres la terminal (no incluye el servidor MCP):

```bash
brew install Jotis86/tap/dgt
```

Para usarlo con Claude Code:

```bash
claude mcp add dgt -- dgt mcp
```

La configuración de otros asistentes está en [`docs/mcp.md`](https://github.com/Jotis86/dgt_cli/blob/main/docs/mcp.md). También puedes usarlo sin
IA, desde la terminal:

```bash
dgt viaje --ruta AP-9,A-52
dgt puedo-entrar --etiqueta B --ciudad madrid
```

## Todos los comandos

| Comando | Qué devuelve |
| --- | --- |
| `dgt etiqueta 1234ABC` | Etiqueta ambiental: `0`, `ECO`, `C`, `B` o sin distintivo |
| `dgt etiqueta --file matriculas.csv` | Consulta en lote con salida JSON o CSV |
| `dgt incidencias --provincia pontevedra` | Accidentes, obras, retenciones, cortes, meteorología |
| `dgt incidencias --carretera AP-9 --tipo obras` | Filtra por vía y tipo |
| `dgt incidencias --fuente todas` | DGT + Servei Català + Gobierno Vasco |
| `dgt v16 --provincia ourense` | Vehículos parados con la baliza V16 |
| `dgt asistencia --provincia pontevedra` | Grúas de asistencia en carretera |
| `dgt camaras --carretera A-52` | Cámaras con el enlace a la imagen actual |
| `dgt paneles --carretera AP-9` | Lo que dicen ahora los paneles luminosos |
| `dgt radares --carretera A-52` | Radares fijos y tramos de velocidad media |
| `dgt limites --carretera A-1` | Límites de velocidad por tramo y sentido |
| `dgt tramos-motos --provincia lugo` | Tramos de alto riesgo para motoristas |
| `dgt camino --tramo sarria` | Cruces peligrosos del Camino de Santiago |
| `dgt cargadores --cerca Vigo --potencia 50` | Puntos de recarga para coches eléctricos |
| `dgt zbe madrid` | Zonas de Bajas Emisiones y sus reglas |
| `dgt puedo-entrar 1234ABC --ciudad madrid` | Etiqueta + reglas ZBE: sí, no o depende |
| `dgt viaje --ruta AP-9,A-52,A-6` | Incidencias, obras, radares, cámaras y paneles de la ruta |
| `dgt watch --carretera AP-9` | Avisa de incidencias nuevas en tu trayecto |
| `dgt cerca --lat 40.41 --lon -3.70 --radio 2` | Incidencias, cámaras, radares y cargadores alrededor de un punto |
| `dgt doctor` | Comprueba instalación, cache y fuentes |
| `dgt sources --check` | Estado de todas las fuentes |
| `dgt mcp` | Servidor MCP para agentes (extra `[mcp]`) |

Autocompletado opcional:

```bash
dgt --install-completion
exec zsh
```

Para desarrollo, `scripts/run.sh` pone `src/` en `PYTHONPATH` y evita el problema de macOS con
los `.pth` editables ocultos. Para uso diario, `uv tool install .` instala un wheel y no depende
de esa ruta.

## Uso

Cada comando escribe **JSON en stdout**. `--help` y `--version` son la única salida de texto.
Los errores van a stderr como JSON y con un código de salida estable.

```bash
dgt etiqueta 1234ABC
dgt incidencias --carretera AP-9 --tipo obras
dgt camaras --carretera A-52 --limit 5
dgt paneles --carretera AP-9
dgt radares --carretera A-52 --tipo cinemometro
dgt zbe --list
dgt zbe madrid
dgt puedo-entrar 1234ABC --ciudad madrid
dgt puedo-entrar --etiqueta B --ciudad barcelona
dgt viaje --ruta AP-9,A-52
dgt watch --carretera AP-9 --tramo vigo --once
```

Opciones globales:

- `--cache-dir PATH`: directorio de cache (por defecto `~/.cache/dgt-cli`).
- `--refresh`: ignora la cache y vuelve a descargar.
- `--offline`: no hace red; usa la cache aunque esté caducada.
- `--timeout SEGUNDOS`.
- `--format json|table|text|geojson`: salida para máquinas, tablas, texto o mapas.
- `--fields vía,km`: columnas de la tabla.
- `--no-color`: sin color en las tablas.
- `--page N`: página de la tabla (empieza en 1).

Sin argumentos, `dgt` muestra un panel con la versión, la cache y ejemplos:

```bash
dgt
```

`dgt doctor` comprueba Python, si `dgt` está en el PATH, la cache, la versión y el commit. Con
`--check` valida también las fuentes (y con `--full` incluye los 84 MB de cargadores). Con
`--audit` revisa el porcentaje de campos nulos de cada fuente: es la red de seguridad contra
cambios de esquema.

### Etiqueta ambiental

```bash
dgt etiqueta 1234ABC
dgt etiqueta --file matriculas.csv
dgt etiqueta --file flota.csv --format csv --out etiquetas.csv
```

`--file` espera un CSV con una columna `matricula` (o `matrícula`, `plate`, `placa`) o, si no hay
cabecera, la primera columna. Se aceptan separadores `,`, `;` y tabulador.

---

```json
{
  "plate": "B1234AB",
  "found": true,
  "label": null,
  "label_name": "Sin distintivo",
  "message": "Sin distintivo. Tu vehículo no cumple los requisitos...",
  "source": {
    "name": "Sede Electrónica DGT",
    "url": "https://sede.dgt.gob.es/...matricula=B1234AB",
    "fetched_at": "2026-11-29T10:20:00+01:00",
    "cached": false
  }
}
```

- `label`: `"0"`, `"ECO"`, `"C"`, `"B"` o `null` (sin distintivo).
- Si la matrícula no existe, el comando sale con **código 4** y un error `not_found`.
- La DGT actualiza los datos a diario; la respuesta se cachea 24 h.

### Incidencias, V16 y grúas

El feed `SituationPublication` trae las incidencias normales y también los registros `V16_` y
`GRU_`. `dgt incidencias` excluye estos dos por defecto; usa `--incluir-v16` o los comandos
`dgt v16` / `dgt asistencia`.

Tipos de `--tipo`: `accidente`, `obras`, `retencion`, `restriccion`, `obstaculo`,
`meteorologia`, `otro`.

Filtros temporales y de texto: `--desde 30m|2h|1d|ISO`, `--activas` y `--texto`. `--fuente`
acepta `dgt` (defecto), `sct`, `gv` o `todas`; cada incidencia lleva su `source_key`. Con
`--incluir-v16` se deduplican los registros normales y V16/GRU del mismo punto.

```json
{
  "incidents": [
    {
      "id": "30162952",
      "kind": "v16",
      "category": "v16",
      "cause": "vehicleObstruction",
      "detail": "vehicleStuck",
      "road": "AP-9",
      "km": 16.579,
      "province": "A Coruña",
      "municipality": "Betanzos",
      "direction": "westBound",
      "latitude": 43.27562,
      "longitude": -8.259966,
      "started_at": "2026-11-23T20:39:46+01:00",
      "status": "active",
      "is_active": true
    }
  ],
  "count": 1,
  "counts_by_category": {"v16": 1},
  "source": {"name": "Incidencias DGT (DATEX II 3.7)", "cached": false}
}
```

### Cámaras y paneles

Las cámaras devuelven `image_url` (JPG en `etraffic.dgt.es`). `--download DIR` guarda las imágenes
como `camara_<id>.jpg`; las existentes se saltan salvo con `--overwrite`. Los paneles se unen por
id con su ubicación y devuelven `messages[]` con `text`, `pictograms` y `last_set`.

### Radares, motos y Camino

- `dgt radares` distingue `cinemometro` (cabina fija) de `velocidad_media` (tramo CVM).
- `dgt limites` consulta los límites de velocidad publicados en TN-ITS (no DATEX).
- `dgt tramos-motos` devuelve los 97 tramos de riesgo para motoristas.
- `dgt camino` busca por etapa, cruce, carretera o provincia.

### Límites de velocidad

```bash
dgt limites --carretera A-1
dgt limites --carretera A-1 --sentido increasing --format table
dgt limites --carretera A-1 --incluir-eliminados
```

El NAP publica un fichero TN-ITS con acciones `Add`, `Modify` y `Remove`. Por defecto se excluyen
los `Remove`; usa `--incluir-eliminados` para verlos. Si la vía no está en el fichero, la respuesta lo
avisa en `note`. Las posiciones son metros desde el origen de la vía y el fichero no trae provincia ni coordenadas WGS84.

### Cargadores

El fichero de origen pesa unos 84 MB. La primera consulta lo descarga y construye un índice
normalizado; las siguientes son instantáneas. Se refresca cada 7 días.

```bash
dgt cargadores --cerca Vigo --potencia 50
dgt cargadores --cerca "41.65,-0.88" --radio 5 --conector CCS
dgt cargadores --provincia Pontevedra --operador Iberdrola --min-conectores 2
dgt cargadores --cerca Madrid --abierto-ahora --incluir-sin-horario
dgt cargadores --provincia Pontevedra --all
```

`--abierto-ahora` interpreta el horario textual del feed; si no se puede interpretar, el cargador
queda fuera salvo que pases `--incluir-sin-horario`. La respuesta incluye `matched` (coincidencias
antes de `--limit`) y `total` (tamaño del fichero completo).

### ZBE y `puedo-entrar`

`dgt zbe <ciudad>` lee el XML DATEX de la ciudad (46 publicadas). `puedo-entrar` cruza la etiqueta
del vehículo con las reglas publicadas. `dgt zbe --todas` compara las reglas de todas las ciudades
(la primera pasada descarga bastantes MB; usa `--limit` para probar).

```json
{
  "plate": "1234ABC",
  "vehicle": {"label": "B", "label_name": "B (amarilla)"},
  "city": "Madrid",
  "answer": "depende",
  "can_enter": null,
  "zones": [
    {
      "name": "Distrito Centro",
      "can_enter": false,
      "reason": "la etiqueta B está prohibida en la regla publicada",
      "allowed_labels": ["0", "ECO"],
      "banned_labels": ["C", "B", "none"],
      "inside": null
    }
  ],
  "unknown_conditions": false,
  "disclaimer": "Calculado con las reglas publicadas en DATEX..."
}
```

Reglas de respuesta:

- `answer: "si"` si todas las zonas aplicables permiten la etiqueta.
- `answer: "no"` si todas la prohíben.
- `answer: "depende"` si unas sí y otras no (habitual en Madrid o Barcelona sin coordenadas).
- `answer: "desconocido"` si DATEX no permite decidirlo.
- `--zona`, `--lat/--lon` y `--etiqueta` permiten afinar la respuesta sin consultar la matrícula.

**Aviso**: DATEX codifica la prohibición por etiqueta y horario, pero no los permisos de
residentes, las categorías de vehículo ni las excepciones municipales. La respuesta es
orientativa; la fuente oficial manda.

El NAP usa `negate` de forma inconsistente entre ayuntamientos. El CLI aplica una heurística
(negar «sin distintivo» se interpreta como prohibirlo; negar etiquetas limpias como una lista de
excepción) y marca esas reglas con `label_inference: "heuristic"` y un aviso en `warnings`.

Además hay **fichas curadas** para Madrid, Barcelona, Valencia, Bilbao y Sevilla Cartuja, con
`confidence`, `note`, `reviewed_at` y URL oficial. Zaragoza no publica ZBE en el NAP: el comando
lo dice en vez de inventar una regla. Los horarios `L`/`F` se evalúan con un calendario de
festivos nacionales, autonómicos y locales; cada zona expone `holiday_coverage` y
`confidence_reason`. Metodología completa: [`docs/zbe.md`](https://github.com/Jotis86/dgt_cli/blob/main/docs/zbe.md).

### Mapas GeoJSON

Cualquier consulta con coordenadas puede salir como `FeatureCollection`:

```bash
dgt cerca --lat 43.36 --lon -8.40 --radio 5 --format geojson > coruna.geojson
dgt viaje --ruta AP-9,A-52 --format geojson > ruta.geojson
dgt incidencias --carretera AP-9 --format geojson > ap9.geojson
dgt zbe madrid --geometry --format geojson > zbe-madrid.geojson
```

Se abre en geojson.io, QGIS o Mapbox. Las incidencias, cámaras, radares, paneles y cargadores son
puntos; las zonas ZBE son polígonos si usas `--geometry`.

### Viaje y vigilancia

```bash
dgt viaje --ruta AP-9,A-52,A-6
dgt watch --carretera AP-9 --tramo vigo --interval 300 --notify
```

`viaje` descarga cada feed una sola vez y agrupa por carretera: incidencias, obras, V16, grúas,
radares, cámaras y paneles. La herramienta MCP `dgt_viaje` devuelve un resumen corto, para no llenar
el contexto del asistente.

`watch` emite **NDJSON** (una línea JSON por evento) solo con lo nuevo o cambiado. Guarda el
estado en `~/.cache/dgt-cli/watch/`. `--notify` usa notificaciones de macOS; `--webhook` hace un
POST JSON. `--once` es para cron.

## Cache

- TTL: incidencias/paneles/V16 60 s; cámaras 10 min; radares/motos/camino/ZBE 24 h; etiqueta 24 h;
  cargadores 7 días.
- Los cuerpos grandes de las fuentes se guardan comprimidos con gzip; el XML de cargadores se
  conserva sin comprimir porque se parsea en streaming. El índice derivado de cargadores va aparte
  en gzip. `dgt cache clear --source cargadores` lo borra.
- Gzip automático: incidencias baja de 3,4 MB a ~114 KB.
- Escritura atómica y lock para que dos comandos no se pisen.
- `dgt cache info` y `dgt cache clear [--source]`.
- Si una fuente falla y hay copia reciente, se devuelve marcada con `"stale": true`.

## Códigos de salida

| Código | Tipo | Significado |
| --- | --- | --- |
| 0 | | Éxito |
| 1 | `internal` | Error inesperado |
| 2 | `usage` | Argumentos inválidos |
| 4 | `not_found` | Matrícula, ciudad o zona sin datos |
| 5 | `upstream_unavailable`, `blocked` | Timeout, 5xx, rate limit o bloqueo |
| 7 | `api_changed` | El formato de la fuente cambió |

`puedo-entrar` responde `"no"` con código 0: es una respuesta válida, no un fallo.

### Cerca de un punto

```bash
dgt cerca --lat 43.36 --lon -8.40 --radio 3
dgt cerca --cerca "41.65,-0.88" --radio 2 --tipo obras --sin-cargadores
```

Devuelve incidencias, cámaras, radares y cargadores con `distance_km`, ordenados por distancia.
`counts` son los totales dentro del radio; `returned` es lo que se muestra tras aplicar `--limit`.

## Agentes y MCP

El CLI está pensado para que un agente lo ejecute y lea JSON. La skill de
[`skills/dgt/SKILL.md`](https://github.com/Jotis86/dgt_cli/blob/main/skills/dgt/SKILL.md) explica comandos, límites y recetas.

Instalación para Claude Code:

```bash
mkdir -p ~/.claude/skills/dgt
curl -fsSL https://raw.githubusercontent.com/Jotis86/dgt_cli/main/skills/dgt/SKILL.md \
  -o ~/.claude/skills/dgt/SKILL.md
```

MCP (stdio):

```bash
uv tool install 'dgt-cli[mcp]'
dgt mcp
```

Detalles y configuración de clientes: [`docs/mcp.md`](https://github.com/Jotis86/dgt_cli/blob/main/docs/mcp.md).

Herramientas: `dgt_etiqueta`, `dgt_incidencias`, `dgt_v16`, `dgt_asistencia`, `dgt_camaras`,
`dgt_paneles`, `dgt_radares`, `dgt_tramos_motos`, `dgt_camino`, `dgt_zbe`, `dgt_puedo_entrar`,
`dgt_cargadores`, `dgt_limites`, `dgt_cerca`, `dgt_viaje`. Todas son de solo lectura.

Ejemplo para Claude Desktop:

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

## Limitaciones

- **V16 y grúas**: se leen del feed público de incidencias (`V16_`, `GRU_`). La publicación oficial
  de DGT 3.0 exige certificados; este CLI no publica nada.
- **Eventos deportivos/conos**: el caso de uso 10 solo ofrece MQTT con certificados. No está
  implementado.
- **Parkings municipales**: la API de DGT 3.0 (`cmobility30.es`) no respondió en las pruebas. No
  se incluye.
- **ZBE**: reglas parciales y `negate` inconsistente entre ayuntamientos; ver aviso arriba.
- **Cataluña y País Vasco**: publican sus incidencias aparte. `dgt incidencias` usa el feed de la DGT
  por defecto; añade `--fuente todas` para incluirlas. `dgt viaje` solo consulta el de la DGT.
- **Fichero masivo de etiquetas**: la sede lo ofrece a través de un portal JSF sin URL estable;
  el lote se resuelve con consultas individuales y pacing.

## Desarrollo

```bash
./scripts/sync.sh
./scripts/check.sh
uv run --no-sync pytest
DGT_LIVE=1 uv run --no-sync pytest -m live
# con DGT_LIVE_PLATE=<matrícula> comprueba también un vehículo con distintivo
```

Tests offline con fixtures recortados; `mypy` sobre `src/dgt` y cobertura mínima del 85 %. Los
live solo comprueban que las fuentes responden y que el esquema mínimo sigue ahí; nunca comparan
contenido variable.

## Datos y atribución

- Dirección General de Tráfico (DGT) y Punto de Acceso Nacional de Tráfico y Movilidad (NAP).
- Sede Electrónica de la DGT para la etiqueta ambiental.
- Los conjuntos del NAP se publican con licencia CC-BY; consulta la ficha de cada conjunto.
- Este proyecto no redistribuye datos: consulta las fuentes en cada ejecución.
