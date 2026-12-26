"""Measure the deliverable requirements on the built scene.

    blender -b build/dyson.blend --python-exit-code 1 --python scripts/validate.py

A mechanical element counts for a shot only if it is (a) inside that shot's
frame, (b) not hidden behind other geometry (ray cast from the camera), (c) big
enough to see and (d) moves on screen during the shot with the camera frozen,
so camera motion can never be mistaken for machinery motion.
"""
import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bpy  # noqa: E402
from bpy_extras.object_utils import world_to_camera_view  # noqa: E402
from mathutils import Vector  # noqa: E402
from build_scene import select_shot  # noqa: E402
from dyson.clearance import Clearance  # noqa: E402
from dyson.star import R as STAR_R, CORONA_R  # noqa: E402
from dyson.timeline import ROOT, composite_plan, config, scene_fingerprint, shot_table  # noqa: E402

W, H = 2560, 1440


def elements():
    """mech_id -> (root, member mesh objects), stopping at nested elements."""
    out = {}

    def walk(o, acc):
        if o.type == "MESH":
            acc.append(o)
        for ch in o.children:
            if "mech_id" not in ch:
                walk(ch, acc)

    for o in bpy.context.scene.objects:
        if "mech_id" in o:
            acc = []
            walk(o, acc)
            out[o["mech_id"]] = (o, acc)
    return out


def samples(meshes, budget=28):
    """(object, local point) pairs spread over an element."""
    out = []
    step = max(1, len(meshes) // 14)
    chosen = meshes[::step][:14]
    per = max(2, budget // max(1, len(chosen)))
    for o in chosen:
        polys = o.data.polygons
        for i in range(per):
            p = polys[(i * 7919 + 13) % len(polys)]
            out.append((o, p.center.copy()))
    return out


def screen(cam, p):
    v = world_to_camera_view(bpy.context.scene, cam, p)
    return v.x * W, v.y * H, v.z


def in_frame(s):
    return s[2] > 0.1 and 0 <= s[0] <= W and 0 <= s[1] <= H


def visible_hit(dg, origin, point, own):
    d = point - origin
    dist = d.length
    hit, loc, _n, _i, obj, _m = bpy.context.scene.ray_cast(dg, origin, d / dist, distance=dist + 0.05)
    if not hit:
        return True
    return (loc - origin).length >= dist - 0.12 or obj.original.name in own


def check_shot(shot, elems, v):
    sc = bpy.context.scene
    select_shot(shot["id"])
    cam = bpy.data.objects[f"CAM_{shot['id']}"]
    f0, f1 = shot["start"], shot["end"]
    mid = (f0 + f1) // 2
    pts = {i: samples(m) for i, (_, m) in elems.items()}

    end_world = {}
    for f in (f0, f1):
        sc.frame_set(f)
        end_world[f] = {i: [o.matrix_world @ p for o, p in pts[i]] for i in pts}

    sc.frame_set(mid)
    dg = bpy.context.evaluated_depsgraph_get()
    origin = cam.matrix_world.translation.copy()
    counted = {}
    for i, (root, members) in elems.items():
        now = [(o, o.matrix_world @ p) for o, p in pts[i]]
        proj = [screen(cam, p) for _, p in now]
        inside = [k for k, s in enumerate(proj) if in_frame(s)]
        if not inside:
            continue
        xs, ys = [proj[k][0] for k in inside], [proj[k][1] for k in inside]
        if math.hypot(max(xs) - min(xs), max(ys) - min(ys)) < v["min_size_px_at_1440p"]:
            continue
        motion = 0.0
        for k in inside:
            a, b = screen(cam, end_world[f0][i][k]), screen(cam, end_world[f1][i][k])
            motion = max(motion, math.hypot(a[0] - b[0], a[1] - b[1]))
        if motion < v["min_motion_px_at_1440p"]:
            continue
        own = {m.name for m in members}
        if any(visible_hit(dg, origin, now[k][1], own) for k in inside[:12]):
            counted[i] = (root["mech_kind"], round(motion, 1))

    # star: fraction of the facing disc that is on screen and unobstructed
    to_cam = origin.normalized()
    u = to_cam.orthogonal().normalized()
    w = to_cam.cross(u)
    centre = screen(cam, Vector((0, 0, 0)))
    seen = total = 0
    for ring in range(1, 8):
        rr = STAR_R * ring / 7.3
        for k in range(ring * 6):
            a = math.tau * k / (ring * 6)
            p = u * math.cos(a) * rr + w * math.sin(a) * rr + to_cam * math.sqrt(STAR_R ** 2 - rr ** 2)
            total += 1
            if in_frame(screen(cam, p)):
                seen += visible_hit(dg, origin, p * 1.002, {"star"})
    dist = origin.length
    ang = math.asin(min(1.0, STAR_R / dist))
    half = math.atan(18.0 / cam.data.lens)

    ships = 0
    for o in sc.objects:
        if o.get("ship") and not o.hide_render and o.visible_get():
            p = o.matrix_world.translation
            if in_frame(screen(cam, p)) and visible_hit(dg, origin, p, {o.name}):
                ships += 1

    kinds = {}
    for kind, _ in counted.values():
        kinds[kind] = kinds.get(kind, 0) + 1
    return {
        "shot": shot["id"], "name": shot["name"], "frames": shot["frames"],
        "seconds": shot["frames"] / config()[0]["fps"],
        "mechanisms_visible_and_moving": len(counted), "mechanism_types": kinds,
        "ships_visible": ships, "star_visible_fraction": round(seen / total, 3),
        "star_screen_xy": [round(centre[0] / W, 3), round(centre[1] / H, 3)],
        "star_screen_radius": round(math.tan(ang) / math.tan(half) / 2, 3),
    }


def check_camera(shot, clear, v):
    sc = bpy.context.scene
    cam = bpy.data.objects[f"CAM_{shot['id']}"]
    fps = config()[0]["fps"]
    prev = None
    worst_turn, min_clear, min_radius = 0.0, 99.0, 1e9
    for f in range(shot["render_start"], shot["render_end"] + 1):
        sc.frame_set(f)
        m = cam.matrix_world
        fwd = -m.col[2].xyz.normalized()
        if prev is not None:
            worst_turn = max(worst_turn, math.degrees(fwd.angle(prev)) * fps)
        prev = fwd
        if (f - shot["render_start"]) % 6 == 0:
            p = m.translation
            min_radius = min(min_radius, p.length)
            min_clear = min(min_clear, clear.distance(p, 4.0))
    return {"max_turn_deg_per_s": round(worst_turn, 2), "min_clearance": round(min_clear, 2),
            "min_distance_to_star_centre": round(min_radius, 1)}


def check_gears(frames=(1, 360, 720)):
    """Meshing gears must keep tooth-into-gap alignment and the right ratio."""
    sc = bpy.context.scene
    bad, pairs = 0, 0
    for f in frames:
        sc.frame_set(f)
        for p in sc.objects:
            if "gear_partner" not in p:
                continue
            g = next((c for c in p.parent.children if c.name == p["gear_partner"]), None)
            beta = p["gear_beta"]
            na, nb = (48, 12) if g.name.startswith("main_gear") else (40, 12)
            pa, pb = math.tau / na, math.tau / nb
            ua = ((beta - g.rotation_euler.z) / pa) % 1.0
            ub = ((beta + math.pi - p.rotation_euler.z) / pb) % 1.0
            err = abs(((ua + ub) % 1.0) - 0.5)
            pairs += 1
            if err > 0.01:
                bad += 1
    return {"pair_samples": pairs, "misaligned": bad}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", default="build/validation_report.json")
    args = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    cfg, _ = config()
    v = cfg["validation"]
    table = shot_table()
    fails, sc = [], bpy.context.scene

    def need(ok, msg):
        if not ok:
            fails.append(msg)

    total = sum(s["frames"] for s in table)
    need(len(table) == 11, f"expected 11 shots, found {len(table)}")
    need(total == cfg["total_frames"] == 30 * cfg["fps"], f"durations total {total / cfg['fps']}s, expected 30s")
    need(sorted(composite_plan()) == list(range(1, total + 1)), "composite plan does not cover frames 1..720 exactly once")
    res = (sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage)
    need(res == (2560, 1440, 100), f"saved render size is {res}, expected 2560x1440 at 100%")
    need(sc.render.engine == "CYCLES", "render engine is not Cycles")
    need(sc.render.fps == cfg["fps"], "fps mismatch")

    # glow geometry must not occlude ray casts
    for o in sc.objects:
        if o.get("fx"):
            o.hide_viewport = True
    elems = elements()
    shots = []
    for shot in table:
        r = check_shot(shot, elems, v)
        sc.frame_set((shot["start"] + shot["end"]) // 2)
        r.update(check_camera(shot, Clearance(), v))
        shots.append(r)
        sid = r["shot"]
        need(r["mechanisms_visible_and_moving"] >= v["min_mechanisms_per_shot"],
             f"{sid}: only {r['mechanisms_visible_and_moving']} visible moving mechanisms")
        need(len(r["mechanism_types"]) >= v["min_mechanism_types_per_shot"], f"{sid}: only {len(r['mechanism_types'])} mechanism types")
        need(r["ships_visible"] >= v["min_ships_per_shot"], f"{sid}: only {r['ships_visible']} ships visible")
        need(r["star_visible_fraction"] >= v["min_star_visible_fraction"], f"{sid}: star {r['star_visible_fraction']:.0%} visible")
        need(r["max_turn_deg_per_s"] <= v["max_view_turn_deg_per_s"], f"{sid}: camera turns {r['max_turn_deg_per_s']} deg/s")
        need(r["min_clearance"] >= v["min_camera_clearance"], f"{sid}: camera {r['min_clearance']} from geometry")
        need(r["min_distance_to_star_centre"] > CORONA_R + 1, f"{sid}: camera enters the corona")
        print(f"[validate] {sid} mech={r['mechanisms_visible_and_moving']:3d} types={len(r['mechanism_types'])} ships={r['ships_visible']:2d} "
              f"star={r['star_visible_fraction']:.0%} xy={r['star_screen_xy']} r={r['star_screen_radius']} "
              f"turn={r['max_turn_deg_per_s']} clear={r['min_clearance']}", flush=True)

    # match cuts need the star to hold its place and size across the edit
    for a, b in zip(shots, shots[1:]):
        kind = next(s for s in table if s["id"] == a["shot"])["transition_out"]
        if kind == "match":
            d = math.dist(a["star_screen_xy"], b["star_screen_xy"])
            k = b["star_screen_radius"] / a["star_screen_radius"]
            print(f"[validate] match cut {a['shot']}->{b['shot']}: star offset {d:.3f}, size ratio {k:.2f}")
            need(d <= 0.12 and 0.75 <= k <= 1.33, f"match cut {a['shot']}->{b['shot']} does not line up (offset {d:.2f}, ratio {k:.2f})")

    gears = check_gears()
    need(gears["misaligned"] == 0 and gears["pair_samples"] > 0, f"gear meshing check failed: {gears}")
    report = {
        "fingerprint": scene_fingerprint(), "passed": not fails, "failures": fails,
        "total_frames": total, "total_seconds": total / cfg["fps"], "shot_count": len(table),
        "render_size": [2560, 1440], "tagged_mechanisms": len(elems), "gear_meshing": gears, "shots": shots,
    }
    path = ROOT / args.report
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2))
    print(f"[validate] {'PASS' if not fails else 'FAIL'} -> {path}")
    for f in fails:
        print(f"::error::{f}")
    if fails:
        sys.exit(1)


if __name__ == "__main__":
    main()
