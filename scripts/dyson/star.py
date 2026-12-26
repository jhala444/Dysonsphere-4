"""The star: animated granulation/active regions, an analytic corona (radial
falloff computed from each ray's closest approach) and plasma prominences."""
import math
import random
import bpy
from mathutils import Matrix, Vector
from .geo import Mesh
from .materials import Tree
from . import anim

R = 10.0
CORONA_R = 16.0


def _animate_socket(tree, socket, per_second, fps):
    for f in (anim.FIRST, anim.LAST):
        socket.default_value = per_second * (f - 1) / fps
        socket.keyframe_insert("default_value", frame=f)
    for fc in anim.fcurves(tree.nt):
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"


def _noise4(t, vec, scale, detail, rough, rate, fps):
    n = t.node("ShaderNodeTexNoise", noise_dimensions="4D")
    t.link(vec, n.inputs["Vector"])
    n.inputs["Scale"].default_value = scale
    n.inputs["Detail"].default_value = detail
    n.inputs["Roughness"].default_value = rough
    _animate_socket(t, n.inputs["W"], rate, fps)
    return n.outputs["Fac"]


def _sharpen(rgb, k=1.25):
    """AgX desaturates bright light, so push the sampled colours slightly."""
    peak = max(rgb)
    return tuple((v / peak) ** k * peak for v in rgb)


def surface_material(palette, fps):
    t = Tree("M_star_surface")
    co = t.vmath("SCALE", t.node("ShaderNodeTexCoord").outputs["Object"], scale=1.0 / R)
    wn = t.node("ShaderNodeTexNoise")
    t.link(co, wn.inputs["Vector"])
    wn.inputs["Scale"].default_value = 2.6
    wn.inputs["Detail"].default_value = 5.0
    warp = t.vmath("ADD", co, t.vmath("SCALE", t.vmath("SUBTRACT", wn.outputs["Color"], (0.5, 0.5, 0.5)), scale=0.34))
    active = t.maprange(_noise4(t, warp, 2.3, 8.0, 0.62, 0.035, fps), 0.36, 0.66, 0.0, 1.0)
    cells = t.maprange(t.voronoi(warp, 24.0), 0.15, 0.7, 1.0, 0.0)
    ridge = _noise4(t, warp, 5.4, 6.0, 0.62, 0.06, fps)
    ridge = t.math("POWER", t.maprange(t.math("ABSOLUTE", t.math("SUBTRACT", ridge, 0.5)), 0.0, 0.11, 1.0, 0.0), 2.0)
    spots = t.maprange(t.noise(warp, 3.3, 5.0, 0.6), 0.62, 0.70, 0.0, 1.0)
    flare = t.math("MULTIPLY", t.maprange(_noise4(t, warp, 7.5, 5.0, 0.6, 0.09, fps), 0.60, 0.74, 0.0, 1.0),
                   t.maprange(active, 0.45, 0.85, 0.0, 1.0))
    temp = t.math("ADD", t.math("MULTIPLY", active, 0.46), t.math("MULTIPLY", cells, 0.26))
    temp = t.math("ADD", temp, t.math("MULTIPLY", ridge, 0.26))
    temp = t.math("ADD", temp, t.math("MULTIPLY", flare, 0.55))
    temp = t.math("SUBTRACT", temp, t.math("MULTIPLY", spots, 0.38), clamp=True)
    ramp = t.node("ShaderNodeValToRGB")
    t.link(temp, ramp.inputs["Fac"])
    stops = [_sharpen(c, 1.75) for c in palette["star_stops"]]
    els = ramp.color_ramp.elements
    els[0].position, els[0].color = 0.04, (stops[0][0] * 0.8, stops[0][1] * 0.6, stops[0][2] * 0.5, 1)
    els[1].position, els[1].color = 0.34, (*stops[1], 1)
    for pos, c in ((0.60, stops[2]), (0.92, stops[3])):
        e = els.new(pos)
        e.color = (*c, 1)
    lw = t.node("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.5
    facing = lw.outputs["Facing"]
    col = t.mix(t.math("MULTIPLY", t.math("POWER", facing, 3.0), 0.75), ramp.outputs["Color"], (0.9, 0.17, 0.008, 1.0))
    strength = t.math("ADD", 0.82, t.math("MULTIPLY", t.math("POWER", temp, 2.3), 5.8))
    strength = t.math("ADD", strength, t.math("MULTIPLY", flare, 5.5))
    strength = t.math("MULTIPLY", strength, t.maprange(facing, 0.0, 1.0, 1.08, 0.72))
    strength = t.math("ADD", strength, t.math("MULTIPLY", t.math("POWER", facing, 7.0), 1.5))  # chromosphere rim
    em = t.node("ShaderNodeEmission")
    t.link(col, em.inputs["Color"])
    t.link(strength, em.inputs["Strength"])
    t.link(em.outputs[0], t.out.inputs["Surface"])
    return t.mat


def corona_material(fps):
    t = Tree("M_star_corona")
    geo = t.node("ShaderNodeNewGeometry")
    pos, inc = geo.outputs["Position"], geo.outputs["Incoming"]
    closest = t.vmath("SUBTRACT", pos, t.vmath("SCALE", inc, scale=t.vmath("DOT_PRODUCT", pos, inc)))
    b = t.vmath("LENGTH", closest)
    d = t.vmath("NORMALIZE", closest)
    x = t.maprange(b, R, CORONA_R, 0.0, 1.0)
    glow = t.math("MULTIPLY", t.math("POWER", 2.718, t.math("MULTIPLY", x, -5.2)), t.maprange(x, 0.6, 1.0, 1.0, 0.0))
    stretched = t.vmath("ADD", t.vmath("SCALE", d, scale=4.0), t.vmath("SCALE", d, scale=t.math("MULTIPLY", x, 0.9)))
    streak = t.math("POWER", t.maprange(_noise4(t, stretched, 1.3, 5.0, 0.62, 0.11, fps), 0.38, 0.72, 0.0, 1.0), 2.0)
    outer = t.math("MULTIPLY", glow, t.math("ADD", 0.30, t.math("MULTIPLY", streak, 2.1)))
    disc = t.math("MULTIPLY", t.math("POWER", t.math("MINIMUM", t.math("DIVIDE", b, R), 1.0), 18.0), 0.30)
    strength = t.math("ADD", t.math("MULTIPLY", outer, t.math("GREATER_THAN", b, R)),
                      t.math("MULTIPLY", disc, t.math("LESS_THAN", b, R)))
    strength = t.math("MULTIPLY", t.math("MULTIPLY", strength, 1.7), t.math("SUBTRACT", 1.0, geo.outputs["Backfacing"]))
    em = t.node("ShaderNodeEmission")
    t.link(t.mix(x, (1.0, 0.43, 0.07, 1.0), (0.55, 0.09, 0.008, 1.0)), em.inputs["Color"])
    t.link(strength, em.inputs["Strength"])
    add = t.node("ShaderNodeAddShader")
    t.link(t.node("ShaderNodeBsdfTransparent").outputs[0], add.inputs[0])
    t.link(em.outputs[0], add.inputs[1])
    t.link(add.outputs[0], t.out.inputs["Surface"])
    t.mat.cycles.emission_sampling = "NONE"
    return t.mat


def prominence_material(fps):
    t = Tree("M_prominence")
    co = t.node("ShaderNodeTexCoord").outputs["Object"]
    n = t.maprange(_noise4(t, co, 1.1, 5.0, 0.65, 0.22, fps), 0.40, 0.68, 0.0, 1.0)
    em = t.node("ShaderNodeEmission")
    t.link(t.mix(n, (0.8, 0.12, 0.006, 1.0), (1.0, 0.55, 0.12, 1.0)), em.inputs["Color"])
    # over the disc the loops would veil the surface, so fade them there
    geo = t.node("ShaderNodeNewGeometry")
    pos, inc = geo.outputs["Position"], geo.outputs["Incoming"]
    b = t.vmath("LENGTH", t.vmath("SUBTRACT", pos, t.vmath("SCALE", inc, scale=t.vmath("DOT_PRODUCT", pos, inc))))
    limb = t.maprange(b, R * 0.9, R * 1.02, 0.12, 1.0)
    t.link(t.math("MULTIPLY", t.math("MULTIPLY", t.math("POWER", n, 1.6), 4.0), limb), em.inputs["Strength"])
    add = t.node("ShaderNodeAddShader")
    t.link(t.node("ShaderNodeBsdfTransparent").outputs[0], add.inputs[0])
    t.link(em.outputs[0], add.inputs[1])
    t.link(add.outputs[0], t.out.inputs["Surface"])
    t.mat.cycles.emission_sampling = "NONE"
    return t.mat


def _fx(obj, glossy=False):
    """Glow geometry is seen by the camera but never lights or shadows."""
    obj.visible_diffuse = False
    obj.visible_shadow = False
    obj.visible_glossy = glossy
    obj["fx"] = True


def build(ctx):
    fps = ctx.cfg["fps"]
    mats = {"star": surface_material(ctx.palette, fps), "corona": corona_material(fps), "prom": prominence_material(fps)}

    def sphere(name, radius, mat, segs, rings_):
        verts, faces = [], []
        for j in range(rings_ + 1):
            th = math.pi * j / rings_
            for i in range(segs):
                ph = math.tau * i / segs
                verts.append((radius * math.sin(th) * math.cos(ph), radius * math.sin(th) * math.sin(ph), radius * math.cos(th)))
        for j in range(rings_):
            for i in range(segs):
                a, b = j * segs + i, j * segs + (i + 1) % segs
                faces.append((a, a + segs, b + segs, b))
        me = bpy.data.meshes.new(name)
        me.from_pydata(verts, [], faces)
        me.validate()
        me.materials.append(mat)
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
        return ctx.obj(name, me)

    star = sphere("star", R, mats["star"], 192, 96)
    star.visible_diffuse = False  # the sphere light at the core does the lighting
    star.visible_shadow = False
    anim.spin(star, 0.55)
    _fx(sphere("corona", CORONA_R, mats["corona"], 96, 48))

    rng = random.Random(ctx.seed + 3)
    for k in range(46):
        # golden-spiral placement so every view has loops breaking the limb
        z = 1 - 2 * (k + 0.5) / 46
        ang = k * 2.399963
        n = Vector((math.sqrt(1 - z * z) * math.cos(ang), math.sqrt(1 - z * z) * math.sin(ang), z))
        side = n.orthogonal().normalized()
        side.rotate(Matrix.Rotation(rng.uniform(0, math.tau), 3, n))
        span = rng.uniform(0.09, 0.26)
        big = rng.random() < 0.16
        height = rng.uniform(2.2, 4.0) if big else rng.uniform(0.5, 1.6)
        g = Mesh(ctx.seed + k)
        for strand in range(9 if big else 5):
            jitter = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1))) * 0.045
            h = height * rng.uniform(0.65, 1.1)
            pts = []
            for i in range(25):
                u = i / 24
                d = (n + side * span * (u - 0.5) * 2 + jitter * math.sin(math.pi * u)).normalized()
                wob = 0.12 * math.sin(u * 17 + strand)
                pts.append(d * (R - 0.08 + math.sin(math.pi * u) * (h + wob)))
            g.tube(pts, rng.uniform(0.018, 0.075), "prom", n=5)
        o = ctx.obj(f"prominence_{k:02d}", g.build(f"prom_{k}", mats), parent=star)
        _fx(o)
        for axis in range(3):
            anim.sampled(o, "scale", axis, lambda t, k=k: 1.0 + 0.018 * math.sin(t * 0.8 + k), 12)
    return star
