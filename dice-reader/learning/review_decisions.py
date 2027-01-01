"""Check review evidence and save decisions without moving the original photos."""
from hashlib import sha256
from pathlib import Path
from typing import NamedTuple
from uuid import uuid4

from capture_policy import BAD_DATA, damaged, identifiers, verify_evidence
from review_captures import iou, read_json, require
from review_jobs import inventory, packet, policy, save_json
from review_labels import agent_result, annotation, assess, differences, original_labels, valid_name


class ReviewRecord(NamedTuple):
    folder: Path
    prediction: dict
    annotation: dict | None
    job: Path
    decision: dict | None


def approved_annotation(prediction, original, labels):
    if (original or {}).get("skipped_boxes"):
        require(labels.get("reviewed_skips") is True, "Review every skipped box before approving")
    result = annotation(prediction, labels, approved=True)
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


def load_reviews(root, skip_corrupt=False, *, links=None, prepare_jobs=False):
    """Only active, non-reserved snapshots may receive a decision or be exported."""
    inputs, counts = inventory(root, skip_corrupt, links=links if links is not None else {},
                               prepare_jobs=prepare_jobs)
    records = {}
    for _, folder, prediction, original in inputs:
        try:
            job = packet(root, folder, prediction, original, create=prepare_jobs)
            approved = job/"approved.json"
            decision = read_json(approved) if approved.exists() else None
            if decision is not None:
                require(decision["id"] == job.name, "Approval refers to a different capture")
                expected = approved_annotation(prediction, original, decision["labels"])
                if decision.get("automatic"):
                    expected["human_approved"]=False
                require(expected == decision["annotation"],
                        "Approved data changed. Inspect the original decision.")
                verify_evidence(job,decision)
            if (job / "hold.json").exists():
                decision = None
            records[job.name] = ReviewRecord(folder, prediction, original, job, decision)
        except BAD_DATA as exc:
            damaged(folder,exc,skip_corrupt)
            counts["corrupt"] += 1
    return records, counts


def agrees_with_user(human, review):
    dice = review["dice"]
    if len(dice) <= len(human["dice"]):
        return not differences(human, review)
    # Two reviewers can recover an extra die. Preserve an explicit empty tray,
    # existing values, unreadable marks and rejected regions.
    if not human["dice"] or not all(die["mark"] and die["text"] for die in dice):
        return False
    existing = [die for die in dice
                if any(iou(original["box"], die["box"]) > .1 for original in human["dice"])]
    return not differences(human, dict(review, dice=existing))


def completed_review(job, stage, prediction):
    reply = agent_result(job, stage, prediction, [])
    if reply and reply["complete"] and isinstance(reply.get("run_id"), str) and reply["run_id"].strip():
        return reply


def missing_marks(labels):
    return any(die["text"] is not None and not die["mark"] for die in labels["dice"])


def automatic_labels(record):
    """Accept a user-confirmed roll only after an independent reading."""
    _, prediction, original, job, decision = record
    if decision or (job / "hold.json").exists() or (job / "resolution.json").exists():
        return
    if not original or not original.get("complete", True) or original.get("skipped_boxes"):
        return

    human = original_labels(original)
    labels, reasons, _, stage = assess(job, prediction, human)
    if stage != "human":
        return
    draft = completed_review(job, "draft", prediction)
    if not draft or not agrees_with_user(human, labels) or not agrees_with_user(human, draft["labels"]):
        return
    if missing_marks(draft["labels"]):
        return

    # Flagged orientations, sampled checks and model mistakes need two matching reviewers.
    if reasons or (job / "check.json").exists():
        second = completed_review(job, "check", prediction)
        if not second or second["run_id"].strip() == draft["run_id"].strip():
            return
        if differences(draft["labels"], second["labels"]) or not agrees_with_user(human, second["labels"]):
            return
    if missing_marks(labels):
        return
    labels["set"] = human.get("set") or prediction.get("set") or ""
    return labels


def approve(root, decisions, skip_corrupt=False, *, automatic=False):
    """Validate every decision against current pixels and split before writing any of them."""
    require(isinstance(decisions, list) and decisions, "Select at least one roll")
    records, _ = load_reviews(root, skip_corrupt, prepare_jobs=True)
    _, held = policy(root)
    pending = {}
    revisions = {}
    for item in decisions:
        key = item["id"]
        require(key in records and key not in pending, "Duplicate, stale, unknown or reserved review ID")
        _, prediction, original, job, existing = records[key]
        held_path=job/"hold.json"
        if held_path.exists():
            require(item.get("revision")==sha256(held_path.read_bytes()).hexdigest(),"Stale hold decision")
        if item.get("hold") is True:
            require(not held_path.exists() and item.get("revision")==(
                sha256((job/"approved.json").read_bytes()).hexdigest() if existing else None),"Stale hold")
            pending[key]=dict(id=key,hold=True,revision=item.get("revision"))
            continue
        labels=item["labels"]
        result = approved_annotation(prediction, original, labels)
        if automatic:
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
                            reviewer_runs=runs, unresolved=assess(job, prediction, original_labels(original))[1],
                            review_files=[n+".json" for n in hashes if n!="task"])
    for key, data in pending.items():
        dest = records[key].job / "approved.json"
        hold=dest.with_name("hold.json")
        if data.get("hold"):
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
