"""Contexto y vista previa del ajuste semanal WOLFPACK."""
from collections import defaultdict
from datetime import date, timedelta


def minutes(event):
    seconds = event.get("moving_time") or (event.get("workout_doc") or {}).get("duration")
    return round(seconds / 60, 1) if seconds else None


def monday(value):
    day = date.fromisoformat(value)
    if day.weekday():
        raise ValueError("La semana debe comenzar un lunes.")
    return day


def actual_intensity(activities, easy_hr_zones):
    """Agrega cada deporte por separado con un corte de FC explícito."""
    by_sport = defaultdict(lambda: {"seg_fáciles": 0, "seg_calidad": 0, "seg_sin_clasificar": 0})
    for activity in activities:
        sport = activity.get("type") or "desconocido"
        row = by_sport[sport]
        zones = activity.get("icu_hr_zone_times")
        moving = max(0, activity.get("moving_time") or 0)
        cut = easy_hr_zones.get(sport)
        if (not cut or not isinstance(zones, list) or len(zones) <= cut
                or not all(isinstance(x, (int, float)) and x >= 0 for x in zones)
                or sum(zones) > moving):
            row["seg_sin_clasificar"] += moving
            continue
        row["seg_fáciles"] += sum(zones[:cut])
        row["seg_calidad"] += sum(zones[cut:])
        row["seg_sin_clasificar"] += moving - sum(zones)
    return dict(by_sport)


def preview(changes, events, library, start, today):
    result = []
    existing = {str(e["id"]): e for e in events if e.get("id") is not None}
    for change in changes:
        day = date.fromisoformat(change["fecha"])
        if day < today or not start <= day < start + timedelta(days=7):
            raise ValueError("La propuesta debe caer en la semana objetivo y desde hoy.")
        old_id = change.get("evento_original_id")
        old = existing.get(str(old_id)) if old_id is not None else None
        if old_id is not None and (not old or old.get("category") != "WORKOUT"):
            raise ValueError("La sesión original debe estar en la semana objetivo.")
        if old and (old.get("start_date_local") or "")[:10] < today.isoformat():
            raise ValueError("La sesión original ya pasó.")
        workout = library.get(change["sesion_biblioteca_id"])
        reason = change["motivo"].strip()
        if not workout or not reason:
            raise ValueError("Cada propuesta requiere una sesión de la librería y un motivo.")
        before = minutes(old) if old else 0
        after = minutes(workout)
        q_before = change.get("calidad_original_min") if old else 0
        q_after = change.get("calidad_propuesta_min")
        for quality, total in ((q_before, before), (q_after, after)):
            if quality is not None and (quality < 0 or (total is not None and quality > total)):
                raise ValueError("Los minutos de calidad deben estar dentro del tiempo de la sesión.")
        result.append({
            "fecha": day.isoformat(), "original": old.get("name") if old else None,
            "propuesta": workout.get("name"), "tipo": workout.get("type"), "motivo": reason,
            "sesion_biblioteca_id": change["sesion_biblioteca_id"],
            "original_min": before, "propuesta_min": after,
            "cambio_min": round(after - before, 1) if after is not None and before is not None else None,
            "cambio_calidad_min": q_after - q_before if q_after is not None and q_before is not None else None,
            "choques": [e.get("name") for e in events if e is not old
                        and e.get("category") == "WORKOUT"
                        and e.get("type") == workout.get("type")
                        and (e.get("start_date_local") or "")[:10] == day.isoformat()],
        })
    return result
