"""Pasa sesiones de strength/library/workouts al formato del visor (clave "sesiones" de src/data.json).

Uso: python strength/viewer/sesiones.py WP-STR-010 WP-STR-011 ...
"""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import strength_model as sm  # noqa: E402

DATA = Path(__file__).resolve().parent / "src" / "data.json"


def dose(p, rounds=None):
    sets = p.get("sets") or rounds or 1
    if p.get("reps_per_side"): q = f"{p['reps_per_side']} por lado"
    elif p.get("reps"): q = f"{p['reps']} " + ("respiraciones lentas" if p.get("exercise_id") == "WP-MOB-015" else "reps")
    elif p.get("duration_seconds"): q = f"{p['duration_seconds']}″" + (" por lado" if p.get("laterality") == "unilateral" else "")
    else: q = ""
    s = f"{sets} × {q}" if (p.get("sets") and not rounds) else q
    extra = [x for x in [p.get("tempo"), p.get("notes")] if x]
    if p.get("rir") is not None:
        extra.append(f"RIR {p['rir']}")
    return s + (" · " + " · ".join(extra) if extra else ""), sets


def meta(b):
    if b["type"] == "circuit": return f"{b.get('rounds', 1)} rondas · {b.get('rest_between_exercises_seconds', 0)}″ pausa · {b.get('rest_between_rounds_seconds', 0)}″ entre rondas"
    if b.get("duration_seconds"): return f"{round(b['duration_seconds'] / 60)} min"
    r = b.get("rest_between_sets_seconds") or next((p["rest_seconds"] for p in b["exercises"] if p.get("rest_seconds")), None)
    if r: return f"Series seguidas · {r}″ de pausa"
    return ""


def conv(w, lib):
    blocks = []
    for b in w["blocks"]:
        exs = []
        for p in b["exercises"]:
            d, s = dose(p, b.get("rounds") if b["type"] == "circuit" else None)
            L = lib[p["exercise_id"]]
            exs.append({"l": p["label"], "n": L["n"], "eid": p["exercise_id"], "d": d, "s": s, "eq": L["eq"], "c": L["c"][0]})
        blocks.append({"id": b["id"], "name": b["name"], "meta": meta(b), "note": b.get("coach_notes"), "ex": exs})
    s = {"id": w["workout_id"], "name": w["name"], "obj": w["objective"], "dur": sm.duration_range_minutes(w), "notes": w["coach_notes"], "blocks": blocks}
    s["series"] = sum(e["s"] for b in blocks for e in b["ex"])
    lines = [s["name"], "Objetivo: " + s["obj"], ""]
    for b in blocks:
        lines.append(f"{b['id']} · {b['name']}" + (f" ({b['meta']})" if b["meta"] else ""))
        lines += [f"• {e['l']} {e['n']}: {e['d']}" for e in b["ex"]]
        if b.get("note"): lines.append("Nota: " + b["note"])
        lines.append("")
    lines += [s["notes"], "", f"Código MANADA: {s['id']}"]
    s["iv"] = "\n".join(lines)
    return s


def main(ids):
    d = json.loads(DATA.read_text())
    lib = {x["id"]: x for x in d["lib"]}
    ses = {s["id"]: s for s in d.get("sesiones", [])}
    for wid in ids:
        w = json.loads((ROOT / "strength" / "library" / "workouts" / f"{wid}.json").read_text())
        ses[wid] = conv(w, lib)
        print(wid, ses[wid]["dur"], ses[wid]["series"], "series")
    d["sesiones"] = [ses[k] for k in sorted(ses)]
    DATA.write_text(json.dumps(d, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1:])
