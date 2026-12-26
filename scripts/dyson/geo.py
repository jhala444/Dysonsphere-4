"""Small mesh kit: chamfered boxes, cylinders, gear profiles, ring bending.
Faces carry two attributes used by the materials:
  wear  1 on chamfer strips (bright, polished edges)
  rnd   random value per primitive (tint / window brightness variation)
"""
import math
import random
import bpy
from mathutils import Vector, Matrix
from .gears import outline

TAU = math.tau


class Mesh:
    def __init__(self, seed=0):
        self.v, self.f, self.mat, self.wear, self.rnd = [], [], [], [], []
        self.rng = random.Random(seed)

    def add(self, verts, faces, mat, wear=None, rnd=None):
        base = len(self.v)
        self.v.extend(Vector(p) for p in verts)
        value = self.rng.random() if rnd is None else rnd
        for i, face in enumerate(faces):
            self.f.append([base + k for k in face])
            self.mat.append(mat)
            self.wear.append(0.0 if wear is None else wear[i])
            self.rnd.append(value)

    # -- primitives ---------------------------------------------------------
    def box(self, center, size, mat, rot=None, chamfer=0.0, rnd=None, cuts=1):
        """Box; `cuts` slices it along X so it can be bent around a ring."""
        if cuts > 1:
            step = size[0] / cuts
            for i in range(cuts):
                x = -size[0] / 2 + step * (i + 0.5)
                off = Vector((x, 0, 0))
                if rot is not None:
                    off = rot @ off
                self.box(Vector(center) + off, (step, size[1], size[2]), mat, rot, 0.0, rnd)
            return
        hx, hy, hz = (s / 2 for s in size)
        c = min(chamfer, hx * 0.45, hy * 0.45, hz * 0.45)
        h = (hx, hy, hz)
        verts, index = [], {}
        signs = [(sx, sy, sz) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
        if c <= 0:
            for s in signs:
                index[s] = len(verts)
                verts.append(Vector((s[0] * hx, s[1] * hy, s[2] * hz)))
            faces = []
            for axis in range(3):
                for side in (-1, 1):
                    u, w = [a for a in range(3) if a != axis]
                    quad = []
                    for du, dw in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                        s = [0, 0, 0]
                        s[axis], s[u], s[w] = side, du, dw
                        quad.append(index[tuple(s)])
                    faces.append(quad)
            wear = [0.0] * len(faces)
        else:
            for s in signs:
                for axis in range(3):
                    p = [s[k] * (h[k] if k == axis else h[k] - c) for k in range(3)]
                    index[(s, axis)] = len(verts)
                    verts.append(Vector(p))
            faces, wear = [], []
            for axis in range(3):
                u, w = [a for a in range(3) if a != axis]
                for side in (-1, 1):
                    quad = []
                    for du, dw in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                        s = [0, 0, 0]
                        s[axis], s[u], s[w] = side, du, dw
                        quad.append(index[(tuple(s), axis)])
                    faces.append(quad)
                    wear.append(0.0)
            for axis in range(3):  # edges parallel to `axis`
                u, w = [a for a in range(3) if a != axis]
                for su in (-1, 1):
                    for sw in (-1, 1):
                        a, b = [0, 0, 0], [0, 0, 0]
                        a[axis], a[u], a[w] = -1, su, sw
                        b[axis], b[u], b[w] = 1, su, sw
                        a, b = tuple(a), tuple(b)
                        faces.append([index[(a, u)], index[(b, u)], index[(b, w)], index[(a, w)]])
                        wear.append(1.0)
            for s in signs:
                faces.append([index[(s, 0)], index[(s, 1)], index[(s, 2)]])
                wear.append(1.0)
        # convex solid: orient every face outward
        for face in faces:
            p = [verts[k] for k in face]
            n = (p[1] - p[0]).cross(p[2] - p[0])
            if n.dot(sum(p, Vector()) / len(p)) < 0:
                face.reverse()
        m = rot if rot is not None else Matrix.Identity(3)
        c0 = Vector(center)
        self.add([m @ v + c0 for v in verts], faces, mat, wear, rnd)

    def cyl(self, p0, p1, r0, mat, n=10, r1=None, caps=True, rnd=None):
        p0, p1 = Vector(p0), Vector(p1)
        r1 = r0 if r1 is None else r1
        axis = (p1 - p0).normalized()
        u = axis.orthogonal().normalized()
        w = axis.cross(u)
        ring = [u * math.cos(TAU * i / n) + w * math.sin(TAU * i / n) for i in range(n)]
        verts = [p0 + d * r0 for d in ring] + [p1 + d * r1 for d in ring]
        faces = [[i, (i + 1) % n, (i + 1) % n + n, i + n] for i in range(n)]
        if caps:
            faces.append(list(range(n - 1, -1, -1)))
            faces.append(list(range(n, 2 * n)))
        self.add(verts, faces, mat, None, rnd)

    def tube(self, points, radius, mat, n=6):
        for a, b in zip(points, points[1:]):
            self.cyl(a, b, radius, mat, n=n, caps=False)

    def annulus(self, r_in, r_out, z0, z1, mat, n=48, rnd=None):
        """Solid ring around Z with chamfer on the outer edges."""
        c = min((r_out - r_in), (z1 - z0)) * 0.18
        prof = [(r_in + c, z0), (r_out - c, z0), (r_out, z0 + c), (r_out, z1 - c),
                (r_out - c, z1), (r_in + c, z1), (r_in, z1 - c), (r_in, z0 + c)]
        wear_k = [0, 1, 0, 1, 0, 1, 0, 1]
        m = len(prof)
        verts, faces, wear = [], [], []
        for i in range(n):
            ct, st = math.cos(TAU * i / n), math.sin(TAU * i / n)
            verts += [Vector((r * ct, r * st, z)) for r, z in prof]
        for i in range(n):
            j = (i + 1) % n
            for k in range(m):
                l = (k + 1) % m
                faces.append([i * m + k, j * m + k, j * m + l, i * m + l])
                wear.append(float(wear_k[k]))
        self.add(verts, faces, mat, wear, rnd)

    def gear(self, teeth, module, thick, r_rim, mat, z=0.0):
        """Toothed rim (spokes/hub are added by the caller). Tooth 0 is centred
        on +X, which the meshing phase math relies on."""
        outer = outline(teeth, module)
        n = len(outer)
        bev = module * 0.22
        verts = []
        for zz, shrink in ((-thick / 2, bev), (-thick / 2 + bev, 0), (thick / 2 - bev, 0), (thick / 2, bev)):
            verts += [Vector(((r - shrink) * math.cos(a), (r - shrink) * math.sin(a), zz + z)) for a, r in outer]
        for zz in (-thick / 2, thick / 2):
            verts += [Vector((r_rim * math.cos(a), r_rim * math.sin(a), zz + z)) for a, _ in outer]
        faces, wear = [], []
        o = lambda lvl, i: lvl * n + i % n
        for i in range(n):
            for lvl, w in ((0, 1.0), (1, 0.0), (2, 1.0)):
                faces.append([o(lvl, i), o(lvl, i + 1), o(lvl + 1, i + 1), o(lvl + 1, i)])
                wear.append(w)
            faces.append([o(3, i), o(3, i + 1), o(5, i + 1), o(5, i)]); wear.append(0.0)
            faces.append([o(4, i), o(4, i + 1), o(0, i + 1), o(0, i)]); wear.append(0.0)
            faces.append([o(5, i), o(5, i + 1), o(4, i + 1), o(4, i)]); wear.append(0.0)
        self.add(verts, faces, mat, wear)

    # -- finish -------------------------------------------------------------
    def bend(self, radius):
        """Map local (s along arc, r radial, a axial) onto a ring around Z."""
        for i, p in enumerate(self.v):
            t = p.x / radius
            rr = radius + p.y
            self.v[i] = Vector((rr * math.cos(t), rr * math.sin(t), -p.z))

    def build(self, name, materials):
        me = bpy.data.meshes.new(name)
        me.from_pydata(self.v, [], self.f)
        used = sorted(set(self.mat))
        for m in used:
            me.materials.append(materials[m])
        slot = {m: i for i, m in enumerate(used)}
        me.polygons.foreach_set("material_index", [slot[m] for m in self.mat])
        for attr, data in (("wear", self.wear), ("rnd", self.rnd)):
            a = me.attributes.new(attr, "FLOAT", "FACE")
            a.data.foreach_set("value", data)
        me.update()
        return me


def basis(x, y, z, loc=(0, 0, 0)):
    """4x4 matrix from three axis vectors (columns) and a location."""
    m = Matrix((Vector(x), Vector(y), Vector(z))).transposed().to_4x4()
    m.translation = Vector(loc)
    return m
