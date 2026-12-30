"""Validate the Blender generator's label files, visible ink bounds and face consistency."""
import argparse
from collections import Counter, defaultdict
from itertools import product
import json
from pathlib import Path

import numpy as np
from PIL import Image


def straighten(mask, corners):
    # A homography maps the canonical upright square to the camera image.
    xy = np.array([[0,0], [1,0], [1,1], [0,1]])
    matrix = []
    for (x,y), (u,v) in zip(xy, corners):
        matrix += [[x,y,1,0,0,0,-x*u,-y*u], [0,0,0,x,y,1,-x*v,-y*v]]
    coeff = np.linalg.solve(matrix, corners.flatten())
    y, x = (np.indices((96,96)) + .5)/96
    uv = np.append(coeff,1).reshape(3,3) @ np.array([x,y,np.ones_like(x)]).reshape(3,-1)
    ix, iy = (uv[:2] / uv[2]).astype(int)
    return mask[iy, ix].reshape(96,96)


def check(folder):
    settings = json.loads((folder/"settings.json").read_text())
    combos = list(product(settings["rigs"], settings["styles"], range(1,7)))
    counts, views, seen = Counter(), defaultdict(list), set()
    trays = Counter()
    for filename in ("labels.jsonl","scenes.jsonl"):
        for line in (folder/filename).read_text().splitlines():
            row = json.loads(line)
            assert row["roll_id"] not in seen and row["source"] == "synthetic"
            seen.add(row["roll_id"])
            with Image.open(folder/row["file"]) as image:
                w,h = image.size
                assert image.mode == "RGB"
                image.load()
            with Image.open(folder/row["mask"]) as image:
                mask = np.array(image)
            assert mask.shape == (h,w)
            if "dice" in row:
                assert (w,h) == (960,640)
                trays[row["rig"],bool(row["dice"])] += 1
            else:
                assert (w,h) == (320,320)
                assert row["file"].endswith(f"_{row['value']}.png")
                counts[row["rig"], row["style"], row["value"]] += 1
            dice = row.get("dice",[row])
            assert set(np.unique(mask)) == set(range(len(dice)+1))
            for d in dice:
                assert d["style"] in settings["styles"] and d["dice_type"] == "d6"
                x,y,bw,bh = d["die_xywh"]
                a,b,mw,mh = d["mark_xywh"]
                assert 0 <= x <= a < a+mw <= x+bw <= w and 0 <= y <= b < b+mh <= y+bh <= h
                corners = np.array(d["top_corners"])
                assert corners.shape == (4,2) and (corners >= 0).all() and (corners < [w,h]).all()
                ink = mask == d["mask_id"]
                yy, xx = np.where(ink)
                assert len(xx) > 100
                bounds = [xx.min()+.5, yy.min()+.5, xx.max()+.5, yy.max()+.5]
                assert np.max(np.abs(np.array(bounds)-[a,b,a+mw,b+mh])) < 3, row["file"]
                views[d["style"],d["value"]].append(straighten(ink, corners))
    assert counts == Counter({key:settings["poses"] for key in combos})
    if settings["trays"]:
        for rig in settings["rigs"]:
            assert trays[rig,False] == 1 and trays[rig,True] == settings["trays"]
    worst = 1
    for key, masks in views.items():
        stack = np.stack(masks)
        median = stack.mean(axis=0) > .5
        overlap = (stack & median).sum((1,2)) / (stack | median).sum((1,2))
        assert overlap.min() > .72, (key, overlap.min())
        worst = min(worst, overlap.min())
    print(len(seen), "frames,", sum(counts.values()), "crops,", sum(trays.values()), "tray views")
    print(sum(map(len,views.values())), "dice,", len(views), "face/style groups, worst upright mask IoU", round(worst,3))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    check(parser.parse_args().folder)
