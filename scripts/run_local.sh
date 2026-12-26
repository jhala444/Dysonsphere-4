#!/usr/bin/env bash
# Whole pipeline on one machine:  scripts/run_local.sh [preview|draft|final]
# BLENDER=/path/to/blender overrides the automatic download.
set -euo pipefail
cd "$(dirname "$0")/.."
QUALITY="${1:-preview}"
BLENDER="${BLENDER:-$(bash scripts/fetch_blender.sh .cache)}"
python3 scripts/preflight.py --blender "$BLENDER"
python3 -c "import PIL, numpy" 2>/dev/null || { echo "Run: pip install -r requirements.txt" >&2; exit 1; }
command -v ffmpeg >/dev/null || { echo "ffmpeg is required" >&2; exit 1; }
"$BLENDER" -b --factory-startup --python-exit-code 1 --python scripts/build_scene.py -- --out build/dyson.blend
"$BLENDER" -b build/dyson.blend --python-exit-code 1 --python scripts/validate.py
# frames are kept per scene fingerprint, so edits never mix with stale renders
FP=$(python3 -c "import sys;sys.path.insert(0,'scripts');from dyson.timeline import scene_fingerprint as f;print(f())")
FRAMES="renders/$QUALITY-$FP/frames"
for i in $(seq -w 1 11); do
  "$BLENDER" -b build/dyson.blend --python-exit-code 1 --python scripts/render.py -- --shot "S$i" --quality "$QUALITY" --out "$FRAMES"
done
python3 scripts/compare.py --frames "$FRAMES" --out "renders/$QUALITY-$FP/compare.jpg"
python3 scripts/assemble.py --frames "$FRAMES" --quality "$QUALITY" --out "renders/$QUALITY-$FP/dyson_sphere_30s.mp4"
