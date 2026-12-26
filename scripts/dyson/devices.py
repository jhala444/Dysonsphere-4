"""Deck- and side-mounted working machinery. Every builder returns one tagged
mechanical element with motion that has a visible job."""
import math
import random
from mathutils import Matrix, Vector
from .geo import Mesh, basis
from . import anim
from .world import tangent, radial


class Devices:
    def __init__(self, ctx):
        self.ctx = ctx
        self.cache = {}

    def mesh(self, key, builder):
        if key not in self.cache:
            g = Mesh(sum(map(ord, key)))
            builder(g)
            self.cache[key] = g.build(key, self.ctx.m)
        return self.cache[key]

    # -- turbine -------------------------------------------------------------
    def turbine(self, parent, matrix, speed, phase=0.0):
        ctx = self.ctx

        def housing(g):
            g.annulus(0.56, 0.70, 0.0, 0.34, "steel", n=32)
            g.annulus(0.70, 0.78, 0.04, 0.14, "gun", n=32)
            g.cyl((0, 0, 0), (0, 0, 0.05), 0.56, "composite", n=32)
            for k in range(12):
                a = k * math.tau / 12
                g.cyl((0.74 * math.cos(a), 0.74 * math.sin(a), 0.12), (0.74 * math.cos(a), 0.74 * math.sin(a), 0.19), 0.035, "gun", n=6)

        def rotor(g):
            g.cyl((0, 0, 0.06), (0, 0, 0.27), 0.17, "gun", n=20)
            g.cyl((0, 0, 0.27), (0, 0, 0.40), 0.13, "steel", n=20, r1=0.02)
            for k in range(11):
                rot = Matrix.Rotation(k * math.tau / 11, 3, "Z")
                g.box(rot @ Vector((0.35, 0, 0.19)), (0.37, 0.12, 0.022), "steel", rot @ Matrix.Rotation(0.55, 3, "X"), chamfer=0.008)
            g.box((0.11, 0, 0.29), (0.07, 0.035, 0.03), "lamp")

        root = ctx.obj("turbine", self.mesh("turbine_housing", housing), parent=parent, matrix=matrix)
        root.scale = (1.2,) * 3
        r = ctx.obj("turbine_rotor", self.mesh("turbine_rotor", rotor), parent=root)
        anim.spin(r, speed, phase=phase)
        return ctx.mech(root, "turbine")

    # -- maintenance arm (two-bone IK welding along a seam) -------------------
    def arm(self, parent, matrix, phase):
        ctx = self.ctx
        L1, L2, sz = 0.95, 0.85, 0.42

        def base(g):
            g.cyl((0, 0, 0), (0, 0, 0.18), 0.30, "gun", n=20)
            g.cyl((0, 0, 0.18), (0, 0, 0.34), 0.19, "steel", n=20)
            g.box((0.9, 0, 0.03), (1.0, 0.05, 0.03), "copper")  # the seam

        def bone(length, thick, mat):
            def build(g):
                for s in (-1, 1):
                    g.box((length / 2, s * thick * 0.8, 0), (length, thick * 0.5, thick), mat, chamfer=0.02)
                g.cyl((0, -thick * 1.3, 0), (0, thick * 1.3, 0), thick * 0.85, "gun", n=14)
                g.cyl((length * 0.12, 0, thick * 0.7), (length * 0.78, 0, thick * 0.35), 0.022, "steel", n=6)
                g.box((length * 0.55, 0, 0), (length * 0.18, thick * 1.4, thick * 0.5), "composite", chamfer=0.01)
            return build

        def tool(g):
            g.cyl((0, -0.1, 0), (0, 0.1, 0), 0.075, "gun", n=12)
            g.cyl((0, 0, 0), (0, 0, -0.09), 0.05, "steel", n=10, r1=0.015)

        root = ctx.obj("arm", self.mesh("arm_base", base), parent=parent, matrix=matrix)
        root.scale = (1.5,) * 3
        yaw = ctx.empty("arm_yaw", parent=root, loc=(0, 0, sz))
        sh = ctx.obj("arm_upper", self.mesh("arm_upper", bone(L1, 0.12, "bronze")), parent=yaw)
        el = ctx.obj("arm_fore", self.mesh("arm_fore", bone(L2, 0.095, "steel")), parent=sh, loc=(L1, 0, 0))
        wr = ctx.obj("arm_tool", self.mesh("arm_tool", tool), parent=el, loc=(L2, 0, 0))
        spark = ctx.obj("arm_spark", self.mesh("spark", lambda g: g.box((0, 0, 0), (0.045, 0.045, 0.045), "spark")), parent=wr, loc=(0, 0, -0.11))

        def solve(t):
            x = 0.95 + 0.38 * math.sin(t * 1.7 + phase)
            y = 0.30 * math.sin(t * 0.9 + phase * 2)
            d, h = math.hypot(x, y), 0.16 - sz
            dist = min(math.hypot(d, h), L1 + L2 - 1e-3)
            cg = max(-1.0, min(1.0, (dist * dist - L1 * L1 - L2 * L2) / (2 * L1 * L2)))
            g = math.acos(cg)
            sh_p = math.atan2(h, d) + math.atan2(L2 * math.sin(g), L1 + L2 * cg)
            return math.atan2(y, x), -sh_p, g

        anim.sampled(yaw, "rotation_euler", 2, lambda t: solve(t)[0], 3)
        anim.sampled(sh, "rotation_euler", 1, lambda t: solve(t)[1], 3)
        anim.sampled(el, "rotation_euler", 1, lambda t: solve(t)[2], 3)
        anim.sampled(wr, "rotation_euler", 1, lambda t: -solve(t)[1] - solve(t)[2], 3)
        for i in range(3):
            anim.sampled(spark, "scale", i, lambda t: 0.5 + 0.9 * abs(math.sin(t * 23 + phase) * math.sin(t * 7)), 1 if i == 0 else 2)
        return ctx.mech(root, "maintenance_arm")

    # -- tracking dish ---------------------------------------------------------
    def dish(self, parent, matrix, phase, scale=1.0):
        ctx = self.ctx

        def mast(g):
            g.cyl((0, 0, 0), (0, 0, 0.5), 0.10, "gun", n=12)
            g.annulus(0.1, 0.24, 0.0, 0.09, "steel", n=16)

        def bowl(g):
            for k in range(5):
                r0, r1 = 0.11 * k + 0.001, 0.11 * (k + 1)
                g.annulus(r0, r1, 0.015 * k * k, 0.015 * k * k + 0.05, "ceramic" if k % 2 else "steel", n=28)
            g.cyl((0, 0, 0), (0, 0, 0.46), 0.018, "gun", n=6)
            g.box((0, 0, 0.48), (0.07, 0.07, 0.07), "win_cool")
            for k in range(3):
                a = k * math.tau / 3
                g.cyl((0.5 * math.cos(a), 0.5 * math.sin(a), 0.25), (0, 0, 0.46), 0.010, "gun", n=5)

        root = ctx.obj("dish", self.mesh("dish_mast", mast), parent=parent, matrix=matrix)
        root.scale = (scale,) * 3
        yoke = ctx.empty("dish_yaw", parent=root, loc=(0, 0, 0.55))
        b = ctx.obj("dish_bowl", self.mesh("dish_bowl", bowl), parent=yoke)
        anim.sampled(yoke, "rotation_euler", 2, lambda t: phase + math.radians(11) * t, 24)
        anim.sampled(b, "rotation_euler", 1, lambda t: 0.75 + 0.3 * math.sin(t * 0.55 + phase), 6)
        return ctx.mech(root, "tracking_dish")

    # -- louver shutter bank ----------------------------------------------------
    def louvers(self, parent, matrix, phase):
        ctx = self.ctx

        def frame(g):
            g.box((0, 0, -0.02), (1.7, 1.02, 0.04), "composite", chamfer=0.01)
            for y in (-0.55, 0.55):
                g.box((0, y, 0.08), (1.82, 0.09, 0.2), "steel", chamfer=0.025)
            for x in (-0.89, 0.89):
                g.box((x, 0, 0.08), (0.09, 1.19, 0.2), "steel", chamfer=0.025)
            for k in range(5):
                g.box((0, -0.4 + k * 0.2, 0.005), (1.55, 0.035, 0.012), "win_warm")

        def slat(g):
            g.box((0, 0, 0), (1.66, 0.19, 0.026), "bronze", chamfer=0.008)
            g.cyl((-0.86, 0, 0), (0.86, 0, 0), 0.022, "gun", n=8)

        root = ctx.obj("louvers", self.mesh("louver_frame", frame), parent=parent, matrix=matrix)
        for k in range(5):
            s = ctx.obj("louver_slat", self.mesh("louver_slat", slat), parent=root, loc=(0, -0.4 + k * 0.2, 0.11))
            anim.sampled(s, "rotation_euler", 0, lambda t, k=k: 0.62 - 0.6 * math.cos(t * 1.5 + phase + k * 0.22), 4)
        return ctx.mech(root, "shutter_louvers")

    # -- folding radiator pair ------------------------------------------------------
    def radiator(self, parent, matrix, phase):
        ctx = self.ctx

        def base(g):
            g.box((0, 0, 0.04), (2.0, 0.42, 0.1), "gun", chamfer=0.025)
            for x in (-0.8, 0, 0.8):
                g.cyl((x - 0.1, 0, 0.13), (x + 0.1, 0, 0.13), 0.08, "steel", n=12)

        def fin(g):
            g.box((0, 0.62, 0), (1.86, 1.12, 0.035), "composite", chamfer=0.008)
            for y in (0.07, 1.19):
                g.box((0, y, 0), (1.94, 0.08, 0.075), "steel", chamfer=0.02)
            for k in range(9):
                x = -0.86 + k * 0.215
                for s in (-1, 1):
                    g.cyl((x, 0.1, s * 0.028), (x, 1.14, s * 0.028), 0.017, "copper", n=6)
            for x in (-0.93, 0.93):
                g.box((x, 0.62, 0), (0.08, 1.12, 0.07), "steel", chamfer=0.018)
                g.box((x, 1.19, 0.05), (0.06, 0.06, 0.03), "lamp")

        root = ctx.obj("radiator", self.mesh("rad_base", base), parent=parent, matrix=matrix)
        for s in (-1, 1):
            hinge = ctx.empty("rad_hinge", parent=root, loc=(0, s * 0.14, 0.14))
            hinge.rotation_euler = (0, 0, 0 if s > 0 else math.pi)
            f = ctx.obj("rad_fin", self.mesh("rad_fin", fin), parent=hinge)
            anim.sampled(f, "rotation_euler", 0, lambda t: math.radians(44 - 27 * math.cos(t * 0.95 + phase)), 4)
        return ctx.mech(root, "folding_radiator")

    # -- rail tram -----------------------------------------------------------------
    def tram(self, parent, ring_radius, deck_y, z, deg_at_mid, deg_per_s):
        """Runs along a ring: the object sits at the ring centre and rotates."""
        ctx = self.ctx
        key = f"tram_{ring_radius:.1f}_{z:.2f}"

        def body(g):
            x = ring_radius + deck_y + 0.33
            g.box((x, 0, z), (0.34, 0.95, 0.36), "ceramic", chamfer=0.09)
            g.box((x + 0.19, 0, z), (0.06, 0.62, 0.22), "bronze", chamfer=0.02)
            for k in range(5):
                for s in (-1, 1):
                    g.box((x + 0.03, -0.32 + 0.16 * k, z + s * 0.183), (0.11, 0.09, 0.015), "win_warm")
            for y in (-0.34, 0.34):
                g.box((x - 0.21, y, z), (0.1, 0.16, 0.34), "gun", chamfer=0.02)
            g.box((x, 0.49, z), (0.14, 0.025, 0.1), "lamp")
            g.box((x, -0.49, z), (0.14, 0.025, 0.1), "win_cool")

        o = ctx.obj("tram", self.mesh(key, body), parent=parent)
        anim.sampled(o, "rotation_euler", 2, lambda t: math.radians(deg_at_mid + deg_per_s * (t - 15.0)), 24)
        return ctx.mech(o, "rail_tram")


def deck_matrix(ring_radius, half_h, deg, z):
    """On a ring's outer face: x = tangent, y = ring axis, z = radially out."""
    return basis(tangent(deg), (0, 0, 1), radial(deg), radial(deg) * (ring_radius + half_h) + Vector((0, 0, z)))


def side_matrix(ring_radius, half_w, deg, side):
    """On a ring's side face: x = along ring, y = radial, z = face normal."""
    x = tangent(deg) * -side
    return basis(x, radial(deg), (0, 0, side), radial(deg) * ring_radius + Vector((0, 0, side * half_w)))
