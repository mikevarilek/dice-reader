"""Optional development profiles inspired by the inspected numbered d6 photos.

Dimensions are approximate. Only the six-sided version has real box priors.
Other shapes share the material and camera families with their own fit limits.
"""
import render_d6 as base


# Same field layout as capture.SETS. Scale is relative to the d6 envelope,
# separate from the cue and the fit limits on other solids.
CALIBRATED_STYLES = {
    "lemon":     ("ARLRDBD.TTF", .85, .275, .027, "dot",  "faf53e", "ffd321", "40c9ec"),
    "cranberry": ("GIL_____.TTF", .72, .212, .024, "line", "a41f20", "e13922", "ebffff"),
    "silver":    ("GOTHIC.TTF", .91, .191, .045, "line", "33353a", "d3d1c9", "131322"),
    "rose":      ("ARLRDBD.TTF", .99, .254, .038, "line", "30142e", "e48ea5", "f3fcff"),
    "moss":      ("segoeuib.ttf", .89, .270, .032, "line", "05452f", "dff417", "adb5bd"),
    "ember":     ("arialbd.ttf", .91, .147, .047, "line", "b94514", "f1a73c", "408dd8"),
    "flake":     ("tahomabd.ttf", 1.04, .186, .046, "line", "0c0d14", "ced6dd", "ef3f2f"),
}

CALIBRATED_RIGS = {
    "carbon": (None, "242326", 375, (-3, 4, 8), 2.55, 530, "fff6ee", .175),
    "woven": (None, "493328", 315, (4, 1, 8), 3.3, 390, "f1f3ff", .21),
    "grain": (None, "3b2526", 236, (-2, 4, 9), 4.7, 430, "e5f4ff", .25),
    "black": (None, "17171b", 840, (-3, 3, 7), 3.5, 400, "fff5e7", .17),
}


PHOTO_STYLE = {}


def register_photo(style):
    PHOTO_STYLE.clear()
    PHOTO_STYLE.update(style)
    CALIBRATED_STYLES["photo"] = tuple(style[k] for k in
        ("font","scale","rounding","depth","cue","primary","secondary","pigment"))


def profile(ctor, sides, style, rng):
    font, d6_scale, rounding, depth, cue, primary, secondary, pigment = CALIBRATED_STYLES[style]
    if style == "photo":
        # The apex needs shallow walls and extra room for adjacent inscriptions.
        return ctor(font,rounding,min(depth,.007) if sides==4 else depth,cue,pigment,
                    1.20 if sides==4 else d6_scale,PHOTO_STYLE["wall"],PHOTO_STYLE["roughness"],
                    PHOTO_STYLE["texture_scale"],1.,True)
    gain = rng.uniform(.95, 1.05)
    texture = rng.uniform(.75, 1.35)
    roughness = rng.uniform(.12, .31)
    if style == "cranberry":
        roughness *= .48
    if sides == 4:
        scale = rng.uniform(1.19, 1.35)
        depth = rng.uniform(.0035, .0075)
    elif sides == 6:
        scale = d6_scale * gain
    else:
        scale = min(1.035, (.47 + .51*d6_scale) * gain)
    # Cued marks take more of a square face. Keep other shape envelopes
    # centered in the same safe ranges checked for the diverse profile.
    cue_scale = min(1.20/scale, 1.10 if cue == "dot" else 1.18) if sides == 6 else 1.
    wall = "1c181a" if style == "ember" and sides != 4 else pigment
    return ctor(font, rounding*gain, depth, cue, pigment, scale, wall, roughness,
                texture, cue_scale, True)


def crop_parameters(rng, sides, style):
    if sides == 4:
        tilt = rng.uniform(.018, .13)
    elif sides != 6:
        tilt = rng.uniform(.015, .34)
    elif style == "lemon":
        tilt = rng.uniform(.25, .52)
    elif style == "cranberry":
        tilt = rng.uniform(.07, .31)
    elif rng.random() < .8:
        tilt = rng.uniform(.012, .125)
    else:
        tilt = rng.uniform(.135, .34)
    peak = {"silver": .645, "ember": .51, "moss": .54}.get(style, .565)
    fraction = rng.triangular(.42, .76, peak)
    fstop = rng.uniform(.19, .60)
    focus = rng.uniform(-2., 2.)
    return tilt, fraction, fstop, focus


def ramp(nodes, link, source, colors):
    curve = nodes.new("ShaderNodeValToRGB")
    elements = curve.color_ramp.elements
    for i, (pos, color) in enumerate(colors):
        item = elements[i] if i < 2 else elements.new(pos)
        item.position = pos
        item.color = base.color(color)
    link(source, curve.inputs["Fac"])
    return curve.outputs["Color"]


def border(nodes, link, paint):
    """An inset band on the six square planes, using normalized coordinates."""
    coords = nodes.new("ShaderNodeTexCoord")
    xyz = nodes.new("ShaderNodeSeparateXYZ")
    link(coords.outputs["Generated"], xyz.inputs["Vector"])

    def calc(operation, a, b=None):
        op = nodes.new("ShaderNodeMath")
        op.operation = operation
        link(a, op.inputs[0])
        if isinstance(b, float):
            op.inputs[1].default_value = b
        elif b is not None:
            link(b, op.inputs[1])
        return op.outputs[0]

    x, y, z = [calc("ABSOLUTE", calc("SUBTRACT", p, .5)) for p in xyz.outputs]
    # Distance along the larger of the two in-plane coordinates.
    median = calc("MAXIMUM", calc("MINIMUM", x, y), calc("MINIMUM", z, calc("MAXIMUM", x, y)))
    strip = calc("LESS_THAN", calc("ABSOLUTE", calc("SUBTRACT", median, .426)), .013)
    paint_mix = nodes.new("ShaderNodeMixRGB")
    link(strip, paint_mix.inputs[0])
    link(paint, paint_mix.inputs[1])
    paint_mix.inputs[2].default_value = base.color("251b1a")
    return paint_mix.outputs[0]


def resin(style, finish, sides):
    primary, secondary = CALIBRATED_STYLES[style][5:7]
    mat, shader = base.material(style, primary, finish.roughness)
    if style=="photo":
        style={"swirl":"moss","marble":"silver","flecks":"flake","border":"ember",
               "transparent":"cranberry","solid":"plain"}[PHOTO_STYLE["pattern"]]
    nodes, link = mat.node_tree.nodes, mat.node_tree.links.new
    noise = nodes.new("ShaderNodeTexNoise")
    params = {
        "moss": (.75, .24, 1.4), "silver": (1.41, 1.68, 4.2),
        "rose": (1.32, .65, 2.7), "flake": (38., .06, 1.1),
    }
    size, distortion, detail = params.get(style, (1.1, .35, 2.))
    noise.inputs["Scale"].default_value = size*finish.texture_scale
    noise.inputs["Distortion"].default_value = distortion
    noise.inputs["Detail"].default_value = detail
    stops = [(.36, primary), (.66, secondary)]
    if style == "moss":
        stops = [(.465, primary), (.545, secondary)]
    if style == "silver":
        stops = [(.32, secondary), (.43, primary), (.54, secondary), (.58, primary), (.67, secondary)]
        shader.inputs["Metallic"].default_value = .35
    if style == "flake":
        stops = [(.646, primary), (.666, secondary)]
    if style == "cranberry":
        shader.inputs["Transmission Weight"].default_value = .94
        shader.inputs["IOR"].default_value = 1.485
    if style == "rose":
        shader.inputs["Transmission Weight"].default_value = .14
    shader.inputs["Coat Weight"].default_value = .46
    shader.inputs["Coat Roughness"].default_value = .14
    color = ramp(nodes, link, noise.outputs["Fac"], stops)
    if sides == 6 and style == "ember":
        color = border(nodes, link, color)
    link(color, shader.inputs["Base Color"])
    return mat


def leather(tint, frequency):
    """Rounded rectangular embossing, slightly irregular across the surface."""
    mat, shader = base.material("grain", tint, .42)
    nodes, link = mat.node_tree.nodes, mat.node_tree.links.new
    uv = nodes.new("ShaderNodeTexCoord").outputs["UV"]
    wear = nodes.new("ShaderNodeTexNoise")
    wear.inputs["Scale"].default_value = 44.
    wear.inputs["Detail"].default_value = 3.
    link(uv, wear.inputs["Vector"])
    offset = nodes.new("ShaderNodeVectorMath")
    offset.operation = "SCALE"
    link(wear.outputs["Color"], offset.inputs[0])
    offset.inputs["Scale"].default_value = .005
    total = nodes.new("ShaderNodeVectorMath")
    total.operation = "ADD"
    link(uv, total.inputs[0])
    link(offset.outputs["Vector"], total.inputs[1])
    cells = nodes.new("ShaderNodeTexVoronoi")
    cells.voronoi_dimensions = "2D"
    cells.feature = "DISTANCE_TO_EDGE"
    cells.inputs["Scale"].default_value = frequency
    cells.inputs["Randomness"].default_value = .29
    link(total.outputs["Vector"], cells.inputs["Vector"])
    dist = cells.outputs["Distance"]
    color = ramp(nodes, link, dist, [(.005, "151016"), (.072, tint), (.37, "4c3835")])
    link(color, shader.inputs["Base Color"])
    relief = ramp(nodes, link, dist, [(.01, "101010"), (.09, "ababab"), (.27, "dddddd")])
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = .85
    bump.inputs["Distance"].default_value = .018
    link(relief, bump.inputs["Height"])
    link(bump.outputs["Normal"], shader.inputs["Normal"])
    return mat


def surface(rig):
    """Dark synthetic fabric with a cross weave and sparse bright fibres."""
    _, tint, frequency = CALIBRATED_RIGS[rig][:3]
    if rig == "grain":
        return leather(tint, frequency)
    mat, shader = base.material(rig, tint, .77)
    nodes, link = mat.node_tree.nodes, mat.node_tree.links.new
    grain = nodes.new("ShaderNodeTexNoise")
    grain.inputs["Scale"].default_value = frequency
    grain.inputs["Detail"].default_value = 1.5
    stops = [(.19, "0d0d10"), (.56, tint), (.685, "4d4640"), (.72, "ada8a2")]
    if rig == "black":
        stops = [(.24, "0b0b0e"), (.57, tint), (.699, "35353a"), (.76, "7d7b77")]
    color = ramp(nodes, link, grain.outputs["Fac"], stops)
    link(color, shader.inputs["Base Color"])
    weave = nodes.new("ShaderNodeTexChecker")
    weave.inputs["Scale"].default_value = frequency * 1.28
    mix = nodes.new("ShaderNodeMixRGB")
    mix.inputs[0].default_value = .22 if rig == "carbon" else .65
    link(grain.outputs["Fac"], mix.inputs[1])
    link(weave.outputs["Fac"], mix.inputs[2])
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = .54
    bump.inputs["Distance"].default_value = .065
    link(mix.outputs[0], bump.inputs["Height"])
    link(bump.outputs["Normal"], shader.inputs["Normal"])
    return mat

