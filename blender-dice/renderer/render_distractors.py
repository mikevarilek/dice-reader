"""Render local false-read challenges and untouched controls in Blender 5."""
import argparse
from dataclasses import replace
from functools import lru_cache
import json
import math
from pathlib import Path
import random
import sys

import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_polyhedra as pc
from mark_masks import scoring_mask


# The positive controls distinguish selectivity from rejecting everything.
REASONS = {
    "coin": "An embossed token has a number but is not a die.",
    "pencil": "Only a pencil is present.",
    "object": "A keycap resembles a numbered cube.",
    "hand": "Fingers obstruct the scoring paint.",
    "clutter": "A foreign object covers the scoring paint.",
    "clipped": "The die and reading region run outside the frame.",
    "touching": "Two contacting dice were presented to a one-die reader.",
    "control": "One unobstructed settled die.",
}
TRAIN_CASES = {case: why for case, why in REASONS.items() if case != "control"}
TRAIN_CASES.update({
    "chip": "A striped poker chip is lying flat.",
    "ball": "A spherical counter, sometimes with a number, is not a die.",
    "tile": "The printed number belongs to a flat game tile.",
    "token": "A polygonal token carries a printed number.",
})
SPLITS = {
    "dev": (("mat", "gray"), ("citrus", "ivory")),
    "test": (("slate",), ("ruby", "pearl")),
    "train": (("hide", "felt"), ("amber", "orchid")),
}


def matrix(x=0., y=0., z=0., yaw=0.):
    return Matrix.Translation((x, y, z)) @ Matrix.Rotation(yaw, 4, "Z")


@lru_cache(maxsize=128)
def material(color, metal=False):
    mat, shader = pc.base.material(color, color, .33 if metal else .53)
    shader.inputs["Metallic"].default_value = .8 if metal else .01
    return mat


class Props:
    """One assembly in a local frame. All parts are made from scratch."""

    def __init__(self, transform):
        self.transform = transform
        self.objects = []

    def part(self, name, vertices, faces, color, basis=None, metal=False, smooth=False):
        obj = pc.object_from_mesh(name, np.asarray(vertices), faces)
        obj.matrix_world = self.transform if basis is None else self.transform @ basis
        obj.data.materials.append(material(color, metal))
        if smooth:
            for face in obj.data.polygons:
                face.use_smooth = True
        self.objects.append(obj)
        return obj

    def box(self, name, center, size, color, rounding=0., basis=None):
        v = np.array([(x, y, z) for z in (-1, 1) for y in (-1, 1) for x in (-1, 1)])
        faces = [(4, 5, 7, 6), (0, 1, 5, 4), (1, 3, 7, 5),
                 (2, 6, 7, 3), (0, 4, 6, 2), (0, 2, 3, 1)]
        obj = self.part(name, center + v*np.asarray(size)/2, faces, color, basis)
        if rounding:
            pc.base.activate(obj)
            bevel = obj.modifiers.new("Rounded edges", "BEVEL")
            bevel.width = rounding
            bevel.segments = 5
            bevel.harden_normals = True
            bpy.ops.object.modifier_apply(modifier=bevel.name)
        return obj

    def lathe(self, name, rings, color, basis=None, metal=False, segments=72):
        """Solid of revolution from a radius-height profile in ascending order."""
        v = [(r*math.cos(t), r*math.sin(t), z)
             for r, z in rings for t in np.arange(segments)*math.tau/segments]
        n = segments
        faces = [tuple(reversed(range(n))), tuple(range(len(v)-n, len(v)))]
        for i in range(len(rings)-1):
            for j in range(n):
                a, b = i*n+j, i*n+(j+1)%n
                faces.append((a, b, b+n, a+n))
        return self.part(name, v, faces, color, basis, metal)

    def legend(self, token, font, height, z, color, metal=False):
        v, faces = pc.glyph_mesh(font, token)
        v = v * [height, height, .009]
        v[:, 2] += z + .008
        self.part("Raised legend", v, faces, color, metal=metal)

    def clear(self):
        for obj in self.objects:
            mesh = obj.data
            bpy.data.objects.remove(obj, do_unlink=True)
            bpy.data.meshes.remove(mesh)
        self.objects.clear()


def coin(props, rng, split):
    color, high = rng.choice({
        "dev": [("b69c57", "dbbe7d"), ("a2a4ae", "e5e6e8")],
        "test": [("a55738", "e59162"), ("716844", "d3c398")],
        "train": [("c29a5b", "f5de94"), ("74727c", "d3dce6"), ("936749", "ecd7b1"),
                  ("647677", "c5f5da"), ("aba490", "4c5445"), ("d28c55", "57362d")],
    }[split])
    r = rng.uniform(.72, 1.23)
    h = rng.uniform(.12, .22)
    props.lathe("Token rim", [(r-.04, 0), (r, .025), (r, h-.022),
                              (r-.025, h), (r-.065, h), (r-.083, h-.03)], color, metal=True)
    token = str(rng.randrange(1, 21)) if split == "train" else rng.choice(["1", "2", "5", "10", "20"])
    font = rng.choice(["tahoma.ttf", "trebucbd.ttf"]) if split == "train" else (
        "timesbd.ttf" if split == "test" else "arialbd.ttf")
    props.legend(token, font,
                 r*(.8 if len(token)>1 else 1.15), h-.03, high, True)
    for t in np.arange(24)*math.tau/24:
        props.lathe("Rim bead", [(.024, h-.031), (.015, h-.016)], high,
                    matrix(r*.79*math.cos(t), r*.79*math.sin(t)), True, segments=8)
    return dict(prop="token", text=token, color=color)


def pencil(props, rng, split):
    color = rng.choice({"dev": ["bd341b", "ecb51a", "146147"], "test": ["1646ad", "ec7229"],
                        "train": ["c575b6", "fdce32", "117d78", "313133"]}[split])
    r, half = rng.uniform(.16, .27), rng.uniform(2.05, 3.12)
    axis = matrix(z=r+.002) @ Matrix.Rotation(math.pi/2, 4, "Y")
    props.lathe("Lacquer", [(r, -half), (r, half)], color, axis, segments=12)
    props.lathe("Cedar", [(r, half), (.044, half+.67)], "e1bd86", axis, segments=12)
    props.lathe("Graphite", [(.044, half+.67), (.004, half+.82)], "25262b", axis)
    props.lathe("Ferrule", [(r, -half-.46), (r, -half)], "c6bfb6", axis, True)
    for dz in (.07, .10, .35, .38):
        props.lathe("Ferrule groove", [(r+.002, -half-dz), (r+.002, -half-dz+.015)],
                    "66635f", axis, True)
    props.lathe("Eraser", [(r*.7, -half-.82), (r*.93, -half-.76), (r*.93, -half-.46)],
                "da9180", axis)
    return dict(prop="pencil", color=color)


def keycap(props, rng, split):
    color, ink = rng.choice({
        "dev": [("242531", "e7e6e3"), ("dbd9c8", "231e1f")],
        "test": [("563f69", "ffffea"), ("33748a", "d2f4ff")],
        "train": [("873729", "ffebc5"), ("111218", "ccf6db"), ("b4bcc6", "191726"),
                  ("f6f5fb", "503c3e"), ("43573e", "e7f3b9"), ("e5d379", "582622")],
    }[split])
    r, h = rng.uniform(.71, 1.02), rng.uniform(.53, .88)
    props.box("Key base", (0, 0, h*.13), (r*2, r*2, h*.26), color, .07)
    props.box("Key", (0, 0, h*.59), (r*1.89, r*1.89, h*.82), color, .16)
    token = str(rng.randrange(10))
    font = rng.choice(["calibrib.ttf", "trebuc.ttf", "arial.ttf"]) if split == "train" else (
        "consola.ttf" if split == "test" else "segoeui.ttf")
    props.legend(token, font, r*.94, h, ink)
    return dict(prop="keycap", text=token, color=color)


def clutter(props, rng, split):
    # A flat eraser resting on the horizontal face of a die.
    length = rng.uniform(1.72, 2.58)
    color = rng.choice({"dev": ["be4e54", "2e569c", "17856e"], "test": ["7e55a6", "ec822a"],
                        "train": ["cfa031", "3197c6", "506154", "8b3265"]}[split])
    props.box("Eraser", (0, 0, .19), (length, 1.02, .38), "f1e8df", .08)
    props.box("Sleeve", (-length*.04, 0, .195), (length*.52, 1.04, .39), color, .04)
    for x in (-.24, .16):
        props.box("Print", (x*length, 0, .392), (.054, 1.0, .005), "f4e4da")
    return dict(prop="eraser", color=color)



def hand(props, rng, split):
    """A partial hand reaching into frame with three visible fingertips.

    Swept, tapered rings allow staggered knuckles and a curved nail bed.
    This is a geometric occluder, with limited anatomical detail.
    """
    skin, nail = rng.choice({"dev": [("ae7152", "d99483"), ("e8b08f", "e6ae9f")],
                             "test": [("835541", "c17e68"), ("ce8f6a", "db9585")],
                             "train": [("d28b61", "ffa98d"), ("986144", "c9867a"),
                                       ("eac3a1", "e8a695")]}[split])

    def sweep(name, rings, color, n=24):
        # Cross sections are perpendicular to the finger direction (+Y).
        vertices = [(x+rx*math.cos(t), y, z+rz*math.sin(t))
                    for x, y, z, rx, rz in rings for t in np.arange(n)*math.tau/n]
        faces = [tuple(range(n)), tuple(reversed(range(len(vertices)-n, len(vertices))))]
        for j in range(len(rings)-1):
            for i in range(n):
                a, b = j*n+i, j*n+(i+1)%n
                faces.append((a, a+n, b+n, b))
        props.part(name, vertices, faces, color, smooth=True)

    sign = rng.choice((-1., 1.))
    for i, (length, width, splay) in enumerate([(1.33, .69, 0), (.38, .65, .20), (-.96, .60, .26)]):
        x = sign*i*1.42
        tip = length + rng.uniform(-.12, .12)
        # distance below tip, elevation, radius across and in depth
        profile = [(-14., 1.1, 1.32, 1.08), (-8., .94, 1.12, 1.01), (-5.9, .63, 1.05, .93),
                   (-4.5, .41, .99, .93), (-4.0, .39, 1.05, .99),
                   (-3.7, .37, 1., .96), (-2.55, .18, .91, .86),
                   (-2.05, .09, .95, .88), (-1.94, .09, .93, .86),
                   (-1.87, .08, .94, .88), (-1.36, .02, .92, .79),
                   (-.72, .0, .90, .72), (-.37, .0, .80, .64),
                   (-.14, .0, .58, .46), (-.04, .0, .33, .29),
                   (0., .0, .085, .08)]
        sweep("Finger", [(x + sign*splay*(1+y/8), tip+y, z, width*rx, width*rz)
                         for y, z, rx, rz in profile], skin)
        nail_profile = [(-1.41, .75, .06), (-1.34, .75, .33), (-1.15, .744, .55),
                        (-.70, .70, .63), (-.38, .65, .59), (-.22, .59, .42),
                        (-.19, .56, .07)]
        sweep("Nail", [(x+sign*splay*(1+y/8), tip+y, width*z, width*r, .066)
                       for y, z, r in nail_profile], nail)
    return dict(prop="fingers", color=skin)


def counter(props, rng, case):
    """Training-only solids, from broad numbered chips to spherical counters."""
    color, ink = rng.choice([("881926", "f2dbad"), ("2e517c", "fff7db"),
                             ("256758", "e7eed0"), ("dbe7d8", "301f33"),
                             ("232431", "d0ceef"), ("e58520", "161a2d")])
    r = rng.uniform(.75, 1.32)
    h = rng.uniform(.15, .44)
    text = str(rng.randint(1, 20))
    font = rng.choice(("tahomabd.ttf", "calibrib.ttf", "timesbd.ttf", "segoeui.ttf"))
    if case == "ball":
        numbered = rng.random() < .68
        angles = np.linspace(.04, math.pi-(.55 if numbered else .04), 40)
        profile = [(r*math.sin(t), r*(1-math.cos(t))) for t in angles]
        body = props.lathe("Counter", profile, color)
        for polygon in body.data.polygons:
            polygon.use_smooth = len(polygon.vertices) == 4
        if numbered:
            z = profile[-1][1]
            props.lathe("Panel", [(.50*r, z), (.49*r, z+.012)], "fbefce")
            props.legend(text, font, r*(.58 if len(text)==1 else .44), z+.012, "171926")
        else:
            text = ""
    elif case == "chip":
        props.lathe("Chip", [(r-.035, 0), (r, .03), (r, h-.03), (r-.035, h)], color)
        for angle in np.arange(8)*math.tau/8:
            props.box("Edge spot", (.84*r, 0, h+.002), (.22*r, .25*r, .006),
                      ink, basis=matrix(yaw=angle))
        props.lathe("Medallion", [(.68*r, h), (.66*r, h+.012)], ink)
        props.legend(text, font, r*(.79 if len(text)==1 else .61), h+.012, color)
    elif case == "tile":
        text = str(rng.randrange(10))
        props.box("Tile", (0, 0, h/2), (r*1.56, r*2.14, h), color, .052)
        props.legend(text, font, r*rng.uniform(.73, 1.26), h, ink)
    else:
        sides = rng.choice([5, 6, 8])
        props.lathe("Token", [(r-.04, 0), (r, .04), (r, h-.04), (r-.04, h)],
                    color, segments=sides)
        props.legend(text, font, r*(.98 if len(text)==1 else .71), h, ink)
    return dict(prop=case, text=text, color=color)


def prop_tree(objects):
    """World-space first hits for scoring-paint visibility."""
    if not objects:
        return None
    vertices, faces = [], []
    for obj in objects:
        offset = len(vertices)
        vertices.extend(obj.matrix_world @ vertex.co for vertex in obj.data.vertices)
        faces.extend(tuple(offset+i for i in face.vertices) for face in obj.data.polygons)
    return BVHTree.FromPolygons(vertices, faces)


def clip_box(box, project):
    x, y, w, h = box
    a, b = max(x, 0.), max(y, 0.)
    r, s = min(x+w, float(project.w)), min(y+h, float(project.h))
    return [a, b, round(r-a, 3), round(s-b, 3)] if r>a and s>b else [0., 0., 0., 0.]


def annotate(die, project, tree, mask, code, readable):
    """Use the same post-wall mask as render_polyhedra, clipping and tracing props."""
    full = pc.base.box(project(die.world(die.asset.shell)))
    ink_corners = []
    before, after = 0, 0
    for detail in die.asset.details:
        if detail.mark.value != die.value:
            continue
        floor_world = die.world(detail.ink)
        floor = project(floor_world)
        rim = project(die.world(detail.ink + detail.normal*detail.depth))
        ink_corners.append(floor)
        bounds = np.vstack([floor, rim])
        offset = np.floor(bounds.min(axis=0)).astype(int)-1
        size = np.ceil(bounds.max(axis=0)).astype(int) - offset + 1
        visible = scoring_mask(tuple(size[::-1]), floor-offset, rim-offset, detail.edges)
        rows, cols = np.nonzero(visible)
        x, y = cols+offset[0], rows+offset[1]
        before += len(x)
        keep = (x>=0) & (x<project.w) & (y>=0) & (y<project.h)
        x, y = x[keep], y[keep]
        if tree:
            # Back-project pixel centers to the paint plane. Only intersections
            # between the camera and that point can obscure this inscription.
            ndc = np.column_stack([(x+.5)*2/project.w-1, 1-(y+.5)*2/project.h,
                                   np.zeros(len(x)), np.ones(len(x))])
            world = ndc @ np.linalg.inv(project.matrix).T
            cam = Vector(project.camera)
            rays = world[:, :3]/world[:, 3:] - project.camera
            rays /= np.linalg.norm(rays, axis=1, keepdims=True)
            normal = die.rotation @ detail.normal
            distances = ((floor_world[0]-project.camera) @ normal) / (rays @ normal)
            keep = np.array([tree.ray_cast(cam, Vector(ray), distance)[0] is None
                             for ray, distance in zip(rays, distances)], dtype=bool)
            x, y = x[keep], y[keep]
        if mask[y, x].any():
            raise ValueError("Scoring regions overlap")
        mask[y, x] = code
        after += len(x)
    if not before:
        raise ValueError("No reference paint")
    value = die.value
    ink = pc.base.box(np.vstack(ink_corners))
    return dict(dice_type=f"d{die.asset.spec.sides}", style=die.asset.style,
                value=value, text="0" if value == 10 and die.asset.spec.sides == 10 else str(value),
                readable=readable, die_xywh=clip_box(full, project), full_die_xywh=full,
                mark_xywh=clip_box(ink, project), full_mark_xywh=ink, mask_id=code,
                unobstructed_pixels=before, visible_pixels=after,
                visible_fraction=round(after/before, 6),
                center=die.center.tolist(), rotation=die.rotation.tolist(),
                yaw=die.yaw, radius=die.radius)


def place_clipped(asset, value, radius, yaw, project, rng):
    """Shift a die until the center of its scoring marks lies just off-camera."""
    pos = [rng.uniform(-3., 3.), rng.uniform(-1.9, 1.9)]
    axis = rng.randrange(2)
    limit = (project.w, project.h)[axis]
    pivot = np.mean([d.center for d in asset.details if d.mark.value == value], axis=0)
    edge = rng.uniform(19., 32.)
    target = rng.choice([-edge, limit+edge])
    for _ in range(3):
        d = pc.pose(asset, value, *pos, yaw, radius)
        delta = np.eye(3)[axis]
        p = d.world(pivot)
        a, b = project(np.array([p, p+delta]))[:, axis]
        pos[axis] += (target-a)/(b-a)
    return pc.pose(asset, value, *pos, yaw, radius)


def layout(case, index, split, assets, project, rng):
    """Keep distinct object families and materials for each split."""
    test = split == "test"
    style = rng.choice(SPLITS[split][1])
    x, y, angle = rng.uniform(-3.4, 3.4), rng.uniform(-1.95, 1.95), rng.uniform(-math.pi, math.pi)
    if case in ("pencil", "hand"):
        x, y = x*.64, y*.58
    if case == "hand":
        angle = rng.uniform(-.67, .67)
    if case in ("chip", "ball", "tile", "token"):
        props = Props(matrix(x, y, yaw=angle))
        return [], props, counter(props, rng, case)
    if case in ("coin", "pencil", "object"):
        props = Props(matrix(x, y, yaw=angle))
        generator = {"coin": coin, "pencil": pencil, "object": keycap}[case]
        return [], props, generator(props, rng, split)

    # Most occluders need a horizontal supporting face.
    sides = pc.SIDES if case in ("clipped", "control") else pc.SIDES[1:]
    n = sides[(index + (3 if test else 0)) % len(sides)]
    radius = rng.uniform(1.29, 1.53)
    yaw = rng.uniform(-math.pi, math.pi)
    props, info = Props(matrix()), {}
    if case == "touching":
        # Same side length and shared yaw put the two vertical cube faces in
        # contact. A second object is needed even for the very same material.
        half = radius/math.sqrt(3)
        dice = []
        for i, sign in enumerate((-1., 1.)):
            asset = assets[6, style, i]
            a = yaw + rng.randrange(4)*math.pi/2
            dice.append(pc.pose(asset, rng.randint(1, 6),
                                x+sign*half*math.cos(yaw), y+sign*half*math.sin(yaw), a, radius))
        return dice, props, info

    asset = assets[n, style, 0]
    value = rng.randint(1, n)
    if case == "clipped":
        die = place_clipped(asset, value, radius, yaw, project, rng)
    else:
        die = pc.pose(asset, value, x, y, yaw, radius)
    if case in ("hand", "clutter"):
        height = die.world(asset.shell)[:, 2].max()
        props = Props(matrix(x, y, height + (.81 if case == "hand" else .001), angle))
        info = (hand if case == "hand" else clutter)(props, rng, split)
    return [die], props, info


def generate_split(scene, ground, cam, key, args, split, count):
    out = args.out/split
    for name in ("trays", "masks"):
        (out/name).mkdir(parents=True)
    rigs, styles = SPLITS[split]
    cases = TRAIN_CASES if split == "train" else REASONS
    assets = {(n, style, 0): pc.build_die(n, style, args.seed)
              for style in styles for n in pc.SIDES}
    for style in styles:
        cube = assets[6, style, 0]
        second = cube.obj.copy()
        bpy.context.collection.objects.link(second)
        assets[6, style, 1] = replace(cube, obj=second)

    def shot(case, rig, index, project, empty, lighting):
        stem = f"{split}_{rig}_{case}_{index:03d}"
        rng = random.Random(f"{args.seed}:{stem}")
        path, mask_path = f"trays/{stem}.png", f"masks/{stem}.png"
        is_empty = case == "empty"
        readable = case in ("control", "touching")
        mask = np.zeros((project.h, project.w), dtype=np.uint8)
        for attempt in range(24):
            mask.fill(0)
            if is_empty:
                dice, props, info = [], Props(matrix()), {}
            else:
                dice, props, info = layout(case, index, split, assets, project, rng)
            bpy.context.view_layer.update()
            tree = prop_tree(props.objects) if dice else None
            labels = [annotate(d, project, tree, mask, i, readable)
                      for i, d in enumerate(dice, 1)]
            if all((d["visible_fraction"] == 1. if readable else d["visible_fraction"] <= .25)
                   and min(d["die_xywh"][2:]) >= 34. for d in labels):
                break
            props.clear()
        else:
            raise RuntimeError(f"Could not satisfy intended occlusion for {stem}")

        for d in dice:
            d.asset.obj.hide_render = False
        scene.view_settings.exposure = 0 if is_empty else rng.uniform(-.095, .095)
        scene.cycles.seed = rng.randrange(2**24)
        scene.render.filepath = str((out/path).resolve())
        bpy.ops.render.render(write_still=True)
        pc.base.mask_png(out/mask_path, mask)
        for d in dice:
            d.asset.obj.hide_render = True
        props.clear()
        row = dict(file=path, mask=mask_path, empty_file=empty or path,
                   challenge=case, reject_roll=case != "control",
                   reason=cases.get(case, "Empty reference."), prop=info,
                   expected_count=0 if is_empty else 1, physical_count=len(labels),
                   source="synthetic", split=split, roll_id=f"{args.seed}_{stem}", rig=rig,
                   width=project.w, height=project.h, dice=labels,
                   camera_projection=project.matrix.tolist(), camera_position=project.camera.tolist(),
                   lighting=lighting, exposure=scene.view_settings.exposure, render_seed=scene.cycles.seed)
        rows.write(json.dumps(row, separators=(",", ":")) + "\n")
        rows.flush()
        return path

    with (out/"scenes.jsonl").open("x", encoding="utf-8") as rows:
        for rig_index, rig in enumerate(rigs):
            ground.active_material = pc.tray_material(rig)
            project = pc.tray_view(scene, cam, rig)
            lighting = pc.light(scene, key, rig)
            empty = shot("empty", rig, 0, project, None, lighting)
            for case in cases:
                for i in range(rig_index, count, len(rigs)):
                    shot(case, rig, i, project, empty, lighting)
    stats = dict(seed=args.seed, samples=args.samples, split=split,
                 rigs=rigs, styles=styles, per_category=count, categories=cases,
                 backend=scene.cycles.device, blender=bpy.app.version_string)
    (out/"settings.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")


def run(args):
    args.out.mkdir(parents=True, exist_ok=False)
    scene, ground, cam, key = pc.base.setup(args)
    for split in args.splits:
        count = (args.per_category if split == "train" else
                 args.per_category//3 * (2 if split == "dev" else 1))
        generate_split(scene, ground, cam, key, args, split, count)
    scene.render.use_persistent_data = False


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--samples", type=int, default=16)
    parser.add_argument("--seed", type=int, help="Defaults to 85103 for evaluation, 209481 for training")
    parser.add_argument("--per-category", type=int,
                        help="Training views per case, or total evaluation views per case in multiples of 3")
    parser.add_argument("--splits", choices=list(SPLITS), default=["dev", "test"], nargs="+")
    parser.add_argument("--cpu", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    training = "train" in args.splits
    if args.per_category is None:
        args.per_category = 54 if training else 12
    if args.seed is None:
        args.seed = 209481 if training else 85103
    if args.per_category < 1 or args.samples < 1:
        parser.error("Use positive samples and views per category")
    if not training and args.per_category % 3:
        parser.error("Use a multiple of three for the evaluation split")
    if len(set(args.splits)) != len(args.splits):
        parser.error("Select each split only once")
    if training and len(args.splits) > 1:
        parser.error("Run --splits train separately with its own seed")
    run(args)

