"""Convert human or agent edits to schema 2 and compare independent readings."""
import re

from review_captures import TYPES, check, iou, projection, read_json, require, view_angle
from prepare_captures import overlaps_die

NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,47}")
DEVICE = re.compile(r"con|prn|aux|nul|com[0-9]|lpt[0-9]")


def valid_name(name):
    return isinstance(name, str) and NAME.fullmatch(name) and not DEVICE.fullmatch(name) and name != "all"


def original_labels(a):
    if not a:
        return None
    return dict(set=a.get("set", ""), dice=[
        dict(**({"set":d["set"]} if d.get("set") else {}), type=d["dice_type"], text=d["text"], box=d["die_xywh"], mark=d["mark_xywh"], die_id=d.get("die_id", ""))
        for d in a["dice"]], no_die=[d["box_xywh"] for d in a.get("no_die_boxes", [])])


def annotation(p, labels, *, approved=False):
    """Reviewed examples remain assisted. Never pass them as independent hand boxes."""
    require(isinstance(labels, dict) and isinstance(labels["set"], str) and
            isinstance(labels["dice"], list) and isinstance(labels["no_die"], list), "Invalid labels")
    dice, ids = [], set()
    if approved:
        require(not labels["set"] or valid_name(labels["set"]), "Invalid optional set ID")
    for d in labels["dice"]:
        typ, text, identifier = d["type"], d["text"], d["die_id"]
        require(typ in TYPES and isinstance(identifier, str), "Invalid die type or ID")
        if approved:
            group = d.get("set",labels["set"])
            require((not group or valid_name(group)) and (not identifier or (valid_name(identifier) and identifier!="unknown" and (group,identifier) not in ids)),
                    "Use a unique set and physical ID for each die")
            ids.add((group,identifier))
        zero = typ == "d10" and text == "0"
        require(text is None or (isinstance(text, str) and text.isascii() and text.isdecimal()),
                "Use printed digits or null")
        require(text is not None or d["mark"] is None, "Unreadable die has a mark")
        if approved:
            require(text is None or d["mark"] is not None, "Box the readable scoring mark")
        value = None if text is None else 10 if zero else int(text)
        dice.append(dict(**({"set":d["set"]} if "set" in d else {}), die_xywh=d["box"], mark_xywh=d["mark"], dice_type=typ, die_id=identifier,
                         value=value, text=text, readable=text is not None,
                         convention="apex" if typ == "d4" else "zero-ten" if zero else "top"))
    if "camera_lens" in p:
        optics = projection(p,p["camera_lens"])
        for d in dice:
            d["view_angle_deg"] = view_angle(optics,d["die_xywh"])
    # Retain original proposal geometry for negative labels when it is known.
    negatives = []
    for box in labels["no_die"]:
        suggested = any(r["box"] == box for r in p.get("predictions") or [])
        negatives.append(dict(box_xywh=box, suggested=suggested, proposal_xywh=box if suggested else None))
    a = dict(session=p["session"], roll_id=p["roll_id"], frame_id=p["frame_id"], schema=2,
             synthetic=False, set=labels["set"], empty=not dice, dice=dice, no_die_boxes=negatives,
             assisted=True, human_approved=approved)
    check(p, a, p["width"], p["height"], allow_unscored=True)
    for box in labels["no_die"]:
        require(not overlaps_die(box, dice), "A no-die region intersects a labeled die")
    return a


def differences(first, second):
    if len(first["dice"]) != len(second["dice"]):
        return ["die count"]
    conflicts = set()
    remaining = list(second["dice"])
    for die in first["dice"]:
        other = max(remaining, key=lambda d: iou(die["box"], d["box"]))
        remaining.remove(other)
        if iou(other["box"], die["box"]) < .7:
            conflicts.add("body box")
        if (other["type"], other["text"]) != (die["type"], die["text"]):
            conflicts.add("type or print")
        if die["mark"] and other["mark"] and iou(die["mark"], other["mark"]) < .5:
            conflicts.add("scoring box")
    if sorted(first["no_die"]) != sorted(second["no_die"]):
        conflicts.add("no-die regions")
    return sorted(conflicts)


def agent_result(job, name, p, reasons):
    path = job/(name+".json")
    if not path.exists():
        return None
    try:
        data = read_json(path)
        require(data["id"] == job.name and isinstance(data["agent"], str) and data["agent"].strip() and
                isinstance(data["notes"], str) and type(data["complete"]) is bool, "Invalid agent response")
        annotation(p, data["labels"])
        if not data["complete"]:
            reasons.append(name+" flagged uncertainty")
        return data
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        reasons.append(f"Invalid {name} response ({exc})")
        return None


def assess(job, p, human):
    """Queue exceptions for another reading, never promote a prediction on agreement alone."""
    reasons = []
    draft = agent_result(job, "draft", p, reasons)
    second = agent_result(job, "check", p, reasons)
    resolution = agent_result(job, "resolution", p, reasons)
    if draft and second and str(draft.get("run_id",draft["agent"])).strip()==str(second.get("run_id",second["agent"])).strip():
        reasons.append("Second reviewer must use a distinct run")
        second=None
    notes = "\n".join(r["agent"]+" \u2014 "+r["notes"] for r in (draft, second, resolution) if r)
    base = (resolution or second or draft or {}).get("labels") or human or dict(set="", dice=[], no_die=[])
    labels = dict(base, set=(human or {}).get("set") or base["set"])
    if human and base is not human:
        # Associate saved IDs by an unambiguous location, never by agent order.
        for d in labels["dice"]:
            d["die_id"]=""
            d.pop("set",None)
            candidates = [h for h in human["dice"] if iou(h["box"], d["box"]) > .5]
            if len(candidates) == 1:
                saved = candidates[0]
                if saved.get("set"):
                    d["set"] = saved["set"]
                if saved.get("die_id") and sum(iou(saved["box"], item["box"]) > .5 for item in labels["dice"]) == 1:
                    d["die_id"] = saved["die_id"]
                    if not saved.get("set"):
                        d.pop("set", None)
    if not human:
        for d in labels["dice"]:
            d["die_id"]=""
            d.pop("set",None)
    if not draft:
        reasons.append("Needs a first reading")
    if not human:
        reasons.append("No saved human labels")
    elif draft:
        issues = differences(human, draft["labels"])
        if issues:
            reasons.append("Differs from saved labels in "+", ".join(issues))
    if any(d["text"] is None or not d["mark"] for d in labels["dice"]):
        reasons.append("Unreadable or missing scoring box")
    if any(d["type"] == "d4" or d["text"] in ("6", "9") for d in labels["dice"]):
        reasons.append("Verify apex or orientation cue")
    for r in p.get("predictions") or []:
        match = next((d for d in labels["dice"] if iou(r["box"], d["box"]) >= .5), None)
        if not match and r["box"] not in labels["no_die"]:
            reasons.append("Unaccounted proposal")
            break
        printed = "0" if r["Sides"] == r["Guess"] == 10 else str(r["Guess"])
        if r["Accepted"] and (not match or match["type"] != "d"+str(r["Sides"]) or match["text"] != printed):
            reasons.append("Accepted reader result differs")
            break
    # Cheap independent spot checks on a deterministic tenth of ordinary rolls.
    if int(job.name, 16) % 10 == 0:
        reasons.append("Sampled for a second reading")
    stage = "draft" if not draft else "check" if reasons and not second else "human"
    if draft and second:
        issues = differences(draft["labels"], second["labels"])
        if issues:
            reasons.append("Reviewers disagree on "+", ".join(issues))
        if human and differences(human, second["labels"]):
            reasons.append("Second reading differs from your labels")
    return labels, reasons, notes, stage
