"""Compatibilidad del servidor (SDK mcp 1.9.4) con clientes MCP más nuevos.

claude.ai ya habla la versión del protocolo 2026-07-28 y abre la conexión con
`server/discover`. El SDK 1.9.4 no conoce ese método y responde -32602
("Invalid request parameters"); con ese código el cliente no hace el arranque
clásico (`initialize`) y salta a buscar inicio de sesión OAuth, que este servidor
no tiene. La especificación pide -32601 ("Method not found") para un método
desconocido: con eso el cliente vuelve a `initialize`, que el SDK sí soporta.

Sin dependencias de `mcp`, para poder probarlo aislado.
"""
from __future__ import annotations

import json

UNSUPPORTED_METHODS = {"server/discover"}


async def read_body(receive) -> bytes:
    body, more = b"", True
    while more:
        msg = await receive()
        if msg.get("type") != "http.request":
            break
        body += msg.get("body", b"")
        more = msg.get("more_body", False)
    return body


def replay(body: bytes, receive):
    """Devuelve un `receive` que entrega el cuerpo ya leído y luego delega."""
    sent = False

    async def _receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        return await receive()

    return _receive


def method_not_found(body: bytes) -> bytes | None:
    """Respuesta JSON-RPC -32601 si el cuerpo pide un método no soportado."""
    try:
        msg = json.loads(body or b"null")
    except ValueError:
        return None
    if not isinstance(msg, dict) or msg.get("method") not in UNSUPPORTED_METHODS:
        return None
    if "id" not in msg:  # notificación: no lleva respuesta
        return b""
    return json.dumps({"jsonrpc": "2.0", "id": msg["id"],
                       "error": {"code": -32601, "message": "Method not found"}}).encode()


async def handle_post(scope, receive, send, app):
    body = await read_body(receive)
    answer = method_not_found(body)
    if answer is None:
        return await app(scope, replay(body, receive), send)
    status = 200 if answer else 202
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"application/json")]})
    await send({"type": "http.response.body", "body": answer})
