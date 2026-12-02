"""Convierte las exportaciones de TrainingPeaks (librerías y planes en JSON)
al formato que el servidor carga en la librería de Intervals.icu.

Sin red. Reglas:
  - Estructura de TP → texto de pasos de Intervals (intervals_translator).
  - RPE: Intervals no tiene objetivo por RPE en los pasos; el paso queda por
    tiempo/distancia sin objetivo y con la anotación "RPE x-y" para el atleta.
    No se convierte RPE a zonas (eso sería inventar).
  - % FC máxima → "% HR". Paso de duración abierta → se usa su duración de
    referencia y se marca "(lap)".
  - Días de descanso y sesiones sin deporte no se migran.
  - Cada sesión lleva [tp:<id>] en la descripción para no duplicar.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from typing import Any

from intervals_translator import Unsupported, format_length

TP_TYPE = {1: "Swim", 2: "Ride", 3: "Run", 4: "Ride", 5: "Workout", 6: "Run", 8: "MountainBikeRide",
           9: "WeightTraining", 10: "Workout", 11: "NordicSki", 12: "Rowing", 13: "Walk", 100: "Workout"}
SKIP_TYPES = {7, 0, None}  # descanso o sin deporte
SUFFIX = {"percentOfThresholdPace": " Pace", "percentOfThresholdHr": " LTHR", "percentOfFtp": "",
          "percentOfMaxHr": " HR"}
_NON_BMP = re.compile(r"[\U00010000-\U0010FFFF]")


def clean_title(t: str | None) -> str:
    t = _NON_BMP.sub("", t or "").replace("️", "").replace("‍", "")
    return re.sub(r"\s{2,}", " ", t).strip(" ·-") or "Sesión"


def _n(v) -> str:
    return f"{float(v):g}"


def _target(step: dict, metric: str) -> str:
    targets = step.get("targets") or []
    if not targets:
        return ""
    lo, hi = targets[0].get("minValue"), targets[0].get("maxValue")
    if lo is None and hi is None:
        return ""
    rng = _n(lo if lo is not None else hi) if hi is None or lo is None or lo == hi else f"{_n(lo)}-{_n(hi)}"
    if metric == "rpe":
        return f"RPE {rng}"  # texto, no objetivo de Intervals
    if metric not in SUFFIX:
        raise Unsupported(f"métrica no soportada: {metric}")
    return f"{rng}%{SUFFIX[metric]}"


def _step(step: dict, metric: str) -> str:
    rest = step.get("intensityClass") == "rest"
    tgt = _target(step, metric)
    if rest and tgt.startswith("0"):
        tgt = ""
    parts = ["-", format_length(step["length"])]
    if tgt and metric != "rpe":
        parts.append(tgt)
    if rest:
        parts.append("intensity=rest")
    name = clean_title(step.get("name")) if step.get("name") else ""
    if name and name not in ("Difícil", "Fácil", "Activo", "Sesión"):
        parts.append(name)
    if tgt and metric == "rpe":
        parts.append(tgt)
    if step.get("openDuration"):
        parts.append("(lap)")
    return " ".join(p for p in parts if p)


def structure_to_text(structure: Any) -> str:
    if isinstance(structure, str):
        structure = json.loads(structure)
    metric = structure.get("primaryIntensityMetric")
    blocks = []
    for block in structure.get("structure", []):
        length = block.get("length", {})
        reps = int(length.get("value", 1)) if length.get("unit") == "repetition" else 1
        lines = []
        for st in block.get("steps", []):
            if "steps" in st:
                raise Unsupported("repeticiones anidadas")
            lines.append(_step(st, metric))
        if block.get("type") == "repetition" or reps > 1:
            blocks.append(f"{reps}x\n" + "\n".join(lines))
        else:
            blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def session_id(s: dict) -> str | None:
    """Id de TP si viene; si no, huella estable del contenido (título, día, duración, estructura)."""
    for k in ("workoutId", "exerciseLibraryItemId", "libraryItemId", "id", "sourceId"):
        if s.get(k) not in (None, ""):
            return str(s[k])
    st = s.get("structure")
    key = json.dumps([s.get("title"), s.get("planDay"), s.get("workoutTypeId"), s.get("durationHours"),
                      s.get("description"), st if isinstance(st, str) else json.dumps(st, sort_keys=True)],
                     ensure_ascii=False)
    return "h" + hashlib.sha1(key.encode()).hexdigest()[:12]


def convert_session(s: dict, fallback_id: str) -> tuple[dict | None, str]:
    """Devuelve (sesión para Intervals | None, estado)."""
    tid = s.get("workoutTypeId")
    if tid in SKIP_TYPES:
        return None, "omitida_descanso"
    desc = []
    if s.get("description"):
        desc.append(s["description"].strip())
    if s.get("coachComments"):
        desc.append("Nota del coach: " + s["coachComments"].strip())
    status = "solo_texto"
    st = s.get("structure")
    if st:
        try:
            desc.append(structure_to_text(st))
            status = "estructurada"
        except (Unsupported, KeyError, ValueError) as e:
            status = f"texto (estructura no convertible: {e})"
    if tid == 4:
        desc.insert(0, "BRICK (bici + carrera).")
    desc.append(f"[tp:{session_id(s)}]")
    out: dict[str, Any] = {"name": clean_title(s.get("title")), "type": TP_TYPE.get(tid, "Workout"),
                           "description": "\n\n".join(desc)}
    if s.get("durationHours"):
        out["moving_time"] = int(round(float(s["durationHours"]) * 3600))
    if s.get("distanceMeters"):
        out["distance"] = float(s["distanceMeters"])
    if s.get("tss"):
        out["icu_training_load"] = int(round(float(s["tss"])))
    if s.get("planDay"):
        out["day"] = int(s["planDay"]) - 1  # Intervals cuenta los días del plan desde 0
    return out, status


def convert_export(d: dict) -> dict:
    """Convierte un JSON exportado (librería o plan)."""
    is_plan = "planId" in d
    src_id = d.get("planId") or d.get("libraryId")
    name = d.get("title") or d.get("name")
    items, states = [], Counter()
    for i, s in enumerate(d.get("sessions") or []):
        w, st = convert_session(s, f"{src_id}-{i}")
        states[st.split(" ")[0]] += 1
        if w:
            items.append(w)
    return {"tipo": "PLAN" if is_plan else "FOLDER", "tp_id": src_id, "nombre": f"TP · {clean_title(name)}",
            "nombre_original": name, "semanas": d.get("weeks"), "sesiones_tp": len(d.get("sessions") or []),
            "a_migrar": len(items), "estados": dict(states), "workouts": items}
