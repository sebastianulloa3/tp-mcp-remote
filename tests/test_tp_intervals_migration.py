import asyncio
import os
from unittest.mock import patch

import tp_intervals_migration as tim
from intervals_translator import translate_structure
from wolfpack_migration import register_migration_tools

ENV_ON = {"MCP_SECRET": "s", "INTERVALS_WRITE_ENABLED": "1", "INTERVALS_API_KEY": "k"}

RIDE = {"primaryIntensityMetric": "percentOfFtp", "primaryLengthMetric": "duration",
        "structure": [{"type": "step", "length": {"value": 1, "unit": "repetition"},
                       "steps": [{"name": "Z2", "length": {"value": 600, "unit": "second"},
                                  "targets": [{"minValue": 56, "maxValue": 75}],
                                  "intensityClass": "active", "openDuration": False}]}]}
RPE = {"primaryIntensityMetric": "rpe", "primaryLengthMetric": "duration",
       "structure": [{"type": "step", "length": {"value": 1, "unit": "repetition"},
                      "steps": [{"name": "Firme", "length": {"value": 300, "unit": "second"},
                                 "targets": [{"minValue": 7}], "intensityClass": "active",
                                 "openDuration": False}]}]}


class FakeMCP:
    def __init__(self): self.tools = {}
    def tool(self):
        def deco(fn):
            self.tools[fn.__name__] = fn
            return fn
        return deco


class FakeResp:
    def __init__(self, data, status=200):
        self._d, self.status_code, self.content, self.text = data, status, b"x", ""
    def json(self): return self._d


class FakeIntervals:
    """Librería de Intervals simulada: carpetas con hijos."""
    def __init__(self, folders=None):
        self.folders = folders or []
        self.calls = []
        self.next_id = 100
    async def __aenter__(self): return self
    async def __aexit__(self, *a): return False
    async def request(self, method, path, **kw):
        self.calls.append((method, path, kw.get("json")))
        if method == "GET" and path.endswith("/folders"):
            return FakeResp(self.folders)
        if method == "POST" and path.endswith("/folders"):
            f = {"id": self.next_id, "name": kw["json"]["name"], "type": kw["json"]["type"], "children": []}
            self.next_id += 1
            self.folders.append(f)
            return FakeResp(f)
        if method == "POST" and path.endswith("/workouts/bulk"):
            for w in kw["json"]:
                f = next(x for x in self.folders if x["id"] == w["folder_id"])
                f["children"].append({**w, "workout_doc": {"steps": [1]} if "- " in w["description"] else {}})
            return FakeResp(kw["json"])
        raise AssertionError(f"llamada inesperada {method} {path}")


LIB_ITEMS = [
    {"exerciseLibraryItemId": 1, "itemName": "Tempo", "workoutTypeId": 2, "description": "Notas",
     "coachComments": "Ánimo", "structure": RIDE},
    {"exerciseLibraryItemId": 2, "itemName": "Tempo", "workoutTypeId": 2, "description": "Notas",
     "coachComments": "Ánimo", "structure": RIDE},  # copia idéntica
    {"exerciseLibraryItemId": 3, "itemName": "Grupal", "workoutTypeId": 100, "description": "Solo texto",
     "structure": None},
]


def tools_with(fake):
    async def tp_get(url):
        if url.endswith("/exerciselibrary/v2/libraries"):
            return [{"exerciseLibraryId": 7, "libraryName": "WOLFPACK BIKE"}]
        if url.endswith("/libraries/7/items"):
            return LIB_ITEMS
        if url.endswith("/plans/9"):
            return {"planId": 9, "title": "Base 70.3", "startDate": "2026-01-05T00:00:00",
                    "endDate": "2026-01-11T00:00:00", "weekCount": 1}
        if "/plans/9/workouts/" in url:
            return [{"workoutId": 11, "title": "Descanso", "workoutTypeValueId": 7, "workoutDay": "2026-01-05T00:00:00"},
                    {"workoutId": 12, "title": "Bici Z2", "workoutTypeValueId": 2, "workoutDay": "2026-01-06T00:00:00",
                     "description": "Suave", "structure": RIDE},
                    {"workoutId": 13, "title": "Fuerza", "workoutTypeValueId": 9, "workoutDay": "2026-01-08T00:00:00",
                     "description": "Circuito", "structure": None}]
        raise AssertionError(url)
    m = FakeMCP()
    register_migration_tools(m, tp_get, library_client_factory=lambda: fake)
    return m.tools


def test_rpe_keeps_timed_steps_with_text_cue():
    assert translate_structure(RPE) == "- 5m esfuerzo RPE 7 Firme"


def test_library_dry_run_never_calls_intervals():
    fake = FakeIntervals()
    with patch.dict(os.environ, {**ENV_ON, "INTERVALS_WRITE_ENABLED": ""}):
        r = asyncio.run(tools_with(fake)["wp_migrate_library_to_intervals"](7, confirm=True))
    assert r["dry_run"] is True and r["carpeta"] == "TP · WOLFPACK BIKE"
    assert r["sesiones"] == 3 and r["estructuradas"] == 2 and r["solo_texto"] == 1
    assert fake.calls == []


def test_library_migration_creates_folder_dedupes_and_verifies():
    fake = FakeIntervals()
    tools = tools_with(fake)
    with patch.dict(os.environ, ENV_ON):
        r = asyncio.run(tools["wp_migrate_library_to_intervals"](7, confirm=True))
        assert r["carpeta_creada"] is True and r["creadas"] == 2  # la copia idéntica no se duplica
        assert r["verificacion"]["con_pasos_en_intervals"] == 1
        posted = [c for c in fake.calls if c[1].endswith("/workouts/bulk")][0][2]
        assert posted[0]["type"] == "Ride" and "- 10m 56-75% Z2" in posted[0]["description"]
        assert "Origen: TrainingPeaks, librería 7" in posted[0]["description"]
        assert posted[1]["type"] == "Workout"
        again = asyncio.run(tools["wp_migrate_library_to_intervals"](7, confirm=True))
    assert again["creadas"] == 0 and again["carpeta_creada"] is False


def test_plan_migration_uses_plan_days_and_skips_rest():
    fake = FakeIntervals()
    with patch.dict(os.environ, ENV_ON):
        r = asyncio.run(tools_with(fake)["wp_migrate_plan_to_intervals"](9, confirm=True))
    assert r["tipo"] == "PLAN" and r["carpeta"] == "TP · Base 70.3"
    assert r["dias_de_descanso_omitidos"] == 1 and r["creadas"] == 2
    posted = [c for c in fake.calls if c[1].endswith("/workouts/bulk")][0][2]
    assert [(p["day"], p["type"]) for p in posted] == [(1, "Ride"), (3, "WeightTraining")]


def test_writes_go_in_chunks(monkeypatch):
    monkeypatch.setattr(tim, "CHUNK", 1)
    fake = FakeIntervals()
    with patch.dict(os.environ, ENV_ON):
        asyncio.run(tools_with(fake)["wp_migrate_library_to_intervals"](7, confirm=True))
    assert len([c for c in fake.calls if c[1].endswith("/workouts/bulk")]) == 2


def test_long_names_are_cut_to_80_and_kept_in_description():
    long = "Sesión " + "muy larga " * 12
    item = tim.convert(long, 3, "Notas", None, None, "origen")
    assert len(item["name"]) == 80 and item["name"].endswith("…")
    assert item["description"].startswith(long.strip())
