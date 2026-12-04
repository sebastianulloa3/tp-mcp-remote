# WOLFPACK Strength Coach · MANADA AI Coach

Rama: `feature/strength-coach` · Fecha: 2026-12-03 · Estado: **en revisión, sin fusionar ni desplegar**

Procedimiento para agentes (SKILL): WOLFPACK BRAIN → `06_SKILLS/wolfpack-strength-coach/SKILL.md`.

## Qué agrega
| Archivo | Qué hace |
|---|---|
| `strength/schemas/*.schema.json` | Esquemas JSON 1.0: ejercicio, sesión, programa, perfil/registro del atleta y medios |
| `strength/library/exercises/` | Biblioteca maestra (un JSON por ejercicio, independiente de plataformas) |
| `strength/library/workouts/` | Sesiones. `WP-STR-001` = Fuerza WOLFPACK 1 (completa, original de TrainingPeaks); `WP-STR-002…009` = programa Donde Sea |
| `strength/library/programs/` | Programas por semanas. `WP-PRG-001` = Fuerza WOLFPACK Donde Sea · Mes 1 |
| `strength/library/media/` | Videos e imágenes propios o autorizados (enlaces, nunca archivos) |
| `strength/templates/` | Plantillas de ejercicio, sesión y semana |
| `strength_model.py` | Carga, validación, volumen planificado y ejecutado, progreso, periodización |
| `strength_intervals.py` | Adaptador sesión WOLFPACK → evento WeightTraining de Intervals (sin red) |
| `strength_tools.py` | 13 herramientas MCP `st_*` (lectura, validación y simulación) |
| `tests/test_strength.py` | 27 pruebas |

Nada de lo existente (`tp_*`, `wp_*`, `iv_*`) cambia. `server.py` solo registra `register_strength_tools`.

## Herramientas
| Pedido (strength_*) | Implementado | Escribe |
|---|---|---|
| list / search exercises | `st_list_exercises`, `st_search_exercises`, `st_get_exercise` | No |
| create / update exercise | `st_draft_exercise` (valida, detecta duplicados, propone id) | No: se guarda por PR |
| list / create / validate workout | `st_list_workouts`, `st_get_workout`, `st_validate_workout` | No |
| analyze progress | `st_analyze_workout`, `st_compare_planned_vs_done`, `st_analyze_progress` | No |
| generate plan | `st_plan_template` (rangos por fase, sin kg), `st_get_program` (programa mensual) | No |
| assign / sync Intervals | `st_preview_intervals` → `iv_upsert_workouts` | Solo `iv_upsert_workouts`, con sus 7 candados |
| athlete history | Pendiente: necesita las tablas de fuerza de MANADA (ver abajo) | — |

No hay un segundo camino de escritura a Intervals: se reutiliza `iv_upsert_workouts` (confirm, MCP_SECRET,
`INTERVALS_WRITE_ENABLED`, lista blanca, nombre esperado, fechas futuras, choques, relectura).

## Reglas del modelo
- Definición del ejercicio ≠ prescripción en la sesión.
- **Series ≠ rondas:** en bloques agrupados (superset, triset, circuit, tabata, emom, amrap) las series salen de
  `rounds` y la prescripción no lleva `sets`; en los demás no hay `rounds`. El validador rechaza la mezcla.
- Tonelaje = series × reps × kg, solo con kg explícitos; reps por lado ×2. Tiempo, distancia y peso corporal
  se reportan aparte (`fuera_del_tonelaje`).
- Planificado y ejecutado se calculan por separado. Las cifras de la fuente (`declared_metrics`) se guardan tal cual.
- Una sesión con bloques `pendiente_recuperar` no puede estar `completa` y no se publica sin `allow_partial=True`.

## Biblioteca (2026-12-03)
- 36 ejercicios, todos `por_validar`: 6 originales de A–B, 10 de los bloques C–E de Fuerza WOLFPACK 1 y 20 para el programa Donde Sea.
- **WP-STR-001 Fuerza WOLFPACK 1, completa:** 16 ejercicios, 36 series, 221 repeticiones (201 + 20 por lado), igual que
  TrainingPeaks. Tonelaje calculado 972 kg; TrainingPeaks declara 2.820 kg con un método desconocido (se guarda aparte).
  Las cargas son las de la sesión grupal original, no prescripciones individuales.
- **WP-PRG-001 Fuerza WOLFPACK Donde Sea · Mes 1:** miércoles y viernes, 4 semanas, solo colchoneta, banda larga, mini banda y
  cauchos de natación. Progresión de una variable por semana: base → series (2 → 3 rondas) → descanso (pausas más cortas) →
  descarga. Duración estimada 33–47 min (3–4 s por repetición). Dosis por RIR, sin kg.

## Compatibilidad con Intervals.icu (verificado 2026-12-03)
| Capacidad | Estado | Fuente |
|---|---|---|
| Evento / sesión de librería `WeightTraining` por API | Sí | API docs (`/api/v1/docs`) |
| Ejercicios, series, reps, kg en la sesión planificada | **No** (texto estructurado solo por tiempo; pedido abierto) | foro t/115495, t/118740 |
| Biblioteca de ejercicios | No existe | API docs |
| Registro de series ejecutadas | Parcial: solo `kg_lifted` total por actividad; las series de Garmin no se importan | foro t/130121, t/123171 |
| Envío al reloj | Llega como fuerza, sin ejercicios (pasos de tiempo "Go") | foro t/50092, t/118740 |
| Adjuntos / video | Adjuntos en la web; sin endpoint de carga por API encontrado; video no soportado | foro t/52880, t/19547 |

**Decisión:** la estructura completa vive en MANADA. A Intervals va un evento WeightTraining sin pasos con
instrucciones por bloque, la línea `Código MANADA: WP-STR-###` y el enlace (`MANADA_STRENGTH_URL`, opcional).
**No es una sincronización estructurada nativa.** Revisar de nuevo si Intervals publica un constructor de fuerza.

El texto evita líneas que empiecen con `-` o terminen en `Nx` para que Intervals no lo convierta en pasos.

## Puente con MANADA (propuesta, no implementado)
1. `intervals-sync` ya copia los eventos a `rend_planificado`; leer `Código MANADA: WP-STR-###` de la descripción.
2. Tablas propuestas en Supabase: `fuerza_ejercicios`, `fuerza_sesiones`, `fuerza_medios` (publicadas desde
   `strength/library`) y `fuerza_registro` (serie por serie, con RLS por atleta).
3. Mi Entreno: si la sesión de hoy es fuerza con código, abre la vista de fuerza (bloques, marcar series,
   kg, RPE, video por ejercicio). Panel del coach: cumplimiento con `st_compare_planned_vs_done`.

## Variables
- `MANADA_STRENGTH_URL` (opcional): base del enlace a la sesión en MANADA, p. ej. `https://…/manada/fuerza`.

## Pendientes
- Validar con el coach el programa Donde Sea y su fecha de inicio antes de publicarlo.
- Validar con el coach los 6 ejercicios (`por_validar`) y los campos propuestos por IA (`fields_proposed_by_ai`).
- Identificar videos propios en el banco de contenidos y registrarlos en `strength/library/media`.
- Primera publicación real: solo con aprobación del CEO y comprobando en un reloj.
