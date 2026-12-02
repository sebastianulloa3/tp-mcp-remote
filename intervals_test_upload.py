"""Carga de UNA sesión de prueba en Intervals.icu (piloto de migración).

Reglas de seguridad (todas obligatorias para escribir):
  1. confirm=True en la llamada (por defecto solo simula).
  2. MCP_SECRET configurada (mismo candado que la edición en TrainingPeaks).
  3. INTERVALS_WRITE_ENABLED=1 en Railway (interruptor propio, apagado por defecto).
  4. Solo escribe en la carpeta fija TEST_FOLDER de la librería de Intervals;
     no hay parámetro para elegir otra carpeta.
  5. Si ya existe una sesión con el mismo nombre en esa carpeta, no la duplica.
Nunca borra ni modifica nada existente en Intervals.
"""
import os

import httpx

INTERVALS_API = "https://intervals.icu/api/v1/athlete/0"
TEST_FOLDER = "WOLFPACK · PRUEBA MIGRACIÓN"
NAME_PREFIX = "[PRUEBA] "


def build_payload(item: dict) -> dict:
    """Arma el cuerpo de la sesión para Intervals a partir de un ítem traducido."""
    if item.get("status") != "traducido" or not item.get("intervals_description"):
        raise ValueError(f"La sesión no se puede cargar: estado '{item.get('status')}'")
    description = (
        f"{item['intervals_description']}\n\n"
        f"Origen: TrainingPeaks #{item['source_id']} (prueba de migración WOLFPACK)"
    )
    return {"name": NAME_PREFIX + (item.get("title") or "Sin título"),
            "type": item["type"], "description": description}


def write_blockers(confirm: bool) -> list[str]:
    """Motivos por los que no se puede escribir (lista vacía = se puede)."""
    reasons = []
    if not confirm:
        reasons.append("confirm=False: solo simulación")
    if not os.environ.get("MCP_SECRET"):
        reasons.append("falta MCP_SECRET en Railway")
    if os.environ.get("INTERVALS_WRITE_ENABLED") != "1":
        reasons.append("INTERVALS_WRITE_ENABLED no está en 1 en Railway")
    if not os.environ.get("INTERVALS_API_KEY"):
        reasons.append("falta INTERVALS_API_KEY en Railway")
    return reasons


async def upload_test_workout(payload: dict, client: httpx.AsyncClient) -> dict:
    """Crea (si no existe) la carpeta de prueba y la sesión. Requiere cliente autenticado."""
    r = await client.get(f"{INTERVALS_API}/folders")
    r.raise_for_status()
    folders = r.json() or []
    folder = next((f for f in folders if f.get("name") == TEST_FOLDER), None)
    folder_created = False
    if folder is None:
        r = await client.post(f"{INTERVALS_API}/folders",
                              json={"name": TEST_FOLDER, "type": "FOLDER"})
        r.raise_for_status()
        folder, folder_created = r.json(), True
    existing = next((w for w in folder.get("children") or []
                     if w.get("name") == payload["name"]), None)
    if existing:
        return {"write_performed": False, "reason": "ya existe en la carpeta de prueba",
                "folder": TEST_FOLDER, "workout_id": existing.get("id")}
    r = await client.post(f"{INTERVALS_API}/workouts",
                          json={**payload, "folder_id": folder["id"]})
    r.raise_for_status()
    created = r.json()
    steps = (created.get("workout_doc") or {}).get("steps") or []
    return {"write_performed": True, "folder": TEST_FOLDER,
            "folder_created": folder_created, "workout_id": created.get("id"),
            "intervals_parsed_steps": len(steps),
            "workout_doc": created.get("workout_doc")}


def intervals_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=30,
                             auth=httpx.BasicAuth("API_KEY", os.environ["INTERVALS_API_KEY"]))
