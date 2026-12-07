"""Reglas de aplicar un plan alineado a la carrera (aprobadas por el CEO 2026-12-07)."""
import asyncio
import json
import os
from datetime import date, timedelta
from unittest.mock import patch

import httpx

import intervals_tools as it
import plan_apply as pa

RULES = pa.load_meta()["reglas"]
RACE = date(2027, 1, 31)       # domingo
MONDAY = date(2026, 12, 7)     # 8 semanas hasta la carrera


def plan(weeks: int, race_name: str | None = "Race!") -> list[dict]:
    """Plan con una sesión diaria (día 0 .. 7*weeks-1); la carrera es el último día."""
    kids = [{"id": d + 1, "day": d, "type": "Run", "name": f"S{d // 7 + 1}D{d % 7 + 1}",
             "description": "- 30m 70%", "workout_doc": {"steps": [{"duration": 1800}]}}
            for d in range(7 * weeks - 1)]
    last = 7 * weeks - 1
    kids.append({"id": last + 1, "day": last, "type": "Workout", "name": race_name or "Trote suave",
                 "description": ""})
    kids.append({"id": 9999, "day": 3, "type": "Workout", "name": "Please review this plan!"})
    return kids


def sched(weeks, start=MONDAY, distancia="21k", **kw):
    return pa.build_schedule(plan(weeks), modo="carrera", dia_carrera=7 * weeks - 1, distancia=distancia,
                             rules=RULES, start=start, race=RACE, **kw)


def test_plan_completo_si_alcanzan_las_semanas():
    s = sched(6)
    assert s["ok"] and s["estrategia"] == "completo" and s["semanas_disponibles"] == 8
    assert s["sesiones"][-1]["fecha"] == RACE and s["sesiones"][-1]["child"]["name"] == "Race!"
    assert len(s["sesiones"]) == 42 and "Sobran 2 semanas" in s["avisos"][0]
    assert all("Please review" not in r["child"]["name"] for r in s["sesiones"])


def test_recorte_simple_hasta_40_por_ciento():
    s = sched(10)  # 8 de 10 semanas: recorte 20 %
    assert s["estrategia"] == "recorte"
    assert [r["semana_plan"] for r in s["sesiones"]][0] == 3
    assert s["sesiones"][0]["fecha"] == MONDAY and s["sesiones"][-1]["fecha"] == RACE
    assert len(s["sesiones"]) == 56


def test_adaptacion_si_el_recorte_pasa_del_40_por_ciento():
    s = sched(16)  # 8 de 16 semanas: recorte 50 %
    assert s["estrategia"] == "adaptacion"
    semanas = [r["semana_plan"] for r in s["sesiones"]]
    assert semanas[:14] == [1] * 7 + [2] * 7        # semanas 1-2 como adaptación
    assert semanas[14] == 11 and semanas[-1] == 16   # luego salta a la 11 y llega a la carrera
    assert s["sesiones"][0]["fecha"] == MONDAY and s["sesiones"][-1]["fecha"] == RACE
    fechas = [r["fecha"] for r in s["sesiones"]]
    assert len(fechas) == len(set(fechas)) == 56     # sin huecos ni días dobles


def test_taper_y_semana_de_carrera_siempre_quedan():
    s = sched(16)
    finales = [r["child"]["name"] for r in s["sesiones"][-14:]]
    assert finales[0] == "S15D1" and finales[-1] == "Race!"


def test_minimo_de_semanas_bloquea_y_forzar_avisa():
    s = sched(16, distancia="70.3")  # 8 semanas < 10
    assert not s["ok"] and "mínimo para 70.3 es 10" in s["error"]
    s = sched(16, distancia="70.3", forzar=True)
    assert s["ok"] and s["avisos"][0].startswith("FORZADO")
    s = pa.build_schedule(plan(16), modo="carrera", dia_carrera=111, distancia="70.3", rules=RULES,
                          start=date(2026, 11, 16), race=RACE, nivel="principiante")  # 11 semanas
    assert not s["ok"] and "70.3_principiante es 12" in s["error"]
    s = pa.build_schedule(plan(16), modo="carrera", dia_carrera=111, distancia="70.3", rules=RULES,
                          start=date(2026, 11, 16), race=RACE)
    assert s["ok"]  # 11 semanas alcanzan para un 70.3 sin nivel principiante


def test_inicio_a_mitad_de_semana_omite_dias_pasados():
    s = sched(10, start=MONDAY + timedelta(days=3))
    assert s["sesiones"][0]["fecha"] == MONDAY + timedelta(days=3)
    assert any("caían antes del inicio" in a for a in s["avisos"])


def test_modo_inicio_aplica_desde_la_fecha():
    s = pa.build_schedule(plan(2), modo="inicio", dia_carrera=None, distancia=None, rules=RULES, start=MONDAY)
    assert s["sesiones"][0]["fecha"] == MONDAY and s["semanas_plan"] == 2


def test_umbrales_faltantes():
    ath = {"sportSettings": [{"types": ["Ride"], "ftp": 250}, {"types": ["Run"], "lthr": None}]}
    assert pa.missing_thresholds(ath, {"Ride", "Run", "Swim", "WeightTraining"}) == [
        "Run: falta threshold_pace o lthr", "Swim: falta threshold_pace"]


def test_meta_aprobada_coherente():
    meta = pa.load_meta()["planes"]
    assert meta["TP · WC NIZA 70.3 2026"]["dia_carrera"] == 53
    assert meta["TP · Plantilla WP 70.3 - Metodo noruego (7-9 horas semanales)"]["dia_carrera"] == 131
    assert meta["TP · CYCLING WOLFPACK"]["modo"] == meta["TP · GRAN FONDO"]["modo"] == "inicio"
    assert meta["TP · WP IM 70.3 CARTAGENA DIN 2026"]["dia_carrera"] == 125
    assert not [n for n, m in meta.items() if m.get("confianza") == "pendiente"]
    assert meta["TP · 5K PACE Level 2"]["estado"] == "historico"
    assert meta["TP · WOLFPACK Base 70.3 - INICIAL (RPE) 16 sem"]["modo"] == "inicio"


# ------------------------------------------------------------- herramienta con Intervals simulado
ATH = "i777"
ENV_ON = {"MCP_SECRET": "s", "INTERVALS_WRITE_ENABLED": "1", "INTERVALS_API_KEY": "k",
          "INTERVALS_WRITE_ATHLETES": ATH}


class FakeMCP:
    def tool(self):
        return lambda fn: fn


class Fake:
    def __init__(self):
        self.calls, self.events = [], []
        self.coach_athletes = None
        self.folders = [
            {"id": 50, "type": "PLAN", "name": "TP · Plantilla WP Media Maratón - Metodo Noruego", "children": plan(15)},
            {"id": 51, "type": "PLAN", "name": "TP · 5K PACE Level 2", "children": plan(9)},
            {"id": 52, "type": "PLAN", "name": "TP · CYCLING WOLFPACK", "children": plan(10, None)},
            {"id": 53, "type": "PLAN", "name": "TP · WP NUEVO PLAN 70.3 AVANZADOS", "children": plan(10, None)}]
        self.folders[0]["children"] = [dict(k, day=k["day"]) for k in plan(15)]

    def handler(self, req):
        path, m = req.url.path.replace("/api/v1", ""), req.method
        self.calls.append((m, path))
        if path == "/athlete/0/folders":
            return httpx.Response(200, json=self.folders)
        if path == "/athlete/0/athlete-summary.json" and self.coach_athletes is not None:
            return httpx.Response(200, json=[{"athlete_id": i, "athlete_name": "X"} for i in self.coach_athletes])
        if path == "/athlete/0" and self.coach_athletes is not None:
            return httpx.Response(200, json={"id": "i1", "name": "Coach"})
        if path == f"/athlete/{ATH}":
            return httpx.Response(200, json={"id": ATH, "name": "Atleta Prueba", "sportSettings": []})
        if m == "GET" and path == f"/athlete/{ATH}/events":
            return httpx.Response(200, json=self.events)
        if m == "POST" and path == f"/athlete/{ATH}/events/bulk":
            for e in json.loads(req.content):
                self.events.append({**e, "id": len(self.events) + 1,
                                    "workout_doc": {"steps": [1]} if e["category"] == "WORKOUT" else {}})
            return httpx.Response(200, json=self.events)
        return httpx.Response(404)

    def factory(self):
        return httpx.AsyncClient(base_url=it.BASE, transport=httpx.MockTransport(self.handler))


def tool(fake):
    return it.register_intervals_tools(FakeMCP(), fake.factory, today=lambda: date(2026, 12, 5))["iv_apply_plan"]


def run(c):
    return asyncio.run(c)


def test_herramienta_dry_run_no_escribe_y_resume_semanas():
    fake = Fake()
    with patch.dict(os.environ, ENV_ON, clear=True):
        out = run(tool(fake)("Media Maratón - Metodo", ATH, "Atleta Prueba", race_date="2027-01-31"))
    assert out["write_performed"] is False and out["estrategia"] == "adaptacion"
    assert out["semanas"][0]["lunes"] == "2026-12-07" and out["semanas"][0]["semana_plan"] == [1]
    assert out["umbrales_faltantes"] == ["Run: falta threshold_pace o lthr"]
    assert not [c for c in fake.calls if c[0] == "POST"]


def test_herramienta_escribe_y_verifica():
    fake = Fake()
    with patch.dict(os.environ, ENV_ON, clear=True):
        out = run(tool(fake)("50", ATH, "Atleta Prueba", race_date="2027-01-31", confirm=True))
    assert out["write_performed"] is True
    assert out["verificacion_plan"]["en_calendario"] == out["verificacion_plan"]["esperadas"] == 56
    assert all(e["start_date_local"] >= "2026-12-07" for e in fake.events)


def test_herramienta_agrega_nota_de_carrera_si_el_plan_no_la_tiene():
    fake = Fake()
    with patch.dict(os.environ, ENV_ON, clear=True):
        out = run(tool(fake)("NUEVO PLAN 70.3", ATH, "Atleta Prueba", race_date="2027-03-21"))
    assert out["write_performed"] is False
    with patch.dict(os.environ, ENV_ON, clear=True):
        run(tool(fake)("NUEVO PLAN 70.3", ATH, "Atleta Prueba", race_date="2027-03-21", confirm=True))
    notas = [e for e in fake.events if e["category"] == "NOTE"]
    assert len(notas) == 1 and notas[0]["start_date_local"].startswith("2027-03-21")


def test_herramienta_bloquea_historico_y_pendiente():
    fake = Fake()
    with patch.dict(os.environ, ENV_ON, clear=True):
        h = run(tool(fake)("5K PACE Level 2", ATH, "Atleta Prueba", race_date="2027-01-31"))
    assert "histórico" in h["error"]


def test_plan_sin_dia_de_carrera_no_se_alinea():
    meta = {"planes": {"TP · X": {"modo": "carrera", "estado": "vigente", "distancia": "70.3",
                                   "dia_carrera": None, "confianza": "pendiente"}}, "reglas": RULES}
    fake = Fake()
    fake.folders.append({"id": 60, "type": "PLAN", "name": "TP · X", "children": plan(10)})
    with patch.dict(os.environ, ENV_ON, clear=True), patch.object(pa, "load_meta", return_value=meta):
        p = run(tool(fake)("TP · X", ATH, "Atleta Prueba", race_date="2027-01-31"))
    assert "no tiene confirmado" in p["error"]


# ------------------------------------------------------------- autorización por cuenta coach
ENV_SIN_LISTA = {k: v for k, v in ENV_ON.items() if k != "INTERVALS_WRITE_ATHLETES"}


def test_atleta_conectado_a_la_cuenta_coach_queda_autorizado_sin_lista():
    fake = Fake()
    fake.coach_athletes = [ATH]
    with patch.dict(os.environ, ENV_SIN_LISTA, clear=True):
        out = run(tool(fake)("50", ATH, "Atleta Prueba", race_date="2027-01-31", confirm=True))
    assert out["write_performed"] is True


def test_atleta_no_conectado_queda_bloqueado():
    fake = Fake()
    fake.coach_athletes = ["i555"]
    with patch.dict(os.environ, ENV_SIN_LISTA, clear=True):
        out = run(tool(fake)("50", ATH, "Atleta Prueba", race_date="2027-01-31", confirm=True))
    assert out["write_performed"] is False and not [e for e in fake.events]
    assert any("no está conectado a la cuenta coach" in b for b in out["bloqueado_por"])


def test_excluido_bloquea_aunque_este_conectado():
    fake = Fake()
    fake.coach_athletes = [ATH]
    with patch.dict(os.environ, {**ENV_ON, "INTERVALS_WRITE_EXCLUDE": ATH}, clear=True):
        out = run(tool(fake)("50", ATH, "Atleta Prueba", race_date="2027-01-31", confirm=True))
    assert out["write_performed"] is False and any("excluido" in b for b in out["bloqueado_por"])


def test_si_intervals_no_lista_atletas_no_se_abre_a_todos():
    fake = Fake()  # sin athlete-summary: responde 404
    with patch.dict(os.environ, ENV_SIN_LISTA, clear=True):
        out = run(tool(fake)("50", ATH, "Atleta Prueba", race_date="2027-01-31", confirm=True))
    assert out["write_performed"] is False
