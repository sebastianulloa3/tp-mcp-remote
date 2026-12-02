"""Pruebas de los cálculos propios de MANADA (sin red)."""
from datetime import date

import intervals_analysis as ana


def test_distribucion_80_20():
    r = ana.intensity_distribution([3000, 2000, 600, 300, 100])
    assert r["pct_baja"] == 83.3 and r["cumple_80_20"] and r["fuente"] == ana.FUENTE_MANADA
    assert ana.intensity_distribution([])["ok"] is False


def test_desacople_estable_y_con_deriva():
    estable = ana.aerobic_decoupling([3.0] * 2400, [140] * 2400)
    assert estable["ok"] and estable["desacople_pct"] == 0.0
    deriva = ana.aerobic_decoupling([3.0] * 2400, [140] * 1200 + [150] * 1200)
    assert deriva["desacople_pct"] > 5
    assert ana.aerobic_decoupling([3.0] * 100, [140] * 100)["ok"] is False


def test_velocidad_critica_recupera_modelo_conocido():
    cs, dp = 3.5, 200.0  # m/s y metros
    efforts = [{"secs": t, "meters": cs * t + dp} for t in (180, 360, 720, 1200)]
    r = ana.critical_speed(efforts)
    assert r["ok"] and abs(r["cs_m_s"] - 3.5) < 1e-6 and abs(r["d_prima_m"] - 200) < 1e-3
    assert r["ritmo_cs_min_km"] == "4:46"


def test_velocidad_critica_no_inventa_con_pocos_datos():
    assert ana.critical_speed([{"secs": 300, "meters": 1200}])["ok"] is False
    assert ana.critical_speed([{"secs": s, "meters": s * 3} for s in (300, 320, 340)])["ok"] is False


def test_plan_vs_hecho():
    ev = [{"category": "WORKOUT", "type": "Run", "name": "Rodaje", "start_date_local": "2026-12-01T00:00:00",
           "moving_time": 3600},
          {"category": "WORKOUT", "type": "Ride", "name": "Bici", "start_date_local": "2026-12-01T00:00:00",
           "moving_time": 3600},
          {"category": "WORKOUT", "type": "Run", "name": "Fondo", "start_date_local": "2026-12-06T00:00:00",
           "moving_time": 3600},
          {"category": "NOTE", "name": "nota", "start_date_local": "2026-12-01T00:00:00"}]
    ac = [{"type": "Run", "start_date_local": "2026-12-01T06:00:00", "moving_time": 3300, "id": "a1"},
          {"type": "Swim", "start_date_local": "2026-12-01T18:00:00", "moving_time": 1800, "name": "Nado"}]
    r = ana.compare_planned_vs_done(ev, ac, today=date(2026, 12, 2))
    est = {s["sesion"]: s["cumplimiento"] for s in r["sesiones"]}
    assert est == {"Rodaje": "verde", "Bici": "rojo (no realizada)", "Fondo": "pendiente"}
    assert r["actividades_sin_plan"][0]["tipo"] == "Swim"
