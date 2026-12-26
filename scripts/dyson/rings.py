"""Ring girders built from bent, instanced modules."""
import math
import random
from mathutils import Matrix, Vector
from .geo import Mesh

Z = "Z"


def _greebles(g, rng, L, y_top, a_lo, a_hi, count, mats):
    for _ in range(count):
        sx = rng.uniform(0.08, 0.55)
        sz = rng.uniform(0.07, min(0.4, a_hi - a_lo))
        sy = rng.choice((0.04, 0.07, 0.1, 0.18))
        x = rng.uniform(-L / 2 + sx / 2 + 0.05, L / 2 - sx / 2 - 0.05)
        z = rng.uniform(a_lo + sz / 2, a_hi - sz / 2)
        kind = rng.random()
        mat = rng.choice(mats)
        if kind < 0.72:
            g.box((x, y_top + sy / 2, z), (sx, sy, sz), mat, chamfer=0.018)
            if rng.random() < 0.35:  # second tier: hatches and vent slats
                for k in range(rng.randint(2, 4)):
                    g.box((x - sx * 0.3 + sx * 0.2 * k, y_top + sy + 0.012, z), (sx * 0.08, 0.025, sz * 0.7), "composite")
        elif kind < 0.9:
            r = min(sz, sx) * 0.45
            g.cyl((x, y_top, z), (x, y_top + sy + 0.04, z), r, mat, n=12)
            g.cyl((x, y_top + sy + 0.04, z), (x, y_top + sy + 0.07, z), r * 0.55, "composite", n=12)
        else:
            g.cyl((x - sx / 2, y_top + 0.04, z), (x + sx / 2, y_top + 0.04, z), 0.035, "copper", n=8)


def _side(g, rng, L, H, W, s, style):
    """One side face (a = s * W/2) of the girder."""
    face = s * (W / 2 - 0.09)
    h_in = H - 0.34
    if style == "panels":
        x = -L / 2 + 0.2
        while x < L / 2 - 0.35:
            w = min(rng.uniform(0.35, 1.0), L / 2 - 0.2 - x)
            mat = rng.choice(("gun", "gun", "gun", "steel", "bronze"))
            g.box((x + w / 2, 0, face), (w - 0.05, h_in * rng.uniform(0.75, 1.0), 0.08), mat, chamfer=0.022)
            for _ in range(rng.randint(1, 3)):
                g.box((x + rng.uniform(0.1, max(0.11, w - 0.1)), rng.uniform(-h_in * 0.35, h_in * 0.35), face + s * 0.06),
                      (rng.uniform(0.06, 0.22), rng.uniform(0.04, 0.14), 0.05), rng.choice(("composite", "steel")), chamfer=0.012)
            if rng.random() < 0.55:
                for k in range(int((w - 0.1) / 0.11)):
                    g.box((x + 0.1 + k * 0.11, h_in * 0.22, face + s * 0.045), (0.055, 0.045, 0.012),
                          "win_warm" if rng.random() < 0.6 else "win_cool")
            x += w
    elif style == "lattice":
        n = 3
        step = (L - 0.3) / n
        for k in range(n):
            x = -L / 2 + 0.15 + step * (k + 0.5)
            ang = math.atan2(h_in, step) * (1 if k % 2 else -1)
            g.box((x, 0, face), (math.hypot(step, h_in), 0.09, 0.09), "steel", Matrix.Rotation(ang, 3, Z), chamfer=0.02)
            g.box((x + step / 2, 0, face), (0.1, h_in, 0.11), "gun", chamfer=0.02)
            g.cyl((x + step / 2, 0, face - s * 0.02), (x + step / 2, 0, face + s * 0.09), 0.09, "gun", n=10)
    else:  # service bay: conduits + window strip
        g.box((0, 0, face - s * 0.12), (L - 0.3, h_in, 0.05), "composite")
        for k in range(rng.randint(3, 5)):
            y = -h_in / 2 + 0.06 + k * 0.11
            g.cyl((-L / 2 + 0.1, y, face - s * 0.03), (L / 2 - 0.1, y, face - s * 0.03), rng.uniform(0.022, 0.045),
                  rng.choice(("copper", "steel", "gun")), n=8)
        warm = rng.random() < 0.5
        for k in range(int((L - 0.5) / 0.16)):
            if rng.random() < 0.72:
                g.box((-L / 2 + 0.3 + k * 0.16, h_in * 0.3, face), (0.085, 0.075, 0.03), "win_warm" if warm else "win_cool")
        for k in range(3):
            g.box((-L / 3 + k * L / 3, 0, face), (0.09, h_in + 0.05, 0.12), "gun", chamfer=0.022)


def truss_module(L, W, H, seed, mount=False):
    rng = random.Random(seed)
    g = Mesh(seed)
    c = min(0.24, H * 0.18)
    for y in (-1, 1):
        for a in (-1, 1):
            for k in range(3):  # longerons, segmented so bending stays smooth
                g.box((-L / 2 + L / 3 * (k + 0.5), y * (H / 2 - c / 2), a * (W / 2 - c / 2)), (L / 3, c, c), "gun", chamfer=0.035)
    for k in range(3):
        g.box((-L / 2 + L / 3 * (k + 0.5), 0, 0), (L / 3, H * 0.48, W * 0.56), "composite")
    x = -L / 2 + 0.1  # end bulkhead
    for y in (-1, 1):
        g.box((x, y * (H / 2 - 0.08), 0), (0.2, 0.2, W + 0.08), "steel", chamfer=0.04)
        for k in range(6):
            g.cyl((x, y * H / 2, -W / 2 + 0.15 + k * (W - 0.3) / 5), (x, y * (H / 2 + 0.06), -W / 2 + 0.15 + k * (W - 0.3) / 5), 0.035, "gun", n=6)
    for a in (-1, 1):
        g.box((x, 0, a * (W / 2 - 0.04)), (0.2, H + 0.06, 0.16), "steel", chamfer=0.04)
    styles = ("panels", "panels", "lattice", "bay")
    for s in (-1, 1):
        _side(g, rng, L, H, W, s, "panels" if mount else rng.choice(styles))
    top = H / 2 - 0.08
    # deck plates; a>0 carries the tram rail, a<0 is equipment space
    x = -L / 2 + 0.2
    while x < L / 2 - 0.2:
        w = min(rng.uniform(0.4, 1.1), L / 2 - 0.1 - x)
        g.box((x + w / 2, top, -W * 0.20), (w - 0.04, 0.09, W * 0.52), rng.choice(("gun", "gun", "steel", "bronze")), chamfer=0.022)
        x += w
    if not mount:
        _greebles(g, rng, L, top + 0.045, -W * 0.45, W * 0.04, 17, ("gun", "gun", "steel", "bronze", "composite", "ceramic"))
    else:
        g.box((0, top + 0.06, -W * 0.20), (min(L - 0.5, 2.3), 0.05, W * 0.46), "composite", chamfer=0.015)
    for a in (0.22, 0.38):
        for k in range(3):
            g.box((-L / 2 + L / 3 * (k + 0.5), top + 0.06, W * a), (L / 3, 0.07, 0.06), "steel")
    for k in range(int(L / 0.3)):
        g.box((-L / 2 + 0.15 + k * 0.3, top + 0.015, W * 0.30), (0.09, 0.04, W * 0.24), "composite")
    # star-facing heat shield: ceramic tiles with real gaps
    nx, na = int(L / 0.52), 3
    for i in range(nx):
        for j in range(na):
            mat = "copper" if rng.random() < 0.07 else "ceramic"
            g.box((-L / 2 + (i + 0.5) * L / nx, -H / 2 + 0.03 - rng.uniform(0, 0.025), -W * 0.36 + j * W * 0.36),
                  (L / nx - 0.045, 0.07, W * 0.34), mat, chamfer=0.014)
    # structural ribs and service conduits break up the shield from inside
    for x in (-L * 0.25, L * 0.17):
        g.box((x, -H / 2 - 0.045, 0), (0.13, 0.09, W * 1.04), "gun", chamfer=0.025)
        for z in (-W * 0.5, W * 0.5):
            g.box((x, -H / 2 - 0.09, z), (0.2, 0.08, 0.13), "steel", chamfer=0.02)
    for z, mat in ((-W * 0.18, "composite"), (W * 0.19, "steel")):
        for k in range(3):
            g.box((-L / 2 + L / 3 * (k + 0.5), -H / 2 - 0.035, z), (L / 3, 0.055, 0.07), mat)
    if rng.random() < 0.3 and not mount:
        x = rng.uniform(-L * 0.3, L * 0.3)
        h = rng.uniform(0.5, 1.5)
        g.cyl((x, top, -W * 0.35), (x, top + h, -W * 0.35), 0.035, "steel", n=6, r1=0.012)
        g.box((x, top + h, -W * 0.35), (0.05, 0.05, 0.05), "win_warm")
    return g


def lit_module(L, W, H, seed, accent="bronze"):
    """The thin, warmly lit rings seen behind the hubs in the references."""
    rng = random.Random(seed)
    g = Mesh(seed)
    for y in (-1, 1):
        for a in (-1, 1):
            for k in range(2):
                g.box((-L / 4 + L / 2 * k, y * (H / 2 - 0.06), a * (W / 2 - 0.06)), (L / 2, 0.13, 0.13), accent, chamfer=0.025)
    n = int(L / 0.55)
    for i in range(n):
        x = -L / 2 + (i + 0.5) * L / n
        g.box((x, 0, 0), (L / n * 0.82, H * 0.62, W * 0.66), rng.choice((accent, "gun", "steel", accent)), chamfer=0.04)
        g.box((x - L / n / 2, 0, 0), (0.07, H, W), "gun", chamfer=0.015)
        for a in (-1, 1):
            if rng.random() < 0.75:
                g.box((x, 0, a * W * 0.345), (L / n * 0.5, H * 0.3, 0.02), "lamp")
        if rng.random() < 0.45:
            g.box((x, H * 0.36, rng.uniform(-0.2, 0.2) * W), (rng.uniform(0.15, 0.3), 0.11, 0.22), accent, chamfer=0.02)
        if rng.random() < 0.35:
            g.box((x, -H * 0.33, 0), (0.18, 0.04, W * 0.3), "lamp")
    for s in (-1, 1):
        for k in range(2):
            g.cyl((-L / 4 - L / 4 + L / 2 * k, s * H * 0.36, s * W * 0.38), (L / 2 * k, s * H * 0.36, s * W * 0.38), 0.035, "copper", n=6)
    return g


def rotor_module(L, W, H, seed):
    """Magnetic containment rotor: coil packs on a steel spine."""
    rng = random.Random(seed)
    g = Mesh(seed)
    for k in range(3):
        g.box((-L / 2 + L / 3 * (k + 0.5), 0, 0), (L / 3, H * 0.4, W * 0.5), "steel", chamfer=0.04)
    n = int(L / 0.75)
    for i in range(n):
        x = -L / 2 + (i + 0.5) * L / n
        for j in range(5):
            g.box((x - 0.18 + j * 0.09, 0, 0), (0.055, H, W), "copper", chamfer=0.012)
        g.box((x, H / 2 + 0.03, 0), (0.46, 0.08, W * 0.5), "gun", chamfer=0.02)
        g.box((x, H / 2 + 0.08, 0), (0.16, 0.02, 0.16), "win_cool")
        g.box((x + L / n / 2, 0, 0), (0.14, H * 0.8, W * 0.8), "gun", chamfer=0.03)
    return g


def make_ring(ctx, name, radius, matrix, module_len, factory, mount_at=(), spin_parent=None):
    """Instance `factory(L, seed, mount)` around a ring. Returns (root, L, step)."""
    n = max(12, round(math.tau * radius / module_len))
    step = math.tau / n
    L = radius * step
    root = ctx.empty(name, matrix=matrix)
    holder = ctx.empty(name + "_spin", parent=root) if spin_parent else root
    cache = {}
    rng = random.Random(f"{ctx.seed}-{name}")
    mounted = {round(math.radians(d) / step) % n for d in mount_at}
    prev = -1
    for k in range(n):
        if k in mounted:
            key = ("mount", rng.randrange(2))
        else:
            v = rng.randrange(7)
            v = (v + 1) % 7 if v == prev else v
            prev = v
            key = ("v", v)
        if key not in cache:
            g = factory(L, hash_seed(ctx.seed, name, key), key[0] == "mount")
            g.bend(radius)
            cache[key] = g.build(f"{name}_{key[0]}{key[1]}", ctx.m)
        ctx.obj(f"{name}_{k:03d}", cache[key], parent=holder, rot=(0, 0, k * step))
    return root, holder, step


def hash_seed(seed, name, key):
    """Stable across processes (Python's hash() is salted)."""
    text = f"{seed}|{name}|{key}".encode()
    value = 2166136261
    for b in text:
        value = ((value ^ b) * 16777619) & 0xFFFFFFFF
    return value
