"""Score explicitly paired physical 1080p and 4K photos from one native trial."""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path

from compare_capture import outcome
import review_captures as audit
from model_files import digest
from review_captures import read_json, require


def identity(row):
    return row["session"] + "/" + row["frame_id"]


def inventory(row):
    truth = row["truth"]
    require(truth.get("complete", True) and "simulation" not in row,
            "Pair only complete native captures")
    dice = defaultdict(Counter)
    for d in truth["dice"]:
        key = d.get("set") or truth["set"], d["dice_type"], d.get("die_id") or ""
        dice[key][d["value"]] += 1
    return dice


def same_throw(low, high):
    require(low["camera"] != high["camera"], "Use two different cameras")
    require(low["set"] == high["set"], "Different default set or tray")
    a, b = inventory(low), inventory(high)
    require(a.keys() == b.keys(), "Mismatched dice or physical IDs")
    for key in a:
        # Keep dice unreadable on only one camera in the sample. All visible
        # scores must still be consistent with one physical throw.
        left, right = a[key], b[key]
        visible = left | right
        visible.pop(None, None)
        require(left.total() == right.total() and visible.total() <= left.total(),
                "Different scores or counts on the same throw")


def record(stats, row):
    result = row["installed"]
    stats["counts"].update(result["counts"])
    dice, predictions = row["truth"]["dice"], result["predictions"]
    matches = audit.match(dice, predictions)
    for i, die in enumerate(dice):
        band = "under_100" if min(die["die_xywh"][2:]) < 100 else "100_plus"
        counts = Counter(dice=1, readable=int(die["readable"]), missed=0, warning_size=0,
                         accepted=0, withheld=0, accepted_unreadable=0, wrong_type=0, wrong_value=0, right=0)
        if i not in matches:
            counts["missed"] += 1
        else:
            pred = predictions[matches[i]]
            counts["accepted"] += int(pred["Accepted"])
            counts["warning_size"] += int(min(pred["box"][2:]) < 100)
            if not pred["Accepted"]:
                counts["withheld"] += 1
            elif not die["readable"]:
                counts["accepted_unreadable"] += 1
            elif pred["Sides"] != audit.TYPES[die["dice_type"]]:
                counts["wrong_type"] += 1
            elif pred["Guess"] != die["value"]:
                counts["wrong_value"] += 1
            else:
                counts["right"] += 1
        stats["by_size"][band].update(counts)
        stats["by_type"][die["dice_type"]].update(counts)
    return outcome(result["counts"])


def paired(report, pairs):
    require("webcam_profile" not in report["provenance"], "Use a native comparison report")
    rows = {identity(row):row for row in report["frames"]}
    require(len(rows) == len(report["frames"]), "Duplicate frame in report")
    views = {key:dict(counts=Counter(), by_size=defaultdict(Counter), by_type=defaultdict(Counter))
             for key in ("1080p", "4K")}
    results, used, changes = [], set(), Counter()
    for pair in pairs:
        require(len(pair) == 2 and all(key in rows for key in pair), f"Expected two session/frame IDs in {pair}")
        low, high = (rows[key] for key in pair)
        same_throw(low, high)
        scores = []
        for row, (name, stats), size in zip((low, high), views.items(), ([1920,1080], [3840,2160])):
            key = row["session"], row["roll_id"]
            require(key not in used, f"Repeated roll {key}")
            used.add(key)
            require(sorted(row["sensor"][:2], reverse=True) == size, f"Wrong {name} sensor dimensions")
            rate = row.get("camera_fps")
            require(isinstance(rate, (int, float)) and rate >= 15 and (name != "1080p" or rate == 15),
                    f"Expected nominal 1080p/15 and 4K at 15 fps or higher, got {rate} for {name}")
            require(stats.setdefault("camera", row["camera"]) == row["camera"], "Camera changed between pairs")
            stats.setdefault("nominal_fps", Counter())[str(rate)] += 1
            scores.append(record(stats, row))
        changes[" / ".join(scores)] += 1
        results.append(dict(frames=pair, outcomes=scores))
    require(results, "No paired rolls")
    return dict(physical_rolls=len(results), unpaired_frames=len(rows)-len(used), cameras=views,
                outcomes_1080p_then_4K=changes, pairs=results,
                missing_types=sorted(set(audit.TYPES)-set(views["1080p"]["by_type"])))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("pairs", type=Path, help="CSV rows of session/frame IDs, 1080p first, 4K second, no header")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        with args.pairs.open(encoding="utf-8-sig", newline="") as f:
            summary = paired(read_json(args.report), csv.reader(f, skipinitialspace=True))
        summary.update(report_sha256=digest(args.report), pairs_sha256=digest(args.pairs))
        with args.output.open("x", encoding="utf8") as f:
            json.dump(summary, f, indent=2, allow_nan=False)
        print(summary["physical_rolls"], "paired rolls", summary["outcomes_1080p_then_4K"])
        print(args.output)
    except (KeyError, TypeError, ValueError, OSError, csv.Error) as exc:
        parser.error(str(exc))
