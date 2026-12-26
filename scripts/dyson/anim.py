"""Keyframe helpers. All motion is defined in units per second and keyed over
the whole timeline plus dissolve handles, so it is identical on every worker."""
import math
import bpy
from .timeline import config

FIRST, LAST = -23, 745


def fcurves(idblock):
    ad = idblock.animation_data
    if not ad or not ad.action:
        return []
    out = []
    for layer in ad.action.layers:
        for strip in layer.strips:
            for bag in strip.channelbags:
                out.extend(bag.fcurves)
    return out


def _linear(obj):
    for fc in fcurves(obj):
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"


def _fps():
    return config()[0]["fps"]


def spin(obj, deg_per_s, axis=2, phase=0.0):
    """Constant-rate rotation; `phase` (radians) is the angle at frame 1."""
    rate = math.radians(deg_per_s) / _fps()
    base = list(obj.rotation_euler)
    for f in (FIRST, LAST):
        base[axis] = phase + rate * (f - 1)
        obj.rotation_euler = base
        obj.keyframe_insert("rotation_euler", index=axis, frame=f)
    _linear(obj)


def move(obj, p0, p1):
    for f, p in ((FIRST, p0), (LAST, p1)):
        obj.location = p
        obj.keyframe_insert("location", frame=f)
    _linear(obj)


def sampled(obj, path, index, func, step=4):
    """Key `obj.path[index] = func(seconds)` every `step` frames."""
    fps = _fps()
    frames = list(range(FIRST, LAST + 1, step))
    for f in frames:
        value = func((f - 1) / fps)
        getattr(obj, path)[index] = value
        obj.keyframe_insert(path, index=index, frame=f)
    _linear(obj)
