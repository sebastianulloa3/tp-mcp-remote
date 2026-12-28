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
import time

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
# Archivos originales de los relojes: orig:/ATLETA/DESDE/HASTA/POSICION?mb=TOPE
ORIGINALES = re.compile(r"orig:/(\d+)/(\d{4}-\d\d-\d\d)/(\d{4}-\d\d-\d\d)/(\d+)(?:\?mb=(\d{1,2}))?")
SEGUNDOS_ORIGINALES = 45


def ruta_valida(ruta: str) -> bool:
    if ORIGINALES.fullmatch(ruta):
        return True
    return bool(RUTAS_PERMITIDAS.fullmatch(ruta)) and "token" not in ruta.lower()


async def leer_originales(leer_url, atleta: str, desde: str, hasta: str, pos: int, gasto: dict) -> dict:
    """Archivos originales de las sesiones hechas, desde la posición `pos`. Se detiene al
    llegar al tope de bytes o de tiempo; `siguiente` dice dónde seguir (null = terminó)."""
    base = f"{TP}/fitness/v6/athletes/{atleta}/workouts"
    r = await leer_url(f"{base}/{desde}/{hasta}")
    if r.status_code != 200:
        return {"total": None, "siguiente": pos, "freno": r.status_code, "sesiones": []}
    hechas = sorted((w["workoutDay"][:10], w["workoutId"]) for w in r.json() if w.get("totalTime"))

    async def sesion(fecha: str, wid: int) -> dict:
        s = {"workoutId": wid, "fecha": fecha, "archivos": []}
        d = await leer_url(f"{base}/{wid}/details")
        s["estado"] = d.status_code
        for a in (d.json().get("workoutDeviceFileInfos") or []) if d.status_code == 200 else []:
            f = await leer_url(f"{base}/{wid}/rawfiledata/{int(a['fileId'])}")
            x = {"fileId": a["fileId"], "nombre": a.get("fileName"), "estado": f.status_code}
            if f.status_code == 200:
                gasto["bytes"] += len(f.content)
                x["base64"] = base64.b64encode(f.content).decode()
            s["archivos"].append(x)
        return s

    out = {"total": len(hechas), "siguiente": None, "sesiones": []}
    while pos < len(hechas):
        if gasto["bytes"] >= gasto["tope"] or time.monotonic() >= gasto["fin"]:
            out["siguiente"] = pos
            break
        grupo = await asyncio.gather(*(sesion(*h) for h in hechas[pos:pos + 8]))
        if any(e == 429 for s in grupo for e in [s["estado"], *(a["estado"] for a in s["archivos"])]):
            out.update(siguiente=pos, freno=429)
            gasto["bytes"] = gasto["tope"]
            break
        out["sesiones"] += grupo
        pos += 8
    return out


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
                "orig:/ID/2026-01-01/2026-12-31/0?mb=4" trae los archivos originales de los
                relojes desde la posición 0, hasta unos 4 MB; `siguiente` dice dónde seguir.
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

            async def leer_url(url: str) -> httpx.Response:
                async with turno:
                    try:
                        return await c.get(url, headers=headers)
                    except httpx.HTTPError:  # 599: no hubo respuesta
                        return httpx.Response(599)

            unicas = list(dict.fromkeys(rutas))
            await asyncio.gather(*(leer(r) for r in unicas if not r.startswith("orig:")))
            gasto = {"bytes": 0, "tope": 0, "fin": time.monotonic() + SEGUNDOS_ORIGINALES}
            for ruta in (r for r in unicas if r.startswith("orig:")):  # una tras otra: comparten el tope
                atleta, desde, hasta, pos, mb = ORIGINALES.fullmatch(ruta).groups()
                gasto["tope"] = max(gasto["tope"], int(mb or 4) * 1_000_000)
                d = await leer_originales(leer_url, atleta, desde, hasta, int(pos), gasto)
                estado[ruta], partes[ruta] = d.get("freno", 200), json.dumps(d)

        # Se unen los textos sin volver a escribirlos: el JSON queda igual al de TrainingPeaks.
        crudo = "{" + ",".join(f"{json.dumps(k)}:{v}" for k, v in partes.items()) + "}"
        datos = base64.b64encode(gzip.compress(crudo.encode(), 6)).decode()
        return {"kind": "respaldo", "estado": estado, "caracteres": len(crudo),
                "datos_gz_b64": datos, "relleno": " " * max(0, min(relleno, 200_000))}
