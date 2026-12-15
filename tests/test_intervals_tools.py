"""Pruebas del conector Intervals ampliado con un Intervals simulado (sin red)."""
import asyncio
import json
import os
from datetime import date
from unittest.mock import patch

import httpx
import pytest

import intervals_tools as it
import wolfpack_blocks as wb

TODAY = date(2026, 12, 2)
ATH = "i777"
ENV_ON = {"MCP_SECRET": "s", "INTERVALS_WRITE_ENABLED": "1", "INTERVALS_API_KEY": "k",
          "INTERVALS_WRITE_ATHLETES": "i777"}


class FakeMCP:
    def tool(self):
        return lambda fn: fn


class FakeIntervals:
    """Simula los endpoints usados; guarda el calendario en memoria."""

    def __init__(self, name="Atleta Prueba Uno", events=None):
        self.name = name
        self.events = list(events or [])
        self.calls = []
        self.next_id = 1000

    def handler(self, req: httpx.Request) -> httpx.Response:
        path, m = req.url.path.replace("/api/v1", ""), req.method
        self.calls.append((m, path, dict(req.url.params)))
        if m == "GET" and path == f"/athlete/{ATH}":
            return httpx.Response(200, json={"id": ATH, "name": self.name, "email": "x@y.z",
                                             "sportSettings": [{"types": ["Run"], "lthr": 170}]})
        if m == "GET" and path == f"/athlete/{ATH}/events":
            o, n = req.url.params["oldest"], req.url.params["newest"]
            return httpx.Response(200, json=[e for e in self.events if o <= e["start_date_local"][:10] <= n])
        if m == "GET" and path.startswith(f"/athlete/{ATH}/events/"):
            eid = int(path.rsplit("/", 1)[1])
            return httpx.Response(200, json=next(e for e in self.events if e["id"] == eid))
        if m == "POST" and path == f"/athlete/{ATH}/events/bulk":
            assert req.url.params.get("upsert") == "true"
            out = []
            for e in json.loads(req.content):
                cur = next((x for x in self.events if x.get("external_id") == e["external_id"]), None)
                steps = [] if e["type"] == "WeightTraining" else [{"duration": 60}]
                if cur:
                    cur.update(e)
                else:
                    self.next_id += 1
                    cur = {**e, "id": self.next_id, "workout_doc": {"steps": steps}}
                    self.events.append(cur)
                out.append(cur)
            return httpx.Response(200, json=out)
        if m == "PUT" and path == f"/athlete/{ATH}/events/bulk-delete":
            ids = {x["id"] for x in json.loads(req.content)}
            self.events = [e for e in self.events if e["id"] not in ids]
            return httpx.Response(200, json={"eventsDeleted": len(ids)})
        if m == "GET" and path == f"/athlete/{ATH}/activities":
            return httpx.Response(200, json=[])
        return httpx.Response(404)

    def factory(self):
        return httpx.AsyncClient(base_url=it.BASE, transport=httpx.MockTransport(self.handler))


def tools_for(fake):
    return it.register_intervals_tools(FakeMCP(), fake.factory, today=lambda: TODAY)


def run(coro):
    return asyncio.run(coro)


def writes(fake):
    return [c for c in fake.calls if c[0] in ("POST", "PUT")]


# ----------------------------------------------------------------- bloques
def test_bloques_empiezan_lunes_e_ids_estables():
    ev = wb.build_events("mm21k-base-3s", "2026-12-07", ATH)
    assert ev[0]["start_date_local"] == "2026-12-07T00:00:00"
    assert len({e["external_id"] for e in ev}) == len(ev)
    assert ev == wb.build_events("mm21k-base-3s", "2026-12-07", ATH)
    with pytest.raises(ValueError):
        wb.build_events("mm21k-base-3s", "2026-12-08", ATH)


def test_media_maraton_respeta_distribucion_aprobada():
    ev = wb.build_events("mm21k-base-3s", "2026-12-07", ATH)
    semana1 = [e for e in ev if e["start_date_local"] < "2026-12-14"]
    tipos = [(e["start_date_local"][:10], e["type"], e["name"]) for e in semana1]
    assert [t[1] for t in tipos] == ["Run", "Run", "WeightTraining", "Run", "WeightTraining", "Ride", "Run"]
    assert tipos[2][2] == tipos[4][2] == "FUERZA WOLFPACK"
    assert "6x" in semana1[1]["description"] and "- 2m Z3 HR" in semana1[1]["description"]
    checks = wb.block_checks("mm21k-base-3s")["semanas"]
    assert [w["min_moderado_alto"] for w in checks] == [12, 20, 24]
    assert [w["km_carrera_fijos"] for w in checks] == [27.0, 29.0, 31.0]


def test_readaptacion_sin_intensidad_alta_y_walk_run_correcto():
    ev = wb.build_events("tri-readaptacion-21d", "2026-12-07", ATH)
    assert all(not any(z in e["description"] for z in ("Z3", "Z4", "Z5")) for e in ev)
    dias = {e["start_date_local"][:10] for e in ev if e["start_date_local"] < "2026-12-14"}
    assert "2026-12-07" not in dias and "2026-12-11" not in dias  # lunes y viernes descanso
    s1 = next(e for e in ev if e["name"].startswith("Walk-run 20'"))
    mins = sum(st["min"] for st in wb.parse_steps(s1["description"]))
    assert mins == 20
    s3 = next(e for e in ev if e["name"].startswith("Walk-run 30'"))
    assert sum(st["min"] for st in wb.parse_steps(s3["description"])) == 30
    assert "Solo si toleraste" in s3["description"]


# ----------------------------------------------------------------- escritura
def test_publicar_en_dry_run_no_escribe():
    fake = FakeIntervals()
    with patch.dict(os.environ, ENV_ON, clear=True):
        out = run(tools_for(fake)["iv_publish_block"]("mm21k-base-3s", "2026-12-07", ATH, "Atleta Prueba"))
    assert out["write_performed"] is False and "confirm=False: solo simulación" in out["bloqueado_por"]
    assert writes(fake) == []


def test_publicar_bloqueado_si_atleta_no_autorizado():
    fake = FakeIntervals()
    env = {**ENV_ON, "INTERVALS_WRITE_ATHLETES": "i999"}
    with patch.dict(os.environ, env, clear=True):
        out = run(tools_for(fake)["iv_publish_block"]("mm21k-base-3s", "2026-12-07", ATH, "Atleta Prueba",
                                                      confirm=True))
    assert out["write_performed"] is False and writes(fake) == []


def test_identidad_distinta_no_escribe():
    fake = FakeIntervals(name="Otra Persona")
    with patch.dict(os.environ, ENV_ON, clear=True):
        with pytest.raises(it.IntervalsError, match="Identidad no coincide"):
            run(tools_for(fake)["iv_publish_block"]("mm21k-base-3s", "2026-12-07", ATH, "Atleta Prueba",
                                                    confirm=True))
    assert writes(fake) == []


def test_fechas_pasadas_rechazadas():
    fake = FakeIntervals()
    with patch.dict(os.environ, ENV_ON, clear=True):
        out = run(tools_for(fake)["iv_publish_block"]("mm21k-base-3s", "2026-11-30", ATH, "Atleta Prueba",
                                                      confirm=True))
    assert "Fechas pasadas" in out["error"] and writes(fake) == []


def test_publicar_verifica_y_no_duplica():
    fake = FakeIntervals()
    t = tools_for(fake)
    with patch.dict(os.environ, ENV_ON, clear=True):
        a = run(t["iv_publish_block"]("mm21k-base-3s", "2026-12-07", ATH, "Atleta Prueba", confirm=True))
        n = len(fake.events)
        b = run(t["iv_publish_block"]("mm21k-base-3s", "2026-12-07", ATH, "Atleta Prueba", confirm=True))
    assert a["write_performed"] and a["verificacion"]["todas_ok"] and a["a_crear"] == 21
    assert len(fake.events) == n == 21
    assert b["a_crear"] == 0 and b["a_actualizar"] == 21


def test_choque_con_sesion_existente_bloquea():
    manual = {"id": 5, "category": "WORKOUT", "type": "Run", "name": "Manual",
              "start_date_local": "2026-12-07T00:00:00"}
    fake = FakeIntervals(events=[manual])
    with patch.dict(os.environ, ENV_ON, clear=True):
        out = run(tools_for(fake)["iv_publish_block"]("mm21k-base-3s", "2026-12-07", ATH, "Atleta Prueba",
                                                      confirm=True))
    assert out["write_performed"] is False and out["choques_con_sesiones_existentes"][0]["id"] == 5
    assert writes(fake) == []


def test_borrar_exige_confirmacion_y_no_toca_pasado():
    past = {"id": 1, "category": "WORKOUT", "type": "Run", "name": "Vieja", "start_date_local": "2026-11-20T00:00:00"}
    fut = {"id": 2, "category": "WORKOUT", "type": "Run", "name": "Futura", "start_date_local": "2026-12-10T00:00:00"}
    fake = FakeIntervals(events=[past, fut])
    t = tools_for(fake)
    with patch.dict(os.environ, ENV_ON, clear=True):
        dry = run(t["iv_delete_sessions"](ATH, "Atleta Prueba", [2]))
        assert dry["write_performed"] is False and writes(fake) == []
        bad = run(t["iv_delete_sessions"](ATH, "Atleta Prueba", [1], confirm_delete=True))
        assert "ya pasó" in bad["error"] and writes(fake) == []
        ok = run(t["iv_delete_sessions"](ATH, "Atleta Prueba", [2], confirm_delete=True))
    assert ok["write_performed"] and [e["id"] for e in fake.events] == [1]


def test_get_athlete_no_expone_email():
    fake = FakeIntervals()
    with patch.dict(os.environ, ENV_ON, clear=True):
        out = run(tools_for(fake)["iv_get_athlete"](ATH))
    assert "email" not in json.dumps(out) and out["zonas_y_umbrales"][0]["lthr"] == 170


def test_name_matches():
    assert it.name_matches("Juan Diego Barbosa", "Juan Diego Barbosa Martín")
    assert it.name_matches("kelly martinez", "Kelly Martínez")
    assert not it.name_matches("Kelly", "Kelly Martínez")  # una sola palabra no basta
    assert not it.name_matches("Luis Martinez", "Kelly Martínez")


class FakeLibrary:
    def __init__(self):
        self.folders, self.calls = [], []

    def handler(self, req):
        path, m = req.url.path.replace("/api/v1", ""), req.method
        self.calls.append((m, path))
        if m == "GET" and path == "/athlete/0/folders":
            return httpx.Response(200, json=self.folders)
        if m == "POST" and path == "/athlete/0/folders":
            f = {**json.loads(req.content), "id": len(self.folders) + 1, "children": []}
            self.folders.append(f)
            return httpx.Response(200, json=f)
        if m == "POST" and path == "/athlete/0/workouts/bulk":
            for w in json.loads(req.content):
                f = next(x for x in self.folders if x["id"] == w["folder_id"])
                f["children"].append({**w, "workout_doc": {"steps": [1]}})
            return httpx.Response(200, json=[])
        return httpx.Response(404)

    def factory(self):
        return httpx.AsyncClient(base_url=it.BASE, transport=httpx.MockTransport(self.handler))


def test_guardar_bloque_como_plan_sin_duplicar():
    lib = FakeLibrary()
    t = it.register_intervals_tools(FakeMCP(), lib.factory, today=lambda: TODAY)
    with patch.dict(os.environ, ENV_ON, clear=True):
        dry = run(t["iv_save_block_to_library"]("mm21k-base-3s", "WOLFPACK · MM21K"))
        assert dry["write_performed"] is False and dry["sesiones"] == 21 and lib.calls == []
        a = run(t["iv_save_block_to_library"]("mm21k-base-3s", "WOLFPACK · MM21K", confirm=True))
        b = run(t["iv_save_block_to_library"]("mm21k-base-3s", "WOLFPACK · MM21K", confirm=True))
    assert a["tipo"] == "PLAN" and a["creadas"] == 21 and a["verificacion"]["sesiones_en_intervals"] == 21
    assert sorted({w["day"] for w in lib.folders[0]["children"]}) == list(range(21))
    assert b["creadas"] == 0 and len(lib.folders) == 1 and len(lib.folders[0]["children"]) == 21


def test_wolfie_0_finisher_20_semanas_80_20():
    key = "wolfie-0-finisher-5150-20s"
    ev = wb.build_events(key, "2027-01-04", ATH)
    assert len(wb.BLOCKS[key]["semanas"]) == 20
    semanas = wb.block_checks(key)["semanas"]
    assert len(semanas) == 20 and all(w["objetivo_km"] is None for w in semanas)
    # Sin calidad antes de la semana 9.
    assert all(w["min_moderado_alto"] == 0 for w in semanas[:8])
    # Ningún paso con duración o distancia nula o negativa.
    import re
    for e in ev:
        for val, _ in re.findall(r"^- (-?\d+)(m|mtr)\b", e["description"], re.M):
            assert int(val) > 0, e["name"]
    # Los lunes son descanso y la carrera cae el domingo de la semana 20.
    assert not any(date.fromisoformat(e["start_date_local"][:10]).weekday() == 0 for e in ev)
    assert {e["name"] for e in ev if e["start_date_local"].startswith("2027-05-23")} == {
        "Carrera · 1/3 Nado 1,5 km", "Carrera · 2/3 Bici 40 km", "Carrera · 3/3 Trote 10 km"}


def test_wolfie_703_28_semanas_80_20():
    key = "wolfie-703-28s"
    ev = wb.build_events(key, "2027-05-17", ATH)
    assert len(wb.BLOCKS[key]["semanas"]) == 28
    semanas = wb.block_checks(key)["semanas"]
    assert len(semanas) == 28
    # Sin calidad en Z3 antes de la semana 9 (las pruebas van por RPE).
    assert all(w["min_moderado_alto"] == 0 for w in semanas[:8])
    import re
    for e in ev:
        for val, _ in re.findall(r"^- (-?\d+)(m|mtr|s)\b", e["description"], re.M):
            assert int(val) > 0, e["name"]
    # Lunes descanso y la carrera cae el domingo de la semana 28.
    assert not any(date.fromisoformat(e["start_date_local"][:10]).weekday() == 0 for e in ev)
    assert {e["name"] for e in ev if e["start_date_local"].startswith("2027-11-28")} == {
        "Carrera · 1/3 Nado 1,9 km", "Carrera · 2/3 Bici 90 km", "Carrera · 3/3 Media maratón 21,1 km"}
