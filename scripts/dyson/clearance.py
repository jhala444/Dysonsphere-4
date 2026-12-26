"""Nearest-surface queries against the megastructure (ship and camera paths)."""
import numpy as np
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree


class Clearance:
    def __init__(self):
        trees, self.items = {}, []
        centres, radii = [], []
        for o in bpy.context.scene.objects:
            if o.type != "MESH" or o.get("fx") or o.get("ship") or o.name == "star":
                continue
            me = o.data
            if me.name not in trees:
                co = np.empty(len(me.vertices) * 3, dtype=np.float32)
                me.vertices.foreach_get("co", co)
                co = co.reshape(-1, 3)
                c = (co.min(0) + co.max(0)) / 2
                trees[me.name] = (BVHTree.FromPolygons([v.co.copy() for v in me.vertices], [list(p.vertices) for p in me.polygons]),
                                  Vector(c.tolist()), float(np.linalg.norm(co - c, axis=1).max()))
            tree, c, r = trees[me.name]
            m = o.matrix_world.copy()
            centres.append(m @ c)
            radii.append(r * max(m.to_scale()))
            self.items.append((tree, m, m.inverted()))
        self.centres = np.array(centres)
        self.radii = np.array(radii)

    def distance(self, p, limit):
        best = limit
        d = np.linalg.norm(self.centres - np.array(p), axis=1) - self.radii
        for i in np.nonzero(d < limit)[0]:
            tree, m, inv = self.items[i]
            co = tree.find_nearest(inv @ Vector(p))[0]
            if co is not None:
                best = min(best, (m @ co - Vector(p)).length)
        return best

    def path_clear(self, samples, margin):
        return all(p.length > 17.0 and self.distance(p, margin) >= margin for p in samples)
