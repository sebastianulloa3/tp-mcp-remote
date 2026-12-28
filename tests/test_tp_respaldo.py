import asyncio
import base64
import gzip
import json
import os
from unittest.mock import patch

import httpx
import pytest

from tp_respaldo import register_respaldo_tool, ruta_valida

SES = "/fitness/v6/athletes/7/workouts/2020-01-01/2026-12-31"
FORMA = "/fitness/v1/athletes/7/reporting/performancedata/2020-01-01/2026-12-31"


def correr(rutas, handler, secreto="abc", **kw):
    tools = {}

    class MCP:
        def tool(self):
            return lambda fn: tools.setdefault(fn.__name__, fn)

    async def auth():
        return {"Authorization": "Bearer x"}

    register_respaldo_tool(MCP(), auth, lambda: httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    with patch.dict(os.environ, {"MCP_SECRET": secreto}):
        return asyncio.run(tools["tp_respaldo"](rutas, **kw))


def abrir(r):
    return json.loads(gzip.decompress(base64.b64decode(r["datos_gz_b64"])))


def test_devuelve_todo_crudo_y_una_ruta_mala_no_frena_las_demas():
    vistos = []

    def h(req):
        vistos.append((req.method, req.url.host, req.url.path))
        if "metrics" in req.url.path:
            return httpx.Response(500)
        if "rawfiledata" in req.url.path:
            return httpx.Response(200, content=b"\x00FIT\xff")
        return httpx.Response(200, json=[{"coachComments": "Muy bien ñ", "structure": {"a": 1}}])

    met, fit = "/metrics/v3/athletes/7/consolidatedtimedmetrics/2020-01-01/2026-12-31", "/fitness/v6/athletes/7/workouts/1/rawfiledata/2"
    r = correr([SES, met, fit, FORMA, "rx:/libraryContent/workoutLibrary/3"], h, relleno=10)
    d = abrir(r)
    assert d[SES] == [{"coachComments": "Muy bien ñ", "structure": {"a": 1}}]
    assert base64.b64decode(d[fit]["base64"]) == b"\x00FIT\xff"
    assert r["estado"][met] == 500 and met not in d
    assert len(r["relleno"]) == 10
    # Solo GET, salvo la consulta de la curva de forma.
    assert {p for m, _, p in vistos if m != "GET"} == {FORMA}
    assert ("GET", "api.peakswaresb.com", "/rx/activity/v1/libraryContent/workoutLibrary/3") in vistos


@pytest.mark.parametrize("ruta", [
    "/users/v3/token", "/users/v3/user", "https://otro.com/fitness/v1/x", "/fitness/v1/../../users/v3/token",
    "/fitness/v1/%2e%2e/users", "/fitness/v1//x", "/fitness/v1/x@otro.com", "/fitness/v1/x\n", "rx:otro.com/x", "/plans/v1/token",
])
def test_rutas_fuera_de_la_lista_se_rechazan(ruta):
    assert not ruta_valida(ruta)
    with pytest.raises(ValueError):
        correr([ruta], lambda req: pytest.fail("no debe salir a la red"))


def test_sin_clave_no_responde():
    with pytest.raises(PermissionError):
        correr([SES], lambda req: pytest.fail("no debe salir a la red"), secreto="")


def test_originales_por_tramos_hasta_el_tope():
    vistos = []

    def h(req):
        vistos.append(req.method)
        p = req.url.path
        if p.endswith("/details"):
            wid = int(p.split("/")[-2])
            return httpx.Response(200, json={"workoutDeviceFileInfos": None if wid == 3 else [{"fileId": wid * 10, "fileName": f"{wid}.fit.gz"}]})
        if "rawfiledata" in p:
            return httpx.Response(500) if p.endswith("/20") else httpx.Response(200, content=b"\x1f" * 200_000)
        return httpx.Response(200, json=[{"workoutId": i, "workoutDay": f"2026-01-{i:02d}T00:00:00", "totalTime": 0 if i == 12 else 1} for i in range(1, 13)])

    uno = "orig:/7/2026-01-01/2026-12-31/0?mb=1"
    d = abrir(correr([uno], h))[uno]
    assert d["total"] == 11 and d["siguiente"] == 8 and len(d["sesiones"]) == 8
    s = {x["workoutId"]: x for x in d["sesiones"]}
    assert base64.b64decode(s[1]["archivos"][0]["base64"]) == b"\x1f" * 200_000
    assert s[2]["archivos"][0] == {"fileId": 20, "nombre": "2.fit.gz", "estado": 500}
    assert s[3]["archivos"] == [] and s[3]["estado"] == 200
    dos = "orig:/7/2026-01-01/2026-12-31/8?mb=1"
    d = abrir(correr([dos], h))[dos]
    assert d["siguiente"] is None and [x["workoutId"] for x in d["sesiones"]] == [9, 10, 11]
    assert set(vistos) == {"GET"}


def test_originales_se_detiene_si_trainingpeaks_frena():
    def h(req):
        if req.url.path.endswith("/details"):
            return httpx.Response(429)
        return httpx.Response(200, json=[{"workoutId": 1, "workoutDay": "2026-01-01T00:00:00", "totalTime": 1}])

    a, b = "orig:/7/2026-01-01/2026-12-31/0", "orig:/8/2026-01-01/2026-12-31/0"
    r = correr([a, b], h)
    assert r["estado"] == {a: 429, b: 200}
    assert [(d["siguiente"], d["sesiones"]) for d in abrir(r).values()] == [(0, []), (0, [])]


@pytest.mark.parametrize("ruta", ["orig:/7/2026-01-01/2026-12-31", "orig:/../users/2026-01-01/2026-12-31/0", "orig:/7/2026-01-01/2026-12-31/0?mb=100"])
def test_originales_mal_escritos_se_rechazan(ruta):
    assert not ruta_valida(ruta)
