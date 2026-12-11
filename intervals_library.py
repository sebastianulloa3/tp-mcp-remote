"""Librería coach de Intervals y umbrales de atletas: leer, editar y borrar con candados.

Herramientas:
  iv_library_folder          lista las sesiones de una carpeta/plan (id, nombre, tipo, pasos, descripción)
  iv_get_library_workout     una sesión con sus pasos tal como los interpreta Intervals (workout_doc)
  iv_update_library_workouts edita nombre/descripción/tipo de sesiones de la librería (dry-run)
  iv_delete_library_workouts borra sesiones de la librería (confirm_delete)
  iv_delete_library_folder   borra una carpeta/plan completo de la librería (confirm_delete)
  iv_mark_plan_race_days     marca '🏁 CARRERA' en el día de carrera de los planes (plan_meta.json)
  iv_get_thresholds          umbrales por deporte de un atleta (FTP, LTHR, FC máx, ritmo umbral)
  iv_set_thresholds          cambia umbrales de un atleta (dry-run, atleta autorizado, nombre esperado)

Escritura y borrado: mismos candados que el resto de Intervals (MCP_SECRET,
INTERVALS_WRITE_ENABLED=1, confirm); los umbrales además exigen que el atleta esté conectado a la
cuenta coach (o en INTERVALS_WRITE_ATHLETES) y que el nombre esperado coincida con su perfil.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any, Callable

import httpx

import plan_apply as pa
from tp_intervals_migration import write_folder
from intervals_tools import _aid, _call, coach_athlete_ids, make_client, name_matches, write_blockers

SPORT_SETTING = {"Run": "Run", "Ride": "Ride", "Swim": "Swim"}


def _pace_to_ms(pace: str, per_m: int) -> float:
    """'4:30' por km (per_m=1000) o '1:45' por 100 m (per_m=100) -> metros por segundo."""
    m, s = pace.strip().split(":")
    secs = int(m) * 60 + float(s)
    if secs <= 0:
        raise ValueError("ritmo inválido")
    return round(per_m / secs, 4)


def _ms_to_pace(ms: float | None, per_m: int) -> str | None:
    if not ms:
        return None
    secs = per_m / ms
    return f"{int(secs // 60)}:{int(round(secs % 60)):02d}"


def _steps_summary(doc: dict | None) -> list[dict]:
    out = []
    for s in (doc or {}).get("steps") or []:
        item = {k: s.get(k) for k in ("text", "duration", "distance", "reps", "warmup", "cooldown")
                if s.get(k) not in (None, False)}
        for t in ("power", "hr", "pace", "cadence"):
            if s.get(t):
                item[t] = s[t]
        if s.get("steps"):
            item["steps"] = _steps_summary({"steps": s["steps"]})
        out.append(item)
    return out


def register_intervals_library_tools(mcp, client_factory: Callable[[], httpx.AsyncClient] | None = None):
    factory = client_factory or make_client
    tools: dict[str, Callable] = {}

    def tool(fn):
        tools[fn.__name__] = fn
        return mcp.tool()(fn)

    async def folders(c) -> list[dict]:
        return await _call(c, "GET", "/athlete/0/folders") or []

    @tool
    async def iv_library_folder(folder_id: int, solo_texto: bool = False, offset: int = 0,
                                limit: int = 100) -> dict:
        """Sesiones de una carpeta o plan de la librería coach: id, nombre, tipo, día (planes),
        número de pasos que Intervals reconoce y descripción. solo_texto=True devuelve solo las
        que no tienen pasos. Paginado con offset/limit. Solo lectura."""
        async with factory() as c:
            f = next((x for x in await folders(c) if x.get("id") == folder_id), None)
        if f is None:
            return {"error": f"No existe la carpeta {folder_id}"}
        kids = f.get("children") or []
        rows = [{"id": k.get("id"), "nombre": k.get("name"), "tipo": k.get("type"), "dia": k.get("day"),
                 "pasos": len((k.get("workout_doc") or {}).get("steps") or []),
                 "duracion_min": round((k.get("moving_time") or 0) / 60) or None,
                 "distancia_m": k.get("distance"), "descripcion": k.get("description")}
                for k in kids]
        if solo_texto:
            rows = [r for r in rows if not r["pasos"]]
        return {"carpeta": f.get("name"), "tipo": f.get("type"), "total": len(rows),
                "offset": offset, "sesiones": rows[offset:offset + limit], "fuente": "intervals"}

    @tool
    async def iv_get_library_workout(workout_id: int) -> dict:
        """Una sesión de la librería con sus pasos tal como los interpreta Intervals (duración,
        distancia y objetivos de potencia/FC/ritmo de cada paso). Solo lectura."""
        async with factory() as c:
            w = await _call(c, "GET", f"/athlete/0/workouts/{workout_id}")
        doc = w.get("workout_doc") or {}
        return {"id": w.get("id"), "nombre": w.get("name"), "tipo": w.get("type"),
                "carpeta_id": w.get("folder_id"), "descripcion": w.get("description"),
                "duracion_s": doc.get("duration"), "distancia_m": doc.get("distance"),
                "pasos": _steps_summary(doc), "fuente": "intervals"}

    @tool
    async def iv_update_library_workouts(updates: list[dict[str, Any]], confirm: bool = False) -> dict:
        """Edita sesiones de la librería coach (nunca calendarios de atletas). Cada elemento:
        {"id": ..., "name"?: ..., "description"?: ..., "type"?: ...}. La descripción usa el texto
        estructurado de Intervals ("- 10m 70% ..."). Dry-run salvo confirm=True. Después de
        escribir relee cada sesión y reporta cuántos pasos reconoce Intervals."""
        clean = []
        for u in updates:
            if "id" not in u:
                return {"error": "Cada cambio necesita 'id'", "write_performed": False}
            body = {k: u[k] for k in ("name", "description", "type") if k in u}
            if "name" in body and len(body["name"]) > 80:
                return {"error": f"Nombre de más de 80 caracteres en {u['id']}", "write_performed": False}
            clean.append((u["id"], body))
        blockers = write_blockers(confirm)
        if blockers:
            return {"dry_run": True, "write_performed": False, "bloqueado_por": blockers,
                    "cambios": len(clean), "muestra": [{"id": i, **b} for i, b in clean[:3]]}
        results = []
        async with factory() as c:
            for i, body in clean:
                await _call(c, "PUT", f"/athlete/0/workouts/{i}", json=body)
                w = await _call(c, "GET", f"/athlete/0/workouts/{i}")
                results.append({"id": i, "nombre": w.get("name"),
                                "pasos": len((w.get("workout_doc") or {}).get("steps") or [])})
        return {"write_performed": True, "actualizadas": len(results), "verificacion": results,
                "sin_pasos_tras_editar": [r for r in results if not r["pasos"]]}

    @tool
    async def iv_delete_library_workouts(workout_ids: list[int], confirm_delete: bool = False) -> dict:
        """OPERACIÓN DESTRUCTIVA. Borra sesiones de la librería coach (nunca de calendarios de
        atletas). Sin confirm_delete=True solo lista lo que se borraría."""
        async with factory() as c:
            targets = []
            for i in workout_ids:
                w = await _call(c, "GET", f"/athlete/0/workouts/{i}")
                targets.append({"id": i, "nombre": w.get("name"), "carpeta_id": w.get("folder_id")})
            blockers = write_blockers(confirm_delete)
            if blockers:
                return {"dry_run": True, "write_performed": False, "bloqueado_por": blockers,
                        "se_borrarian": targets}
            for i in workout_ids:
                await _call(c, "DELETE", f"/athlete/0/workouts/{i}")
        return {"write_performed": True, "borradas": targets}

    @tool
    async def iv_delete_library_folder(folder_id: int, expected_name: str,
                                       confirm_delete: bool = False) -> dict:
        """OPERACIÓN DESTRUCTIVA. Borra una carpeta o plan completo de la librería coach, con todas
        sus sesiones. expected_name debe ser el nombre exacto de la carpeta. Sin confirm_delete=True
        solo muestra qué se borraría."""
        async with factory() as c:
            f = next((x for x in await folders(c) if x.get("id") == folder_id), None)
            if f is None:
                return {"error": f"No existe la carpeta {folder_id}", "write_performed": False}
            if f.get("name") != expected_name:
                return {"error": f"La carpeta {folder_id} se llama '{f.get('name')}', no '{expected_name}'",
                        "write_performed": False}
            info = {"carpeta": f.get("name"), "tipo": f.get("type"),
                    "sesiones": len(f.get("children") or [])}
            blockers = write_blockers(confirm_delete)
            if blockers:
                return {"dry_run": True, "write_performed": False, "bloqueado_por": blockers,
                        "se_borraria": info}
            await _call(c, "DELETE", f"/athlete/0/folders/{folder_id}")
            still = any(x.get("id") == folder_id for x in await folders(c))
        return {"write_performed": True, "borrada": info, "verificacion": {"sigue_existiendo": still}}

    weekly_library_lock = asyncio.Lock()

    @tool
    async def iv_publish_weekly_library(confirm: bool = False) -> dict:
        """Publica el lote WOLFPACK v1 de fuerza/movilidad, bricks y Base 70.3.
        Solo escribe en la librería coach. Vista previa por defecto; confirma para instalarlo.
        Conserva los originales, evita duplicados y vuelve a leer las tres carpetas."""
        batch = json.loads(Path(__file__).with_name("weekly_library.json").read_text(encoding="utf-8"))
        blockers = write_blockers(confirm)
        if blockers:
            return {"dry_run": True, "write_performed": False, "bloqueado_por": blockers,
                    "carpetas": {k: [w["name"] for w in v] for k, v in batch.items()}}
        async with weekly_library_lock, factory() as c:
            results = [await write_folder(_call, c, name, "FOLDER", "WOLFPACK · Lote semanal v1", items)
                       for name, items in batch.items()]
            after = {f["id"]: f.get("children") or [] for f in await folders(c)}
        for result in results:
            expected = batch[result["carpeta"]]
            found = {w["name"]: w for w in after.get(result["carpeta_id"], [])}
            result["faltantes"] = [w["name"] for w in expected if w["name"] not in found]
            result["sin_pasos_esperados"] = [
                w["name"] for w in expected if w["type"] in ("Ride", "Run", "Swim")
                and not ((found.get(w["name"], {}).get("workout_doc") or {}).get("steps"))
            ]
        return {"write_performed": any(r["write_performed"] for r in results), "carpetas": results,
                "todas_ok": all(not r["faltantes"] and not r["sin_pasos_esperados"] for r in results)}

    @tool
    async def iv_mark_plan_race_days(confirm: bool = False) -> dict:
        """Agrega una sesión '🏁 CARRERA' en el día de carrera de cada plan de la librería coach que
        lo tenga confirmado en plan_meta.json y aún no tenga sesión de carrera ese día. No toca
        calendarios de atletas ni borra nada; repetir no duplica. Dry-run salvo confirm=True."""
        meta = pa.load_meta()
        async with factory() as c:
            rows = {f.get("name"): f for f in await folders(c) if f.get("type") == "PLAN"}
        todo, ya, sin_plan = [], [], []
        for name, m in (meta.get("planes") or {}).items():
            if m.get("modo") != "carrera" or m.get("dia_carrera") is None or m.get("confianza") == "pendiente":
                continue
            f = rows.get(name)
            if f is None:
                sin_plan.append(name)
                continue
            dia = m["dia_carrera"]
            if any(k.get("day") == dia and (pa.RACE_NAME.match(k.get("name") or "") or
                                            (k.get("name") or "").startswith("🏁"))
                   for k in f.get("children") or []):
                ya.append(name)
                continue
            todo.append({"folder_id": f["id"], "day": dia, "type": "Workout", "name": "🏁 CARRERA",
                         "description": "Día de competencia: referencia para alinear el plan con la "
                                        "fecha de la carrera del atleta.", "_plan": name})
        base = {"a_marcar": [{"plan": t["_plan"], "dia": t["day"]} for t in todo],
                "ya_tenian_carrera": len(ya), "no_encontrados": sin_plan}
        blockers = write_blockers(confirm)
        if blockers or not todo:
            return {**base, "dry_run": True, "write_performed": False, "bloqueado_por": blockers or None}
        async with factory() as c:
            await _call(c, "POST", "/athlete/0/workouts/bulk",
                        json=[{k: v for k, v in t.items() if not k.startswith("_")} for t in todo])
            after = {f.get("id"): f for f in await folders(c)}
        ver = [{"plan": t["_plan"], "dia": t["day"], "ok": any(
            k.get("day") == t["day"] and k.get("name") == "🏁 CARRERA"
            for k in (after.get(t["folder_id"]) or {}).get("children") or [])} for t in todo]
        return {**base, "write_performed": True, "verificacion": ver,
                "todas_ok": all(v["ok"] for v in ver)}

    def _summ_setting(s: dict) -> dict:
        types = s.get("types") or []
        per_m = 100 if "Swim" in types else 1000
        return {"id": s.get("id"), "deportes": types, "ftp": s.get("ftp"), "lthr": s.get("lthr"),
                "fc_max": s.get("max_hr"),
                "ritmo_umbral": _ms_to_pace(s.get("threshold_pace"), per_m),
                "ritmo_por": "100 m" if per_m == 100 else "km"}

    @tool
    async def iv_get_thresholds(athlete_id: str) -> dict:
        """Umbrales por deporte de un atleta en Intervals: FTP, LTHR, FC máxima y ritmo umbral
        (min:seg por km en carrera, por 100 m en natación). Solo lectura."""
        async with factory() as c:
            prof = await _call(c, "GET", f"/athlete/{_aid(athlete_id)}")
        return {"atleta": prof.get("name"), "umbrales": [_summ_setting(s) for s in prof.get("sportSettings") or []],
                "fuente": "intervals"}

    @tool
    async def iv_set_thresholds(athlete_id: str, expected_name: str, sport: str,
                                ftp: int | None = None, lthr: int | None = None,
                                max_hr: int | None = None, threshold_pace: str | None = None,
                                confirm: bool = False) -> dict:
        """Cambia los umbrales de un atleta para un deporte (Run, Ride o Swim). threshold_pace en
        'min:seg' por km (Run) o por 100 m (Swim). Solo los campos que se pasen. Dry-run salvo
        confirm=True; exige atleta conectado a la cuenta coach y nombre esperado. No inventa valores."""
        if sport not in SPORT_SETTING:
            return {"error": "sport debe ser Run, Ride o Swim", "write_performed": False}
        body: dict[str, Any] = {}
        if ftp is not None:
            body["ftp"] = ftp
        if lthr is not None:
            body["lthr"] = lthr
        if max_hr is not None:
            body["max_hr"] = max_hr
        if threshold_pace:
            body["threshold_pace"] = _pace_to_ms(threshold_pace, 100 if sport == "Swim" else 1000)
        if not body:
            return {"error": "No hay ningún umbral que cambiar", "write_performed": False}
        async with factory() as c:
            prof = await _call(c, "GET", f"/athlete/{_aid(athlete_id)}")
            if not name_matches(expected_name, prof.get("name")):
                return {"error": f"El atleta se llama '{prof.get('name')}', no '{expected_name}'",
                        "write_performed": False}
            setting = next((s for s in prof.get("sportSettings") or [] if sport in (s.get("types") or [])), None)
            if setting is None:
                return {"error": f"El atleta no tiene configuración de {sport}", "write_performed": False}
            before = _summ_setting(setting)
            blockers = write_blockers(confirm, athlete_id, await coach_athlete_ids(c))
            if blockers:
                return {"dry_run": True, "write_performed": False, "bloqueado_por": blockers,
                        "antes": before, "cambios": body}
            await _call(c, "PUT", f"/athlete/{_aid(athlete_id)}/sport-settings/{setting['id']}", json=body)
            prof2 = await _call(c, "GET", f"/athlete/{_aid(athlete_id)}")
            after = next((s for s in prof2.get("sportSettings") or [] if s.get("id") == setting["id"]), {})
        return {"write_performed": True, "antes": before, "despues": _summ_setting(after)}

    return tools
