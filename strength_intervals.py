"""Adaptador: sesión de fuerza WOLFPACK → evento de Intervals.icu (sin red, sin escribir).

Lo que Intervals.icu admite hoy para fuerza (verificado el 2026-12-03, ver
docs/STRENGTH_COACH.md): eventos y sesiones de librería de tipo WeightTraining
con descripción de texto. NO admite ejercicios, series, repeticiones ni kg en
la sesión planificada; su texto estructurado solo entiende pasos por tiempo, y
en Garmin esos pasos llegan sin ejercicios.

Por eso el adaptador produce un evento WeightTraining SIN pasos: título,
instrucciones legibles por bloque, la línea "Código MANADA: WP-STR-###" (con la
que MANADA abre la sesión completa) y el enlace, si está configurado.
Esto NO es una sincronización estructurada nativa, y así se informa.

La salida `session` tiene exactamente la forma que pide iv_upsert_workouts, que
ya aplica los 7 candados de escritura (confirm, MCP_SECRET, interruptor, lista
blanca, nombre esperado, fechas futuras, choques). No hay otro camino de escritura.
"""
from __future__ import annotations

import os
from datetime import date as _date

import strength_model as sm

BLOCK_TITLES = {
    "warmup": "Warm Up", "mobility": "Movilidad", "activation": "Activación", "core": "Core",
    "straight_sets": "Series", "superset": "Superset", "triset": "Triset", "circuit": "Circuito",
    "tabata": "Tabata", "emom": "EMOM", "amrap": "AMRAP", "max_strength": "Fuerza máxima",
    "strength_endurance": "Fuerza resistencia", "power": "Potencia", "cooldown": "Cool Down",
}

COMPATIBILITY = {
    "tipo_evento": "WeightTraining (soportado)",
    "pasos_estructurados": "no: Intervals no tiene ejercicios/series/reps/kg en el plan; va como texto",
    "reloj": "llega como entrenamiento de fuerza sin ejercicios; el detalle se ve en MANADA",
    "videos": "no se adjuntan en Intervals (sin carga de adjuntos por API); van en MANADA",
    "registro_series": "en MANADA; Intervals solo guarda kg_lifted total por actividad",
    "sincronizacion_nativa": False,
}


def _fmt_s(s: int | None) -> str:
    if not s:
        return ""
    m, r = divmod(int(s), 60)
    if m and r:
        return f"{m}′{r:02d}″"
    return f"{m} min" if m else f"{r}″"


def _dose(b: dict, p: dict) -> str:
    parts = []
    grouped = b.get("type") in sm.GROUPED
    sets = None if grouped else (p.get("sets") or 1)
    if p.get("reps"):
        parts.append(f"{sets} × {p['reps']}" if sets else f"{p['reps']} reps")
    elif p.get("reps_per_side"):
        parts.append(f"{sets} × {p['reps_per_side']} por lado" if sets else f"{p['reps_per_side']} por lado")
    elif p.get("duration_seconds"):
        parts.append(f"{sets} × {_fmt_s(p['duration_seconds'])}" if sets else _fmt_s(p["duration_seconds"]))
    elif p.get("distance_m"):
        parts.append(f"{sets} × {p['distance_m']:g} m" if sets else f"{p['distance_m']:g} m")
    if p.get("load_kg"):
        parts.append(f"{p['load_kg']:g} kg")
    elif p.get("percent_1rm"):
        parts.append(f"{p['percent_1rm']:g} % 1RM")
    if p.get("rir") is not None:
        parts.append(f"RIR {p['rir']}")
    elif p.get("rpe") is not None:
        parts.append(f"RPE {p['rpe']:g}")
    if p.get("tempo"):
        parts.append(f"tempo {p['tempo']}")
    if p.get("rest_seconds"):
        parts.append(f"pausa {_fmt_s(p['rest_seconds'])}")
    return " · ".join(parts)


def describe(w: dict, exercises: dict[str, dict], manada_url: str | None = None) -> str:
    """Texto para la descripción del evento. Ninguna línea empieza por '-' ni termina en 'Nx':
    así Intervals no lo interpreta como pasos de intervalos."""
    lines = [w["name"]]
    if w.get("objective"):
        lines.append(f"Objetivo: {w['objective']}")
    lines.append("")
    for b in sorted(w["blocks"], key=lambda x: x["order"]):
        head = f"{b['id']} · {b['name']}"
        meta = []
        if b.get("duration_seconds"):
            meta.append(_fmt_s(b["duration_seconds"]))
        if b.get("rounds"):
            meta.append(f"{b['rounds']} rondas")
        if b.get("work_seconds"):
            meta.append(f"trabajo {_fmt_s(b['work_seconds'])}")
        if b.get("rest_between_exercises_seconds"):
            meta.append(f"pausa {_fmt_s(b['rest_between_exercises_seconds'])} entre ejercicios")
        if b.get("rest_between_rounds_seconds"):
            meta.append(f"{_fmt_s(b['rest_between_rounds_seconds'])} entre rondas")
        lines.append(head + (" (" + " · ".join(meta) + ")" if meta else ""))
        if b.get("status") == "pendiente_recuperar":
            lines.append("• Contenido pendiente de definir por el coach.")
        for p in b.get("exercises") or []:
            ex = exercises.get(p["exercise_id"], {})
            name = ex.get("name_es") or p.get("name_snapshot") or p["exercise_id"]
            lines.append(f"• {p['label']} {name}: {_dose(b, p)}")
        if b.get("coach_notes"):
            lines.append(f"Nota: {b['coach_notes']}")
        lines.append("")
    if w.get("coach_notes"):
        lines += [f"Notas del coach: {w['coach_notes']}", ""]
    lines.append(f"Código MANADA: {w['workout_id']}")
    if manada_url:
        lines.append(f"Sesión completa, videos y registro de series: {manada_url}")
    else:
        lines.append("Sesión completa, videos y registro de series: app MANADA → Mi entreno.")
    return "\n".join(lines).strip()


def build_intervals_session(w: dict, on_date: str, exercises: dict[str, dict] | None = None,
                            allow_partial: bool = False, today: _date | None = None) -> dict:
    """Arma la sesión para iv_upsert_workouts. No escribe nada.

    publicable=False si la sesión no valida, si es una referencia parcial (salvo
    allow_partial=True, que deja aviso visible) o si la fecha es pasada."""
    exercises = exercises if exercises is not None else sm.load_exercises()
    val = sm.validate_workout(w, exercises)
    blockers = list(val["errors"])
    warnings = list(val["warnings"])
    if w.get("status") == "partial_reference" and not allow_partial:
        blockers.append("La sesión es una referencia parcial (faltan bloques). No se publica a atletas "
                        "hasta recuperarla completa; allow_partial=True solo para pruebas.")
    if w.get("status") == "borrador":
        warnings.append("La sesión está en borrador: requiere visto bueno del coach antes de publicar.")
    try:
        d = _date.fromisoformat(on_date)
        if today and d < today:
            blockers.append("Fecha pasada: no se publica hacia atrás.")
    except ValueError:
        blockers.append("Fecha inválida (YYYY-MM-DD).")
    base = os.environ.get("MANADA_STRENGTH_URL", "").rstrip("/")
    url = f"{base}/{w['workout_id']}" if base else None
    vol = sm.planned_volume(w, exercises)
    session = {"date": on_date, "type": "WeightTraining", "name": w["name"].upper(),
               "description": describe(w, exercises, url),
               "key": f"fuerza:{w['workout_id']}:{on_date}"}
    return {"publicable": not blockers, "bloqueos": blockers, "avisos": warnings,
            "session": session, "duracion_estimada_min": round(vol["duracion_estimada_s"] / 60)
            if vol["duracion_estimada_s"] else None,
            "compatibilidad": COMPATIBILITY,
            "siguiente_paso": "Para escribir: iv_upsert_workouts(athlete_id, expected_name, [session]) — "
                              "dry-run primero; escribir exige confirm=True, lista blanca y aprobación del CEO."}
