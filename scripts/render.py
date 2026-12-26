"""Render frames of one shot. Restart-safe: finished frames are skipped.

    blender -b build/dyson.blend --python-exit-code 1 --python scripts/render.py -- \
        --shot S03 --frames 140-151 --quality final --out renders/frames
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bpy  # noqa: E402
from build_scene import select_shot  # noqa: E402
from dyson import look  # noqa: E402
from dyson.timeline import ROOT, config, shot_table  # noqa: E402

PNG_END = b"IEND\xaeB`\x82"


def complete(path):
    if not path.is_file() or path.stat().st_size < 1024:
        return False
    with path.open("rb") as fh:
        fh.seek(-8, os.SEEK_END)
        return fh.read() == PNG_END


def use_gpu(kind):
    """Optional for self-hosted GPU runners: DYSON_DEVICE=OPTIX|CUDA|HIP|ONEAPI."""
    if not kind or kind == "CPU":
        return
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = kind
    prefs.get_devices()
    found = [d for d in prefs.devices if d.type == kind]
    if not found:
        raise SystemExit(f"[dyson] DYSON_DEVICE={kind} requested but no such device was found")
    for d in prefs.devices:
        d.use = d.type == kind
    bpy.context.scene.cycles.device = "GPU"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shot", required=True)
    ap.add_argument("--frames", help="global frame or range, e.g. 140-151; default: whole shot with handles")
    ap.add_argument("--quality", default="final", choices=["final", "draft", "preview"])
    ap.add_argument("--out", default="renders/frames")
    ap.add_argument("--scale", type=int, help="override resolution percentage")
    ap.add_argument("--samples", type=int, help="override sample count")
    ap.add_argument("--step", type=int, default=1, help="render every Nth global frame (animatics)")
    ap.add_argument("--time-budget-min", type=float, default=0, help="stop before starting a frame that will not fit")
    args = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])

    cfg, _ = config()
    shot = next((s for s in shot_table() if s["id"] == args.shot), None)
    if shot is None:
        raise SystemExit(f"[dyson] unknown shot {args.shot}")
    a, b = shot["render_start"], shot["render_end"]
    if args.frames:
        parts = [int(x) for x in args.frames.split("-")]
        a, b = parts[0], parts[-1]
    if a < shot["render_start"] or b > shot["render_end"]:
        raise SystemExit(f"[dyson] {args.shot} only covers {shot['render_start']}-{shot['render_end']}")

    sc = bpy.context.scene
    look.render_settings(cfg, args.quality)
    if args.scale:
        sc.render.resolution_percentage = args.scale
    if args.samples:
        sc.cycles.samples = args.samples
    threads = int(os.environ.get("DYSON_THREADS", "0"))
    if threads:
        sc.render.threads_mode, sc.render.threads = "FIXED", threads
    use_gpu(os.environ.get("DYSON_DEVICE", "").upper())
    select_shot(args.shot)
    out = (Path(args.out) if Path(args.out).is_absolute() else ROOT / args.out) / args.shot
    out.mkdir(parents=True, exist_ok=True)

    started, longest, times = time.time(), 0.0, {}
    for f in range(a, b + 1):
        if (f - 1) % args.step:
            continue
        target = out / f"f{f:04d}.png"
        if complete(target):
            print(f"[dyson] {args.shot} frame {f}: already rendered, skipping")
            continue
        if args.time_budget_min and time.time() - started + longest * 1.15 > args.time_budget_min * 60:
            print(f"::error::time budget reached before frame {f}; re-run failed jobs to resume")
            sys.exit(3)
        t0 = time.time()
        sc.camera = bpy.data.objects[f"CAM_{args.shot}"]
        for m in list(sc.timeline_markers):  # markers would override the camera
            sc.timeline_markers.remove(m)
        sc.frame_set(f)
        part = out / f"f{f:04d}.part.png"
        sc.render.filepath = str(part)
        bpy.ops.render.render(write_still=True)
        if not complete(part):
            raise SystemExit(f"[dyson] render of frame {f} produced no valid image")
        os.replace(part, target)
        took = time.time() - t0
        longest = max(longest, took)
        times[f] = round(took, 1)
        print(f"[dyson] {args.shot} frame {f} done in {took:.1f}s", flush=True)
    (out / f"times_{a:04d}-{b:04d}.json").write_text(json.dumps(times))


if __name__ == "__main__":
    main()
