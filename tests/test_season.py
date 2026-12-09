"""Temporada en Intervals: carreras A/B/C, notas de fase y metas semanales (sin red)."""
import os
from datetime import date
from unittest.mock import patch

import pytest

import season_plan as sp
from test_intervals_tools import ATH, ENV_ON, TODAY, FakeIntervals, run, tools_for, writes

RACES = [{"date": "2027-09-05", "name": "Cartagena 5150", "priority": "A", "type": "5150",
          "goal": "Podio o clasificar"}]
PHASES = [{"code": "F0", "name": "Fase 0 · Base", "start": "2026-12-07", "end": "2026-12-27", "notes": "Z1-Z2"},
          {"code": "F1", "name": "Fase 1 · Construcción", "start": "2026-12-28", "end": "2027-01-17"}]
WEEKS = [
    {"monday": "2026-12-07", "phase": "F0", "load": 300, "hours": 6, "focus": "Base"},
    {"monday": "2026-12-14", "phase": "F0", "load": 315, "hours": 6.5, "focus": "Base"},
    {"monday": "2026-12-21", "phase": "F0", "load": 240, "hours": 5, "focus": "Descarga", "descarga": True},
    {"monday": "2026-12-28", "phase": "F1", "load": 330, "hours": 7, "focus": "Construcción"},
]
ARGS = dict(athlete_id=ATH, expected_name="Atleta Prueba", season="p27", races=RACES, phases=PHASES, weeks=WEEKS)


def test_build_season_eventos_y_campos():
    out = sp.build_season(ATH, "p27", RACES, PHASES, WEEKS, TODAY)
    ev = out["events"]
    by_cat = {c: [e for e in ev if e["category"] == c] for c in ("RACE_A", "NOTE", "TARGET")}
    assert len(by_cat["RACE_A"]) == 1 and len(by_cat["NOTE"]) == 2 and len(by_cat["TARGET"]) == 4
    t = by_cat["TARGET"][0]
    assert (t["load_target"], t["time_target"]) == (300, 6 * 3600)
    assert t["external_id"] == f"wp:{ATH}:p27:sem:2026-12-07"
    assert "DESCARGA" in by_cat["TARGET"][2]["name"]
    assert len({e["external_id"] for e in ev}) == len(ev)
    assert out["resumen"] == {"carreras": 1, "fases": 2, "semanas": 4, "horas_total": 24.5, "tss_total": 1185}


def test_progresion_avisa_sobre_5_pct_y_la_descarga_no_cuenta_de_referencia():
    w = [{"monday": "2026-12-07", "load": 300}, {"monday": "2026-12-14", "load": 330},
         {"monday": "2026-12-21", "load": 240, "descarga": True}, {"monday": "2026-12-28", "load": 340}]
    avisos = sp.progression_warnings(w)
    assert len(avisos) == 1 and "2026-12-14" in avisos[0]  # 300→330 es +10 %
    # tras la descarga se compara contra 330, no contra 240: 340 es +3 % y no avisa


def test_validaciones():
    bad_monday = [{**WEEKS[0], "monday": "2026-12-08"}]
    with pytest.raises(sp.SeasonError, match="no es lunes"):
        sp.build_season(ATH, "p27", [], PHASES, bad_monday, TODAY)
    with pytest.raises(sp.SeasonError, match="priority"):
        sp.build_season(ATH, "p27", [{**RACES[0], "priority": "Z"}], [], [], TODAY)
    with pytest.raises(sp.SeasonError, match="pasada"):
        sp.build_season(ATH, "p27", [{**RACES[0], "date": "2026-01-01"}], [], [], TODAY)
    with pytest.raises(sp.SeasonError, match="no existe"):
        sp.build_season(ATH, "p27", [], PHASES, [{**WEEKS[0], "phase": "F9"}], TODAY)
    with pytest.raises(sp.SeasonError, match="ya pasó"):
        sp.build_season(ATH, "p27", [], PHASES, [{**WEEKS[0], "monday": "2026-11-23"}], TODAY)


def test_dry_run_no_escribe():
    fake = FakeIntervals()
    with patch.dict(os.environ, ENV_ON, clear=True):
        out = run(tools_for(fake)["iv_upsert_season"](**ARGS))
    assert out["write_performed"] is False and out["a_crear"] == 7
    assert writes(fake) == []


def test_escribe_verifica_y_repetir_no_duplica():
    fake = FakeIntervals()
    with patch.dict(os.environ, ENV_ON, clear=True):
        t = tools_for(fake)["iv_upsert_season"]
        out = run(t(**ARGS, confirm=True))
        assert out["write_performed"] and out["verificacion"]["todas_ok"]
        n = len(fake.events)
        out2 = run(t(**ARGS, confirm=True))
    assert len(fake.events) == n == 7
    assert out2["a_crear"] == 0 and out2["a_actualizar"] == 7
    targets = [e for e in fake.events if e["category"] == "TARGET"]
    assert sorted(e["load_target"] for e in targets) == [240, 300, 315, 330]


def test_no_duplica_una_carrera_que_ya_estaba_en_el_calendario():
    previa = {"id": 5, "category": "RACE_A", "type": "Other", "name": "IRONMAN 5150 CARTAGENA",
              "start_date_local": "2027-09-05T00:00:00", "external_id": None}
    fake = FakeIntervals(events=[previa])
    with patch.dict(os.environ, ENV_ON, clear=True):
        out = run(tools_for(fake)["iv_upsert_season"](**ARGS, confirm=True))
    assert out["carreras_ya_existentes_no_duplicadas"] == ["🏁 Cartagena 5150"]
    assert sum(1 for e in fake.events if str(e["category"]).startswith("RACE")) == 1


def test_identidad_incorrecta_no_escribe():
    fake = FakeIntervals(name="Otra Persona")
    with patch.dict(os.environ, ENV_ON, clear=True):
        with pytest.raises(Exception, match="Identidad"):
            run(tools_for(fake)["iv_upsert_season"](**ARGS, confirm=True))
    assert writes(fake) == []
