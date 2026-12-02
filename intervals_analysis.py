"""Análisis deportivo calculado por MANADA AI Coach (funciones puras, sin red).

Todo lo que sale de aquí va marcado con fuente "manada_calculado" para no
confundirlo con las métricas que entrega Intervals.icu ("intervals").

Reglas:
  - Nunca inventa datos: si no hay suficiente información, devuelve
    {"ok": False, "motivo": ...} en lugar de un número.
  - Ninguna función escribe ni llama a la red.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Iterable

FUENTE_IV = "intervals"
FUENTE_MANADA = "manada_calculado"


def _mean(xs: list[float]) -> float:
    return sum(xs) / len(xs)


# ---------------------------------------------------------------------------
# Distribución 80/20
# ---------------------------------------------------------------------------
def intensity_distribution(zone_secs: Iterable[float], low_zones: int = 2) -> dict[str, Any]:
    """% de tiempo en las primeras `low_zones` zonas (baja intensidad).

    En el sistema 80/20 de Fitzgerald la baja intensidad es Z1-Z2; ajusta
    low_zones si las zonas del atleta en Intervals tienen otro corte.
    """
    secs = [float(s or 0) for s in zone_secs]
    total = sum(secs)
    if total <= 0:
        return {"ok": False, "motivo": "sin tiempo en zonas", "fuente": FUENTE_MANADA}
    low = sum(secs[:low_zones])
    pct = round(100 * low / total, 1)
    return {"ok": True, "pct_baja": pct, "pct_moderada_alta": round(100 - pct, 1),
            "cumple_80_20": pct >= 80, "segundos_total": int(total),
            "fuente": FUENTE_MANADA}


# ---------------------------------------------------------------------------
# Desacople aeróbico (Pa:Hr / Pw:Hr)
# ---------------------------------------------------------------------------
def aerobic_decoupling(output: list[float | None], hr: list[float | None],
                       min_points: int = 1200) -> dict[str, Any]:
    """Desacople = (eficiencia 1ª mitad − eficiencia 2ª mitad) / eficiencia 1ª mitad.

    `output` es potencia (W) o velocidad (m/s), un punto por segundo.
    Menos de ~5 % se considera buena base aeróbica en sesiones estables.
    Requiere al menos `min_points` segundos válidos (20 min por defecto).
    """
    pairs = [(o, h) for o, h in zip(output, hr) if o and h and o > 0 and h > 40]
    if len(pairs) < min_points:
        return {"ok": False, "motivo": f"datos insuficientes ({len(pairs)} s válidos, mínimo {min_points})",
                "fuente": FUENTE_MANADA}
    half = len(pairs) // 2
    ef1 = _mean([o for o, _ in pairs[:half]]) / _mean([h for _, h in pairs[:half]])
    ef2 = _mean([o for o, _ in pairs[half:]]) / _mean([h for _, h in pairs[half:]])
    pct = round(100 * (ef1 - ef2) / ef1, 2)
    return {"ok": True, "desacople_pct": pct, "ef_primera_mitad": round(ef1, 5),
            "ef_segunda_mitad": round(ef2, 5), "segundos_validos": len(pairs),
            "lectura": "estable (<5 %)" if pct < 5 else "desacople alto (≥5 %)",
            "fuente": FUENTE_MANADA}


# ---------------------------------------------------------------------------
# Velocidad crítica (modelo distancia–tiempo)
# ---------------------------------------------------------------------------
def critical_speed(efforts: list[dict[str, float]], min_secs: int = 120,
                   max_secs: int = 1800) -> dict[str, Any]:
    """Regresión lineal distancia = CS·t + D′ con mejores esfuerzos máximos.

    efforts: [{"secs": 180, "meters": 900}, ...] (por ejemplo, de la curva de
    ritmo de Intervals). Usa solo esfuerzos entre 2 y 30 min y exige al menos
    3 puntos que cubran un rango mínimo de 2.5x en duración.
    """
    pts = [(float(e["secs"]), float(e["meters"])) for e in efforts
           if e.get("secs") and e.get("meters") and min_secs <= e["secs"] <= max_secs]
    if len(pts) < 3:
        return {"ok": False, "motivo": "se necesitan al menos 3 esfuerzos máximos entre 2 y 30 min",
                "fuente": FUENTE_MANADA}
    ts = [t for t, _ in pts]
    if max(ts) / min(ts) < 2.5:
        return {"ok": False, "motivo": "los esfuerzos no cubren un rango de duraciones suficiente",
                "fuente": FUENTE_MANADA}
    mt, md = _mean(ts), _mean([d for _, d in pts])
    sxx = sum((t - mt) ** 2 for t in ts)
    cs = sum((t - mt) * (d - md) for t, d in pts) / sxx
    d_prime = md - cs * mt
    ss_res = sum((d - (cs * t + d_prime)) ** 2 for t, d in pts)
    ss_tot = sum((d - md) ** 2 for _, d in pts) or 1
    r2 = 1 - ss_res / ss_tot
    if cs <= 0 or d_prime < 0:
        return {"ok": False, "motivo": "el ajuste no es fisiológicamente válido; revisar esfuerzos",
                "fuente": FUENTE_MANADA}
    pace = 1000 / cs
    return {"ok": True, "cs_m_s": round(cs, 3), "d_prima_m": round(d_prime, 1),
            "ritmo_cs_min_km": f"{int(pace // 60)}:{int(round(pace % 60)):02d}",
            "r2": round(r2, 4), "puntos": len(pts),
            "confianza": "alta" if r2 >= 0.99 and len(pts) >= 4 else "media" if r2 >= 0.97 else "baja",
            "fuente": FUENTE_MANADA}


# ---------------------------------------------------------------------------
# Planificado vs ejecutado
# ---------------------------------------------------------------------------
def _day(s: str | None) -> str:
    return (s or "")[:10]


def compare_planned_vs_done(events: list[dict], activities: list[dict],
                            today: date | None = None) -> dict[str, Any]:
    """Empareja sesiones planificadas (events WORKOUT) con actividades del mismo
    día y deporte. Cumplimiento por duración: verde 80-120 %, amarillo 50-150 %,
    rojo fuera de eso o no realizada (día pasado)."""
    today = today or date.today()
    acts_by_key: dict[tuple[str, str], list[dict]] = {}
    for a in activities:
        acts_by_key.setdefault((_day(a.get("start_date_local")), a.get("type") or ""), []).append(a)
    rows = []
    for e in events:
        if e.get("category") != "WORKOUT":
            continue
        d, t = _day(e.get("start_date_local")), e.get("type") or ""
        cands = acts_by_key.get((d, t)) or []
        act = cands.pop(0) if cands else None
        planned = e.get("moving_time") or (e.get("workout_doc") or {}).get("duration")
        row = {"fecha": d, "tipo": t, "sesion": e.get("name"), "plan_min": round(planned / 60) if planned else None,
               "carga_plan": e.get("icu_training_load")}
        if act:
            done = act.get("moving_time") or 0
            row.update({"hecho_min": round(done / 60), "carga_real": act.get("icu_training_load"),
                        "actividad_id": act.get("id")})
            if planned:
                r = done / planned
                row["cumplimiento"] = "verde" if 0.8 <= r <= 1.2 else "amarillo" if 0.5 <= r <= 1.5 else "rojo"
            else:
                row["cumplimiento"] = "sin duración planificada"
        else:
            past = d and datetime.strptime(d, "%Y-%m-%d").date() < today
            row["cumplimiento"] = "rojo (no realizada)" if past else "pendiente"
        rows.append(row)
    extra = [{"fecha": _day(a.get("start_date_local")), "tipo": a.get("type"), "nombre": a.get("name")}
             for lst in acts_by_key.values() for a in lst]
    resumen: dict[str, int] = {}
    for r in rows:
        k = r["cumplimiento"].split(" ")[0]
        resumen[k] = resumen.get(k, 0) + 1
    return {"sesiones": rows, "actividades_sin_plan": extra, "resumen": resumen,
            "fuente": FUENTE_MANADA}


def summarize_load(wellness: list[dict]) -> dict[str, Any]:
    """Último CTL/ATL y forma (CTL−ATL) tal como los calcula Intervals."""
    rows = [w for w in wellness if w.get("ctl") is not None and w.get("atl") is not None]
    if not rows:
        return {"ok": False, "motivo": "sin datos de carga", "fuente": FUENTE_IV}
    last = rows[-1]
    return {"ok": True, "fecha": last.get("id"), "ctl_fitness": round(last["ctl"], 1),
            "atl_fatiga": round(last["atl"], 1), "forma_tsb": round(last["ctl"] - last["atl"], 1),
            "rampa": last.get("rampRate"), "fuente": FUENTE_IV}
