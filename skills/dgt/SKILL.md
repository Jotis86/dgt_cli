---
name: dgt
description: Responde preguntas sobre la DGT y el tráfico en España con el CLI `dgt`: etiqueta ambiental de una matrícula, incidencias, V16, grúas, cámaras, paneles, radares, ZBE y puntos de recarga. Úsala cuando pregunten por el estado de una carretera, si un coche puede entrar en una ZBE, qué etiqueta tiene una matrícula o dónde recargar.
when_to_use: El usuario menciona la DGT, tráfico, una carretera (AP-9, A-52, A-6…), una incidencia, un corte, una cámara, un panel, un radar, la etiqueta ambiental, la ZBE de una ciudad, o si su coche puede entrar en una zona restringida.
---

# dgt

`dgt` es un CLI de solo lectura para datos públicos de la DGT y del NAP. Todo lo que devuelve es
JSON en stdout. No hay login, ni Cl@ve, ni tokens. Los errores van a stderr como JSON y con un
código de salida estable.

## Reglas

1. **No inventes datos.** Si un comando falla, enseña el error y su código; no rellenes huecos.
2. **ZBE es orientativo.** `puedo-entrar` se basa en las reglas DATEX publicadas; no incluye
   permisos de residentes, categorías de vehículo ni excepciones municipales. Dilo siempre que la
   respuesta sea `depende` o `desconocido`.
3. **No prometas tiempo real absoluto.** Los feeds se cachean: incidencias 60 s, cámaras 10 min,
   datos fijos 24 h. Mira `source.cached` y `source.stale`.
4. **No ejecutes `dgt watch` sin `--once`** en una conversación: se queda en bucle. Para una
   consulta puntual usa `dgt incidencias`.
5. **No descargues imágenes de cámaras** salvo que el usuario lo pida; devuelve la URL.
6. **No uses `--refresh` por defecto.** Solo si el usuario pide datos frescos o sospecha que la
   cache está vieja.

## Comandos

| Comando | Devuelve |
| --- | --- |
| `dgt etiqueta <matrícula>` | `plate`, `found`, `label` (`0`/`ECO`/`C`/`B`/`null`), `label_name`, `message` |
| `dgt etiqueta --file flota.csv` | `results[]`, `count`, `found_count`, `error_count`, `invalid[]` |
| `dgt incidencias --provincia <p> --carretera <v> --tipo <t>` | `incidents[]`, `counts_by_category` |
| `dgt incidencias --fuente todas --desde 2h --texto <texto>` | DGT + SCT + GV, filtros temporales y de texto |
| `dgt v16 --provincia <p>` | `vehicles[]` con la baliza V16 |
| `dgt asistencia --provincia <p>` | `vehicles[]` de grúas |
| `dgt camaras --carretera <v>` | `cameras[]` con `image_url` |
| `dgt camaras --carretera <v> --download <dir>` | Guarda las imágenes |
| `dgt paneles --carretera <v>` | `panels[]` con `messages[].text` y pictogramas |
| `dgt radares --carretera <v> --tipo cinemometro\|velocidad-media` | `radars[]` |
| `dgt limites --carretera <v>` | `segments[]` con límite km/h y sentido |
| `dgt tramos-motos --provincia <p>` | `sections[]` |
| `dgt camino --tramo <texto>` | `crossings[]` |
| `dgt cargadores --cerca <lugar\|lat,lon> --potencia <kW> --conector <tipo> --abierto-ahora` | `chargers[]` |
| `dgt zbe --list` | `cities[]` |
| `dgt zbe <ciudad>` | `zones[]` con reglas y `url` oficial |
| `dgt zbe --todas` | Compara las reglas de todas las ciudades |
| `dgt puedo-entrar <matrícula> --ciudad <ciudad>` | `answer` (`si`/`no`/`depende`/`desconocido`), `zones[]`, `disclaimer` |
| `dgt cerca --lat 40.41 --lon -3.70 --radio 2` | incidencias, cámaras, radares y cargadores alrededor de un punto |
| `dgt viaje --ruta AP-9,A-52` | `summary` y `roads{}` con incidencias, obras, V16, grúas, radares, cámaras y paneles |
| `dgt doctor` | comprueba instalación, cache y fuentes |
| `dgt doctor --audit` | audita campos nulos en las fuentes reales |
| `dgt sources --check` | estado de las fuentes |
| `dgt cache info` / `dgt cache clear` | cache local |
| `dgt mcp` | servidor MCP por stdio para agentes |

Tipos de incidencia: `accidente`, `obras`, `retencion`, `restriccion`, `obstaculo`,
`meteorologia`, `otro`.

`--etiqueta 0|ECO|C|B|sin` permite usar `puedo-entrar` sin matrícula. `--zona` y `--lat/--lon`
afinan la ZBE. `--format table`, `--fields` y `--page` son para leer a mano; `--format geojson` genera un mapa. Por defecto usa JSON.
La respuesta incluye `confidence` (`alta`/`media`/`baja`) y `confidence_reason`; si es `baja`,
no la presentes como una certeza.

## Códigos de salida

| Código | Significado |
| --- | --- |
| 0 | Éxito (también `puedo-entrar` con respuesta `no`) |
| 2 | Argumentos inválidos |
| 4 | Matrícula, ciudad o zona sin datos |
| 5 | Fuente no disponible, timeout o bloqueo |
| 7 | La fuente cambió de formato |

## Recetas

¿Hay algo en la AP-9 ahora?

```bash
dgt incidencias --carretera AP-9
```

Mi coche es diésel de 2008 y voy a Madrid: ¿puedo entrar?

```bash
dgt etiqueta 1234ABC
dgt puedo-entrar 1234ABC --ciudad madrid
```

Si no tiene etiqueta, la respuesta será `no` en las zonas que la exigen. Si es `B` o `C`, en
Madrid suele ser `depende`: prohibida en Distrito Centro, permitida en el resto. Explica la zona.

¿Qué me encuentro de Vigo a Madrid por la A-52?

```bash
dgt viaje --ruta AP-9,A-52
```

¿Dónde cargo cerca de Vigo a 50 kW o más?

```bash
dgt cargadores --cerca Vigo --potencia 50 --abierto-ahora
```

¿Qué hay alrededor de este punto?

```bash
dgt cerca --lat 43.36 --lon -8.40 --radio 3
```

¿Qué dice el panel de la AP-9?

```bash
dgt paneles --carretera AP-9
```

Responde en el idioma del usuario, con la vía, el km y la provincia. Si la respuesta es
`depende`, no la simplifiques a un sí o un no: di en qué zona sí y en cuál no.
