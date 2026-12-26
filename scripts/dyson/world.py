"""Shared build context: collection, materials, object helpers and the registry
of mechanical elements (what validate.py counts)."""
import math
import bpy
from mathutils import Vector, Matrix


class Ctx:
    def __init__(self, materials, palette, render_cfg):
        self.m = materials
        self.palette = palette
        self.cfg = render_cfg
        self.seed = render_cfg["seed"]
        self.col = bpy.context.scene.collection
        self.mech_count = 0

    def empty(self, name, matrix=None, parent=None, loc=None):
        o = bpy.data.objects.new(name, None)
        o.empty_display_size = 0.3
        self.col.objects.link(o)
        o.parent = parent
        if matrix is not None:
            o.location = matrix.to_translation()
            o.rotation_euler = matrix.to_euler()
        if loc is not None:
            o.location = loc
        return o

    def obj(self, name, mesh, parent=None, loc=None, rot=None, matrix=None):
        o = bpy.data.objects.new(name, mesh)
        self.col.objects.link(o)
        o.parent = parent
        if matrix is not None:
            o.location = matrix.to_translation()
            o.rotation_euler = matrix.to_euler()
        if loc is not None:
            o.location = loc
        if rot is not None:
            o.rotation_euler = rot
        return o

    def mech(self, obj, kind):
        """Tag `obj` (with its untagged descendants) as one mechanical element."""
        self.mech_count += 1
        obj["mech_id"] = self.mech_count
        obj["mech_kind"] = kind
        return obj


def polar(radius, deg, z=0.0):
    a = math.radians(deg)
    return Vector((radius * math.cos(a), radius * math.sin(a), z))


def radial(deg):
    return polar(1.0, deg)


def tangent(deg):
    a = math.radians(deg)
    return Vector((-math.sin(a), math.cos(a), 0.0))


def hub_frame(deg, radius):
    """x = tangent, y = up, z = radially outward; origin on the hub face."""
    from .geo import basis
    return basis(tangent(deg), (0, 0, 1), radial(deg), radial(deg) * radius)
