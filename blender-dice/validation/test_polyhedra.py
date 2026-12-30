"""Regression tests for the public NumPy-only dice specification."""
from collections import Counter
from itertools import combinations, permutations, product
from math import cos, radians, sin, sqrt
import unittest

import numpy as np

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "renderer"))
from polyhedra import SIDES, make_die


LAYOUTS = ("standard", "reflected", "scrambled")


def close(actual, expected):
    np.testing.assert_allclose(actual, expected, atol=2e-12, rtol=0)


def edge_clearance(points, normal, samples):
    inward = np.cross(normal, np.roll(points, -1, axis=0) - points)
    inward /= np.linalg.norm(inward, axis=1, keepdims=True)
    return ((samples @ inward.T) - (inward*points).sum(axis=1)).min()


class Specification(unittest.TestCase):
    def test_api(self):
        self.assertEqual(tuple(SIDES), (4, 6, 8, 10, 12, 20))
        with self.assertRaises(ValueError):
            make_die(100)
        for n in SIDES:
            die = make_die(n)
            self.assertEqual(die.sides, n)
            self.assertEqual(sorted(die.values), list(range(1, n+1)))
            self.assertEqual(die.normals.shape, (n, 3))
            self.assertEqual(len(die.faces), n)
            self.assertEqual(len(die.marks), n)
            for invalid in (0, n+1):
                with self.assertRaises(ValueError):
                    die.pose(invalid)
            # Renderers can transform their own copy without corrupting the next die.
            die.vertices[:] = 0
            close(np.linalg.norm(make_die(n).vertices, axis=1).max(), 1)

    def test_closed_convex_shell(self):
        for n in SIDES:
            die = make_die(n)
            edges = Counter()
            for face, normal in zip(die.faces, die.normals):
                edges.update(zip(face, face[1:]+face[:1]))
                p = die.vertices[list(face)]
                close(normal @ normal, 1)
                close((p-p[0]) @ normal, 0)
                self.assertGreater(p[0] @ normal, 0)
                self.assertGreater(edge_clearance(p, normal, np.zeros(3)), 0)
                others = np.delete(die.vertices, face, axis=0)
                self.assertLess(np.max((others-p[0]) @ normal), -1e-6)
            self.assertEqual(len(die.vertices) - len(edges)//2 + n, 2)
            for (i, j), count in edges.items():
                self.assertEqual((count, edges[j, i]), (1, 1))

    def test_regular_solids(self):
        # Length and inradius when the circumradius is one.
        dual = sqrt((5+2*sqrt(5))/15)
        for n, k, length, radius in (
            (4, 3, sqrt(8/3), 1/3),
            (6, 4, 2/sqrt(3), 1/sqrt(3)),
            (8, 3, sqrt(2), 1/sqrt(3)),
            (12, 5, (sqrt(5)-1)/sqrt(3), dual),
            (20, 3, 4/sqrt(10+2*sqrt(5)), dual),
        ):
            die = make_die(n)
            close(np.linalg.norm(die.vertices, axis=1), 1)
            for face, normal in zip(die.faces, die.normals):
                p = die.vertices[list(face)]
                self.assertEqual(len(p), k)
                close(p @ normal, radius)
                close(np.linalg.norm(np.roll(p, 1, axis=0)-p, axis=1), length)

    def test_d10_kites(self):
        die = make_die(10)
        z = np.abs(die.vertices[:, 2])
        close(np.sort(z), [1-2/sqrt(5)]*10 + [1, 1])
        close(np.linalg.norm(die.vertices[z < .5, :2], axis=1), 10/11)
        for face in die.faces:
            p = die.vertices[list(face)]
            self.assertEqual(len(p), 4)
            lengths = np.linalg.norm(np.roll(p, 1, axis=0)-p, axis=1)
            close(lengths[[0, 2]], lengths[[1, 3]])
            self.assertGreater(lengths[0], lengths[2])
            close((p[0]-p[2]) @ (p[1]-p[3]), 0)

    def test_mark_envelopes(self):
        for layout, n in product(LAYOUTS, SIDES):
            die = make_die(n, layout)
            for face, normal, marks in zip(die.faces, die.normals, die.marks):
                p = die.vertices[list(face)]
                self.assertEqual(len(marks), 3 if n == 4 else 1)
                for mark in marks:
                    self.assertEqual(mark.text, str(mark.value % 10 if n == 10 else mark.value))
                    self.assertEqual(mark.cue, mark.value in (6, 9))
                    close(np.cross(mark.right, mark.up), normal)
                    close(mark.corners.mean(axis=0), mark.center)
                    close(mark.corners[1]-mark.corners[0], mark.width*mark.right)
                    close(mark.corners[0]-mark.corners[3], mark.height*mark.up)
                    close((mark.corners-p[0]) @ normal, 0)
                    self.assertGreater(edge_clearance(p, normal, mark.corners), .035)
                for a, b in permutations(marks, 2):
                    self.assertGreater((a.corners @ a.up).min(), (b.corners @ a.up).max())

    def test_all_poses(self):
        for layout, n in product(LAYOUTS, SIDES):
            die = make_die(n, layout)
            for value in range(1, n+1):
                with self.subTest(layout=layout, sides=n, value=value):
                    r = die.pose(value)
                    close(r @ r.T, np.eye(3))
                    close(np.linalg.det(r), 1)
                    points = die.vertices @ r.T
                    contact = set(np.flatnonzero(np.isclose(points[:, 2], points[:, 2].min())))
                    bottom = np.argmin(die.normals @ r[2])
                    self.assertEqual(contact, set(die.faces[bottom]))
                    close(r @ die.normals[bottom], [0, 0, -1])
                    if n == 4:
                        self.assertEqual(bottom, die.face_index(value))
                        close(points[bottom], [0, 0, 1])
                        visible = [m for i, group in enumerate(die.marks) if i != bottom
                                   for m in group if m.value == value]
                        self.assertEqual(len(visible), 3)
                        for mark in visible:
                            # Overhead view foreshortens each apex mark by a factor of three.
                            close(np.linalg.norm((r @ mark.up)[:2]), 1/3)
                            self.assertGreater((r @ mark.up)[2], 0)
                    else:
                        top = die.face_index(value)
                        close(r @ die.normals[top], [0, 0, 1])
                        mark = die.marks[top][0]
                        self.assertEqual(mark.value, value)
                        close(r @ mark.up, [0, 1, 0])
                        close(r @ mark.right, [1, 0, 0])
                        self.assertEqual(int(mark.text)+int(die.marks[bottom][0].text),
                                         9 if n == 10 else n+1)

    def test_reflected_layout(self):
        with self.assertRaises(ValueError):
            make_die(6, layout="typo")
        for n in SIDES:
            die = make_die(n)
            other = make_die(n, layout="reflected")
            self.assertEqual(die.values, make_die(n, layout="standard").values)
            self.assertNotEqual(die.values, other.values)
            self.assertEqual(sorted(other.values), sorted(die.values))
            self.assertEqual(die.faces, other.faces)
            close(die.vertices, other.vertices)
            close(die.normals, other.normals)
            # Match corresponding faces by result, and solve for the map between
            # them. An improper isometry reverses every cyclic neighbor order.
            order = [other.face_index(v) for v in die.values]
            transform = np.linalg.lstsq(die.normals, other.normals[order], rcond=None)[0]
            close(transform @ transform.T, np.eye(3))
            close(np.linalg.det(transform), -1.)
            close(die.normals @ transform, other.normals[order])
            for i, j in enumerate(order):
                before = {m.value:m for m in die.marks[i]}
                after = {m.value:m for m in other.marks[j]}
                self.assertEqual(before.keys(), after.keys())
                for v, m in before.items():
                    new = after[v]
                    self.assertEqual((m.text, m.cue), (new.text, new.cue))
                    close([m.width, m.height], [new.width, new.height])
                    close(m.center @ transform, new.center)
                    close(m.up @ transform, new.up)
                    close(m.right @ transform, -new.right)
                    close(np.cross(new.right, new.up), other.normals[j])

    def test_scrambled_layout(self):
        def adjacent_pairs(die):
            return {frozenset((die.values[i], die.values[j]))
                    for i, j in combinations(range(die.sides), 2)
                    if len(set(die.faces[i]) & set(die.faces[j])) == 2}

        for n in SIDES:
            original = make_die(n)
            changed = make_die(n, layout="scrambled")
            self.assertEqual(original.faces, changed.faces)
            close(original.vertices, changed.vertices)
            close(original.normals, changed.normals)
            self.assertEqual(sorted(changed.values), sorted(original.values))
            for old, new in zip(original.marks, changed.marks):
                for a, b in zip(old, new):
                    close(a.up, b.up)
                    close(a.right, b.right)
            if n in (4, 6, 10):
                self.assertEqual(original.values, changed.values)
                continue
            before, after = adjacent_pairs(original), adjacent_pairs(changed)
            self.assertEqual(len(before), 12 if n == 8 else 30)
            self.assertEqual(len(before & after), 4 if n == 8 else 0)
            for value in original.values:
                self.assertNotEqual({p for p in before if value in p},
                                    {p for p in after if value in p})

    def test_capture_cube_pose_compatibility(self):
        # Keep the face centers AND printed axes used by render_d6.py rotation(face).T.
        cube = make_die(6)
        for value, (x, y) in enumerate([(0,0), (90,0), (0,90), (0,-90), (-90,0), (180,0)], 1):
            x, y = radians(x), radians(y)
            rx = np.array([[1,0,0], [0,cos(x),-sin(x)], [0,sin(x),cos(x)]])
            ry = np.array([[cos(y),0,sin(y)], [0,1,0], [-sin(y),0,cos(y)]])
            close(cube.pose(value), (rx @ ry).T)


if __name__ == "__main__":
    unittest.main()
