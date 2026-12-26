"""Assemble the megastructure.

Radii (scene units, star radius 10):
  18.8  containment rotor (spins)        27.5  equatorial drive ring
  22.0 / 23.5 / 25.0  meridian cage      32 / 35  inclined rings (spin)
  46.5 - 54.5  photovoltaic collector
"""
import math
import random
from mathutils import Matrix, Vector
from .geo import Mesh, basis
from . import anim, rings
from .devices import Devices, deck_matrix, side_matrix
from .hubs import Hubs
from .world import polar, radial, tangent

MERIDIANS = ((0, 22.0), (60, 23.5), (120, 25.0))
HUB_ANGLES = (0, 60, 120, 180, 240, 300)
E_R = 27.5


def meridian_matrix(az):
    """Ring-local angle 0 = equator at azimuth `az`, 90 deg = north pole."""
    return basis(radial(az), (0, 0, 1), radial(az).cross(Vector((0, 0, 1))))


def _near(deg, centres, margin):
    return any(abs((deg - c + 180) % 360 - 180) < margin for c in centres)


class Structure:
    def __init__(self, ctx):
        self.ctx = ctx
        self.dev = Devices(ctx)
        self.hubs = Hubs(ctx, self.dev)
        self.rng = random.Random(ctx.seed + 7)

    def build(self):
        self.cage()
        self.equator()
        self.spinning_rings()
        self.struts()
        self.collector()
        for i, deg in enumerate(HUB_ANGLES):
            rm = dict(MERIDIANS)[deg % 180]
            self.hubs.equatorial(deg, rm, i, inner_reach=19.6 if deg in (0, 180) else None)
        self.hubs.crown(1)
        self.hubs.crown(-1)

    def _mounted(self, ring_root, radius, w, h, angles, seed):
        """Cycle machinery kinds round a static ring."""
        kinds = ("turbine", "louvers", "arm", "turbine", "radiator", "dish", "louvers")
        for i, deg in enumerate(angles):
            kind = kinds[(i + seed) % len(kinds)]
            ph = (i * 1.7 + seed) % 6.283
            if kind == "turbine":
                self.dev.turbine(ring_root, deck_matrix(radius, h / 2, deg, w * 0.2), 75 if i % 2 else -55, ph)
            elif kind == "arm":
                self.dev.arm(ring_root, deck_matrix(radius, h / 2, deg - 2.0, w * 0.2), ph)
            elif kind == "dish":
                self.dev.dish(ring_root, deck_matrix(radius, h / 2, deg, w * 0.2), ph)
            else:
                for side in (1, -1):
                    m = side_matrix(radius, w / 2 + 0.03, deg, side)
                    if kind == "louvers":
                        self.dev.louvers(ring_root, m, ph + side)
                    elif side > 0 or i % 2:
                        self.dev.radiator(ring_root, m, ph + side)

    def cage(self):
        for idx, (az, r) in enumerate(MERIDIANS):
            angles = [d for d in range(3, 360, 12) if not _near(d, (0, 90, 180, 270), 14)]
            root, _, _ = rings.make_ring(self.ctx, f"meridian_{az}", r, meridian_matrix(az), 3.1,
                                         lambda L, s, m: rings.truss_module(L, 1.6, 1.25, s, m), mount_at=angles)
            self._mounted(root, r, 1.6, 1.25, angles, idx * 2)
            for q, (start, rate) in enumerate(((45, 0.75), (135, -0.6), (225, 0.8), (315, -0.7))):
                if (q + idx) % 2 == 0 or q < 2:
                    self.dev.tram(root, r, 0.625, -0.48, start + q, rate)

    def equator(self):
        angles = [d for d in range(0, 360, 10) if not _near(d, HUB_ANGLES, 13)]
        root, _, _ = rings.make_ring(self.ctx, "equator", E_R, Matrix.Identity(4), 3.2,
                                     lambda L, s, m: rings.truss_module(L, 2.2, 1.5, s, m), mount_at=angles)
        self._mounted(root, E_R, 2.2, 1.5, angles, 1)
        for k in range(6):
            self.dev.tram(root, E_R, 0.75, -0.66, 30 + 60 * k, 0.65 if k % 2 else -0.65)

    # -- rotating rings ------------------------------------------------------
    def spinning_rings(self):
        specs = [
            # name, radius, W, H, tilt, tilt axis azimuth, deg/s, factory
            ("inclined_a", 32.0, 1.1, 0.8, 22.0, 30.0, 1.1, lambda L, s, m: rings.lit_module(L, 1.1, 0.8, s, "bronze")),
            ("inclined_b", 35.0, 1.0, 0.7, -32.0, 90.0, -0.9, lambda L, s, m: rings.lit_module(L, 1.0, 0.7, s, "steel")),
            ("rotor", 18.8, 1.0, 0.8, 35.0, 0.0, 3.2, lambda L, s, m: rings.rotor_module(L, 1.0, 0.8, s)),
        ]
        for name, r, w, h, tilt, az, rate, factory in specs:
            mat = Matrix.Rotation(math.radians(tilt), 4, radial(az))
            root, holder, _ = rings.make_ring(self.ctx, name, r, mat, 2.8, factory, spin_parent=True)
            anim.spin(holder, rate)
            self.ctx.mech(holder, "rotating_ring")
            for node in (0, 180):
                self._yoke(mat, r, w, h, az + node, rate)

    def _yoke(self, ring_mat, r, w, h, node_deg, rate):
        """Static bearing where a spinning ring crosses the equator plane."""
        ctx = self.ctx
        u = radial(node_deg)
        local = ring_mat.to_3x3().inverted() @ u
        tan = (ring_mat.to_3x3() @ Vector((-local.y, local.x, 0))).normalized()
        frame = ctx.empty("yoke", matrix=basis(tan, u.cross(tan), u, u * r))  # x along ring, z radial
        key = f"yoke_{w}_{h}"
        roller_r = 0.26

        def body(g):
            for y in (-1, 1):
                g.box((0, y * (w / 2 + 0.66), 0), (2.0, 0.22, h + 0.9), "gun", chamfer=0.06)
                for x in (-0.7, 0, 0.7):
                    g.box((x, y * (w / 2 + 0.80), 0), (0.3, 0.07, h + 0.4), "steel", chamfer=0.02)
                    g.box((x, y * (w / 2 + 0.85), h * 0.3), (0.1, 0.02, 0.07), "win_warm")
            for z in (-1, 1):
                g.box((0, 0, z * (h / 2 + 0.36)), (1.4, w + 1.52, 0.2), "steel", chamfer=0.05)

        ctx.obj("yoke_body", self.dev.mesh(key, body), parent=frame)

        def roller(g):
            g.annulus(0.07, roller_r, -0.11, 0.11, "steel", n=24)
            for k in range(5):
                a = k * math.tau / 5
                g.cyl((0.15 * math.cos(a), 0.15 * math.sin(a), 0.11), (0.15 * math.cos(a), 0.15 * math.sin(a), 0.14), 0.035, "bronze", n=8)

        pair = ctx.empty("roller_pair", parent=frame)
        for y in (-1, 1):
            o = ctx.obj("roller", self.dev.mesh("roller", roller), parent=pair, loc=(0, y * (w / 2 + roller_r), h / 2 - 0.02))
            anim.spin(o, y * rate * r / roller_r)  # rolling without slip
        ctx.mech(pair, "drive_rollers")

        # pylon back to the equatorial ring (outward for rings beyond it)
        if r > E_R:
            start, length = E_R + 0.7, r - (E_R + 0.7) - h / 2 - 0.35

            def pylon(g):
                for y in (-0.45, 0.45):
                    for z in (-0.4, 0.4):
                        g.box((length / 2, y, z), (length, 0.15, 0.15), "gun", chamfer=0.03)
                n = max(2, int(length / 0.8))
                for k in range(n + 1):
                    x = k * length / n
                    g.box((x, 0, 0), (0.1, 1.0, 0.9), "composite", chamfer=0.02)
                g.cyl((0, 0, 0), (length, 0, 0), 0.2, "steel", n=12)

            ctx.obj("pylon", self.dev.mesh(f"pylon_{r}", pylon), loc=radial(node_deg) * start,
                    rot=(0, 0, math.radians(node_deg)))

    # -- radial trusses to the collector --------------------------------------
    def struts(self):
        ctx = self.ctx
        r0, r1 = 31.9, 46.5
        bay = (r1 - r0) / 9

        def bay_mesh(variant):
            def build(g):
                for y in (-0.55, 0.55):
                    for z in (-0.45, 0.45):
                        g.box((bay / 2, y, z), (bay, 0.17, 0.17), "gun", chamfer=0.035)
                g.box((0.06, 0, 0), (0.14, 1.34, 1.12), "steel", chamfer=0.04)
                g.box((bay / 2, 0, 0), (bay, 0.55, 0.45), "composite", chamfer=0.05)
                ang = math.atan2(1.1, bay)
                for z in (-0.45, 0.45):
                    g.box((bay / 2, 0, z), (math.hypot(bay, 1.1), 0.08, 0.07), "steel",
                          Matrix.Rotation(ang if variant % 2 else -ang, 3, "Z"), chamfer=0.015)
                for y in (-0.56, 0.56):
                    if variant < 2:
                        g.box((bay / 2, y, 0), (bay * 0.7, 0.07, 0.6), "bronze" if variant else "steel", chamfer=0.02)
                        for k in range(5):
                            g.box((bay * 0.28 + k * 0.17, y * 1.08, 0.05), (0.09, 0.02, 0.09), "win_warm" if variant else "win_cool")
                    else:
                        for k in range(3):
                            g.cyl((0, y * 0.9, -0.2 + 0.2 * k), (bay, y * 0.9, -0.2 + 0.2 * k), 0.045, "copper", n=8)
                for k in range(3):
                    g.box((0.35 + 0.4 * k, 0, 0.55), (0.26, 0.5, 0.06), "gun", chamfer=0.015)
                g.box((bay / 2, -0.3, 0.6), (bay, 0.07, 0.06), "steel")
                g.box((bay / 2, 0.3, 0.6), (bay, 0.07, 0.06), "steel")
            return self.dev.mesh(f"strut_bay_{variant}", build)

        def car(g):
            g.box((0, 0, 0), (1.15, 0.95, 0.42), "ceramic", chamfer=0.1)
            g.box((0, 0, 0.25), (0.7, 0.6, 0.1), "bronze", chamfer=0.03)
            for k in range(6):
                for y in (-0.485, 0.485):
                    g.box((-0.42 + 0.17 * k, y, 0.02), (0.1, 0.015, 0.1), "win_warm")
            for x in (-0.45, 0.45):
                g.box((x, 0, -0.27), (0.16, 0.85, 0.14), "gun", chamfer=0.02)
            g.box((0.6, 0, 0), (0.05, 0.3, 0.12), "lamp")

        for i, deg in enumerate(HUB_ANGLES):
            root = ctx.empty(f"strut_{deg}", loc=radial(deg) * r0)
            root.rotation_euler = (0, 0, math.radians(deg))
            for k in range(9):
                ctx.obj("strut_bay", bay_mesh((k * 2 + i) % 3), parent=root, loc=(k * bay, 0, 0))
            c = ctx.obj("strut_car", self.dev.mesh("strut_car", car), parent=root, loc=(5, 0, 0.93))
            anim.sampled(c, "location", 0, lambda t, i=i: 7.6 + 5.6 * math.sin(t * 0.21 + i * 1.9), 6)
            ctx.mech(c, "cargo_carriage")

    # -- photovoltaic collector -----------------------------------------------
    def collector(self):
        ctx = self.ctx
        for name, r, h in (("rail_inner", 46.9, 0.9), ("rail_outer", 54.6, 1.0)):
            rings.make_ring(ctx, name, r, Matrix.Identity(4), 3.0,
                            lambda L, s, m, h=h: rings.truss_module(L, 0.9, h, s, m))

        def panel(g):
            for y in (-1.93, 0, 1.93):
                g.box((0, y, 0), (6.9, 0.13, 0.17), "steel", chamfer=0.03)
            for k in range(8):
                g.box((-3.45 + k * 6.9 / 7, 0, -0.01), (0.11, 3.98, 0.15), "gun", chamfer=0.025)
            for y in (-0.965, 0.965):
                g.box((0, y, 0.02), (6.86, 1.79, 0.055), "pv")
                g.box((0, y, -0.06), (6.8, 1.6, 0.04), "composite")
                for x in (-2.2, 0.0, 2.2):
                    g.box((x, y, -0.14), (0.5, 0.35, 0.12), "gun", chamfer=0.03)
            g.cyl((-3.7, 0, -0.1), (3.7, 0, -0.1), 0.11, "steel", n=10)

        def pivot(g):
            for x in (-3.72, 3.72):
                g.box((x, 0, -0.16), (0.34, 0.5, 0.42), "gun", chamfer=0.06)
                g.cyl((x, -0.3, -0.1), (x, 0.3, -0.1), 0.14, "bronze", n=10)
                g.box((x, 0, 0.09), (0.1, 0.1, 0.06), "win_cool")

        pm, vm = self.dev.mesh("pv_panel", panel), self.dev.mesh("pv_pivot", pivot)
        for k in range(72):
            deg = k * 5 + 2.5
            base = ctx.empty("pv_unit", loc=radial(deg) * 50.75)
            base.rotation_euler = (0, 0, math.radians(deg))
            ctx.obj("pv_pivot", vm, parent=base)
            p = ctx.obj("pv_panel", pm, parent=base)
            anim.sampled(p, "rotation_euler", 0, lambda t, k=k: math.radians(12) * math.sin(t * 0.62 + k * 0.42), 6)
            ctx.mech(p, "solar_array_tracker")
