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


def test_library_exercises_valid_and_unique(lib):
    ex = lib[0]
    assert set(ex) == {"WP-MOB-001", "WP-MOB-002", "WP-CORE-001", "WP-CORE-002", "WP-CORE-003", "WP-CORE-004"}
    for eid, e in ex.items():
        others = {k: v for k, v in ex.items() if k != eid}
        assert sm.validate_exercise(e, others) == [], eid
        assert e["validation_status"] == "por_validar"


def test_definition_separated_from_prescription(lib):
    for e in lib[0].values():
        assert not {"sets", "reps", "load_kg", "duration_seconds"} & set(e)


# ---------------------------------------------------------------- sesión de referencia
def test_reference_is_partial_and_c_not_invented(lib):
    w = ref(lib)
    res = sm.validate_workout(w, lib[0])
    assert res["valid"], res
    assert w["status"] == "partial_reference"
    c = next(b for b in w["blocks"] if b["id"] == "C")
    assert c["status"] == "pendiente_recuperar" and c["exercises"] == []
    assert any("pendientes" in x for x in res["warnings"])


def test_reference_volume_rounds_not_double_counted(lib):
    v = sm.planned_volume(ref(lib), lib[0])
    t = v["totales"]
    assert t["ejercicios"] == 6
    assert t["series"] == 2 + 8            # A: 1+1; B: 4 ejercicios × 2 rondas
    assert t["repeticiones"] == 0
    assert t["repeticiones_por_lado"] == 20
    assert t["segundos_trabajo"] == 8 * 30
    assert t["tonelaje_kg"] == 0           # peso corporal / tiempo: sin tonelaje
    assert len(v["fuera_del_tonelaje"]) == 6
    assert v["por_bloque"][1]["duracion_s"] == 2 * (4 * 30 + 3 * 10) + 30
    assert v["duracion_estimada_s"] is None  # falta el bloque C


def test_completa_with_pending_block_is_rejected(lib):
    w = ref(lib)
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
    res = sm.compare_planned_vs_done(ref(lib), {"workout_id": "WP-STR-001", "date": "2026-12-03", "sets": sets},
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
    res = si.build_intervals_session(ref(lib), "2026-12-10", lib[0], today=date(2026, 12, 3))
    assert not res["publicable"]
    assert any("parcial" in b for b in res["bloqueos"])
    assert res["compatibilidad"]["sincronizacion_nativa"] is False


def test_intervals_session_shape_and_text(lib, monkeypatch):
    monkeypatch.delenv("MANADA_STRENGTH_URL", raising=False)
    res = si.build_intervals_session(ref(lib), "2026-12-10", lib[0], allow_partial=True, today=date(2026, 12, 3))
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
    assert run(tools["st_list_exercises"](category="02"))["count"] == 4
    assert run(tools["st_search_exercises"]("crunch"))["ejercicios"][0]["exercise_id"] == "WP-CORE-004"
    assert run(tools["st_search_exercises"]("hollow body"))["count"] == 1
    ws = run(tools["st_list_workouts"]())
    assert ws["sesiones"][0]["estado"] == "partial_reference"
    an = run(tools["st_analyze_workout"]("WP-STR-001"))
    assert an["cifras_de_la_fuente"]["sets"] == 36 and an["totales"]["series"] == 10
    assert run(tools["st_get_exercise"]("WP-CORE-001"))["media_resuelta"] == []


def test_tool_draft_exercise_does_not_write(tools, lib):
    before = sorted(p.name for p in (ROOT / "library" / "exercises").glob("*.json"))
    res = run(tools["st_draft_exercise"]({"name_original": "Puente de glúteo", "name_es": "Puente de glúteo",
                                          "categories": ["03", "08"],
                                          "source": {"author": "WOLFPACK SXH", "origin": "prueba"}},
                                         prefix="CORE"))
    assert res["valido"] and res["ejercicio"]["exercise_id"] == "WP-CORE-005" and res["escrito"] is False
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
