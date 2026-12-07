"""Aplicar un plan de la librería coach de Intervals al calendario de un atleta, alineado a su carrera.

Reglas aprobadas por el CEO (2026-12-07); los datos de cada plan están en plan_meta.json.

Conceptos:
  - `dia` de una sesión del plan = días desde el inicio del plan (día 0).
  - modo "carrera": el `dia_carrera` del plan cae en la fecha de la carrera y cada sesión se fecha
    hacia atrás: fecha = carrera - (dia_carrera - dia).
  - semana relativa a la carrera: 0 = la semana que termina el día de la carrera (ese día y los 6
    anteriores), 1 = la anterior, etc. N = semanas del plan, W = semanas disponibles en el calendario.

Reglas:
  1. Inicio por defecto: el próximo lunes. Días ya pasados de la semana de inicio se omiten (no se corre nada).
  2. W >= N: el plan completo, alineado a la carrera.
  3. W < N: se recorta desde el inicio; nunca la semana de carrera ni el taper.
  4. Si el recorte quita más del 40 % del plan: primero las semanas 1-2 del plan como adaptación y luego
     se salta a la semana que corresponde.
  5. Mínimo de semanas por distancia; por debajo no se aplica (salvo forzar, con aviso).
  6. Las semanas de descarga quedan donde el plan las tiene (no se reordena).
  7. Antes de escribir: umbrales del atleta, choques y vista previa; se escribe solo con confirm=True.
"""
from __future__ import annotations

import json
import math
import os
import re
from datetime import date, timedelta

META_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "plan_meta.json")
NOISE = re.compile(r"^please review this plan", re.I)
RACE_NAME = re.compile(r"^(race!|race day)", re.I)
# deporte de la sesión -> umbral que necesita para que los % tengan sentido
NEEDS = {"Ride": ("ftp",), "VirtualRide": ("ftp",), "Run": ("threshold_pace", "lthr"),
         "Swim": ("threshold_pace",)}


def load_meta(path: str = META_PATH) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def next_monday(today: date) -> date:
    return today + timedelta(days=(7 - today.weekday()) % 7)


def find_plan_meta(meta: dict, folder_name: str) -> dict | None:
    return (meta.get("planes") or {}).get(folder_name)


def detect_race_day(children: list[dict]) -> int | None:
    days = [c.get("day") for c in children if RACE_NAME.match(c.get("name") or "") and c.get("day") is not None]
    return max(days) if days else None


def _week(dia_carrera: int, dia: int) -> int:
    return (dia_carrera - dia) // 7


def build_schedule(children: list[dict], *, modo: str, dia_carrera: int | None, distancia: str | None,
                   rules: dict, start: date, race: date | None = None, nivel: str | None = None,
                   forzar: bool = False) -> dict:
    """Decide qué sesiones del plan van y en qué fecha. Sin red. Devuelve plan de fechas y avisos."""
    kids = [c for c in children if c.get("day") is not None and not NOISE.match(c.get("name") or "")]
    avisos: list[str] = []
    if modo == "inicio":
        d0 = min(c["day"] for c in kids)
        rows = [{"child": c, "fecha": start + timedelta(days=c["day"] - d0), "semana_plan": (c["day"] - d0) // 7 + 1,
                 "origen": "plan"} for c in kids]
        return {"ok": True, "modo": "inicio", "sesiones": sorted(rows, key=lambda r: (r["fecha"], r["child"].get("name") or "")),
                "avisos": avisos, "semanas_plan": max(r["semana_plan"] for r in rows) if rows else 0}

    if race is None or dia_carrera is None:
        return {"ok": False, "error": "Para modo carrera hacen falta la fecha de la carrera y el día de carrera del plan."}
    if race < start:
        return {"ok": False, "error": f"La carrera ({race}) es anterior al inicio ({start})."}
    kids = [c for c in kids if c["day"] <= dia_carrera]  # lo que esté después de la carrera no se aplica
    n_plan = _week(dia_carrera, min(c["day"] for c in kids)) + 1
    w_disp = (race - start).days // 7 + 1
    key = "70.3_principiante" if distancia == "70.3" and nivel == "principiante" else distancia
    minimo = (rules.get("semanas_minimas") or {}).get(key)
    taper = (rules.get("taper_semanas") or {}).get(distancia, 1)
    base = {"modo": "carrera", "semanas_plan": n_plan, "semanas_disponibles": w_disp,
            "semanas_minimas": minimo, "taper_semanas": taper}
    if minimo and w_disp < minimo:
        msg = (f"Solo hay {w_disp} semanas hasta la carrera y el mínimo para {key} es {minimo}. "
               "Propuesta: un plan más corto u objetivo 'terminar'.")
        if not forzar:
            return {"ok": False, "error": msg, **base}
        avisos.append("FORZADO por el coach: " + msg)

    def fecha(c):
        return race - timedelta(days=dia_carrera - c["day"])

    rows = []
    if w_disp >= n_plan:
        rows = [{"child": c, "fecha": fecha(c), "semana_plan": n_plan - _week(dia_carrera, c["day"]), "origen": "plan"}
                for c in kids]
        estrategia = "completo"
        if w_disp > n_plan:
            avisos.append(f"Sobran {w_disp - n_plan} semanas antes del plan: se pueden llenar con un plan de base.")
    else:
        recorte = (n_plan - w_disp) / n_plan
        umbral = rules.get("umbral_recorte_adaptacion", 0.4)
        n_adapt = rules.get("semanas_adaptacion", 2)
        if recorte > umbral and w_disp - n_adapt > taper:
            estrategia = "adaptacion"
            shift = timedelta(days=7 * (n_plan - w_disp))
            for c in kids:
                wk = _week(dia_carrera, c["day"])
                if wk >= n_plan - n_adapt:  # semanas 1..n_adapt del plan, adelantadas al inicio
                    rows.append({"child": c, "fecha": fecha(c) + shift, "semana_plan": n_plan - wk, "origen": "adaptacion"})
                elif wk < w_disp - n_adapt:
                    rows.append({"child": c, "fecha": fecha(c), "semana_plan": n_plan - wk, "origen": "plan"})
            avisos.append(f"El recorte quita el {round(recorte * 100)} % del plan (> {round(umbral * 100)} %): "
                          f"semanas 1-{n_adapt} como adaptación y luego desde la semana {n_plan - (w_disp - n_adapt) + 1}.")
        else:
            estrategia = "recorte"
            rows = [{"child": c, "fecha": fecha(c), "semana_plan": n_plan - _week(dia_carrera, c["day"]), "origen": "plan"}
                    for c in kids if _week(dia_carrera, c["day"]) < w_disp]
            avisos.append(f"Se omiten las semanas 1-{n_plan - w_disp} del plan ({round(recorte * 100)} %).")
    omitidas_pasado = [r for r in rows if r["fecha"] < start]
    rows = [r for r in rows if r["fecha"] >= start]
    if omitidas_pasado:
        avisos.append(f"{len(omitidas_pasado)} sesiones caían antes del inicio ({start}) y no se aplican.")
    rows.sort(key=lambda r: (r["fecha"], r["child"].get("name") or ""))
    return {"ok": True, **base, "estrategia": estrategia, "sesiones": rows, "avisos": avisos,
            "tiene_sesion_de_carrera": any(RACE_NAME.match(r["child"].get("name") or "") for r in rows)}


def missing_thresholds(athlete: dict, types: set[str]) -> list[str]:
    settings = athlete.get("sportSettings") or []
    out = []
    for t in sorted(types):
        need = NEEDS.get(t)
        if not need:
            continue
        s = next((x for x in settings if t in (x.get("types") or [])), None)
        if not s or not any(s.get(k) for k in need):
            out.append(f"{t}: falta {' o '.join(need)}")
    return out
