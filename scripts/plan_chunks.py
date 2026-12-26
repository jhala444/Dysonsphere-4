"""Split the film into render jobs. Each job renders whole frames of one shot,
so there are no tiles and nothing spatial to stitch; dissolve handles are
rendered by both neighbouring shots and blended later by assemble.py.

    python scripts/plan_chunks.py --chunk-size 4            # JSON job matrix
"""
import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dyson.timeline import scene_fingerprint, shot_table  # noqa: E402

MATRIX_LIMIT = 256  # GitHub Actions jobs per matrix


def plan(chunk_size):
    table = shot_table()
    size = max(1, chunk_size)
    while sum(math.ceil((r["render_end"] - r["render_start"] + 1) / size) for r in table) > MATRIX_LIMIT:
        size += 1
    chunks = []
    for r in table:
        for a in range(r["render_start"], r["render_end"] + 1, size):
            b = min(a + size - 1, r["render_end"])
            chunks.append({"id": f"{r['id']}-{a:04d}-{b:04d}", "shot": r["id"], "start": a, "end": b})
    return chunks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chunk-size", type=int, default=4)
    ap.add_argument("--shots", default="", help="comma separated shot ids; default all")
    ap.add_argument("--github-output", help="append matrix= and fingerprint= to this file")
    args = ap.parse_args()
    chunks = plan(args.chunk_size)
    if args.shots:
        wanted = {s.strip().upper() for s in args.shots.split(",") if s.strip()}
        unknown = wanted - {c["shot"] for c in chunks}
        if unknown:
            raise SystemExit(f"[plan] unknown shot ids: {sorted(unknown)}")
        chunks = [c for c in chunks if c["shot"] in wanted]
    frames = sum(c["end"] - c["start"] + 1 for c in chunks)
    matrix = json.dumps({"include": chunks}, separators=(",", ":"))
    if args.github_output:
        with open(args.github_output, "a", encoding="utf-8") as fh:
            fh.write(f"matrix={matrix}\nfingerprint={scene_fingerprint()}\njobs={len(chunks)}\nframes={frames}\n")
        print(f"[plan] {len(chunks)} jobs, {frames} rendered frames, fingerprint {scene_fingerprint()}")
    else:
        print(matrix)


if __name__ == "__main__":
    main()
