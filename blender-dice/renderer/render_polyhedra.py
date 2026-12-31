"""Render settled, labeled polyhedral dice in an empty Blender 5 background process."""
import argparse
from dataclasses import asdict, dataclass, replace
from functools import lru_cache
import json
import math
from pathlib import Path
import random
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector
import numpy as np

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import render_d6 as base
import d6_profiles as calibration
from d6_profiles import CALIBRATED_STYLES
from polyhedra import make_die

SIDES = (4, 6, 8, 10, 12, 20)
STYLES = base.SETS
RIGS = dict(base.RIGS, **calibration.CALIBRATED_RIGS,
            gray=(None, "c6c4c2", 340, (-4, -2, 9), 4.5, 360, "fff4ea", .32),
            slate=(None, "4d5053", 660, (1, 4, 8), 2.1, 420, "edf2ff", .24))

# Keep a consistent physical set across all values, views and tray surfaces.
# New fonts are selected independently of the original material presets.
TRAIN_STYLES = ("citrus", "pearl", "orchid", "ruby", "ivory", "amber")
TRAIN_FONTS = ("calibrib.ttf", "tahomabd.ttf", "timesbd.ttf",
               "trebucbd.ttf", "segoeui.ttf", "consola.ttf")
ALT_PAINT = dict(citrus="162443", pearl="ffe5ad", orchid="ffecb3",
                 ruby="fff7c8", ivory="122748", amber="241614")


@dataclass(frozen=True)
class Finish:
    font: str
    rounding: float
    depth: float
    cue: str
    pigment: str
    scale: float = 1.
    wall: str = "25212a"
    roughness: float = .27
    texture_scale: float = 1.
    cue_scale: float = 1.
    rounded_cue: bool = False


def finish(sides, style, variant):
    if style in CALIBRATED_STYLES:
        rng = random.Random(f"calibrated:{variant}:{style}")
        return calibration.profile(Finish, sides, style, rng)
    font, _, rounding, depth, cue, _, _, pigment = STYLES[style]
    if variant is None:
        return Finish(font, rounding, depth, cue, pigment)
    rng = random.Random(f"set:{variant}:{style}")
    fonts = list(TRAIN_FONTS)
    random.Random(f"fonts:{variant}").shuffle(fonts)
    font = fonts[TRAIN_STYLES.index(style)]
    paint = rng.choice([pigment, ALT_PAINT[style]])
    # Recess floors are partially hidden by the lip on oblique tetrahedra.
    # A shallow, paint-filled cavity gives all three apex markings a chance.
    roughness = rng.uniform(.18, .48)
    texture_scale = rng.uniform(.6, 3.2)
    cue = rng.choice(["line", "dot"])
    rounding *= rng.uniform(.53, 1.29)
    depth *= rng.uniform(.30, 1.04)
    upper = {4: 1.37, 6: 1.21, 8: 1.12, 10: 1.05, 12: 1.09, 20: 1.08}
    scale = rng.uniform(1.20 if sides == 4 else .81, upper[sides])
    if sides == 4:
        depth = rng.uniform(.003, .008)
    wall = paint if sides == 4 or rng.random() < .5 else "25212a"
    return Finish(font, rounding, depth, cue, paint, scale, wall, roughness, texture_scale)


def scaled_layout(spec, scale, cue_scale=1.):
    """Retain each face axis. Expanded d4 paint needs room near the vertex."""
    shift = .31 * (scale - 1) if spec.sides == 4 else 0.
    def resize(m):
        factor = scale * (cue_scale if m.cue else 1.)
        return replace(m, center=m.center - shift*m.up, width=m.width*factor, height=m.height*factor)
    return replace(spec, marks=[[resize(m) for m in marks] for marks in spec.marks])


@dataclass
class MarkData:
    face: int
    mark: object
    ink: np.ndarray            # Local coordinates of vertices on the recessed floor.
    edges: np.ndarray          # Pairs of indices into ink, including holes.
    cue: str
    quad: np.ndarray           # Tight upright bounding rectangle, TL TR BR BL.
    depth: float
    normal: np.ndarray
    center: np.ndarray
    cue_points: np.ndarray
    area: float


@dataclass
class Asset:
    obj: object
    spec: object
    style: str
    details: list
    shell: np.ndarray
    bevel_width: float
    report: dict
    font: str
    variant: int | None
    layout: str


def require(ok, message):
    if not ok:
        raise ValueError(message)


def object_from_mesh(name, vertices, faces):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices.tolist(), [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


@lru_cache(maxsize=512)
def glyph_mesh(font, text):
    """Get a watertight, outward-facing extruded token once per font and value."""
    path = Path("C:/Windows/Fonts") / font
    if not path.is_file():
        raise FileNotFoundError(path)
    # Blender 5 increments the users counter even for an existing font when
    # calling fonts.load(check_existing=True). Reuse the datablock directly.
    def matches(item):
        if not item.filepath or item.filepath == "<builtin>":
            return False
        source = bpy.path.abspath(item.filepath, library=item.library)
        return Path(source).resolve() == path.resolve()

    loaded = next((f for f in bpy.data.fonts if matches(f)), None)
    curve = bpy.data.curves.new(name="numeral", type="FONT")
    curve_name = curve.name
    curve.body = text
    curve.font = loaded if loaded is not None else bpy.data.fonts.load(str(path))
    curve.extrude = .1
    curve.resolution_u = 6
    obj = bpy.data.objects.new("numeral", curve)
    bpy.context.collection.objects.link(obj)
    base.activate(obj)
    bpy.ops.object.convert(target="MESH")
    mesh = bpy.context.object.data
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=.00001)
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        bm.normal_update()
        require(all(e.is_manifold and e.is_contiguous for e in bm.edges),
                f"Bad font outline: {font} {text}")
        bm.verts.index_update()
        v = np.array([tuple(p.co) for p in bm.verts])
        faces = [tuple(p.index for p in f.verts) for f in bm.faces]
    finally:
        bm.free()
        bpy.data.objects.remove(bpy.context.object, do_unlink=True)
        bpy.data.meshes.remove(mesh)
        temporary = bpy.data.curves.get(curve_name)
        if temporary is not None and not temporary.users:
            bpy.data.curves.remove(temporary)
    # Normalize by actual painted extents, not by font sizing, baseline or advance.
    v -= (v.min(axis=0)+v.max(axis=0))/2
    v[:, :2] /= np.ptp(v[:, 1])
    v[:, 2] = np.sign(v[:, 2])
    return v, faces


def prism(contour):
    """Extrude an anticlockwise contour for a separate disambiguation mark."""
    n = len(contour)
    verts = np.array([(x, y, z) for z in (-1, 1) for x, y in contour])
    faces = [tuple(reversed(range(n))), tuple(range(n, 2*n))]
    for i in range(n):
        j = (i + 1) % n
        faces.append((i, j, j+n, i+n))
    return verts, faces


def fitted_glyph(font, mark, cue, rounded=False):
    v, faces = glyph_mesh(font, mark.text)
    v, faces = v.copy(), faces.copy()
    start = len(v)
    width = np.ptp(v[:, 0])
    if cue == "line" and rounded:
        # Rounded paint stroke with a small gap to the main numeral.
        extra, cap = prism([(sign*.18 + .066*math.cos(angle), -.682 + .066*math.sin(angle))
                            for sign, start_angle in ((1, -math.pi/2), (-1, math.pi/2))
                            for angle in np.linspace(start_angle, start_angle+math.pi, 13)])
    elif cue == "line":
        x = max(.25, width*.54)
        extra, cap = prism([(-x, -.695), (x, -.695), (x, -.612), (-x, -.612)])
    elif cue == "dot":
        radius = .113 if rounded else .082
        extra, cap = prism([(width/2 + .084 + radius*(1+math.cos(a)), -.415 + radius*math.sin(a))
                            for a in np.arange(24)*math.tau/24])
    if cue != "none":
        v = np.vstack((v, extra))
        faces.extend(tuple(i+start for i in f) for f in cap)
    v -= (v.min(axis=0)+v.max(axis=0))/2
    factor = min(mark.width/np.ptp(v[:, 0]), mark.height/np.ptp(v[:, 1]))
    v[:, :2] *= factor
    return v, faces, start


def make_mark(spec, face, mark, style, profile=None):
    if profile is None:
        profile = finish(spec.sides, style, None)
    cue_kind = profile.cue
    # Keep printed 6 and 9 distinguishable even on styles with a plain d6.
    cue = ("line" if cue_kind == "none" and spec.sides >= 9 else cue_kind) if mark.cue else "none"
    local, faces, cue_start = fitted_glyph(profile.font, mark, cue, profile.rounded_cue)
    normal = np.asarray(spec.normals[face])
    center = np.asarray(mark.center)
    right, up = np.asarray(mark.right), np.asarray(mark.up)
    basis = np.column_stack((right, up, normal))
    require(np.isclose(np.linalg.det(basis), 1, atol=1e-6), f"Invalid ink axes {spec.sides} {face}")
    depth = min(mark.height*.048, profile.depth*.34)
    xy = np.ptp(local[:, :2], axis=0)/2
    bottom = local[:, 2] < 0
    local[:, 2] = np.where(bottom, -depth, .025)
    world = center + local@basis.T
    raw_quad = np.array([[-1, 1], [1, 1], [1, -1], [-1, -1]])*xy
    quad = center + raw_quad@basis[:, :2].T-depth*normal
    floor = np.array([all(bottom[i] for i in f) for f in faces])
    # Boundary extraction cancels shared triangulation edges but preserves
    # internal holes in characters such as 0, 4, 6, 8 and 9.
    boundary = set()
    for is_floor, indices in zip(floor, faces):
        if is_floor:
            for a, b in zip(indices, indices[1:]+indices[:1]):
                boundary.symmetric_difference_update({tuple(sorted((a,b)))})
    mapping = np.cumsum(bottom)-1
    ink = world[bottom]
    edges = mapping[np.array(sorted(boundary))]
    # The projected area of the planar cap checks paint transfer after carving.
    area = 0.
    for is_floor, f in zip(floor, faces):
        if is_floor:
            x, y = local[list(f), :2].T
            area -= .5*(x@np.roll(y, -1)-y@np.roll(x, -1))
    require(area>0 and len(edges)>0, f"Missing shape {style} d{spec.sides} face {face}")
    detail = MarkData(face, mark, ink, edges, cue, quad, depth, normal, center,
                      world[cue_start:][bottom[cue_start:]], area)
    return detail


def bevel_clearance(spec, detail):
    polygon = np.asarray(spec.vertices)[list(spec.faces[detail.face])]
    e = np.roll(polygon, -1, axis=0)-polygon
    inward = np.cross(detail.normal, e)
    inward /= np.linalg.norm(inward, axis=1)[:, None]
    return min((detail.quad@n - p@n).min() for p, n in zip(polygon, inward))


def check_mesh(obj, details):
    """Check both topology and actual clipped paint surfaces on the final mesh."""
    bm = bmesh.new()
    try:
        bm.from_mesh(obj.data)
        bad = sum(not e.is_manifold or not e.is_contiguous for e in bm.edges)
        require(not bad, f"{obj.name} has {bad} nonmanifold or inconsistently wound edges")
        volume = bm.calc_volume(signed=True)
        require(volume>0, f"{obj.name} reversed mesh")
    finally:
        bm.free()
    polygons = obj.data.polygons
    count = len(polygons)
    indices = np.empty(count, dtype=np.int32)
    centers = np.empty(count*3, dtype=np.float32)
    normals = np.empty(count*3, dtype=np.float32)
    areas = np.empty(count, dtype=np.float32)
    for name, array in (("material_index", indices),("center", centers),("normal", normals),("area", areas)):
        polygons.foreach_get(name, array)
    centers = centers.reshape(-1,3)
    normals = normals.reshape(-1,3)
    paint = indices==1
    require(paint.any() and (indices==2).any(), f"{obj.name} missing painted or wall polygons")
    # Multiple d4 inscriptions share a face, so match within each fitted quad.
    assigned = np.zeros(paint.sum(), dtype=int)
    max_error = 0.
    cp, npnt = centers[paint], normals[paint]
    for d in details:
        offset = cp - (d.center - d.normal*d.depth)
        radius_x = np.linalg.norm(d.quad[1]-d.quad[0])/2
        radius_y = np.linalg.norm(d.quad[2]-d.quad[1])/2
        match = ((np.abs(offset@d.normal)<.00002) &
                 (np.abs(offset@d.mark.right)<radius_x+.00002) &
                 (np.abs(offset@d.mark.up)<radius_y+.00002))
        assigned[match]+=1
        actual = float(areas[paint][match].sum())
        error = abs(actual-d.area)/d.area
        require(error<.002, f"{obj.name} face {d.face} glyph {d.mark.text} lost ink area ({error:.4%})")
        require((npnt[match]@d.normal>.999).all(), f"{obj.name} face {d.face} reversed ink")
        max_error = max(max_error, error)
    require((assigned==1).all(), f"{obj.name} unassigned or duplicate ink polygon")
    return dict(volume=float(volume), vertices=len(obj.data.vertices), polygons=len(polygons),
                inscriptions=len(details), max_ink_area_error=max_error)


def carve_face(shell, boundary, marks, verts, faces, indices):
    """Triangulate an inset face directly rather than clipping overlapping solids.

    The original mould rim, every ink contour and all curves enclosing holes
    are constraints. Adjacent triangles change depth only across a contour.
    Shared vertex IDs on both lips of every recess prevent cracks or overlaps.
    """
    from mathutils.geometry import delaunay_2d_cdt

    frame = np.column_stack((marks[0].mark.right, marks[0].mark.up))
    coords = list(shell[list(boundary)]@frame)
    upper, lower = list(boundary), [-1]*len(boundary)
    cuts=[]
    for d in marks:
        offset=len(upper)
        cuts.extend((int(a)+offset,int(b)+offset) for a,b in d.edges)
        coords.extend(d.ink@frame)
        upper.extend(range(len(verts),len(verts)+len(d.ink)))
        verts.extend(d.ink+d.depth*d.normal)
        lower.extend(range(len(verts),len(verts)+len(d.ink)))
        verts.extend(d.ink)

    outer = tuple(range(len(boundary)))
    def pair(a,b):
        return (a,b) if a<b else (b,a)

    rim = {pair(a,b) for a,b in zip(outer,outer[1:]+outer[:1])}
    cuts = set(cuts)
    xy = [Vector(tuple(v)) for v in coords]
    _, _, triangles, mapping, _, _ = delaunay_2d_cdt(xy, sorted(cuts), [outer], 1, 1e-6)
    require(len(mapping)==len(coords) and all(len(m)==1 for m in mapping),
            "Unexpected constraint intersection or merge in lettering")
    tris = [tuple(mapping[j][0] for j in t) for t in triangles]
    # Flood from a rim edge. Toggle paint state on entry/exit, preserving
    # all counters even when the typeface has multiple detached components.
    adjacent={}
    todo=[]
    for i,t in enumerate(tris):
        for a,b in zip(t,t[1:]+t[:1]):
            e=pair(a,b)
            adjacent.setdefault(e,[]).append(i)
            if e in rim:
                todo.append((i,False))
    require(rim.issubset(adjacent) and cuts.issubset(adjacent),
            "Triangulation omitted a constraint")
    painted={}
    while todo:
        i,state=todo.pop()
        if i in painted:
            require(painted[i]==state, "Inconsistent engraving contour")
            continue
        painted[i]=state
        t=tris[i]
        for a,b in zip(t,t[1:]+t[:1]):
            e=pair(a,b)
            for j in adjacent[e]:
                if i!=j:
                    todo.append((j,state != (e in cuts)))
    require(len(painted)==len(tris), "Disconnected face triangulation")
    for i,t in enumerate(tris):
        ids=lower if painted[i] else upper
        tri=tuple(ids[j] for j in t)
        require(min(tri)>=0, "Carving reached the rim")
        faces.append(tri)
        indices.append(int(painted[i]))
        if painted[i]:
            for a,b in zip(t,t[1:]+t[:1]):
                if pair(a,b) in cuts:
                    faces.append((upper[a],upper[b],lower[b],lower[a]))
                    indices.append(2)


def carve(obj, spec, shell, details):
    verts, faces, indices, smooth = list(shell), [], [], []
    seen=set()
    for p in obj.data.polygons:
        align=spec.normals@p.normal
        if np.max(align)>.99999:
            face=int(np.argmax(align))
            require(face not in seen, "Split base plane after bevel")
            seen.add(face)
            carve_face(shell, tuple(p.vertices), [d for d in details if d.face==face], verts, faces, indices)
            smooth.extend([False]*(len(faces)-len(smooth)))
        else:
            faces.append(tuple(p.vertices))
            indices.append(0)
            smooth.append(True)
    require(len(seen)==spec.sides, "Missing planar face on the beveled shell")
    mesh=bpy.data.meshes.new(obj.name+"_engraved")
    mesh.from_pydata(np.asarray(verts).tolist(), [], faces)
    mesh.update()
    old=obj.data
    obj.data=mesh
    bpy.data.meshes.remove(old)
    mesh.polygons.foreach_set("use_smooth",np.array(smooth,dtype=np.bool_))
    return indices


def build_die(sides, style, variant=None, layout="standard", *, profile=None, material_factory=None):
    if profile is None:
        profile = finish(sides, style, variant)
    spec = make_die(sides, layout=layout)
    spec = scaled_layout(spec, profile.scale, profile.cue_scale)
    details = [make_mark(spec, face, mark, style, profile)
               for face, inscriptions in enumerate(spec.marks) for mark in inscriptions]

    name=f"d{sides}_{style}"
    margin = min(bevel_clearance(spec, d) for d in details)
    require(margin>.001, f"{name} marking outside face ({margin})")
    obj = object_from_mesh(name, np.asarray(spec.vertices), [tuple(f) for f in spec.faces])
    base.activate(obj)
    bevel = obj.modifiers.new("Mould finish", "BEVEL")
    radius = float(min(profile.rounding*.44, margin*.62))
    bevel.width, bevel.segments, bevel.harden_normals = radius, 6, True
    for p in obj.data.polygons:
        p.use_smooth = True
    bpy.ops.object.modifier_apply(modifier=bevel.name)
    shell = np.array([tuple(v.co) for v in obj.data.vertices])
    indices = carve(obj, spec, shell, details)
    if material_factory is not None:
        materials = material_factory(sides, style, profile)
    else:
        if style in CALIBRATED_STYLES:
            resin = calibration.resin(style, profile, sides)
        else:
            resin = base.resin(style, *STYLES[style][5:7])
        if variant is not None and style not in CALIBRATED_STYLES:
            nodes = resin.node_tree.nodes
            nodes.get("Principled BSDF").inputs["Roughness"].default_value = profile.roughness
            noise = next(n for n in nodes if n.type == "TEX_NOISE")
            noise.inputs["Scale"].default_value *= profile.texture_scale
        materials = (resin, base.material(name+"_ink", profile.pigment, .48)[0],
                     base.material(name+"_wall", profile.wall, .62)[0])
    for mat in materials:
        obj.data.materials.append(mat)
    obj.data.polygons.foreach_set("material_index",np.array(indices,dtype=np.int32))
    obj.data.update()
    if style == "photo" and material_factory is None:
        from face_material import apply_finish
        apply_finish(obj, spec, details, resin, calibration.PHOTO_STYLE)
    report = check_mesh(obj, details)
    report.update(bevel_width=radius, minimum_face_margin=float(margin), finish=asdict(profile))
    print("Validated",name,report,flush=True)
    obj.hide_render=True
    return Asset(obj, spec, style, details, shell, radius, report, profile.font, variant, layout)


def place(asset, value, x, y, yaw, radius=1.0):
    """Seat the actual beveled shell on its support plane, preserving handedness."""
    orientation = np.asarray(asset.spec.pose(value))
    c,s=math.cos(yaw),math.sin(yaw)
    rotation = np.array([[c,-s,0],[s,c,0],[0,0,1]])@orientation
    require(abs(np.linalg.det(rotation)-1)<1e-6, "Pose must be a proper rotation")
    row = radius*rotation[2]
    heights=asset.shell@row
    require((np.abs(heights-heights.min())<1e-5).sum()>=3, "Invalid support face")
    center=np.array([x,y,-heights.min()])
    matrix=Matrix((radius*rotation).tolist()).to_4x4()
    matrix.translation=Vector(center)
    asset.obj.matrix_world=matrix
    return center, rotation


def screen_hull(points):
    """Minimal convex silhouette of the rounded shell, in screen coordinates."""
    def chain(rows):
        out=[]
        for x,y in rows:
            while len(out)>1:
                a,b=out[-2],out[-1]
                if (b[0]-a[0])*(y-a[1])>(b[1]-a[1])*(x-a[0]):
                    break
                out.pop()
            out.append((x,y))
        return out[:-1]
    pts=sorted(map(tuple,points.round(3).tolist()))
    return chain(pts)+chain(reversed(pts))


class Project:
    def __init__(self, scene, cam):
        self.w=scene.render.resolution_x
        self.h=scene.render.resolution_y
        bpy.context.view_layer.update()
        project=cam.calc_matrix_camera(bpy.context.evaluated_depsgraph_get(), x=self.w, y=self.h)
        self.matrix=np.array(project@cam.matrix_world.inverted())
        self.camera=np.asarray(cam.location, dtype=float)

    def __call__(self, vertices):
        clip=vertices@self.matrix[:, :3].T+self.matrix[:, 3]
        return (clip[:, :2]/clip[:, 3:] * [1,-1] + 1)*[self.w/2,self.h/2]


@dataclass
class Posed:
    asset: Asset
    value: int
    radius: float
    yaw: float
    center: np.ndarray
    rotation: np.ndarray

    def world(self, points):
        return self.center+self.radius*(points@self.rotation.T)


def pose(asset, value, x, y, yaw, radius):
    center, rotation=place(asset, value, x, y, yaw, radius)
    return Posed(asset, value, radius, yaw, center, rotation)


def spans(start, end):
    """Indices and pixel centers covered by half-open screen intervals."""
    start, end = (np.ceil(s - .5).astype(int) for s in (start, end))
    sizes = end - start
    line = np.repeat(np.arange(len(start)), sizes)
    coord = np.arange(len(line)) + (end - sizes.cumsum())[line]
    return line, coord


def scoring_mask(shape, ink, rim, edges):
    """Paint pixels visible from the camera before defocus and sampling.

    Each wall projects to a convex quad. A ray can enter at the lip and hit
    a wall before reaching the paint, especially on foreshortened d4 faces.
    Remove every wall span independently to avoid cancelling overlapping walls.
    """
    visible = np.zeros(shape, dtype=np.uint8)
    base.raster(visible, ink[edges], 1)
    walls = np.concatenate((ink[edges], rim[edges[:, ::-1]]), axis=1)
    wall, rows = spans(walls[:, :, 1].min(axis=1), walls[:, :, 1].max(axis=1))
    a = walls[wall]
    b = np.roll(a, -1, axis=1)
    y = rows[:, None] + .5
    crossed = (a[:, :, 1] > y) != (b[:, :, 1] > y)
    dx = b[:, :, 0] - a[:, :, 0]
    dy = b[:, :, 1] - a[:, :, 1]
    t = np.divide(y - a[:, :, 1], dy, out=np.zeros_like(dy), where=crossed)
    x = a[:, :, 0] + t * dx
    left = np.min(x, axis=1, where=crossed, initial=np.inf)
    right = np.max(x, axis=1, where=crossed, initial=-np.inf)
    line, cols = spans(left, right)
    visible[rows[line], cols] = 0
    return visible != 0


def label(posed, project, mask, code):
    asset=posed.asset
    spec=asset.spec
    def pixels(points):
        return project(posed.world(points))
    shell=pixels(asset.shell)
    require(shell.min()>2 and (shell<[project.w-2,project.h-2]).all(),"Clipped die")
    cam_local=(project.camera-posed.center)@posed.rotation/posed.radius
    marks, scoring=[], []
    for d in asset.details:
        sight=cam_local-d.center
        incidence=float(sight@d.normal/np.linalg.norm(sight))
        if incidence<=0:
            continue
        ink=pixels(d.ink)
        quad=pixels(d.quad)
        up=quad[0]+quad[1]-quad[2]-quad[3]
        cue=base.box(pixels(d.cue_points)) if len(d.cue_points) else None
        desc=dict(face=d.face, value=d.mark.value, text=d.mark.text, cue=d.cue,
                  scoring=posed.value==d.mark.value, incidence=round(incidence,6),
                  up=(up/np.linalg.norm(up)).round(6).tolist(), mark_xywh=base.box(ink),
                  cue_xywh=cue, quad=quad.round(4).tolist(),
                  face_polygon=pixels(spec.vertices[list(spec.faces[d.face])]).round(4).tolist())
        if desc["scoring"]:
            rim=pixels(d.ink+d.depth*d.normal)
            visible=scoring_mask(mask.shape, ink, rim, d.edges)
            require(not mask[visible].any(),"Overlapping numeral masks")
            mask[visible]=code
            desc["visible_ink_pixels"]=int(visible.sum())
            scoring.append(ink)
        marks.append(desc)
    require(len(scoring)==(3 if spec.sides==4 else 1),"Scoring face turned away from camera")
    visible_count=sum(m.get("visible_ink_pixels",0)>3 for m in marks)
    require(visible_count>=(2 if spec.sides==4 else 1),
            "Insufficient visible scoring marks")
    return dict(dice_type=f"d{spec.sides}", style=asset.style, value=posed.value,
                partial_scoring_ink=visible_count<len(scoring),
                font=asset.font, variant=asset.variant, layout=asset.layout,
                text=next(m["text"] for m in marks if m["scoring"]),
                die_xywh=base.box(shell), silhouette=screen_hull(shell),
                mark_xywh=base.box(np.vstack(scoring)), mask_id=code, marks=marks,
                center=posed.center.round(8).tolist(), rotation=posed.rotation.round(9).tolist(),
                radius=posed.radius, yaw=posed.yaw,
                convention="apex" if spec.sides==4 else "top")


def tray_material(rig):
    if rig in calibration.CALIBRATED_RIGS:
        return calibration.surface(rig)
    if rig in base.RIGS:
        return base.tray(rig)
    _, tint, size = RIGS[rig][:3]
    mat, shader = base.material(rig, tint, .89)
    nodes, link = mat.node_tree.nodes, mat.node_tree.links.new
    grain = nodes.new("ShaderNodeTexNoise")
    grain.inputs["Scale"].default_value = size
    grain.inputs["Detail"].default_value = 3.
    ramp = nodes.new("ShaderNodeValToRGB")
    color = np.array(base.color(tint)[:3])
    for stop, factor in zip(ramp.color_ramp.elements, (.53, 1.47)):
        stop.color = (*color*factor, 1.)
    link(grain.outputs["Fac"], ramp.inputs["Fac"])
    link(ramp.outputs["Color"], shader.inputs["Base Color"])
    return mat


def light(scene,key,rig,rng=None,diverse=False):
    _, _, _, pos, size, power, tint, ambient=RIGS[rig]
    if rng is not None:
        # Keep the material independent of the key light's azimuth.
        radial=math.hypot(*pos[:2])
        angle=rng.uniform(0,math.tau)
        pos=(radial*math.cos(angle),radial*math.sin(angle),pos[2]*rng.uniform(.86,1.2))
        size*=rng.uniform(.75,1.35)
        power*=rng.uniform(.85,1.25)
        ambient*=rng.uniform(.85,1.6)
        if diverse:
            size *= rng.uniform(.42, 1.4)
            tint = rng.choice([tint, "e4edff", "ffe1c5", "fffdf9"])
            ambient *= rng.uniform(.68, 1.5)
    key.location=pos
    base.aim(key,(0,0,1))
    key.data.size,key.data.energy,key.data.color=size,power,base.color(tint)[:3]
    background=scene.world.node_tree.nodes["Background"]
    background.inputs["Strength"].default_value=ambient
    background.inputs["Color"].default_value=(1,1,1,1)
    return dict(position=list(pos), size=size, power=power, hex_color=tint, ambient=ambient)


def aim_camera(cam,target,tilt,distance):
    cam.location=Vector(target)+Vector((0,-distance*math.sin(tilt),distance*math.cos(tilt)))
    base.aim(cam,target)
    cam.data.sensor_width=36
    cam.data.shift_x=cam.data.shift_y=0
    cam.data.dof.use_dof=True


def crop_view(scene,cam,posed,rng,upright):
    scene.render.resolution_x=scene.render.resolution_y=320
    # Crops represent small regions of a larger frame. Off-axis lens shift
    # preserves perspective under crop translations without sliding the die.
    diverse = posed.asset.variant is not None and not upright
    distance = rng.uniform(13, 30) if diverse else rng.uniform(16,25)
    d4=posed.asset.spec.sides==4
    tilt=.015 if upright else rng.uniform(.015,.135 if d4 else (.45 if diverse else .31))
    aim_camera(cam,posed.center,tilt,distance)
    cam.data.lens=130
    cam.data.dof.aperture_fstop=rng.uniform(.28 if diverse else .4,.95)
    cam.data.dof.focus_distance=distance-posed.radius*.67+rng.uniform(-1.25,1.25)
    fraction=.76 if upright else rng.uniform(.53,.79)
    if diverse:
        fraction = rng.uniform(.50 if d4 else .40, .85)
    if posed.asset.style in CALIBRATED_STYLES and not upright:
        tilt, fraction, fstop, focus = calibration.crop_parameters(
            rng, posed.asset.spec.sides, posed.asset.style)
        aim_camera(cam, posed.center, tilt, distance)
        cam.data.dof.aperture_fstop = fstop
        cam.data.dof.focus_distance = distance-posed.radius*.67+focus
    # Bound the actual visible silhouette rather than the circumscribed sphere.
    project = Project(scene, cam)
    hull = project(posed.world(posed.asset.shell))/320
    ratio=fraction/max(np.ptp(hull,axis=0))
    cx,cy=((hull.min(axis=0)+hull.max(axis=0))/2-.5)*ratio
    jitter=0 if upright else min(.14,(1-fraction)/2-.032)
    cam.data.lens*=ratio
    cam.data.shift_x=cx+rng.uniform(-jitter,jitter)
    cam.data.shift_y=-cy+rng.uniform(-jitter,jitter)
    return Project(scene,cam)


def tray_view(scene,cam,rig):
    scene.render.resolution_x,scene.render.resolution_y=960,640
    tilt={"mat":.045,"hide":.084,"wood":.111,"felt":.076,"gray":.064,"slate":.098,
          "carbon":.066,"woven":.057,"grain":.045,"black":.065}[rig]
    aim_camera(cam,(0,0,1),tilt,31)
    cam.data.lens=81
    cam.data.dof.aperture_fstop=.68
    cam.data.dof.focus_distance=30
    return Project(scene,cam)


def scatter(roll,project,rng):
    """Place distinct instances without physical overlap or box occlusion."""
    def separated(box,other):
        x,y,w,h=box
        a,b,c,d=other
        return x+w+4<a or a+c+4<x or y+h+4<b or b+d+4<y

    for _ in range(80):
        dice,boxes=[],[]
        for asset,value in roll:
            radius=rng.uniform(1.27,1.54)
            yaw=rng.uniform(-math.pi,math.pi)
            for _ in range(140):
                x,y=rng.uniform(-4.88,4.88),rng.uniform(-2.76,2.76)
                if any(math.hypot(x-d.center[0],y-d.center[1])<radius+d.radius+.04 for d in dice):
                    continue
                d=pose(asset,value,x,y,yaw,radius)
                hull=project(d.world(asset.shell))
                if hull.min()<=5 or (hull>=[project.w-5,project.h-5]).any():
                    continue
                box=base.box(hull)
                if not all(separated(box,other) for other in boxes):
                    continue
                if asset.spec.sides==4:
                    eye=(project.camera-d.center)@d.rotation/d.radius
                    visible=[]
                    for mark in asset.details:
                        if mark.mark.value==value:
                            v=eye-mark.center
                            visible.append(mark.normal@v/np.linalg.norm(v))
                    if min(visible)<.09:
                        continue
                    # A grazing view can leave even a front-facing d4 mark
                    # hidden in its own recess. Resample before rendering.
                    enough = 0
                    for m in asset.details:
                        if m.mark.value == value:
                            ink = project(d.world(m.ink))
                            rim = project(d.world(m.ink + m.depth*m.normal))
                            enough += int(scoring_mask((project.h, project.w), ink, rim, m.edges).sum() > 3)
                    if enough < 2:
                        continue
                boxes.append(box)
                dice.append(d)
                break
            else:
                break
        if len(dice)==len(roll):
            return dice
    raise RuntimeError("Could not find a non-occluding tray layout")


def run(args):
    args.out.mkdir(exist_ok=False,parents=True)
    for folder in ("masks","crops","trays"):
        (args.out/folder).mkdir()
    scene,ground,cam,key=base.setup(args)
    variant = args.seed if args.diverse or args.calibrated else None
    profiles = CALIBRATED_STYLES if args.calibrated else STYLES
    assets={(s,style):build_die(s,style,variant,args.layout) for style in args.styles for s in args.sides}
    settings=dict(seed=args.seed,samples=args.samples,blender=bpy.app.version_string,
                  styles={style:profiles[style] for style in args.styles},sides=args.sides,
                  split=args.split,rigs={rig:RIGS[rig] for rig in args.rigs},
                  poses=args.poses,trays=args.trays,upright=args.upright,mask_method="projected_walls",
                  diverse=args.diverse,calibrated=args.calibrated,all_types=args.all_types,
                  layout=args.layout,
                  assets={a.obj.name:a.report for a in assets.values()})
    if args.proof_angle is not None:
        settings["proof_angle"] = args.proof_angle
    settings["backend"]=(bpy.context.preferences.addons["cycles"].preferences.compute_device_type
                         if scene.cycles.device=="GPU" else "CPU")

    def shot(out,stem,rig,dice,project,rng,exposure,lighting,empty_file=None):
        directory="trays" if empty_file else "crops"
        file=directory+"/"+stem+".png"
        mask_file="masks/"+stem+".png"
        mask=np.zeros((project.h,project.w),dtype=np.uint8)
        scene.view_settings.exposure=exposure
        scene.cycles.seed=rng.randrange(2**24)
        records=[]
        for code,d in enumerate(dice,1):
            d.asset.obj.hide_render=False
            records.append(label(d,project,mask,code))
        scene.render.filepath=str((args.out/file).resolve())
        bpy.ops.render.render(write_still=True)
        base.mask_png(args.out/mask_file,mask)
        pair_id = f"{args.seed}_{stem}"
        roll_id = pair_id if args.layout == "standard" else f"{args.layout}_{pair_id}"
        row=dict(file=file, mask=mask_file, rig=rig, roll_id=roll_id, pair_id=pair_id, layout=args.layout,
                 source="synthetic", split=args.split,width=project.w,height=project.h,
                 lens=cam.data.lens,focus=cam.data.dof.focus_distance,exposure=exposure,
                 fstop=cam.data.dof.aperture_fstop,lighting=lighting,render_seed=scene.cycles.seed,
                 camera_position=project.camera.tolist(),camera_projection=project.matrix.tolist())
        if empty_file:
            row.update(dice=records,empty_file=empty_file)
        else:
            row.update(records[0])
        out.write(json.dumps(row,separators=(",",":"))+"\n")
        out.flush()
        for d in dice:
            d.asset.obj.hide_render=True

    with (args.out/"labels.jsonl").open("w",encoding="utf-8") as labels, \
         (args.out/"scenes.jsonl").open("w",encoding="utf-8") as scenes:
        for rig in args.rigs:
            ground.active_material=tray_material(rig)
            for (sides,style),asset in assets.items():
                for i in range(args.poses):
                    for value in range(1,sides+1):
                        stem=f"{rig}_{style}_d{sides}_{i:03d}_{value:02d}"
                        rng=random.Random(f"{args.seed}:{stem}")
                        yaw=0 if args.upright else rng.uniform(-math.pi,math.pi)
                        if args.proof_angle is not None:
                            yaw = math.radians(args.proof_angle)
                        d=pose(asset,value,rng.uniform(-3,3),rng.uniform(-2,2),yaw,rng.uniform(1.27,1.54))
                        lighting=light(scene,key,rig,None if args.upright else rng,args.diverse or args.calibrated)
                        project=crop_view(scene,cam,d,rng,args.upright)
                        if args.proof_angle is not None:
                            cam.data.dof.use_dof = False
                        exposure=0 if args.upright else rng.uniform(-.63,.95 if args.diverse else .46)
                        if args.calibrated and not args.upright:
                            exposure = rng.uniform(-.28, 1.12 if style == "lemon" else .76)
                        shot(labels,stem,rig,[d],project,rng,exposure,lighting)
            if args.trays:
                lighting=light(scene,key,rig)
                project=tray_view(scene,cam,rig)
                rng=random.Random(f"{args.seed}:{rig}:trays")
                empty_file=f"trays/{rig}_empty.png"
                shot(scenes,f"{rig}_empty",rig,[],project,rng,0,lighting,empty_file)
                for i in range(args.trays):
                    count=min(len(assets),i%6+1)
                    # Distinct styles can represent multiple instances of one type.
                    if args.all_types:
                        styles = rng.sample(args.styles, len(SIDES)) if len(args.styles)>=len(SIDES) \
                                 else rng.choices(args.styles, k=len(SIDES))
                        selected = [assets[sides, style] for sides, style in zip(SIDES, styles)]
                        rng.shuffle(selected)
                    else:
                        selected=rng.sample(list(assets.values()),count)
                    roll=[(a,rng.randint(1,a.spec.sides)) for a in selected]
                    dice=scatter(roll,project,rng)
                    shot(scenes,f"{rig}_tray_{i:03d}",rig,dice,project,rng,
                         rng.uniform(-.11,.11),lighting,empty_file)
    scene.render.use_persistent_data=False
    if getattr(args,"photo_style",None):
        settings["photo_style"]=dict(calibration.PHOTO_STYLE)
        # Leave an editable, separated set in the project, even after a crop run.
        tray_view(scene,cam,args.rigs[0])
        columns=min(3,len(assets))
        rows=(len(assets)+columns-1)//columns
        for i,asset in enumerate(assets.values()):
            pose(asset,1,(i%columns-(columns-1)/2)*3.4,(i//columns-(rows-1)/2)*3.4,0,1.35)
            asset.obj.hide_render=False
        scene.render.filepath="//preview.png"
        bpy.ops.wm.save_as_mainfile(filepath=str((args.out/"matched-dice.blend").resolve()))
    (args.out/"settings.json").write_text(json.dumps(settings,indent=2),encoding="utf-8")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--sides",default="4,6,8,10,12,20")
    parser.add_argument("--styles")
    parser.add_argument("--rigs")
    parser.add_argument("--poses",type=int,default=1)
    parser.add_argument("--trays",type=int,default=6)
    parser.add_argument("--samples",type=int,default=12)
    parser.add_argument("--seed",type=int,default=413)
    parser.add_argument("--split",choices=("train","dev","test"),default="train")
    parser.add_argument("--layout", choices=("standard", "reflected", "scrambled"), default="standard",
                        help="Reassign face labels for a paired evaluation without changing printed handedness")
    parser.add_argument("--cpu",action="store_true")
    parser.add_argument("--upright",action="store_true",help="Nearly vertical, unrotated crop proofs")
    parser.add_argument("--proof-angle", type=float, help="In-focus development crops at a fixed counterclockwise angle in degrees")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--diverse", action="store_true",
                       help="Vary training fonts, engraving, pigment, lighting and framing by seed")
    modes.add_argument("--photo-style",type=Path,help="JSON finish from fit_photo.py. Also save an editable .blend.")
    modes.add_argument("--calibrated", action="store_true",
                       help="Use development profiles inspired by real d6 materials and framing")
    parser.add_argument("--all-types", action="store_true", help="One of each die on every nonempty tray")
    args=parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    if args.proof_angle is not None:
        if args.split != "dev" or not math.isfinite(args.proof_angle) or not args.poses:
            parser.error("--proof-angle requires development crops and a finite angle")
        args.upright = True
    if args.photo_style:
        from photo_style import load_style
        if args.styles or args.split=="test":
            parser.error("A photo-derived finish has its own style and belongs in train or dev.")
        sys.path.insert(0,str(HERE.parents[1]/"dice-reader/learning"))
        from capture_policy import validate_sources
        style=load_style(args.photo_style)
        validate_sources(style)
        calibration.register_photo(style)
        args.calibrated=True
        args.styles="photo"
    if min(args.poses,args.trays)<0 or args.poses+args.trays<1 or args.samples<1:
        parser.error("Provide nonnegative poses and trays with at least one output and positive samples.")
    profiles = CALIBRATED_STYLES if args.calibrated else STYLES
    args.styles = args.styles or (",".join(profiles) if args.calibrated else "ivory")
    args.rigs = args.rigs or ("carbon" if args.calibrated else "mat")
    for key,options in (("sides",SIDES),("styles",profiles),("rigs",RIGS)):
        items=[v.strip() for v in getattr(args,key).split(",")]
        if key=="sides":
            items=[int(s) if s.isdigit() else None for s in items]
        if not all(v in options for v in items) or len(items)!=len(set(items)):
            parser.error(f"Select unique {key} from {list(options)}")
        setattr(args,key,items)
    if args.diverse and not set(args.styles).issubset(TRAIN_STYLES):
        parser.error(f"Diverse materials are available for {TRAIN_STYLES}")
    if args.all_types and (not args.trays or set(args.sides) != set(SIDES)):
        parser.error("--all-types requires all six sides and a positive tray count")
    run(args)
