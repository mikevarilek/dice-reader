"""Compare exposures and lettering in the paired wood-layout controls.

Run after audit_pixels.py --side-marks on all three layouts. All images
and manifests are read-only inputs. See docs/guides/mesh-audit.md for the protocol.
"""
import argparse
from collections import Counter
import json
from pathlib import Path

import numpy as np
from PIL import Image

from audit_geometry import require, close


def inputs(root, cache, layout):
    name = "neighbors-" + layout
    folder = root / ("poly-" + name)
    rows = {}
    for group in ("labels", "scenes"):
        for line in (folder / (group + ".jsonl")).read_text(encoding="utf8").splitlines():
            row = json.loads(line)
            pair = row["pair_id"]
            require(pair not in rows and row["layout"] == layout, "duplicate pair or layout mismatch")
            rows[pair] = row
    side = {}
    for item in json.loads((cache / (name + "-all.json")).read_text(encoding="utf8")):
        key = item["file"], item["mask_id"]
        require(key not in side, "duplicate RGB sidecar record")
        side[key] = {(m["face"], m["text"]): m for m in item["adjacent"]}
        require(len(side[key]) == len(item["adjacent"]), "duplicate side mark")
    require(len(rows) == 199 and len(side) == 288, "expected 180 crops, 18 rolls and one empty")
    return folder, rows, side


def raster(folder, row, key):
    with Image.open(folder / row[key]) as im:
        return np.asarray(im.convert("RGB") if key == "file" else im, dtype=np.int16)


def corresponding(a, b):
    # Pair faces using their projected geometry. On a d4 three marks share
    # each face. Resolve the tie by position. No text enters the pairing.
    require(len(a) == len(b), "number of front-facing inscriptions changed")
    def distances(field):
        x, y = [np.array([np.mean(m[field], axis=0) for m in row]) for row in (a, b)]
        return np.linalg.norm(x[:, None] - y, axis=2)
    cost = distances("face_polygon") * 1000 + distances("quad")
    indices = cost.argmin(1)
    require(len(set(indices)) == len(a), "ambiguous neighboring positions")
    for x, idx in zip(a, indices):
        y = b[idx]
        # Allow the start vertex to move around the boundary.
        p, q = np.array(x["face_polygon"]), np.array(y["face_polygon"])
        delta = min(np.max(np.abs(p - np.roll(q, k, axis=0))) for k in range(len(q)))
        require(delta < .0002 and x["scoring"] == y["scoring"], "face alignment changed")
        yield x, y


def compare(standard, other):
    root, rows, marks = standard
    alt_root, alt_rows, alt_marks = other
    require(set(rows) == set(alt_rows), "different pair IDs")
    side = Counter()
    shifted = Counter()
    changed = Counter()
    by_type = Counter()
    max_offset = max_quad = 0.
    score_delta = []
    for pair, a in rows.items():
        b = alt_rows[pair]
        for key in ("file","rig","width","height","lighting","exposure","focus","fstop","render_seed"):
            require(a[key] == b[key], f"{pair} {key} differs")
        for key in ("lens", "camera_position", "camera_projection"):
            close(a[key], b[key], f"{pair} camera changed", .0001)
        mask = raster(root, a, "mask")
        require(np.array_equal(mask, raster(alt_root, b, "mask")), f"{pair} scoring mask differs")
        rgb = np.abs(raster(root, a, "file") - raster(alt_root, b, "file")).mean(2)
        left, right = a.get("dice", [a]), b.get("dice", [b])
        require(len(left) == len(right), "different counts")
        for d, e in zip(left, right):
            for key in ("dice_type","value","text","style","mask_id","yaw","radius"):
                require(d[key] == e[key], f"{pair} {key} differs")
            n = d["dice_type"]
            by_type[n] += 1
            key = a["file"], d["mask_id"]
            score_delta.append(float(rgb[mask == d["mask_id"]].mean()))
            for x, y in corresponding(d["marks"], e["marks"]):
                if x["scoring"]:
                    require(x["text"] == y["text"], "result changed")
                    max_quad = max(max_quad,float(np.abs(np.array(x["quad"])-y["quad"]).max()))
                    continue
                p = marks[key][x["face"], x["text"]]
                q = alt_marks[key][y["face"], y["text"]]
                distance = np.linalg.norm(np.array(p["center"]) - q["center"])
                max_offset = max(max_offset,float(distance))
                if np.dot(x["up"], y["up"]) < np.cos(np.deg2rad(3)):
                    shifted[n] += 1
                side["positions"] += 1
                if x["text"] != y["text"]:
                    changed[n] += 1
                    if p["large"] and q["large"]:
                        side["large_in_both"] += 1
                        if p["guess"] == p["text"] and q["guess"] == q["text"]:
                            side["both_match"] += 1
    require(max_quad < .0002, "scoring inscription position changed")
    require(sum(by_type.values()) == 288, "missing dice")
    return dict(pairs=len(rows),dice=by_type,side=side,changed_numbers=changed,
                up_changed_over_3_deg=shifted,max_side_center_displacement=max_offset,
                max_result_quad_delta=max_quad,mean_score_rgb_delta=float(np.mean(score_delta)),
                max_score_rgb_delta=max(score_delta),any_score_rgb_change=sum(v>0 for v in score_delta))


def main():
    root = Path(__file__).resolve().parents[2] / "render-review"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache",type=Path,default=root/"poly-checks")
    parser.add_argument("--output",type=Path)
    args = parser.parse_args()
    standard = inputs(root,args.cache,"standard")
    report = {mode: compare(standard,inputs(root,args.cache,mode))
              for mode in ("reflected","scrambled")}
    result = json.dumps(report,indent=2)
    print(result)
    if args.output:
        args.output.write_text(result+"\n",encoding="utf8")


if __name__ == "__main__":
    main()
