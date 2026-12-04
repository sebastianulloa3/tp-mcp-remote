import asyncio
import os
from unittest.mock import patch

import pytest

pytest.importorskip("mcp")


def call(app, method, path):
    sent, seen = [], {}

    async def inner(scope, receive, send):
        seen["path"] = scope["path"]
        await send({"type": "http.response.start", "status": 200, "headers": []})

    async def send(msg):
        sent.append(msg)

    async def receive():
        return {"type": "http.request"}

    with patch.dict(os.environ, {"MCP_SECRET": "abc"}):
        import server
        wrapper = server._NormalizeMcpPath(inner)
        asyncio.run(wrapper({"type": "http", "method": method, "path": path}, receive, send))
    return sent[0]["status"], seen.get("path")


def test_get_on_mcp_path_is_405_not_406():
    assert call(None, "GET", "/mcp/abc") == (405, None)
    assert call(None, "DELETE", "/mcp/abc") == (405, None)


def test_post_on_secret_path_reaches_mcp():
    assert call(None, "POST", "/mcp/abc") == (200, "/mcp/")


def test_other_paths_are_404():
    assert call(None, "GET", "/.well-known/oauth-authorization-server")[0] == 404
