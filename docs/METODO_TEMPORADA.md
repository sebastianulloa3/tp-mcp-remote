# Método de temporada WOLFPACK en Intervals

Estado: **borrador para aprobación de Sebas** · Fecha: 2026-12-09 · Herramienta: `iv_upsert_season`

Sirve para armar la temporada de cualquier atleta nuevo con el mismo estándar: carreras A/B/C, fases y una meta
semanal de carga y horas que se ve en Planificación → Training Timeline de Intervals.

## De dónde sale cada regla
| Regla | Fuente |
|---|---|
| 5 zonas, 3 colores; ≈ 80 % de la semana en verde (meta 75–85 %) | DEC-2026-005 (aprobada 2026-11-24) |
| Fases Prep/Base/Build/Peak + taper; descarga cada 4 semanas; carreras A/B/C; ajustes por sesión perdida, enfermedad, viaje y poco tiempo; tests cada 6–8 semanas | Benchmark 80/20 y MyProCoach (CAP-20261124-01), solo ideas |
| Semanas mínimas y taper por distancia | `plan_meta.json` (ya en uso en `iv_apply_plan`) |
| Progresión de carga **5 % por semana** | Decisión de Sebas, 2026-12-09 (default de Intervals; son aficionados y no se deben romper) |
| Cifras marcadas **(propuesta)** | Criterio del coach IA; Sebas las aprueba o corrige |

No se encontró en los repos el texto de los libros de 80/20. Si hay capítulos o notas propias, se revisa este
documento contra ellos antes de aprobarlo.

## Paso 0 · Insumos (sin esto no se arma)
1. **Cuestionario** (`wolfy_cuestionario`): carreras (s2), horas y días (s3), experiencia (s4), zonas y marcas (s8).
2. **Intervals conectado** al coach (`iv_list_athletes`). Si no está, solo se entrega un plan básico por fuera.
3. **Umbrales** cargados (`iv_get_thresholds`) y su fecha. Más de 8 semanas sin test = repetir test primero.
4. **Línea base**: últimas 4–6 semanas (`iv_get_activities`) y CTL actual (`iv_get_load`). El punto de partida es lo que
   el atleta **hace**, no lo que dice que puede. Lo declarado fija el techo.
5. Sin cuestionario o sin fecha confirmada → queda en pendientes y no se escribe nada en el calendario.

## Paso 1 · Prioridad de carreras
- **A**: la carrera de la temporada. Taper completo. Máximo 2 o 3 al año.
- **B**: parte del plan; mini taper de 3–5 días, sin cambiar las fases.
- **C**: entrenamiento. Sin taper (p. ej. una maratón que se corre como fondo largo).
- Dos A con menos de 12 semanas entre sí no caben: una pasa a B (se acuerda con el atleta).
- El tipo de carrera se escribe por su **distancia real**: Cartagena 5150 = olímpico, aunque la marca diga Ironman.

## Paso 2 · Fases, de la carrera hacia atrás
Se parte de la fecha de la carrera A y se cuenta hacia atrás.

| Distancia | Semanas mínimas | Taper |
|---|---|---|
| 5K / 10K | 4 | 1 |
| 21K | 8 | 1 |
| 42K | 12 | 2 |
| Olímpico | 8 | 1 |
| 70.3 | 10 (12 si es principiante) | 2 |
| Ironman | 16 | 2 |

Orden de fases hacia atrás: **semana de carrera → taper → específico → construcción → base**, y **recuperación** después.
- Específico: las últimas 3–4 semanas antes del taper. Ritmo y esfuerzo de carrera, ensayo de nutrición.
- Construcción: umbral y volumen. Base: aeróbico y técnica, con fuerza 1–2 veces por semana.
- Recuperación después de la carrera **(propuesta)**: 5K–10K 3–5 días; 21K 1 semana; olímpico 1 semana; 70.3 y maratón 2 semanas
  (la primera sin correr); Ironman 3–4 semanas.
- Con más de 24 semanas hasta la A: base larga y, si hay, una carrera C a mitad de camino para medir. No se estira el pico.
- Con dos A seguidas (p. ej. maratón y luego 70.3): se arma la fase de recuperación y se reinicia con construcción, no con base.

## Paso 3 · Horas semanales
- Techo = lo declarado en el cuestionario. Semana normal de arranque = promedio real de las últimas 4 semanas.
- Pico del bloque **(propuesta)**: no pasar del 90 % del techo declarado. Si el atleta dice "más de 12", el techo es 12.
- Semana de descarga: 70 % de las horas de la última semana normal. Semana de carrera: lo que pida el taper, y la carrera suma aparte.
- Poco tiempo (menos de 4 sesiones o menos de 5 h): se mantiene la calidad y se acortan las sesiones.

## Paso 4 · Carga (TSS) semanal
- Referencia: carga semanal ≈ 7 × CTL cuando el CTL está estable. De ahí se sube.
- **Subida máxima 5 % por semana** sobre la última semana normal. La descarga no cuenta como referencia.
- Patrón por defecto: **3 semanas de subida + 1 de descarga**. En Masters (40+) o poco tiempo: 2 + 1 **(propuesta)**.
- La herramienta **avisa** si una semana pasa del 5 %; no bloquea, para que el coach decida con criterio.
- Con CTL bajo y poco historial, la subida real suele ser menor al 5 %: se prefiere llegar entero a la carrera.

## Paso 5 · Distribución y foco
- ≈ 80 % del tiempo en verde (Z1–Z2), 20 % entre amarillo y rojo, y solo cuando el plan lo pide.
- Cada semana lleva un **foco escrito** en una frase (p. ej. "Umbral en bloques de 6'; fuerza 2 veces").
- Altitud y calor: en esos días mandan el pulso y la sensación, no el ritmo (Bogotá ≈ 2.600 m).

## Paso 6 · Crear la temporada en Intervals
1. Armar `races`, `phases` y `weeks` (lunes de cada semana, `phase`, `load`, `hours`, `focus`, `descarga`).
2. Llamar `iv_upsert_season` **sin** `confirm`: revisar el resumen, `avisos_progresion` y que las carreras no se dupliquen.
3. Mostrarle la vista previa a Sebas. Con su OK, repetir con `confirm=True`. El resultado se relee y se verifica.
4. Después se programan las sesiones (`iv_upsert_workouts` o plan de la librería) para que Planned cuadre con Target.
5. Atletas que ya tienen carreras en el calendario: la herramienta no las duplica.
6. Para rehacer una temporada: repetir la llamada con el mismo `season` (actualiza) o borrar con `iv_delete_sessions` (solo futuros).

## Paso 7 · Seguimiento
- **Cada lunes**: Target vs Planned vs hecho (`iv_compare_planned_vs_done`) y % de la semana en verde.
- **Tests** cada 6–8 semanas: carrera 30 min, bici 20 min, CSS en natación (fichas TEST-CARRERA-30, TEST-BICI-20, TEST-CSS).
- Dos semanas seguidas por debajo del 70 % de lo planificado: se re-planifica la fase, no se "recupera" lo perdido.
- Ajustes: sesión perdida = se salta y se sigue; fatiga = baja la intensidad; viaje = sesiones cortas y las clave antes o después;
  enfermedad = regla del cuello (síntomas solo arriba, suave; fiebre o pecho, parar y volver 2–3 días después de estar sin síntomas).
- Todo cambio de fecha de carrera o de objetivo se anota con fecha.

## Orden de arranque y casos de 2027 (borrador)
| Atleta | Carrera(s) | Notas |
|---|---|---|
| Juan Diego Barbosa | Olímpico Cartagena 5150 (A), 5-sep | Natación principiante, no hace fuerza; más de 12 h declaradas |
| Karen Sierra | 70.3 Valdivia (A), 28-nov | A casi 50 semanas: base larga, la temporada fuerte arranca hacia mitad de año. Cuestionario incompleto |
| Santiago Ramírez | Maratón de Madrid (A), 25-abr · 70.3 Serbia (A), 12-sep | Sin cuestionario. Entre ambas: recuperación de 2 semanas y reinicio con construcción. Bloque de maratón ya cargado hasta el 9-may |
| María Alejandra Téllez | Olímpico Cartagena 5150 (A), 5-sep | Principiante en bici y natación; 10–12 h declaradas |
| Orlando Robby | 10K Cartagena (A), 21-feb | Cuestionario incompleto; se planifica sobre 6–8 h (lo corrigió Sebas) |
| Martha Gordon | 21K Chibchi Fisha Xtreme (A), 31-ene | 7 semanas y fuera de Intervals: plan básico por fuera |
| Daniel Ruiz | 70.3 Barranquilla (A), 4-abr · Ironman Copenhague (A), 22-ago · 70.3 Cartagena (A), 28-nov | Maratón de Cali (25-abr) = **C**, se va pedaleando: plan aparte. Con 3 A hay que acordar prioridades |
| Emily Rek, Jose Aguilar | — | Fuera por ahora (decisión de Sebas) |

## Lo que falta decidir
- Aprobar las cifras marcadas **(propuesta)**: recuperación por distancia, pico del 90 % del techo y ciclo 2+1 en Masters.
- Revisar este método contra los textos de 80/20 y los libros de Sebas.
- Primera prueba en vivo de `iv_upsert_season` en vista previa (Juan Diego) y confirmar que Intervals acepta `type: "Workout"` en los TARGET.
