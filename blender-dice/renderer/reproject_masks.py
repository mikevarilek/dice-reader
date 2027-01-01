"""Write separate, wall-occlusion-corrected masks for previous render_polyhedra batches.

Use Blender in background factory mode, with the original fonts and geometry.
RGB, the original labels and boxes are left untouched.
"""
import argparse
from functools import lru_cache
import json
from pathlib import Path
import sys

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_polyhedra as capture
from mark_masks import scoring_mask


@lru_cache(maxsize=None)
def markings(sides, style):
    spec = capture.make_die(sides)
    return {(face, mark.value): capture.make_mark(spec, face, mark, style)
            for face, marks in enumerate(spec.marks) for mark in marks}


def correct(row, stats):
    h, w = row["height"], row["width"]
    mask = np.zeros((h, w), dtype=np.uint8)
    camera = np.array(row["camera_projection"])
    for die in row.get("dice", [row]):
        transform = np.eye(4)
        transform[:3, :3] = np.asarray(die["rotation"]) * die["radius"]
        transform[:3, 3] = die["center"]
        matrix = camera @ transform

        def project(points):
            clip = points @ matrix[:, :3].T + matrix[:, 3]
            return (clip[:, :2]/clip[:, 3:] * [1, -1] + 1) * [w/2, h/2]

        die_type = die["dice_type"]
        details = markings(int(die_type[1:]), die["style"])
        for mark in die["marks"]:
            if not mark["scoring"]:
                continue
            detail = details[mark["face"], die["value"]]
            ink = project(detail.ink)
            delta = np.max(np.abs(np.array(capture.base.box(ink)) - mark["mark_xywh"]))
            if delta > .002:
                raise ValueError(f"Font or geometry mismatch for {row['file']}")
            rim = project(detail.ink + detail.normal * detail.depth)
            visible = scoring_mask(mask.shape, ink, rim, detail.edges)
            if mask[visible].any():
                raise ValueError(f"Mask overlap for {row['file']}")
            mask[visible] = die["mask_id"]
            n = int(visible.sum())
            old = mark["visible_ink_pixels"]
            mark["visible_ink_pixels"] = n
            report = stats.setdefault(die_type, dict(marks=0, changed=0, before=0, after=0))
            report["marks"] += 1
            report["changed"] += int(old != n)
            report["before"] += old
            report["after"] += n

    row["mask"] = "masks-wall/" + Path(row["mask"]).name
    return mask


def run(folder):
    if not bpy.app.background or bpy.data.filepath:
        raise RuntimeError("Use Blender background factory startup without a blend file.")
    if not (folder/"settings.json").is_file():
        raise ValueError("Expected completed render_polyhedra batch")
    settings = json.loads((folder/"settings.json").read_text(encoding="utf-8"))
    if settings.get("mask_method"):
        raise ValueError("Only the initial aperture-based batches need this correction")
    originals = ["labels", "scenes"]
    files = [folder / f"{name}.wall.jsonl" for name in originals]
    if (folder/"wall.json").exists() or any(path.exists() for path in files):
        raise FileExistsError("Correction already started")
    (folder/"masks-wall").mkdir()
    stats = {}
    for name, output in zip(originals, files):
        with (folder / f"{name}.jsonl").open(encoding="utf-8") as src, \
             output.open("x", encoding="utf-8") as dst:
            for line in src:
                row = json.loads(line)
                mask = correct(row, stats)
                capture.base.mask_png(folder / row["mask"], mask)
                dst.write(json.dumps(row, separators=(",", ":")) + "\n")
    with (folder/"wall.json").open("x", encoding="utf-8") as dst:
        json.dump(stats, dst, indent=2)
    print(folder, stats, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", nargs="+", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    for folder in args.folders:
        run(folder)
