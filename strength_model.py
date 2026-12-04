"""Modelo de fuerza WOLFPACK (MANADA AI Coach) — sin red, sin escribir.

Carga la biblioteca (strength/library), valida ejercicios y sesiones contra las
reglas de strength/schemas y calcula volumen planificado y ejecutado.

Reglas que este módulo hace cumplir:
  - La definición del ejercicio va separada de su prescripción en la sesión.
  - Series ≠ rondas: en bloques agrupados (superset, triset, circuit, tabata,
    emom, amrap) las series de cada ejercicio salen de `rounds` del bloque y la
    prescripción no lleva `sets`; en los demás bloques no hay `rounds`.
    Así el volumen nunca se multiplica dos veces.
  - Tonelaje externo = series × repeticiones × kg, solo con carga explícita.
    Lo que va por tiempo, distancia o con peso corporal se reporta aparte y no
    suma kg. Repeticiones por lado cuentan ×2 en el tonelaje (una carga por lado).
  - No se inventan 1RM ni cargas: si falta el dato, el resultado lo dice.
  - Lo planificado y lo ejecutado se calculan y se reportan por separado.
"""
from __future__ import annotations

import json
import re
import unicodedata
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent / "strength"
LIB = ROOT / "library"
SCHEMA_VERSION = "1.0"

GROUPED = {"superset", "triset", "circuit", "tabata", "emom", "amrap"}
BLOCK_TYPES = {"warmup", "mobility", "activation", "core", "straight_sets", "superset", "triset", "circuit",
               "tabata", "emom", "amrap", "max_strength", "strength_endurance", "power", "cooldown"}
CATEGORIES = {
    "00": "Movilidad articular", "01": "Activación muscular", "02": "Core y estabilidad",
    "03": "Fuerza tren inferior", "04": "Fuerza tren superior", "05": "Fuerza unilateral",
    "06": "Fuerza funcional", "07": "Pliometría y potencia", "08": "Prevención de lesiones",
    "09": "Fuerza específica natación", "10": "Fuerza específica ciclismo",
    "11": "Fuerza específica running", "12": "Recuperación y estiramientos",
}
PHASES = ("adaptacion_anatomica", "desarrollo_fuerza", "fuerza_maxima", "transferencia", "mantenimiento",
          "descarga", "semana_competitiva", "recuperacion_post_competencia")
EX_ID = re.compile(r"^WP-[A-Z]{2,5}-[0-9]{3}$")
WK_ID = re.compile(r"^WP-STR-[0-9]{3}$")
LABEL = re.compile(r"^[A-Z][0-9]{1,2}$")
DOSE = ("reps", "reps_per_side", "duration_seconds", "distance_m")
PRESCRIPTION_KEYS = {"label", "exercise_id", "name_snapshot", "sets", "reps", "reps_per_side", "duration_seconds",
                     "distance_m", "load_kg", "percent_1rm", "rpe", "rir", "tempo", "rest_seconds", "laterality", "notes"}


class StrengthError(ValueError):
    pass


# ---------------------------------------------------------------- utilidades
def norm(s: str | None) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"^[0-9.]+\s*", "", s.strip())  # quita prefijos de TrainingPeaks como "0.3 "
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def _read_dir(path: Path) -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(path.glob("*.json"))]


def load_exercises(lib: Path = LIB) -> dict[str, dict]:
    return {e["exercise_id"]: e for e in _read_dir(lib / "exercises")}


def load_workouts(lib: Path = LIB) -> dict[str, dict]:
    return {w["workout_id"]: w for w in _read_dir(lib / "workouts")}


def load_media(lib: Path = LIB) -> dict[str, dict]:
    return {m["media_id"]: m for m in _read_dir(lib / "media")}


def load_programs(lib: Path = LIB) -> dict[str, dict]:
    path = lib / "programs"
    return {p["program_id"]: p for p in _read_dir(path)} if path.exists() else {}


# ---------------------------------------------------------------- validación
def validate_exercise(ex: dict, existing: dict[str, dict] | None = None) -> list[str]:
    """Errores de un ejercicio. Con `existing`, detecta duplicados por id o por nombre."""
    err: list[str] = []
    if ex.get("schema_version") != SCHEMA_VERSION:
        err.append(f"schema_version debe ser '{SCHEMA_VERSION}'")
    eid = ex.get("exercise_id", "")
    if not EX_ID.match(eid or ""):
        err.append("exercise_id inválido (formato WP-XXX-000)")
    for k in ("name_original", "name_es"):
        if not (ex.get(k) or "").strip():
            err.append(f"falta {k}")
    cats = ex.get("categories") or []
    if not cats:
        err.append("falta al menos una categoría (00–12)")
    bad = [c for c in cats if c not in CATEGORIES]
    if bad:
        err.append(f"categorías desconocidas: {bad}")
    if len(set(cats)) != len(cats):
        err.append("categorías repetidas")
    if ex.get("validation_status") not in ("por_validar", "validado", "obsoleto"):
        err.append("validation_status inválido")
    src = ex.get("source") or {}
    if not src.get("author") or not src.get("origin"):
        err.append("source necesita author y origin (no se inventan fuentes)")
    for rel in ("regressions", "progressions", "alternatives"):
        for r in ex.get(rel) or []:
            if not EX_ID.match(r):
                err.append(f"{rel}: id inválido {r}")
            if r == eid:
                err.append(f"{rel}: el ejercicio no puede referirse a sí mismo")
    if existing is not None:
        if eid in existing:
            err.append(f"duplicado: {eid} ya existe")
        names = {norm(n) for n in (ex.get("name_es"), ex.get("name_original"), ex.get("name_en")) if n}
        for other in existing.values():
            if other["exercise_id"] == eid:
                continue
            onames = {norm(n) for n in (other.get("name_es"), other.get("name_original"), other.get("name_en"),
                                        *(other.get("aliases") or [])) if n}
            if names & onames:
                err.append(f"posible duplicado de {other['exercise_id']} ({other['name_es']}): "
                           "agrega una etiqueta o categoría al existente en vez de crear otro")
    return err


def validate_workout(w: dict, exercises: dict[str, dict] | None = None) -> dict:
    """Valida una sesión. Devuelve {valid, errors, warnings}."""
    exercises = exercises if exercises is not None else load_exercises()
    err: list[str] = []
    warn: list[str] = []
    if w.get("schema_version") != SCHEMA_VERSION:
        err.append(f"schema_version debe ser '{SCHEMA_VERSION}'")
    if not WK_ID.match(w.get("workout_id") or ""):
        err.append("workout_id inválido (formato WP-STR-000)")
    if w.get("sport") != "strength":
        err.append("sport debe ser 'strength'")
    if w.get("status") not in ("borrador", "partial_reference", "completa"):
        err.append("status inválido")
    if w.get("phase") not in (None, *PHASES):
        err.append(f"fase desconocida: {w.get('phase')}")
    blocks = w.get("blocks") or []
    if not blocks:
        err.append("la sesión no tiene bloques")
    ids, orders, labels = set(), set(), set()
    pending = []
    for b in blocks:
        bid = b.get("id", "?")
        where = f"bloque {bid}"
        if bid in ids:
            err.append(f"{where}: id repetido")
        ids.add(bid)
        if b.get("order") in orders:
            err.append(f"{where}: orden repetido")
        orders.add(b.get("order"))
        if b.get("type") not in BLOCK_TYPES:
            err.append(f"{where}: tipo desconocido {b.get('type')}")
        grouped = b.get("type") in GROUPED
        if b.get("status") == "pendiente_recuperar":
            pending.append(bid)
            if b.get("exercises"):
                err.append(f"{where}: está pendiente de recuperar pero tiene ejercicios")
            continue
        if not grouped and (b.get("rounds") or 1) > 1:
            err.append(f"{where}: 'rounds' solo va en bloques agrupados; usa 'sets' por ejercicio")
        if grouped and not b.get("rounds") and b.get("type") not in ("emom", "amrap"):
            err.append(f"{where}: un bloque agrupado necesita 'rounds'")
        if b.get("type") in ("emom", "amrap") and not b.get("duration_seconds"):
            err.append(f"{where}: EMOM/AMRAP necesita duration_seconds")
        exs = b.get("exercises") or []
        if not exs and b.get("type") not in ("cooldown", "warmup", "mobility"):
            warn.append(f"{where}: no tiene ejercicios")
        for p in exs:
            lab = p.get("label", "?")
            at = f"{where} · {lab}"
            extra = set(p) - PRESCRIPTION_KEYS
            if extra:
                err.append(f"{at}: campos no admitidos {sorted(extra)}")
            if not LABEL.match(lab) or not lab.startswith(bid):
                err.append(f"{at}: la etiqueta debe empezar por la letra del bloque (p. ej. {bid}1)")
            if lab in labels:
                err.append(f"{at}: etiqueta repetida")
            labels.add(lab)
            eid = p.get("exercise_id")
            if eid not in exercises:
                err.append(f"{at}: el ejercicio {eid} no está en la biblioteca")
            elif exercises[eid].get("validation_status") == "obsoleto":
                warn.append(f"{at}: {eid} está obsoleto")
            if grouped and "sets" in p:
                err.append(f"{at}: en un bloque agrupado las series salen de 'rounds'; quita 'sets' "
                           "(evita multiplicar el volumen dos veces)")
            if not any(p.get(k) for k in DOSE):
                err.append(f"{at}: falta la dosis (reps, reps_per_side, duration_seconds o distance_m)")
            if p.get("reps") and p.get("reps_per_side"):
                err.append(f"{at}: usa reps o reps_per_side, no ambos")
            if p.get("load_kg") and p.get("percent_1rm"):
                warn.append(f"{at}: tiene kg y % de 1RM; el kg manda y el % queda como referencia")
            if p.get("rpe") is not None and p.get("rir") is not None:
                if abs((10 - p["rir"]) - p["rpe"]) > 1.5:
                    warn.append(f"{at}: RPE {p['rpe']} y RIR {p['rir']} no son coherentes (RPE ≈ 10 − RIR)")
    if pending and w.get("status") == "completa":
        err.append(f"status 'completa' con bloques pendientes de recuperar: {pending}")
    if pending:
        warn.append(f"bloques pendientes de recuperar: {pending}. No declarar la sesión migrada.")
    return {"valid": not err, "errors": err, "warnings": warn}


# ---------------------------------------------------------------- volumen planificado
def _sets_of(block: dict, p: dict) -> int:
    if block.get("type") in GROUPED:
        return int(block.get("rounds") or 1)
    return int(p.get("sets") or 1)


def planned_volume(w: dict, exercises: dict[str, dict] | None = None) -> dict:
    """Volumen planificado. Separa reps, reps por lado, tiempo, distancia y tonelaje."""
    exercises = exercises if exercises is not None else load_exercises()
    tot = {"ejercicios": 0, "series": 0, "repeticiones": 0, "repeticiones_por_lado": 0,
           "segundos_trabajo": 0, "distancia_m": 0.0, "tonelaje_kg": 0.0}
    by_muscle: dict[str, int] = defaultdict(int)
    by_pattern: dict[str, int] = defaultdict(int)
    by_category: dict[str, int] = defaultdict(int)
    excluded, blocks_out = [], []
    duration_known, duration_s = True, 0
    for b in sorted(w.get("blocks") or [], key=lambda x: x.get("order", 0)):
        if b.get("status") == "pendiente_recuperar":
            blocks_out.append({"id": b["id"], "estado": "pendiente_recuperar"})
            duration_known = False
            continue
        bsets = 0
        for p in b.get("exercises") or []:
            s = _sets_of(b, p)
            ex = exercises.get(p["exercise_id"], {})
            tot["ejercicios"] += 1
            tot["series"] += s
            bsets += s
            tot["repeticiones"] += s * (p.get("reps") or 0)
            tot["repeticiones_por_lado"] += s * (p.get("reps_per_side") or 0)
            tot["segundos_trabajo"] += s * (p.get("duration_seconds") or 0)
            tot["distancia_m"] += s * (p.get("distance_m") or 0)
            if p.get("load_kg") and (p.get("reps") or p.get("reps_per_side")):
                reps = p.get("reps") or 2 * p["reps_per_side"]
                tot["tonelaje_kg"] += s * reps * p["load_kg"]
            else:
                why = ("sin carga en kg (peso corporal o carga por definir)" if not p.get("load_kg")
                       else "se prescribe por tiempo o distancia")
                excluded.append({"label": p["label"], "motivo": why})
            by_muscle[ex.get("primary_muscle") or "sin_definir"] += s
            by_pattern[ex.get("movement_pattern") or "sin_definir"] += s
            for c in ex.get("categories") or ["sin_definir"]:
                by_category[c] += s
        dur = block_duration_seconds(b)
        if dur is None:
            duration_known = False
        else:
            duration_s += dur
        blocks_out.append({"id": b["id"], "tipo": b["type"], "series": bsets, "duracion_s": dur})
    tot["tonelaje_kg"] = round(tot["tonelaje_kg"], 1)
    return {"tipo": "planificado", "totales": tot, "por_bloque": blocks_out,
            "series_por_grupo_muscular": dict(by_muscle), "series_por_patron": dict(by_pattern),
            "series_por_categoria": dict(by_category), "fuera_del_tonelaje": excluded,
            "duracion_estimada_s": duration_s if duration_known else None,
            "duracion_nota": None if duration_known else
            "incompleta: hay bloques pendientes o sin duración calculable"}


def block_duration_seconds(b: dict) -> int | None:
    """Duración del bloque. Declarada si existe; si no, calculada solo cuando todo es por tiempo."""
    if b.get("duration_seconds"):
        return int(b["duration_seconds"])
    exs = b.get("exercises") or []
    if not exs or not all(p.get("duration_seconds") for p in exs):
        return None
    if b.get("type") in GROUPED:
        rounds = int(b.get("rounds") or 1)
        work = sum(p["duration_seconds"] for p in exs)
        rest_ex = (b.get("rest_between_exercises_seconds") or 0) * (len(exs) - 1)
        return rounds * (work + rest_ex) + (rounds - 1) * (b.get("rest_between_rounds_seconds") or 0)
    total = 0
    for p in exs:
        s = int(p.get("sets") or 1)
        total += s * p["duration_seconds"] + (s - 1) * (p.get("rest_seconds") or 0)
    return total


def estimate_duration_seconds(w: dict, seconds_per_rep: float = 3.0, transitions_s: int = 180) -> int | None:
    """Duración estimada de la sesión completa (incluye bloques por repeticiones).
    Supone `seconds_per_rep` por repetición (las de 'por lado' cuentan doble) y `transitions_s`
    para cambiar de bloque. Es una estimación para planificar, no un dato medido."""
    total = transitions_s
    for b in w.get("blocks") or []:
        if b.get("status") == "pendiente_recuperar":
            return None
        if b.get("duration_seconds"):
            total += int(b["duration_seconds"])
            continue
        exs = b.get("exercises") or []
        grouped = b.get("type") in GROUPED
        per_round = 0.0
        for p in exs:
            work = p.get("duration_seconds") or seconds_per_rep * (p.get("reps") or 2 * (p.get("reps_per_side") or 0))
            sets = 1 if grouped else int(p.get("sets") or 1)
            per_round += sets * work + (0 if grouped else (sets - 1) * (p.get("rest_seconds") or 0))
        rounds = int(b.get("rounds") or 1) if grouped else 1
        per_round += (b.get("rest_between_exercises_seconds") or 0) * max(len(exs) - 1, 0)
        total += rounds * per_round + (rounds - 1) * (b.get("rest_between_rounds_seconds") or 0)
    return int(round(total))


def duration_range_minutes(w: dict) -> list[int] | None:
    lo, hi = estimate_duration_seconds(w, 3.0), estimate_duration_seconds(w, 4.0)
    return None if lo is None else [round(lo / 60), round(hi / 60)]


def validate_program(prog: dict, workouts: dict[str, dict]) -> list[str]:
    err = []
    if prog.get("schema_version") != SCHEMA_VERSION:
        err.append(f"schema_version debe ser '{SCHEMA_VERSION}'")
    if prog.get("phase") not in PHASES:
        err.append("fase desconocida")
    seen = set()
    weeks = prog.get("weeks") or []
    for wk in weeks:
        for s in wk.get("sessions") or []:
            if s["workout_id"] not in workouts:
                err.append(f"semana {wk['week']}: {s['workout_id']} no existe")
            if s["workout_id"] in seen:
                err.append(f"semana {wk['week']}: {s['workout_id']} repetida")
            seen.add(s["workout_id"])
    variables = [wk.get("variable_que_progresa") for wk in weeks]
    if any(v and v not in PROGRESSION_VARIABLES for v in variables):
        err.append("variable de progresión desconocida")
    tm = prog.get("target_minutes")
    if tm:
        for wk in weeks:
            for s in wk.get("sessions") or []:
                w = workouts.get(s["workout_id"])
                r = duration_range_minutes(w) if w else None
                if r and r[0] > tm[1]:
                    err.append(f"{s['workout_id']}: {r[0]}–{r[1]} min supera el objetivo de {tm[0]}–{tm[1]} min")
    return err


# ---------------------------------------------------------------- ejecutado
def executed_volume(session: dict) -> dict:
    """Volumen ejecutado a partir del registro serie por serie del atleta."""
    tot = {"series_hechas": 0, "series_registradas": 0, "repeticiones": 0, "repeticiones_por_lado": 0,
           "segundos_trabajo": 0, "tonelaje_kg": 0.0}
    rpes, rirs = [], []
    for s in session.get("sets") or []:
        tot["series_registradas"] += 1
        if not s.get("completed"):
            continue
        tot["series_hechas"] += 1
        tot["repeticiones"] += s.get("reps") or 0
        tot["repeticiones_por_lado"] += s.get("reps_per_side") or 0
        tot["segundos_trabajo"] += s.get("duration_seconds") or 0
        if s.get("load_kg") and (s.get("reps") or s.get("reps_per_side")):
            tot["tonelaje_kg"] += (s.get("reps") or 2 * s["reps_per_side"]) * s["load_kg"]
        if s.get("rpe") is not None:
            rpes.append(s["rpe"])
        if s.get("rir") is not None:
            rirs.append(s["rir"])
    tot["tonelaje_kg"] = round(tot["tonelaje_kg"], 1)
    return {"tipo": "ejecutado", "totales": tot,
            "rpe_medio_series": round(sum(rpes) / len(rpes), 1) if rpes else None,
            "rir_medio_series": round(sum(rirs) / len(rirs), 1) if rirs else None,
            "rpe_sesion": session.get("session_rpe")}


def compare_planned_vs_done(w: dict, session: dict, exercises: dict[str, dict] | None = None) -> dict:
    """Compara prescripción y ejecución por etiqueta (A1, B2...)."""
    plan = planned_volume(w, exercises)
    done = executed_volume(session)
    planned_sets: dict[str, dict] = {}
    for b in w.get("blocks") or []:
        if b.get("status") == "pendiente_recuperar":
            continue
        for p in b.get("exercises") or []:
            planned_sets[p["label"]] = {"series": _sets_of(b, p), "load_kg": p.get("load_kg"),
                                        "reps": p.get("reps"), "duration_seconds": p.get("duration_seconds")}
    done_by: dict[str, list[dict]] = defaultdict(list)
    for s in session.get("sets") or []:
        done_by[s["label"]].append(s)
    rows = []
    for lab, pl in planned_sets.items():
        ds = [s for s in done_by.get(lab, []) if s.get("completed")]
        loads = [s["load_kg"] for s in ds if s.get("load_kg")]
        rows.append({"label": lab, "series_plan": pl["series"], "series_hechas": len(ds),
                     "kg_plan": pl["load_kg"], "kg_medio_hecho": round(sum(loads) / len(loads), 1) if loads else None})
    unplanned = sorted(set(done_by) - set(planned_sets))
    ps = plan["totales"]["series"]
    hechas = sum(min(r["series_hechas"], r["series_plan"]) for r in rows)
    return {"planificado": plan["totales"], "ejecutado": done["totales"],
            "cumplimiento_series_pct": round(100 * hechas / ps) if ps else None,
            "por_ejercicio": rows, "registrado_sin_plan": unplanned,
            "aviso": "La sesión de referencia está incompleta: el cumplimiento solo cubre los bloques conocidos."
            if w.get("status") == "partial_reference" else None}


def progress_by_exercise(sessions: list[dict]) -> dict:
    """Evolución por ejercicio a partir de sesiones ejecutadas (ordenadas por fecha)."""
    out: dict[str, list[dict]] = defaultdict(list)
    for ses in sorted(sessions, key=lambda s: s.get("date", "")):
        per: dict[str, list[dict]] = defaultdict(list)
        for s in ses.get("sets") or []:
            if s.get("completed"):
                per[s["exercise_id"]].append(s)
        for eid, ss in per.items():
            loads = [s["load_kg"] for s in ss if s.get("load_kg")]
            ton = sum((s.get("reps") or 2 * (s.get("reps_per_side") or 0)) * (s.get("load_kg") or 0) for s in ss)
            out[eid].append({"fecha": ses.get("date"), "series": len(ss),
                             "kg_max": max(loads) if loads else None,
                             "tonelaje_kg": round(ton, 1) if loads else None,
                             "segundos": sum(s.get("duration_seconds") or 0 for s in ss) or None})
    res = {}
    for eid, rows in out.items():
        first = next((r["kg_max"] for r in rows if r["kg_max"]), None)
        last = next((r["kg_max"] for r in reversed(rows) if r["kg_max"]), None)
        res[eid] = {"sesiones": rows,
                    "cambio_kg_max": round(last - first, 1) if first is not None and last is not None else None}
    weeks = {(ses.get("date") or "")[:10] for ses in sessions}
    return {"por_ejercicio": res, "sesiones": len(sessions), "fechas": sorted(weeks)}


# ---------------------------------------------------------------- periodización
PHASE_TEMPLATES: dict[str, dict] = {
    "adaptacion_anatomica": {"semanas": "3–6", "sesiones_semana": [2, 3], "series": [2, 3], "reps": [12, 15],
                             "rir": [3, 4], "rpe": [5, 6], "descanso_s": [45, 90],
                             "foco": ["00", "01", "02", "05", "08"], "progresion": "repeticiones → series"},
    "desarrollo_fuerza": {"semanas": "4–6", "sesiones_semana": [2, 3], "series": [3, 4], "reps": [6, 10],
                          "rir": [2, 3], "rpe": [7, 8], "descanso_s": [90, 150],
                          "foco": ["03", "04", "05", "02"], "progresion": "carga (con técnica estable)"},
    "fuerza_maxima": {"semanas": "3–6", "sesiones_semana": [2, 2], "series": [3, 5], "reps": [3, 6],
                      "rir": [1, 3], "rpe": [7, 9], "descanso_s": [150, 240],
                      "foco": ["03", "05", "04"], "progresion": "carga; volumen estable"},
    "transferencia": {"semanas": "3–4", "sesiones_semana": [1, 2], "series": [2, 4], "reps": [3, 6],
                      "rir": [2, 3], "rpe": [6, 8], "descanso_s": [120, 180],
                      "foco": ["07", "09", "10", "11", "05"], "progresion": "complejidad / velocidad de ejecución"},
    "mantenimiento": {"semanas": "toda la temporada competitiva", "sesiones_semana": [1, 2], "series": [2, 3],
                      "reps": [4, 8], "rir": [2, 4], "rpe": [6, 7], "descanso_s": [90, 150],
                      "foco": ["03", "05", "02", "08"], "progresion": "ninguna: sostener carga, bajar volumen"},
    "descarga": {"semanas": "1", "sesiones_semana": [1, 2], "series": [1, 2], "reps": [6, 10],
                 "rir": [4, 5], "rpe": [4, 5], "descanso_s": [60, 120],
                 "foco": ["00", "02", "08"], "progresion": "volumen −40 a −60 %, misma técnica"},
    "semana_competitiva": {"semanas": "1", "sesiones_semana": [0, 1], "series": [1, 2], "reps": [3, 5],
                           "rir": [4, 5], "rpe": [4, 5], "descanso_s": [90, 150],
                           "foco": ["00", "01", "07"], "progresion": "ninguna; nada nuevo, nada a fallo, ≥72 h antes"},
    "recuperacion_post_competencia": {"semanas": "1–2", "sesiones_semana": [0, 2], "series": [1, 2], "reps": [10, 15],
                                      "rir": [4, 5], "rpe": [3, 5], "descanso_s": [60, 90],
                                      "foco": ["00", "12", "02"], "progresion": "volver a adaptación según sensaciones"},
}

PROGRESSION_VARIABLES = ("carga", "repeticiones", "series", "tempo", "descanso", "complejidad", "control_unilateral")


def plan_template(phase: str, weeks: int = 4, sessions_per_week: int | None = None,
                  progression: str | None = None) -> dict:
    """Esqueleto de plan por fase. No elige cargas: da rangos de RIR/RPE y huecos por categoría.
    Progresa UNA variable por semana; la última semana de un bloque de ≥4 es de descarga."""
    if phase not in PHASE_TEMPLATES:
        raise StrengthError(f"Fase desconocida. Opciones: {', '.join(PHASES)}")
    t = PHASE_TEMPLATES[phase]
    lo, hi = t["sesiones_semana"]
    spw = sessions_per_week if sessions_per_week is not None else hi
    avisos = []
    if not lo <= spw <= hi:
        avisos.append(f"{spw} sesiones/semana está fuera del rango típico de la fase ({lo}–{hi}).")
    var = progression or ("repeticiones" if phase == "adaptacion_anatomica" else "carga")
    if var not in PROGRESSION_VARIABLES:
        raise StrengthError(f"Variable de progresión desconocida. Opciones: {', '.join(PROGRESSION_VARIABLES)}")
    semanas = []
    for i in range(1, weeks + 1):
        deload = weeks >= 4 and i == weeks and phase not in ("descarga", "semana_competitiva")
        semanas.append({"semana": i, "tipo": "descarga" if deload else "carga",
                        "variable_que_progresa": None if deload or i == 1 else var,
                        "nota": "volumen −40 a −60 %" if deload else
                        ("semana base" if i == 1 else f"sube solo {var}; el resto igual")})
    return {"fase": phase, "parametros": t, "sesiones_semana": spw, "semanas": semanas,
            "huecos_por_categoria": {c: CATEGORIES[c] for c in t["foco"]},
            "reglas": ["No inventar 1RM ni kg: la carga se fija con RIR/RPE o con datos medidos del atleta.",
                       "No copiar el mismo peso a todos los atletas.",
                       "No subir varias variables a la vez sin justificación escrita del coach.",
                       "La fuerza no va el día antes de la sesión clave de resistencia (80/20 WOLFPACK).",
                       "Revisar molestias o lesiones conocidas antes de prescribir."],
            "avisos": avisos}
