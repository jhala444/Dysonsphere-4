"""World (stars + nebula), key light, compositor glow and render settings."""
import math
import bpy
from mathutils import Vector
from .materials import Tree


def world(palette, seed):
    w = bpy.data.worlds.new("W_deep_space")
    bpy.context.scene.world = w
    nt = w.node_tree
    nt.nodes.clear()
    t = Tree.__new__(Tree)
    t.nt, t.mat = nt, None
    d = t.node("ShaderNodeTexCoord").outputs["Generated"]

    def stars(scale, radius, power, gain):
        v = t.node("ShaderNodeTexVoronoi", feature="F1")
        t.link(d, v.inputs["Vector"])
        v.inputs["Scale"].default_value = scale
        core = t.maprange(v.outputs["Distance"], 0.0, radius, 1.0, 0.0)
        sep = t.node("ShaderNodeSeparateColor")
        t.link(v.outputs["Color"], sep.inputs[0])
        mag = t.math("MULTIPLY", t.math("POWER", sep.outputs[0], power), gain)
        tint = t.mix(sep.outputs[1], (0.65, 0.78, 1.0, 1.0), (1.0, 0.84, 0.66, 1.0))
        return t.vmath("SCALE", tint, scale=t.math("MULTIPLY", t.math("POWER", core, 1.5), mag))

    sky = palette["sky"]
    n = Vector((-0.36, -0.14, 0.92)).normalized()
    band = t.math("POWER", t.math("DIVIDE", t.vmath("DOT_PRODUCT", d, tuple(n)), 0.36), 2.0)
    band = t.math("POWER", 2.718, t.math("MULTIPLY", band, -1.0))
    off = t.vmath("ADD", d, (seed % 97 * 0.13, 1.7, 4.2))
    clouds = t.maprange(t.noise(off, 4.6, 10.0, 0.72), 0.46, 0.76, 0.0, 1.0)
    band = t.math("ADD", band, 0.14)
    dust = t.maprange(t.noise(t.vmath("ADD", off, (5.0, 2.0, 1.0)), 6.0, 7.0, 0.65), 0.48, 0.62, 1.0, 0.15)
    hue = t.maprange(t.noise(off, 1.6, 3.0), 0.4, 0.62, 0.0, 1.0)
    neb_col = t.mix(hue, (0.034, 0.046, 0.105, 1.0), (0.090, 0.055, 0.050, 1.0))
    neb = t.vmath("SCALE", neb_col, scale=t.math("MULTIPLY", t.math("MULTIPLY", band, clouds), dust))
    total = t.vmath("ADD", (sky[0] * 0.55, sky[1] * 0.55, sky[2] * 0.6), neb)
    total = t.vmath("ADD", total, stars(520.0, 0.11, 8.0, 5.0))
    total = t.vmath("ADD", total, stars(130.0, 0.06, 12.0, 14.0))
    total = t.vmath("ADD", total, t.vmath("SCALE", stars(900.0, 0.2, 4.0, 0.22), scale=t.math("ADD", 0.25, band)))
    cam_bg = t.node("ShaderNodeBackground")
    t.link(total, cam_bg.inputs["Color"])
    amb = t.node("ShaderNodeBackground")
    amb.inputs["Color"].default_value = (0.035, 0.042, 0.065, 1.0)
    lp = t.node("ShaderNodeLightPath")
    mix = t.node("ShaderNodeMixShader")
    t.link(lp.outputs["Is Camera Ray"], mix.inputs[0])
    t.link(amb.outputs[0], mix.inputs[1])
    t.link(cam_bg.outputs[0], mix.inputs[2])
    out = t.node("ShaderNodeOutputWorld")
    t.link(mix.outputs[0], out.inputs["Surface"])
    w.cycles.sampling_method = "NONE"


def lights(ctx):
    def add(name, kind, color, energy, **kw):
        d = bpy.data.lights.new(name, kind)
        d.color, d.energy = color, energy
        for k, v in kw.items():
            setattr(d, k, v)
        o = bpy.data.objects.new(name, d)
        ctx.col.objects.link(o)
        return o

    peak = ctx.palette["star_stops"][2]
    warm = tuple(min(1.0, c / max(peak)) for c in peak)
    # A sphere light as large as the star gives physically soft shadows with far
    # less noise than sampling the emissive mesh.
    key = add("KEY_star", "POINT", (1.0, max(0.45, warm[1]), max(0.18, warm[2])), 95000, shadow_soft_size=9.8)
    key.visible_glossy = False
    key.visible_camera = False
    rim = add("RIM_galaxy", "SUN", (0.95, 0.62, 0.36), 1.1, angle=math.radians(3))
    rim.rotation_euler = (math.radians(35), math.radians(52), math.radians(20))


def compositor():
    sc = bpy.context.scene
    ng = bpy.data.node_groups.new("COMP_film", "CompositorNodeTree")
    sc.compositing_node_group = ng
    ng.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    rl = ng.nodes.new("CompositorNodeRLayers")

    def glare(src, **inputs):
        n = ng.nodes.new("CompositorNodeGlare")
        for k, v in inputs.items():
            n.inputs[k].default_value = v
        ng.links.new(src, n.inputs["Image"])
        return n.outputs["Image"]

    img = glare(rl.outputs["Image"], Type="Bloom", Quality="High", Threshold=1.15, Smoothness=0.4, Strength=0.55, Size=0.55, Maximum=6.0, Clamp=True)
    lens = ng.nodes.new("CompositorNodeLensdist")
    lens.inputs["Dispersion"].default_value = 0.004
    lens.inputs["Fit"].default_value = True
    ng.links.new(img, lens.inputs["Image"])
    out = ng.nodes.new("NodeGroupOutput")
    ng.links.new(lens.outputs["Image"], out.inputs[0])


def render_settings(cfg, quality="final"):
    sc = bpy.context.scene
    q = cfg["quality"][quality]
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
        if hasattr(sc.render, "compositor_device"):
        sc.render.compositor_device = "CPU"
    sc.render.resolution_x, sc.render.resolution_y = cfg["resolution"]
    sc.render.resolution_percentage = q["scale"]
    sc.render.fps = cfg["fps"]
    sc.frame_start, sc.frame_end = 1, cfg["total_frames"]
    c = sc.cycles
    c.samples = q["samples"]
    c.use_adaptive_sampling = True
    c.adaptive_threshold = q["adaptive_threshold"]
    c.adaptive_min_samples = min(16, q["samples"])
    c.use_denoising = True
    c.denoiser = "OPENIMAGEDENOISE"
    c.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    c.denoising_prefilter = "ACCURATE"
    c.use_light_tree = True
    b = cfg["bounces"]
    c.max_bounces, c.diffuse_bounces, c.glossy_bounces = b["max"], b["diffuse"], b["glossy"]
    c.transmission_bounces, c.transparent_max_bounces = b["transmission"], b["transparent"]
    c.caustics_reflective = c.caustics_refractive = False
    c.sample_clamp_indirect = 8.0
    c.seed = cfg["seed"]
    c.use_animated_seed = True
    sc.render.use_motion_blur = q["motion_blur"]
    sc.render.motion_blur_shutter = 0.5
    sc.render.use_persistent_data = True
    sc.render.dither_intensity = 1.0
    sc.render.film_transparent = False
    sc.view_settings.view_transform = cfg["view_transform"]
    sc.view_settings.look = cfg["look"]
    sc.view_settings.exposure = cfg["exposure"]
    im = sc.render.image_settings
    im.file_format, im.color_mode, im.color_depth, im.compression = "PNG", "RGB", "8", 35
