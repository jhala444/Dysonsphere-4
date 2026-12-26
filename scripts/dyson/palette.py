"""Derive the film's colour palette from the supplied reference images, so the
star, metals, accents and nebula stay tied to the approved design."""
import bpy
import numpy as np
from .timeline import ROOT, load_json


def _linear(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _pixels(path):
    img = bpy.data.images.load(str(path), check_existing=False)
    w, h = img.size
    buf = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(buf)
    bpy.data.images.remove(img)
    return buf.reshape(-1, 4)[::3, :3]


def _mean_lin(px, fallback):
    if len(px) < 50:
        return fallback
    return [round(float(v), 4) for v in _linear(px).mean(axis=0)]


def extract():
    assets = load_json("config/assets.json")
    px = np.concatenate([_pixels(ROOT / r["file"]) for r in assets["references"]])
    r, g, b = px[:, 0], px[:, 1], px[:, 2]
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    warm = px[(r > 0.55) & (r > b * 1.45) & (g > b)]
    wl = 0.2126 * warm[:, 0] + 0.7152 * warm[:, 1] + 0.0722 * warm[:, 2]
    order = np.argsort(wl)
    stops = []
    for lo, hi in ((0.02, 0.12), (0.35, 0.45), (0.70, 0.80), (0.96, 0.995)):
        sel = warm[order[int(lo * len(order)):int(hi * len(order))]]
        stops.append(_mean_lin(sel, [1.0, 0.4, 0.05]))
    sat = px.max(axis=1) - px.min(axis=1)
    return {
        "star_stops": stops,
        "metal": _mean_lin(px[(lum > 0.12) & (lum < 0.32) & (sat < 0.10)], [0.04, 0.04, 0.05]),
        "trim": _mean_lin(px[(lum > 0.35) & (lum < 0.6) & (r > b) & (sat < 0.25)], [0.25, 0.18, 0.11]),
        "accent_cool": _mean_lin(px[(b > 0.6) & (b > r * 1.25)], [0.3, 0.55, 1.0]),
        "sky": _mean_lin(px[(lum < 0.10) & (b >= r)], [0.004, 0.005, 0.009]),
        "source_images": [r_["file"] for r_ in assets["references"]],
    }
