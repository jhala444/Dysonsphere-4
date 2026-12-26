"""Fail early, with a readable message, if an input or tool is missing."""
import argparse
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dyson.timeline import ROOT, config, load_json  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--blender", help="path to the blender executable to check")
    args = ap.parse_args()
    problems = []
    if sys.version_info < (3, 10):
        problems.append("Python 3.10+ is required")
    assets = load_json("config/assets.json")
    for ref in assets["references"]:
        p = ROOT / ref["file"]
        if not p.is_file():
            problems.append(f"missing reference image {ref['file']}")
        elif hashlib.sha256(p.read_bytes()).hexdigest() != ref["sha256"]:
            problems.append(f"{ref['file']} differs from the approved image (update config/assets.json if intended)")
    _, shots = config()
    files = {r["file"] for r in assets["references"]}
    for s in shots:
        if s["reference"] not in files:
            problems.append(f"{s['id']} points at an unlisted reference {s['reference']}")
    if args.blender:
        if not Path(args.blender).is_file() and not shutil.which(args.blender):
            problems.append(f"Blender not found at '{args.blender}' (set BLENDER=/path/to/blender)")
        else:
            out = subprocess.run([args.blender, "-b", "--factory-startup", "--python-expr",
                                  "import bpy; print('VER', bpy.app.version >= (5, 3, 0), bpy.app.version_string)"],
                                 capture_output=True, text=True)
            if "VER True" not in out.stdout:
                problems.append("Blender 5.3 or newer is required, or it failed to start:\n" + (out.stdout + out.stderr)[-600:])
    for p in problems:
        print(f"::error::{p}")
    if problems:
        sys.exit(1)
    print(f"[preflight] OK: {len(files)} references verified, {len(shots)} shots")


if __name__ == "__main__":
    main()
