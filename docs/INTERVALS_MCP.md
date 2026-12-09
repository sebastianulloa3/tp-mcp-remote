# Conector Intervals.icu — MANADA AI Coach

Rama: `feature/intervals-mcp-ampliado` · Fecha: 2026-12-02 · Estado: **en revisión, no desplegado**

## Qué agrega
Módulos nuevos, registrados en `server.py` con `register_intervals_tools(mcp)`:

| Archivo | Qué hace |
|---|---|
| `intervals_tools.py` | 21 herramientas MCP `iv_*` (lectura, análisis, escritura protegida) |
| `intervals_analysis.py` | Cálculos propios de MANADA (sin red): 80/20, desacople, velocidad crítica, plan vs hecho |
| `wolfpack_blocks.py` | Bloques WOLFPACK como datos (sin nombres de atletas) y su conversión a sesiones estructuradas |

Lo existente (TrainingPeaks y `wp_*`) no cambia.

## Herramientas
**Lectura:** `iv_status`, `iv_list_athletes`, `iv_get_athlete`, `iv_get_activities`, `iv_analyze_activity`,
`iv_get_curves`, `iv_critical_speed`, `iv_get_load`, `iv_get_calendar`, `iv_compare_planned_vs_done`,
`iv_race_history`, `iv_list_library`, `iv_list_blocks`, `iv_preview_block`.

**Escritura (dry-run por defecto):** `iv_publish_block`, `iv_upsert_workouts`, `iv_add_note`, `iv_reschedule`,
`iv_copy_week`, `iv_save_block_to_library`.

**Destructiva:** `iv_delete_sessions` (exige `confirm_delete=True`).

Cada respuesta marca su fuente: `intervals` (dato de Intervals) o `manada_calculado` (cálculo propio).

## Protecciones de escritura
Para escribir se necesitan TODAS:
1. `confirm=True` en la llamada.
2. `MCP_SECRET` configurada (mismo candado de TrainingPeaks).
3. `INTERVALS_WRITE_ENABLED=1` en Railway.
4. El id del atleta en `INTERVALS_WRITE_ATHLETES` (lista blanca, p. ej. `i123456,i654321`).
5. `expected_name` coincide con el nombre del perfil en Intervals.
6. Ninguna fecha anterior a hoy (hora Colombia).
7. Sin choques con sesiones del mismo deporte ese día (o `allow_conflicts=True` explícito).

Después de escribir se relee el calendario y se reporta si cada sesión quedó en su fecha y con pasos estructurados.
`external_id` estable (`wp:<atleta>:<bloque>:<fecha>:<slot>`) + `upsert=true` = repetir no duplica.

## Endpoints usados (verificar en la primera prueba en vivo)
Confirmados en la documentación/foro oficial: `GET /athlete/{id}`, `/activities`, `/wellness`, `/events`,
`POST /events/bulk?upsert=true`, `PUT /events/bulk-delete`, `PUT /events/{id}`, `/folders`, `/workouts/bulk`.
A confirmar el formato en vivo: `athlete-summary.json` (lista de atletas del coach), `pace-curves.json`
(campos `distance`/`values` que usa `iv_critical_speed`), `streams.json`.

## Compatibilidad con dispositivos (lo verificado)
- Intervals declara sincronización de entrenamientos planificados con varios dispositivos (Garmin, Wahoo, Zwift, etc.).
  Se activa en Intervals → Settings → conexión de cada plataforma (la configura cada atleta).
- Hay reportes en el foro de sesiones creadas por API que no bajaron a Garmin. **Por eso la primera publicación
  real debe comprobarse en el reloj de un atleta antes de publicar bloques completos.**
- La fuerza (`WeightTraining`) va sin estructura, a propósito.
- Natación: estructura básica por tiempo; compatibilidad de pasos de natación en el reloj sin verificar.

## Cómo activar (lo hace Sebas, con autorización)
1. Revisar y aprobar el PR; hacer merge a `main` (Railway redepliega solo el servicio `web` del proyecto `incredible-youth`).
2. En Railway → servicio `web` → Variables: crear `INTERVALS_WRITE_ATHLETES` vacía al principio.
3. En claude.ai → Configuración → Conectores → TP Coach New → "Actualizar herramientas".
4. Probar solo lectura (`iv_status`, `iv_list_athletes`).
5. Para escribir a un atleta: agregar su id a `INTERVALS_WRITE_ATHLETES` y `INTERVALS_WRITE_ENABLED=1`.

ChatGPT: usar la misma URL del conector (`https://<dominio-railway>/mcp/<MCP_SECRET>`) como conector MCP remoto
en el modo desarrollador de ChatGPT.

## Temporada (Planificación / Training Timeline) — `iv_upsert_season`
Crea en el calendario de un atleta lo que muestra la pestaña Planificación de Intervals:
- **Carreras** A/B/C (`RACE_A/B/C`). Si ya hay una carrera ese día no la duplica.
- **Fases**: nota "📍 Fase …" el día que empieza cada una.
- **Metas semanales**: evento `TARGET` cada lunes con `load_target` (TSS) y `time_target` (horas).

Mismas protecciones que el resto de escritura (dry-run, `expected_name`, atleta conectado, relectura). Repetir no
duplica (`wp:<atleta>:<temporada>:…`). Solo se planifican semanas desde el lunes de la semana actual.
**Progresión: avisa (no bloquea) si una semana sube más de 5 % sobre la última semana normal**; la descarga no cuenta
como referencia. Para borrar una temporada: `iv_get_calendar` + `iv_delete_sessions` con los ids (solo futuros).
A confirmar en vivo: que Intervals acepte `type: "Workout"` en los `TARGET` (así están los de la temporada de Sebas).

