"""Build a private review page, import explicit approvals and pack optional training inputs."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import webbrowser

from PIL import Image

from capture_plan import failure_tags, patch_priorities, plan
from die_identity import suggest_identities
from prepare_captures import write
from reference_gallery import gallery
from review_captures import read_json, require
from review_jobs import DATA, REPO, import_legacy, inventory, packet, policy, save_json
from review_labels import agent_result, annotation, assess, differences, original_labels, valid_name


def approved_annotation(p, original, labels):
    result = annotation(p, labels, approved=True)
    result["lighting"] = labels.get("lighting", (original or {}).get("lighting", ""))
    require(isinstance(result["lighting"], str) and len(result["lighting"]) <= 128, "Invalid lighting")
    if "view" in labels:
        require(labels["view"] in ("unknown", "overhead", "oblique"), "Invalid camera angle")
        result["view"] = labels["view"]
    return result


def resolve(root):
    """Only active, non-reserved snapshots may receive a decision or be exported."""
    inputs, counts = inventory(root)
    records = {}
    for _, folder, p, a in inputs:
        job = packet(root, folder, p, a)
        approved = job/"approved.json"
        decision = read_json(approved) if approved.exists() else None
        if decision:
            require(decision["id"] == job.name, "Approval refers to a different capture")
            expected = approved_annotation(p, a, decision["labels"])
            require(expected == decision["annotation"],
                    "Approved data changed. Inspect the original decision.")
        records[job.name] = folder, p, a, job, decision
    return records, counts


def review_card(root, record):
    folder, p, a, job, decision = record
    human = original_labels(a)
    if decision:
        labels, reasons, notes, stage = decision["labels"], [], "Approved for development", "done"
    else:
        labels, reasons, notes, stage = assess(job, p, human)
    labels = dict(labels)
    labels.setdefault("lighting", (a or {}).get("lighting", ""))
    labels.setdefault("view", "unknown")
    status = "approved" if decision else "waiting" if stage == "draft" else "check" if reasons else "ready"
    guesses = [dict(box=r["box"], type="d"+str(r["Sides"]) if r["Sides"] else "?",
                    text=str(r["Guess"]) if r["Guess"] else None, accepted=r["Accepted"])
               for r in p.get("predictions") or []]
    return dict(id=job.name, session=p["session"], roll=p["roll_id"], frame=p["frame_id"],
                image=(folder/"frame.png").relative_to(root).as_posix(),
                preview=(job/"overview.jpg").relative_to(root).as_posix(),
                width=p["width"], height=p["height"], status=status, reasons=reasons, stage=stage,
                predictions=guesses, human=human, labels=labels, notes=notes)


def group_dice(root, cards):
    """Crops are disposable. Only current, approved entries in the index can be fitted."""
    groups = defaultdict(list)
    for card in cards:
        labels = card["labels"]
        approved = card["status"] == "approved"
        if not labels["dice"]:
            continue
        with Image.open(root/card["image"]) as im:
            for i, d in enumerate(labels["dice"], 1):
                # Unverified lookalikes cannot establish a physical identity across rolls.
                parent = ("approved/"+labels["set"] if approved else "pending/"+card["id"])
                identity = d["die_id"] if valid_name(d["die_id"]) else "unknown"
                group = f'{parent}/{d["type"]}/{identity}'
                directory = root/"dice"/group
                directory.mkdir(parents=True, exist_ok=True)
                x, y, w, h = d["box"]
                margin = round(.10*max(w, h))
                left, top = max(0, x-margin), max(0, y-margin)
                crop = directory/f'{card["id"]}-{i}.png'
                if not approved or not crop.exists():
                    im.crop((left, top, min(im.width, x+w+margin), min(im.height, y+h+margin))).save(crop)
                box = [x-left, y-top, w, h]
                mark = None
                if d["mark"]:
                    mx, my, mw, mh = d["mark"]
                    mark = [mx-left, my-top, mw, mh]
                path = crop.relative_to(root).as_posix()
                args = None
                if approved and mark and min(mark[2:]) >= 4 and d["type"] != "d4":
                    args = ["--photo", "local-data/"+path, d["text"], *map(str, box+mark)]
                groups[group].append(dict(image=path, job=card["id"], position=i, text=d["text"],
                                          box=box, mark=mark, fit_args=args))
    for group, rows in groups.items():
        save_json(root/"dice"/group/"references.json", rows)
    save_json(root/"dice/index.json", groups)
    return groups


def review_stats(records):
    """Measure edits against explicit approvals, never against predictions."""
    stats = defaultdict(Counter)
    for _, p, _, job, decision in records.values():
        for stage in ("draft", "check"):
            reply = agent_result(job, stage, p, [])
            if not reply:
                continue
            counts = stats[stage+" / "+reply["agent"]]
            counts["rolls"] += 1
            counts["flagged"] += int(not reply["complete"])
            if decision:
                counts["approved_comparisons"] += 1
                issues = differences(decision["labels"], reply["labels"])
                if any(d["text"] is not None and d["mark"] is None for d in reply["labels"]["dice"]):
                    issues.append("missing mark")
                counts["rolls_with_differences"] += int(bool(issues))
                counts.update(issues)
    return stats


def refresh(root):
    root.mkdir(exist_ok=True, parents=True)
    records, counts = resolve(root)
    cards = [review_card(root, r) for r in records.values()]
    cards.sort(key=lambda c: (["check", "ready", "waiting", "approved"].index(c["status"]), c["id"]))
    queue = {s: [c["id"] for c in cards if c["stage"] == s] for s in ("draft", "check", "human", "done")}
    (root/"review").mkdir(exist_ok=True)
    (root/"dice").mkdir(exist_ok=True)
    save_json(root/"review/queue.json", queue)
    save_json(root/"review/agent-stats.json", review_stats(records))
    plan(root, records)
    suggest_identities(root, cards)
    groups = group_dice(root, cards)
    gallery(root, groups)
    template = Path(__file__).with_name("review_template.html").read_text(encoding="utf8")
    require(template.count("/*DATA*/null") == 1, "Missing review page data slot")
    data = json.dumps(cards, ensure_ascii=True).replace("<", r"\u003c")
    (root/"index.html").write_text(template.replace("/*DATA*/null", data), encoding="utf8")
    print("Active rolls", len(cards), " / ", {s: len(ids) for s, ids in queue.items()}, dict(counts))
    print("Die views", sum(map(len, groups.values())), " / ", root/"index.html")
    return cards


def approve(root, decisions):
    """Validate every decision against current pixels and split before writing any of them."""
    require(isinstance(decisions, list) and decisions, "Select at least one roll")
    records, _ = resolve(root)
    _, held = policy(root)
    pending = {}
    for item in decisions:
        key, labels = item["id"], item["labels"]
        require(key in records and key not in pending, "Duplicate, stale, unknown or reserved review ID")
        _, p, a, job, existing = records[key]
        result = approved_annotation(p, a, labels)
        require(labels["set"] not in held, "Reserved physical set")
        require(not existing or existing["labels"] == labels, "Already approved with different labels")
        if not existing:
            pending[key] = dict(id=key, labels=labels, annotation=result,
                                review_files=[n for n in ("draft.json", "check.json", "resolution.json") if (job/n).exists()])
    for key, data in pending.items():
        dest = records[key][3]/"approved.json"
        with dest.open("x", encoding="utf8") as f:
            json.dump(data, f, indent=2)
    print("New approvals", len(pending))


def export(root, out):
    """Produce separate assisted classification and rejection inputs, never update installed models."""
    records, _ = resolve(root)
    positive, negative, provenance = [], [], []
    images = set()
    for key, (folder, p, a, job, decision) in records.items():
        if not decision:
            continue
        ann = decision["annotation"]
        frame = folder/"frame.png"
        digest = sha256(frame.read_bytes()).hexdigest()
        require(digest not in images, "Same image approved for different rolls")
        images.add(digest)
        row = dict(file=frame, roll_id=p["session"]+"/"+p["roll_id"], frame_id=p["frame_id"], rig=p["session"])
        positives, rejects = failure_tags(p, ann)
        dice = [dict(d, style=ann["set"], failure=tag) for d, tag in zip(ann["dice"], positives)
                if d["readable"] and not (d["dice_type"] == "d10" and d["text"] == "10")]
        negatives = [dict(die_xywh=b["box_xywh"], style=ann["set"], suggested=b["suggested"], failure=tag)
                     for b, tag in zip(ann["no_die_boxes"], rejects)]
        if dice:
            positive.append(dict(row, dice=dice))
        if negatives:
            negative.append(dict(row, dice=negatives))
        provenance.append(dict(id=key, image_sha256=digest, **ann))
    require(positive or negative, "No approved, eligible examples")
    out.mkdir(parents=True, exist_ok=False)
    if positive:
        write(out/"photos", positive)
        patch_priorities(out/"photos", positive)
    if negative:
        write(out/"no-die", negative)
        patch_priorities(out/"no-die", negative)
    save_json(out/"assisted.json", provenance)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["refresh", "import", "approve", "export"], nargs="?", default="refresh")
    parser.add_argument("input", nargs="?", type=Path, help="Decision JSON, legacy capture folder or fresh export name")
    parser.add_argument("--open", action="store_true", help="Open the offline review page")
    args = parser.parse_args()
    if args.action == "import":
        source = args.input or Path(os.environ["LOCALAPPDATA"])/"DiceReader/captures"
        print("Legacy snapshots", dict(import_legacy(DATA, source)))
    elif args.action == "approve":
        require(args.input is not None, "Supply the downloaded decisions.json")
        approve(DATA, json.loads(args.input.read_text(encoding="utf-8-sig")))
    elif args.action == "export":
        require(args.input and valid_name(str(args.input)), "Supply a new export name such as dice-v1")
        export(DATA, REPO/"dice-reader/out/cache"/args.input)
    else:
        require(args.input is None, "Unexpected refresh argument")
    refresh(DATA)
    if args.open:
        webbrowser.open((DATA/"index.html").as_uri())


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        sys.exit(f"Review failed. {exc}")
