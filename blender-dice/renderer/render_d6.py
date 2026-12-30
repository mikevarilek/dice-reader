"""Generate labeled numbered d6 crops with Blender 5 Cycles. Run in background."""
import argparse
import json
import math
from pathlib import Path
import random
import struct
import zlib
import numpy as np
import sys

import bpy
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parents[2]
# Opposite faces sum to seven. Local glyph +Y points up after inverse rotation.
ROTATIONS = {1: (0, 0), 2: (90, 0), 3: (0, 90), 4: (0, -90), 5: (-90, 0), 6: (180, 0)}
# font, height relative to half side, edge radius, recess, six mark, resin, pigment, paint
SETS = {
    "citrus": ("arial.ttf", 1.04, .16, .033, "dot", "dafa18", "ffda23", "35bacc"),
    "pearl": ("trebuc.ttf", 1.14, .095, .056, "line", "081323", "6c90ad", "d2f5fb"),
    "orchid": ("calibri.ttf", 1.07, .12, .045, "dot", "150d25", "f2adc7", "d2f1f0"),
    "lime": ("ARIALN.TTF", 1.13, .14, .04, "none", "01643a", "d7f618", "a0b3bc"),
    "ruby": ("arialbd.ttf", .98, .085, .026, "line", "6e0010", "c11226", "ffecd2"),
    "amber": ("georgiab.ttf", 1.06, .10, .051, "dot", "a32c01", "e79529", "152b49"),
    "ivory": ("georgia.ttf", 1.08, .19, .035, "none", "eedebb", "fff5d5", "261916"),
    "ocean": ("verdana.ttf", 1.06, .13, .028, "line", "071229", "164869", "efdfb6"),
}
# texture, tint, texture repeats, light location, width, power, color, world strength
RIGS = {
    "mat": ("Carpet016", "13131b", 2, (4,-3,9), 5, 280, "edf2ff", .20),
    "hide": ("Leather037", "6c484a", 1.5, (-3,3,8), 2.5, 430, "fff4ea", .18),
    "felt": ("Fabric066", "1d1d26", 4, (2,4,8), 1.5, 560, "fffdf0", .13),
    "wood": ("Wood092", "846f64", 2, (-5,-3,8), 4, 370, "ffe6c7", .36),
}


def color(hexcode):
    return tuple((v / 255) ** 2.2 for v in bytes.fromhex(hexcode)) + (1,)


def rotation(face):
    x, y = ROTATIONS[face]
    return Matrix.Rotation(math.radians(x), 3, 'X') @ Matrix.Rotation(math.radians(y), 3, 'Y')


def material(name, tint, roughness):
    mat = bpy.data.materials.new(name)
    if not mat.node_tree:
        mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = color(tint)
    shader.inputs["Roughness"].default_value = roughness
    return mat, shader


def resin(name, primary, secondary):
    mat, bsdf = material(name, primary, .27)
    nodes, link = mat.node_tree.nodes, mat.node_tree.links.new
    veins = name in ("pearl", "amber", "ocean")
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 1.65 if veins else 1.12
    noise.inputs["Distortion"].default_value = 1.35 if veins else .26
    noise.inputs["Detail"].default_value = 4 if veins else 2
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "EASE"
    for stop, pos, tint in zip(ramp.color_ramp.elements, (.39, .62), (primary, secondary)):
        stop.position = pos
        stop.color = color(tint)
    if veins:
        ramp.color_ramp.elements.new(.54).color = color(primary)
        ramp.color_ramp.elements.new(.48).color = color(secondary)
    link(noise.outputs["Fac"], ramp.inputs["Fac"])
    link(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Metallic"].default_value = .43 if veins else .02
    bsdf.inputs["Coat Weight"].default_value = .35
    bsdf.inputs["Coat Roughness"].default_value = .18
    if name == "ruby":
        bsdf.inputs["Transmission Weight"].default_value = .62
        bsdf.inputs["IOR"].default_value = 1.49
    return mat


def activate(obj):
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def make_die(name, spec):
    font, height, radius, depth, six, primary, secondary, paint = spec
    path = Path("C:/Windows/Fonts") / font
    if not path.is_file():
        raise FileNotFoundError(path)
    font_data = bpy.data.fonts.load(str(path), check_existing=True)
    bpy.ops.mesh.primitive_cube_add()
    die = bpy.context.object
    die.name = name
    bevel = die.modifiers.new("Mould rounding", 'BEVEL')
    bevel.width, bevel.segments, bevel.harden_normals = radius, 8, True
    for poly in die.data.polygons:
        poly.use_smooth = True
    bpy.ops.object.modifier_apply(modifier=bevel.name)
    body = resin(name, primary, secondary)
    ink = material(name + "_paint", paint, .48)[0]
    wall = material(name + "_recess", "25212a", .65)[0]
    for m in (body, ink, wall):
        die.data.materials.append(m)
    cutters = []
    for face in ROTATIONS:
        bpy.ops.object.text_add()
        glyph = bpy.context.object
        glyph.data.body = str(face)
        glyph.data.font = font_data
        glyph.data.extrude = .12
        glyph.data.resolution_u = 8
        bpy.ops.object.convert(target="MESH")
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.mesh.remove_doubles(threshold=.00001)
        bpy.ops.mesh.normals_make_consistent(inside=False)
        bpy.ops.object.mode_set(mode="OBJECT")
        # Center on the actual outline, independent of the font baseline.
        verts = glyph.data.vertices
        mid = (Vector(glyph.bound_box[0]) + Vector(glyph.bound_box[6])) / 2
        scale = height / glyph.dimensions.y
        for v in verts:
            p = v.co - mid
            v.co = (p.x * scale, p.y * scale, 1-depth if p.z < 0 else 1.1)
        glyph.data.update()
        pieces = [glyph]
        if face == 6 and six != "none":
            if six == "dot":
                bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=.070, depth=.1+depth,
                    location=(.60, -.42, 1+(.1-depth)/2))
            else:
                bpy.ops.mesh.primitive_cube_add(location=(0, -height*.5-.118, 1+(.1-depth)/2),
                    scale=(.33, .043, (.1+depth)/2))
            pieces.append(bpy.context.object)
        for obj in pieces:
            obj.matrix_world = rotation(face).to_4x4() @ obj.matrix_world
            cutters.append(obj)
    activate(cutters[0])
    for obj in cutters:
        obj.select_set(True)
    bpy.ops.object.join()
    cutter = bpy.context.object
    activate(die)
    mod = die.modifiers.new("Engrave", 'BOOLEAN')
    mod.operation, mod.solver, mod.object = "DIFFERENCE", "EXACT", cutter
    bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.data.objects.remove(cutter, do_unlink=True)
    # Cut bottoms get paint, vertical walls stay dark. Exclude the rounded rim.
    marks = {f: set() for f in ROTATIONS}
    for poly in die.data.polygons:
        # Keep the large planar faces flat across boolean triangulation.
        poly.use_smooth = max(map(abs, poly.normal)) < .99999
        p = poly.center
        face = max(ROTATIONS, key=lambda f: p.dot(rotation(f).col[2]))
        local = rotation(face).transposed() @ p
        if max(abs(local.x), abs(local.y)) > 1-radius+.001:
            continue
        if abs(local.z - (1-depth)) < .0001:
            poly.material_index = 1
            marks[face].update(poly.vertices)
        elif 1-depth < local.z < .9999:
            poly.material_index = 2
    if not all(marks.values()):
        raise RuntimeError(f"Missing engraving on {name}: {list(map(len, marks.values()))}")
    print("Engraved", name, list(map(len, marks.values())), flush=True)
    # Extract outer and inner contours of painted regions for accurate masks.
    outlines = {f: set() for f in ROTATIONS}
    for poly in die.data.polygons:
        if poly.material_index == 1:
            face = max(ROTATIONS, key=lambda f: poly.center.dot(rotation(f).col[2]))
            outlines[face].symmetric_difference_update(poly.edge_keys)
    return die, outlines


def surface_map(texture, channel):
    """Locate the same local scan for the cube and mixed-dice renderers."""
    stem = texture + "_2K-PNG"
    path = ROOT / "assets" / "surfaces" / stem / f"{stem}_{channel}.png"
    if not path.is_file():
        raise FileNotFoundError(f"Missing tabletop map {path}. See assets/surfaces/README.md")
    return str(path)


def tray(key):
    texture, tint, repeat = RIGS[key][:3]
    mat, bsdf = material(key, tint, .48 if key == "hide" else .85)
    nodes, link = mat.node_tree.nodes, mat.node_tree.links.new
    uv = nodes.new("ShaderNodeTexCoord")
    mapping = nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (repeat, repeat, 1)
    link(uv.outputs["UV"], mapping.inputs["Vector"])
    def image(kind):
        node = nodes.new("ShaderNodeTexImage")
        node.image = bpy.data.images.load(surface_map(texture, kind), check_existing=True)
        if kind != "Color":
            node.image.colorspace_settings.name = "Non-Color"
        link(mapping.outputs["Vector"], node.inputs["Vector"])
        return node.outputs["Color"]
    mix = nodes.new("ShaderNodeMixRGB")
    mix.blend_type = 'MULTIPLY'
    mix.inputs[0].default_value = .73
    mix.inputs[1].default_value = color(tint)
    link(image("Color"), mix.inputs[2])
    link(mix.outputs[0], bsdf.inputs["Base Color"])
    normal = nodes.new("ShaderNodeNormalMap")
    normal.inputs["Strength"].default_value = .85 if key == "hide" else .4
    link(image("NormalGL"), normal.inputs["Color"])
    link(normal.outputs[0], bsdf.inputs["Normal"])
    return mat


def setup(args):
    if not bpy.app.background or bpy.data.filepath:
        raise RuntimeError("Use background factory startup without a blend file.")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = args.samples
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 5
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.sample_clamp_indirect = 3.0
    scene.render.use_persistent_data = True
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.compression = 12
    scene.view_settings.view_transform = "Standard"
    if not args.cpu:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for backend in ("CUDA", "OPTIX", "HIP", "METAL"):
            if backend not in {t[0] for t in prefs.get_device_types(bpy.context)}:
                continue
            devices = prefs.get_devices_for_type(backend)
            if any(d.type == backend for d in devices):
                prefs.compute_device_type = backend
                for d in devices:
                    d.use = d.type == backend
                scene.cycles.device = "GPU"
                break
    scene.world = bpy.data.worlds.new("Room")
    if not scene.world.node_tree:
        scene.world.use_nodes = True
    bpy.ops.mesh.primitive_plane_add(size=36)
    ground = bpy.context.object
    bpy.ops.object.camera_add()
    cam = scene.camera = bpy.context.object
    bpy.ops.object.light_add(type='AREA')
    key = bpy.context.object
    key.data.shape = 'DISK'
    return scene, ground, cam, key


def aim(obj, at):
    obj.rotation_euler = (Vector(at) - obj.location).to_track_quat('-Z','Y').to_euler()


def mask_png(path, mask):
    # A plain 8-bit label image avoids display transforms on training targets.
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag+data))
    h, w = mask.shape
    raw = b"".join(b"\0" + row.tobytes() for row in mask)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w,h,8,0,0,0,0))
                     + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def raster(mask, edges, code):
    # Even-odd scanline fill preserves the counters in 4 and 6.
    a, b = edges[:,0], edges[:,1]
    for row in range(max(0, int(edges[:,:,1].min())), min(len(mask), int(edges[:,:,1].max())+1)):
        y = row + .5
        active = (a[:,1] > y) != (b[:,1] > y)
        start, end = a[active], b[active]
        t = (y-start[:,1]) / (end[:,1]-start[:,1])
        xs = np.sort(start[:,0] + (end[:,0]-start[:,0]) * t)
        for x0, x1 in np.ceil(xs - .5).astype(int).reshape(-1,2):
            mask[row, x0:x1] = code


def box(points):
    return [*points.min(axis=0).round(3).tolist(), *np.ptp(points, axis=0).round(3).tolist()]


def label(scene, cam, die, outlines, face, mask, code):
    width, height = scene.render.resolution_x, scene.render.resolution_y
    project = cam.calc_matrix_camera(bpy.context.evaluated_depsgraph_get(), x=width, y=height)
    matrix = np.array(project @ cam.matrix_world.inverted() @ die.matrix_world)
    def pixels(vertices):
        clip = vertices @ matrix[:, :3].T + matrix[:, 3]
        ndc = clip[:, :2] / clip[:, 3:]
        return (ndc * [1,-1] + 1) * [width/2, height/2]
    vertices = np.empty(len(die.data.vertices)*3, dtype=np.float32)
    die.data.vertices.foreach_get("co", vertices)
    projected = pixels(vertices.reshape(-1,3))
    if projected.min() < 2 or (projected > [width-2, height-2]).any():
        return None
    corners = np.array([rotation(face) @ Vector((x,y,1)) for x,y in
                        ((-1,1),(1,1),(1,-1),(-1,-1))])
    top = pixels(corners)
    if top.min() < 0 or (top > [width,height]).any():
        return None
    edges = projected[np.array(sorted(outlines[face]))]
    raster(mask, edges, code)
    return dict(dice_type="d6", value=face, style=die.name, mask_id=code,
                die_xywh=box(projected), mark_xywh=box(edges.reshape(-1,2)),
                top_corners=top.round(3).tolist())


def position(die, face, x, y, yaw):
    die.matrix_world = (Matrix.Translation((x,y,1)) @ Matrix.Rotation(yaw,4,'Z')
                        @ rotation(face).transposed().to_4x4())


def scatter(rng, count):
    # Circumscribed cube footprints stay separate. Retry the layout as a
    # whole so the last die isn't forced into an occupied corner.
    for _ in range(100):
        placed = []
        for _ in range(400):
            point = (rng.uniform(-4.55,4.55), rng.uniform(-2.55,2.55))
            if all(math.dist(point, p) > 3.08 for p in placed):
                placed.append(point)
                if len(placed) == count:
                    return placed
    raise RuntimeError("Cannot fit dice on tray")


def run(args):
    args.out.mkdir(exist_ok=False, parents=True)
    for folder in ("masks","crops","trays"):
        (args.out / folder).mkdir()
    scene, ground, cam, key = setup(args)
    dies = {name:make_die(name, spec) for name, spec in list(SETS.items())[:args.styles]}
    for die, marks in dies.values():
        die.hide_render = True
    settings = dict(seed=args.seed, samples=args.samples, blender=bpy.app.version_string,
                    styles={name:SETS[name] for name in dies}, rigs={}, poses=args.poses, trays=args.trays)
    settings["backend"] = (bpy.context.preferences.addons["cycles"].preferences.compute_device_type
                           if scene.cycles.device == "GPU" else "CPU")
    with (args.out/"labels.jsonl").open("w", encoding="utf-8") as labels, \
         (args.out/"scenes.jsonl").open("w", encoding="utf-8") as scenes:
        for rig, profile in list(RIGS.items())[:args.rigs]:
            rng = random.Random(f"{args.seed}:{rig}:capture")
            layout = random.Random(f"{args.seed}:{rig}")
            ground.active_material = tray(rig)
            _, _, _, loc, width, power, tint, ambient = profile
            key.location = loc
            key.data.size, key.data.energy, key.data.color = width, power, color(tint)[:3]
            aim(key, (0,0,1))
            scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = ambient
            scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (1,1,1,1)
            tilt = {"mat":0.12,"felt":0.25,"hide":0.07,"wood":0.31}[rig]
            cam.location = (0,-tilt*15,16)
            aim(cam, (0,0,1))
            cam.data.dof.use_dof = True
            cam.data.dof.aperture_fstop = .38
            settings["rigs"][rig] = dict(profile=profile, camera=list(cam.location))

            def shot(stem, items, tray_frame=False):
                # An item is a distinct physical die, never placed twice in a scene.
                w,h = (960,640) if tray_frame else (320,320)
                scene.render.resolution_x, scene.render.resolution_y = w,h
                cam.data.lens = 32 if tray_frame else rng.uniform(86,117)
                cam.data.dof.focus_distance = (cam.location-Vector((0,0,2))).length + rng.uniform(-2.7,2.7)
                scene.view_settings.exposure = rng.uniform(-.85,.52)
                scene.cycles.seed = rng.randrange(2**24)
                mask = np.zeros((h,w), dtype=np.uint8)
                records = []
                for code, (style, face, point) in enumerate(items, 1):
                    die, outlines = dies[style]
                    die.hide_render = False
                    yaw = rng.uniform(-math.pi, math.pi)
                    for attempt in range(100):
                        x,y = point if point else (rng.gauss(0,.62), rng.gauss(0,.62))
                        position(die, face, x, y, yaw)
                        bpy.context.view_layer.update()
                        rec = label(scene, cam, die, outlines, face, mask, code)
                        if rec:
                            break
                        if point:
                            raise ValueError(f"Clipped tray placement {point}")
                    if not rec:
                        raise ValueError("Cannot frame die")
                    records.append(dict(rec, position=[x,y], yaw=yaw))
                file = ("trays/" if tray_frame else "crops/") + stem + ".png"
                target = "masks/" + stem + ".png"
                scene.render.filepath = str((args.out / file).resolve())
                bpy.ops.render.render(write_still=True)
                mask_png(args.out / target, mask)
                row = dict(file=file, mask=target, rig=rig, roll_id=stem, source="synthetic",
                           split="train", lens=cam.data.lens, focus=cam.data.dof.focus_distance,
                           exposure=scene.view_settings.exposure, render_seed=scene.cycles.seed)
                if tray_frame:
                    scenes.write(json.dumps(dict(row, dice=records))+"\n")
                else:
                    labels.write(json.dumps(dict(row, **records[0]))+"\n")
                for style, _, _ in items:
                    dies[style][0].hide_render = True

            for style in dies:
                for pose in range(args.poses):
                    faces = list(ROTATIONS)
                    rng.shuffle(faces)
                    for face in faces:
                        shot(f"{rig}_{style}_{pose:03d}_{face}", [(style,face,None)])
            if args.trays:
                rng = random.Random(f"{args.seed}:{rig}:tray")
                shot(f"{rig}_empty", [], True)
                for i in range(args.trays):
                    count = min(len(dies), 2+i%5)
                    points = scatter(layout, count)
                    items = [(style, rng.randint(1,6), point)
                             for style,point in zip(rng.sample(list(dies),count), points)]
                    shot(f"{rig}_tray_{i:03d}", items, True)
    scene.render.use_persistent_data = False
    (args.out / "settings.json").write_text(json.dumps(settings, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--styles", type=int, choices=range(1,len(SETS)+1), default=len(SETS))
    parser.add_argument("--rigs", type=int, choices=range(1,len(RIGS)+1), default=len(RIGS))
    parser.add_argument("--poses", type=int, default=1)
    parser.add_argument("--trays", type=int, default=5)
    parser.add_argument("--seed", type=int, default=413)
    parser.add_argument("--samples", type=int, default=12)
    parser.add_argument("--cpu", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    if args.poses < 1 or args.samples < 1 or args.trays < 0:
        parser.error("Poses and samples must be positive and trays must be nonnegative.")
    run(args)
