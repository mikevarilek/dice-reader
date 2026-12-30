"""Measure broad resin colors and describe decorative strokes in upright face space."""
import json
from pathlib import Path

import numpy as np

GRID = 11


def face_points(corners, size, width, height):
    """Map a square grid into a photographed quadrilateral, clockwise from top left."""
    q = np.asarray(corners, dtype=float)
    if q.shape != (4, 2) or not np.all((q >= 0) & (q < [width, height])):
        raise ValueError("Supply four face corners inside the original image")
    edges = np.roll(q, -1, axis=0) - q
    dx, dy = edges.T
    if np.any(dx * np.roll(dy, -1) - dy * np.roll(dx, -1) <= 0):
        raise ValueError("Use clockwise corners of a convex face starting at the upright top left")
    # Solve the homography instead of assuming the camera is perpendicular.
    system = []
    for (u, v), (x, y) in zip(((0, 0), (1, 0), (1, 1), (0, 1)), q):
        system.extend(([u, v, 1, 0, 0, 0, -x*u, -x*v], [0, 0, 0, u, v, 1, -y*u, -y*v]))
    h = np.append(np.linalg.solve(system, q.flatten()), 1).reshape(3, 3)
    v, u = (np.indices((size, size)) + .5) / size
    xy = np.stack([u, v, np.ones_like(u)], axis=-1) @ h.T
    return xy[..., :2] / xy[..., 2:]


def measure_resin(image, corners, style, gain):
    """Reduce the face to color estimates. No camera pixels are used as a texture."""
    n = GRID * 12
    xy = face_points(corners, n, image.width, image.height).astype(int)
    rgb = np.asarray(image.convert("RGB"), dtype=float)[xy[..., 1], xy[..., 0]]
    palette = np.array([list(bytes.fromhex(style[k])) for k in ("primary", "secondary")])
    # Compare chromaticities so mild shadows can contribute to the same palette.
    def chroma(colors):
        return colors / np.maximum(colors.sum(axis=-1, keepdims=True), 1)
    a, b = chroma(palette)
    delta = chroma(rgb) - a
    t = np.clip(delta @ (b-a) / max(1e-8, (b-a) @ (b-a)), 0, 1)
    error = np.linalg.norm(delta - t[..., None]*(b-a), axis=-1)
    valid = (error < .115) & (rgb.max(axis=-1) > .38*palette.max(axis=1).min()) & (rgb.max(axis=-1) < 248)
    valid[:4] = valid[-4:] = False
    valid[:, :4] = valid[:, -4:] = False
    if valid.mean() < .12:
        raise ValueError("Too little visible resin. Check the face corners and the two body colors.")
    # Fill missing cells from nearby resin, including holes left by the numeral.
    points, colors = [], []
    for y, x in np.ndindex(GRID, GRID):
        cell = np.s_[y*12:y*12+12, x*12:x*12+12]
        pixels = rgb[cell][valid[cell]]
        if len(pixels) >= 14:
            colors.append(np.median(pixels, axis=0))
            points.append((x, y))
    if not points:
        raise ValueError("No reliable resin samples")
    y, x = np.indices((GRID, GRID))
    distance = np.sum((np.stack([x, y], axis=-1)[:, :, None, :] - points)**2, axis=-1)
    weights = (distance + .24)**-2
    field = (weights @ colors) / weights.sum(axis=-1, keepdims=True)
    return np.clip(np.rint(field*gain), 0, 255).astype(int).tolist()


def fit_faces(guide_path, root, style):
    from PIL import Image
    guide = json.loads(Path(guide_path).read_text(encoding="utf-8-sig"))
    gain = float(guide.get("gain", 1))
    if not .5 <= gain <= 2:
        raise ValueError("Choose a face color gain between 0.5 and 2")
    detail = {"trim": guide.get("trim", style["wall"]), "stroke_width": guide["stroke_width"], "faces": {}}
    detail["wear"] = guide.get("wear", 0)
    for value, item in guide["faces"].items():
        name = item["file"]
        if Path(name).name != name or name in ("", ".", ".."):
            raise ValueError("Use a photo filename inside the selected photo folder")
        with Image.open(root / name) as image:
            colors = measure_resin(image, item["corners"], style, gain)
        detail["faces"][value] = {"colors": colors, "lines": item.get("lines", [])}
    return detail


def validate_faces(detail):
    import re
    if not re.fullmatch("[0-9a-fA-F]{6}", detail["trim"]) or not .002 <= detail["stroke_width"] <= .09:
        raise ValueError("Choose a six-digit trim color and valid stroke width")
    if not 0 <= detail.get("wear", 0) <= 1:
        raise ValueError("Choose trim wear from 0 to 1")
    if not detail["faces"] or not set(detail["faces"]) <= set("123456"):
        raise ValueError("A cube face must be numbered 1 through 6")
    for face in detail["faces"].values():
        colors = np.asarray(face["colors"])
        if colors.shape != (GRID, GRID, 3) or not np.all((colors >= 0) & (colors <= 255)):
            raise ValueError("Invalid resin color grid")
        for path in face["lines"]:
            if len(path) < 4 or len(path) % 2 or not all(0 <= v <= 100 for v in path):
                raise ValueError("Draw each trim path with at least two x,y pairs between 0 and 100")
