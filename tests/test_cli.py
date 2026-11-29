from __future__ import annotations

import json

import httpx
import pytest
from typer.testing import CliRunner

from dgt import http
from dgt.cli import app

from .support import fixture, static_handler

INCIDENCIAS = "https://nap.dgt.es/datex2/v3/dgt/SituationPublication/datex2_v37.xml"
CAMARAS = "https://nap.dgt.es/datex2/v3/dgt/DevicePublication/camaras_datex2_v37.xml"
VMS_LOC = "https://nap.dgt.es/datex2/v3/dgt/DevicePublication/vms_datex2_v37.xml"
VMS_CUR = "https://nap.dgt.es/datex2/v3/dgt/VmsPublication/datex2_v37.xml"
RADARES = "https://nap.dgt.es/datex2/dgt/PredefinedLocationsPublication/radares/content.xml"
CARGADORES = "https://nap.dgt.es/datex2/v3/miterd/EnergyInfrastructureTablePublication/electrolineras.xml"
ZBE_INDEX = "https://nap.dgt.es/datex2/v3/dgt/zbe/ControledZonePublication/"
ZBE_MADRID = ZBE_INDEX + "Madrid.xml"
ZBE_BARCELONA = ZBE_INDEX + "Barcelona.xml"
SCT = "https://nap.dgt.es/datex2/sct/SituationPublication/all/content.xml"
GV = "https://nap.dgt.es/datex2/dt-gv/SituationPublication/all/content.xml"
MOTOS = "https://nap.dgt.es/datex2/dgt/PredefinedLocationsPublication/tramosriesgomotos/content.xml"
LIMITES = "https://nap.dgt.es/tnits/limitesVelocidad.xml"
CAMINO = "https://nap.dgt.es/datex2/dgt/PredefinedLocationsPublication/caminoSantiago/puntosInterseccionRiesgo/content.xml"

runner = CliRunner()


def handler(request: httpx.Request) -> httpx.Response:
    url = str(request.url)
    if "etraffic.dgt.es" in url:
        return httpx.Response(200, content=b"\xff\xd8jpeg", headers={"content-type": "image/jpeg"})
    if "distintivo-ambiental" in url:
        plate = request.url.params.get("matricula", "")
        if plate == "B1234AB":
            body = fixture("etiqueta_b.html")
        elif plate == "M9999ZZ":
            body = fixture("etiqueta_notfound.html")
        else:
            body = fixture("etiqueta_none.html")
        return httpx.Response(200, text=body, headers={"content-type": "text/html"})
    mapping = {
        ZBE_MADRID: fixture("zbe_madrid.xml"),
        ZBE_BARCELONA: fixture("zbe_barcelona.xml"),
        ZBE_INDEX: fixture("zbe_index.html"),
        INCIDENCIAS: fixture("incidencias.xml"),
        CAMARAS: fixture("camaras.xml"),
        VMS_LOC: fixture("vms_locations.xml"),
        VMS_CUR: fixture("vms_current.xml"),
        RADARES: fixture("radares.xml"),
        CARGADORES: fixture("cargadores.xml"),
        SCT: fixture("incidencias.xml"),
        GV: fixture("incidencias.xml"),
        MOTOS: fixture("motos.xml"),
        CAMINO: fixture("camino.xml"),
        LIMITES: fixture("limites.xml"),
    }
    return static_handler(mapping)(request)


@pytest.fixture(autouse=True)
def mock_network():
    http.set_default_transport(httpx.MockTransport(handler))
    yield
    http.set_default_transport(None)


def invoke(tmp_path, *args):
    return runner.invoke(app, ["--cache-dir", str(tmp_path), *args])


def test_version():
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert result.stdout.strip()


def test_etiqueta_json(tmp_path):
    result = invoke(tmp_path, "etiqueta", "b1234ab")
    assert result.exit_code == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["label"] == "B"
    assert payload["source"]["cached"] is False


def test_etiqueta_not_found_exit_4(tmp_path):
    result = invoke(tmp_path, "etiqueta", "M9999ZZ")
    assert result.exit_code == 4
    assert json.loads(result.stderr)["error"]["type"] == "not_found"


def test_etiqueta_batch(tmp_path):
    path = tmp_path / "plates.csv"
    path.write_text("matricula\nB1234AB\nN1111AA\n", encoding="utf-8")
    result = invoke(tmp_path, "etiqueta", "--file", str(path))
    assert result.exit_code == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["count"] == 2
    assert payload["found_count"] == 2


def test_incidencias_excludes_v16_by_default(tmp_path):
    result = invoke(tmp_path, "incidencias", "--carretera", "AP-9")
    assert result.exit_code == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["count"] == 1
    assert payload["incidents"][0]["id"] == "acc1"


def test_incidencias_with_v16(tmp_path):
    result = invoke(tmp_path, "incidencias", "--carretera", "AP-9", "--incluir-v16")
    assert json.loads(result.stdout)["count"] == 2


def test_v16_and_asistencia(tmp_path):
    v16 = invoke(tmp_path, "v16", "--provincia", "a coruña")
    assert json.loads(v16.stdout)["count"] == 1
    grua = invoke(tmp_path, "asistencia", "--provincia", "pontevedra")
    assert json.loads(grua.stdout)["count"] == 1


def test_camaras_and_paneles(tmp_path):
    cameras = invoke(tmp_path, "camaras", "--carretera", "A-52")
    assert json.loads(cameras.stdout)["count"] == 1
    panels = invoke(tmp_path, "paneles", "--carretera", "AP-9")
    payload = json.loads(panels.stdout)
    assert payload["count"] == 1
    assert "PLZ. OURENSE" in payload["panels"][0]["messages"][0]["text"]


def test_radares(tmp_path):
    result = invoke(tmp_path, "radares", "--carretera", "AP-9")
    payload = json.loads(result.stdout)
    assert payload["count"] == 1
    assert payload["radars"][0]["kind"] == "cinemometro"


def test_zbe_list_and_city(tmp_path):
    listing = invoke(tmp_path, "zbe", "--list")
    assert json.loads(listing.stdout)["count"] == 4
    city = invoke(tmp_path, "zbe", "madrid")
    assert json.loads(city.stdout)["count"] == 2


def test_puedo_entrar(tmp_path):
    result = invoke(
        tmp_path,
        "puedo-entrar",
        "--etiqueta",
        "B",
        "--ciudad",
        "madrid",
        "--at",
        "2026-11-30T10:00:00",
    )
    assert result.exit_code == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["answer"] == "depende"


def test_viaje(tmp_path):
    result = invoke(tmp_path, "viaje", "--ruta", "AP-9,A-52")
    assert result.exit_code == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["summary"]["incidents"] == 2
    assert payload["roads"]["AP-9"]["cameras"]


def test_cargadores(tmp_path):
    result = invoke(tmp_path, "cargadores", "--cerca", "Vigo", "--potencia", "50")
    assert result.exit_code == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["count"] == 1
    assert payload["matched"] == 1
    assert payload["chargers"][0]["max_power_kw"] == 350.0


def test_watch_once(tmp_path):
    result = invoke(
        tmp_path,
        "watch",
        "--carretera",
        "AP-9",
        "--once",
        "--state-dir",
        str(tmp_path / "watch"),
    )
    assert result.exit_code == 0, result.stderr
    lines = [line for line in result.stdout.splitlines() if line.strip()]
    assert len(lines) == 2
    assert all(json.loads(line)["event"] == "new" for line in lines)


def test_cache_info_and_clear(tmp_path):
    invoke(tmp_path, "zbe", "--list")
    info = invoke(tmp_path, "cache", "info")
    assert json.loads(info.stdout)["count"] >= 1
    cleared = invoke(tmp_path, "cache", "clear")
    assert json.loads(cleared.stdout)["removed"] >= 1


def test_sources_listing(tmp_path):
    result = invoke(tmp_path, "sources")
    payload = json.loads(result.stdout)
    assert payload["count"] >= 10
    assert any(source["key"] == "etiqueta" for source in payload["sources"])


def test_fuente_todas(tmp_path):
    result = invoke(
        tmp_path, "incidencias", "--fuente", "todas", "--tipo", "obras", "--limit", "10"
    )
    payload = json.loads(result.stdout)
    assert payload["count"] == 3
    assert len(payload["sources"]) == 3
    assert {item["source_key"] for item in payload["incidents"]} == {"dgt", "sct", "gv"}


def test_doctor_table(tmp_path):
    result = invoke(tmp_path, "doctor", "--format", "table")
    assert result.exit_code == 0, result.stderr
    assert "comprobaciones" in result.stdout


def test_cerca(tmp_path):
    result = invoke(
        tmp_path,
        "cerca",
        "--lat",
        "42.5",
        "--lon",
        "-8.5",
        "--radio",
        "3",
        "--sin-cargadores",
        "--format",
        "table",
    )
    assert result.exit_code == 0, result.stderr
    assert "Radio 3.0 km" in result.stdout


def test_zbe_todas(tmp_path):
    result = invoke(tmp_path, "zbe", "--todas", "--limit", "2", "--format", "table")
    assert result.exit_code == 0, result.stderr
    assert "reglas ZBE" in result.stdout


def test_camaras_download(tmp_path):
    directory = tmp_path / "cams"
    result = invoke(
        tmp_path, "camaras", "--carretera", "A-52", "--limit", "1", "--download", str(directory)
    )
    payload = json.loads(result.stdout)
    assert payload["count"] == 1
    assert (directory / "camara_102.jpg").is_file()

    again = invoke(
        tmp_path, "camaras", "--carretera", "A-52", "--limit", "1", "--download", str(directory)
    )
    assert json.loads(again.stdout)["skipped"]


def test_cargadores_extra_filters(tmp_path):
    result = invoke(tmp_path, "cargadores", "--operador", "ALGUPIBE")
    assert json.loads(result.stdout)["count"] == 1
    result = invoke(tmp_path, "cargadores", "--min-conectores", "1")
    assert json.loads(result.stdout)["count"] == 2


def test_table_fields(tmp_path):
    result = invoke(
        tmp_path,
        "incidencias",
        "--carretera",
        "AP-9",
        "--format",
        "table",
        "--fields",
        "vía,km",
    )
    assert result.exit_code == 0, result.stderr
    assert "provincia" not in result.stdout
    assert "AP-9" in result.stdout


def test_etiqueta_out_and_csv(tmp_path):
    out = tmp_path / "out.csv"
    result = invoke(
        tmp_path,
        "etiqueta",
        "B1234AB",
        "--format",
        "csv",
        "--out",
        str(out),
    )
    assert result.exit_code == 0
    assert "B1234AB" in out.read_text()


def test_tramos_motos_and_camino(tmp_path):
    motos = invoke(tmp_path, "tramos-motos", "--provincia", "pontevedra")
    assert json.loads(motos.stdout)["count"] == 1
    camino = invoke(tmp_path, "camino", "--tramo", "sarria")
    assert json.loads(camino.stdout)["count"] == 1


def test_zbe_geometry(tmp_path):
    result = invoke(tmp_path, "zbe", "madrid", "--zona", "Centro", "--geometry")
    payload = json.loads(result.stdout)
    assert payload["zones"][0]["polygons"]


def test_zbe_requires_city(tmp_path):
    result = invoke(tmp_path, "zbe")
    assert result.exit_code == 2
    assert json.loads(result.stderr)["error"]["type"] == "usage"


def test_puedo_entrar_errors(tmp_path):
    result = invoke(tmp_path, "puedo-entrar")
    assert result.exit_code == 2
    result = invoke(tmp_path, "puedo-entrar", "--etiqueta", "B", "--ciudad", "madrid", "--lat", "40")
    assert result.exit_code == 2
    result = invoke(tmp_path, "puedo-entrar", "--ciudad", "madrid")
    assert result.exit_code == 2
    result = invoke(tmp_path, "puedo-entrar", "--etiqueta", "Z", "--ciudad", "madrid")
    assert result.exit_code == 2


def test_sources_check(tmp_path, monkeypatch):
    from dgt import sources as cli_sources

    monkeypatch.setattr(
        cli_sources,
        "describe",
        lambda: [
            {
                "key": "incidencias",
                "name": "Incidencias",
                "url": INCIDENCIAS,
                "ttl_seconds": 60,
                "format": "xml",
            },
            {
                "key": "roto",
                "name": "Roto",
                "url": "https://example.test/roto",
                "ttl_seconds": 60,
                "format": "xml",
            },
        ],
    )
    result = invoke(tmp_path, "sources", "--check")
    payload = json.loads(result.stdout)
    assert payload["ok"] is False
    assert payload["sources"][0]["ok"] is True
    assert payload["sources"][1]["ok"] is False


def test_camaras_download_error(tmp_path, monkeypatch):
    from dgt import http

    def failing(request):
        if "etraffic" in str(request.url):
            return httpx.Response(500, text="no", request=request)
        return handler(request)

    http.set_default_transport(httpx.MockTransport(failing))
    result = invoke(
        tmp_path, "camaras", "--carretera", "A-52", "--limit", "1", "--download", str(tmp_path / "c")
    )
    payload = json.loads(result.stdout)
    assert payload["errors"]


def test_mcp_without_sdk(tmp_path):
    import importlib.util

    if importlib.util.find_spec("mcp") is not None:
        return
    result = invoke(tmp_path, "mcp")
    assert result.exit_code == 2
    assert "MCP" in result.stderr


def test_doctor_audit(tmp_path):
    result = invoke(tmp_path, "doctor", "--audit")
    assert result.exit_code == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["audit"]["count"] >= 6
    assert payload["audit"]["ok"] is True


def test_table_page_option(tmp_path):
    result = invoke(
        tmp_path, "--page", "2", "--format", "table", "incidencias", "--limit", "2"
    )
    # Con --limit 2 no hay segunda página; el renderizador la fija a la 1.
    assert result.exit_code == 0, result.stderr
    assert "incidencias" in result.stdout


def test_cargadores_progress_wiring(tmp_path, monkeypatch):
    from dgt.providers import cargadores as provider

    def fake(fetcher, progress=None):
        if progress is not None:
            progress(1024 * 1024)
        return provider.parse_from_bytes(fixture("cargadores.xml").encode()), {"name": "fake"}

    monkeypatch.setattr(provider, "fetch", fake)
    result = invoke(tmp_path, "cargadores", "--cerca", "Vigo", "--limit", "1")
    assert result.exit_code == 0, result.stderr
    assert "cargadores:" in result.stderr


def test_limites(tmp_path):
    result = invoke(tmp_path, "limites", "--carretera", "A-1")
    payload = json.loads(result.stdout)
    assert payload["count"] == 2
    assert payload["road"] == "A-1"
    result = invoke(tmp_path, "limites", "--carretera", "A-1", "--incluir-eliminados")
    assert json.loads(result.stdout)["count"] == 3


def test_geojson_format(tmp_path):
    result = invoke(
        tmp_path, "cerca", "--lat", "42.5", "--lon", "-8.5", "--radio", "5",
        "--sin-cargadores", "--format", "geojson",
    )
    assert result.exit_code == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["type"] == "FeatureCollection"
    assert "features" in payload
