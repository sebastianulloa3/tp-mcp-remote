"""Bloques de entrenamiento WOLFPACK como datos (sin red, sin escribir).

Cada bloque es una lista de semanas; cada semana, sesiones por día (0 = lunes).
Las sesiones se escriben en el formato de texto de Intervals.icu para que
Intervals las convierta en entrenamientos estructurados (workout_doc) que se
sincronizan a Garmin y otros dispositivos compatibles.

Reglas WOLFPACK:
  - Intensidades por zonas del propio atleta en Intervals ("Z2 HR" = zona 2
    de frecuencia cardíaca configurada en su perfil). No se inventan ritmos,
    vatios ni pulsaciones: si sus zonas no están bien configuradas, el
    entrenamiento queda mal, así que se revisan antes de publicar.
  - Los bloques no llevan nombres ni datos de atletas: el atleta se asigna al
    publicar (iv_publish_block), con verificación de identidad y permisos.
  - external_id estable: wp:<atleta>:<bloque>:<fecha>:<slot>. Publicar dos
    veces actualiza; no duplica.
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

# Bajo esta línea, las zonas que cuentan como "baja intensidad" en 80/20.
ZONAS_BAJAS = {"Z1", "Z2"}

STRENGTH = {"type": "WeightTraining", "name": "FUERZA WOLFPACK", "description": "", "structured": False}


def _run(name: str, desc: str, steps: str) -> dict:
    return {"type": "Run", "name": name, "description": f"{desc}\n\n{steps}".strip(), "structured": True}


def _ride(name: str, desc: str, steps: str) -> dict:
    return {"type": "Ride", "name": name, "description": f"{desc}\n\n{steps}".strip(), "structured": True}


def _swim(name: str, desc: str, steps: str) -> dict:
    return {"type": "Swim", "name": name, "description": f"{desc}\n\n{steps}".strip(), "structured": True}


def _aerobic_run(km: int, label: str) -> dict:
    return _run(f"{label} {km} km · FC Z2",
                "Rodaje aeróbico controlado por frecuencia cardíaca. Si la FC sube, baja el ritmo "
                "o camina unos segundos. Conversación fluida todo el tiempo.",
                f"- {km}km Z2 HR")


def _quality(reps: int, on_min: int, off_min: int, semana: int) -> dict:
    return _run(f"Calidad {reps}×{on_min}' Z3 · S{semana}",
                "Calidad para mejorar velocidad crítica. Z3 CONTROLADA: fuerte pero sostenible, nunca a tope. "
                "En repeticiones cortas la FC tarda en subir: guíate también por sensación (RPE 6-7/10). "
                "Recuperación trotando suave.",
                "Calentamiento\n- 2km Z2 HR\n\n"
                f"Principal {reps}x\n- {on_min}m Z3 HR\n- {off_min}m Z1 HR\n\n"
                "Vuelta a la calma\n- 2km Z1 HR")


def _easy_ride(minutes: int, nombre: str) -> dict:
    main = minutes - 10
    return _ride(nombre,
                 "Bici aeróbica suave: suma resistencia sin impacto. Cadencia cómoda, terreno plano o rodillo.",
                 f"- 5m Z1 HR\n- {main}m Z2 HR\n- 5m Z1 HR")


# ---------------------------------------------------------------------------
# Media maratón (base aeróbica + calidad progresiva). 3 semanas.
# ---------------------------------------------------------------------------
def _mm_week(n: int, lun: int, mar: tuple[int, int, int], jue: int, dom: int) -> dict[int, list[dict]]:
    return {
        0: [_aerobic_run(lun, "Rodaje aeróbico")],
        1: [_quality(*mar, semana=n)],
        2: [STRENGTH],
        3: [_aerobic_run(jue, "Rodaje aeróbico")],
        4: [STRENGTH],
        5: [_easy_ride(60, "Bici aeróbica suave 60'")],
        6: [_run(f"Fondo {dom} km · FC Z2",
                 "Fondo aeróbico por frecuencia cardíaca. Ritmo tranquilo y constante; hidrátate.",
                 f"- {dom}km Z2 HR")],
    }


BLOCK_MEDIA_MARATON_3S = {
    "key": "mm21k-base-3s",
    "titulo": "Media maratón · base aeróbica + calidad Z3 · 3 semanas",
    "deporte_principal": "Run",
    "objetivo_km_semana": [30, 33, 35],
    "semanas": [
        _mm_week(1, 7, (6, 2, 2), 5, 11),
        _mm_week(2, 7, (4, 5, 3), 6, 12),
        _mm_week(3, 7, (3, 8, 3), 6, 14),
    ],
    "notas": "Volúmenes orientativos: se ajustan tras revisar las últimas 4 semanas del atleta.",
}


# ---------------------------------------------------------------------------
# Readaptación triatlón (vuelta tras meses sin entrenar). 21 días.
# ---------------------------------------------------------------------------
_RA_DESC = ("Readaptación: intensidad muy suave, RPE 2-3/10, Z1-Z2 baja. Si aparece dolor o molestia "
            "que cambie tu forma de correr, para y camina. Cuéntale al coach cómo te sentiste.")


def _walk_run(total: int, warm: int, reps: int, jog: int, walk: int, cool: int, semana: int,
              condicional: bool = False) -> dict:
    extra = (" Solo si toleraste bien las semanas anteriores; si no, repite el formato de la semana 2."
             if condicional else "")
    steps = f"Caminata\n- {warm}m Z1 HR caminando\n\n{reps}x\n- {jog}m Z2 HR trote muy suave\n- {walk}m Z1 HR caminando"
    if cool:
        steps += f"\n\nCaminata final\n- {cool}m Z1 HR caminando"
    return _run(f"Walk-run {total}' · readaptación S{semana}", _RA_DESC + extra, steps)


def _swim_tecnica(semana: int) -> dict:
    return _swim(f"Natación técnica suave · S{semana}",
                 _RA_DESC + " El contenido técnico de la parte central lo define el coach.",
                 "- 5m suave\n- 15m técnica\n- 5m suave")


def _ra_week(n: int, wr: dict, bike_min: int) -> dict[int, list[dict]]:
    bike = _easy_ride(bike_min, f"Bici suave {bike_min}' · readaptación S{n}")
    bike["description"] = _RA_DESC + "\n\n" + bike["description"].split("\n\n", 1)[1]
    return {1: [wr], 2: [bike], 3: [_swim_tecnica(n)], 5: [wr], 6: [bike]}


BLOCK_READAPTACION_21D = {
    "key": "tri-readaptacion-21d",
    "titulo": "Triatlón · readaptación 21 días (walk-run, bici y natación suaves)",
    "deporte_principal": "Run",
    "objetivo_km_semana": None,
    "semanas": [
        _ra_week(1, _walk_run(20, 5, 3, 1, 3, 3, 1), 30),
        _ra_week(2, _walk_run(25, 5, 3, 2, 3, 5, 2), 40),
        _ra_week(3, _walk_run(30, 5, 4, 3, 2, 5, 3, condicional=True), 45),
    ],
    "notas": ("Lunes y viernes descanso. Sin pruebas máximas, umbral, VO2max ni transiciones exigentes. "
              "La progresión no es automática: el coach confirma tolerancia antes de cada semana."),
}

BLOCKS = {b["key"]: b for b in (BLOCK_MEDIA_MARATON_3S, BLOCK_READAPTACION_21D)}


# ---------------------------------------------------------------------------
# Construcción de eventos y chequeos
# ---------------------------------------------------------------------------
_STEP = re.compile(r"^- (?:(\d+(?:\.\d+)?)(km|m)\b)(.*)$")


def parse_steps(description: str) -> list[dict[str, Any]]:
    """Lee los pasos de un texto Intervals (solo el subconjunto que usan estos bloques)."""
    out, mult = [], 1
    for raw in description.splitlines():
        line = raw.strip()
        m_rep = re.match(r"^(?:\w+\s)?(\d+)x$", line)
        if m_rep:
            mult = int(m_rep.group(1))
            continue
        if not line:
            mult = 1
            continue
        m = _STEP.match(line)
        if not m:
            continue
        val, unit, rest = float(m.group(1)), m.group(2), m.group(3)
        zone = re.search(r"\b(Z\d)\b", rest)
        out.append({"km": val * mult if unit == "km" else 0.0,
                    "min": val * mult if unit == "m" else 0.0,
                    "zona": zone.group(1) if zone else None})
    return out


def build_events(block_key: str, start_monday: str, athlete_id: str) -> list[dict]:
    """Eventos listos para POST /events/bulk?upsert=true (category WORKOUT)."""
    block = BLOCKS[block_key]
    start = date.fromisoformat(start_monday)
    if start.weekday() != 0:
        raise ValueError(f"{start_monday} no es lunes: los bloques empiezan en lunes.")
    events = []
    for w, week in enumerate(block["semanas"]):
        for dow, sessions in sorted(week.items()):
            d = start + timedelta(days=7 * w + dow)
            for slot, s in enumerate(sessions):
                events.append({
                    "category": "WORKOUT",
                    "start_date_local": f"{d.isoformat()}T00:00:00",
                    "type": s["type"],
                    "name": s["name"],
                    "description": s["description"],
                    "external_id": f"wp:{athlete_id}:{block_key}:{d.isoformat()}:{slot}",
                })
    return events


def block_checks(block_key: str) -> dict[str, Any]:
    """Resumen por semana: km por distancia fija, minutos por zona y % baja intensidad
    (solo sobre los pasos por tiempo; los pasos por distancia en Z1-Z2 suman como bajos
    pero sin minutos porque dependen del ritmo real del atleta)."""
    block = BLOCKS[block_key]
    weeks = []
    for i, week in enumerate(block["semanas"]):
        km = 0.0
        km_bajos = 0.0
        min_bajos = min_altos = 0.0
        sesiones = 0
        for sessions in week.values():
            for s in sessions:
                sesiones += 1
                for st in parse_steps(s["description"]):
                    if s["type"] == "Run":
                        km += st["km"]
                    low = st["zona"] in ZONAS_BAJAS or st["zona"] is None
                    if st["km"] and low:
                        km_bajos += st["km"]
                    if low:
                        min_bajos += st["min"]
                    else:
                        min_altos += st["min"]
        weeks.append({"semana": i + 1, "sesiones": sesiones, "km_carrera_fijos": round(km, 1),
                      "min_moderado_alto": round(min_altos), "min_bajos_por_tiempo": round(min_bajos),
                      "km_bajos_por_distancia": round(km_bajos, 1),
                      "objetivo_km": (block["objetivo_km_semana"] or [None] * 3)[i]})
    return {"bloque": block_key, "titulo": block["titulo"], "semanas": weeks, "notas": block["notas"]}
