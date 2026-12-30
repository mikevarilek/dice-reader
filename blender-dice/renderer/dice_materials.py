"""Offline Cycles materials for Studio. All RGB triplets below are sRGB."""
from dataclasses import dataclass, replace
import math
import random

import bpy
import numpy as np
from mathutils import Vector

import render_d6 as base
import render_polyhedra as poly
from d6_profiles import ramp


@dataclass(frozen=True)
class Set:
    family: str
    font: str
    body: str
    vein: str
    accent: str
    paint: str
    cue: str
    scale: float
    rounding: float
    rough: float
    metallic: float = 0.
    glass: float = 0.
    gilded: bool = False


# The material and inscription are paired consistently across all six solids.
# Each partition has its own paints and typesetting. Lab is exclusively a demo.
SETS = {
    "garnet": Set("resin", "GILB____.TTF", "860525", "dd2526", "f77436", "fffbee", "line", .84, .18, .095, glass=.84),
    "drift": Set("marble", "BOOKOSB.TTF", "e2d5b9", "fff4df", "987153", "351818", "dot", .98, .106, .24),
    "reef": Set("mica", "segoeuib.ttf", "072438", "268786", "adcdd7", "fbdca0", "line", 1., .095, .15, .25, .24, True),
    "indigo": Set("swirl", "GOTHICB.TTF", "120f28", "636dbc", "98f5ee", "eef8ff", "line", .92, .158, .25, .2),
    "papaya": Set("acrylic", "ARLRDBD.TTF", "ff7e17", "ffca51", "fde99d", "243052", "dot", .85, .245, .23),
    "char": Set("fleck", "arialbd.ttf", "15171b", "35303b", "c7a69d", "fce0af", "line", .99, .154, .35, .095),
    "bone": Set("plain", "calibri.ttf", "e4dfcf", "f8f4ed", "ffffff", "171413", "line", .96, .18, .26),
    "night": Set("plain", "Candarab.ttf", "132440", "172f51", "385171", "fff6eb", "dot", .91, .113, .21),
    "brass": Set("metal", "ROCKB.TTF", "956332", "edc985", "f7ebbd", "29170e", "line", .95, .069, .32, .68),
    "fruit": Set("resin", "calibrib.ttf", "c8214f", "fb5292", "ffd6ae", "fdfdfd", "line", 1.02, .074, .11, glass=.69),
    "frost": Set("fleck", "tahomabd.ttf", "ceddea", "f5fcff", "476883", "143344", "dot", .84, .22, .28),
    "dusk": Set("mica", "cambriab.ttf", "290f40", "773974", "fab183", "ffebc2", "dot", .94, .055, .18, .15, .51, True),
    "pine": Set("swirl", "trebucbd.ttf", "062822", "348e4d", "8bca84", "fbfcf2", "line", .89, .21, .22, .21),
    "aqua": Set("acrylic", "gadugib.ttf", "64cfb9", "c1f8d8", "faf2d7", "23253a", "line", .98, .136, .27),
    "rouge": Set("plain", "georgiab.ttf", "8b1213", "aa1d1c", "db231b", "fff7eb", "line", .95, .172, .242),
    "canary": Set("plain", "trebuc.ttf", "f9c818", "fbe53b", "fff4c2", "212025", "dot", .89, .205, .284),
    # D6-inspired training sets, with the same recipe across all solids.
    "sunbeam": Set("plain", "ARLRDBD.TTF", "fae42b", "f9f53a", "ffff5b", "43c3dc", "dot", .82, .271, .19),
    "claret": Set("resin", "GIL_____.TTF", "7a0912", "cb2420", "ff582f", "f6ffff", "line", .72, .204, .092, glass=.885),
    "patina": Set("stone", "GOTHIC.TTF", "34323b", "d7d3cb", "aea996", "11131c", "line", .945, .151, .293, .32),
    "petal": Set("cloud", "ARLRDBD.TTF", "451f39", "ef9ea3", "f9c2c4", "eef9fe", "line", 1., .236, .214, glass=.12),
    "fern": Set("cloud", "segoeuib.ttf", "006338", "dfff20", "eeff4c", "bfcbd1", "line", .862, .269, .192),
    "cinder": Set("border", "arialbd.ttf", "a74112", "ee9a39", "ffba51", "3682d1", "line", .882, .145, .24),
    "graphite": Set("fleck", "tahomabd.ttf", "0e0e16", "17171b", "c5d0d5", "ec372e", "line", 1., .132, .27),
    "cherry": Set("resin", "FRABK.TTF", "320c2c", "961b49", "e398cc", "f9eece", "dot", .89, .093, .135, glass=.76),
    "ceramic": Set("marble", "ANTQUAB.TTF", "c1bdb6", "fcf8ee", "7f6c5d", "151a21", "line", .98, .167, .19),
    "midnight": Set("fleck", "LeelaUIb.ttf", "061229", "20254e", "90c1e6", "eefcfc", "line", .94, .189, .32),
    "chalk": Set("plain", "corbelb.ttf", "e0e1e5", "f4f6f8", "ffffff", "171722", "dot", .98, .186, .21),
    "jade": Set("resin", "consolab.ttf", "053a37", "14a583", "86f8bd", "f8fcf5", "line", .97, .148, .123, glass=.79),
    "sand": Set("marble", "BELLB.TTF", "e0bf84", "f8eac4", "96431d", "1d1b16", "dot", .93, .139, .23),
    "violet": Set("fleck", "seguisb.ttf", "28183a", "563774", "d59fbe", "fdf5d9", "line", 1.01, .132, .26),
    "cobalt": Set("mica", "palab.ttf", "141736", "34589d", "bbb5ea", "fdd891", "line", .96, .084, .15, .23, .28, True),
    "lilac": Set("plain", "constanb.ttf", "cbc8e7", "e3dffa", "f1ecff", "161136", "line", .94, .194, .26),
    # Reserved for the full-set and double-set stress rolls.
    "willow": Set("fleck", "framd.ttf", "084034", "16634b", "b4a875", "fff6cf", "line", .998, .145, .254, .092),
    "porcelainblue": Set("plain", "PERB____.TTF", "e2ebf7", "e8f1fb", "fbfeff", "101427", "dot", 1., .201, .306),
    "sienna": Set("resin", "impact.ttf", "8b1830", "ce3c28", "ef8a3d", "fffcf8", "line", .946, .116, .136, glass=.594),
    "honey": Set("veined", "CALIFB.TTF", "f6deb1", "fff2cc", "c59453", "27170c", "dot", 1., .151, .236),
    "linenwhite": Set("plain", "CALISTB.TTF", "efece6", "fcfaf6", "ffffff", "161519", "line", 1.01, .133, .29),
    "inkblue": Set("plain", "DUBAI-BOLD.TTF", "1253a8", "195eb1", "3574c6", "ffffed", "line", 1.01, .134, .29),
    "ochre": Set("plain", "LTYPE.TTF", "ea9822", "ffca60", "fff4ae", "13101c", "dot", 1., .117, .25),
    "shell": Set("marble", "ARLRDBD.TTF", "ecd8ae", "fff8db", "ae8055", "31160f", "line", 1.02, .15, .23),
    "lagoon": Set("swirl", "segoeuib.ttf", "051224", "195072", "55adb1", "ffe1a3", "dot", 1., .108, .17, .22),
    "scarlet": Set("resin", "arialbd.ttf", "82091c", "e12325", "fe8a6e", "fff9fb", "line", .98, .158, .15, glass=.64),
    "citron": Set("acrylic", "tahomabd.ttf", "f8bd11", "fff65a", "fff392", "155586", "dot", .98, .2, .25),
    # Long-lens pale training sets. Every ink, native outline and resin
    # recipe is separate from the demo and evaluation sets.
    "alabaster": Set("veined", "GARABD.TTF", "f4efda", "fffef1", "9c7257", "251717", "line", 1., .128, .235),
    "glacier": Set("veined", "FRADM.TTF", "d1dde5", "f9fafd", "737e94", "0d1b32", "dot", .95, .08, .156),
    "biscuit": Set("porcelain", "BKANT.TTF", "f7f1e6", "fffdfa", "ffffff", "131012", "dot", .98, .187, .31),
    "opal": Set("opalescent", "BASKVILL.TTF", "d3ccc2", "fffaf5", "e6d7eb", "342336", "line", .96, .103, .265, .094, .073),
    # Extra pale finishes for paired non-die rejection training.
    "snow": Set("porcelain", "segoeuib.ttf", "f6f7f7", "ffffff", "ffffff", "15131a", "dot", .97, .147, .213),
    "milky": Set("porcelain", "ARLRDBD.TTF", "f2eee9", "fffcf8", "ffffff", "221418", "line", .96, .231, .268),
    "cold": Set("porcelain", "tahomabd.ttf", "e2e6f0", "f5f7fb", "ffffff", "122035", "dot", .95, .203, .319),
    "rime": Set("matte", "malgunbd.ttf", "eef3f3", "fefeff", "c3d1dc", "10181a", "line", .89, .216, .455, glass=.118),
}
# Tetrahedron specialist. Native contours span extremely narrow 1s, serif
# and slab forms, old-style figures with varying heights, and broad 1s.
TIP_FONTS={
    "stout": ("GOUDYSTO.TTF","bone"), "cooper": ("COOPBL.TTF","night"),
    "print": ("segoeprb.ttf","papaya"), "book": ("georgiab.ttf","claret"),
    "slab": ("courbd.ttf","drift"), "humanist": ("Candarab.ttf","aqua"),
    "tower": ("HTOWERT.TTF","indigo"), "elephant": ("ELEPHNT.TTF","bone"),
    "roman": ("cambriab.ttf","brass"), "bar": ("GIL_____.TTF","fruit"),
    "narrow": ("AGENCYB.TTF","char"), "round": ("BAUHS93.TTF","rouge"),
    "softedge": ("ARLRDBD.TTF","pine"), "rock": ("ROCK.TTF","frost"),
    "geometric": ("GOTHICB.TTF","reef"),
}
for name,(font,parent) in TIP_FONTS.items():
    SETS[name]=replace(SETS[parent],font=font)
# Printed sets deliberately vary the numeral contours, cap height and enamel.
# Font, base casting, paint, nominal cap scale, rounding and 6/9 cue.
PRINT_FONTS={
    "slatebar": ("ROCKEB.TTF","snow","111a35",.81,.208,"line"),
    "fatface": ("BOD_BLAR.TTF","frost","1f1e37",.93,.097,"dot"),
    "oldbook": ("GOUDOSB.TTF","night","f9edd3",1.,.17,"line"),
    "bright": ("LBRITED.TTF","glacier","1a1820",.91,.112,"line"),
    "school": ("SCHLBKB.TTF","claret","fff4db",1.01,.137,"line"),
    "forward": ("ERASBD.TTF","aqua","213140",.823,.204,"dot"),
    "goth": ("COPRGTB.TTF","milky","341819",.914,.121,"line"),
    "groove": ("BRITANIC.TTF","pine","eee5c2",.956,.218,"dot"),
    "heavy": ("GILSANUB.TTF","papaya","2e1b2b",.768,.173,"line"),
    "narrowbold": ("BERNHC.TTF","rouge","fff8ef",.948,.096,"line"),
}
for name,(font,parent,ink,scale,rounding,cue) in PRINT_FONTS.items():
    SETS[name]=replace(SETS[parent],font=font,paint=ink,scale=scale,rounding=rounding,cue=cue)
GROUPS = {
    "a": ("garnet", "drift", "reef", "indigo", "papaya", "char", "bone", "night"),
    "b": ("brass", "fruit", "frost", "dusk", "pine", "aqua", "rouge", "canary"),
    "c": ("sunbeam", "claret", "patina", "petal", "fern", "cinder", "graphite"),
    "tip": tuple(TIP_FONTS),
    "print": tuple(PRINT_FONTS),
    "stone": ("alabaster", "glacier", "biscuit", "opal", "rime"),
    "soft": ("inkblue","chalk","ochre"),
    "dev": ("cherry", "ceramic", "midnight", "chalk"),
    "blind": ("jade", "sand", "violet", "cobalt", "lilac"),
    "clean": ("linenwhite",),
    "dozen": ("willow","porcelainblue","sienna","honey"),
    "lab": ("shell", "lagoon", "scarlet", "citron"),
}


def finish(sides, style, seed):
    p = SETS[style]
    rng = random.Random(f"studio:set:{seed}:{style}")
    radius = p.rounding*rng.uniform(.93, 1.09)
    depth = rng.uniform(.018, .038)
    roughness = p.rough*rng.uniform(.88, 1.13)
    texture = rng.uniform(.78, 1.32)
    if sides == 4:
        scale = rng.uniform(1.28, 1.39)
        depth = rng.uniform(.0027, .005)
        if style in TIP_FONTS:
            scale = rng.uniform(1.064 if style not in ("bar","narrow") else 1.24,1.395)
            depth = rng.uniform(.0024,.0068)
            radius *= rng.uniform(.67,1.31)
    elif sides == 6:
        scale = p.scale*rng.uniform(.9, 1.08)
        if style in GROUPS["c"]:
            scale = p.scale*rng.uniform(.95, 1.05)
            depth *= 1.19
    else:
        maximum = {8: 1.1, 10: 1.018, 12: 1.075, 20: 1.045}[sides]
        scale = min(maximum, .5+.54*p.scale+rng.uniform(-.087, .063))
    if style in PRINT_FONTS:
        if sides==4:
            scale=rng.uniform(1.12,1.394)
            depth=rng.uniform(.0021,.0052)
        else:
            maximum={6:1.18,8:1.1,10:1.018,12:1.075,20:1.045}[sides]
            scale=min(maximum,p.scale*rng.uniform(.964,1.045))
            depth=rng.uniform(.012,.034)
    cue_scale = min(1.15, 1.185/scale) if sides==6 else 1.
    wall = p.paint if sides==4 or p.family in ("resin", "mica", "swirl") else p.body
    if style in GROUPS["c"]:
        wall = "201516" if style=="cinder" and sides!=4 else p.paint
    if style in PRINT_FONTS and rng.random()<.52:
        wall=p.paint
    # On an extra-wide 6 or 9 use the full-width rectangular underline.
    # A rounded fixed-length cue would be too short for this typeface.
    rounded=style in GROUPS["c"] or p.cue=="dot" or rng.random()<.6
    return poly.Finish(p.font, radius, depth, p.cue, p.paint, scale, wall,
                       roughness, texture, cue_scale, rounded and style!="heavy")


class Material:
    def __init__(self, name, tint, rough):
        self.mat, self.bs = base.material(name, tint, rough)
        self.nodes = self.mat.node_tree.nodes
        self.link = self.mat.node_tree.links.new
        self.coords = self.nodes.new("ShaderNodeTexCoord").outputs

    def shader(self, name, source):
        if isinstance(source, (float, int)):
            self.bs.inputs[name].default_value = source
        else:
            self.link(source, self.bs.inputs[name])

    def noise(self, size, detail, distortion=0, coord=None):
        n = self.nodes.new("ShaderNodeTexNoise")
        n.inputs["Scale"].default_value = size
        n.inputs["Detail"].default_value = detail
        n.inputs["Distortion"].default_value = distortion
        self.link(self.coords["Generated"] if coord is None else coord, n.inputs["Vector"])
        return n.outputs["Fac"]

    def curve(self, x, stops):
        return ramp(self.nodes, self.link, x, stops)

    def remap(self, x, a, b):
        n = self.nodes.new("ShaderNodeMapRange")
        self.link(x, n.inputs["Value"])
        n.inputs["To Min"].default_value = a
        n.inputs["To Max"].default_value = b
        return n.outputs["Result"]

    def mix(self, first, second, fac, mode="MIX"):
        n = self.nodes.new("ShaderNodeMixRGB")
        n.blend_type = mode
        for i,v in enumerate((fac, first, second)):
            if isinstance(v, (float, int)):
                n.inputs[i].default_value = v
            elif isinstance(v,str):
                n.inputs[i].default_value = base.color(v)
            else:
                self.link(v,n.inputs[i])
        return n.outputs["Color"]

    def bump(self, height, strength, distance):
        b = self.nodes.new("ShaderNodeBump")
        b.inputs["Strength"].default_value = strength
        b.inputs["Distance"].default_value = distance
        self.link(height,b.inputs["Height"])
        self.shader("Normal", b.outputs["Normal"])


def enamel(style, p, tint, wall=False):
    m = Material(style+("_wall" if wall else "_ink"), tint, .43)
    if not wall:
        # Filled paint has a little granularity, even on a glossy shell.
        grain = m.noise(84, 1.25)
        m.shader("Roughness", m.remap(grain, .22, .56))
        m.shader("Base Color", m.mix(tint, grain, .26, "MULTIPLY"))
        m.shader("Metallic", .41 if p.gilded else .035)
        m.bump(grain, .22, .0012)
    return m.mat


def materials(sides, style, finish):
    p = SETS[style]
    m = Material(style, p.body, finish.roughness)
    f, a, b, c = p.family, p.body, p.vein, p.accent
    scale = finish.texture_scale
    if f=="stone":
        x=m.noise(1.37*scale, 4.2, 1.7)
        paint=m.curve(x, [(.32,b),(.431,a),(.459,c),(.534,b),(.58,a),(.642,b)])
    elif f=="veined":
        # Veins follow warped layers through the solid. Reserve darker
        # pigment for the narrow core of each wisp.
        veins=m.noise(1.19*scale, 3.2, 1.47)
        undercoat=m.curve(m.noise(2.67*scale, 2.9, .32), [(.36,a),(.636,b)])
        band=m.curve(veins, [(.329,"000000"),(.414,"555555"),(.423,"c1c1c1"),
                             (.435,"000000"),(.553,"141414"),(.57,"eeeeee"),(.582,"000000")])
        paint=m.mix(undercoat,c,band)
    elif f=="opalescent":
        x=m.noise(.92*scale, 4.07, 1.18)
        paint=m.curve(x, [(.27,b),(.43,a),(.471,b),(.553,c),(.625,b)])
        m.shader("Thin Film IOR",1.38)
        m.shader("Thin Film Thickness",m.remap(x,270,465))
    elif f=="porcelain":
        paint=m.mix(a,b,m.noise(1.79*scale, 3.1))
    elif f=="matte":
        paint=m.curve(m.noise(2.17*scale, 2.93, .17),[(.256,c),(.41,a),(.59,b)])
    elif f=="cloud":
        x=m.noise((.92 if style=="fern" else 1.36)*scale, 2.1, .37)
        paint=m.curve(x, [(.395,a),(.477,a),(.551,b),(.67,c)])
    elif f=="border":
        from d6_profiles import border
        paint=m.curve(m.noise(1.53*scale,2.1,.62),[(.335,a),(.58,b),(.731,c)])
        if sides==6:
            paint=border(m.nodes,m.link,paint)
    elif f=="swirl":
        x=m.noise(1.76*scale, 3.2, 1.4)
        paint=m.curve(x, [(.29,a),(.445,b),(.475,c),(.491,b),(.58,a),(.655,b)])
    elif f=="marble":
        x=m.noise(1.84*scale, 4.1, 1.7)
        paint=m.curve(x, [(.30,a),(.455,b),(.498,a),(.511,c),(.521,a),(.56,b),(.72,a)])
    elif f=="mica":
        x=m.noise(1.24*scale, 3.7, 1.14)
        paint=m.curve(x, [(.28,a),(.455,b),(.484,a),(.54,b),(.65,a)])
    else:
        paint=m.curve(m.noise(scale,2.4,.28), [(.30,a),(.68,b)])
    if f in ("mica","fleck","resin") and style!="claret":
        flecks=m.noise((51 if f=="mica" else 29)*scale, 1.15, .17)
        cutoff={"resin": .715, "mica": .636, "fleck": .656}[f]
        speckles=m.curve(flecks, [(cutoff-.011,"000000"),(cutoff+.011,"ffffff")])
        paint=m.mix(paint, c, speckles)
    m.shader("Base Color", paint)
    m.shader("Metallic", p.metallic)
    m.shader("Transmission Weight", p.glass)
    m.shader("IOR", 1.492)
    m.shader("Coat Weight", .31 if f!="metal" else .15)
    m.shader("Coat Roughness", max(.085, .68*finish.roughness))
    # Broad, faint undulations catch a window reflection unevenly, like
    # polish on cast resin. Keep them well below the inscription depth.
    polish=m.noise(11*scale, 3.1)
    m.shader("Roughness", m.remap(polish, .45*finish.roughness, 1.61*finish.roughness))
    m.bump(polish, .24, .0023 if f!="metal" else .0041)
    if f=="matte":
        m.shader("Coat Weight", .043)
        m.bump(m.noise(94.*scale, 1.17), .19, .0014)
    return m.mat, enamel(style, p, p.paint), enamel(style, p, finish.wall, True)


# Local 2K scans. Repetition is defined over the 36-unit tabletop, not a crop.
# Diffuse, normal and roughness data share the same randomized UV transform.
GROUNDS = {
    "linen": ("Fabric066", "483e39", 1.62, .24, .82),
    "suede": ("Leather037", "38231e", 1.56, .61, .57),
    "oak": ("Wood051", "9b714c", 1.29, .22, .54),
    "cream": ("Plaster001", "dad6c7", 1.44, .36, .86),
    "felt": ("Carpet016", "174339", 1.9, .22, .88),
    "denim": ("Fabric066", "273443", 3.28, .43, .85),
    "emboss": (None, "2c1b1f", 234., .925, .324),
    "knit": (None, "181820", 362., .67, .66),
    "pepper": (None, "141418", 548., .79, .55),
    "flannel": (None, "181e27", 37., .24, .82),
    "umber": (None, "302623", 18., .42, .71),
    "slate": ("Concrete046", "545760", 1.87, .43, .78),
    "velour": (None, "411b2d", 16.5, .29, .87),
    "onyx": ("Onyx004", "7d7d75", 1.12, .16, .52),
    "walnut": ("WoodFloor064", "86452d", 1.65, .23, .49),
    "wool": (None, "24332a", 24., .42, .89),
    "pad": (None, "212630", 25., .16, .85),
    "ashwood": ("Wood092", "986955", 1.414, .19, .56),
    "baize": (None, "203c31", 23.7, .22, .92),
    "granite": ("Onyx004", "616776", 1.66, .11, .49),
    "storm": (None, "2b3541", 14.2, .43, .74),
    "lab": (None, "242932", 33., .085, .85),
}


def ground(rig, seed):
    texture, tint, density, strength, rough = GROUNDS[rig]
    m = Material(rig, tint, rough)
    rng = random.Random(f"studio:surface:{rig}:{seed}")
    uv = m.nodes.new("ShaderNodeMapping")
    uv.inputs["Scale"].default_value = (density,density,1.)
    uv.inputs["Rotation"].default_value[2] = rng.uniform(-math.pi,math.pi)
    uv.inputs["Location"].default_value = (rng.random(),rng.random(),0.)
    m.link(m.coords["UV"],uv.inputs["Vector"])
    vector = uv.outputs[0]
    if rig in ("flannel","umber"):
        nap=m.noise(9.4, 2.6, .68, vector)
        mottling=m.noise(.43, 3.4, .22, vector)
        cloth=m.mix(tint,m.remap(mottling,.59,1.42), .84, "MULTIPLY")
        m.shader("Base Color",m.mix(cloth,m.remap(nap,.33,1.64),.67,"MULTIPLY"))
        m.bump(nap,strength,.006)
        m.shader("Sheen Weight", .047)
        return m.mat
    if rig in ("emboss","knit","pepper"):
        import camera_profiles
        return camera_profiles.surface(m,rig,vector,tint,strength)
    if texture is None:
        h = m.noise(14., 2., .17, vector)
        contrast = .25 if rig=="lab" else .61
        m.shader("Base Color", m.mix(tint, m.remap(h,.16,1.84), contrast, "MULTIPLY"))
        m.bump(h, strength, .014)
        m.shader("Sheen Weight", .025 if rig=="lab" else .135)
        return m.mat
    def tex(channel):
        n = m.nodes.new("ShaderNodeTexImage")
        n.image = bpy.data.images.load(base.surface_map(texture, channel), check_existing=True)
        if channel!="Color":
            n.image.colorspace_settings.name="Non-Color"
        m.link(vector,n.inputs["Vector"])
        return n.outputs["Color"]
    albedo = tex("Color")
    if texture.startswith("Wood"):
        m.shader("Base Color", m.mix(albedo,tint,.36,"MULTIPLY"))
    elif rig in ("onyx","granite"):
        m.shader("Base Color",m.mix(tint,albedo,.46))
    else:
        m.shader("Base Color",m.mix(tint,albedo,.64,"MULTIPLY"))
    m.shader("Roughness", m.remap(tex("Roughness"), max(.25,rough-.19), min(.99,rough+.17)))
    normal=m.nodes.new("ShaderNodeNormalMap")
    m.link(tex("NormalGL"),normal.inputs["Color"])
    normal.inputs["Strength"].default_value=strength
    m.shader("Normal", normal.outputs["Normal"])
    return m.mat


def foil(asset, seed):
    """Small irregular flakes suspended inside a clear resin casting.

    Reject a flake unless all its vertices are well inside every face plane.
    The resulting disconnected foil is decoration, not part of the die mesh.
    """
    p=SETS[asset.style]
    if p.family not in ("resin","mica"):
        return
    spec=asset.spec
    rng=np.random.default_rng(seed+7919*spec.sides+31*sum(map(ord,asset.style)))
    plane=np.array([spec.vertices[f[0]]@n for f,n in zip(spec.faces,spec.normals)])
    pts=rng.uniform(-1,1,(850,3))
    pts=pts[(pts@spec.normals.T < plane-.13).all(axis=1)]
    verts,faces=[],[]
    for q in pts[:int(45*asset.report["volume"])]:
        n=rng.normal(size=3)
        n/=np.linalg.norm(n)
        axis=np.cross(n,rng.normal(size=3))
        axis/=np.linalg.norm(axis)
        right=np.cross(n,axis)
        r=rng.uniform(.007,.034)
        face=[]
        for a in (0,1.2,2.7,3.95,5.1):
            face.append(len(verts))
            verts.append(q+r*(rng.uniform(.6,1)*math.cos(a)*axis+math.sin(a)*.61*right))
        faces.append(face)
    if verts:
        verts=np.array(verts)
        assert (verts@spec.normals.T < plane-.07).all()
        bits=poly.object_from_mesh(asset.obj.name+"_inclusions",verts,faces)
        bits.parent=asset.obj
        bits.hide_render=True
        alloy=Material("foil",p.accent,.18)
        alloy.shader("Metallic",.8)
        bits.data.materials.append(alloy.mat)
        asset.report["foil_fragments"]=len(faces)

