"""Small Blender regression tests for capture labels. No RGB rendering or input scene."""
from pathlib import Path
import random
import sys
from types import SimpleNamespace
import unittest

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "renderer"))
import render_polyhedra as pc


class PaintTests(unittest.TestCase):
    def test_concave_wall(self):
        # A square annulus, floor x=1..11 with a hole at x=4..6.
        # The lip shifts right by 3px. At y=5.5 the ray through x=6.5
        # enters the left stroke and exits the right stroke. It hits a wall.
        floor = np.array([(1., 1.), (11., 1.), (11., 10.), (1., 10.),
                          (4., 3.), (6., 3.), (6., 8.), (4., 8.)])
        edges = np.array([(i, i//4*4+(i+1)%4) for i in range(8)])
        shape = (12, 16)
        straight = pc.scoring_mask(shape, floor, floor, edges)
        self.assertEqual(straight.sum(), 90-10)
        correct = np.zeros(shape, dtype=bool)
        correct[1:10, 4:11] = True
        correct[3:8, 4:9] = False
        oblique = pc.scoring_mask(shape, floor, floor+[3, 0], edges)
        self.assertFalse(oblique[5, 6])
        np.testing.assert_array_equal(oblique, correct)
        # Reversing a projected edge loop leaves the silhouette unchanged.
        np.testing.assert_array_equal(pc.scoring_mask(shape, floor, floor+[3, 0],
                                                     edges[:, ::-1]), correct)

    def test_pixel_centers(self):
        labels, pixels = pc.spans(np.array([.5, 3.1, 6.49]), np.array([2.5, 3.4, 8.51]))
        self.assertEqual(labels.tolist(), [0, 0, 2, 2, 2])
        self.assertEqual(pixels.tolist(), [0, 1, 6, 7, 8])


class CameraTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scene, _, cls.cam, _ = pc.base.setup(SimpleNamespace(samples=1, cpu=True))

    def check_projection(self, project, posed):
        world = posed.world(posed.asset.spec.vertices)
        expected = []
        for point in world:
            v = world_to_camera_view(self.scene, self.cam, Vector(point))
            expected.append([v.x*project.w, (1-v.y)*project.h])
        np.testing.assert_allclose(project(world), expected, atol=.004, rtol=0)

    def test_crops_and_trays(self):
        rng = random.Random(24519)
        assets = [pc.build_die(n, "ivory", 81472) for n in pc.SIDES]
        for a in assets:
            for value in range(1, a.spec.sides+1):
                with self.subTest(sides=a.spec.sides, result=value):
                    d = pc.pose(a, value, -1.1, .9, rng.uniform(-3., 3.), 1.36)
                    p = pc.crop_view(self.scene, self.cam, d, rng, upright=False)
                    self.check_projection(p, d)
                    mask = np.zeros((p.h, p.w), np.uint8)
                    row = pc.label(d, p, mask, 1)
                    expected = "0" if a.spec.sides == 10 and value == 10 else str(value)
                    self.assertEqual(row["text"], expected)
                    self.assertEqual(row["value"], value)
                    scores = [m for m in row["marks"] if m["scoring"]]
                    self.assertEqual(len(scores), 3 if a.spec.sides == 4 else 1)
                    self.assertEqual(mask.sum(), sum(m["visible_ink_pixels"] for m in scores))
                    if value in (6, 9) and a.spec.sides >= 10:
                        self.assertIn(scores[0]["cue"], ("dot", "line"))
        for rig in pc.RIGS:
            p = pc.tray_view(self.scene, self.cam, rig)
            roll = pc.scatter([(a, a.spec.sides) for a in assets], p, rng)
            mask = np.zeros((p.h, p.w), np.uint8)
            for i, die in enumerate(roll, 1):
                self.check_projection(p, die)
                row = pc.label(die, p, mask, i)
                self.assertEqual(row["mask_id"], i)
            self.assertEqual(np.unique(mask).tolist(), list(range(7)))

    def test_numbering_pairs(self):
        # Changing the neighbors should preserve the projected target for
        # the same requested result, camera, yaw and size.
        for sides in pc.SIDES:
            layouts = ("standard", "reflected", "scrambled")
            variants = [pc.build_die(sides, "ivory", layout=key) for key in layouts]
            for value in range(1, sides+1):
                masks, extents = [], []
                for a in variants:
                    d = pc.pose(a, value, .42, -.36, value*.67, 1.41)
                    p = pc.crop_view(self.scene, self.cam, d, random.Random(7643+value), False)
                    mask = np.zeros((p.h, p.w), np.uint8)
                    row = pc.label(d, p, mask, 1)
                    self.assertEqual(row["layout"], a.layout)
                    masks.append(mask)
                    extents.append(row["die_xywh"] + row["mark_xywh"])
                for i in (1, 2):
                    with self.subTest(layout=layouts[i], sides=sides, value=value):
                        np.testing.assert_allclose(extents[0], extents[i], atol=.002, rtol=0)
                        # Blender transforms are single precision at the edge.
                        self.assertLessEqual(np.count_nonzero(masks[0] != masks[i]), 2)


if __name__ == "__main__":
    runner = unittest.TextTestRunner(stream=sys.stdout, verbosity=2)
    result = unittest.main(argv=[sys.argv[0]], testRunner=runner, exit=False)
    if not result.result.wasSuccessful():
        raise RuntimeError("Capture checks failed")

