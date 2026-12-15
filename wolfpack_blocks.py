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

# ---------------------------------------------------------------------------
# Wolfie · De 0 a Finisher · primer olímpico (5150) · 20 semanas.
# Plan genérico para novatos que entrenan a distancia. 3:1 carga/descarga,
# ~80 % en Z1-Z2, calidad solo desde la semana 9 y máximo 2 por semana.
# ---------------------------------------------------------------------------
_W_FASES = (["Ignición"] * 3 + ["Descarga"] + ["Base"] * 3 + ["Descarga"] + ["Construcción"] * 3
            + ["Descarga + pruebas"] + ["Específica"] * 3 + ["Descarga + sprint"] + ["Específica"]
            + ["Afinamiento"] * 2 + ["Semana de carrera"])
_W_REGLA = ("Si la sesión dice suave, es suave: puedes hablar en frases completas. Dolor que cambia tu forma "
            "de moverte = paras y le cuentas al coach. SOLO X HOY.")


def _wdesc(sem: int, texto: str) -> str:
    return f"Semana {sem} de 20 · {_W_FASES[sem - 1]}\n{texto} {_W_REGLA}"


def _w_swim_tec(sem: int, total: int) -> dict:
    main = total - 200 - 300 - 100
    reps = max(main // 100, 1)
    cool = 100 + (main - reps * 100)
    return _swim(f"Nado técnica {total} m",
                 _wdesc(sem, "Técnica antes que metros: exhala debajo del agua, cabeza abajo y cadera arriba. "
                             "Los ejercicios de técnica los eliges del módulo del agua del cuaderno."),
                 f"- 200mtr Suave\n\n6x\n- 50mtr Técnica\n- 15s intensity=rest\n\n"
                 f"{reps}x\n- 100mtr RPE 3-4/10\n- 20s intensity=rest\n\n- {cool}mtr Suave")


def _w_swim_aer(sem: int, total: int) -> dict:
    main = total - 300 - 200 - 100
    reps = max(main // 200, 1)
    cool = 100 + (main - reps * 200)
    return _swim(f"Nado aeróbico {total} m",
                 _wdesc(sem, "Nado continuo y cómodo. Si necesitas, para en la pared unos segundos y sigue."),
                 f"- 300mtr Suave\n\n4x\n- 50mtr Técnica\n- 15s intensity=rest\n\n"
                 f"{reps}x\n- 200mtr RPE 4/10\n- 20s intensity=rest\n\n- {cool}mtr Suave")


def _w_swim_umbral(sem: int, reps: int, dist: int) -> dict:
    total = 300 + 200 + reps * dist + 200
    return _swim(f"Nado umbral {reps}×{dist} m",
                 _wdesc(sem, "Calidad controlada: fuerte pero sostenible, todas las repeticiones al mismo ritmo. "
                             "Si la última sale mucho más lenta, arrancaste muy rápido."),
                 f"- 300mtr Suave\n\n4x\n- 50mtr Técnica\n- 15s intensity=rest\n\n"
                 f"{reps}x\n- {dist}mtr RPE 6/10\n- 25s intensity=rest\n\n- 200mtr Suave")


def _w_swim_prueba(sem: int, partida: bool) -> dict:
    if partida:
        return _swim("Prueba de partida · nado 400 m",
                     _wdesc(sem, "Prueba de partida: 400 m continuos a esfuerzo 6/10. Si necesitas parar, para en "
                                 "la pared y sigue; anota el tiempo total en el cuaderno."),
                     "- 200mtr Suave\n\n4x\n- 25mtr Técnica\n- 15s intensity=rest\n\n"
                     "- 400mtr RPE 6/10 prueba\n- 100mtr Suave")
    return _swim("Prueba de nado 400/200 m",
                 _wdesc(sem, "Prueba para ajustar zonas: 400 m al mejor esfuerzo parejo, descanso, y 200 m igual. "
                             "Anota los dos tiempos en el cuaderno."),
                 "- 300mtr Suave\n\n4x\n- 50mtr Técnica\n- 15s intensity=rest\n\n"
                 "- 400mtr RPE 8/10 prueba\n- 3m intensity=rest\n- 200mtr RPE 8/10 prueba\n\n- 200mtr Suave")


def _w_swim_abiertas(sem: int, minutos: int) -> dict:
    reps = (minutos - 20) // 5
    return _swim(f"Aguas abiertas {minutos}'",
                 _wdesc(sem, "Primera vez en aguas abiertas: neopreno si lo tienes, nunca nades solo y entra "
                             "despacio. Mira al frente cada 6 a 8 brazadas."),
                 f"- 10m Suave\n\n{reps}x\n- 4m RPE 4/10 mirando al frente\n- 1m intensity=rest\n\n- 10m Suave")


def _w_ride(sem: int, minutos: int) -> dict:
    return _ride(f"Bici Z2 {minutos}'",
                 _wdesc(sem, "Bici aeróbica: cadencia suelta (80-90), terreno plano o rodillo. Come y toma a "
                             "horario si pasa de 75'."),
                 f"- 10m Z1 HR\n- {minutos - 15}m Z2 HR\n- 5m Z1 HR")


def _w_ride_cadencia(sem: int, minutos: int) -> dict:
    resto = minutos - 10 - 24 - 5
    return _ride(f"Rodillo cadencia {minutos}'",
                 _wdesc(sem, "Rodillo o ruta plana. Los bloques de cadencia van con piernas rápidas (95 rpm o más) sin subir el pulso."),
                 f"- 10m Z1 HR\n\n4x\n- 4m Z2 HR cadencia alta\n- 2m Z1 HR\n\n- {resto}m Z2 HR\n- 5m Z1 HR")


def _w_ride_calidad(sem: int, reps: int, on: int, minutos: int) -> dict:
    resto = minutos - 15 - reps * (on + 3) - 10
    fondo = f"- {resto}m Z2 HR\n" if resto >= 5 else ""
    return _ride(f"Bici calidad {reps}×{on}' Z3",
                 _wdesc(sem, "Calidad controlada: Z3 fuerte pero sostenible, nunca a tope. Recupera suave."),
                 f"- 15m Z2 HR\n\n{reps}x\n- {on}m Z3 HR\n- 3m Z1 HR\n\n{fondo}- 10m Z1 HR")


def _w_ride_prueba(sem: int, partida: bool) -> dict:
    rpe = "6/10" if partida else "7/10"
    return _ride("Prueba de bici 20'",
                 _wdesc(sem, f"Prueba: 20' a esfuerzo {rpe} parejo, en rodillo o en ruta plana sin semáforos. "
                             "Anota distancia y pulso promedio en el cuaderno."),
                 f"- 15m Z2 HR\n- 20m RPE {rpe} prueba\n- 10m Z1 HR")


def _w_walk_run(sem: int, reps: int, trote: int, camina: int) -> dict:
    total = 5 + reps * (trote + camina) + 5
    return _run(f"Caminar-trotar {total}'",
                _wdesc(sem, "Caminar no es fallar: así se construyen tendones sin lesiones. Trote muy suave, "
                            "pasos cortos."),
                f"- 5m Z1 HR caminando\n\n{reps}x\n- {trote}m Z2 HR trote suave\n- {camina}m Z1 HR caminando"
                f"\n\n- 5m Z1 HR caminando")


def _w_run(sem: int, minutos: int, nombre: str = "Carrera Z2") -> dict:
    return _run(f"{nombre} {minutos}'",
                _wdesc(sem, "Rodaje fácil por pulso. Si la FC sube, baja el ritmo o camina unos segundos."),
                f"- 5m Z1 HR\n- {minutos - 10}m Z2 HR\n- 5m Z1 HR")


def _w_run_calidad(sem: int, reps: int, on: int, off: int = 2) -> dict:
    return _run(f"Carrera calidad {reps}×{on}' Z3",
                _wdesc(sem, "Calidad controlada: Z3 fuerte pero sostenible (RPE 6-7/10). Recupera trotando suave."),
                f"- 10m Z2 HR\n\n{reps}x\n- {on}m Z3 HR\n- {off}m Z1 HR\n\n- 10m Z1 HR")


def _w_run_prueba(sem: int, partida: bool) -> dict:
    texto = ("Prueba de partida: 20' a esfuerzo 5-6/10; si toca caminar, camina y sigue."
             if partida else "Prueba: 20' al mejor esfuerzo parejo (7/10).")
    rpe = "5-6/10" if partida else "7/10"
    return _run("Prueba de carrera 20'",
                _wdesc(sem, texto + " Anota distancia y pulso promedio en el cuaderno."),
                f"- 10m Z1 HR\n- 20m RPE {rpe} prueba\n- 5m Z1 HR")


def _w_brick(n: str, sem: int, bici: int, trote: int) -> list[dict]:
    ride = _ride(f"Brick {n} · 1/2 Bici {bici}'",
                 _wdesc(sem, f"Brick: al terminar cambia a tenis rápido (practica la T2) y sal a trotar {trote}'."),
                 f"- 10m Z1 HR\n- {bici - 15}m Z2 HR\n- 5m Z1 HR")
    run = _run(f"Brick {n} · 2/2 Carrera {trote}'",
               _wdesc(sem, "Piernas prestadas los primeros minutos: es normal. Pasos cortos y pulso en Z2."),
               f"- {trote}m Z2 HR")
    return [ride, run]


def _w_brick_olimpico(sem: int) -> list[dict]:
    ride = _ride("Brick ritmo olímpico · 1/2 Bici 90'",
                 _wdesc(sem, "Ensayo de ritmo de carrera: dos bloques en Z3 controlada y come como el día de la "
                             "carrera. Al terminar, T2 rápida."),
                 "- 15m Z2 HR\n\n2x\n- 15m Z3 HR\n- 5m Z1 HR\n\n- 25m Z2 HR\n- 10m Z1 HR")
    run = _run("Brick ritmo olímpico · 2/2 Carrera 20'",
               _wdesc(sem, "Los primeros 10' a ritmo de carrera, el resto suave."),
               "- 10m Z3 HR\n- 10m Z2 HR")
    return [ride, run]


def _w_sprint(sem: int) -> list[dict]:
    nota = ("Sprint de ensayo (750 m / 20 km / 5 km) a esfuerzo 6/10, con transiciones reales. Si tienes un "
            "sprint inscrito este fin de semana, haz la carrera en lugar de esta simulación.")
    return [_swim("Sprint de ensayo · 1/3 Nado 750 m", _wdesc(sem, nota),
                  "- 100mtr Suave\n- 750mtr RPE 6/10"),
            _ride("Sprint de ensayo · 2/3 Bici 45'", _wdesc(sem, nota), "- 45m Z2 HR"),
            _run("Sprint de ensayo · 3/3 Carrera 30'", _wdesc(sem, nota), "- 30m Z2 HR")]


def _w_fuerza(sem: int) -> dict:
    fase = _W_FASES[sem - 1]
    if fase.startswith("Descarga") or fase == "Afinamiento":
        txt = "Solo movilidad y activación ligera, 10 a 15 min."
    else:
        txt = ("Fuerza en casa 25-30 min (WP · Fuerza en casa y movilidad v1): sentadilla, zancada, puente de "
               "glúteo, plancha y remo con banda. Control y sin llegar al fallo.")
    return {"type": "WeightTraining", "name": "Fuerza y movilidad", "description": _wdesc(sem, txt),
            "structured": False}


def _w_carrera() -> list[dict]:
    nota = ("DÍA DE CARRERA · Olímpico 1,5 km / 40 km / 10 km. Nado: sal por un lado del grupo, a tu ritmo. "
            "Bici: los primeros 10' más suave de lo que quieres; come y toma a horario. Trote: arranca lento, "
            "termina fuerte. Nada nuevo hoy. Ejecuta lo que entrenaste.")
    return [{"type": "Swim", "name": "Carrera · 1/3 Nado 1,5 km", "description": _wdesc(20, nota), "structured": False},
            {"type": "Ride", "name": "Carrera · 2/3 Bici 40 km", "description": _wdesc(20, nota), "structured": False},
            {"type": "Run", "name": "Carrera · 3/3 Trote 10 km", "description": _wdesc(20, nota), "structured": False}]


def _w_semana(sem: int, mar, mie, jue, vie, sab, dom, fuerza: bool = True) -> dict[int, list[dict]]:
    def lst(x):
        return x if isinstance(x, list) else [x]
    week = {1: lst(mar) + ([_w_fuerza(sem)] if fuerza else []), 2: lst(mie), 3: lst(jue), 4: lst(vie),
            5: lst(sab)}
    if dom is not None:
        week[6] = lst(dom)
    return week


def _w_semanas() -> list[dict[int, list[dict]]]:
    S = []
    S.append(_w_semana(1, _w_swim_tec(1, 800), _w_ride(1, 40), _w_walk_run(1, 5, 1, 1),
                       _w_swim_prueba(1, True), _w_ride_prueba(1, True), _w_run_prueba(1, True)))
    S.append(_w_semana(2, _w_swim_tec(2, 1000), _w_ride(2, 45), _w_walk_run(2, 5, 2, 1),
                       _w_swim_aer(2, 1000), _w_ride(2, 60), _w_walk_run(2, 5, 3, 1)))
    S.append(_w_semana(3, _w_swim_tec(3, 1200), _w_ride(3, 50), _w_walk_run(3, 5, 3, 1),
                       _w_swim_aer(3, 1200), _w_ride(3, 70), _w_walk_run(3, 5, 4, 1)))
    S.append(_w_semana(4, _w_swim_tec(4, 800), _w_ride(4, 40), _w_walk_run(4, 4, 2, 1),
                       _w_swim_aer(4, 800), _w_ride(4, 45), _w_walk_run(4, 4, 3, 1)))
    S.append(_w_semana(5, _w_swim_tec(5, 1200), _w_ride_cadencia(5, 50), _w_run(5, 30, "Trote continuo"),
                       _w_swim_aer(5, 1400), _w_ride(5, 75), _w_run(5, 35, "Trote continuo")))
    S.append(_w_semana(6, _w_swim_tec(6, 1400), _w_ride(6, 55), _w_run(6, 35),
                       _w_swim_aer(6, 1400), _w_brick("01", 6, 45, 15), _w_run(6, 40)))
    S.append(_w_semana(7, _w_swim_tec(7, 1600), _w_ride_cadencia(7, 60), _w_run(7, 40),
                       _w_swim_aer(7, 1600), _w_ride(7, 90), _w_run(7, 45)))
    S.append(_w_semana(8, _w_swim_tec(8, 1000), _w_ride(8, 45), _w_run(8, 30),
                       _w_swim_aer(8, 1200), _w_ride(8, 60), _w_run(8, 35)))
    S.append(_w_semana(9, _w_swim_tec(9, 1600), _w_ride(9, 60), _w_run_calidad(9, 2, 8),
                       _w_swim_aer(9, 1800), _w_ride(9, 90), _w_run(9, 50)))
    S.append(_w_semana(10, _w_swim_umbral(10, 4, 250), _w_ride_calidad(10, 3, 8, 60), _w_run(10, 40),
                       _w_swim_aer(10, 1800), _w_ride(10, 90), _w_run(10, 50)))
    S.append(_w_semana(11, _w_swim_tec(11, 1800), _w_ride_cadencia(11, 60), _w_run_calidad(11, 3, 8),
                       _w_swim_umbral(11, 5, 200), _w_brick("02", 11, 75, 25), _w_run(11, 55)))
    S.append(_w_semana(12, _w_swim_tec(12, 1200), _w_ride(12, 45), _w_run(12, 30),
                       _w_swim_prueba(12, False), _w_ride_prueba(12, False), _w_run_prueba(12, False)))
    S.append(_w_semana(13, _w_swim_aer(13, 2000), _w_ride_calidad(13, 3, 10, 75), _w_run_calidad(13, 4, 6),
                       _w_swim_abiertas(13, 40), _w_ride(13, 105), _w_run(13, 55)))
    S.append(_w_semana(14, _w_swim_aer(14, 2000), _w_ride_cadencia(14, 60), _w_run_calidad(14, 3, 10, 3),
                       _w_swim_aer(14, 2000), _w_brick_olimpico(14), _w_run(14, 60)))
    S.append(_w_semana(15, _w_swim_umbral(15, 6, 250), _w_ride_calidad(15, 3, 12, 80), _w_run(15, 45),
                       _w_swim_aer(15, 2200), _w_brick("03", 15, 100, 30), _w_run(15, 60)))
    S.append(_w_semana(16, _w_swim_tec(16, 1400), _w_ride(16, 45), _w_run(16, 30),
                       _w_swim_aer(16, 1000), _w_sprint(16), None))
    S.append(_w_semana(17, _w_swim_aer(17, 2400), _w_ride_calidad(17, 3, 10, 60), _w_run_calidad(17, 3, 10, 3),
                       _w_swim_aer(17, 2000), _w_ride(17, 120), _w_run(17, 65)))
    S.append(_w_semana(18, _w_swim_aer(18, 1800), _w_ride_calidad(18, 3, 5, 50), _w_run(18, 40),
                       _w_swim_umbral(18, 4, 200), _w_brick("04", 18, 60, 15), _w_run(18, 45)))
    S.append(_w_semana(19, _w_swim_aer(19, 1400), _w_ride_calidad(19, 3, 4, 45), _w_run_calidad(19, 3, 3),
                       _w_swim_aer(19, 1200), _w_ride(19, 60), _w_run(19, 35)))
    S.append(_w_semana(20, _w_swim_umbral(20, 4, 100), _w_ride_calidad(20, 3, 2, 40), _w_run_calidad(20, 3, 1),
                       _w_swim_tec(20, 800), _w_brick("activación", 20, 20, 10), _w_carrera(), fuerza=False))
    return S


BLOCK_WOLFIE_0_FINISHER_5150 = {
    "key": "wolfie-0-finisher-5150-20s",
    "titulo": "Wolfie · De 0 a Finisher · primer olímpico 5150 · 20 semanas",
    "deporte_principal": "Triathlon",
    "objetivo_km_semana": None,
    "semanas": _w_semanas(),
    "notas": ("Plan genérico 80/20 para novatos que entrenan a distancia, por pulso y sensación. Lunes descanso; "
              "los días se pueden mover sin juntar bici larga y carrera larga antes de la semana 9. "
              "Se usa con el cuaderno De 0 a Finisher de Wolfie."),
}

# ---------------------------------------------------------------------------
# Wolfie · IRONMAN 70.3 · 28 semanas (pensado para el 70.3 de Cartagena).
# Plan genérico 80/20 para quien ya terminó un sprint u olímpico, o entrena
# 4-6 h por semana en los tres deportes. 3:1 carga/descarga, calidad desde la
# semana 9, pruebas en las semanas 1, 12 y 24, olímpico de ensayo en la 16.
# Las sesiones siguen las carpetas WP · Base 70.3 · Sesiones clave v1,
# WP · Bricks y transiciones v1 y WP · Fuerza en casa y movilidad v1.
# ---------------------------------------------------------------------------
_H_FASES = (["Base 1"] * 3 + ["Descarga"] + ["Base 2"] * 3 + ["Descarga"]
            + ["Construcción 1"] * 3 + ["Descarga + pruebas"] + ["Construcción 2"] * 3
            + ["Descarga + olímpico de ensayo"] + ["Específica 1"] * 3 + ["Descarga"]
            + ["Específica 2"] * 3 + ["Descarga + pruebas"] + ["Pico"] * 2 + ["Afinamiento"]
            + ["Semana de carrera"])
_H_REGLA = ("Suave es suave: puedes hablar en frases completas. Dolor que cambia tu forma de moverte = "
            "paras y le cuentas al coach. SOLO X HOY.")


def _hdesc(sem: int, texto: str) -> str:
    return f"Semana {sem} de 28 · {_H_FASES[sem - 1]}\n{texto} {_H_REGLA}"


def _h_swim_tec(sem: int, total: int) -> dict:
    main = total - 300 - 400 - 200
    reps = max(main // 200, 1)
    cool = 200 + (main - reps * 200)
    return _swim(f"Nado técnica {total} m",
                 _hdesc(sem, "Técnica y respiración bilateral. Los ejercicios de técnica los eliges tú: "
                             "una brazada, puños cerrados o tocar hombro."),
                 f"- 300mtr Suave\n\n8x\n- 50mtr Técnica\n- 15s intensity=rest\n\n"
                 f"{reps}x\n- 200mtr RPE 3-4/10\n- 20s intensity=rest\n\n- {cool}mtr Suave")


def _h_swim_aer(sem: int, total: int) -> dict:
    main = total - 400 - 200 - 200
    reps = max(main // 400, 1)
    cool = 200 + (main - reps * 400)
    return _swim(f"Nado aeróbico {total} m",
                 _hdesc(sem, "Nado continuo y cómodo, mirando al frente cada 6 a 8 brazadas como en el mar."),
                 f"- 400mtr Suave\n\n4x\n- 50mtr Técnica\n- 15s intensity=rest\n\n"
                 f"{reps}x\n- 400mtr RPE 4/10\n- 20s intensity=rest\n\n- {cool}mtr Suave")


def _h_swim_umbral(sem: int, reps: int, dist: int) -> dict:
    return _swim(f"Nado umbral {reps}×{dist} m",
                 _hdesc(sem, "Umbral controlado: fuerte pero sostenible (RPE 6/10, o CSS más 2 a 4 s por 100 m si "
                             "ya la conoces). Todas las repeticiones al mismo ritmo."),
                 f"- 300mtr Suave\n\n6x\n- 50mtr Técnica\n- 15s intensity=rest\n\n"
                 f"{reps}x\n- {dist}mtr RPE 6/10\n- 25s intensity=rest\n\n- 200mtr Suave")


def _h_swim_prueba(sem: int) -> dict:
    return _swim("Prueba de nado 400/200 m",
                 _hdesc(sem, "Prueba para sacar tu CSS: 400 m al mejor esfuerzo parejo, descanso, y 200 m igual. "
                             "Anota los dos tiempos."),
                 "- 300mtr Suave\n\n4x\n- 50mtr Técnica\n- 15s intensity=rest\n\n"
                 "- 400mtr RPE 8/10 prueba\n- 3m intensity=rest\n- 200mtr RPE 8/10 prueba\n\n- 200mtr Suave")


def _h_swim_abiertas(sem: int, minutos: int, continuo: bool = False) -> dict:
    if continuo:
        return _swim(f"Aguas abiertas {minutos}' continuo",
                     _hdesc(sem, "Ensayo de los 1,9 km: neopreno si es legal, nunca nades solo. Salida controlada, "
                                 "busca pies y mira al frente cada 6 a 8 brazadas."),
                     f"- 10m Suave\n- {minutos - 15}m RPE 5/10 ritmo de carrera\n- 5m Suave")
    reps = (minutos - 20) // 5
    return _swim(f"Aguas abiertas {minutos}'",
                 _hdesc(sem, "Aguas abiertas: neopreno si lo tienes y nunca nades solo. Practica orientarte, "
                             "nadar en grupo y rodear boyas."),
                 f"- 10m Suave\n\n{reps}x\n- 4m RPE 4/10 mirando al frente\n- 1m intensity=rest\n\n- 10m Suave")


def _h_ride(sem: int, minutos: int, nombre: str = "Bici fondo Z2") -> dict:
    return _ride(f"{nombre} {minutos}'",
                 _hdesc(sem, "Fondo aeróbico: cadencia 80-90, ensaya posición y come y toma a horario "
                             "(cada 20' algo, cada 15' un sorbo) desde el minuto 30."),
                 f"- 15m Z1 HR\n- {minutos - 20}m Z2 HR\n- 5m Z1 HR")


def _h_ride_cadencia(sem: int, minutos: int) -> dict:
    resto = minutos - 10 - 30 - 5
    return _ride(f"Rodillo cadencia {minutos}'",
                 _hdesc(sem, "Rodillo o ruta plana. Bloques con piernas rápidas (95 rpm o más) sin subir el pulso."),
                 f"- 10m Z1 HR\n\n5x\n- 4m Z2 HR cadencia alta\n- 2m Z1 HR\n\n- {resto}m Z2 HR\n- 5m Z1 HR")


def _h_ride_calidad(sem: int, reps: int, on: int, minutos: int, rec: int = 5) -> dict:
    resto = minutos - 15 - reps * (on + rec) - 10
    fondo = f"- {resto}m Z2 HR\n" if resto >= 5 else ""
    return _ride(f"Bici ritmo 70.3 {reps}×{on}' Z3",
                 _hdesc(sem, "Ritmo 70.3: Z3 fuerte pero sostenible, en posición de carrera. Nunca a tope."),
                 f"- 15m Z2 HR\n\n{reps}x\n- {on}m Z3 HR\n- {rec}m Z1 HR\n\n{fondo}- 10m Z1 HR")


def _h_ride_largo_ritmo(sem: int, minutos: int, reps: int, on: int) -> dict:
    resto = minutos - 20 - reps * (on + 10) - 10
    return _ride(f"Bici larga con ritmo 70.3 {minutos}'",
                 _hdesc(sem, "Fondo largo con bloques a ritmo de carrera. Ensaya la nutrición del día de la "
                             "carrera: 60-90 g de carbohidrato por hora y sales si sudas mucho."),
                 f"- 20m Z2 HR\n\n{reps}x\n- {on}m Z3 HR\n- 10m Z2 HR\n\n- {resto}m Z2 HR\n- 10m Z1 HR")


def _h_ride_prueba(sem: int) -> dict:
    return _ride("Prueba de bici 20'",
                 _hdesc(sem, "Prueba: 20' al mejor esfuerzo parejo (RPE 8/10), en rodillo o ruta plana sin "
                             "semáforos. Anota potencia o distancia y pulso promedio para ajustar zonas."),
                 "- 15m Z2 HR\n- 20m RPE 8/10 prueba\n- 10m Z1 HR")


def _h_run(sem: int, minutos: int, nombre: str = "Carrera Z2") -> dict:
    return _run(f"{nombre} {minutos}'",
                _hdesc(sem, "Rodaje fácil por pulso. Si la FC sube, baja el ritmo o camina unos segundos."),
                f"- 10m Z1 HR\n- {minutos - 15}m Z2 HR\n- 5m Z1 HR")


def _h_run_rectas(sem: int, minutos: int) -> dict:
    resto = minutos - 10 - 6 - 5
    return _run(f"Carrera Z2 con rectas {minutos}'",
                _hdesc(sem, "Rodaje fácil y al final rectas de 15\" sueltas, no sprints. Técnica: pasos cortos y "
                            "rápidos."),
                f"- 10m Z1 HR\n- {resto}m Z2 HR\n\n6x\n- 15s RPE 7/10 recta\n- 45s Z1 HR\n\n- 5m Z1 HR")


def _h_run_fondo(sem: int, minutos: int) -> dict:
    return _run(f"Fondo carrera {minutos}'",
                _hdesc(sem, "Fondo aeróbico por pulso. Lleva hidratación si pasa de 75' y ensaya tu gel."),
                f"- 10m Z1 HR\n- {minutos - 15}m Z2 HR\n- 5m Z1 HR")


def _h_run_umbral(sem: int, reps: int, on: int, off: int = 2) -> dict:
    return _run(f"Carrera umbral {reps}×{on}' Z3",
                _hdesc(sem, "Umbral controlado (RPE 6-7/10): ritmo estable, la última igual que la primera. "
                            "Recupera trotando suave."),
                f"- 10m Z1 HR\n\n4x\n- 15s RPE 7/10 aceleración\n- 45s Z1 HR\n\n"
                f"{reps}x\n- {on}m Z3 HR\n- {off}m Z1 HR\n\n- 8m Z1 HR")


def _h_run_prueba(sem: int) -> dict:
    return _run("Prueba de carrera 20'",
                _hdesc(sem, "Prueba: 20' al mejor esfuerzo parejo (RPE 8/10) en plano. Anota distancia y pulso "
                            "promedio para ajustar zonas."),
                "- 15m Z1 HR\n- 20m RPE 8/10 prueba\n- 5m Z1 HR")


def _h_trote_post(sem: int, minutos: int) -> dict:
    return _run(f"Trote después de bici {minutos}'",
                _hdesc(sem, "Sales de la bici del día: T2 rápida y trote suave. Piernas prestadas los primeros "
                            "minutos, es normal."),
                f"- {minutos}m Z2 HR")


def _h_brick(n: str, etiqueta: str, sem: int, bici: int, trote: int, z3_bici: int = 0, z3_trote: int = 0) -> list[dict]:
    if z3_bici:
        pasos_bici = f"- 15m Z1 HR\n- {bici - 15 - z3_bici - 10}m Z2 HR\n- {z3_bici}m Z3 HR\n- 10m Z2 HR"
    else:
        pasos_bici = f"- 15m Z1 HR\n- {bici - 20}m Z2 HR\n- 5m Z1 HR"
    pasos_trote = (f"- 5m Z2 HR\n- {z3_trote}m Z3 HR\n- {trote - 5 - z3_trote}m Z2 HR" if z3_trote
                   else f"- {trote}m Z2 HR")
    ride = _ride(f"Brick {n} · {etiqueta} · 1/2 Bici {bici}'",
                 _hdesc(sem, f"Brick: prepara tenis y agua. Al terminar, T2 rápida y sal a trotar {trote}'. "
                             "Come y toma como el día de la carrera."),
                 pasos_bici)
    run = _run(f"Brick {n} · {etiqueta} · 2/2 Carrera {trote}'",
               _hdesc(sem, "Empieza después de la bici. Anota el tiempo de cambio. Pasos cortos hasta que las "
                           "piernas vuelvan."),
               pasos_trote)
    return [ride, run]


def _h_olimpico_ensayo(sem: int) -> list[dict]:
    nota = ("Olímpico de ensayo (1,5 km / 40 km / 10 km) con transiciones reales. Si tienes un olímpico o sprint "
            "inscrito este fin de semana, haz la carrera en lugar de esta simulación. Ensaya ritmo 70.3, no ritmo "
            "olímpico.")
    return [_swim("Olímpico de ensayo · 1/3 Nado 1,5 km", _hdesc(sem, nota), "- 200mtr Suave\n- 1500mtr RPE 6/10"),
            _ride("Olímpico de ensayo · 2/3 Bici 75'", _hdesc(sem, nota), "- 10m Z2 HR\n- 60m Z3 HR\n- 5m Z2 HR"),
            _run("Olímpico de ensayo · 3/3 Carrera 50'", _hdesc(sem, nota), "- 10m Z2 HR\n- 35m Z3 HR\n- 5m Z1 HR")]


def _h_fuerza(sem: int) -> dict:
    fase = _H_FASES[sem - 1]
    if fase.startswith("Descarga") or fase in ("Afinamiento", "Pico"):
        txt = "Solo movilidad: Tobillo, cadera y columna, y Hombro y tórax (WP · Fuerza en casa y movilidad v1)."
    elif sem % 2:
        txt = "Fuerza A · Empuje, pierna y core (WP · Fuerza en casa y movilidad v1). Deja 2-3 repeticiones en reserva."
    else:
        txt = "Fuerza B · Tirón, posterior y core (WP · Fuerza en casa y movilidad v1). Deja 2-3 repeticiones en reserva."
    return {"type": "WeightTraining", "name": "Fuerza y movilidad", "description": _hdesc(sem, txt),
            "structured": False}


def _h_carrera() -> list[dict]:
    nota = ("DÍA DE CARRERA · IRONMAN 70.3: 1,9 km / 90 km / 21,1 km. Nado: sal controlado y busca pies. Bici: los "
            "primeros 20' más suave de lo que quieres, después ritmo 70.3; come y toma a horario desde el minuto 15. "
            "Media maratón: los primeros 5 km frenado, en Cartagena el calor manda; hidrátate en cada puesto. "
            "Nada nuevo hoy. Ejecuta lo que entrenaste.")
    return [{"type": "Swim", "name": "Carrera · 1/3 Nado 1,9 km", "description": _hdesc(28, nota), "structured": False},
            {"type": "Ride", "name": "Carrera · 2/3 Bici 90 km", "description": _hdesc(28, nota), "structured": False},
            {"type": "Run", "name": "Carrera · 3/3 Media maratón 21,1 km", "description": _hdesc(28, nota),
             "structured": False}]


def _h_semana(sem: int, mar, mie, jue, vie, sab, dom, fuerza: bool = True) -> dict[int, list[dict]]:
    def lst(x):
        return x if isinstance(x, list) else [x]
    week = {1: lst(mar) + ([_h_fuerza(sem)] if fuerza else []), 2: lst(mie), 3: lst(jue), 4: lst(vie),
            5: lst(sab)}
    if dom is not None:
        week[6] = lst(dom)
    return week


def _h_semanas() -> list[dict[int, list[dict]]]:
    S = []
    a = S.append
    # Base 1 (semana 1 con pruebas de partida)
    a(_h_semana(1, _h_swim_tec(1, 1500), _h_ride_cadencia(1, 60), _h_run(1, 40),
                _h_swim_prueba(1), _h_ride_prueba(1), _h_run_prueba(1)))
    a(_h_semana(2, _h_swim_tec(2, 1800), _h_ride(2, 60, "Bici Z2"), _h_run(2, 40),
                _h_swim_aer(2, 2000), _h_ride(2, 90), _h_run_fondo(2, 50)))
    a(_h_semana(3, _h_swim_tec(3, 2000), _h_ride_cadencia(3, 65), _h_run(3, 45),
                _h_swim_aer(3, 2200), _h_ride(3, 105), _h_run_fondo(3, 55)))
    a(_h_semana(4, _h_swim_tec(4, 1500), _h_ride(4, 45, "Bici Z2"), _h_run(4, 30),
                _h_swim_aer(4, 1600), _h_ride(4, 75), _h_run_fondo(4, 40)))
    # Base 2
    a(_h_semana(5, _h_swim_tec(5, 2000), _h_ride_cadencia(5, 70), _h_run_rectas(5, 45),
                _h_swim_aer(5, 2400), _h_ride(5, 120), _h_run_fondo(5, 60)))
    a(_h_semana(6, _h_swim_tec(6, 2200), _h_ride(6, 70, "Bici Z2"), _h_run(6, 50),
                _h_swim_aer(6, 2400), _h_brick("01", "Adaptación", 6, 105, 15), _h_run_fondo(6, 65)))
    a(_h_semana(7, _h_swim_tec(7, 2400), _h_ride_cadencia(7, 75), _h_run_rectas(7, 50),
                _h_swim_aer(7, 2600), _h_ride(7, 135), _h_run_fondo(7, 70)))
    a(_h_semana(8, _h_swim_tec(8, 1600), _h_ride(8, 50, "Bici Z2"), _h_run(8, 35),
                _h_swim_aer(8, 1800), _h_ride(8, 90), _h_run_fondo(8, 45)))
    # Construcción 1
    a(_h_semana(9, _h_swim_umbral(9, 5, 300), [_h_ride_calidad(9, 3, 10, 75), _h_trote_post(9, 15)],
                _h_run_umbral(9, 2, 8), _h_swim_aer(9, 2600), _h_ride(9, 150), _h_run_fondo(9, 75)))
    a(_h_semana(10, _h_swim_umbral(10, 6, 300), [_h_ride_calidad(10, 3, 12, 80), _h_trote_post(10, 15)],
                _h_run(10, 50), _h_swim_aer(10, 2800), _h_brick("02", "Resistencia", 10, 150, 25),
                _h_run_fondo(10, 70)))
    a(_h_semana(11, _h_swim_umbral(11, 4, 500), [_h_ride_calidad(11, 3, 15, 85), _h_trote_post(11, 20)],
                _h_run_umbral(11, 3, 8), _h_swim_aer(11, 3000), _h_ride(11, 165), _h_run_fondo(11, 80)))
    a(_h_semana(12, _h_swim_tec(12, 1600), _h_ride(12, 50, "Bici Z2"), _h_run(12, 35),
                _h_swim_prueba(12), _h_ride_prueba(12), _h_run_prueba(12)))
    # Construcción 2
    a(_h_semana(13, _h_swim_umbral(13, 5, 400), [_h_ride_calidad(13, 2, 20, 90), _h_trote_post(13, 20)],
                _h_run_umbral(13, 3, 10), _h_swim_abiertas(13, 45), _h_ride(13, 180), _h_run_fondo(13, 85)))
    a(_h_semana(14, _h_swim_umbral(14, 6, 400), [_h_ride_cadencia(14, 75), _h_trote_post(14, 20)],
                _h_run_umbral(14, 3, 10), _h_swim_aer(14, 3000),
                _h_brick("03", "Específico 70.3", 14, 180, 30, z3_bici=30), _h_run_fondo(14, 75)))
    a(_h_semana(15, _h_swim_umbral(15, 4, 600), [_h_ride_calidad(15, 3, 15, 90), _h_trote_post(15, 20)],
                _h_run(15, 55), _h_swim_aer(15, 3200), _h_ride(15, 195), _h_run_fondo(15, 90)))
    a(_h_semana(16, _h_swim_tec(16, 1600), _h_ride(16, 50, "Bici Z2"), _h_run(16, 35),
                _h_swim_aer(16, 1500), _h_brick("activación", "Previa", 16, 30, 10), _h_olimpico_ensayo(16)))
    # Específica 1
    a(_h_semana(17, _h_swim_umbral(17, 4, 300), [_h_ride_calidad(17, 2, 20, 90), _h_trote_post(17, 20)],
                _h_run_umbral(17, 2, 10), _h_swim_abiertas(17, 50), _h_ride_largo_ritmo(17, 210, 2, 20),
                _h_run_fondo(17, 90)))
    a(_h_semana(18, _h_swim_umbral(18, 3, 800), [_h_ride_cadencia(18, 80), _h_trote_post(18, 25)],
                _h_run(18, 60), _h_swim_aer(18, 3400),
                _h_brick("04", "Específico 70.3", 18, 210, 40, z3_bici=40, z3_trote=15), _h_run_fondo(18, 75)))
    a(_h_semana(19, _h_swim_umbral(19, 4, 300), [_h_ride_calidad(19, 2, 20, 95), _h_trote_post(19, 20)],
                _h_run_umbral(19, 2, 12, 3), _h_swim_abiertas(19, 60), _h_ride_largo_ritmo(19, 225, 2, 20),
                _h_run_fondo(19, 100)))
    a(_h_semana(20, _h_swim_tec(20, 1800), _h_ride(20, 60, "Bici Z2"), _h_run(20, 40),
                _h_swim_aer(20, 2000), _h_ride(20, 120), _h_run_fondo(20, 50)))
    # Específica 2
    a(_h_semana(21, _h_swim_umbral(21, 4, 600), [_h_ride_cadencia(21, 80), _h_trote_post(21, 25)],
                _h_run_umbral(21, 3, 12), _h_swim_abiertas(21, 60),
                _h_brick("05", "Específico 70.3", 21, 240, 45, z3_bici=40, z3_trote=15), _h_run_fondo(21, 80)))
    a(_h_semana(22, _h_swim_umbral(22, 3, 800), [_h_ride_cadencia(22, 80), _h_trote_post(22, 25)],
                _h_run(22, 60), _h_swim_aer(22, 3600), _h_ride_largo_ritmo(22, 240, 3, 25),
                _h_run_fondo(22, 105)))
    a(_h_semana(23, _h_swim_umbral(23, 4, 300), [_h_ride_cadencia(23, 80), _h_trote_post(23, 20)],
                _h_run(23, 55), _h_swim_abiertas(23, 45, continuo=True),
                _h_brick("06", "Simulación 70.3", 23, 180, 60, z3_bici=90, z3_trote=30), _h_run_fondo(23, 70)))
    a(_h_semana(24, _h_swim_tec(24, 1800), _h_ride(24, 60, "Bici Z2"), _h_run(24, 40),
                _h_swim_prueba(24), _h_ride_prueba(24), _h_run_prueba(24)))
    # Pico
    a(_h_semana(25, _h_swim_umbral(25, 4, 300), [_h_ride_calidad(25, 2, 15, 80), _h_trote_post(25, 20)],
                _h_run_umbral(25, 3, 10), _h_swim_abiertas(25, 60),
                _h_brick("07", "Específico 70.3", 25, 240, 45, z3_bici=40, z3_trote=15), _h_run_fondo(25, 90)))
    a(_h_semana(26, _h_swim_umbral(26, 4, 500), [_h_ride_cadencia(26, 75), _h_trote_post(26, 20)],
                _h_run(26, 55), _h_swim_abiertas(26, 45, continuo=True), _h_ride_largo_ritmo(26, 210, 2, 30),
                _h_run_fondo(26, 85)))
    # Afinamiento y carrera
    a(_h_semana(27, _h_swim_umbral(27, 3, 300), _h_ride_calidad(27, 2, 15, 75), _h_run_umbral(27, 2, 10),
                _h_swim_aer(27, 2400), _h_brick("08", "Afinamiento", 27, 120, 25, z3_bici=20, z3_trote=10),
                _h_run(27, 60)))
    a(_h_semana(28, _h_swim_umbral(28, 4, 200), _h_ride_calidad(28, 3, 5, 50, rec=3), _h_run_umbral(28, 3, 3),
                _h_swim_tec(28, 1200), _h_brick("activación", "Previa", 28, 30, 10), _h_carrera(), fuerza=False))
    return S


BLOCK_WOLFIE_703_28S = {
    "key": "wolfie-703-28s",
    "titulo": "Wolfie · IRONMAN 70.3 · 28 semanas (Cartagena)",
    "deporte_principal": "Triathlon",
    "objetivo_km_semana": None,
    "semanas": _h_semanas(),
    "notas": ("Plan genérico 80/20 a un 70.3 para quien ya terminó un sprint u olímpico o entrena 4-6 h por semana; "
              "por pulso, sensación y CSS. Lunes descanso; el sábado largo y el domingo fondo no se juntan con "
              "calidad. Termina el domingo de la semana 28: se pone en el calendario contando hacia atrás desde la "
              "fecha de la carrera."),
}


BLOCKS = {b["key"]: b for b in (BLOCK_MEDIA_MARATON_3S, BLOCK_READAPTACION_21D, BLOCK_WOLFIE_0_FINISHER_5150,
                                             BLOCK_WOLFIE_703_28S)}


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
                      "objetivo_km": (block["objetivo_km_semana"] or [None] * len(block["semanas"]))[i]})
    return {"bloque": block_key, "titulo": block["titulo"], "semanas": weeks, "notas": block["notas"]}
