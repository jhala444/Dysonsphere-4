"""Three ship classes, background convoys on clear orbits, and per-shot hero
fly-bys authored in camera space."""
import math
import random
import bpy
from mathutils import Matrix, Vector
from .geo import Mesh
from . import anim
from .world import radial


def _hull_prism(g, profile, z0, z1, mat, taper=0.72):
    """Extrude an XY outline with a narrower roof (chamfered deck)."""
    n = len(profile)
    cx = sum(p[0] for p in profile) / n
    verts = [(x, y, z0) for x, y in profile] + [(cx + (x - cx) * taper, y * taper, z1) for x, y in profile]
    faces = [[i, (i + 1) % n, (i + 1) % n + n, i + n] for i in range(n)]
    faces += [list(range(n - 1, -1, -1)), list(range(n, 2 * n))]
    g.add(verts, faces, mat)


def hauler(g):
    g.box((0, 0, 0), (2.6, 0.24, 0.22), "gun", chamfer=0.05)
    for k in range(4):
        x = -0.55 + k * 0.42
        for y in (-0.28, 0.28):
            g.box((x, y, -0.02), (0.37, 0.30, 0.34), "hull" if k % 2 else "bronze", chamfer=0.06)
            g.box((x, y * 1.57, -0.02), (0.22, 0.02, 0.05), "composite")
    _hull_prism(g, [(0.95, -0.27), (1.45, -0.16), (1.65, 0.0), (1.45, 0.16), (0.95, 0.27)], -0.16, 0.2, "hull")
    g.box((1.12, 0, 0.27), (0.28, 0.24, 0.13), "steel", chamfer=0.035)
    for k in range(5):
        g.box((1.265, -0.09 + k * 0.045, 0.28), (0.012, 0.026, 0.026), "win_warm")
        for y in (-0.247, 0.247):
            g.box((1.02 + k * 0.07, y * (1 - k * 0.07), 0.02), (0.035, 0.012, 0.025), "win_cool")
    g.box((-1.1, 0, 0), (0.55, 0.82, 0.3), "hull", chamfer=0.09)
    for y in (-0.27, 0.27):
        g.cyl((-1.25, y, 0), (-1.55, y, 0), 0.14, "gun", n=14, r1=0.17)
        g.cyl((-1.548, y, 0), (-1.556, y, 0), 0.13, "engine", n=14)
    g.cyl((0.4, 0, 0.11), (0.4, 0, 0.55), 0.012, "steel", n=5)
    g.box((0.4, 0, 0.56), (0.035, 0.035, 0.035), "lamp")
    for x in (-0.8, -0.1, 0.6):
        g.box((x, 0, 0.14), (0.3, 0.14, 0.07), "steel", chamfer=0.02)


def corvette(g):
    _hull_prism(g, [(1.0, 0.0), (0.35, 0.2), (-0.45, 0.26), (-0.75, 0.16), (-0.75, -0.16), (-0.45, -0.26), (0.35, -0.2)],
                -0.09, 0.14, "hull")
    for s in (-1, 1):
        _hull_prism(g, [(0.05, s * 0.22), (-0.55, s * 0.72), (-0.75, s * 0.72), (-0.6, s * 0.22)][::s], -0.035, 0.015, "gun", 0.93)
        g.box((-0.62, s * 0.72, 0.0), (0.42, 0.09, 0.09), "steel", chamfer=0.025)
        g.box((-0.41, s * 0.72, 0.0), (0.02, 0.05, 0.05), "lamp")
        g.cyl((-0.6, s * 0.11, 0.02), (-0.9, s * 0.11, 0.02), 0.075, "gun", n=12, r1=0.095)
        g.cyl((-0.898, s * 0.11, 0.02), (-0.906, s * 0.11, 0.02), 0.072, "engine", n=12)
    g.box((0.32, 0, 0.15), (0.24, 0.13, 0.05), "glass", chamfer=0.02)
    g.box((-0.25, 0, 0.17), (0.46, 0.16, 0.07), "steel", chamfer=0.025)
    for k in range(6):
        g.box((-0.42 + k * 0.07, 0.085, 0.17), (0.028, 0.012, 0.02), "win_warm")
        g.box((-0.42 + k * 0.07, -0.085, 0.17), (0.028, 0.012, 0.02), "win_warm")


def shuttle(g):
    g.box((0, 0, 0), (0.55, 0.26, 0.17), "hull", chamfer=0.06)
    g.box((0.32, 0, -0.01), (0.14, 0.18, 0.11), "steel", chamfer=0.04)
    g.box((0.385, 0, 0.01), (0.015, 0.12, 0.035), "win_cool")
    for s in (-1, 1):
        g.box((-0.1, s * 0.2, 0), (0.34, 0.11, 0.09), "gun", chamfer=0.03)
        g.cyl((-0.268, s * 0.2, 0), (-0.276, s * 0.2, 0), 0.035, "engine", n=10)
    g.box((-0.05, 0, 0.1), (0.2, 0.1, 0.04), "bronze", chamfer=0.012)


CLASSES = {  # builder, nozzle offsets, plume radius, plume length
    "hauler": (hauler, [(-1.556, -0.27, 0), (-1.556, 0.27, 0)], 0.12, 1.5),
    "corvette": (corvette, [(-0.906, -0.11, 0.02), (-0.906, 0.11, 0.02)], 0.065, 1.0),
    "shuttle": (shuttle, [(-0.276, -0.2, 0), (-0.276, 0.2, 0)], 0.033, 0.45),
}


class Fleet:
    def __init__(self, ctx):
        self.ctx = ctx
        self.meshes, self.plumes = {}, {}

    def ship(self, cls, parent=None, collection=None, scale=1.0):
        ctx = self.ctx
        builder, nozzles, pr, pl = CLASSES[cls]
        if cls not in self.meshes:
            g = Mesh(len(cls))
            builder(g)
            self.meshes[cls] = g.build(f"ship_{cls}", ctx.m)
            p = Mesh(1)
            p.cyl((-pl, 0, 0), (0, 0, 0), pr * 0.15, "plume", n=12, r1=pr, caps=False)
            self.plumes[cls] = p.build(f"plume_{cls}", ctx.m)
        o = ctx.obj(f"ship_{cls}", self.meshes[cls], parent=parent)
        o.scale = (scale,) * 3
        o["ship"] = cls
        parts = [o]
        for n in nozzles:
            q = ctx.obj("plume", self.plumes[cls], parent=o, loc=n)
            q.visible_shadow = q.visible_diffuse = q.visible_glossy = False
            q["fx"] = True
            parts.append(q)
        if collection:
            for q in parts:
                ctx.col.objects.unlink(q)
                collection.objects.link(q)
        return o

    def traffic(self):
        """Convoys on inclined circular orbits. Node azimuths are chosen so they
        cross the equator plane between the radial trusses."""
        rng = random.Random(self.ctx.seed + 11)
        lanes = [(39.5, 14, 30, 2.2), (41.5, -17, 90, -2.0), (43.0, 22, 150, 1.8), (38.5, -28, 30, -2.4),
                 (62.0, 11, 90, 1.3), (66.0, -14, 150, -1.2), (71.0, 19, 30, 1.0), (44.0, 33, 90, 2.0)]
        for i, (r, inc, node, rate) in enumerate(lanes):
            base = self.ctx.empty(f"lane_{i}")
            base.rotation_mode = "QUATERNION"
            base.rotation_quaternion = Matrix.Rotation(math.radians(inc), 3, radial(node)).to_quaternion()
            for c in range(3):
                pivot = self.ctx.empty("convoy", parent=base)
                anim.spin(pivot, rate, phase=math.radians(c * 120 + i * 47 + rng.uniform(-20, 20)))
                lead = rng.choice(("hauler", "corvette", "corvette"))
                for k in range(rng.randint(2, 4)):
                    cls = lead if k == 0 else rng.choice(("corvette", "shuttle", "shuttle"))
                    seat = self.ctx.empty("seat", parent=pivot)
                    seat.rotation_euler = (0, 0, math.radians(-k * 2.3 * math.copysign(1, rate)))
                    s = self.ship(cls, parent=seat)
                    s.location = (r + rng.uniform(-0.8, 0.8), 0, rng.uniform(-0.6, 0.6))
                    s.rotation_euler = (0, 0, math.radians(90 if rate > 0 else -90))

    def hero(self, shot, cam_at, clearance):
        """`cam_at(frame)` -> (position, rotation matrix, tan_half_h, tan_half_v)."""
        col = bpy.data.collections.new(f"shot_{shot['id']}")
        self.ctx.col.children.link(col)
        f0, f1 = shot["start"], shot["end"]
        fps = self.ctx.cfg["fps"]
        for n, (cls, a, b) in enumerate(shot.get("ships", [])):
            path = None
            tries = [(k, dy) for dy in (0, 0.18, -0.18, 0.35, -0.35) for k in (1, 0.82, 1.2, 0.66, 1.45, 0.52, 1.8, 2.3)]
            for k_depth, dy in tries:
                pts = []
                for f, (sx, sy, depth) in ((f0, a), (f1, b)):
                    pos, rot, th, tv = cam_at(f)
                    d = depth * k_depth
                    local = Vector((sx * d * th, (sy + dy) * d * tv, -d))
                    pts.append(pos + rot @ local)
                samples = [pts[0].lerp(pts[1], u / 8) for u in range(-1, 10)]
                if clearance is None or clearance.path_clear(samples, 1.6 if cls == "hauler" else 0.9):
                    path = pts
                    break
            if path is None:
                raise RuntimeError(f"no collision-free path for ship {n} in {shot['id']}; edit config/shots.json")
            o = self.ship(cls, collection=col)
            vel = (path[1] - path[0]) / ((f1 - f0) / fps)
            o.rotation_euler = vel.to_track_quat("X", "Z").to_euler()
            span = f1 - f0
            anim.move(o, path[0] + (path[1] - path[0]) * ((anim.FIRST - f0) / span),
                      path[0] + (path[1] - path[0]) * ((anim.LAST - f0) / span))
        return col
