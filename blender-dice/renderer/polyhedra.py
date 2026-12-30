"""Explicit physical dice in a right-handed coordinate system. See GEOMETRY.md.

NumPy only. Positions are model-space column vectors with max vertex radius 1.
Every face is wound counterclockwise as viewed from outside the body.
"""
from dataclasses import dataclass
from math import cos, pi, sin, sqrt, tan

import numpy as np


SIDES = (4, 6, 8, 10, 12, 20)
# Reading order for one hemisphere. Opposite faces have complementary tokens.
# See GEOMETRY.md for ring starts, axes and the collection catalog entries.
UPPER = {
    8: (8, 6, 4, 2),
    10: (9, 1, 7, 3, 5),
    12: (12, 3, 11, 9, 7, 8),
    20: (20, 2, 8, 14, 18, 12, 10, 16, 6, 4),
}
# Designed stress test, independent of the catalogued arrangements. Keep
# complementary opposites but change which numbers meet along an edge.
SCRAMBLED = {
    8: (8, 4, 2, 6),
    12: (12, 10, 4, 5, 2, 6),
    20: (20, 18, 12, 10, 8, 14, 16, 6, 4, 2),
}


@dataclass(frozen=True)
class Mark:
    """An upright paint envelope. Its width and height include any 6/9 cue."""

    text: str
    value: int
    center: np.ndarray
    up: np.ndarray
    right: np.ndarray
    width: float
    height: float
    cue: bool

    @property
    def corners(self):
        """Top left, top right, bottom right, bottom left, viewed from outside."""
        x = self.width / 2 * self.right
        y = self.height / 2 * self.up
        return np.array([self.center - x + y, self.center + x + y,
                         self.center + x - y, self.center - x - y])


@dataclass(frozen=True)
class Die:
    """Faces, values, normals and marks use the same face index."""

    sides: int
    vertices: np.ndarray
    faces: list[tuple[int, ...]]
    values: list[int]
    normals: np.ndarray
    marks: list[list[Mark]]

    def face_index(self, value):
        """For d4 this is the supporting face, opposite the scoring apex."""
        return self.values.index(value)

    def pose(self, value):
        """Return a proper rotation. Multiply a point by R @ p or row array by P @ R.T."""
        i = self.face_index(value)
        z = self.normals[i] if self.sides != 4 else -self.normals[i]
        y = self.marks[i][0].up
        return np.array([np.cross(y, z), y, z])


def _unit(v):
    return v / np.linalg.norm(v)


def _ring(n, z, phase=pi / 2, radius=None):
    r = sqrt(1 - z*z) if radius is None else radius
    return [np.array([r*cos(a), r*sin(a), z]) for a in (phase + i*2*pi/n for i in range(n))]


def _geometry(sides, layout):
    if sides == 4:
        points = _ring(3, -1 / 3) + [np.array([0., 0., 1.])]
        faces = [tuple(j for j in range(4) if j != i) for i in range(4)]
        return np.array(points), faces, [1, 2, 3, 4]
    if sides == 6:
        points = [(x, y, z) for z in (-1, 1) for y in (-1, 1) for x in (-1, 1)]
        faces = [(4, 5, 7, 6), (0, 1, 5, 4), (1, 3, 7, 5),
                 (2, 0, 4, 6), (3, 2, 6, 7), (0, 2, 3, 1)]
        return np.array(points) / sqrt(3), faces, [1, 2, 3, 4, 5, 6]
    if sides == 8:
        points = np.array(_ring(4, 0, 0) + [np.array([0., 0., 1.]), np.array([0., 0., -1.])])
        upper = [(4, i, (i+1)%4) for i in range(4)]
    elif sides == 10:
        # The two offset belts put each pole and three consecutive belt points
        # on one plane. The pole/belt aspect ratio is a physical style choice.
        belt = _ring(10, 0, 0, radius=10/11)
        for i, point in enumerate(belt):
            point[2] = (-1 if i%2 == 0 else 1) * tan(pi/10)**2
        points = np.array(belt + [np.array([0., 0., 1.]), np.array([0., 0., -1.])])
        upper = [(10, (i-1)%10, i, (i+1)%10) for i in range(0, 10, 2)]
    else:
        # In face-up coordinates the icosahedron and its dual have the same
        # four latitudes. Their top polygons each begin at positive Y.
        high = sqrt((5+2*sqrt(5))/15)
        low = sqrt((5-2*sqrt(5))/15)
        if sides == 12:
            half = _ring(5, high) + _ring(5, low)
            upper = [tuple(range(5))]
            for i in range(5):
                j = (i+1)%5
                upper.append((i, 5+i, 15+(i+3)%5, 5+j, j))
        else:
            half = _ring(3, high) + _ring(3, low, 5*pi/6)
            upper = [(0, 1, 2)] + [(i, 3+i, (i+1)%3) for i in range(3)]
            for i in range(3):
                for j in (i, (i+1)%3):
                    upper.append((j, 3+i, 9+(j+1)%3))
        points = np.array(half + [-p for p in half])

    opposite = np.argmin(np.linalg.norm(points[:, None] + points[None, :], axis=2), axis=1)
    lower = [tuple(int(opposite[j]) for j in face) for face in upper]
    top = list(SCRAMBLED.get(sides, UPPER[sides]) if layout == "scrambled" else UPPER[sides])
    if sides == 10:
        # A printed zero on the d10 is scored as ten.
        bottom = [10 if v == 9 else 9-v for v in top]
    else:
        bottom = [sides+1-v for v in top]
    return points, upper+lower, top+bottom


def _face_marks(sides, values, i, p, normal, face):
    value = values[i]
    centroid = p.mean(axis=0)

    def mark(number, center, toward, width, height):
        up = _unit(toward - np.dot(toward, normal)*normal)
        text = "0" if sides == 10 and number == 10 else str(number)
        return Mark(text, number, center, up, np.cross(up, normal),
                    float(width), float(height), number in (6, 9))

    if sides == 4:
        edge = np.linalg.norm(p[1]-p[0])
        altitude = edge * sqrt(3)/2
        # Face i is opposite vertex i, whose label repeats on the three adjacent faces.
        return [mark(values[index], point+.49*(centroid-point), point-centroid, .16*edge, .20*altitude)
                for index, point in zip(face, p)]
    if sides == 6:
        up = [(0,1,0), (0,0,1), (0,1,0), (0,1,0), (0,0,-1), (0,-1,0)][i]
        edge = np.linalg.norm(p[1]-p[0])
        return [mark(value, centroid, np.array(up), .66*edge, .59*edge)]
    if sides == 10:
        pole = p[np.argmax(abs(p[:, 2]))]
        broad = p[np.argmin(p[:, 2] * pole[2])]
        axis = pole - broad
        crosswise = np.ptp((p-centroid) @ np.cross(_unit(axis), normal))
        return [mark(value, broad+.346*axis, axis, .465*crosswise, .425*np.linalg.norm(axis))]
    # The cap's reference vertex is at +Y. Other faces point toward a
    # vertex, away from their hemisphere's pole.
    top = p[0] if sides in (12, 20) and abs(normal[2]) > .999 else p[np.argmin(p[:, 2]*normal[2])]
    if sides == 8:
        top = p[np.argmax(abs(p[:, 2]))]
    pointing = top-centroid
    if sides == 12:
        diameter = 2*np.linalg.norm(pointing)
        return [mark(value, centroid-.08*pointing, pointing, .54*diameter, .49*diameter)]
    edge = np.linalg.norm(p[1]-p[0])
    # Make room for double digits by moving their bounds lower in the triangle.
    if value >= 10:
        return [mark(value, centroid-.09*pointing, pointing, .45*edge, .29*edge)]
    return [mark(value, centroid-.04*pointing, pointing, .365*edge, .351*edge)]


def make_die(sides: int, layout: str = "standard") -> Die:
    """Build the pre-bevel shell and marks.

    'reflected' reverses the cyclic order of neighbors on all dice.
    'scrambled' changes the neighbor sets of d8, d12 and d20 only.
    """
    if sides not in SIDES:
        raise ValueError(f"Expected one of {SIDES}, got {sides}")
    if layout not in ("standard", "reflected", "scrambled"):
        raise ValueError(f"Expected standard, reflected or scrambled layout, got {layout!r}")
    vertices, faces, values = _geometry(sides, layout)
    normals = []
    for i, face in enumerate(faces):
        p = vertices[list(face)]
        n = _unit(np.cross(p[1]-p[0], p[2]-p[0]))
        if np.dot(n, p[0]) < 0:
            n = -n
            # Keep the reference vertex when correcting the winding.
            faces[i] = face = (face[0], *face[:0:-1])
        normals.append(n)
    normals = np.array(normals)
    if layout == "reflected":
        # Reflect the label assignment across a symmetry plane. The d10's
        # staggered belt is symmetric across Y=0. The other solids use X=0.
        # Rebuild every glyph in the target face's own right-handed frame.
        direction = (1, -1, 1) if sides == 10 else (-1, 1, 1)
        indices = np.argmax((normals * direction) @ normals.T, axis=1)
        values = [values[j] for j in indices]
    marks = [_face_marks(sides, values, i, vertices[list(face)], normals[i], face)
             for i, face in enumerate(faces)]
    return Die(sides, vertices, faces, values, normals, marks)
