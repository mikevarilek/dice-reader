"""Score saved desktop decisions against explicit schema-2 human annotations.

Read-only and local. See docs/guides/physical-rolls.md for the recording protocol.
"""
import argparse
from collections import Counter, defaultdict
import json
from math import atan, degrees, hypot, isfinite
from pathlib import Path
import re

from PIL import Image

from webcam_profiles import geometry


CAPTURE_ROOT = Path(__file__).resolve().parents[2]/"local-data/captures"
TYPES = {f"d{n}": n for n in (4, 6, 8, 10, 12, 20)}
KEYS = ("session", "roll_id", "frame_id")
GROUP = ("source", "mode", "set", "input", "reference")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def region(box, minimum=1):
    require(isinstance(box, list) and len(box) == 4 and all(type(n) is int for n in box),
            "rectangle needs four integers")
    x, y, w, h = box
    require(min(x, y) >= 0 and min(w, h) >= minimum, "invalid rectangle")
    return x, y, x+w, y+h


def contains(outer, inner, minimum=1):
    x, y, u, v = region(outer)
    a, b, c, d = region(inner, minimum)
    return x <= a < c <= u and y <= b < d <= v


def iou(a, b):
    x, y, u, v = region(a)
    i, j, k, l = region(b)
    overlap = max(0, min(u, k)-max(x, i)) * max(0, min(v, l)-max(y, j))
    return overlap / ((u-x)*(v-y)+(k-i)*(l-j)-overlap)


def overlaps_die(box, dice):
    x,y,u,v=region(box)
    for d in dice:
        i,j,k,l=region(d["die_xywh"])
        if max(x,i)<min(u,k) and max(y,j)<min(v,l):
            return True
    return False


def single_photo(p):
    return (p.get("manual_boxes") is False and p.get("camera") is None and not p["synthetic"]
            and p["source"].startswith("CROP"))


def projection(p, lens):
    """Full camera pixels, even when boxes refer to a cropped tray."""
    if lens is None:
        return None
    w,h,left,top = geometry(p)
    require(isinstance(lens,dict) and lens.get("source") in (
        "driver_frame","driver_format","driver_diagonal_estimate","driver_35mm_estimate",
        "measured","manual_diagonal","manual_horizontal"), "invalid camera lens source")
    focal,center = lens.get("focal_length_px"),lens.get("principal_point_px")
    require(all(isinstance(pair,list) and len(pair)==2 and
                all(type(v) in (int,float) and isfinite(v) and v>0 for v in pair)
                for pair in (focal,center)), "invalid camera intrinsics")
    require(center[0]<w and center[1]<h and all(.06*max(w,h)<v<60*max(w,h) for v in focal),
            "camera intrinsics outside sensor limits")
    fields = (lens.get(k+"_fov_deg") for k in ("horizontal","vertical","diagonal"))
    require(all(type(v) in (int,float) and isfinite(v) and 0<v<180 for v in fields),
            "invalid camera field of view")
    return focal[0],focal[1],center[0]-left,center[1]-top


def view_angle(optics, box):
    if optics is None:
        return None
    fx,fy,cx,cy = optics
    x,y,w,h = box
    return degrees(atan(hypot((x+w/2-cx)/fx, (y+h/2-cy)/fy)))


def check_angle(optics, row, box):
    value = row.get("view_angle_deg")
    if value is None:
        require(optics is None, "missing die viewing angle")
    else:
        require(optics is not None and type(value) in (int,float) and isfinite(value) and
                abs(value-view_angle(optics,box))<1e-6, "viewing angle disagrees with die box")


def check_predictions(p, frame, optics=None):
    require(isinstance(p["predictions"], list) and len(p["predictions"]) <= 12, "invalid proposals")
    require(p.get("total") is None or type(p["total"]) is int, "invalid total")
    require(isinstance(p["decision"], str) and p["decision"].strip(), "invalid decision")
    for r in p["predictions"]:
        require(contains(frame, r["box"]), "prediction outside frame")
        check_angle(optics,r,r["box"])
        n, value = r["Sides"], r["Guess"]
        require(type(r["Accepted"]) is bool and type(n) is int and (n == 0 or n in TYPES.values())
                and type(value) is int and (1 if r["Accepted"] else 0) <= value <= n,
                "invalid predicted type, value or acceptance")
        if r.get("evidence") is not None:
            require(all(type(r["evidence"][k]) in (int, float) and isfinite(r["evidence"][k])
                        for k in ("X", "Y")), "invalid scoring center")


def check(p, a, width, height, *, allow_unscored=False):
    require(all(isinstance(p[k], str) and p[k].strip() and p[k] == a[k] for k in KEYS),
            "frame and annotation IDs differ")
    require(type(p["width"]) is int and type(p["height"]) is int and
            (p["width"], p["height"]) == (width, height), "saved frame dimensions differ")
    geometry(p)
    require(type(p["synthetic"]) is bool and p["synthetic"] is a["synthetic"], "source mismatch")
    require(type(a["schema"]) is int and a["schema"] == 2 and isinstance(a["dice"], list),
            "expected schema 2 labels")
    complete, skipped = a.get("complete", True), a.get("skipped_boxes", [])
    require(isinstance(skipped, list) and complete is (not skipped) and
            all(contains([0, 0, width, height], box, 4) for box in skipped),
            "invalid skipped boxes or completion state")
    require(a["empty"] is (complete and not a["dice"]),
            "notes only or conflicting empty label")
    require(isinstance(a.get("set", ""), str) and isinstance(p["mode"], str) and p["mode"].strip()
            and isinstance(p["source"], str), "invalid set, mode or source")
    require(type(p["expected"]) is int and 1 <= p["expected"] <= 12, "invalid expected count")
    if allow_unscored and all(p.get(k) is None for k in ("predictions","decision","total")):
        # A camera snapshot without an empty reference has no reader decision.
        # Only the label importer can take this path. Never score it as a miss.
        require(bool(p.get("camera")) and not p["synthetic"], "expected camera snapshot")
        p = dict(p, predictions=[], decision="Unscored")
    for key in ("manual_boxes", "confirmed_frame"):
        require(key not in p or type(p[key]) is bool, f"invalid {key}")
    require(p.get("camera") is None or (isinstance(p["camera"], str) and not p["synthetic"]),
            "invalid camera source")
    require(not p.get("manual_boxes") or (not p["synthetic"] and p.get("camera") is None
            and p["source"].startswith("CROP")), "conflicting manual input")
    frame = [0, 0, width, height]
    # The only mode allowed to use the photo itself as one classification
    # region is Numbered d6. Never bypass matching for an automatic tray.
    if single_photo(p):
        require(p["mode"] == "Numbered d6" and p["expected"] == 1 and
                len(p["predictions"]) == 1 and p["predictions"][0]["box"] == frame,
                "invalid whole-photo input")
    optics = projection(p,p.get("camera_lens"))
    check_predictions(p, frame, optics)
    live = p.get("live_decision")
    if live is not None:
        require(isinstance(live, dict) and live.get("roll_id") == p["roll_id"]
                and p["source"].startswith("AUTO    /") and p.get("confirmed_frame") is False,
                "invalid live decision for snapshot")
        check_predictions(live, frame, projection(p,live.get("camera_lens")))
    origins = a.get("proposal_boxes", [None] * len(a["dice"]))
    require(isinstance(origins, list) and len(origins) == len(a["dice"]), "invalid proposal history")
    for i, d in enumerate(a["dice"]):
        require(isinstance(d.get("die_id", ""), str), "invalid die ID")
        require(origins[i] is None or d.get("suggested") is True, "unmarked proposed box")
        box, mark = d["die_xywh"], d["mark_xywh"]
        require(contains(frame, box, 4), "die outside frame")
        check_angle(optics,d,box)
        require(all(iou(box, other["die_xywh"]) <= .5 for other in a["dice"][:i]),
                "duplicate or overlapping reference dice")
        require(mark is None or contains(box, mark, 2), "mark outside die")
        if "suggested" in d:
            require(type(d["suggested"]) is bool and
                    (not d["suggested"] or any(r["box"] == (box if origins[i] is None else origins[i])
                                                    for r in p["predictions"])),
                    "invalid suggested box")
        require(d["dice_type"] in TYPES and type(d["readable"]) is bool, "invalid type or readability")
        sides, value, text = TYPES[d["dice_type"]], d["value"], d["text"]
        zero = (sides, value, text) == (10, 10, "0")
        convention = "apex" if sides == 4 else "zero-ten" if zero else "top"
        require(d["convention"] == convention, "incorrect reading convention")
        if d["readable"]:
            require(type(value) is int and 1 <= value <= sides and (zero or text == str(value)),
                    "invalid score or printed mark")
        else:
            require(value is None and text is None and mark is None, "unreadable die has a result")

    rejected = a.get("no_die_boxes", [])
    require(isinstance(rejected, list), "invalid no-die list")
    boxes = [d["die_xywh"] for d in a["dice"]]
    for label in rejected:
        require(isinstance(label, dict) and type(label.get("suggested")) is bool, "invalid no-die label")
        box = label.get("box_xywh")
        require(contains(frame, box, 4), "no-die box outside frame")
        require(all(iou(box, other) <= .5 for other in boxes), "conflicting no-die box")
        origin = label.get("proposal_xywh")
        if label["suggested"]:
            require(contains(frame, origin) and any(r["box"] == origin for r in p["predictions"]),
                    "invalid no-die proposal")
        else:
            require(origin is None, "unexpected no-die proposal")
        boxes.append(box)


def tag(p, a):
    source = "demo" if p["synthetic"] else "camera" if p.get("camera") is not None else "imported"
    if source == "camera" and p["source"].startswith("AUTO    /"):
        method = "automatic count, burst" if p.get("confirmed_frame") else "automatic count, single"
    elif source == "imported" and p["source"].startswith("PHOTO    /"):
        method = "automatic count, photo"
    elif source == "camera":
        method = "burst" if p.get("confirmed_frame") else "single" if "confirmed_frame" in p else "unknown camera"
    elif p.get("manual_boxes"):
        method = "manual boxes"
    elif source == "imported" and "manual_boxes" not in p:
        method = "unknown input"
    elif single_photo(p):
        method = "single photo"
    else:
        method = "tray"
    labels = a["dice"]
    if not labels:
        reference = "empty"
    elif any(d.get("suggested") for d in labels):
        reference = "suggested"
    else:
        reference = "drawn" if all("suggested" in d for d in labels) else "unknown boxes"
    return source, p["mode"], a.get("set", "").strip() or "no set ID", method, reference


def match(truth, observed):
    """Maximize count, then total IoU. The reader returns at most 12 proposals."""
    # A greedy first match can take the only eligible proposal for another die.
    # Matching uses geometry only, never the predicted labels or scores.
    states = {0: (0., ())}
    for i, d in enumerate(truth):
        candidates = [(j, iou(d["die_xywh"], r["box"])) for j, r in enumerate(observed)]
        before = list(states.items())
        for j, overlap in candidates:
            if overlap < .5:
                continue
            for used, (score, pairs) in before:
                mask = used | (1 << j)
                if used != mask and (mask not in states or score+overlap > states[mask][0]):
                    states[mask] = (score+overlap, pairs+((i, j),))
    return dict(max(states.values(), key=lambda v: (len(v[1]), v[0]))[1])


def compare(p, a, by_type=None):
    require(a.get("complete", True) is True and not a.get("skipped_boxes"), "incomplete labels")
    truth, observed = a["dice"], p["predictions"]
    counts = Counter(frames=1, predictions=len(observed), accepted=sum(r["Accepted"] for r in observed))
    if a.get("no_die_boxes"):
        counts["marked_no_die"] = len(a["no_die_boxes"])
    # Numbered d6 with no selection classifies the whole photo. Its reported
    # rectangle covers the frame, so this is an association, never a detection.
    if single_photo(p):
        matches = {0: 0} if len(truth) == len(observed) == 1 else {}
    else:
        matches = match(truth, observed)
    counts["extra"] = len(observed)-len(matches)
    counts["accepted_extra"] = sum(r["Accepted"] for j, r in enumerate(observed)
                                   if j not in matches.values())
    for i, d in enumerate(truth):
        one = Counter(dice=1, marks=int(d["mark_xywh"] is not None))
        one["readable" if d["readable"] else "unreadable"] += 1
        if i not in matches:
            one["missed"] += 1
        else:
            one["matched"] += 1
            r = observed[matches[i]]
            same = r["Sides"] == TYPES[d["dice_type"]]
            one["type_correct"] += int(same)
            if d["readable"]:
                if d["mark_xywh"] is not None and r.get("evidence") is not None:
                    x, y, u, v = region(d["mark_xywh"])
                    point = r["evidence"]
                    one["mark_estimates"] += 1
                    one["inside_mark"] += int(x <= point["X"] < u and y <= point["Y"] < v)
                one["readable_matched"] += 1
                ok = same and r["Guess"] == d["value"]
                one["readable_type_correct"] += int(same)
                one["raw_joint"] += int(ok)
                if r["Accepted"]:
                    one["right" if ok else "wrong"] += 1
            elif r["Accepted"]:
                one["accepted_unreadable"] += 1
        counts.update(one)
        if by_type is not None:
            by_type.setdefault(d["dice_type"], Counter()).update(one)

    # Older captures have only the visible decision. A contradictory numeric
    # field must never turn an incorrect display into an exact roll.
    display = re.fullmatch(r"Total\s+(\d+)", p["decision"].strip())
    shown = int(display[1]) if display else None
    total = p.get("total", shown)
    sent = total is not None or shown is not None
    consistent = shown == total and (not sent or (
        len(observed) == p["expected"] and all(r["Accepted"] for r in observed)
        and total == sum(r["Guess"] for r in observed)))
    if not consistent:
        counts["inconsistent"] += 1
    if not truth:
        counts.update(empty=1, empty_with_boxes=int(bool(observed)), empty_sent=int(sent))
    elif counts["unreadable"]:
        counts.update(unreadable_rolls=1, unreadable_sent=int(sent))
    else:
        counts["readable_rolls"] += 1
        if not sent:
            counts["withheld"] += 1
        else:
            wanted = sum(d["value"] for d in truth)
            counts["incorrect_sum"] += int(shown != wanted)
            exact = consistent and shown == wanted and counts["right"] == len(truth) and not counts["extra"]
            counts["exact" if exact else "wrong_roll"] += 1
    if truth and not p["source"].startswith(("AUTO    /", "PHOTO    /")) and p["expected"] != len(truth):
        counts["count_setting_mismatch"] += 1
    return counts


def read_json(path):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    require(isinstance(data, dict), "invalid JSON object")
    return data


def reason(error):
    if isinstance(error, OSError):
        return type(error).__name__  # Avoid printing private paths and OS messages.
    if isinstance(error, (SyntaxError, Image.DecompressionBombError)):
        return "invalid frame image"
    if isinstance(error, KeyError):
        return f"missing field {error}"
    if isinstance(error, (json.JSONDecodeError, UnicodeError, TypeError)):
        return "invalid JSON or field type"
    return str(error)


def audit(folder, frames=False, by_type=None, sessions=(), *, skip_corrupt=False):
    skipped = Counter()
    breakdown = defaultdict(Counter)
    candidates = []
    errors = (OSError, ValueError, KeyError, TypeError, SyntaxError, OverflowError, Image.DecompressionBombError)
    for path in sorted(folder.glob("*/*/prediction.json")):
        if sessions and path.parent.parent.name not in sessions:
            continue
        try:
            p = read_json(path)
            require(all(isinstance(p[k], str) and p[k].strip() for k in KEYS) and
                    path.parent.name == p["frame_id"] and path.parent.parent.name == p["session"],
                    "invalid folder or frame ID")
            if p.get("predictions") is None and p.get("decision") is None and p.get("total") is None:
                skipped["no saved decision"] += 1
                continue
            if p.get("decision") == "Drag a tight box around each die" and not p.get("predictions"):
                skipped["awaiting photo selection"] += 1
                continue
            # JavaScriptSerializer encodes UTC as /Date(milliseconds)/.
            time = re.fullmatch(r"/Date\((\d+)\)/", p["time"])
            require(time is not None, "invalid timestamp")
            candidates.append((int(time[1]), path, p))
        except errors as exc:
            if not skip_corrupt:
                raise ValueError(f"Damaged record {path.parent.name}: {reason(exc)}. Use --skip-corrupt to omit it.") from exc
            skipped[reason(exc)] += 1

    seen = set()
    unique = defaultdict(set)
    for _, path, p in sorted(candidates):
        roll = p["session"], p["roll_id"]
        if not frames and roll in seen:
            skipped["repeated decision"] += 1
            continue
        # Choose before reading annotations. Never cherry-pick a labeled
        # retry in place of an unlabeled or unsuccessful first decision.
        seen.add(roll)
        annotation = path.with_name("annotation.json")
        if not annotation.is_file():
            skipped["no labels"] += 1
            continue
        try:
            a = read_json(annotation)
            with Image.open(path.with_name("frame.png")) as image:
                require(image.format == "PNG", "expected frame.png")
                check(p, a, *image.size)
                image.verify()
            if not a.get("complete", True):
                skipped["incomplete labels"] += 1
                continue
            key = tag(p, a)
            per_type = by_type.setdefault(key, {}) if by_type is not None else None
            counts = compare(p, a, per_type)
            unique[key].add(roll)
            breakdown[key].update(counts)
            breakdown[key]["roll_ids"] = len(unique[key])
        except errors as exc:
            if not skip_corrupt:
                raise ValueError(f"Damaged record {path.parent.name}: {reason(exc)}. Use --skip-corrupt to omit it.") from exc
            skipped[reason(exc)] += 1
    return breakdown, skipped


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", type=Path,
                        default=CAPTURE_ROOT)
    parser.add_argument("--session", action="append", help="Include just this session ID. Repeat to combine sessions.")
    parser.add_argument("--frames", action="store_true", help="Include retries as correlated frames")
    parser.add_argument("--by-type", action="store_true", help="Break down the matched and missed dice")
    parser.add_argument("--skip-corrupt", action="store_true", help="Report and omit damaged records")
    args = parser.parse_args()
    if not args.folder.is_dir():
        parser.error("No capture directory")
    details = {}
    try:
        groups, skipped = audit(args.folder, args.frames, details, args.session,skip_corrupt=args.skip_corrupt)
    except ValueError as exc:
        parser.error(str(exc))
    print("All saved decisions including retries" if args.frames else "First saved decision per roll ID")
    for key, counts in sorted(groups.items()):
        result = dict(zip(GROUP, key), counts=counts)
        if args.by_type:
            result["by_type"] = details[key]
        print(json.dumps(result, sort_keys=True))
    if not groups:
        print("No scored decisions.")
    print("Skipped", json.dumps(skipped, sort_keys=True))
