"""Open this file in Blender 5's Text Editor and run it. See GEOMETRY.md."""

from math import pi
from pathlib import Path
import sys

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, PointerProperty
from mathutils import Matrix


def load_generator():
    text = getattr(bpy.context.space_data, "text", None)
    path = bpy.path.abspath(text.filepath) if text and text.filepath else __file__
    folder = Path(path).resolve().parent
    for name in ("render_polyhedra", "polyhedra", "render_d6", "d6_profiles"):
        loaded = sys.modules.get(name)
        if loaded and Path(getattr(loaded, "__file__", "") or "").resolve().parent != folder:
            raise RuntimeError(f"Module '{name}' already loaded from another folder. "
                               "Start a fresh Blender session to avoid a conflict.")
    sys.path.insert(0, str(folder))
    try:
        import render_polyhedra
        return render_polyhedra
    finally:
        sys.path.pop(0)


capture = load_generator()
STYLES = {**capture.STYLES, **capture.CALIBRATED_STYLES}


def make_set(kinds, score, style, layout, yaw, height, cursor):
    assets = [capture.build_die(n, style, layout=layout) for n in kinds]
    radii = []
    for asset in assets:
        value = score or asset.spec.sides
        heights = asset.shell @ asset.spec.pose(value)[2]
        radii.append(height / float(heights.max() - heights.min()))
    # Keep the complete bounding spheres apart even when the user changes yaw.
    pitch = 2.2 * max(radii)
    for index, (asset, radius) in enumerate(zip(assets, radii)):
        n = asset.spec.sides
        value = score or n
        capture.place(asset, value, 0, 0, yaw)
        offset = cursor.copy()
        if len(kinds) > 1:
            offset.x += pitch * (index % 3 - 1)
            offset.y += pitch * (.5 - index // 3)
        obj = asset.obj
        obj.matrix_world = Matrix.Translation(offset) @ Matrix.Scale(radius, 4) @ obj.matrix_world
        obj.name = f"d{n} · {value} · {style}"
        obj.hide_render = False
        obj.select_set(False)
        obj["sides"], obj["result"] = n, value
        obj["printed"] = str(value % 10 if n == 10 else value)
        obj["reading"] = "apex" if n == 4 else "top face"
        obj["style"], obj["layout"] = style, layout
        for mat in obj.data.materials:
            shader = mat.node_tree.nodes.get("Principled BSDF")
            mat.diffuse_color = shader.inputs["Base Color"].default_value
    return [a.obj for a in assets]


def insert(context, settings, whole_set):
    """Construct in isolation, linking only complete, validated meshes on success."""
    window, target, layer = context.window, context.scene, context.view_layer
    kinds = capture.SIDES if whole_set else (int(settings.sides),)
    score = None if whole_set else settings.score
    if score is not None and not 1 <= score <= kinds[0]:
        raise ValueError(f"Choose a result from 1 to {kinds[0]}.")
    style = settings.style
    font = Path("C:/Windows/Fonts") / STYLES[style][0]
    if not font.is_file():
        raise FileNotFoundError(f"{font.name} is unavailable. Choose another style.")
    args = (kinds, score, style, settings.layout, settings.yaw, settings.height,
            target.cursor.location.copy())
    # Blender conversion operators consult the window's active object, even
    # under a scene-only context override. Never run them in the target scene.
    groups = (bpy.data.meshes, bpy.data.curves, bpy.data.materials)
    existing = {item.session_uid for group in (*groups, bpy.data.fonts) for item in group}
    stage = bpy.data.scenes.new("Dice construction")
    collection = None
    committed = False
    try:
        window.scene = stage
        if context.scene != stage or context.collection != stage.collection or context.object:
            raise RuntimeError("Could not isolate the temporary construction scene.")
        objects = make_set(*args)
        collection = bpy.data.collections.new("Engraved dice")
        for obj in objects:
            collection.objects.link(obj)
        window.scene = target
        window.view_layer = layer
        target.collection.children.link(collection)
        committed = True
        return collection
    finally:
        if window.scene != target:
            window.scene = target
            window.view_layer = layer
        if collection and not committed:
            bpy.data.collections.remove(collection)
        spawned = list(stage.objects)
        bpy.data.scenes.remove(stage)
        for obj in spawned:
            if not obj.users:
                bpy.data.objects.remove(obj)
        # Font conversion can leave unused curves. Preserve all preexisting IDs.
        for group in groups:
            for item in list(group):
                if not item.users and item.session_uid not in existing:
                    group.remove(item)
        # fonts.load can leave the original loader reference after the last
        # temporary curve is gone. Check actual references before releasing it.
        fonts = {f for f in bpy.data.fonts if f.session_uid not in existing}
        if fonts:
            for font, links in bpy.data.user_map(subset=fonts).items():
                if not links and font.filepath and not font.filepath.startswith("<"):
                    bpy.data.fonts.remove(font)


def clamp_score(settings, context):
    if settings.score > int(settings.sides):
        settings.score = int(settings.sides)


class DICEREADER_PG_options(bpy.types.PropertyGroup):
    sides: EnumProperty(name="Die", default="20", update=clamp_score,
                        items=[(str(n), f"d{n}", f"{n} sides") for n in capture.SIDES])
    score: IntProperty(name="Result", min=1, max=20, default=20, update=clamp_score)
    yaw: FloatProperty(name="Yaw", subtype='ANGLE', soft_min=-pi, soft_max=pi,
                       description="Rotate about the vertical world axis")
    height: FloatProperty(name="Height", subtype='DISTANCE', min=.0001, default=1.,
                          description="Finished height above the 3D cursor's horizontal plane")
    style: EnumProperty(name="Style", default="ivory", items=[
        (name, name.title(), f"Engrave with {preset[0]}") for name, preset in STYLES.items()])
    layout: EnumProperty(name="Numbering", items=[
        ("standard", "Standard", "Reference numbering from the dice viewer"),
        ("reflected", "Reflected", "Reverse the order of neighbors, keeping all digits readable"),
        ("scrambled", "Scrambled", "Change adjacent numbers on d8, d12 and d20 only")])


class DICEREADER_OT_insert(bpy.types.Operator):
    bl_idname = "dicereader.insert"
    bl_label = "Add engraved dice"
    bl_description = "Add a new collection at the 3D cursor, resting on the horizontal plane"
    bl_options = {'UNDO'}
    whole_set: BoolProperty(default=False, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return (context.window is not None and context.mode == "OBJECT"
                and context.scene.is_editable and not getattr(context.space_data, "local_view", None))

    def execute(self, context):
        try:
            group = insert(context, context.window_manager.dicereader_options, self.whole_set)
        except Exception as error:
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}
        self.report({'INFO'}, f"Added {len(group.objects)} to {group.name}")
        return {'FINISHED'}


class DICEREADER_PT_dice(bpy.types.Panel):
    bl_label = "Engraved dice"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Dice"

    def draw(self, context):
        layout = self.layout
        settings = context.window_manager.dicereader_options
        if context.mode != "OBJECT" or context.space_data.local_view:
            layout.label(text="Use Object Mode outside Local View", icon='INFO')
        layout.use_property_split = True
        layout.use_property_decorate = False
        for prop in ("style", "layout", "height", "yaw"):
            layout.prop(settings, prop)
        layout.separator()
        layout.prop(settings, "sides")
        layout.prop(settings, "score", text=f"Result (1–{settings.sides})")
        if settings.sides == "4":
            layout.label(text="Read the three apex marks")
        elif settings.sides == "10":
            layout.label(text="Printed 0 scores 10")
        layout.operator("dicereader.insert", text=f"Add d{settings.sides} at cursor", icon='ADD').whole_set = False
        layout.separator()
        layout.operator("dicereader.insert", text="Add all six · highest results",
                        icon='OUTLINER_COLLECTION').whole_set = True


CLASSES = (DICEREADER_PG_options, DICEREADER_OT_insert, DICEREADER_PT_dice)


def unregister():
    if hasattr(bpy.types.WindowManager, "dicereader_options"):
        del bpy.types.WindowManager.dicereader_options
    for cls in reversed(CLASSES):
        previous = cls.__base__.bl_rna_get_subclass_py(cls.__name__)
        if previous is not None:
            bpy.utils.unregister_class(previous)


def register():
    unregister()  # Allow running the same file again from the Text Editor.
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.WindowManager.dicereader_options = PointerProperty(type=DICEREADER_PG_options)


if __name__ == "__main__":
    register()
