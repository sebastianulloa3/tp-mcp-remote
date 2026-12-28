"""Respaldo completo de TrainingPeaks: UNA herramienta, de SOLO LECTURA.

Devuelve la respuesta de TrainingPeaks tal como llega (comentarios, estructura, FC,
potencia, métricas, notas, eventos, fuerza), comprimida para que quepan años de
historial en una llamada. Solo acepta las rutas de RUTAS_PERMITIDAS, siempre con GET.
La única excepción es la curva de forma, que TrainingPeaks sirve por POST como
consulta, con un cuerpo fijo; no guarda nada.
"""
from __future__ import annotations

import asyncio
import base64
import gzip
import json
import os
import re

import httpx

TP = "https://tpapi.trainingpeaks.com"
RX = "https://api.peakswaresb.com/rx/activity/v1"  # Strength Builder (fuerza)

# Quedan por fuera /users (contiene el token de acceso) y cualquier otra ruta.
RUTAS_PERMITIDAS = re.compile(
    r"(?:/(?:fitness|metrics|plans|exerciselibrary|personalrecord|coaches)/v\d+|rx:)"
    r"(?:/[A-Za-z0-9_-]+)+(?:\?[A-Za-z0-9_=&,-]*)?"
)
FORMA = re.compile(r"/fitness/v1/athletes/\d+/reporting/performancedata/[\d-]+/[\d-]+")
CUERPO_FORMA = {"atlConstant": 7, "atlStart": 0, "ctlConstant": 42, "ctlStart": 0, "workoutTypes": []}
MAX_RUTAS = 60


def ruta_valida(ruta: str) -> bool:
    return bool(RUTAS_PERMITIDAS.fullmatch(ruta)) and "token" not in ruta.lower()


def register_respaldo_tool(mcp, auth_headers, http_client=None):
    http_client = http_client or (lambda: httpx.AsyncClient(timeout=90.0))

    @mcp.tool()
    async def tp_respaldo(rutas: list[str], relleno: int = 0) -> dict:
        """Respaldo crudo de TrainingPeaks (solo lectura). Lee varias rutas de la API y las
        devuelve juntas en `datos_gz_b64`: base64 de un gzip con un JSON {ruta: respuesta}.
        `estado` trae el código HTTP de cada ruta; las que fallan no detienen a las demás.

        Args:
            rutas: Hasta 60, p. ej. "/fitness/v6/athletes/ID/workouts/2020-01-01/2026-12-31".
                "rx:/..." lee Strength Builder (fuerza).
            relleno: Caracteres de relleno al final, para que el cliente guarde en archivo
                una respuesta corta.
        """
        if not os.environ.get("MCP_SECRET"):
            raise PermissionError("El respaldo solo funciona con MCP_SECRET configurado.")
        if not 1 <= len(rutas) <= MAX_RUTAS:
            raise ValueError(f"Pide entre 1 y {MAX_RUTAS} rutas.")
        malas = [r for r in rutas if not ruta_valida(r)]
        if malas:
            raise ValueError(f"Rutas no permitidas: {malas[:5]}")

        headers = await auth_headers()
        turno = asyncio.Semaphore(4)
        estado: dict[str, int | str] = {}
        partes: dict[str, str] = {}

        async with http_client() as c:
            async def leer(ruta: str) -> None:
                async with turno:
                    try:
                        if FORMA.fullmatch(ruta):
                            r = await c.post(TP + ruta, json=CUERPO_FORMA, headers=headers)
                        else:
                            url = RX + ruta[3:] if ruta.startswith("rx:") else TP + ruta
                            r = await c.get(url, headers=headers)
                    except httpx.HTTPError as exc:
                        estado[ruta] = type(exc).__name__
                        return
                estado[ruta] = r.status_code
                if r.status_code != 200:
                    return
                try:
                    r.json()
                    partes[ruta] = r.text
                except ValueError:  # archivo original u otra respuesta que no es JSON
                    partes[ruta] = json.dumps({"base64": base64.b64encode(r.content).decode()})

            await asyncio.gather(*(leer(r) for r in dict.fromkeys(rutas)))

        # Se unen los textos sin volver a escribirlos: el JSON queda igual al de TrainingPeaks.
        crudo = "{" + ",".join(f"{json.dumps(k)}:{v}" for k, v in partes.items()) + "}"
        datos = base64.b64encode(gzip.compress(crudo.encode(), 6)).decode()
        return {"kind": "respaldo", "estado": estado, "caracteres": len(crudo),
                "datos_gz_b64": datos, "relleno": " " * max(0, min(relleno, 200_000))}
