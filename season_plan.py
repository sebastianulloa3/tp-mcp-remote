"""Temporada (periodización) para Intervals.icu — construcción pura, sin red.

Convierte una temporada (carreras A/B/C, fases y metas semanales) en eventos de calendario:
  - carreras  → categoría RACE_A / RACE_B / RACE_C
  - fases     → NOTE "📍 Fase …" el día que empieza cada fase
  - semanas   → TARGET "Meta semana · …" cada lunes, con load_target (TSS) y time_target (segundos)

Todos llevan external_id estable `wp:<atleta>:<temporada>:<tipo>:<clave>`: repetir no duplica.
La regla de progresión (por defecto 5 % semanal, la de Intervals) solo AVISA, no bloquea.
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

MAX_SUBIDA_PCT = 5.0
KEY_RE = re.compile(r"^[a-z0-9_-]{1,20}$")
RUN_TYPES = {"5K", "10K", "21K", "42K"}


class SeasonError(ValueError):
    pass


def _d(v: str, what: str) -> date:
    try:
        return date.fromisoformat(str(v))
    except ValueError as e:
        raise SeasonError(f"{what}: fecha inválida '{v}' (usa YYYY-MM-DD)") from e


def monday_of(d: date) -> date:
    return d - timedelta(days=d.weekday())


def _ev(category: str, day: date, name: str, ext: str, description: str = "", type_: str = "Note", **extra) -> dict:
    return {"category": category, "start_date_local": f"{day.isoformat()}T00:00:00", "type": type_,
            "name": name, "description": description, "external_id": ext, **extra}


def progression_warnings(weeks: list[dict], max_pct: float = MAX_SUBIDA_PCT) -> list[str]:
    """Avisa cuando la carga de una semana sube más de max_pct frente a la última semana de carga
    (una descarga no cuenta como referencia: se compara contra la última semana normal)."""
    out: list[str] = []
    ref: float | None = None
    for w in sorted(weeks, key=lambda x: x["monday"]):
        load = w.get("load")
        if load is None:
            continue
        if w.get("descarga"):
            continue
        if ref and load > ref * (1 + max_pct / 100):
            out.append(f"{w['monday']}: carga {load} sube {round((load / ref - 1) * 100)} % sobre {ref} "
                       f"(límite {max_pct:g} %)")
        ref = load
    return out


def build_season(athlete_id: str, season: str, races: list[dict], phases: list[dict], weeks: list[dict],
                 today: date, max_pct: float = MAX_SUBIDA_PCT) -> dict[str, Any]:
    """races:  [{date, name, priority A|B|C, type?, goal?}]
    phases: [{code, name, start, end, notes?}]
    weeks:  [{monday, phase, load (TSS), hours, focus, descarga?}]
    Devuelve {"events": [...], "avisos": [...], "resumen": {...}}."""
    if not KEY_RE.match(season or ""):
        raise SeasonError("season debe ser una clave corta (a-z, 0-9, - o _), p. ej. 'p27'")
    pre = f"wp:{athlete_id}:{season}"
    events: list[dict] = []
    avisos: list[str] = []
    this_monday = monday_of(today)

    codes = {p["code"]: p for p in phases}
    if len(codes) != len(phases):
        raise SeasonError("hay códigos de fase repetidos")

    for r in races:
        day = _d(r["date"], f"carrera {r.get('name')}")
        prio = str(r.get("priority", "")).upper()
        if prio not in ("A", "B", "C"):
            raise SeasonError(f"carrera {r.get('name')}: priority debe ser A, B o C")
        if day < today:
            raise SeasonError(f"carrera {r.get('name')}: fecha pasada ({day})")
        desc = f"Prioridad {prio}" + (f" · objetivo: {r['goal']}" if r.get("goal") else "")
        t = "Run" if str(r.get("type", "")).upper() in RUN_TYPES else "Other"
        events.append(_ev(f"RACE_{prio}", day, f"🏁 {r['name']}", f"{pre}:carrera:{day.isoformat()}", desc, t))

    for p in phases:
        s, e = _d(p["start"], f"fase {p['code']}"), _d(p["end"], f"fase {p['code']}")
        if e < s:
            raise SeasonError(f"fase {p['code']}: termina antes de empezar")
        note_day = max(s, this_monday)  # una fase ya empezada se anota desde esta semana
        text = f"{s.isoformat()} → {e.isoformat()}" + (f"\n{p['notes']}" if p.get("notes") else "")
        events.append(_ev("NOTE", note_day, f"📍 {p['name']}", f"{pre}:fase:{p['code']}", text))

    seen: set[date] = set()
    for w in weeks:
        mon = _d(w["monday"], "semana")
        if mon.weekday() != 0:
            raise SeasonError(f"semana {mon}: no es lunes")
        if mon in seen:
            raise SeasonError(f"semana {mon} repetida")
        seen.add(mon)
        if mon < this_monday:
            raise SeasonError(f"semana {mon}: ya pasó; solo se planifican semanas desde {this_monday}")
        ph = codes.get(w.get("phase"))
        if phases and ph is None:
            raise SeasonError(f"semana {mon}: la fase '{w.get('phase')}' no existe en phases")
        load, hours = w.get("load"), w.get("hours")
        extra: dict[str, Any] = {}
        if load is not None:
            extra["load_target"] = int(round(float(load)))
        if hours is not None:
            extra["time_target"] = int(round(float(hours) * 3600))
        label = ph["name"].split("·", 1)[-1].strip() if ph else ""
        name = f"Meta semana · {label}" + (" · DESCARGA" if w.get("descarga") else "")
        events.append(_ev("TARGET", mon, name.rstrip(" ·"), f"{pre}:sem:{mon.isoformat()}",
                          w.get("focus", ""), "Workout", **extra))

    avisos += progression_warnings([{"monday": w["monday"], "load": w.get("load"),
                                     "descarga": w.get("descarga")} for w in weeks], max_pct)
    resumen = {"carreras": len(races), "fases": len(phases), "semanas": len(weeks),
               "horas_total": round(sum(float(w.get("hours") or 0) for w in weeks), 1),
               "tss_total": round(sum(float(w.get("load") or 0) for w in weeks))}
    return {"events": events, "avisos": avisos, "resumen": resumen}
