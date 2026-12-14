"""Pruebas del WOLFPACK Strength Coach (sin red, sin escribir)."""
import asyncio
import copy
import json
from datetime import date
from pathlib import Path

import pytest

import strength_intervals as si
import strength_model as sm
import strength_tools as st

ROOT = Path(__file__).resolve().parent.parent / "strength"


class FakeMCP:
    def tool(self):
        return lambda fn: fn


def run(coro):
    return asyncio.run(coro)


@pytest.fixture(scope="module")
def lib():
    return sm.load_exercises(), sm.load_workouts(), sm.load_media()


@pytest.fixture
def tools(lib):
    return st.register_strength_tools(FakeMCP(), loader=lambda: lib, today=lambda: date(2026, 12, 3))


def ref(lib):
    return copy.deepcopy(lib[1]["WP-STR-001"])


def partial(lib):
    """Fuerza WOLFPACK 1 como estaba antes de recuperar C, D y E: caso de referencia parcial."""
    w = ref(lib)
    w["status"] = "partial_reference"
    w["blocks"] = w["blocks"][:2] + [{"id": "C", "order": 3, "type": "circuit", "name": "Circuito 1",
                                      "status": "pendiente_recuperar", "exercises": []}]
    return w


# ---------------------------------------------------------------- esquemas y biblioteca
def test_schemas_are_json_and_versioned():
    for p in (ROOT / "schemas").glob("*.json"):
        s = json.loads(p.read_text())
        assert s["$schema"].endswith("2020-12/schema")
        assert s["$id"].endswith("/1.0")


def test_library_conforms_to_json_schema(lib):
    jsonschema = pytest.importorskip("jsonschema")
    schemas = {n: json.loads((ROOT / "schemas" / f"{n}.schema.json").read_text())
               for n in ("exercise", "workout")}
    for e in lib[0].values():
        jsonschema.validate(e, schemas["exercise"])
    for w in lib[1].values():
        jsonschema.validate(w, schemas["workout"])
    prog = json.loads((ROOT / "schemas" / "program.schema.json").read_text())
    for p in sm.load_programs().values():
        jsonschema.validate(p, prog)


def test_library_exercises_valid_and_unique(lib):
    ex = lib[0]
    assert len(ex) == 53
    assert {"WP-MOB-001", "WP-CORE-004", "WP-UPP-004", "WP-SWM-001"} <= set(ex)
    for eid, e in ex.items():
        others = {k: v for k, v in ex.items() if k != eid}
        assert sm.validate_exercise(e, others) == [], eid
        assert e["validation_status"] == "por_validar"


def test_definition_separated_from_prescription(lib):
    for e in lib[0].values():
        assert not {"sets", "reps", "load_kg", "duration_seconds"} & set(e)


# ---------------------------------------------------------------- sesión de referencia
def test_reference_complete_matches_trainingpeaks(lib):
    w = ref(lib)
    res = sm.validate_workout(w, lib[0])
    assert res["valid"], res
    assert w["status"] == "completa" and not w["source"]["pending"]
    t = sm.planned_volume(w, lib[0])["totales"]
    d = w["source"]["declared_metrics"]
    assert t["ejercicios"] == d["exercises"] == 16
    assert t["series"] == d["sets"] == 36          # circuitos: rondas, no rondas x series
    assert t["repeticiones"] + t["repeticiones_por_lado"] == d["reps"] == 221
    assert t["tonelaje_kg"] == 972.0               # TrainingPeaks declara 2.820 kg con otro método: se guarda aparte


def test_partial_reference_not_invented(lib):
    w = partial(lib)
    res = sm.validate_workout(w, lib[0])
    assert res["valid"], res
    assert any("pendientes" in x for x in res["warnings"])
    v = sm.planned_volume(w, lib[0])
    t = v["totales"]
    assert t["ejercicios"] == 6
    assert t["series"] == 2 + 8            # A: 1+1; B: 4 ejercicios x 2 rondas
    assert t["repeticiones_por_lado"] == 20
    assert t["segundos_trabajo"] == 8 * 30
    assert t["tonelaje_kg"] == 0
    assert v["por_bloque"][1]["duracion_s"] == 2 * (4 * 30 + 3 * 10) + 30
    assert v["duracion_estimada_s"] is None
    assert sm.estimate_duration_seconds(w) is None


def test_completa_with_pending_block_is_rejected(lib):
    w = partial(lib)
    w["status"] = "completa"
    assert not sm.validate_workout(w, lib[0])["valid"]


# ---------------------------------------------------------------- reglas de validación
def test_sets_inside_grouped_block_rejected(lib):
    w = ref(lib)
    w["blocks"][1]["exercises"][0]["sets"] = 2
    res = sm.validate_workout(w, lib[0])
    assert not res["valid"] and any("rounds" in e for e in res["errors"])


def test_rounds_in_straight_block_rejected(lib):
    w = ref(lib)
    w["blocks"][0]["rounds"] = 3
    assert not sm.validate_workout(w, lib[0])["valid"]


def test_unknown_exercise_and_missing_dose(lib):
    w = ref(lib)
    w["blocks"][0]["exercises"].append({"label": "A3", "exercise_id": "WP-MOB-999"})
    errs = sm.validate_workout(w, lib[0])["errors"]
    assert any("no está en la biblioteca" in e for e in errs)
    assert any("falta la dosis" in e for e in errs)


def test_rpe_rir_coherence_warning(lib):
    w = ref(lib)
    w["blocks"][0]["exercises"][0].update(rpe=9, rir=5)
    assert any("coherentes" in x for x in sm.validate_workout(w, lib[0])["warnings"])


def test_tonnage_only_with_explicit_kg(lib):
    ex = dict(lib[0])
    ex["WP-LEG-001"] = {**lib[0]["WP-MOB-001"], "exercise_id": "WP-LEG-001", "name_es": "Sentadilla goblet",
                        "name_original": "Goblet squat", "primary_muscle": "cuadriceps"}
    w = {"schema_version": "1.0", "workout_id": "WP-STR-900", "name": "Prueba", "sport": "strength",
         "status": "borrador", "blocks": [
             {"id": "A", "order": 1, "type": "straight_sets", "name": "Fuerza", "exercises": [
                 {"label": "A1", "exercise_id": "WP-LEG-001", "sets": 3, "reps": 8, "load_kg": 20},
                 {"label": "A2", "exercise_id": "WP-LEG-001", "sets": 2, "reps_per_side": 6, "load_kg": 10},
                 {"label": "A3", "exercise_id": "WP-LEG-001", "sets": 3, "reps": 10}]}]}
    assert sm.validate_workout(w, ex)["valid"]
    v = sm.planned_volume(w, ex)
    assert v["totales"]["tonelaje_kg"] == 3 * 8 * 20 + 2 * 12 * 10
    assert [x["label"] for x in v["fuera_del_tonelaje"]] == ["A3"]
    assert v["series_por_grupo_muscular"]["cuadriceps"] == 8


def test_duplicate_exercise_detected_by_name(lib):
    dup = {**lib[0]["WP-CORE-004"], "exercise_id": "WP-CORE-099", "name_original": "Doble Crunch"}
    errs = sm.validate_exercise(dup, lib[0])
    assert any("posible duplicado de WP-CORE-004" in e for e in errs)


# ---------------------------------------------------------------- ejecutado vs planificado
def test_planned_vs_done(lib):
    sets = [{"label": f"B{i}", "exercise_id": f"WP-CORE-00{i}", "set_index": r, "completed": True,
             "duration_seconds": 30} for i in range(1, 5) for r in (1, 2)]
    sets[-1]["completed"] = False
    sets += [{"label": "A1", "exercise_id": "WP-MOB-001", "set_index": 1, "completed": True, "reps_per_side": 10}]
    res = sm.compare_planned_vs_done(partial(lib), {"workout_id": "WP-STR-001", "date": "2026-12-03", "sets": sets},
                                     lib[0])
    assert res["planificado"]["series"] == 10
    assert res["ejecutado"]["series_hechas"] == 8
    assert res["cumplimiento_series_pct"] == 80
    assert res["aviso"]  # referencia parcial


def test_progress(lib):
    s = lambda d, kg: {"workout_id": "WP-STR-900", "date": d, "sets": [
        {"label": "A1", "exercise_id": "WP-LEG-001", "set_index": 1, "completed": True, "reps": 8, "load_kg": kg}]}
    res = sm.progress_by_exercise([s("2026-12-10", 22.5), s("2026-12-03", 20)])
    assert res["por_ejercicio"]["WP-LEG-001"]["cambio_kg_max"] == 2.5


def test_plan_template_one_variable_and_deload():
    p = sm.plan_template("desarrollo_fuerza", weeks=4)
    assert [w["tipo"] for w in p["semanas"]] == ["carga", "carga", "carga", "descarga"]
    assert {w["variable_que_progresa"] for w in p["semanas"]} == {None, "carga"}
    with pytest.raises(sm.StrengthError):
        sm.plan_template("inventada")


# ---------------------------------------------------------------- adaptador Intervals
def test_intervals_partial_blocked_by_default(lib):
    res = si.build_intervals_session(partial(lib), "2026-12-10", lib[0], today=date(2026, 12, 3))
    assert not res["publicable"]
    assert any("parcial" in b for b in res["bloqueos"])
    assert res["compatibilidad"]["sincronizacion_nativa"] is False


def test_intervals_session_shape_and_text(lib, monkeypatch):
    monkeypatch.delenv("MANADA_STRENGTH_URL", raising=False)
    res = si.build_intervals_session(partial(lib), "2026-12-10", lib[0], allow_partial=True, today=date(2026, 12, 3))
    assert res["publicable"]
    s = res["session"]
    assert set(s) == {"date", "type", "name", "description", "key"}
    assert s["type"] == "WeightTraining" and s["key"] == "fuerza:WP-STR-001:2026-12-10"
    d = s["description"]
    assert "Código MANADA: WP-STR-001" in d
    assert "• B1 Canoa dinámica: 30″" in d
    assert "• A1 Movilidad articular inicial: 1 × 10 por lado" in d
    assert "pendiente" in d
    for line in d.splitlines():  # nada que Intervals interprete como pasos o repeticiones
        assert not line.lstrip().startswith("-")
        assert not line.rstrip().lower().endswith(("2x", "3x", "4x"))


def test_intervals_past_date_blocked(lib):
    res = si.build_intervals_session(ref(lib), "2026-12-01", lib[0], allow_partial=True, today=date(2026, 12, 3))
    assert any("pasada" in b for b in res["bloqueos"])


def test_intervals_url_from_env(lib, monkeypatch):
    monkeypatch.setenv("MANADA_STRENGTH_URL", "https://wolfpack-sxh.com/manada/fuerza/")
    res = si.build_intervals_session(ref(lib), "2026-12-10", lib[0], allow_partial=True)
    assert "https://wolfpack-sxh.com/manada/fuerza/WP-STR-001" in res["session"]["description"]


# ---------------------------------------------------------------- herramientas MCP
def test_tools_read_paths(tools):
    assert run(tools["st_list_exercises"](category="02"))["count"] == 9  # 8 de core + marcha en puente (etiqueta 02)
    assert run(tools["st_search_exercises"]("crunch"))["ejercicios"][0]["exercise_id"] == "WP-CORE-004"
    assert run(tools["st_search_exercises"]("hollow body"))["count"] == 1
    ws = run(tools["st_list_workouts"]())
    assert ws["count"] == 19 and {s["estado"] for s in ws["sesiones"]} == {"completa", "borrador"}
    an = run(tools["st_analyze_workout"]("WP-STR-001"))
    assert an["cifras_de_la_fuente"]["sets"] == 36 and an["totales"]["series"] == 36
    assert run(tools["st_get_exercise"]("WP-CORE-001"))["media_resuelta"] == []


def test_tool_draft_exercise_does_not_write(tools, lib):
    before = sorted(p.name for p in (ROOT / "library" / "exercises").glob("*.json"))
    res = run(tools["st_draft_exercise"]({"name_original": "Puente de glúteo", "name_es": "Puente de glúteo",
                                          "categories": ["03", "08"],
                                          "source": {"author": "WOLFPACK SXH", "origin": "prueba"}},
                                         prefix="CORE"))
    assert res["valido"] and res["ejercicio"]["exercise_id"] == "WP-CORE-009" and res["escrito"] is False
    assert sorted(p.name for p in (ROOT / "library" / "exercises").glob("*.json")) == before
    dup = run(tools["st_draft_exercise"]({"name_original": "Doble crunch", "name_es": "Doble crunch",
                                          "categories": ["02"], "source": {"author": "x", "origin": "y"}},
                                         prefix="CORE"))
    assert not dup["valido"]


def test_tool_preview_intervals_uses_today(tools):
    res = run(tools["st_preview_intervals"]("WP-STR-001", "2026-12-02", allow_partial=True))
    assert any("pasada" in b for b in res["bloqueos"])
    assert "iv_upsert_workouts" in res["siguiente_paso"]


def test_no_tool_writes():
    import inspect
    src = inspect.getsource(st) + inspect.getsource(si) + inspect.getsource(sm)
    for bad in ("httpx", "write_text(", "open(", ".post(", ".put("):
        assert bad not in src, bad


# ---------------------------------------------------------------- programa Donde Sea (cualquier lugar, sin mancuernas)
def test_donde_sea_program_valid_and_in_time(lib):
    progs = sm.load_programs()
    p = progs["WP-PRG-001"]
    assert sm.validate_program(p, lib[1]) == []
    assert [w["variable_que_progresa"] for w in p["weeks"]] == [None, "series", "descanso", None]
    banned = {"mancuernas", "step"}
    for w in p["weeks"]:
        for s in w["sessions"]:
            wk = lib[1][s["workout_id"]]
            assert sm.validate_workout(wk, lib[0])["valid"], s
            lo, hi = sm.duration_range_minutes(wk)
            assert 33 <= lo and hi <= 47, (s["workout_id"], lo, hi)
            for b in wk["blocks"]:
                for pr in b["exercises"]:
                    assert not banned & set(lib[0][pr["exercise_id"]]["equipment"]), pr
                    assert "load_kg" not in pr  # dosis por RIR, nunca kg iguales para todos


def test_donde_sea_progression_one_variable(lib):
    w1, w2, w3 = (lib[1][i] for i in ("WP-STR-002", "WP-STR-004", "WP-STR-006"))
    c = lambda w: next(b for b in w["blocks"] if b["id"] == "C")
    assert (c(w1)["rounds"], c(w2)["rounds"], c(w3)["rounds"]) == (2, 3, 3)
    assert c(w1)["exercises"][0]["reps"] == c(w2)["exercises"][0]["reps"] == c(w3)["exercises"][0]["reps"]
    assert c(w2)["rest_between_rounds_seconds"] > c(w3)["rest_between_rounds_seconds"]


def test_tool_get_program(lib):
    data = lib + (sm.load_programs(),)
    tools = st.register_strength_tools(FakeMCP(), loader=lambda: data)
    assert run(tools["st_get_program"]())["count"] == 1
    p = run(tools["st_get_program"]("WP-PRG-001"))
    assert p["errores"] == [] and len(p["semanas"]) == 4
    assert p["semanas"][1]["sesiones"][0]["duracion_estimada_min"][1] <= 47


def test_month_two_strength_circuits_and_mobility(lib):
    for workout_number in range(14, 20):
        workout = lib[1][f"WP-STR-{workout_number:03}"]
        warmup, *circuits, cooldown = workout["blocks"]
        assert len(warmup["exercises"]) == 12
        assert len(cooldown["exercises"]) == 5
        assert all(block["rounds"] == 3 for block in circuits)
        assert all("sets" not in exercise for block in circuits for exercise in block["exercises"])
        assert sm.validate_workout(workout, lib[0])["valid"]
