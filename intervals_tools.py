"""Intervals.icu para MANADA AI Coach — lectura, análisis y escritura protegida.

Se registra en server.py con `register_intervals_tools(mcp)`.

Credenciales (variables de Railway, servicio `web`; nunca en el código):
  INTERVALS_API_KEY        llave de la cuenta coach (Settings → Developer Settings)
Escritura (todas obligatorias, apagadas por defecto):
  MCP_SECRET               mismo candado que la edición de TrainingPeaks
  INTERVALS_WRITE_ENABLED  "1" para permitir escribir
  Atletas: se puede escribir en el calendario de cualquier atleta conectado a la cuenta
  coach en Intervals (aceptó la solicitud de coach) y en el de la propia cuenta coach.
  INTERVALS_WRITE_ATHLETES ids autorizados además de esos (opcional, p. ej. "i123,i456")
  INTERVALS_WRITE_EXCLUDE  ids en cuyos calendarios NUNCA se escribe (opcional)

Reglas de seguridad de las herramientas que escriben:
  - dry-run por defecto: sin confirm=True solo muestran lo que harían.
  - identidad: expected_name debe coincidir con el nombre del perfil en Intervals.
  - nunca tocan fechas anteriores a hoy (hora Colombia): no se altera el histórico.
  - upsert con external_id estable (wp:...): repetir no duplica.
  - borrar exige confirm_delete=True y solo sesiones futuras.
  - después de escribir, se relee el calendario y se reporta la verificación.
"""
from __future__ import annotations

import asyncio
import os
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable

import httpx

import intervals_analysis as ana
import weekly_review as wr
import plan_apply as pa
import season_plan as sp
import wolfpack_blocks as wb

BASE = "https://intervals.icu/api/v1"
BOGOTA = timezone(timedelta(hours=-5))  # Colombia no tiene horario de verano


def today_bogota() -> date:
    return datetime.now(BOGOTA).date()


class IntervalsError(RuntimeError):
    pass


def make_client() -> httpx.AsyncClient:
    key = os.environ.get("INTERVALS_API_KEY")
    if not key:
        raise IntervalsError("Falta INTERVALS_API_KEY en Railway.")
    return httpx.AsyncClient(base_url=BASE, timeout=30, auth=httpx.BasicAuth("API_KEY", key))


async def _call(client: httpx.AsyncClient, method: str, path: str, **kw) -> Any:
    try:
        r = await client.request(method, path, **kw)
    except httpx.HTTPError as e:
        raise IntervalsError(f"No se pudo conectar a Intervals.icu: {type(e).__name__}") from e
    if r.status_code == 401:
        raise IntervalsError("401: la API key no es válida.")
    if r.status_code == 403:
        raise IntervalsError("403: sin permiso sobre ese atleta (¿aceptó la solicitud de coach?).")
    if r.status_code == 404:
        raise IntervalsError(f"404: no existe {path.split('?')[0]}.")
    if r.status_code >= 400:
        raise IntervalsError(f"HTTP {r.status_code} en {method} {path.split('?')[0]}: {r.text[:300]}")
    return r.json() if r.content else None


def _norm(s: str | None) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", s.lower()).strip()


def name_matches(expected: str, actual: str | None) -> bool:
    """Todas las palabras de `expected` (mín. 2) deben estar en el nombre real."""
    if _norm(expected) and _norm(expected) == _norm(actual):
        return True  # nombre idéntico, aunque sea de una sola palabra (p. ej. "kelamartinez")
    exp = [t for t in _norm(expected).split() if len(t) > 1]
    act = set(_norm(actual).split())
    return len(exp) >= 2 and all(t in act for t in exp)


def _aid(athlete_id: str) -> str:
    a = str(athlete_id).strip()
    return f"i{a}" if a.isdigit() and a != "0" else a


def _ids(var: str) -> set[str]:
    return {_aid(x) for x in os.environ.get(var, "").split(",") if x.strip()}


async def coach_athlete_ids(c: httpx.AsyncClient) -> set[str]:
    """Atletas conectados a la cuenta coach en Intervals, más la propia cuenta coach.
    Si Intervals no responde, devuelve vacío: solo quedan los ids de INTERVALS_WRITE_ATHLETES."""
    ids: set[str] = set()
    try:
        me = await _call(c, "GET", "/athlete/0")
        if me and me.get("id"):
            ids.add(_aid(me["id"]))
        rows = await _call(c, "GET", "/athlete/0/athlete-summary.json") or []
        for r in rows if isinstance(rows, list) else []:
            if r.get("athlete_id") or r.get("id"):
                ids.add(_aid(r.get("athlete_id") or r.get("id")))
    except Exception:  # cerrado ante cualquier fallo: no se autoriza a nadie extra
        return set()
    return ids


def write_blockers(confirm: bool, athlete_id: str | None = None,
                   coach_ids: set[str] | None = None) -> list[str]:
    reasons = []
    if not confirm:
        reasons.append("confirm=False: solo simulación")
    if not os.environ.get("MCP_SECRET"):
        reasons.append("falta MCP_SECRET en Railway")
    if os.environ.get("INTERVALS_WRITE_ENABLED") != "1":
        reasons.append("INTERVALS_WRITE_ENABLED no está en 1 en Railway")
    if not os.environ.get("INTERVALS_API_KEY"):
        reasons.append("falta INTERVALS_API_KEY en Railway")
    if athlete_id is not None:
        aid = _aid(athlete_id)
        if aid in _ids("INTERVALS_WRITE_EXCLUDE"):
            reasons.append(f"el atleta {aid} está excluido (INTERVALS_WRITE_EXCLUDE)")
        elif aid not in _ids("INTERVALS_WRITE_ATHLETES") | (coach_ids or set()):
            reasons.append(f"el atleta {aid} no está conectado a la cuenta coach en Intervals "
                           "(debe aceptar la solicitud de coach)")
    return reasons


def _future_only(events: list[dict], today: date) -> list[str]:
    return [e.get("start_date_local", "")[:10] for e in events
            if e.get("start_date_local", "")[:10] < today.isoformat()]


def _summ_event(e: dict) -> dict:
    doc = e.get("workout_doc") or {}
    return {"id": e.get("id"), "fecha": (e.get("start_date_local") or "")[:10],
            "categoria": e.get("category"), "tipo": e.get("type"), "nombre": e.get("name"),
            "external_id": e.get("external_id"), "duracion_min": round((e.get("moving_time") or doc.get("duration") or 0) / 60) or None,
            "carga": e.get("icu_training_load"), "pasos_estructurados": len(doc.get("steps") or [])}


def register_intervals_tools(mcp, client_factory: Callable[[], httpx.AsyncClient] | None = None,
                             today: Callable[[], date] = today_bogota) -> dict[str, Callable]:
    factory = client_factory or make_client
    tools: dict[str, Callable] = {}

    def tool(fn):
        tools[fn.__name__] = fn
        return mcp.tool()(fn)

    async def get(path: str, **params) -> Any:
        async with factory() as c:
            return await _call(c, "GET", path, params={k: v for k, v in params.items() if v is not None})

    async def check_identity(c: httpx.AsyncClient, athlete_id: str, expected_name: str) -> dict:
        prof = await _call(c, "GET", f"/athlete/{_aid(athlete_id)}")
        if not name_matches(expected_name, prof.get("name")):
            raise IntervalsError(f"Identidad no coincide: se esperaba '{expected_name}' y el perfil "
                                 f"{_aid(athlete_id)} es '{prof.get('name')}'. No se escribe nada.")
        return prof

    async def verify(c: httpx.AsyncClient, athlete_id: str, sent: list[dict]) -> dict:
        days = sorted(e["start_date_local"][:10] for e in sent)
        got = await _call(c, "GET", f"/athlete/{_aid(athlete_id)}/events",
                          params={"oldest": days[0], "newest": days[-1]})
        by_ext = {e.get("external_id"): e for e in got or [] if e.get("external_id")}
        rows = []
        for s in sent:
            e = by_ext.get(s["external_id"])
            ok = bool(e) and (e.get("start_date_local") or "")[:10] == s["start_date_local"][:10]
            steps = len(((e or {}).get("workout_doc") or {}).get("steps") or [])
            needs_steps = s["type"] != "WeightTraining" and s.get("category", "WORKOUT") == "WORKOUT"
            row = {"fecha": s["start_date_local"][:10], "nombre": s["name"], "en_calendario": ok,
                   "pasos_estructurados": steps,
                   "estructura_ok": (steps > 0) if needs_steps else True}
            if s.get("category") == "TARGET":  # la meta semanal debe volver con los mismos números
                row["meta_ok"] = all((e or {}).get(k) == s[k] for k in ("load_target", "time_target") if k in s)
                row["estructura_ok"] = row["meta_ok"]
            rows.append(row)
        return {"todas_ok": all(r["en_calendario"] and r["estructura_ok"] for r in rows), "detalle": rows}

    # ------------------------------------------------------------------ estado
    @tool
    async def iv_status() -> dict:
        """Estado del conector Intervals.icu: llave, cuenta coach e interruptores de escritura. Solo lectura."""
        out = {"api_key": bool(os.environ.get("INTERVALS_API_KEY")),
               "escritura_bloqueada_por": write_blockers(True) or None,
               "atletas_autorizados_escritura": "los conectados a la cuenta coach en Intervals",
               "autorizados_extra": sorted(_ids("INTERVALS_WRITE_ATHLETES")),
               "excluidos": sorted(_ids("INTERVALS_WRITE_EXCLUDE"))}
        if out["api_key"]:
            me = await get("/athlete/0")
            out["cuenta"] = {"id": me.get("id"), "nombre": me.get("name")}
        return out

    # ------------------------------------------------------------------ atletas
    @tool
    async def iv_list_athletes(query: str | None = None) -> dict:
        """Atletas que la cuenta coach puede ver en Intervals (id y nombre). `query` filtra por nombre."""
        rows = await get("/athlete/0/athlete-summary.json") or []
        seen: dict[str, dict] = {}
        for r in rows if isinstance(rows, list) else []:
            aid = r.get("athlete_id") or r.get("id")
            name = r.get("athlete_name") or r.get("name")
            if aid and aid not in seen:
                seen[aid] = {"id": aid, "nombre": name}
        out = list(seen.values())
        if query:
            q = _norm(query).split()
            out = [a for a in out if all(t in _norm(a["nombre"]) for t in q)]
        return {"count": len(out), "atletas": out, "fuente": ana.FUENTE_IV}

    @tool
    async def iv_get_athlete(athlete_id: str) -> dict:
        """Perfil deportivo de un atleta: nombre, deportes y umbrales/zonas (FTP, LTHR, FC máx,
        ritmo umbral). No devuelve email, fecha de nacimiento ni peso. Solo lectura."""
        p = await get(f"/athlete/{_aid(athlete_id)}")
        settings = []
        for s in p.get("sportSettings") or []:
            settings.append({k: s.get(k) for k in ("types", "ftp", "indoor_ftp", "lthr", "max_hr",
                                                    "threshold_pace", "pace_units", "hr_zones",
                                                    "power_zones", "pace_zones", "hr_zone_names")
                             if s.get(k) is not None})
        return {"id": p.get("id"), "nombre": p.get("name"), "lectura_permitida": True,
                "zonas_y_umbrales": settings, "fuente": ana.FUENTE_IV,
                "nota": "El permiso de escritura solo se comprueba al escribir (dry-run primero)."}

    # ------------------------------------------------------------------ análisis
    @tool
    async def iv_get_activities(athlete_id: str, oldest: str, newest: str) -> dict:
        """Actividades realizadas (YYYY-MM-DD): duración, distancia, carga, FC, potencia, cadencia,
        tiempo en zonas y distribución 80/20 del periodo. Solo lectura."""
        rows = await get(f"/athlete/{_aid(athlete_id)}/activities", oldest=oldest, newest=newest) or []
        out, hr_total = [], []
        for r in rows:
            z = r.get("icu_hr_zone_times")
            if isinstance(z, list) and z and isinstance(z[0], (int, float)):
                hr_total = [a + b for a, b in zip(hr_total, z)] if hr_total else list(z)
            out.append({"id": r.get("id"), "fecha": (r.get("start_date_local") or "")[:10],
                        "tipo": r.get("type"), "nombre": r.get("name"),
                        "min": round((r.get("moving_time") or 0) / 60),
                        "km": round((r.get("distance") or 0) / 1000, 2),
                        "carga": r.get("icu_training_load"), "fc_media": r.get("average_heartrate"),
                        "potencia_media": r.get("icu_average_watts"), "cadencia_media": r.get("average_cadence"),
                        "rpe": r.get("icu_rpe"), "zonas_fc_seg": z})
        return {"count": len(out), "actividades": out, "fuente": ana.FUENTE_IV,
                "distribucion_80_20": ana.intensity_distribution(hr_total) if hr_total else None}

    @tool
    async def iv_analyze_activity(activity_id: str) -> dict:
        """Series de una actividad (FC, potencia, velocidad, cadencia): resumen y desacople aeróbico
        calculado por MANADA. No devuelve las series completas. Solo lectura."""
        streams = await get(f"/activity/{activity_id}/streams.json",
                            types="heartrate,watts,velocity_smooth,cadence") or []
        data = {s.get("type"): s.get("data") or [] for s in streams if isinstance(s, dict)}
        resumen = {}
        for k, v in data.items():
            vals = [x for x in v if isinstance(x, (int, float)) and x > 0]
            if vals:
                resumen[k] = {"media": round(sum(vals) / len(vals), 2), "max": max(vals), "puntos": len(v)}
        out_series = data.get("watts") if any(data.get("watts") or []) else data.get("velocity_smooth")
        dec = (ana.aerobic_decoupling(out_series, data["heartrate"])
               if out_series and data.get("heartrate") else
               {"ok": False, "motivo": "faltan FC o potencia/velocidad", "fuente": ana.FUENTE_MANADA})
        return {"actividad": activity_id, "resumen_series": resumen, "fuente_series": ana.FUENTE_IV,
                "desacople_aerobico": dec}

    @tool
    async def iv_get_curves(athlete_id: str, kind: str = "pace", sport: str = "Run", curves: str = "84d") -> dict:
        """Curva de mejores esfuerzos: kind = power | pace | hr; curves = ventana (p. ej. 84d, 1y).
        Devuelve la respuesta de Intervals sin recalcular. Solo lectura."""
        if kind not in ("power", "pace", "hr"):
            raise IntervalsError("kind debe ser power, pace o hr")
        data = await get(f"/athlete/{_aid(athlete_id)}/{kind}-curves.json", type=sport, curves=curves)
        return {"kind": kind, "sport": sport, "ventana": curves, "datos": data, "fuente": ana.FUENTE_IV}

    @tool
    async def iv_critical_speed(athlete_id: str, curves: str = "84d") -> dict:
        """Estima velocidad crítica de carrera (MANADA) con la curva de ritmo de Intervals.
        Si no hay esfuerzos máximos suficientes entre 2 y 30 min, no da número."""
        data = await get(f"/athlete/{_aid(athlete_id)}/pace-curves.json", type="Run", curves=curves)
        efforts = []
        for c in (data or {}).get("list") or []:
            dist, secs = c.get("distance") or [], c.get("values") or c.get("secs") or []
            efforts += [{"secs": s, "meters": d} for d, s in zip(dist, secs) if d and s]
        res = ana.critical_speed(efforts)
        res["ventana"] = curves
        return res

    @tool
    async def iv_get_load(athlete_id: str, oldest: str, newest: str) -> dict:
        """Carga, fatiga y forma (CTL/ATL/TSB de Intervals) y recuperación (HRV, FC reposo, sueño)."""
        rows = await get(f"/athlete/{_aid(athlete_id)}/wellness", oldest=oldest, newest=newest) or []
        days = [{"fecha": w.get("id"), "ctl": w.get("ctl"), "atl": w.get("atl"), "hrv": w.get("hrv"),
                 "fc_reposo": w.get("restingHR"),
                 "sueno_h": round(w["sleepSecs"] / 3600, 1) if w.get("sleepSecs") else None}
                for w in rows]
        return {"ultimo": ana.summarize_load(rows), "dias": days, "fuente": ana.FUENTE_IV}

    @tool
    async def iv_get_calendar(athlete_id: str, oldest: str, newest: str) -> dict:
        """Calendario del atleta (sesiones, carreras, notas) entre dos fechas. Solo lectura."""
        rows = await get(f"/athlete/{_aid(athlete_id)}/events", oldest=oldest, newest=newest) or []
        return {"count": len(rows), "eventos": [_summ_event(e) for e in rows], "fuente": ana.FUENTE_IV}

    @tool
    async def iv_compare_planned_vs_done(athlete_id: str, oldest: str, newest: str) -> dict:
        """Planificado vs ejecutado por día y deporte, con semáforo de cumplimiento (MANADA)."""
        async with factory() as c:
            ev = await _call(c, "GET", f"/athlete/{_aid(athlete_id)}/events",
                             params={"oldest": oldest, "newest": newest}) or []
            ac = await _call(c, "GET", f"/athlete/{_aid(athlete_id)}/activities",
                             params={"oldest": oldest, "newest": newest}) or []
        return ana.compare_planned_vs_done(ev, ac, today())

    @tool
    async def iv_review_training_week(athlete_id: str, expected_name: str, week_monday: str,
                                      phase: str, available_hours: float,
                                      objective: str, context: str = "",
                                      easy_hr_zones: dict[str, int] | None = None,
                                      changes: list[dict[str, Any]] | None = None) -> dict:
        """Audita y prepara el ajuste semanal en Intervals. Solo lectura.
        Primero llama sin changes; revisa datos, umbrales, disponibilidad, carreras y calendario.
        80/20: usa minutos, por deporte. easy_hr_zones indica cuántas zonas iniciales de FC son fáciles
        en el esquema verificado del atleta; deja vacío si el corte (incluida Zona X) es desconocido.
        Conserva taper, progresión y sesiones clave; ante fatiga reduce calidad y revisa la tolerancia.
        Para un estímulo noruego usa umbral controlado por defecto una vez en el día. Sin lactato,
        guía por RPE y estabilidad de ritmo o potencia, y reduce dosis si pierde estabilidad.
        Luego pasa changes con fecha, sesion_biblioteca_id, motivo, evento_original_id opcional,
        calidad_original_min y calidad_propuesta_min si se calcularon con zonas verificadas.
        Verifica los choques y muestra el original, la propuesta y sus diferencias para aprobación."""
        start = wr.monday(week_monday)
        now = today()
        if start + timedelta(days=6) < now:
            raise ValueError("La semana objetivo ya pasó.")
        if not 0 < available_hours <= 168 or not phase.strip() or not objective.strip():
            raise ValueError("Indica fase, objetivo y horas disponibles.")
        if any(cut < 1 for cut in (easy_hr_zones or {}).values()):
            raise ValueError("Indica un número positivo de zonas fáciles por deporte.")
        aid = _aid(athlete_id)
        async with factory() as c:
            await check_identity(c, aid, expected_name)
        oldest = start - timedelta(weeks=4)
        end = start + timedelta(days=27)
        cutoff = min(now - timedelta(days=1), start + timedelta(days=6))
        calendar, profile = await asyncio.gather(
            get(f"/athlete/{aid}/events", oldest=str(oldest), newest=str(end)),
            iv_get_athlete(aid),
        )
        activities = await get(f"/athlete/{aid}/activities", oldest=str(oldest), newest=str(cutoff)) if cutoff >= oldest else []
        calendar, activities = calendar or [], activities or []
        prior = [e for e in calendar if str(oldest) <= (e.get("start_date_local") or "")[:10] <= str(cutoff)]
        target = [e for e in calendar if str(start) <= (e.get("start_date_local") or "")[:10] < str(start + timedelta(days=7))]
        library = {}
        if changes:
            folders = await get("/athlete/0/folders") or []
            library = {w["id"]: w for f in folders for w in f.get("children") or [] if "id" in w}
        return {
            "athlete": profile, "semana": str(start), "fase": phase, "objetivo": objective,
            "horas_disponibles": available_hours, "contexto_coach": context,
            "revisado_hasta": str(cutoff) if cutoff >= oldest else None,
            "plan_vs_ejecucion": ana.compare_planned_vs_done(prior, activities, now),
            "registro_rpe": [{"fecha": a.get("start_date_local"), "tipo": a.get("type"),
                              "rpe": a["icu_rpe"]} for a in activities if a.get("icu_rpe") is not None],
            "tiempo_en_zonas_fc_por_deporte": wr.actual_intensity(activities, easy_hr_zones or {}),
            "corte_zonas_fc": easy_hr_zones or {},
            "calendario_desde_semana_objetivo": [_summ_event(e) for e in calendar
                                                 if (e.get("start_date_local") or "")[:10] >= str(start)],
            "ajustes_propuestos": wr.preview(changes or [], target, library, start, now),
            "write_performed": False,
        }

    @tool
    async def iv_race_history(athlete_id: str, oldest: str, newest: str) -> dict:
        """Competencias del calendario (RACE_A/B/C) y actividades marcadas como carrera. Solo lectura."""
        async with factory() as c:
            ev = await _call(c, "GET", f"/athlete/{_aid(athlete_id)}/events",
                             params={"oldest": oldest, "newest": newest}) or []
            ac = await _call(c, "GET", f"/athlete/{_aid(athlete_id)}/activities",
                             params={"oldest": oldest, "newest": newest}) or []
        races = [_summ_event(e) for e in ev if str(e.get("category", "")).startswith("RACE")]
        done = [{"fecha": (a.get("start_date_local") or "")[:10], "nombre": a.get("name"),
                 "tipo": a.get("type"), "min": round((a.get("moving_time") or 0) / 60),
                 "km": round((a.get("distance") or 0) / 1000, 2)} for a in ac if a.get("race")]
        return {"carreras_calendario": races, "actividades_carrera": done, "fuente": ana.FUENTE_IV}

    @tool
    async def iv_list_library() -> dict:
        """Carpetas y planes de la librería de la cuenta coach, con número de sesiones. Solo lectura."""
        rows = await get("/athlete/0/folders") or []
        return {"count": len(rows), "carpetas": [
            {"id": f.get("id"), "nombre": f.get("name"), "tipo": f.get("type"),
             "sesiones": len(f.get("children") or [])} for f in rows]}

    # ------------------------------------------------------------------ bloques
    @tool
    async def iv_list_blocks() -> dict:
        """Bloques WOLFPACK disponibles para publicar, con su resumen semanal (sin red)."""
        return {"bloques": [wb.block_checks(k) for k in wb.BLOCKS]}

    @tool
    async def iv_preview_block(block_key: str, start_monday: str, athlete_id: str = "PREVIEW") -> dict:
        """Previsualiza un bloque: sesiones con fecha, texto estructurado y chequeos 80/20.
        Si athlete_id es real, también busca choques con sesiones ya existentes. No escribe."""
        events = wb.build_events(block_key, start_monday, _aid(athlete_id))
        out: dict[str, Any] = {"dry_run": True, "write_performed": False,
                               "chequeos": wb.block_checks(block_key), "sesiones": events}
        if athlete_id != "PREVIEW":
            existing = await get(f"/athlete/{_aid(athlete_id)}/events",
                                 oldest=events[0]["start_date_local"][:10],
                                 newest=events[-1]["start_date_local"][:10]) or []
            ours = {e["external_id"] for e in events}
            out["choques"] = [_summ_event(e) for e in existing
                              if e.get("category") == "WORKOUT" and e.get("external_id") not in ours
                              and any(e.get("start_date_local", "")[:10] == n["start_date_local"][:10]
                                      and e.get("type") == n["type"] for n in events)]
        return out

    async def _upsert(athlete_id: str, expected_name: str, events: list[dict], confirm: bool,
                      allow_conflicts: bool = False, min_date: date | None = None) -> dict:
        past = _future_only(events, min_date or today())
        if past:
            return {"write_performed": False, "error": f"Fechas pasadas no permitidas: {sorted(set(past))}"}
        async with factory() as c:
            blockers = write_blockers(confirm, athlete_id, await coach_athlete_ids(c))
            prof = await check_identity(c, athlete_id, expected_name)
            days = sorted(e["start_date_local"][:10] for e in events)
            existing = await _call(c, "GET", f"/athlete/{_aid(athlete_id)}/events",
                                   params={"oldest": days[0], "newest": days[-1]}) or []
            ours = {e["external_id"] for e in events}
            conflicts = [_summ_event(e) for e in existing
                         if e.get("category") == "WORKOUT" and e.get("external_id") not in ours
                         and any(e.get("start_date_local", "")[:10] == n["start_date_local"][:10]
                                 and e.get("type") == n["type"] for n in events)]
            already = [e.get("external_id") for e in existing if e.get("external_id") in ours]
            base = {"atleta": {"id": prof.get("id"), "nombre": prof.get("name")},
                    "a_crear": len(events) - len(already), "a_actualizar": len(already),
                    "choques_con_sesiones_existentes": conflicts}
            if conflicts and not allow_conflicts:
                blockers = blockers + ["hay sesiones del mismo deporte ese día que no son de este bloque "
                                       "(revisar o pasar allow_conflicts=True)"]
            if blockers:
                return {**base, "dry_run": True, "write_performed": False, "bloqueado_por": blockers,
                        "muestra": events[:3]}
            res = await _call(c, "POST", f"/athlete/{_aid(athlete_id)}/events/bulk",
                              params={"upsert": "true"}, json=events)
            ver = await verify(c, athlete_id, events)
        return {**base, "dry_run": False, "write_performed": True,
                "respuesta_intervals": len(res) if isinstance(res, list) else None, "verificacion": ver}

    @tool
    async def iv_publish_block(block_key: str, start_monday: str, athlete_id: str, expected_name: str,
                               confirm: bool = False, allow_conflicts: bool = False) -> dict:
        """Publica un bloque WOLFPACK en el calendario de un atleta. Dry-run salvo confirm=True.
        Verifica identidad (expected_name), atleta conectado a la cuenta coach, fechas futuras y choques; luego relee y verifica."""
        events = wb.build_events(block_key, start_monday, _aid(athlete_id))
        return await _upsert(athlete_id, expected_name, events, confirm, allow_conflicts)

    @tool
    async def iv_upsert_workouts(athlete_id: str, expected_name: str, sessions: list[dict],
                                 confirm: bool = False) -> dict:
        """Crea o actualiza sesiones sueltas. Cada sesión: date (YYYY-MM-DD), type (Run, Ride, Swim,
        WeightTraining...), name, description (texto estructurado de Intervals) y key (identificador
        estable propio). Dry-run salvo confirm=True; mismas protecciones que iv_publish_block."""
        events = []
        for s in sessions:
            if not s.get("key"):
                raise IntervalsError("Cada sesión necesita 'key' (identificador estable) para no duplicar.")
            events.append({"category": "WORKOUT", "start_date_local": f"{s['date']}T00:00:00",
                           "type": s["type"], "name": s["name"], "description": s.get("description", ""),
                           "external_id": f"wp:{_aid(athlete_id)}:manual:{s['key']}"})
        return await _upsert(athlete_id, expected_name, events, confirm)

    @tool
    async def iv_add_note(athlete_id: str, expected_name: str, date: str, title: str, text: str,
                          confirm: bool = False) -> dict:
        """Crea un evento informativo (NOTE) en el calendario. Dry-run salvo confirm=True."""
        ev = [{"category": "NOTE", "start_date_local": f"{date}T00:00:00", "type": "Note", "name": title,
               "description": text, "external_id": f"wp:{_aid(athlete_id)}:nota:{date}:{_norm(title)[:40]}"}]
        if date < today().isoformat():
            return {"write_performed": False, "error": "Fecha pasada no permitida"}
        async with factory() as c:
            blockers = write_blockers(confirm, athlete_id, await coach_athlete_ids(c))
            await check_identity(c, athlete_id, expected_name)
            if blockers:
                return {"dry_run": True, "write_performed": False, "bloqueado_por": blockers, "nota": ev[0]}
            await _call(c, "POST", f"/athlete/{_aid(athlete_id)}/events/bulk", params={"upsert": "true"}, json=ev)
        return {"write_performed": True, "nota": ev[0]}

    @tool
    async def iv_upsert_season(athlete_id: str, expected_name: str, season: str, races: list[dict],
                               phases: list[dict], weeks: list[dict], max_subida_pct: float = 5.0,
                               confirm: bool = False) -> dict:
        """Crea o actualiza la TEMPORADA de un atleta en su calendario de Intervals (lo que muestra
        Planificación / Training Timeline): carreras A/B/C, notas de fase y metas semanales
        (load_target en TSS y time_target en horas). Dry-run salvo confirm=True.
        races:  [{date, name, priority A|B|C, type?: 5K|10K|21K|42K|70.3|5150..., goal?}]
        phases: [{code, name, start, end, notes?}]
        weeks:  [{monday, phase, load (TSS), hours, focus, descarga?: true}]  (monday = lunes)
        season: clave corta de la temporada, p. ej. 'p27'; repetir la llamada no duplica.
        Avisa (no bloquea) si una semana sube más de max_subida_pct (5 % por defecto) sobre la
        última semana normal. Si ya hay una carrera ese día en el calendario, no la duplica."""
        aid = _aid(athlete_id)
        built = sp.build_season(aid, season, races, phases, weeks, today(), max_subida_pct)
        events = built["events"]
        this_monday = sp.monday_of(today())
        days = sorted(e["start_date_local"][:10] for e in events)
        async with factory() as c:
            existing = await _call(c, "GET", f"/athlete/{aid}/events",
                                   params={"oldest": days[0], "newest": days[-1]}) or []
        ours = {e["external_id"] for e in events}
        race_days = {(e.get("start_date_local") or "")[:10] for e in existing
                     if str(e.get("category", "")).startswith("RACE") and e.get("external_id") not in ours}
        omitidas = [e["name"] for e in events if e["category"].startswith("RACE")
                    and e["start_date_local"][:10] in race_days]
        events = [e for e in events if e["name"] not in omitidas]
        res = await _upsert(aid, expected_name, events, confirm, min_date=this_monday)
        return {"temporada": season, "resumen": built["resumen"], "avisos_progresion": built["avisos"],
                "carreras_ya_existentes_no_duplicadas": omitidas, **res}

    @tool
    async def iv_reschedule(athlete_id: str, expected_name: str, event_id: int, new_date: str,
                            confirm: bool = False) -> dict:
        """Mueve una sesión planificada futura a otra fecha futura. Dry-run salvo confirm=True."""
        t = today().isoformat()
        if new_date < t:
            return {"write_performed": False, "error": "La nueva fecha es pasada"}
        async with factory() as c:
            blockers = write_blockers(confirm, athlete_id, await coach_athlete_ids(c))
            await check_identity(c, athlete_id, expected_name)
            ev = await _call(c, "GET", f"/athlete/{_aid(athlete_id)}/events/{event_id}")
            if (ev.get("start_date_local") or "")[:10] < t:
                return {"write_performed": False, "error": "La sesión ya pasó: no se modifica el histórico"}
            if blockers:
                return {"dry_run": True, "write_performed": False, "bloqueado_por": blockers,
                        "sesion": _summ_event(ev), "nueva_fecha": new_date}
            upd = await _call(c, "PUT", f"/athlete/{_aid(athlete_id)}/events/{event_id}",
                              json={"start_date_local": f"{new_date}T00:00:00"})
        return {"write_performed": True, "sesion": _summ_event(upd or {})}

    @tool
    async def iv_copy_week(athlete_id: str, expected_name: str, source_monday: str, target_monday: str,
                           confirm: bool = False) -> dict:
        """Copia las sesiones (WORKOUT) de una semana a otra semana futura del mismo atleta.
        Repetir la copia no duplica. Dry-run salvo confirm=True."""
        src, dst = date.fromisoformat(source_monday), date.fromisoformat(target_monday)
        if src.weekday() or dst.weekday():
            raise IntervalsError("source_monday y target_monday deben ser lunes")
        rows = await get(f"/athlete/{_aid(athlete_id)}/events", oldest=source_monday,
                         newest=(src + timedelta(days=6)).isoformat()) or []
        shift = dst - src
        events = []
        for e in rows:
            if e.get("category") != "WORKOUT":
                continue
            d = date.fromisoformat(e["start_date_local"][:10]) + shift
            events.append({"category": "WORKOUT", "start_date_local": f"{d.isoformat()}T00:00:00",
                           "type": e.get("type"), "name": e.get("name"),
                           "description": e.get("description") or "",
                           "external_id": f"wp:{_aid(athlete_id)}:copia:{e.get('id')}:{d.isoformat()}"})
        if not events:
            return {"write_performed": False, "error": "La semana origen no tiene sesiones"}
        return await _upsert(athlete_id, expected_name, events, confirm)

    @tool
    async def iv_apply_plan(plan: str, athlete_id: str, expected_name: str, race_date: str | None = None,
                            start_date: str | None = None, nivel: str | None = None, forzar_minimo: bool = False,
                            permitir_historico: bool = False, allow_conflicts: bool = False,
                            confirm: bool = False) -> dict:
        """Aplica un plan de la librería coach (carpeta tipo PLAN, por id o parte del nombre) al
        calendario de un atleta. Planes de carrera: se alinean con race_date (YYYY-MM-DD) y solo se
        aplica lo que falta desde start_date (por defecto el próximo lunes): recorte desde el inicio,
        semanas 1-2 de adaptación si se recorta > 40 %, mínimo de semanas por distancia (nivel
        'principiante' sube el del 70.3). Planes de inicio: se aplican desde start_date. Revisa
        umbrales y choques. Dry-run salvo confirm=True; mismas protecciones que iv_publish_block."""
        meta = pa.load_meta()
        t = today()
        start = date.fromisoformat(start_date) if start_date else pa.next_monday(t)
        if start < t:
            return {"write_performed": False, "error": f"start_date {start} es pasada"}
        async with factory() as c:
            rows = await _call(c, "GET", "/athlete/0/folders") or []
        cands = [f for f in rows if f.get("type") == "PLAN" and
                 (str(f.get("id")) == str(plan).strip() or _norm(plan) in _norm(f.get("name")))]
        if len(cands) != 1:
            return {"write_performed": False, "error": "El plan debe coincidir con exactamente uno",
                    "coincidencias": [{"id": f.get("id"), "nombre": f.get("name")} for f in cands][:15]}
        folder = cands[0]
        m = pa.find_plan_meta(meta, folder.get("name")) or {}
        if m.get("estado") == "historico" and not permitir_historico:
            return {"write_performed": False, "error": f"'{folder.get('name')}' está marcado como histórico; "
                    "usa un plan vigente o pasa permitir_historico=True."}
        children = folder.get("children") or []
        modo = m.get("modo") or ("carrera" if race_date else "inicio")
        dia_carrera = m.get("dia_carrera") if m else None
        if modo == "carrera" and (dia_carrera is None or m.get("confianza") == "pendiente"):
            dia_carrera = None if m.get("confianza") == "pendiente" else pa.detect_race_day(children)
            if dia_carrera is None:
                return {"write_performed": False, "error": f"'{folder.get('name')}' no tiene confirmado el día de "
                        "carrera (plan_meta.json). Confírmalo antes de aplicarlo alineado a una carrera."}
        if modo == "carrera" and not race_date:
            return {"write_performed": False, "error": "Este plan es de carrera: falta race_date."}
        sch = pa.build_schedule(children, modo=modo, dia_carrera=dia_carrera, distancia=m.get("distancia"),
                                rules=meta.get("reglas") or {}, start=start,
                                race=date.fromisoformat(race_date) if race_date else None,
                                nivel=nivel, forzar=forzar_minimo)
        if not sch.get("ok"):
            return {"write_performed": False, **{k: v for k, v in sch.items() if k != "ok"}}
        aid = _aid(athlete_id)
        events = [{"category": "WORKOUT", "start_date_local": f"{r['fecha'].isoformat()}T00:00:00",
                   "type": r["child"].get("type") or "Workout", "name": r["child"].get("name"),
                   "description": r["child"].get("description") or "",
                   "external_id": f"wp:{aid}:plan:{folder.get('id')}:{r['child'].get('id')}"}
                  for r in sch["sesiones"]]
        if modo == "carrera" and not sch.get("tiene_sesion_de_carrera"):
            events.append({"category": "NOTE", "start_date_local": f"{race_date}T00:00:00", "type": "Note",
                           "name": "🏁 CARRERA", "description": f"Carrera objetivo · plan {folder.get('name')}",
                           "external_id": f"wp:{aid}:plan:{folder.get('id')}:carrera"})
        if not events:
            return {"write_performed": False, "error": "No queda ninguna sesión por aplicar desde el inicio."}
        semanas: dict[str, dict] = {}
        for r in sch["sesiones"]:
            lun = (r["fecha"] - timedelta(days=r["fecha"].weekday())).isoformat()
            w = semanas.setdefault(lun, {"lunes": lun, "semana_plan": set(), "sesiones": 0, "origen": set()})
            w["semana_plan"].add(r["semana_plan"])
            w["sesiones"] += 1
            w["origen"].add(r["origen"])
        resumen = [{**w, "semana_plan": sorted(w["semana_plan"]), "origen": sorted(w["origen"])}
                   for w in semanas.values()]
        async with factory() as c:
            prof = await _call(c, "GET", f"/athlete/{aid}")
        faltan = pa.missing_thresholds(prof, {e["type"] for e in events})
        info = {"plan": {"id": folder.get("id"), "nombre": folder.get("name"), "modo": modo,
                         "estado": m.get("estado"), "distancia": m.get("distancia"), "dia_carrera": dia_carrera},
                "inicio": start.isoformat(), "carrera": race_date,
                **{k: v for k, v in sch.items() if k not in ("ok", "sesiones")},
                "semanas": resumen, "umbrales_faltantes": faltan}
        if faltan:
            info["avisos"] = info.get("avisos", []) + [
                "Faltan umbrales: las intensidades en % no tendrán referencia hasta cargarlos (iv_set_thresholds)."]
        res = await _upsert(athlete_id, expected_name, events, confirm, allow_conflicts)
        if res.get("write_performed"):
            det = (res.get("verificacion") or {}).get("detalle") or []
            res["verificacion_plan"] = {
                "en_calendario": sum(1 for d in det if d["en_calendario"]), "esperadas": len(events),
                "con_pasos": sum(1 for d in det if d["pasos_estructurados"]),
                "con_pasos_en_libreria": sum(1 for r in sch["sesiones"]
                                             if (r["child"].get("workout_doc") or {}).get("steps"))}
        return {**info, **res}

    @tool
    async def iv_delete_sessions(athlete_id: str, expected_name: str, event_ids: list[int],
                                 confirm_delete: bool = False) -> dict:
        """OPERACIÓN DESTRUCTIVA. Borra sesiones FUTURAS por id. Sin confirm_delete=True solo lista
        lo que se borraría. Nunca borra sesiones pasadas."""
        t = today().isoformat()
        async with factory() as c:
            blockers = write_blockers(confirm_delete, athlete_id, await coach_athlete_ids(c))
            await check_identity(c, athlete_id, expected_name)
            targets = []
            for i in event_ids:
                ev = await _call(c, "GET", f"/athlete/{_aid(athlete_id)}/events/{i}")
                if (ev.get("start_date_local") or "")[:10] < t:
                    return {"write_performed": False, "error": f"La sesión {i} ya pasó: no se borra"}
                targets.append(_summ_event(ev))
            if blockers:
                return {"dry_run": True, "write_performed": False, "bloqueado_por": blockers,
                        "se_borrarian": targets}
            res = await _call(c, "PUT", f"/athlete/{_aid(athlete_id)}/events/bulk-delete",
                              json=[{"id": i} for i in event_ids])
        return {"write_performed": True, "borradas": targets, "respuesta_intervals": res}

    # ------------------------------------------------------------------ librería
    @tool
    async def iv_save_block_to_library(block_key: str, folder_name: str, as_plan: bool = True,
                                       confirm: bool = False) -> dict:
        """Guarda un bloque WOLFPACK en la librería coach para reutilizarlo sin recrearlo.
        as_plan=True: lo guarda como PLAN de Intervals (cada sesión en su día; se aplica a cualquier
        atleta desde Intervals). as_plan=False: carpeta con una copia de cada sesión distinta.
        No duplica: si ya existe la carpeta/plan con ese nombre, solo agrega lo que falte.
        Dry-run salvo confirm=True."""
        block = wb.BLOCKS[block_key]
        kind = "PLAN" if as_plan else "FOLDER"
        items: list[dict] = []
        seen: set = set()
        for w, week in enumerate(block["semanas"]):
            for dow, sessions in sorted(week.items()):
                for s in sessions:
                    key = (7 * w + dow, s["name"]) if as_plan else s["name"]
                    if key in seen:
                        continue
                    seen.add(key)
                    it_ = {"name": s["name"], "type": s["type"], "description": s["description"]}
                    if as_plan:
                        it_["day"] = 7 * w + dow
                    items.append(it_)
        blockers = write_blockers(confirm)
        if blockers:
            return {"dry_run": True, "write_performed": False, "bloqueado_por": blockers,
                    "tipo": kind, "carpeta": folder_name, "sesiones": len(items),
                    "muestra": items[:3]}
        async with factory() as c:
            folders = await _call(c, "GET", "/athlete/0/folders") or []
            folder = next((f for f in folders if f.get("name") == folder_name and f.get("type") == kind), None)
            created_folder = folder is None
            if folder is None:
                folder = await _call(c, "POST", "/athlete/0/folders",
                                     json={"name": folder_name, "type": kind,
                                           "description": f"{block['titulo']}. {block['notas']} [wp:{block_key}]"})
            have = {(w.get("day"), w.get("name")) if as_plan else w.get("name")
                    for w in folder.get("children") or []}
            new = [{**i, "folder_id": folder["id"]} for i in items
                   if ((i.get("day"), i["name"]) if as_plan else i["name"]) not in have]
            if new:
                await _call(c, "POST", "/athlete/0/workouts/bulk", json=new)
            after = await _call(c, "GET", "/athlete/0/folders") or []
            f2 = next((f for f in after if f.get("id") == folder["id"]), {})
            kids = f2.get("children") or []
        return {"write_performed": bool(new) or created_folder, "tipo": kind, "carpeta": folder_name,
                "carpeta_id": folder["id"], "creadas": len(new), "ya_existian": len(items) - len(new),
                "verificacion": {"sesiones_en_intervals": len(kids), "esperadas": len(items),
                                 "con_estructura": sum(1 for k in kids if (k.get("workout_doc") or {}).get("steps"))}}

    return tools
