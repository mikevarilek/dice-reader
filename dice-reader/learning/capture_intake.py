"""Summarize the current review queue and rank possible Blender references locally."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re

from PIL import Image

from capture_plan import failure_tags
from capture_policy import BAD_DATA, damaged
from die_identity import _appearance, _distance
from review_captures import read_json, require
from review_jobs import save_json
from trial_split import plan as trial_plan


def proof_history(root, groups, skip_corrupt):
    """Only surface proof folders linked to the same currently approved source revisions."""
    history = defaultdict(list)
    for path in sorted((root/"proofs").glob("*/tasks.json")):
        if not re.fullmatch("[A-Za-z0-9_-]+", path.parent.name) or path.resolve()!=path.absolute():
            continue
        try:
            proof = read_json(path)
            key = proof["group"]
            if not key.startswith("approved/") or key not in groups:
                continue
            valid = {(r["job"],r["position"]):r["revision"] for r in groups[key]}
            if not proof["tasks"] or any(not t.get("revision") or
                    valid.get((t["source"],t["position"])) != t["revision"] for t in proof["tasks"]):
                continue
            status = "Needs independent review"
            link = path.with_name("index.html")
            if not link.is_file():
                continue
            receipt = path.with_name("verified.json")
            if receipt.is_file():
                stamp = read_json(receipt)
                feedback = path.with_name("review.json")
                if (stamp["tasks"] == sha256(path.read_bytes()).hexdigest() and feedback.is_file() and
                        stamp["feedback"] == sha256(feedback.read_bytes()).hexdigest() and
                        path.with_name("review.html").is_file()):
                    status = stamp["status"]
                    link = path.with_name("review.html")
            history[key].append(dict(status=status, path=link.relative_to(root).as_posix(),
                                     profile_sha256=proof["profile_sha256"], pairs=len(proof["tasks"])))
        except BAD_DATA as exc:
            damaged(path.parent,exc,skip_corrupt)
    return history


def possible_finishes(root, groups, blocked):
    """Group by resemblance to a fixed exemplar. No chain merging or identity assignment."""
    families = []
    bins = defaultdict(list)
    for group, rows in sorted(groups.items()):
        kind, _, typ, _ = group.split("/")
        for row in rows:
            if row["job"] in blocked or not row["mark"] or not row["text"]:
                continue
            with Image.open(root/row["image"]) as crop:
                sample = _appearance(crop,row)
            if sample is None:
                continue
            # Compare the print only for the same numeral on the same shape.
            sample.text = (typ, sample.text)
            # _distance <= .8 implies mean resin and ink differences below
            # 28 and 36 respectively. Narrow the search without dropping a match.
            body, ink = int(sample.body.mean()//28), int(sample.ink.mean()//36)
            nearby = (i for b in range(body-1,body+2) for k in range(ink-1,ink+2) for i in bins[b,k])
            nearest = min(((_distance(sample,families[i]["sample"]), i) for i in nearby),default=(2,0))
            if nearest[0] > .8:
                bins[body,ink].append(len(families))
                families.append(dict(sample=sample, views=[]))
                family = families[-1]
            else:
                family = families[nearest[1]]
            family["views"].append(dict(job=row["job"], position=row["position"], type=typ, text=row["text"],
                                        image=row["image"], approved=group if kind=="approved" else None))
            if kind=="approved":
                break  # One usable exemplar per verified physical die.
    suggestions = []
    for f in families:
        views = f["views"]
        if len(views)<2:
            continue
        shared = Counter(v["job"] for v in views)
        shapes = sorted({v["type"] for v in views})
        # Even a close color match is ambiguous when two copies appear in one roll.
        possible = []
        for typ in shapes:
            same = [v for v in views if v["type"]==typ]
            confirmed = {v["approved"] for v in same if v["approved"]}
            if len(same)>1 and len(confirmed)<=1 and len({v["job"] for v in same})==len(same):
                possible.append(typ)
        suggestions.append(dict(views=views, types=shapes, together=max(shared.values())>1,
                                possible_same_die=possible, rolls=len(shared),
                                pending=sum(not v["approved"] for v in views)))
    return sorted(suggestions,key=lambda f:(-f["pending"],-f["rolls"]))


def candidates(root, groups, records, blocked, warnings, skip_corrupt):
    history = proof_history(root, groups, skip_corrupt)
    result = []
    for group, rows in sorted(groups.items()):
        if not group.startswith("approved/"):
            continue
        typ = group.split("/")[2]
        choices = {}
        for row in rows:
            job, n, text = row["job"], row["position"], row["text"]
            if not text or not row["mark"] or job in blocked or (typ=="d10" and text=="10"):
                continue
            approved = records[job][4]["annotation"]["dice"][n-1]
            angle = approved.get("view_angle_deg")
            flags = warnings.get(row["image"], [])
            short = min(row["box"][2:])
            weak = bool(flags) or short<100 or (angle is not None and angle>20) or min(row["mark"][2:])<6
            rank = (weak, bool(flags), short<100, angle if angle is not None else 20, -min(row["mark"][2:]), job)
            view = dict(row, angle=angle, flags=flags, short=short)
            if text not in choices or rank < choices[text][0]:
                choices[text] = rank,view
        def priority(pair):
            rank, row = pair
            return rank[:2], row["text"] not in ("6","9"), rank[2:]
        best = [v for _,v in sorted(choices.values(), key=priority)[:3]]
        clear = sum(not rank[0] for rank,_ in choices.values())
        if history[group]:
            action = "Check existing proof"
        elif clear<2:
            action = "Collect clearer faces" if len(choices)>=2 else "Collect more faces"
        elif typ=="d4":
            action = "Box one apex numeral"
        else:
            action = "Inspect for matching"
        result.append(dict(group=group, type=typ, views=len(rows), faces=len(choices), action=action,
                           selection=best, proofs=history[group], needs_cue=typ!="d4" and not (choices.keys() & {"6","9"})))
    return sorted(result,key=lambda item:(item["action"]!="Inspect for matching",-item["faces"],item["group"]))


def diagnostics(records):
    counts = {label:defaultdict(Counter) for label in ("Die type","Score","Angle","Size","Lighting","Lens source")}
    for _,p,_,_,decision in records.values():
        if not decision:
            continue
        a = decision["annotation"]
        tags,_ = failure_tags(p,a)
        for d,tag in zip(a["dice"],tags):
            deg = d.get("view_angle_deg")
            band = ("Unknown" if deg is None else "0–10°" if deg<=10 else "10–20°" if deg<=20
                    else "20–35°" if deg<=35 else "Over 35°")
            size = min(d["die_xywh"][2:])
            typ = d["dice_type"]
            fields = [typ, typ+" / "+(d["text"] or "?"), band,
                      "Under 100 px" if size<100 else "100–149 px" if size<150 else "150+ px",
                      a.get("lighting","").strip().lower() or "Unknown",
                      (p.get("camera_lens") or {}).get("source","Unknown")]
            for table,key in zip(counts.values(),fields):
                table[key][tag]+=1
    return counts


def backgrounds(root, cards, records, blocked, training, skip_corrupt):
    """Offer whole trays for visual comparison. A note never approves a frame."""
    rows = []
    for card in cards:
        key = card["id"]
        if key in blocked or card["status"]!="approved":
            continue
        _,p,_,job,decision = records[key]
        a = decision["annotation"]
        pos,neg = failure_tags(p,a)
        note = None
        path = job/("background-"+card["revision"]+".json")
        if path.exists():
            try:
                item = read_json(path)
                require(item["job"]==key and item["revision"]==card["revision"] and
                        item["status"] in ("new","covered","uncertain") and
                        all(isinstance(item[k],str) and item[k].strip()
                            for k in ("surface","evidence","next_step")), "Invalid background observation")
                note = item
            except BAD_DATA as exc:
                damaged(path,exc,skip_corrupt)
        rows.append(dict(job=key, revision=card["revision"], session=p["session"], roll=p["roll_id"],
                         image=card["image"], preview=card["preview"], empty=bool(a["empty"]),
                         missed=pos.count("missed"), false_accepted=neg.count("false accepted"),
                         no_die=len(neg), training=key in training, note=note,
                         note_file=path.relative_to(root).as_posix()))
    return sorted(rows,key=lambda r:(not r["training"],not r["empty"],-r["false_accepted"],
                                     -r["missed"],-r["no_die"],r["session"],r["job"]))


def trial_advice(root,records,links,blocked,training):
    from capture_policy import pool_mode
    if pool_mode(root):
        from roll_pool import selected
        training.update(selected(root,records,"training"))
        held=selected(root,records,"validation")
        return f"{len(training)} training rolls and {len(held)} validation rolls. "+(
            "Ready for a trial." if training and held else "Process at least two different rolls.")
    if blocked:
        return "Resolve duplicate photos or invalid replies before a trial."
    if not any(r[4] for r in records.values()):
        return "Review the first rolls and confirm the physical dice before training."
    try:
        from cohorts import assignments
        train, automatic = trial_plan(records,links,assignments(root), preview=True,verify=True)
    except ValueError as exc:
        return str(exc)
    training.update(key for key,record in train.items() if record[4])
    for *_,approval in train.values():
        if approval:
            a = approval["annotation"]
            if a.get("no_die_boxes") or any(d["readable"] and not (d["dice_type"]=="d10" and d["text"]=="10")
                                             for d in a["dice"]):
                source = str(len(automatic["frames"]))+" possible comparison photos" if automatic else "an assigned comparison"
                return "A development trial has training examples and "+source+". Run the trial checks before drawing conclusions."
    if training:
        return "Only the detector can learn from these trays. Approve a readable die or a background box to update the reading models too."
    return "Approve a readable die or a confirmed background box for training."


def intake(root, cards, groups, records, links, counts, summary, skip_corrupt=False):
    by_image = defaultdict(list)
    blocked = {}
    for card in cards:
        key = card["id"]
        folder,_,_,job,_ = records[key]
        by_image[links[folder][3]].append(key)
        if card["stage"] in ("draft","check") and (job/(card["stage"]+".json")).exists():
            blocked[key] = "Inspect the invalid response before retrying."
    for ids in by_image.values():
        if len(ids)>1:
            for key in ids:
                blocked[key] = "Identical photo on different rolls. Check the roll IDs."
    batches = {}
    for stage in ("draft","check"):
        ids = [c["id"] for c in cards if c["stage"]==stage and c["id"] not in blocked]
        batches[stage] = [ids[i:i+4] for i in range(0,len(ids),4)]
    warnings = {w["image"]:w["flags"] for w in summary["layout"]["warnings"]}
    pending = [dict(id=c["id"], stage=c["stage"], image=c["preview"], reasons=c["reasons"],
                    blocked=blocked.get(c["id"])) for c in cards if c["status"]!="approved" or c["id"] in blocked]
    training = set()
    advice = trial_advice(root,records,links,blocked,training) if cards else "Capture a few rolls to begin."
    audit=[c["id"] for c in cards if c.get("automatic") and int(c["id"],16)%10==0]
    duplicate_count=sum(1 for _ in (root/"excluded").glob("*/*/frame.png"))
    if duplicate_count:
        counts["excluded frames"]=duplicate_count
    report = dict(active=len(cards), approved=summary["approved"], pending=pending, excluded=counts,
                  spot_checks=audit,automatic=sum(c.get("automatic",False) for c in cards),
                  validation_jobs=[c["id"] for c in cards if c.get("destination")=="validation" and c["status"]=="approved"],
                  batches=batches, blocked=blocked, breakdown=diagnostics(records),
                  next_photos=summary["requests"], live=summary["live_failures"], saved=summary["failures"],
                  trial=advice, training_jobs=sorted(training),
                  backgrounds=backgrounds(root,cards,records,blocked,training,skip_corrupt),
                  candidates=candidates(root,groups,records,blocked,warnings,skip_corrupt),
                  finishes=possible_finishes(root,groups,blocked))
    save_json(root/"review/intake.json",report)
    template = Path(__file__).with_name("intake_template.html").read_text(encoding="utf8")
    require(template.count("/*DATA*/null")==1, "Missing intake data slot")
    payload = json.dumps(report,ensure_ascii=True,allow_nan=False).replace("<",r"\u003c")
    (root/"intake.html").write_text(template.replace("/*DATA*/null",payload),encoding="utf8")
    return report
