"""Procedural PBR material set. Coordinates are per-object plus a per-object
random offset, so instanced modules never show the same texture twice and
moving parts never 'swim' through their textures."""
import bpy


class Tree:
    def __init__(self, name):
        self.mat = bpy.data.materials.new(name)
        self.nt = self.mat.node_tree
        self.nt.nodes.clear()
        self.out = self.node("ShaderNodeOutputMaterial")

    def node(self, kind, **props):
        n = self.nt.nodes.new(kind)
        for k, v in props.items():
            setattr(n, k, v)
        return n

    def link(self, a, b):
        self.nt.links.new(a, b)

    def set(self, socket, value):
        if hasattr(value, "is_output"):
            self.link(value, socket)
        else:
            socket.default_value = value

    def math(self, op, a, b=None, clamp=False):
        n = self.node("ShaderNodeMath", operation=op, use_clamp=clamp)
        self.set(n.inputs[0], a)
        if b is not None:
            self.set(n.inputs[1], b)
        return n.outputs[0]

    def vmath(self, op, a, b=None, scale=None):
        n = self.node("ShaderNodeVectorMath", operation=op)
        self.set(n.inputs[0], a)
        if b is not None:
            self.set(n.inputs[1], b)
        if scale is not None:
            self.set(n.inputs["Scale"], scale)
        return n.outputs["Value" if op in ("DOT_PRODUCT", "LENGTH") else "Vector"]

    def maprange(self, v, a0, a1, b0, b1):
        n = self.node("ShaderNodeMapRange", clamp=True)
        for i, val in enumerate((v, a0, a1, b0, b1)):
            self.set(n.inputs[i], val)
        return n.outputs[0]

    def mix(self, fac, a, b, blend="MIX"):
        n = self.node("ShaderNodeMix", data_type="RGBA", blend_type=blend)
        self.set(n.inputs[0], fac)
        for sock, val in ((n.inputs[6], a), (n.inputs[7], b)):
            if isinstance(val, (list, tuple)) and len(val) == 3:
                val = (*val, 1.0)
            self.set(sock, val)
        return n.outputs[2]

    def noise(self, vec, scale, detail=3.0, rough=0.55):
        n = self.node("ShaderNodeTexNoise")
        self.set(n.inputs["Vector"], vec)
        n.inputs["Scale"].default_value = scale
        n.inputs["Detail"].default_value = detail
        n.inputs["Roughness"].default_value = rough
        return n.outputs["Fac"]

    def voronoi(self, vec, scale, feature="F1", metric="EUCLIDEAN", out="Distance", jitter=1.0):
        n = self.node("ShaderNodeTexVoronoi", feature=feature)
        if feature in ("F1", "F2"):
            n.distance = metric
        self.set(n.inputs["Vector"], vec)
        n.inputs["Scale"].default_value = scale
        n.inputs["Randomness"].default_value = jitter
        return n.outputs[out]

    def attr(self, name, kind="GEOMETRY"):
        return self.node("ShaderNodeAttribute", attribute_name=name, attribute_type=kind).outputs["Fac"]

    def coords(self):
        """Object coords shifted by a per-instance random offset."""
        tc = self.node("ShaderNodeTexCoord").outputs["Object"]
        rnd = self.node("ShaderNodeObjectInfo").outputs["Random"]
        return self.vmath("ADD", tc, self.vmath("SCALE", (31.7, 57.3, 13.1), scale=rnd))


def _scale(c, k):
    return (c[0] * k, c[1] * k, c[2] * k, 1.0)


def pbr(name, base, metallic, rough, *, panel=0.0, heat=0.0, wear=0.6, ao=True, bump=0.25):
    t = Tree(name)
    p = t.node("ShaderNodeBsdfPrincipled")
    co = t.coords()
    big = t.noise(co, 0.55, 4.0, 0.6)
    fine = t.noise(co, 7.0, 3.0, 0.6)
    col = t.mix(t.maprange(big, 0.3, 0.7, 0.0, 1.0), _scale(base, 0.65), _scale(base, 1.35))
    col = t.mix(t.maprange(t.attr("rnd"), 0.0, 1.0, 0.0, 0.55), col, _scale(base, 1.9))
    rgh = t.maprange(fine, 0.25, 0.75, rough - 0.1, rough + 0.16)
    height = t.math("MULTIPLY", fine, 0.15)
    if panel:
        stretched = t.vmath("MULTIPLY", co, (1.0, 1.7, 1.7))
        edge = t.voronoi(stretched, panel, metric="CHEBYCHEV", jitter=0.45)  # near-rectangular plating
        edge2 = t.voronoi(stretched, panel, feature="F2", metric="CHEBYCHEV", jitter=0.45)
        line = t.maprange(t.math("SUBTRACT", edge2, edge), 0.0, 0.045, 1.0, 0.0)
        col = t.mix(line, col, _scale(base, 0.25))
        height = t.math("SUBTRACT", height, t.math("MULTIPLY", line, 0.8))
    if heat:
        # temper colours on faces that look at the star (world origin)
        geo = t.node("ShaderNodeNewGeometry")
        to_star = t.vmath("NORMALIZE", t.vmath("SCALE", geo.outputs["Position"], scale=-1.0))
        facing = t.math("MAXIMUM", t.vmath("DOT_PRODUCT", geo.outputs["Normal"], to_star), 0.0)
        blot = t.maprange(t.noise(co, 1.3, 4.0), 0.4, 0.68, 0.0, 1.0)
        hfac = t.math("MULTIPLY", t.math("MULTIPLY", facing, blot), heat)
        temper = t.mix(t.maprange(t.noise(co, 3.0, 2.0), 0.4, 0.6, 0.0, 1.0),
                       (0.23, 0.10, 0.035, 1.0), (0.045, 0.055, 0.12, 1.0))
        col = t.mix(hfac, col, temper)
    if wear:
        edge_f = t.math("MULTIPLY", t.attr("wear"), t.maprange(t.noise(co, 4.0, 3.0), 0.35, 0.65, 0.15, 1.0))
        col = t.mix(t.math("MULTIPLY", edge_f, wear), col, _scale(base, 4.5))
        rgh = t.math("SUBTRACT", rgh, t.math("MULTIPLY", edge_f, 0.12))
    if ao:
        occ = t.node("ShaderNodeAmbientOcclusion")
        occ.inputs["Distance"].default_value = 0.55
        occ.samples = 1  # path samples converge it; more costs ~12% render time
        col = t.mix(t.maprange(occ.outputs["AO"], 0.2, 1.0, 1.0, 0.0), col, _scale(base, 0.18))
    b = t.node("ShaderNodeBump")
    b.inputs["Strength"].default_value = bump
    b.inputs["Distance"].default_value = 0.06
    t.link(height, b.inputs["Height"])
    t.link(col, p.inputs["Base Color"])
    p.inputs["Metallic"].default_value = metallic
    t.link(rgh, p.inputs["Roughness"])
    t.link(b.outputs["Normal"], p.inputs["Normal"])
    t.link(p.outputs["BSDF"], t.out.inputs["Surface"])
    return t.mat


def emitter(name, color, strength, vary=0.0, sample=False):
    t = Tree(name)
    e = t.node("ShaderNodeEmission")
    e.inputs["Color"].default_value = (*color, 1.0)
    if vary:
        k = t.maprange(t.attr("rnd"), 0.0, 1.0, 1.0 - vary, 1.0 + vary)
        t.link(t.math("MULTIPLY", k, strength), e.inputs["Strength"])
    else:
        e.inputs["Strength"].default_value = strength
    t.link(e.outputs[0], t.out.inputs["Surface"])
    if not sample:  # thousands of tiny windows: visible, not light-sampled
        t.mat.cycles.emission_sampling = "NONE"
    return t.mat


def photovoltaic(name, grid_color):
    t = Tree(name)
    p = t.node("ShaderNodeBsdfPrincipled")
    uv = t.node("ShaderNodeTexCoord").outputs["Object"]
    sep = t.node("ShaderNodeSeparateXYZ")
    t.link(uv, sep.inputs[0])

    def lines(sock, pitch, width):
        f = t.math("FRACT", t.math("MULTIPLY", sock, 1.0 / pitch))
        return t.math("LESS_THAN", f, width)

    fine = t.math("MAXIMUM", lines(sep.outputs["X"], 0.22, 0.07), lines(sep.outputs["Y"], 0.22, 0.07))
    major = t.math("MAXIMUM", lines(sep.outputs["X"], 1.1, 0.045), lines(sep.outputs["Y"], 0.88, 0.055))
    co = t.coords()
    col = t.mix(t.maprange(t.noise(co, 0.9, 2.0), 0.35, 0.65, 0.0, 1.0), (0.006, 0.010, 0.028, 1), (0.016, 0.022, 0.05, 1))
    col = t.mix(fine, col, (0.12, 0.10, 0.08, 1))
    col = t.mix(major, col, (0.28, 0.20, 0.12, 1))
    live = t.maprange(t.node("ShaderNodeObjectInfo").outputs["Random"], 0.62, 1.0, 0.0, 1.0)
    glow = t.math("MULTIPLY", t.math("MAXIMUM", t.math("MULTIPLY", fine, 0.5), major), t.math("MULTIPLY", live, 2.2))
    t.link(col, p.inputs["Base Color"])
    p.inputs["Metallic"].default_value = 0.35
    p.inputs["Roughness"].default_value = 0.17
    p.inputs["Coat Weight"].default_value = 0.6
    p.inputs["Emission Color"].default_value = (*grid_color, 1.0)
    t.link(glow, p.inputs["Emission Strength"])
    t.link(p.outputs[0], t.out.inputs["Surface"])
    t.mat.cycles.emission_sampling = "NONE"
    return t.mat


def plume(name, color):
    """Additive engine exhaust: fades along the cone's local -X."""
    t = Tree(name)
    tc = t.node("ShaderNodeTexCoord").outputs["Generated"]
    sep = t.node("ShaderNodeSeparateXYZ")
    t.link(tc, sep.inputs[0])
    along = t.math("POWER", sep.outputs["X"], 2.6, clamp=True)
    lw = t.node("ShaderNodeLayerWeight")
    soft = t.math("POWER", t.math("SUBTRACT", 1.0, lw.outputs["Facing"]), 2.0)
    e = t.node("ShaderNodeEmission")
    e.inputs["Color"].default_value = (*color, 1.0)
    t.link(t.math("MULTIPLY", t.math("MULTIPLY", along, soft), 9.0), e.inputs["Strength"])
    tr = t.node("ShaderNodeBsdfTransparent")
    add = t.node("ShaderNodeAddShader")
    t.link(tr.outputs[0], add.inputs[0])
    t.link(e.outputs[0], add.inputs[1])
    t.link(add.outputs[0], t.out.inputs["Surface"])
    t.mat.cycles.emission_sampling = "NONE"
    return t.mat


def build(palette, ao=True):
    metal = palette["metal"]
    trim = palette["trim"]
    cool = palette["accent_cool"]
    peak = max(cool)
    cool = [v / peak for v in cool]
    m = {
        "gun": pbr("M_gunmetal", [v * 3.1 for v in metal], 0.68, 0.40, panel=2.3, heat=0.8, ao=ao),
        "steel": pbr("M_steel_aged", [metal[0] * 7.2, metal[1] * 6.9, metal[2] * 6.6], 0.78, 0.33, panel=1.4, heat=0.9, ao=ao),
        "bronze": pbr("M_bronze_trim", [v * 1.6 for v in trim], 0.8, 0.36, panel=1.8, heat=0.6, ao=ao),
        "ceramic": pbr("M_ceramic_shield", (0.19, 0.155, 0.115), 0.0, 0.62, panel=3.6, heat=0.5, wear=0.25, ao=ao, bump=0.5),
        "composite": pbr("M_composite", (0.05, 0.052, 0.058), 0.25, 0.46, panel=5.0, wear=0.2, ao=ao),
        "copper": pbr("M_copper_foil", (0.55, 0.24, 0.09), 1.0, 0.27, wear=0.0, ao=False, bump=0.9),
        "hull": pbr("M_ship_hull", (0.38, 0.345, 0.30), 0.55, 0.42, panel=6.0, wear=0.5, ao=ao),
        "glass": pbr("M_glass_dark", (0.008, 0.012, 0.018), 0.1, 0.06, wear=0.0, ao=False, bump=0.0),
        "win_warm": emitter("M_window_warm", (1.0, 0.55, 0.18), 3.2, vary=0.8),
        "win_cool": emitter("M_window_cool", tuple(cool), 3.0, vary=0.8),
        "lamp": emitter("M_lamp_panel", (1.0, 0.80, 0.55), 2.1, vary=0.5),
        "lens": emitter("M_lens_core", (0.42, 0.68, 1.0), 4.5, sample=True),
        "engine": emitter("M_engine_core", (0.35, 0.62, 1.0), 22.0),
        "spark": emitter("M_weld_spark", (0.6, 0.8, 1.0), 30.0),
        "pv": photovoltaic("M_photovoltaic", (1.0, 0.45, 0.10)),
        "plume": plume("M_engine_plume", (0.22, 0.48, 1.0)),
    }
    return m
