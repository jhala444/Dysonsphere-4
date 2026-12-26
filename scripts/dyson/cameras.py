"""Eleven cameras, one slow move each, defined as data in config/shots.json."""
import math
import bpy
from mathutils import Matrix, Vector
from .world import hub_frame
from .hubs import HUB_R

SENSOR = 36.0


def frame_matrix(name):
    if name.startswith("hub:"):
        return hub_frame(float(name.split(":")[1]), HUB_R)
    if name != "world":
        raise ValueError(f"unknown camera frame {name!r}")
    return Matrix.Identity(4)


def _point(spec, matrix, mode):
    if mode == "orbit":
        az, el, dist = math.radians(spec[0]), math.radians(spec[1]), spec[2]
        return Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el))) * dist
    return matrix @ Vector(spec)


def path(shot, frame):
    """Camera (position, target, lens) at a global frame; linear through the
    dissolve handles, with an optional ease-out on the final shot."""
    c = shot["camera"]
    u = (frame - shot["start"]) / max(1, shot["end"] - shot["start"])
    if c.get("ease") == "out" and u > 0:
        u = 0.45 * u + 0.55 * (1 - (1 - min(u, 1.0)) ** 2)
    lerp = lambda a, b: [x + (y - x) * u for x, y in zip(a, b)]
    m = frame_matrix(c.get("frame", "world"))
    mode = c.get("mode", "line")
    pos = _point(lerp(c["p0"], c["p1"]), m, mode)
    target = m @ Vector(lerp(c["t0"], c["t1"]))
    lens = c["lens"][0] + (c["lens"][1] - c["lens"][0]) * u
    return pos, target, lens


def pose(shot, frame):
    pos, target, lens = path(shot, frame)
    rot = (target - pos).to_track_quat("-Z", "Y")
    return pos, rot, lens


def cam_info(shot, aspect):
    def at(frame):
        pos, rot, lens = pose(shot, frame)
        th = SENSOR / 2 / lens
        return pos, rot.to_matrix(), th, th / aspect
    return at


def build(ctx, shot, collection):
    cam = bpy.data.cameras.new(f"CAM_{shot['id']}")
    cam.sensor_width = SENSOR
    cam.clip_end = 5000
    o = bpy.data.objects.new(f"CAM_{shot['id']}", cam)
    ctx.col.objects.link(o)
    sun = bpy.data.lights.new(f"FILL_{shot['id']}", "SUN")
    sun.color, sun.energy, sun.angle = (0.62, 0.68, 0.84), 3.6, math.radians(12)
    fill = bpy.data.objects.new(sun.name, sun)
    collection.objects.link(fill)
    prev = None
    for f in range(shot["render_start"] - 1, shot["render_end"] + 2):
        pos, rot, lens = pose(shot, f)
        o.location = pos
        e = rot.to_euler("XYZ", prev) if prev else rot.to_euler("XYZ")
        prev = e.copy()
        o.rotation_euler = e
        cam.lens = lens
        o.keyframe_insert("location", frame=f)
        o.keyframe_insert("rotation_euler", frame=f)
        cam.keyframe_insert("lens", frame=f)
    # soft cool fill from above-left of the camera, same strength in every shot
    mid = (shot["start"] + shot["end"]) // 2
    _, rot, _ = pose(shot, mid)
    offset = Matrix.Rotation(math.radians(-38), 3, "Y") @ Matrix.Rotation(math.radians(-32), 3, "X")
    fill.rotation_euler = (rot.to_matrix() @ offset).to_euler()
    if shot.get("dof"):
        cam.dof.use_dof = True
        cam.dof.aperture_fstop = shot["dof"]
        pos, target, _ = path(shot, mid)
        cam.dof.focus_distance = (target - pos).length
    return o
