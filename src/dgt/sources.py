"""Catálogo de fuentes públicas de la DGT."""

from __future__ import annotations

from dataclasses import dataclass

from . import config

NAP = config.NAP_BASE_URL


@dataclass(frozen=True)
class Source:
    key: str
    name: str
    url: str
    ttl: int
    kind: str = "xml"
    description: str = ""


SOURCES: dict[str, Source] = {
    "incidencias": Source(
        "incidencias",
        "Incidencias DGT (DATEX II 3.7)",
        config.nap("/datex2/v3/dgt/SituationPublication/datex2_v37.xml"),
        config.TTL_LIVE,
        "xml",
        "Accidentes, obras, cortes, retenciones, meteorología, V16 y grúas",
    ),
    "camaras": Source(
        "camaras",
        "Cámaras DGT (DATEX II 3.7)",
        config.nap("/datex2/v3/dgt/DevicePublication/camaras_datex2_v37.xml"),
        config.TTL_NEAR_LIVE,
        "xml",
        "Ubicación y URL de la imagen actual",
    ),
    "paneles_localizaciones": Source(
        "paneles_localizaciones",
        "Paneles DGT - localizaciones (DATEX II 3.7)",
        config.nap("/datex2/v3/dgt/DevicePublication/vms_datex2_v37.xml"),
        config.TTL_STATIC,
        "xml",
        "Ubicación de los paneles de mensaje variable",
    ),
    "paneles_tiempo_real": Source(
        "paneles_tiempo_real",
        "Paneles DGT - tiempo real (DATEX II 3.7)",
        config.nap("/datex2/v3/dgt/VmsPublication/datex2_v37.xml"),
        config.TTL_LIVE,
        "xml",
        "Texto y pictogramas que muestran ahora los paneles",
    ),
    "radares": Source(
        "radares",
        "Radares fijos DGT (DATEX 1.0)",
        config.nap("/datex2/dgt/PredefinedLocationsPublication/radares/content.xml"),
        config.TTL_STATIC,
        "xml",
        "Cabinas de cinemómetro y tramos de velocidad media",
    ),
    "tramos_motos": Source(
        "tramos_motos",
        "Tramos de elevado riesgo para motocicletas",
        config.nap(
            "/datex2/dgt/PredefinedLocationsPublication/tramosriesgomotos/content.xml"
        ),
        config.TTL_STATIC,
        "xml",
        "97 tramos de la red DGT",
    ),
    "camino": Source(
        "camino",
        "Camino de Santiago - puntos de intersección de riesgo",
        config.nap(
            "/datex2/dgt/PredefinedLocationsPublication/caminoSantiago/"
            "puntosInterseccionRiesgo/content.xml"
        ),
        config.TTL_STATIC,
        "xml",
        "Cruces peligrosos del Camino de Santiago",
    ),
    "limites": Source(
        "limites",
        "Límites de velocidad (TN-ITS)",
        config.nap("/tnits/limitesVelocidad.xml"),
        config.TTL_STATIC,
        "xml",
        "Velocidad máxima publicada por tramo y sentido",
    ),
    "cargadores": Source(
        "cargadores",
        "Puntos de recarga para vehículos eléctricos",
        config.nap(
            "/datex2/v3/miterd/EnergyInfrastructureTablePublication/electrolineras.xml"
        ),
        config.TTL_CHARGERS,
        "xml",
        "Sitios y conectores de recarga",
    ),
    "zbe_index": Source(
        "zbe_index",
        "ZBE - índice de ciudades",
        config.nap("/datex2/v3/dgt/zbe/ControledZonePublication/"),
        config.TTL_STATIC,
        "html",
        "Listado de ficheros por ciudad",
    ),
    "etiqueta": Source(
        "etiqueta",
        "Etiqueta ambiental - Sede Electrónica DGT",
        config.etiqueta_url(),
        config.TTL_PLATE,
        "html",
        "Consulta por matrícula sin Cl@ve",
    ),
    "sct": Source(
        "sct",
        "Incidencias Servei Català de Trànsit",
        config.nap("/datex2/sct/SituationPublication/all/content.xml"),
        config.TTL_LIVE,
        "xml",
        "Cataluña",
    ),
    "gv": Source(
        "gv",
        "Incidencias Dirección de Tráfico del Gobierno Vasco",
        config.nap("/datex2/dt-gv/SituationPublication/all/content.xml"),
        config.TTL_LIVE,
        "xml",
        "País Vasco",
    ),
}


def source(key: str) -> Source:
    return SOURCES[key]


def zbe_city_url(slug: str) -> str:
    return config.nap(f"/datex2/v3/dgt/zbe/ControledZonePublication/{slug}.xml")


def describe() -> list[dict[str, object]]:
    return [
        {
            "key": item.key,
            "name": item.name,
            "url": item.url,
            "format": item.kind,
            "ttl_seconds": item.ttl,
            "description": item.description,
        }
        for item in SOURCES.values()
    ]
