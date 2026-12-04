"""Herramientas MCP `st_*` del WOLFPACK Strength Coach (MANADA AI Coach).

Todas son de lectura, validación o simulación: ninguna escribe en Intervals.icu,
TrainingPeaks ni en la biblioteca. Para publicar una sesión en un calendario se
usa st_preview_intervals y luego iv_upsert_workouts, que ya tiene los candados
de escritura (dry-run por defecto, lista blanca, nombre esperado, fechas futuras).

Crear o cambiar ejercicios y sesiones: st_draft_exercise / st_validate_workout
devuelven el JSON validado y sin duplicados; se guarda por pull request en
strength/library (Railway no conserva archivos escritos en caliente). Cuando
MANADA tenga sus tablas de fuerza en Supabase, ese será el destino.

Correspondencia con las funciones pedidas (strength_*):
  list/search/create/update_exercise → st_list_exercises, st_search_exercises,
                                       st_get_exercise, st_draft_exercise
  list/create/validate_workout        → st_list_workouts, st_get_workout, st_validate_workout
  programa mensual                    → st_get_program
  analyze_progress                    → st_analyze_workout, st_compare_planned_vs_done,
                                       st_analyze_progress
  generate_plan                       → st_plan_template
  assign_workout / sync_intervals     → st_preview_intervals + iv_upsert_workouts
  get_athlete_history                 → pendiente de las tablas de MANADA (ver docs)
"""
from __future__ import annotations

import re
from typing import Any, Callable

import strength_intervals as si
import strength_model as sm


def _summary(e: dict) -> dict:
    return {"exercise_id": e["exercise_id"], "nombre": e["name_es"], "original": e["name_original"],
            "categorias": [f"{c} {sm.CATEGORIES[c]}" for c in e.get("categories") or []],
            "modo": e.get("default_mode"), "estado": e.get("validation_status"),
            "videos": len((e.get("media") or {}).get("video_ids") or [])}


def next_exercise_id(prefix: str, existing: dict[str, dict]) -> str:
    prefix = prefix.upper()
    if not re.match(r"^[A-Z]{2,5}$", prefix):
        raise sm.StrengthError("Prefijo inválido (2 a 5 letras, p. ej. CORE, MOB, LEG).")
    nums = [int(k.rsplit("-", 1)[1]) for k in existing if k.startswith(f"WP-{prefix}-")]
    return f"WP-{prefix}-{(max(nums) + 1) if nums else 1:03d}"


def register_strength_tools(mcp, loader: Callable[[], tuple[dict, dict, dict]] | None = None,
                            today: Callable | None = None) -> dict[str, Callable]:
    def load() -> tuple[dict, dict, dict]:
        if loader:
            return loader()[:3]
        return sm.load_exercises(), sm.load_workouts(), sm.load_media()

    def load_programs() -> dict:
        if loader:
            data = loader()
            return data[3] if len(data) > 3 else {}
        return sm.load_programs()

    tools: dict[str, Callable] = {}

    def tool(fn):
        tools[fn.__name__] = fn
        return mcp.tool()(fn)

    def _workout(workout_id: str | None, workout: dict | None, workouts: dict) -> dict:
        if workout:
            return workout
        if workout_id not in workouts:
            raise sm.StrengthError(f"No existe la sesión {workout_id}. Usa st_list_workouts.")
        return workouts[workout_id]

    @tool
    async def st_list_exercises(category: str | None = None, sport: str | None = None,
                                status: str | None = None) -> dict:
        """Biblioteca de ejercicios de fuerza WOLFPACK. Filtros: category (00–12), sport, status
        (por_validar, validado, obsoleto). Un ejercicio aparece en todas sus categorías sin duplicarse. Solo lectura."""
        ex, _, _ = load()
        rows = [e for e in ex.values()
                if (not category or category in (e.get("categories") or []))
                and (not sport or sport in (e.get("sports") or []))
                and (not status or e.get("validation_status") == status)]
        return {"fuente": "manada_biblioteca", "count": len(rows), "categorias": sm.CATEGORIES,
                "ejercicios": [_summary(e) for e in rows]}

    @tool
    async def st_search_exercises(query: str) -> dict:
        """Busca ejercicios por nombre (español, inglés, original o alias), músculo o patrón. Solo lectura."""
        ex, _, _ = load()
        q = sm.norm(query)
        hits = []
        for e in ex.values():
            hay = " ".join(sm.norm(x) for x in (e.get("name_es"), e.get("name_en"), e.get("name_original"),
                                                 e.get("primary_muscle"), e.get("movement_pattern"),
                                                 *(e.get("aliases") or []), *(e.get("tags") or [])) if x)
            if q and all(t in hay for t in q.split()):
                hits.append(_summary(e))
        return {"fuente": "manada_biblioteca", "query": query, "count": len(hits), "ejercicios": hits}

    @tool
    async def st_get_exercise(exercise_id: str) -> dict:
        """Ficha completa de un ejercicio con sus videos/imágenes resueltos. Solo lectura."""
        ex, _, media = load()
        if exercise_id not in ex:
            raise sm.StrengthError(f"No existe {exercise_id}.")
        e = dict(ex[exercise_id])
        ids = (e.get("media") or {}).get("video_ids", []) + (e.get("media") or {}).get("image_ids", [])
        e["media_resuelta"] = [media[i] for i in ids if i in media]
        e["media_faltante"] = [i for i in ids if i not in media]
        return e

    @tool
    async def st_draft_exercise(exercise: dict, prefix: str | None = None) -> dict:
        """Valida un ejercicio nuevo o editado y detecta duplicados por id o por nombre. Si falta
        exercise_id y das prefix (p. ej. CORE), propone el siguiente id libre. NO guarda: devuelve el
        JSON listo para revisión del coach y pull request en strength/library/exercises."""
        ex, _, _ = load()
        draft = dict(exercise)
        draft.setdefault("schema_version", sm.SCHEMA_VERSION)
        draft.setdefault("validation_status", "por_validar")
        if not draft.get("exercise_id") and prefix:
            draft["exercise_id"] = next_exercise_id(prefix, ex)
        is_update = draft.get("exercise_id") in ex
        errors = sm.validate_exercise(draft, None if is_update else ex)
        if is_update:
            errors += [e for e in sm.validate_exercise(draft, {k: v for k, v in ex.items()
                                                               if k != draft["exercise_id"]})
                       if e.startswith("posible duplicado")]
            if ex[draft["exercise_id"]].get("validation_status") == "validado":
                errors.append("El ejercicio está 'validado' (confirmado): no se sobrescribe. Marca el actual "
                              "como 'obsoleto' con superseded_by y crea uno nuevo, con visto bueno del CEO.")
        return {"valido": not errors, "errores": errors, "operacion": "actualizar" if is_update else "crear",
                "ejercicio": draft, "escrito": False,
                "siguiente_paso": "Revisión del coach → pull request en strength/library/exercises/."}

    @tool
    async def st_list_workouts() -> dict:
        """Sesiones de fuerza de la biblioteca, con estado y volumen planificado. Solo lectura."""
        ex, wk, _ = load()
        rows = []
        for w in wk.values():
            v = sm.planned_volume(w, ex)
            rows.append({"workout_id": w["workout_id"], "nombre": w["name"], "estado": w["status"],
                         "revision": w.get("review_status"), "bloques": len(w["blocks"]),
                         "series": v["totales"]["series"], "duracion_estimada_min": sm.duration_range_minutes(w),
                         "pendiente": (w.get("source") or {}).get("pending")})
        return {"fuente": "manada_biblioteca", "count": len(rows), "sesiones": rows}

    @tool
    async def st_get_workout(workout_id: str) -> dict:
        """Sesión completa (bloques y prescripciones) con nombres de ejercicios resueltos. Solo lectura."""
        ex, wk, _ = load()
        w = _workout(workout_id, None, wk)
        out = dict(w)
        out["ejercicios_resueltos"] = {p["exercise_id"]: ex.get(p["exercise_id"], {}).get("name_es")
                                       for b in w["blocks"] for p in b.get("exercises") or []}
        return out

    @tool
    async def st_get_program(program_id: str | None = None) -> dict:
        """Programas de fuerza (mesociclos): sesiones por semana y día, variable que progresa cada semana
        y duración estimada de cada sesión. Sin program_id, lista los programas. Solo lectura."""
        _, wk, _ = load()
        progs = load_programs()
        if not program_id:
            return {"count": len(progs), "programas": [{"program_id": p["program_id"], "nombre": p["name"],
                                                         "fase": p["phase"], "revision": p.get("review_status"),
                                                         "semanas": len(p["weeks"])} for p in progs.values()]}
        if program_id not in progs:
            raise sm.StrengthError(f"No existe el programa {program_id}.")
        p = progs[program_id]
        semanas = []
        for w in p["weeks"]:
            semanas.append({"semana": w["week"], "variable_que_progresa": w.get("variable_que_progresa"),
                            "nota": w.get("nota"),
                            "sesiones": [{"dia": s["day"], "workout_id": s["workout_id"],
                                          "nombre": wk.get(s["workout_id"], {}).get("name"),
                                          "duracion_estimada_min": sm.duration_range_minutes(wk[s["workout_id"]])
                                          if s["workout_id"] in wk else None} for s in w["sessions"]]})
        return {"program_id": program_id, "nombre": p["name"], "fase": p["phase"], "revision": p.get("review_status"),
                "material": p.get("equipment"), "minutos_objetivo": p.get("target_minutes"), "semanas": semanas,
                "errores": sm.validate_program(p, wk),
                "nota": "Duración estimada con 3–4 s por repetición; no es un dato medido."}

    @tool
    async def st_validate_workout(workout: dict) -> dict:
        """Valida una sesión (nueva o editada) contra el esquema y las reglas WOLFPACK: series vs rondas,
        ejercicios existentes, dosis, coherencia RPE/RIR, bloques pendientes. No guarda nada."""
        ex, wk, _ = load()
        res = sm.validate_workout(workout, ex)
        wid = workout.get("workout_id")
        if wid in wk and wk[wid].get("review_status") == "CONFIRMED":
            res["warnings"].append(f"{wid} está CONFIRMED: no se sobrescribe; proponer SUPERSEDED con una nueva.")
        res["volumen_planificado"] = sm.planned_volume(workout, ex)["totales"] if res["valid"] else None
        return res

    @tool
    async def st_analyze_workout(workout_id: str | None = None, workout: dict | None = None) -> dict:
        """Volumen planificado: series por grupo muscular, patrón y categoría, repeticiones, tiempo,
        tonelaje (solo con kg explícitos) y duración estimada. Compara con las cifras de la fuente. Solo cálculo."""
        ex, wk, _ = load()
        w = _workout(workout_id, workout, wk)
        res = sm.planned_volume(w, ex)
        res["fuente"] = "manada_calculado"
        declared = (w.get("source") or {}).get("declared_metrics")
        if declared:
            res["cifras_de_la_fuente"] = declared
            res["nota_fuente"] = ("Las cifras de la fuente incluyen bloques que aún no se recuperaron."
                                  if w.get("status") == "partial_reference" else None)
        return res

    @tool
    async def st_compare_planned_vs_done(workout_id: str, executed: dict) -> dict:
        """Compara la sesión planificada con lo registrado por el atleta (formato executed_sessions[] de
        athlete-strength.schema.json: sets con label, exercise_id, set_index, completed, reps, kg, RPE/RIR)."""
        ex, wk, _ = load()
        res = sm.compare_planned_vs_done(_workout(workout_id, None, wk), executed, ex)
        res["fuente"] = "manada_calculado"
        return res

    @tool
    async def st_analyze_progress(sessions: list[dict]) -> dict:
        """Evolución por ejercicio (kg máximos, tonelaje, series) a partir de sesiones ejecutadas.
        No estima 1RM ni completa datos faltantes. Solo cálculo."""
        res = sm.progress_by_exercise(sessions)
        res["fuente"] = "manada_calculado"
        return res

    @tool
    async def st_plan_template(phase: str, weeks: int = 4, sessions_per_week: int | None = None,
                               progression: str | None = None) -> dict:
        """Esqueleto de periodización por fase (adaptacion_anatomica, desarrollo_fuerza, fuerza_maxima,
        transferencia, mantenimiento, descarga, semana_competitiva, recuperacion_post_competencia):
        rangos de series/reps/RIR/RPE, huecos por categoría y una sola variable de progresión por semana.
        No asigna kg ni atletas."""
        return sm.plan_template(phase, weeks, sessions_per_week, progression)

    @tool
    async def st_preview_intervals(workout_id: str, date: str, allow_partial: bool = False) -> dict:
        """Simula cómo quedaría la sesión en Intervals.icu (evento WeightTraining con instrucciones de texto
        y Código MANADA). No escribe: devuelve `session` para iv_upsert_workouts (dry-run primero) y la
        tabla de compatibilidad. Las referencias parciales quedan bloqueadas salvo allow_partial=True."""
        ex, wk, _ = load()
        return si.build_intervals_session(_workout(workout_id, None, wk), date, ex, allow_partial,
                                          today() if today else None)

    return tools
