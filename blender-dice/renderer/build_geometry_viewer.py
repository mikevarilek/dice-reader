"""Build and validate the flat nets and embedded data for geometry.html.

Run with --update after changing polyhedra.py. The viewer has no runtime imports.
"""
import argparse
from itertools import combinations
import json
from pathlib import Path

import numpy as np

from polyhedra import SIDES, make_die


# Each pair joins a parent face to its children along shared fold edges.
# Keys are roll values. On a d4 each value identifies the opposite support face.
FOLDS = {
    4: {4: (1, 2, 3)},
    6: {1: (2, 3, 4, 5), 3: (6,)},
    8: {8: (6,), 6: (4, 7), 4: (2,), 7: (5, 1), 1: (3,)},
    10: {7: (1, 3, 10), 1: (9,), 3: (5,), 10: (4, 8), 4: (6,), 8: (2,)},
    12: {12: (3, 11, 9, 7, 8), 9: (10,), 10: (1,), 1: (2, 4, 6, 5)},
    20: {8: (20, 16), 16: (3, 6), 6: (14, 9), 9: (19, 11), 11: (4, 13),
         13: (1, 5), 5: (18, 15), 15: (7, 12), 12: (2, 10), 10: (17,)},
}


def unit(vector):
    return vector / np.linalg.norm(vector)


def separated(a, b):
    """Convex polygons may touch at vertices and fold lines, never overlap."""
    for p in (a, b):
        for x, y in np.roll(p, -1, axis=0) - p:
            axis = np.array([-y, x])
            if (a @ axis).max() <= (b @ axis).min() + 1e-8:
                return True
            if (b @ axis).max() <= (a @ axis).min() + 1e-8:
                return True
    return False


def unfold(die):
    tree = FOLDS[die.sides]
    root = die.face_index(next(iter(tree)))
    mark = die.marks[root][0]
    maps = {root: (np.column_stack((mark.right, mark.up)), np.zeros(2))}
    folds = [[] for _ in die.faces]
    for parent, children in tree.items():
        p = die.face_index(parent)
        p_basis, p_offset = maps[p]
        for child in children:
            q = die.face_index(child)
            if q in maps:
                raise ValueError(f"Duplicate child {child}")
            a, b = sorted(set(die.faces[p]) & set(die.faces[q]))
            for index in (p, q):
                loop = die.faces[index]
                edge = next(i for i in range(len(loop))
                            if {loop[i], loop[(i+1) % len(loop)]} == {a, b})
                folds[index].append(edge)
            # Align the child and parent along AB, preserving outward handedness.
            point = die.vertices[a]
            edge = unit(die.vertices[b] - point)
            x, y = edge @ p_basis
            basis = np.column_stack((edge, np.cross(die.normals[q], edge))) @ [[x, y], [-y, x]]
            offset = point @ (p_basis - basis) + p_offset
            maps[q] = (basis, offset)
            shared = die.vertices[[a, b]]
            np.testing.assert_allclose(shared @ basis + offset, shared @ p_basis + p_offset,
                                       rtol=0, atol=1e-9)

    if len(maps) != die.sides:
        raise ValueError("Disconnected net")
    polygons = []
    for i, face in enumerate(die.faces):
        basis, offset = maps[i]
        np.testing.assert_allclose(np.cross(*basis.T), die.normals[i], atol=1e-9)
        np.testing.assert_allclose(basis.T @ basis, np.eye(2), atol=1e-9)
        polygons.append(die.vertices[list(face)] @ basis + offset)
    for i, j in combinations(range(die.sides), 2):
        if not separated(polygons[i], polygons[j]):
            raise ValueError(f"d{die.sides} overlapping faces {die.values[i]}, {die.values[j]}")
    return maps, folds


def compact(points):
    a = np.round(points, 6)
    a[a == 0] = 0  # Avoid -0.0 in the generated data.
    return a.tolist()


def model(n):
    die = make_die(n)
    maps, folds = unfold(die)
    faces = []
    for i, loop in enumerate(die.faces):
        basis, offset = maps[i]
        marks = [dict(text=m.text, result=m.value, cue=m.cue, corners=compact(m.corners),
                      flat=compact(m.corners @ basis + offset)) for m in die.marks[i]]
        faces.append(dict(result=die.values[i], loop=loop, normal=compact(die.normals[i]),
                          net=compact(die.vertices[list(loop)] @ basis + offset),
                          marks=marks, folds=folds[i]))
    return dict(vertices=compact(die.vertices), faces=faces,
                poses=[compact(die.pose(v)) for v in range(1, n+1)])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--update", action="store_true", help="Refresh the inline geometry")
    args = parser.parse_args()
    path = Path(__file__).with_name("geometry.html")
    html = path.read_text(encoding="utf-8")
    start = html.index("\n", html.index('<script id="dice" type="application/json">'))+1
    end = html.index("</script>", start)
    data = [f'"{n}":' + json.dumps(model(n), separators=(",", ":")) for n in SIDES]
    output = html[:start] + "{\n" + ",\n".join(data) + "\n}\n" + html[end:]
    if output != html:
        if not args.update:
            raise SystemExit("Stale viewer data. Run build_geometry_viewer.py --update")
        path.write_text(output, encoding="utf-8")
        print("Updated", path)
    print("Checked six connected, non-overlapping nets and all 60 poses against polyhedra.py.")


if __name__ == "__main__":
    main()
