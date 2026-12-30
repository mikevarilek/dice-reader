"""Measure the original dice_generator.py in an unsaved factory background scene.

See GEOMETRY.md. Does not register the add-on, open a .blend or save a scene.
"""
from collections import Counter
import json
from pathlib import Path
import sys

import bmesh
import bpy
import numpy as np

if not (bpy.app.background and "--factory-startup" in sys.argv and not bpy.data.filepath):
    raise RuntimeError("Use blender --background --factory-startup --python-exit-code 1 --python ...")

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dice_generator import DiceGenerator


class Probe(DiceGenerator):
    def __init__(self):
        super().__init__(report_func=lambda *_: None)
        self.labels = []
        self.mirrored = []
        self.clipped = []
        self.clearances = []

    def create_materials(self, obj, *args, **kwargs):
        # Capture coordinates before the first cut. Boolean operations renumber faces.
        mesh = obj.data
        mesh.update()
        self.vertices = np.array([v.co[:] for v in mesh.vertices])
        self.faces = [self.vertices[list(f.vertices)] for f in mesh.polygons]
        self.normals = np.array([f.normal[:] for f in mesh.polygons])
        self.edge_count = len(mesh.edges)
        return super().create_materials(obj, *args, **kwargs)

    def create_text_object(self, text, size, location, rotation=None, face_normal=None):
        cutter = super().create_text_object(text, size, location, rotation, face_normal)
        bpy.context.view_layer.update()
        transform = np.array(cutter.matrix_world)
        # Use the actual extruded font mesh, projected into the original face plane.
        glyph = np.array([v.co[:] for v in cutter.data.vertices])
        glyph = glyph @ transform[:3, :3].T + transform[:3, 3]
        face = int(np.argmax(self.normals @ np.array(face_normal)))
        normal = self.normals[face]
        if normal @ np.array(face_normal) < .99999:
            raise ValueError("No matching original face")
        if np.cross(transform[:3, 0], transform[:3, 1]) @ normal <= 0:
            self.mirrored.append(text)
        points = self.faces[face]
        inward = np.cross(normal, np.roll(points, -1, axis=0)-points)
        inward /= np.linalg.norm(inward, axis=1, keepdims=True)
        clearance = (glyph @ inward.T - (points*inward).sum(axis=1)).min()
        self.clearances.append(float(clearance))
        if clearance < -1e-5:
            self.clipped.append(text)
        self.labels.append((face, int(text)))
        return cutter

    def measure(self, sides):
        obj = self.generate_dice(f"d{sides}")
        mesh = bmesh.new()
        mesh.from_mesh(obj.data)
        nonmanifold = sum(not e.is_manifold for e in mesh.edges)
        mesh.free()
        report = {
            "V/E/F": [len(self.vertices), self.edge_count, len(self.faces)],
            "polygon_sides": dict(Counter(map(len, self.faces))),
            "inward_faces": sum(float(p[0] @ n) < 0 for p, n in zip(self.faces, self.normals)),
            "cutters": len(self.labels),
            "mirrored": self.mirrored,
            "min_clearance": round(min(self.clearances), 5),
            "over_edge": self.clipped,
            "nonmanifold_edges_after_inset": nonmanifold,
        }
        if sides != 4:
            values = dict(self.labels)
            matches = np.argwhere(np.triu(self.normals @ self.normals.T < -0.99999, 1))
            report["opposite_pairs"] = sorted(sorted([values[i], values[j]]) for i, j in matches)
        return report


if __name__ == "__main__":
    print(f"Blender {bpy.app.version_string}, DiceGenerator defaults")
    for sides in [4, 6, 8, 10, 12, 20]:
        bpy.ops.object.select_all(action="DESELECT")
        print(f"d{sides}", json.dumps(Probe().measure(sides)))
