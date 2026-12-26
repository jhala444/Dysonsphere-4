"""Shot timing and transition math. Pure Python (no bpy) so tests, the CI
planner and the assembler share exactly the same numbers."""
import json
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load_json(rel):
    path = ROOT / rel
    if not path.is_file():
        raise SystemExit(f"[dyson] missing required file: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def config():
    return load_json("config/render.json"), load_json("config/shots.json")["shots"]


def shot_table():
    """Each shot's timeline slot [start, end] plus the extra frames it must
    render so that dissolves have material on both sides of the boundary."""
    cfg, shots = config()
    half = cfg["dissolve_frames"] // 2
    table, start = [], 1
    for i, shot in enumerate(shots):
        row = dict(shot)
        row["index"] = i
        row["start"] = start
        row["end"] = start + shot["frames"] - 1
        row["in_handle"] = half if i and shots[i - 1]["transition_out"] == "dissolve" else 0
        row["out_handle"] = half if i < len(shots) - 1 and shot["transition_out"] == "dissolve" else 0
        row["render_start"] = row["start"] - row["in_handle"]
        row["render_end"] = row["end"] + row["out_handle"]
        table.append(row)
        start += shot["frames"]
    return table


def composite_plan():
    """For every output frame: [(shot_id, frame, weight), ...]. Weights sum to 1."""
    cfg, _ = config()
    table = shot_table()
    half = cfg["dissolve_frames"] // 2
    plan = {}
    for row in table:
        for f in range(row["start"], row["end"] + 1):
            plan[f] = [(row["id"], f, 1.0)]
    for a, b in zip(table, table[1:]):
        if a["transition_out"] != "dissolve":
            continue
        cut = b["start"]
        for k, f in enumerate(range(cut - half, cut + half)):
            t = (k + 0.5) / (2 * half)
            w = t * t * (3 - 2 * t)  # smoothstep
            plan[f] = [(a["id"], f, 1.0 - w), (b["id"], f, w)]
    return plan


def scene_fingerprint():
    """Hash of everything that changes pixels; names frame folders/artifacts so
    stale frames are never mixed with new ones."""
    h = hashlib.sha256()
    files = sorted((ROOT / "scripts").rglob("*.py")) + sorted((ROOT / "config").glob("*.json"))
    for p in files + sorted((ROOT / "references").glob("*.png")):
        h.update(p.relative_to(ROOT).as_posix().encode())
        h.update(p.read_bytes())
    return h.hexdigest()[:10]
