import asyncio
import json

import mcp_compat as mc


def run(body: bytes):
    sent, reached = [], {}

    async def app(scope, receive, send):
        msg = await receive()
        reached["body"] = msg["body"]
        await send({"type": "http.response.start", "status": 200, "headers": []})

    chunks = [{"type": "http.request", "body": body[:5], "more_body": True},
              {"type": "http.request", "body": body[5:], "more_body": False}]

    async def receive():
        return chunks.pop(0) if chunks else {"type": "http.disconnect"}

    async def send(m):
        sent.append(m)

    asyncio.run(mc.handle_post({"type": "http", "method": "POST"}, receive, send, app))
    return sent, reached


def test_server_discover_gets_method_not_found():
    sent, reached = run(json.dumps({"jsonrpc": "2.0", "id": 7, "method": "server/discover",
                                    "params": {}}).encode())
    assert reached == {}
    assert sent[0]["status"] == 200
    body = json.loads(sent[1]["body"])
    assert body == {"jsonrpc": "2.0", "id": 7, "error": {"code": -32601, "message": "Method not found"}}


def test_initialize_passes_through_with_full_body():
    raw = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}).encode()
    sent, reached = run(raw)
    assert reached["body"] == raw and sent[0]["status"] == 200


def test_invalid_json_passes_through():
    sent, reached = run(b"no es json")
    assert reached["body"] == b"no es json"
