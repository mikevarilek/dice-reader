"""Route captured rolls, validate independent reviews and pack training examples."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import webbrowser

from PIL import Image

from capture_policy import BAD_DATA, damaged, identifiers, fingerprint, verify_evidence
from capture_plan import failure_tags, patch_priorities, plan
from capture_intake import intake
from die_identity import suggest_identities
from prepare_captures import write
from webcam_profiles import geometry
from reference_gallery import gallery
from review_captures import read_json, require, match
from review_jobs import DATA, REPO, import_legacy, inventory, packet, policy, save_json
from review_labels import agent_result, annotation, assess, differences, original_labels, valid_name


def approved_annotation(p, original, labels):
    if (original or {}).get("skipped_boxes"):
        require(labels.get("reviewed_skips") is True, "Review every skipped box before approving")
    result = annotation(p, labels, approved=True)
    for name in ("surface","artwork"):
        if labels.get(name):
            require(valid_name(labels[name]), "Use a short surface or artwork ID")
            result[name]=labels[name]
    result["lighting"] = labels.get("lighting", (original or {}).get("lighting", ""))
    require(isinstance(result["lighting"], str) and len(result["lighting"]) <= 128, "Invalid lighting")
    if "view" in labels:
        require(labels["view"] in ("unknown", "overhead", "oblique"), "Invalid camera angle")
        result["view"] = labels["view"]
    return result


def resolve(root,skip_corrupt=False, *, links=None):
    """Only active, non-reserved snapshots may receive a decision or be exported."""
    inputs, counts = inventory(root,skip_corrupt,links=links if links is not None else {})
    records = {}
    for _, folder, p, a in inputs:
        try:
            job = packet(root, folder, p, a)
            approved = job/"approved.json"
            decision = read_json(approved) if approved.exists() else None
            if decision is not None:
                require(decision["id"] == job.name, "Approval refers to a different capture")
                expected = approved_annotation(p, a, decision["labels"])
                if decision.get("automatic"):
                    expected["human_approved"]=False
                require(expected == decision["annotation"],
                        "Approved data changed. Inspect the original decision.")
                verify_evidence(job,decision)
            records[job.name] = folder, p, a, job, None if (job/"hold.json").exists() else decision
        except BAD_DATA as exc:
            damaged(folder,exc,skip_corrupt)
            counts["corrupt"] += 1
    return records, counts


def review_card(root, record):
    folder, p, a, job, decision = record
    human = original_labels(a)
    if decision:
        labels, reasons, notes, stage = decision["labels"], [], "Approved for development", "done"
    else:
        labels, reasons, notes, stage = assess(job, p, human)
        if (a or {}).get("skipped_boxes"):
            reasons.append("Finish the skipped boxes or confirm an empty tray")
    labels = dict(labels)
    if not decision:
        labels.pop("reviewed_skips", None)
    if not labels.get("set") and p.get("set"):
        labels["set"] = p["set"]
    labels.setdefault("lighting", (a or {}).get("lighting", ""))
    labels.setdefault("view", "unknown")
    status = "approved" if decision else "waiting" if stage == "draft" else "check" if reasons else "ready"
    if (job/"hold.json").exists():
        status,stage,notes="held","human","On hold. Approve a new decision to resume."
        if (job/"approved.json").exists():
            labels=read_json(job/"approved.json")["labels"]
    guesses = [dict(box=r["box"], type="d"+str(r["Sides"]) if r["Sides"] else "?",
                    text=str(r["Guess"]) if r["Guess"] else None, accepted=r["Accepted"])
               for r in p.get("predictions") or []]
    revision = sha256((job/"approved.json").read_bytes()).hexdigest() if (job/"approved.json").exists() else None
    if status=="held":
        revision=sha256((job/"hold.json").read_bytes()).hexdigest()
    auto=bool(decision and decision.get("automatic"))
    if auto:
        notes="Accepted automatically after independent review. Use Revise approval to change it."
    return dict(id=job.name, automatic=auto, destination=folder.parent.parent.name,
                revision=revision, session=p["session"], roll=p["roll_id"], frame=p["frame_id"],
                image=(folder/"frame.png").relative_to(root).as_posix(),
                preview=(job/"overview.jpg").relative_to(root).as_posix(),
                width=p["width"], height=p["height"], status=status, reasons=reasons, stage=stage,
                predictions=guesses, human=human, labels=labels, notes=notes,
                skipped_boxes=(a or {}).get("skipped_boxes", []))


def group_dice(root, cards):
    """Crops are disposable. Only current, approved entries in the index can be fitted."""
    groups = defaultdict(list)
    for card in cards:
        labels = card["labels"]
        approved = card["status"] == "approved"
        if not labels["dice"] or card.get("destination")=="validation":
            continue
        with Image.open(root/card["image"]) as im:
            for i, d in enumerate(labels["dice"], 1):
                # Unverified lookalikes cannot establish a physical identity across rolls.
                identified=approved and d["die_id"] and d.get("set",labels["set"])
                if approved and not identified and card.get("destination")!="training":
                    continue
                parent = ("approved/"+d.get("set",labels["set"]) if identified else "pending/"+card["id"])
                identity = d["die_id"] if valid_name(d["die_id"]) else "unknown"
                group = f'{parent}/{d["type"]}/{identity}'
                directory = root/"dice"/group
                directory.mkdir(parents=True, exist_ok=True)
                x, y, w, h = d["box"]
                margin = round(.10*max(w, h))
                left, top = max(0, x-margin), max(0, y-margin)
                crop = directory/f'{card["id"]}-{i}.png'
                if approved and card["revision"]:
                    crop = crop.with_name(crop.stem+"-"+card["revision"][:12]+".png")
                if not approved or not crop.exists():
                    im.crop((left, top, min(im.width, x+w+margin), min(im.height, y+h+margin))).save(crop)
                box = [x-left, y-top, w, h]
                mark = None
                if d["mark"]:
                    mx, my, mw, mh = d["mark"]
                    mark = [mx-left, my-top, mw, mh]
                path = crop.relative_to(root).as_posix()
                args = None
                if (approved and mark and min(mark[2:]) >= 4 and d["type"] != "d4" and
                        (d["type"],d["text"]) != ("d10","10")):
                    args = ["--photo", "local-data/"+path, d["text"], *map(str, box+mark)]
                groups[group].append(dict(image=path, job=card["id"], revision=card["revision"], position=i, text=d["text"],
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
            if not reply or (decision and "evidence" in decision and stage not in decision["evidence"]):
                continue
            counts = stats[stage+" / "+reply["agent"]]
            counts["rolls"] += 1
            counts["flagged"] += int(not reply["complete"])
            for key in ("seconds","cost_usd"):
                if type(reply.get(key)) in (int,float) and 0<=reply[key]<1e9:
                    counts[key]+=reply[key]
                    counts[key+"_reported"]+=1
            counts["unprompted"]+=int(read_json(job/"task.json").get("unprompted",False))
            if decision and not decision.get("automatic"):
                counts["approved_comparisons"] += 1
                blind=read_json(job/"task.json").get("unprompted",False)
                actual=decision["annotation"]["dice"]
                guessed=reply["labels"]["dice"]
                paired=match(actual,guessed)
                prefix="unprompted_" if blind else "prompted_"
                counts[prefix+"approved"]+=1
                counts[prefix+"dice"]+=len(actual)
                counts[prefix+"missed"]+=len(actual)-len(paired)
                counts[prefix+"extras"]+=len(guessed)-len(paired)
                for key in ("seconds","cost_usd"):
                    if type(reply.get(key)) in (int,float) and 0<=reply[key]<1e9:
                        counts[prefix+key]+=reply[key]
                        counts[prefix+key+"_reported"]+=1
                issues = differences(decision["labels"], reply["labels"])
                if any(d["text"] is not None and d["mark"] is None for d in reply["labels"]["dice"]):
                    issues.append("missing mark")
                counts[prefix+"edited"]+=int(bool(issues))
                counts["rolls_with_differences"] += int(bool(issues))
                counts.update(issues)
    return stats


def refresh(root,skip_corrupt=False):
    root.mkdir(exist_ok=True, parents=True)
    links = {}
    records, counts = resolve(root,skip_corrupt,links=links)
    cards = [review_card(root, r) for r in records.values()]
    prior=defaultdict(list)
    for folder,(p,_,_,_) in links.items():
        job=root/"review"/fingerprint(folder)[:20]
        if (job/"approved.json").exists():
            prior[p["session"],p["roll_id"]].append(folder.name)
    for card in cards:
        old=[name for name in prior[card["session"],card["roll"]] if name!=card["frame"]]
        if old:
            card["reasons"].append("This view supersedes the approval on "+", ".join(old))
    cards.sort(key=lambda c: (["check", "ready", "waiting", "held", "approved"].index(c["status"]), c["id"]))
    queue = {s: [c["id"] for c in cards if c["stage"] == s] for s in ("draft", "check", "human", "done")}
    (root/"review").mkdir(exist_ok=True)
    (root/"dice").mkdir(exist_ok=True)
    save_json(root/"review/queue.json", queue)
    save_json(root/"review/agent-stats.json", review_stats(records))
    suggest_identities(root, cards)
    groups = group_dice(root, cards)
    for card in cards:
        for d,m in zip(card["labels"]["dice"],card.get("identity_suggestions",[])):
            if m:
                rows=groups.get("/".join(("approved",m["set"],d["type"],m["die_id"])),[])
                if rows:
                    m["image"]=next((r for r in rows if r["text"]==d["text"]),rows[0])["image"]
    summary = plan(root, records, groups)
    intake(root, cards, groups, records, links, counts, summary, skip_corrupt)
    gallery(root, groups)
    template = Path(__file__).with_name("review_template.html").read_text(encoding="utf8")
    require(template.count("/*DATA*/null") == 1, "Missing review page data slot")
    data = json.dumps(cards, ensure_ascii=True).replace("<", r"\u003c")
    (root/"index.html").write_text(template.replace("/*DATA*/null", data), encoding="utf8")
    print("Capture intake", root/"intake.html")
    print("Active rolls", len(cards), " / ", {s: len(ids) for s, ids in queue.items()}, dict(counts))
    print("Die views", sum(map(len, groups.values())), " / ", root/"index.html")
    return cards


def approve(root, decisions,skip_corrupt=False,*,automatic=False):
    """Validate every decision against current pixels and split before writing any of them."""
    require(isinstance(decisions, list) and decisions, "Select at least one roll")
    records, _ = resolve(root,skip_corrupt)
    _, held = policy(root)
    pending = {}
    revisions = {}
    for item in decisions:
        key = item["id"]
        require(key in records and key not in pending, "Duplicate, stale, unknown or reserved review ID")
        _, p, a, job, existing = records[key]
        held_path=job/"hold.json"
        if held_path.exists():
            require(item.get("revision")==sha256(held_path.read_bytes()).hexdigest(),"Stale hold decision")
        if item.get("hold") is True:
            require(not held_path.exists() and item.get("revision")==(
                sha256((job/"approved.json").read_bytes()).hexdigest() if existing else None),"Stale hold")
            pending[key]=dict(id=key,hold=True,revision=item.get("revision"))
            continue
        labels=item["labels"]
        result = approved_annotation(p, a, labels)
        if automatic:
            from roll_pool import automatic_labels
            require(automatic_labels(records[key])==labels,"Automatic decision no longer matches")
            result["human_approved"]=False
        require(not identifiers(labels) & held, "Reserved physical set")
        if existing and existing["labels"] == labels and not existing.get("automatic"):
            continue
        current = None
        if held_path.exists() and (job/"approved.json").exists():
            current=sha256((job/"approved.json").read_bytes()).hexdigest()
        elif existing:
            current = sha256((job/"approved.json").read_bytes()).hexdigest()
            require(item.get("revision")==current, "Review has changed. Refresh before revising it.")
        revisions[key] = current
        hashes={n:sha256((job/(n+".json")).read_bytes()).hexdigest()
                for n in ("task","draft","check","resolution") if (job/(n+".json")).is_file()}
        replies=[read_json(job/(n+".json")) for n in ("draft","check") if n in hashes]
        runs=[r.get("run_id") for r in replies]
        paired=len(runs)==2 and all(r["complete"] for r in replies) and all(isinstance(s,str) and s.strip() for s in runs) and runs[0]!=runs[1]
        pending[key] = dict(id=key, labels=labels, annotation=result, evidence=hashes,automatic=automatic,
                            review_route="paired" if paired else "manual with suggestions" if replies else "manual",
                            reviewer_runs=runs, unresolved=assess(job,p,original_labels(a))[1],
                            review_files=[n+".json" for n in hashes if n!="task"])
    for key, data in pending.items():
        dest = records[key][3]/"approved.json"
        hold=dest.with_name("hold.json")
        if data.get("hold"):
            from uuid import uuid4
            save_json(hold,dict(data,event=uuid4().hex))
            continue
        require(dest.exists()==bool(revisions[key]),"Approval changed during import")
        if dest.exists():
            old = dest.read_bytes()
            revision = sha256(old).hexdigest()
            require(revision==revisions[key],"Approval changed during import")
            history = dest.parent/("approved-"+revision+".json")
            if not history.exists():
                with history.open("xb") as f:
                    f.write(old)
            require(history.read_bytes()==old,"Approval history mismatch")
            data["previous"] = revision
        archive=dest.parent/"evidence"
        archive.mkdir(exist_ok=True)
        for name,stamp in data["evidence"].items():
            payload=(dest.parent/(name+".json")).read_bytes()
            require(sha256(payload).hexdigest()==stamp,"Review evidence changed during import")
            frozen=archive/(stamp+".json")
            if not frozen.exists():
                with frozen.open("xb") as file:
                    file.write(payload)
            require(frozen.read_bytes()==payload,"Damaged reviewer archive")
        save_json(dest,data)
        if hold.exists():
            hold.rename(hold.with_name("hold-"+sha256(hold.read_bytes()).hexdigest()+".json"))
    print("New approvals", len(pending))


def export(root, out,skip_corrupt=False, *, records=None, allow_trays=False):
    """Produce separate assisted classification and rejection inputs, never update installed models."""
    if records is None:
        from cohorts import current_training
        records=current_training(root,skip_corrupt,export_only=True)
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
        row = dict(file=frame, roll_id=p["session"]+"/"+p["roll_id"], frame_id=p["frame_id"], rig=p["session"], sensor=geometry(p))
        row["sets"]=sorted(identifiers(ann))
        if root.resolve()==DATA.resolve():
            row["capture_sources"]=[dict(job=key,revision=sha256((job/"approved.json").read_bytes()).hexdigest())]
        positives, rejects = failure_tags(p, ann)
        dice = [dict(d, style=d.get("set",ann["set"]), failure=tag) for d, tag in zip(ann["dice"], positives)
                if d["readable"] and not (d["dice_type"] == "d10" and d["text"] == "10")]
        negatives = [dict(die_xywh=b["box_xywh"], style=ann["set"], suggested=b["suggested"], failure=tag)
                     for b, tag in zip(ann["no_die_boxes"], rejects)]
        if dice:
            positive.append(dict(row, dice=dice))
        if negatives:
            negative.append(dict(row, dice=negatives))
        metadata = {k:p[k] for k in ("sensor_wh","tray_xywh","camera_lens") if k in p}
        provenance.append(dict(id=key, image_sha256=digest, **metadata, **ann))
    require(positive or negative or (allow_trays and provenance), "No approved, eligible examples")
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
    parser.add_argument("action", choices=["refresh", "import", "approve", "export","process"], nargs="?", default="refresh")
    parser.add_argument("input", nargs="?", type=Path, help="Decision JSON, legacy capture folder or fresh export name")
    parser.add_argument("--open", action="store_true", help="Open the offline review page")
    parser.add_argument("--skip-corrupt",action="store_true",help="Warn and omit damaged records without changing originals")
    args = parser.parse_args()
    from roll_pool import prepare,process
    prepare(DATA)
    if args.action == "import":
        source = args.input or Path(os.environ["LOCALAPPDATA"])/"DiceReader/captures"
        print("Legacy snapshots", dict(import_legacy(DATA, source,args.skip_corrupt)))
    elif args.action == "approve":
        require(args.input is not None, "Supply the downloaded decisions.json")
        payload=json.loads(args.input.read_text(encoding="utf-8-sig"))
        if isinstance(payload,dict) and "verify" in payload:
            import benchmarks
            benchmarks.accept(DATA,payload)
            page=benchmarks.prepare(DATA,payload["verify"],skip_corrupt=args.skip_corrupt)
            if args.open and page:
                webbrowser.open(page.as_uri())
            return
        approve(DATA,payload,args.skip_corrupt)
    elif args.action == "export":
        require(args.input and valid_name(str(args.input)), "Supply a new export name such as dice-v1")
        export(DATA, REPO/"dice-reader/out/cache"/args.input,args.skip_corrupt)
    else:
        require(args.input is None, "Unexpected refresh argument")
    if args.action in ("process","approve","import"):
        process(DATA,args.skip_corrupt)
    refresh(DATA,args.skip_corrupt)
    if args.open:
        webbrowser.open((DATA/"index.html").as_uri())


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        sys.exit(f"Review failed. {exc}")
