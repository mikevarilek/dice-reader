"""Check challenge data integrity without running a reader or inspecting predictions."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image


def check(ok, row, description):
    if not ok:
        raise ValueError(f"{row['file']}: {description}")


def audit(folder):
    settings = json.loads((folder/"settings.json").read_text(encoding="utf-8"))
    rows = [json.loads(line) for line in (folder/"scenes.jsonl").read_text(encoding="utf-8").splitlines()]
    split = settings["split"]
    expected = {case: settings["per_category"] for case in settings["categories"]}
    expected["empty"] = len(settings["rigs"])
    if Counter(row["challenge"] for row in rows) != expected:
        raise ValueError(f"{folder} has missing or duplicate cases")
    references = {r["rig"]: r["file"] for r in rows if r["challenge"] == "empty"}
    for key in ("file", "mask", "roll_id"):
        if len({row[key] for row in rows}) != len(rows):
            raise ValueError(f"{folder} duplicate {key}")
    for row in rows:
        case = row["challenge"]
        shape = row["height"], row["width"]
        check(row["source"] == "synthetic" and row["split"] == split, row, "source or split")
        check(references.get(row["rig"]) == row["empty_file"], row, "wrong empty reference")
        check(row["expected_count"] == int(case != "empty"), row, "expected count")
        check(row["reject_roll"] == (case != "control"), row, "expected decision")
        count = 2 if case == "touching" else int(case in ("control", "hand", "clutter", "clipped"))
        check(len(row["dice"]) == row["physical_count"] == count, row, "physical count")
        with Image.open(folder/row["file"]) as image:
            check(image.mode == "RGB" and image.size == shape[::-1], row, "RGB format")
            image.verify()
        with Image.open(folder/row["mask"]) as image:
            check(image.mode == "L" and image.size == shape[::-1], row, "mask format")
            mask = np.asarray(image)
        check(mask.max() <= count, row, "mask contains unassigned IDs")
        for i, die in enumerate(row["dice"], 1):
            check(die["style"] in settings["styles"], row, "material from another split")
            x, y, w, h = die["die_xywh"]
            check(min(x, y) >= 0 and min(w, h) >= 34 and x+w <= shape[1]+.001
                  and y+h <= shape[0]+.001, row, "invalid visible box")
            check((die["die_xywh"] != die["full_die_xywh"]) == (case == "clipped"),
                  row, "clipping label")
            upright = case in ("control", "touching")
            check(die["readable"] == upright, row, "readability condition")
            px, ref = die["visible_pixels"], die["unobstructed_pixels"]
            check(die["mask_id"] == i and px == np.count_nonzero(mask == i), row, "mask area")
            check(ref > 0 and (px == ref if upright else 4*px <= ref), row, "visibility threshold")
            check(round(px/ref, 6) == die["visible_fraction"], row, "visible fraction")
        if case == "touching":
            a, b = row["dice"]
            separation = math.dist(a["center"], b["center"])
            expected_distance = (a["radius"]+b["radius"])/math.sqrt(3)
            check(a["dice_type"] == b["dice_type"] == "d6"
                  and abs(separation-expected_distance)<1e-5, row, "contact distance")
            direction = (np.asarray(a["center"])-b["center"])/separation
            for die in (a, b):
                check(np.max(np.abs(direction @ die["rotation"])) > .999999,
                      row, "contacts must be on parallel faces")
    print(f"{split}: {len(rows)-len(references)} trials, {len(references)} references, checks passed")
    return settings, {r["roll_id"] for r in rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", nargs="+", type=Path)
    args = parser.parse_args()
    seen = set()
    prior = []
    for folder in args.folders:
        settings, identifiers = audit(folder)
        if seen & identifiers:
            raise ValueError("Repeated roll IDs across partitions")
        seen.update(identifiers)
        for other in prior:
            if other["split"] == settings["split"]:
                continue
            if "train" in (other["split"], settings["split"]) and other["seed"] == settings["seed"]:
                raise ValueError("Use distinct training and evaluation seeds")
            for key in ("rigs", "styles"):
                if set(settings[key]) & set(other[key]):
                    raise ValueError(f"Shared {key} across development and held-out challenges")
        prior.append(settings)

