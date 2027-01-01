"""Review new rolls, apply decisions and export training examples."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import webbrowser

from PIL import Image

from capture_policy import fingerprint, DATA, REPO
from capture_plan import plan
from capture_intake import intake
from die_identity import suggest_identities
from prepare_captures import export_training_examples
from reference_gallery import gallery
from review_captures import read_json, require, match
from review_decisions import approve, load_reviews
from review_jobs import import_legacy, save_json
from review_labels import agent_result, assess, differences, original_labels, valid_name


def review_card(root, record):
    folder, prediction, original, job, decision = record
    human = original_labels(original)
    if decision:
        labels, reasons, notes, stage = decision["labels"], [], "Approved for development", "done"
    else:
        labels, reasons, notes, stage = assess(job, prediction, human)
        if (original or {}).get("skipped_boxes"):
            reasons.append("Finish the skipped boxes or confirm an empty tray")
    labels = dict(labels)
    if not decision:
        labels.pop("reviewed_skips", None)
    if not labels.get("set") and prediction.get("set"):
        labels["set"] = prediction["set"]
    labels.setdefault("lighting", (original or {}).get("lighting", ""))
    labels.setdefault("view", "unknown")
    status = "approved" if decision else "waiting" if stage == "draft" else "check" if reasons else "ready"
    if (job/"hold.json").exists():
        status,stage,notes="held","human","On hold. Approve a new decision to resume."
        if (job/"approved.json").exists():
            labels=read_json(job/"approved.json")["labels"]
    guesses = [dict(box=r["box"], type="d"+str(r["Sides"]) if r["Sides"] else "?",
                    text=str(r["Guess"]) if r["Guess"] else None, accepted=r["Accepted"])
               for r in prediction.get("predictions") or []]
    revision = sha256((job/"approved.json").read_bytes()).hexdigest() if (job/"approved.json").exists() else None
    if status=="held":
        revision=sha256((job/"hold.json").read_bytes()).hexdigest()
    automatic=bool(decision and decision.get("automatic"))
    if automatic:
        notes="Accepted automatically after independent review. Use Revise approval to change it."
    return dict(id=job.name, automatic=automatic, destination=folder.parent.parent.name,
                revision=revision, session=prediction["session"], roll=prediction["roll_id"], frame=prediction["frame_id"],
                image=(folder/"frame.png").relative_to(root).as_posix(),
                preview=(job/"overview.jpg").relative_to(root).as_posix(),
                width=prediction["width"], height=prediction["height"], status=status, reasons=reasons, stage=stage,
                predictions=guesses, human=human, labels=labels, notes=notes,
                skipped_boxes=(original or {}).get("skipped_boxes", []))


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
    for _, prediction, _, job, decision in records.values():
        for stage in ("draft", "check"):
            reply = agent_result(job, stage, prediction, [])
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
    records, counts = load_reviews(root, skip_corrupt, links=links, prepare_jobs=True)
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["refresh", "import", "approve", "export", "process", "verify"], nargs="?", default="refresh")
    parser.add_argument("input", nargs="?", type=Path, help="Decision JSON, legacy capture folder or fresh export name")
    parser.add_argument("--open", action="store_true", help="Open the offline review page")
    parser.add_argument("--skip-corrupt",action="store_true",help="Warn and omit damaged records without changing originals")
    args = parser.parse_args()
    if args.action == "verify":
        from cohorts import training_snapshot
        require(args.input is None and not args.open, "Use verify without an input or --open.")
        records = training_snapshot(DATA, args.skip_corrupt)
        print("Approved training rolls", sum(bool(record.decision) for record in records.values()))
        return

    from roll_pool import prepare, process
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
        export_training_examples(DATA, REPO/"dice-reader/out/cache"/args.input,args.skip_corrupt)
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
