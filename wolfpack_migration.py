"""WOLFPACK migration tools. Read-only, except wp_intervals_upload_test_workout,
which writes one session to a fixed Intervals.icu test folder behind several
explicit switches (see intervals_test_upload.py).
Backups are returned as JSON; caller must persist them in private storage.
"""
import os
import json
import hashlib
from datetime import datetime, timezone
import httpx
from intervals_translator import translate_workouts
import intervals_test_upload as itu
import tp_intervals_migration as tim
from intervals_tools import _call as iv_call, make_client as iv_make_client, write_blockers as iv_write_blockers

def register_migration_tools(mcp, tp_get, intervals_client_factory=None, library_client_factory=None):
    intervals_client_factory = intervals_client_factory or itu.intervals_client
    library_client_factory = library_client_factory or iv_make_client

    async def fetch(url):
        return await tp_get(url)

    @mcp.tool()
    async def wp_export_library_json(library_id: int, include_structure: bool = True) -> dict:
        """Export complete TrainingPeaks library to a portable JSON payload (read only)."""
        root = "https://tpapi.trainingpeaks.com"
        items = await fetch(f"{root}/exerciselibrary/v2/libraries/{library_id}/items") or []
        workouts = []
        for item in items:
            record = {
                "source": "trainingpeaks", "source_id": item.get("exerciseLibraryItemId"),
                "library_id": library_id, "title": item.get("itemName"),
                "sport_id": item.get("workoutTypeId"),
                "duration_hours": item.get("totalTimePlanned"),
                "distance_m": item.get("distancePlanned"),
                "tss": item.get("tssPlanned"), "intensity_factor": item.get("ifPlanned"),
                "description": item.get("description"), "coach_comments": item.get("coachComments"),
            }
            if include_structure:
                record["structure"] = item.get("structure")
            workouts.append(record)
        payload = {"schema_version": 1, "source": "trainingpeaks",
                   "kind": "library", "library_id": library_id,
                   "exported_at": datetime.now(timezone.utc).isoformat(),
                   "count": len(workouts), "workouts": workouts}
        stable = json.dumps(workouts, sort_keys=True, ensure_ascii=False, default=str)
        payload["sha256"] = hashlib.sha256(stable.encode()).hexdigest()
        return payload

    @mcp.tool()
    async def wp_translate_library_to_intervals(library_id: int) -> dict:
        """Translate a TrainingPeaks library to Intervals.icu workout text (dry run, no writes)."""
        exported = await wp_export_library_json(library_id, include_structure=True)
        result = translate_workouts(exported["workouts"])
        result.update({"source": "trainingpeaks", "library_id": library_id,
                       "source_sha256": exported["sha256"]})
        return result

    @mcp.tool()
    async def wp_intervals_upload_test_workout(library_id: int, source_id: int,
                                               confirm: bool = False) -> dict:
        """Upload ONE translated TrainingPeaks session to the Intervals.icu test folder.

        Dry run by default. Writes only with confirm=True, MCP_SECRET and
        INTERVALS_WRITE_ENABLED=1, and only into the fixed folder
        'WOLFPACK · PRUEBA MIGRACIÓN'. Never edits or deletes existing data.
        """
        translated = await wp_translate_library_to_intervals(library_id)
        item = next((i for i in translated["items"] if i["source_id"] == source_id), None)
        if item is None:
            return {"error": f"Sesión {source_id} no está en la librería {library_id}",
                    "write_performed": False}
        try:
            payload = itu.build_payload(item)
        except ValueError as exc:
            return {"error": str(exc), "write_performed": False}
        blockers = itu.write_blockers(confirm)
        if blockers:
            return {"dry_run": True, "write_performed": False, "blocked_by": blockers,
                    "folder": itu.TEST_FOLDER, "payload": payload}
        async with intervals_client_factory() as client:
            result = await itu.upload_test_workout(payload, client)
        return {"dry_run": False, "payload": payload, **result}

    @mcp.tool()
    async def wp_migrate_library_to_intervals(library_id: int, confirm: bool = False) -> dict:
        """Migrate a whole TrainingPeaks library into the Intervals.icu coach library as folder
        'TP · <library name>', with structured steps where TP has structure. Dry run by default;
        writes only with confirm=True, MCP_SECRET and INTERVALS_WRITE_ENABLED=1. Never touches
        athlete calendars, never edits or deletes; re-running only adds what is missing."""
        root = "https://tpapi.trainingpeaks.com"
        libs = await fetch(f"{root}/exerciselibrary/v2/libraries") or []
        lib = next((l for l in libs if l.get("exerciseLibraryId") == library_id), None)
        name = tim.PREFIX + ((lib or {}).get("libraryName") or str(library_id))
        raw = await fetch(f"{root}/exerciselibrary/v2/libraries/{library_id}/items") or []
        items = tim.library_items(raw, library_id)
        resumen = tim._summary(items)
        blockers = iv_write_blockers(confirm)
        if blockers:
            return {"dry_run": True, "write_performed": False, "bloqueado_por": blockers,
                    "carpeta": name, **resumen,
                    "muestra": [{k: v for k, v in i.items()} for i in items[:2]]}
        async with library_client_factory() as c:
            result = await tim.write_folder(iv_call, c, name, "FOLDER",
                                            f"Migrado de la librería TrainingPeaks {library_id}", items)
        return {**result, **resumen}

    @mcp.tool()
    async def wp_migrate_plan_to_intervals(plan_id: int, confirm: bool = False) -> dict:
        """Migrate a TrainingPeaks plan into the Intervals.icu coach library as PLAN
        'TP · <plan title>', each session on its day of the plan, with structured steps where
        TP has structure. Rest days are skipped. Same protections as the library migration."""
        root = "https://tpapi.trainingpeaks.com"
        plan = await fetch(f"{root}/plans/v1/plans/{plan_id}") or {}
        start = (plan.get("startDate") or "")[:10]
        end = (plan.get("endDate") or "")[:10]
        if not start or not end:
            return {"error": "El plan no tiene fechas de inicio y fin en TP; revisar a mano",
                    "plan_id": plan_id, "write_performed": False}
        workouts = await fetch(f"{root}/plans/v1/plans/{plan_id}/workouts/{start}/{end}") or []
        items, rest = tim.plan_items(plan, workouts)
        name = tim.PREFIX + (plan.get("title") or str(plan_id))
        resumen = {**tim._summary(items), "dias_de_descanso_omitidos": rest,
                   "semanas": plan.get("weekCount")}
        blockers = iv_write_blockers(confirm)
        if blockers:
            return {"dry_run": True, "write_performed": False, "bloqueado_por": blockers,
                    "plan": name, **resumen, "muestra": items[:2]}
        async with library_client_factory() as c:
            result = await tim.write_folder(iv_call, c, name, "PLAN",
                                            f"Migrado del plan TrainingPeaks {plan_id}", items)
        return {**result, **resumen}

    @mcp.tool()
    async def wp_export_plan_json(plan_id: int) -> dict:
        """Export original plan metadata and sessions to JSON (read only)."""
        root = "https://tpapi.trainingpeaks.com"
        plan = await fetch(f"{root}/plans/v1/plans/{plan_id}")
        start = (plan.get("startDate") or "")[:10]
        end = (plan.get("endDate") or "")[:10]
        if not start or not end:
            return {"error": "Plan has no explicit start/end date; review manually", "plan_id": plan_id}
        workouts = await fetch(f"{root}/plans/v1/plans/{plan_id}/workouts/{start}/{end}") or []
        return {"schema_version": 1, "source": "trainingpeaks", "kind": "plan",
                "exported_at": datetime.now(timezone.utc).isoformat(),
                "plan": plan, "workouts": workouts, "count": len(workouts)}

    @mcp.tool()
    async def wp_intervals_connection_test() -> dict:
        """Test Intervals.icu API key without changing any data."""
        key = os.environ.get("INTERVALS_API_KEY")
        if not key:
            return {"connected": False, "reason": "INTERVALS_API_KEY not configured"}
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.get("https://intervals.icu/api/v1/athlete/0",
                                 auth=httpx.BasicAuth("API_KEY", key))
        return {"connected": r.status_code == 200, "http_status": r.status_code,
                "message": "Read-only connection test; no data changed"}

    @mcp.tool()
    async def wp_migration_manifest(source_records: list[dict]) -> dict:
        """Build a no-write migration manifest with stable IDs and duplicates flagged."""
        seen = set()
        rows = []
        for rec in source_records:
            ident = f"{rec.get('source', 'trainingpeaks')}:{rec.get('source_id', rec.get('workout_id'))}"
            duplicate = ident in seen
            seen.add(ident)
            rows.append({"external_id": ident, "title": rec.get("title"),
                         "sport": rec.get("sport_id", rec.get("sport")),
                         "duplicate": duplicate, "status": "requires_mapping_review",
                         "write_performed": False})
        return {"dry_run": True, "count": len(rows), "items": rows}
