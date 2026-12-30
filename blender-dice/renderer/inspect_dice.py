"""Build a new Blender scene with the same engraved assets as render_polyhedra.

Open in Blender's Text Editor and run in Object Mode, or see GEOMETRY.md for
factory-startup commands. No add-on registration, scene clearing or auto-save.
"""
import argparse
from dataclasses import replace
from pathlib import Path
import sys

import bpy
from mathutils import Vector


def script_folder():
    text = getattr(bpy.context.space_data, "text", None)
    path = bpy.path.abspath(text.filepath) if text and text.filepath else __file__
    return Path(path).resolve().parent


sys.path.insert(0, str(script_folder()))
try:
    import render_polyhedra as capture
finally:
    sys.path.pop(0)


def aim(obj, target):
    obj.rotation_euler = (Vector(target)-obj.location).to_track_quat('-Z', 'Y').to_euler()


def studio(scene, columns, rows):
    """An orthographic camera and soft lights, without any external textures."""
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 16
    scene.cycles.use_denoising = True
    scene.render.resolution_percentage = 100
    scene.render.resolution_x = 2160 if columns > 3 else 1440
    scene.render.resolution_y = int(scene.render.resolution_x * rows / columns)
    scene.world = bpy.data.worlds.new("Dice studio")
    scene.world.color = (.32, .35, .41)
    scene.display.shading.color_type = "MATERIAL"

    span = 2.24*columns + .38
    camera = bpy.data.cameras.new("Overlook")
    camera.type = "ORTHO"
    camera.ortho_scale = span
    scene.camera = bpy.data.objects.new(camera.name, camera)
    scene.collection.objects.link(scene.camera)
    scene.camera.location = (0, -10, 25)
    aim(scene.camera, (0, 0, .68))
    for name, x, y, power in [("Key", -.5, -.4, 11), ("Rim", .6, .4, 8)]:
        light = bpy.data.lights.new(name, "AREA")
        light.energy = power*span**2
        light.shape = "DISK"
        light.size = .65*span
        obj = bpy.data.objects.new(name, light)
        scene.collection.objects.link(obj)
        obj.location = (x*span, y*span, .84*span)
        aim(obj, (0, 0, 0))
    bpy.ops.mesh.primitive_plane_add(size=2*span, location=(0, 0, -.0001))
    table = bpy.context.object
    table.name = "Slate"
    mat, _ = capture.base.material("Slate", "303e4a", .84)
    mat.diffuse_color = capture.base.color("303e4a")
    table.data.materials.append(mat)
    table.select_set(False)
    table.hide_select = True


def build_scene(style, sides=None, value=None, all_values=False):
    """Leave existing scenes intact. Reuse validated mesh data across rolls."""
    if bpy.context.mode != "OBJECT":
        raise RuntimeError("Switch to Object Mode first.")
    font = Path("C:/Windows/Fonts") / capture.STYLES[style][0]
    if not font.is_file():
        raise FileNotFoundError(font)
    kinds = [sides] if sides else capture.SIDES
    count = sum(kinds) if all_values else len(kinds)
    columns = {1: 1, 4: 2, 6: 3, 8: 4, 10: 5, 12: 4, 20: 5, 60: 10}[count]
    scene = bpy.data.scenes.new(f"Dice · {style}")
    bpy.context.window.scene = scene
    rows = count // columns
    studio(scene, columns, rows)
    idx = 0
    for n in kinds:
        asset = capture.build_die(n, style)
        # Also show contrasting resin and ink in Solid mode.
        for mat in asset.obj.data.materials:
            shader = mat.node_tree.nodes.get("Principled BSDF")
            mat.diffuse_color = shader.inputs["Base Color"].default_value
        for j, result in enumerate(range(1, n+1) if all_values else [value or n]):
            obj = asset.obj
            if j:
                obj = obj.copy()
                scene.collection.objects.link(obj)
            x = 2.24 * (idx % columns - (columns-1)/2)
            y = 2.24 * ((rows-1)/2 - idx // columns)
            capture.place(replace(asset, obj=obj), result, x, y, 0)
            obj.name = f"d{n} · {result:02d} · {style}"
            obj.hide_render = False
            obj["sides"] = n
            obj["result"] = result
            obj["printed"] = str(result % 10 if n == 10 else result)
            obj["reading"] = "apex" if n == 4 else "top face"
            idx += 1
    capture.base.activate(obj)
    bpy.context.view_layer.update()
    # Frame the new scene immediately on a normal factory launch.
    for area in bpy.context.screen.areas:
        if area.type == "VIEW_3D":
            area.spaces.active.region_3d.view_perspective = "CAMERA"
            area.spaces.active.shading.color_type = "MATERIAL"
    print(f"Created {idx} engraved dice in {scene.name}.", flush=True)
    return scene


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--style", default="ivory", choices=capture.STYLES)
    parser.add_argument("--sides", type=int, choices=capture.SIDES)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--value", type=int)
    group.add_argument("--all-values", action="store_true")
    parser.add_argument("--out", type=Path, help="New directory for a .blend copy")
    parser.add_argument("--preview", action="store_true", help="Also render a PNG")
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else [])
    if args.value is not None and (args.sides is None or not 1 <= args.value <= args.sides):
        parser.error("--value requires --sides N and a result from 1 through N")
    if args.preview and not args.out:
        parser.error("--preview requires --out")
    if args.out:
        if not (bpy.app.background and "--factory-startup" in sys.argv and not bpy.data.filepath):
            parser.error("Use --background --factory-startup and no input file with --out")
        if args.out.exists():
            parser.error("Choose a new output directory")
    scene = build_scene(args.style, args.sides, args.value, args.all_values)
    if args.out:
        out = args.out.resolve()
        out.mkdir(parents=True, exist_ok=False)
        bpy.ops.wm.save_as_mainfile(filepath=str(out / "dice.blend"), compress=True, copy=True)
        if args.preview:
            scene.render.filepath = str(out / "dice.png")
            scene.render.image_settings.file_format = "PNG"
            bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
