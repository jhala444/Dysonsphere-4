"""Contact sheet: each shot's middle frame beside the reference it follows.

    python scripts/compare.py --frames renders/frames --out renders/compare.jpg
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dyson.timeline import ROOT, shot_table  # noqa: E402


def main():
    from PIL import Image, ImageDraw

    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", default="renders/frames")
    ap.add_argument("--out", default="renders/compare.jpg")
    args = ap.parse_args()
    w, h, rows = 640, 360, shot_table()
    sheet = Image.new("RGB", (w * 2 + 12, len(rows) * (h + 26)), (32, 32, 34))
    draw = ImageDraw.Draw(sheet)
    for i, r in enumerate(rows):
        y = i * (h + 26)
        draw.text((6, y + 7), f"{r['id']}  {r['name']}   render (left)  |  {r['reference']} (right)", fill=(235, 235, 235))
        mid = ROOT / args.frames / r["id"] / f"f{(r['start'] + r['end']) // 2:04d}.png"
        for x, p in ((0, mid), (w + 12, ROOT / r["reference"])):
            if p.is_file():
                sheet.paste(Image.open(p).convert("RGB").resize((w, h), Image.LANCZOS), (x, y + 26))
    (ROOT / args.out).parent.mkdir(parents=True, exist_ok=True)
    sheet.save(ROOT / args.out, quality=92)
    print("[compare]", args.out)


if __name__ == "__main__":
    main()
