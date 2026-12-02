import asyncio
import os
from unittest.mock import patch

import intervals_test_upload as itu
from wolfpack_migration import register_migration_tools

ENV_ON = {"MCP_SECRET": "s", "INTERVALS_WRITE_ENABLED": "1", "INTERVALS_API_KEY": "k"}

STRUCTURE = {
    "primaryIntensityMetric": "percentOfThresholdPace",
    "primaryLengthMetric": "distance",
    "structure": [{"type": "step", "length": {"value": 1, "unit": "repetition"},
                   "steps": [{"name": "Calentamiento", "length": {"value": 400, "unit": "meter"},
                              "targets": [{"minValue": 75, "maxValue": 75}],
                              "intensityClass": "warmUp", "openDuration": False}],
                   "begin": 0, "end": 400}],
}


class FakeMCP:
    def __init__(self): self.tools = {}
    def tool(self):
        def deco(fn):
            self.tools[fn.__name__] = fn
            return fn
        return deco


class FakeResponse:
    def __init__(self, data): self._data = data
    def raise_for_status(self): pass
    def json(self): return self._data


class FakeIntervals:
    """Simula Intervals.icu y registra cada llamada."""
    def __init__(self, folders=None):
        self.folders = folders if folders is not None else []
        self.calls = []
    async def __aenter__(self): return self
    async def __aexit__(self, *a): return False
    async def get(self, url):
        self.calls.append(("GET", url))
        return FakeResponse(self.folders)
    async def post(self, url, json):
        self.calls.append(("POST", url, json))
        if url.endswith("/folders"):
            return FakeResponse({"id": 50, "name": json["name"], "children": []})
        return FakeResponse({"id": 99, "workout_doc": {"steps": [{"distance": 400}]}})


def make_tool(fake):
    async def tp_get(url):
        return [{"exerciseLibraryItemId": 7, "itemName": "Swim test", "workoutTypeId": 1,
                 "structure": STRUCTURE},
                {"exerciseLibraryItemId": 8, "itemName": "Texto", "workoutTypeId": 1,
                 "structure": None}]
    m = FakeMCP()
    register_migration_tools(m, tp_get, intervals_client_factory=lambda: fake)
    return m.tools["wp_intervals_upload_test_workout"]


def test_default_is_dry_run_and_never_calls_intervals():
    fake = FakeIntervals()
    tool = make_tool(fake)
    with patch.dict(os.environ, ENV_ON):
        result = asyncio.run(tool(1, 7))
    assert result["write_performed"] is False and result["dry_run"] is True
    assert result["payload"]["name"] == "[PRUEBA] Swim test"
    assert "- 400mtr 75% Pace Calentamiento" in result["payload"]["description"]
    assert fake.calls == []


def test_confirm_without_write_switch_is_blocked():
    fake = FakeIntervals()
    tool = make_tool(fake)
    env = {**ENV_ON, "INTERVALS_WRITE_ENABLED": ""}
    with patch.dict(os.environ, env):
        result = asyncio.run(tool(1, 7, confirm=True))
    assert result["write_performed"] is False
    assert any("INTERVALS_WRITE_ENABLED" in b for b in result["blocked_by"])
    assert fake.calls == []


def test_confirm_creates_test_folder_and_workout_only_there():
    fake = FakeIntervals(folders=[{"id": 1, "name": "Mis entrenos", "children": []}])
    tool = make_tool(fake)
    with patch.dict(os.environ, ENV_ON):
        result = asyncio.run(tool(1, 7, confirm=True))
    assert result["write_performed"] is True and result["folder_created"] is True
    posts = [c for c in fake.calls if c[0] == "POST"]
    assert posts[0][2] == {"name": itu.TEST_FOLDER, "type": "FOLDER"}
    assert posts[1][2]["folder_id"] == 50  # nunca la carpeta 1 del atleta
    assert result["intervals_parsed_steps"] == 1


def test_existing_test_workout_is_not_duplicated():
    folder = {"id": 50, "name": itu.TEST_FOLDER,
              "children": [{"id": 99, "name": "[PRUEBA] Swim test"}]}
    fake = FakeIntervals(folders=[folder])
    tool = make_tool(fake)
    with patch.dict(os.environ, ENV_ON):
        result = asyncio.run(tool(1, 7, confirm=True))
    assert result["write_performed"] is False and result["workout_id"] == 99
    assert not [c for c in fake.calls if c[0] == "POST"]


def test_text_only_session_is_refused():
    fake = FakeIntervals()
    tool = make_tool(fake)
    with patch.dict(os.environ, ENV_ON):
        result = asyncio.run(tool(1, 8, confirm=True))
    assert result["write_performed"] is False and "solo_texto" in result["error"]
    assert fake.calls == []
