"""Check projected paint and silhouettes without starting Blender."""
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "renderer"))
from mark_masks import scoring_mask, screen_hull, spans


class PaintTests(unittest.TestCase):
    def test_silhouette_ignores_interior_and_repeated_vertices(self):
        points = np.array([(1, 2), (0, 0), (2, 0), (1, 1), (0, 0), (1, 0)])
        self.assertEqual(screen_hull(points), [(0, 0), (2, 0), (1, 2)])

    def test_concave_wall(self):
        # A square annulus, floor x=1..11 with a hole at x=4..6.
        # The lip shifts right by 3px. At y=5.5 the ray through x=6.5
        # enters the left stroke and exits the right stroke. It hits a wall.
        floor = np.array([(1., 1.), (11., 1.), (11., 10.), (1., 10.),
                          (4., 3.), (6., 3.), (6., 8.), (4., 8.)])
        edges = np.array([(i, i//4*4+(i+1)%4) for i in range(8)])
        shape = (12, 16)
        straight = scoring_mask(shape, floor, floor, edges)
        self.assertEqual(straight.sum(), 90-10)
        correct = np.zeros(shape, dtype=bool)
        correct[1:10, 4:11] = True
        correct[3:8, 4:9] = False
        oblique = scoring_mask(shape, floor, floor+[3, 0], edges)
        self.assertFalse(oblique[5, 6])
        np.testing.assert_array_equal(oblique, correct)
        # Reversing a projected edge loop leaves the silhouette unchanged.
        np.testing.assert_array_equal(scoring_mask(shape, floor, floor+[3, 0],
                                                     edges[:, ::-1]), correct)

    def test_pixel_centers(self):
        labels, pixels = spans(np.array([.5, 3.1, 6.49]), np.array([2.5, 3.4, 8.51]))
        self.assertEqual(labels.tolist(), [0, 0, 2, 2, 2])
        self.assertEqual(pixels.tolist(), [0, 1, 6, 7, 8])


if __name__ == "__main__":
    unittest.main()
