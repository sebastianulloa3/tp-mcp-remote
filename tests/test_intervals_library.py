import asyncio
import os
from unittest.mock import patch

import intervals_library as il

ENV_ON = {"MCP_SECRET": "s", "INTERVALS_WRITE_ENABLED": "1", "INTERVALS_API_KEY": "k",
          "INTERVALS_WRITE_ATHLETES": "i5"}


class FakeMCP:
    def tool(self):
        return lambda fn: fn


class Resp:
    def __init__(self, d): self._d, self.status_code, self.content, self.text = d, 200, b"x", ""
    def json(self): return self._d


class FakeIV:
    def __init__(self):
        self.calls = []
        self.workouts = {1: {"id": 1, "name": "Texto", "type": "Swim", "folder_id": 9, "description": "300 m suave"},
                         2: {"id": 2, "name": "Con pasos", "type": "Ride", "folder_id": 9, "description": "- 10m 60%",
                             "workout_doc": {"steps": [{"duration": 600, "power": {"value": 60, "units": "%ftp"}}]}}}
        self.folders = [{"id": 9, "name": "TP · SWIM", "type": "FOLDER", "children": list(self.workouts.values())}]
        self.athlete = {"id": "i5", "name": "Kelly Martinez",
                        "sportSettings": [{"id": 77, "types": ["Run"], "lthr": 150, "threshold_pace": 3.3333}]}
    async def __aenter__(self): return self
    async def __aexit__(self, *a): return False
    async def request(self, method, path, **kw):
        self.calls.append((method, path, kw.get("json")))
        if path == "/athlete/0/folders":
            return Resp(self.folders if method == "GET" else None)
        if path.startswith("/athlete/0/workouts/"):
            i = int(path.rsplit("/", 1)[1])
            if method == "PUT":
                self.workouts[i].update(kw["json"])
                if "- " in kw["json"].get("description", ""):
                    self.workouts[i]["workout_doc"] = {"steps": [{"duration": 60}]}
            if method == "DELETE":
                return Resp(None)
            return Resp(self.workouts[i])
        if path.startswith("/athlete/0/folders/") and method == "DELETE":
            self.folders = [f for f in self.folders if f["id"] != int(path.rsplit("/", 1)[1])]
            return Resp(None)
        if path == "/athlete/i5":
            return Resp(self.athlete)
        if path == "/athlete/i5/sport-settings/77":
            self.athlete["sportSettings"][0].update(kw["json"])
            return Resp(self.athlete["sportSettings"][0])
        raise AssertionError(f"{method} {path}")


def tools(fake):
    return il.register_intervals_library_tools(FakeMCP(), client_factory=lambda: fake)


def test_folder_lists_text_only_sessions():
    fake = FakeIV()
    r = asyncio.run(tools(fake)["iv_library_folder"](9, solo_texto=True))
    assert r["total"] == 1 and r["sesiones"][0]["id"] == 1


def test_update_is_dry_run_without_switches():
    fake = FakeIV()
    with patch.dict(os.environ, {**ENV_ON, "INTERVALS_WRITE_ENABLED": ""}):
        r = asyncio.run(tools(fake)["iv_update_library_workouts"]([{"id": 1, "description": "- 5m 70% Pace"}], confirm=True))
    assert r["dry_run"] and not [c for c in fake.calls if c[0] == "PUT"]


def test_update_writes_and_verifies_steps():
    fake = FakeIV()
    with patch.dict(os.environ, ENV_ON):
        r = asyncio.run(tools(fake)["iv_update_library_workouts"]([{"id": 1, "description": "- 300mtr 70% Pace"}], confirm=True))
    assert r["write_performed"] and r["verificacion"][0]["pasos"] == 1 and r["sin_pasos_tras_editar"] == []


def test_delete_folder_requires_exact_name():
    fake = FakeIV()
    with patch.dict(os.environ, ENV_ON):
        bad = asyncio.run(tools(fake)["iv_delete_library_folder"](9, "OTRA", confirm_delete=True))
        assert bad["write_performed"] is False and fake.folders
        ok = asyncio.run(tools(fake)["iv_delete_library_folder"](9, "TP · SWIM", confirm_delete=True))
    assert ok["write_performed"] and ok["verificacion"]["sigue_existiendo"] is False


def test_set_thresholds_converts_pace_and_checks_whitelist():
    fake = FakeIV()
    t = tools(fake)
    with patch.dict(os.environ, {**ENV_ON, "INTERVALS_WRITE_ATHLETES": ""}):
        r = asyncio.run(t["iv_set_thresholds"]("i5", "Kelly Martinez", "Run", threshold_pace="5:00", confirm=True))
        assert r["dry_run"] and r["cambios"]["threshold_pace"] == 3.3333
    with patch.dict(os.environ, ENV_ON):
        r = asyncio.run(t["iv_set_thresholds"]("i5", "Kelly Martinez", "Run", lthr=160, threshold_pace="4:30", confirm=True))
    assert r["despues"]["lthr"] == 160 and r["despues"]["ritmo_umbral"] == "4:30"


def test_set_thresholds_rejects_wrong_athlete_name():
    fake = FakeIV()
    with patch.dict(os.environ, ENV_ON):
        r = asyncio.run(tools(fake)["iv_set_thresholds"]("i5", "Luis Eduardo", "Run", lthr=160, confirm=True))
    assert r["write_performed"] is False and not [c for c in fake.calls if c[0] == "PUT"]


def test_single_word_profile_name_matches_only_exactly():
    from intervals_tools import name_matches
    assert name_matches("kelamartinez", "kelamartinez")
    assert name_matches("KelaMartinez", "kelamartinez")
    assert not name_matches("kela", "kelamartinez")
    assert not name_matches("luchomartinez", "kelamartinez")
