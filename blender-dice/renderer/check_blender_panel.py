"""Background-only Blender 5 regression checks for the optional dice sidebar."""
from itertools import combinations
from pathlib import Path
import sys

import bpy
from mathutils import Matrix
import numpy as np


def load_panel(context):
    area = next(a for a in context.screen.areas if a.type == "PROPERTIES")
    area.type = "TEXT_EDITOR"
    area.spaces.active.text = bpy.data.texts.load(str(Path(__file__).with_name("dice_panel.py").resolve()))
    region = next(r for r in area.regions if r.type == "WINDOW")
    with context.temp_override(area=area, region=region):
        for _ in range(2):
            assert bpy.ops.text.run_script() == {'FINISHED'}
    assert 'UNDO' in bpy.types.DICEREADER_OT_insert.bl_options


def inspect(objects, results, settings, cursor):
    from polyhedra import make_die
    assert {obj["sides"]: obj["result"] for obj in objects} == results
    boxes = []
    for obj in objects:
        n, score = obj["sides"], obj["result"]
        assert obj["printed"] == str(score % 10 if n == 10 else score)
        assert obj["style"] == settings.style and obj["layout"] == settings.layout
        assert not obj.hide_render and len(obj.data.materials) == 3
        pose = make_die(n, settings.layout).pose(score)
        expected = np.asarray(Matrix.Rotation(settings.yaw, 3, 'Z')) @ pose
        np.testing.assert_allclose(obj.matrix_world.to_3x3().normalized(), expected, atol=2e-6)
        points = np.array([tuple(obj.matrix_world @ v.co) for v in obj.data.vertices])
        low, high = points.min(0), points.max(0)
        np.testing.assert_allclose([low[2], high[2]], [cursor.z, cursor.z+settings.height], atol=2e-6)
        boxes.append((low, high))
    np.testing.assert_allclose(np.mean([o.location.xy for o in objects], axis=0), cursor.xy, atol=2e-6)
    for (low, high), (other, end) in combinations(boxes, 2):
        assert (high < other).any() or (end < low).any()


def existing(context):
    return (context.scene.name, context.scene.camera.name, context.view_layer.name,
            context.collection.name, context.view_layer.active_layer_collection.name,
            context.object.name, sorted(o.name for o in context.selected_objects),
            tuple(context.scene.cursor.location), tuple(context.object.location),
            tuple((f.name, f.users) for f in bpy.data.fonts), tuple(bpy.data.curves.keys()),
            tuple(bpy.data.scenes.keys()), len(bpy.data.meshes["Unused"].vertices))


def inventory():
    return [sorted(group.keys()) for group in (bpy.data.scenes, bpy.data.collections,
            bpy.data.objects, bpy.data.curves, bpy.data.meshes, bpy.data.materials, bpy.data.fonts)]


def exercise(context):
    import render_polyhedra
    initial = existing(context)
    settings = context.window_manager.dicereader_options
    settings.score = 20
    settings.sides = "4"
    assert settings.score == 4
    settings.score = 13
    assert settings.score == 4
    settings.yaw = .83
    settings.height = .021
    settings.layout = "reflected"
    for n, score in [(4, 3), (6, 1), (8, 6), (10, 10), (12, 9), (20, 17)]:
        before = set(context.scene.objects)
        settings.sides, settings.score = str(n), score
        assert bpy.ops.dicereader.insert() == {'FINISHED'}
        assert existing(context) == initial
        inspect(set(context.scene.objects) - before, {n: score}, settings, context.scene.cursor.location)

    # Force an error after two meshes exist. No partial set or orphan data should survive.
    before, original = inventory(), render_polyhedra.build_die
    def fail_on_second(n, *args, **kwargs):
        result = original(n, *args, **kwargs)
        if n == 6:
            raise ValueError("Simulated failure")
        return result

    settings.style = "ocean"
    render_polyhedra.build_die = fail_on_second
    try:
        try:
            bpy.ops.dicereader.insert(whole_set=True)
            raise AssertionError("Expected simulated failure")
        except RuntimeError as error:
            assert "Simulated failure" in str(error)
    finally:
        render_polyhedra.build_die = original
    assert existing(context) == initial
    assert inventory() == before
    settings.layout, settings.height, settings.yaw = "scrambled", 1.5, -.71
    assert bpy.ops.dicereader.insert(whole_set=True) == {'FINISHED'}
    assert existing(context) == initial
    objects = [o for o in context.scene.objects if o.name not in before[2]]
    assert len(objects) == 6
    inspect(objects, {n:n for n in render_polyhedra.SIDES}, settings, context.scene.cursor.location)


def all_styles(context):
    """Optional exhaustive run. Release only meshes this test added."""
    import render_polyhedra
    settings = context.window_manager.dicereader_options
    settings.height, settings.yaw = 1.35, -.86
    kinds = {n:n for n in render_polyhedra.SIDES}
    count = 0
    for style in (*render_polyhedra.STYLES, *render_polyhedra.CALIBRATED_STYLES):
        for layout in ("standard", "reflected", "scrambled"):
            settings.style, settings.layout = style, layout
            before = set(context.scene.collection.children)
            assert bpy.ops.dicereader.insert(whole_set=True) == {'FINISHED'}
            group, = set(context.scene.collection.children) - before
            inspect(group.objects, kinds, settings, context.scene.cursor.location)
            count += len(group.objects)
            for obj in list(group.objects):
                mesh = obj.data
                materials = list(mesh.materials)
                bpy.data.objects.remove(obj, do_unlink=True)
                bpy.data.meshes.remove(mesh)
                for material in materials:
                    bpy.data.materials.remove(material)
            bpy.data.collections.remove(group)
        print(f"Checked {style} in all three layouts ({count} meshes).", flush=True)


def main():
    if not (bpy.app.background and "--factory-startup" in sys.argv and not bpy.data.filepath):
        raise RuntimeError("Run in background with --factory-startup and no open project.")
    context = bpy.context
    load_panel(context)
    context.scene.cursor.location = (2.21, -.1, .3)
    context.window.view_layer = context.scene.view_layers.new("User layer")
    context.view_layer.active_layer_collection = context.view_layer.layer_collection.children[0]
    context.view_layer.objects.active = context.scene.objects["Cube"]
    context.object.location = (1, 2, 3)
    context.object.select_set(True)
    context.scene.objects["Light"].select_set(True)
    bpy.data.meshes.new("Unused")
    curve = bpy.data.curves.new("User text", type="FONT")
    curve.font = bpy.data.fonts.load("C:/Windows/Fonts/georgia.ttf")
    context.scene.collection.objects.link(bpy.data.objects.new("User text", curve))
    context.view_layer.update()
    bpy.ops.object.mode_set(mode='EDIT')
    assert not bpy.ops.dicereader.insert.poll()
    bpy.ops.object.mode_set(mode='OBJECT')
    # Explicit undo boundaries are necessary in background mode.
    assert bpy.ops.ed.undo_push(message="Start") == {'FINISHED'}
    start = inventory()
    view = next(a for a in context.screen.areas if a.type == "VIEW_3D")
    region = next(r for r in view.regions if r.type == "UI")
    with context.temp_override(area=view, region=region):
        exercise(context)
    assert bpy.ops.ed.undo_push(message="Finish") == {'FINISHED'}
    finish = inventory()
    assert bpy.ops.ed.undo() == {'FINISHED'}
    assert inventory() == start
    assert bpy.ops.ed.redo() == {'FINISHED'}
    assert inventory() == finish
    if "--all-styles" in sys.argv:
        all_styles(context)
    print("Panel OK: text reload, six singles, full set, bounds, preservation, rollback, undo/redo.")


if __name__ == "__main__":
    main()
