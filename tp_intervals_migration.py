"""Migración masiva TrainingPeaks -> Intervals.icu (librerías y planes).

Lee de TrainingPeaks (solo lectura) y escribe SOLO en la librería de la cuenta
coach de Intervals (nunca en calendarios de atletas):
  - una librería de TP  -> carpeta  "TP · <nombre>"  (tipo FOLDER)
  - un plan de TP       -> plan     "TP · <título>"  (tipo PLAN, cada sesión en su día)

Protecciones (las mismas de la escritura de Intervals):
  - dry-run por defecto; escribe solo con confirm=True + MCP_SECRET + INTERVALS_WRITE_ENABLED=1.
  - no duplica: si la carpeta/plan existe, solo agrega lo que falte.
  - nunca borra ni edita lo que ya hay en Intervals.
  - después de escribir relee la carpeta y reporta cuántas sesiones tienen pasos estructurados.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Callable

from intervals_translator import (REST_DAY, SPORT_TYPE, Unsupported,
                                  translate_structure)

PREFIX = "TP · "
CHUNK = 50
MAX_NAME = 80  # límite de Intervals para el nombre de una sesión


def _description(notes: str | None, comments: str | None, steps: str | None,
                 origin: str) -> str:
    parts = [p.strip() for p in (notes, comments) if p and p.strip()]
    if steps:
        parts.append(steps)
    parts.append(f"Origen: {origin}")
    return "\n\n".join(parts)


def convert(title: str | None, sport_id: int | None, notes: str | None,
            comments: str | None, structure: dict | None, origin: str) -> dict:
    """Una sesión de TP -> sesión de Intervals + estado de la traducción."""
    steps, status = None, "solo_texto"
    if structure:
        try:
            steps, status = translate_structure(structure), "estructurada"
        except Unsupported as exc:
            status = f"solo_texto ({exc})"
    full = (title or "Sin título").strip()
    name = full if len(full) <= MAX_NAME else full[:MAX_NAME - 1].rstrip() + "…"
    if name != full:  # Intervals no acepta nombres de más de 80 caracteres: el título completo va en la descripción
        notes = f"{full}\n\n{notes}" if notes else full
    return {"name": name,
            "type": SPORT_TYPE.get(sport_id, "Workout"),
            "description": _description(notes, comments, steps, origin),
            "_status": status}


def library_items(lib_items: list[dict], library_id: int) -> list[dict]:
    out = []
    for it in lib_items:
        out.append(convert(it.get("itemName"), it.get("workoutTypeId"), it.get("description"),
                           it.get("coachComments"), it.get("structure"),
                           f"TrainingPeaks, librería {library_id}, sesión {it.get('exerciseLibraryItemId')}"))
    return out


def plan_items(plan: dict, workouts: list[dict]) -> tuple[list[dict], int]:
    start = date.fromisoformat((plan.get("startDate") or "")[:10])
    out, rest = [], 0
    for w in sorted(workouts, key=lambda x: (x.get("workoutDay") or "", x.get("orderOnDay") or 0)):
        if w.get("workoutTypeValueId") == REST_DAY:
            rest += 1
            continue
        day = (date.fromisoformat((w.get("workoutDay") or "")[:10]) - start).days
        item = convert(w.get("title"), w.get("workoutTypeValueId"), w.get("description"),
                       w.get("coachComments"), w.get("structure"),
                       f"TrainingPeaks, plan {plan.get('planId')}, sesión {w.get('workoutId')}")
        item["day"] = day
        out.append(item)
    return out, rest


def _summary(items: list[dict]) -> dict:
    est = sum(1 for i in items if i["_status"] == "estructurada")
    return {"sesiones": len(items), "estructuradas": est, "solo_texto": len(items) - est}


async def write_folder(call: Callable, client, name: str, kind: str, description: str,
                       items: list[dict]) -> dict:
    """Crea la carpeta/plan si falta y agrega solo las sesiones que no existan."""
    folders = await call(client, "GET", "/athlete/0/folders") or []
    folder = next((f for f in folders if f.get("name") == name and f.get("type") == kind), None)
    created = folder is None
    if folder is None:
        folder = await call(client, "POST", "/athlete/0/folders",
                            json={"name": name, "type": kind, "description": description})

    def key(x):
        if kind == "PLAN":
            return (x.get("day"), x.get("name"))
        # el contenido sin la línea de origen: dos copias idénticas en TP cuentan como una
        return (x.get("name"), (x.get("description") or "").split("\n\nOrigen: ")[0])

    have = {key(k) for k in folder.get("children") or []}
    new = []
    for i in items:
        if key(i) in have:
            continue
        have.add(key(i))  # copias idénticas dentro de la misma librería: solo una
        new.append({k: v for k, v in i.items() if not k.startswith("_")} | {"folder_id": folder["id"]})
    for n in range(0, len(new), CHUNK):
        await call(client, "POST", "/athlete/0/workouts/bulk", json=new[n:n + CHUNK])
    after = await call(client, "GET", "/athlete/0/folders") or []
    kids = next((f for f in after if f.get("id") == folder["id"]), {}).get("children") or []
    return {"write_performed": bool(new) or created, "carpeta": name, "tipo": kind,
            "carpeta_id": folder["id"], "carpeta_creada": created, "creadas": len(new),
            "omitidas_por_existir_o_repetidas": len(items) - len(new),
            "verificacion": {"sesiones_en_intervals": len(kids), "esperadas": len(items),
                             "con_pasos_en_intervals": sum(
                                 1 for k in kids if (k.get("workout_doc") or {}).get("steps"))}}
