"""Recombine rendered shots into the final silent 30 s film and check it.

    python scripts/assemble.py --frames renders/frames --out renders/dyson_sphere_30s.mp4

Frames are whole images, so there is nothing to stitch spatially. Dissolves are
blended here from the handle frames both shots rendered. Fails loudly, listing
every missing frame, instead of producing a video with gaps or black frames.
"""
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dyson.timeline import ROOT, composite_plan, config, shot_table  # noqa: E402


def need(tool):
    if not shutil.which(tool):
        raise SystemExit(f"[assemble] '{tool}' is not installed (apt-get install ffmpeg)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", default="renders/frames")
    ap.add_argument("--out", default="renders/dyson_sphere_30s.mp4")
    ap.add_argument("--quality", default="final", choices=["final", "draft", "preview"])
    ap.add_argument("--shots", default="", help="comma separated subset for test cuts")
    ap.add_argument("--crf", type=int, default=16)
    ap.add_argument("--step", type=int, default=1, help="frames were rendered with render.py --step N")
    ap.add_argument("--scale", type=int, help="resolution percentage the frames were rendered at, if overridden")
    args = ap.parse_args()
    try:
        import numpy as np
        from PIL import Image
    except ImportError as exc:
        raise SystemExit(f"[assemble] missing dependency {exc.name}: pip install -r requirements.txt")
    need("ffmpeg")
    need("ffprobe")

    cfg, _ = config()
    plan = composite_plan()
    order = sorted(plan)
    if args.shots:
        wanted = {s.strip().upper() for s in args.shots.split(",")}
        slots = [(r["start"], r["end"]) for r in shot_table() if r["id"] in wanted]
        order = [f for f in order if any(a <= f <= b for a, b in slots)]
        plan = {f: [s for s in plan[f] if s[0] in wanted] for f in order}

    fps = cfg["fps"]
    if args.step > 1:  # animatic: every Nth frame, played at fps / N
        order = [f for f in order if (f - 1) % args.step == 0]
        fps = fps / args.step

    frames = ROOT / args.frames if not Path(args.frames).is_absolute() else Path(args.frames)
    path_of = lambda shot, f: frames / shot / f"f{f:04d}.png"
    missing = sorted({(s, f) for g in order for s, f, _ in plan[g] if not path_of(s, f).is_file()})
    if missing:
        for shot, f in missing[:40]:
            print(f"::error::missing frame {shot}/f{f:04d}.png")
        raise SystemExit(f"[assemble] {len(missing)} frames missing; re-run the failed render jobs")

    scale = args.scale or cfg["quality"][args.quality]["scale"]
    want = tuple(v * scale // 100 for v in cfg["resolution"])
    out = ROOT / args.out if not Path(args.out).is_absolute() else Path(args.out)
    work = out.parent / "_sequence"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)

    def load(shot, f):
        with Image.open(path_of(shot, f)) as im:
            if im.size != want:
                raise SystemExit(f"[assemble] {shot}/f{f:04d} is {im.size}, expected {want}")
            return np.asarray(im.convert("RGB"), dtype=np.float32)

    rng = np.random.default_rng(cfg["seed"])
    worst_clip, darkest = 0.0, 255.0
    for n, g in enumerate(order, 1):
        parts = plan[g]
        total = sum(w for *_, w in parts)
        img = sum(load(s, f) * (w / total) for s, f, w in parts)
        probe = img[::4, ::4]
        worst_clip = max(worst_clip, float((probe.min(axis=2) >= 250).mean()))
        darkest = min(darkest, float(probe.max()))
        dst = work / f"{n:05d}.png"
        if len(parts) == 1:
            shutil.copyfile(path_of(*parts[0][:2]), dst)
        else:
            noisy = img + rng.random(img.shape[:2])[..., None]  # dither the blend
            Image.fromarray(noisy.clip(0, 255).astype(np.uint8)).save(dst, compress_level=3)

    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", "-framerate", f"{fps:g}", "-i", str(work / "%05d.png"),
        "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
        "-c:v", "libx264", "-preset", "slow", "-crf", str(args.crf),
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-r", f"{fps:g}", "-an", "-movflags", "+faststart", str(out)], check=True)

    probe = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-count_frames", "-show_streams", "-of", "json", str(out)]))["streams"]
    video = next(s for s in probe if s["codec_type"] == "video")
    black = subprocess.run(["ffmpeg", "-i", str(out), "-vf", "blackdetect=d=0.04:pix_th=0.06:pic_th=0.995",
                            "-an", "-f", "null", "-"], capture_output=True, text=True).stderr.count("black_start")
    report = {
        "file": out.name, "width": video["width"], "height": video["height"], "fps": video["r_frame_rate"],
        "frames": int(video["nb_read_frames"]), "seconds": int(video["nb_read_frames"]) / fps,
        "audio_streams": sum(s["codec_type"] == "audio" for s in probe), "black_segments": black,
        "worst_clipped_white_fraction": round(worst_clip, 4),
    }
    out.with_suffix(".qa.json").write_text(json.dumps(report, indent=2))
    print("[assemble]", json.dumps(report))
    shutil.rmtree(work)
    bad = []
    if (report["width"], report["height"]) != want:
        bad.append("wrong resolution")
    if report["frames"] != len(order):
        bad.append(f"{report['frames']} frames encoded, expected {len(order)}")
    if report["audio_streams"]:
        bad.append("unexpected audio")
    if black or darkest < 40:
        bad.append("black frames detected")
    if worst_clip > 0.08:
        bad.append(f"highlights clipped on {worst_clip:.1%} of a frame")
    if bad:
        raise SystemExit("[assemble] QA failed: " + "; ".join(bad))


if __name__ == "__main__":
    main()
