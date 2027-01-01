"""Keep approved camera views and their Blender derivatives in one trial partition."""
from hashlib import sha256
import json
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"blender-dice/validation"))
import batch_receipt

from capture_intake import proof_history
from capture_policy import fingerprint, REPO
from review_captures import read_json, require


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def approved_frames(records):
    rows = []
    for key,(folder,p,_,job,decision) in records.items():
        if not decision:
            continue
        a = decision["annotation"]
        require(fingerprint(folder)[:20]==key and read_json(job/"approved.json")==decision,
                "Capture changed during trial preparation")
        from capture_plan import failure_tags
        tags,negative_tags=failure_tags(p,a)
        frame = folder/"frame.png"
        rows.append(dict(file=frame.relative_to(REPO).as_posix() if frame.is_relative_to(REPO) else str(frame),
                         sha256=digest(frame), job=key, revision=digest(job/"approved.json"),
                         tags=tags+negative_tags, boxes=[d["die_xywh"] for d in a["dice"]],
                         negatives=[n["box_xywh"] for n in a["no_die_boxes"]],
                         size=[p["width"],p["height"]], roll=p["roll_id"], pair=p["roll_id"],
                         session=p["session"], surface=a.get("surface","unknown"), artwork=a.get("artwork",""), source="camera"))
    return rows


def matched_batches(root, records, pairs, *, revisions=None):
    """Check actual approvals, independent proof, profile and rendered inventory before packing."""
    if not pairs:
        return []
    groups = read_json(root/"dice/index.json")
    history = proof_history(root,groups,False)
    if revisions is None:
        revisions = {key: digest(job / "approved.json")
                     for key, (_, _, _, job, decision) in records.items() if decision}
    result, seeds = [], set()
    for profile,folder in pairs:
        profile,folder = profile.resolve(),folder.resolve()
        require(folder.is_relative_to((REPO/"render-review/datasets").resolve()),"Use a training dataset folder")
        settings = read_json(folder/"settings.json")
        style = read_json(profile)
        require(settings["split"]=="train" and settings.get("photo_style")==style and
                "proof_angle" not in settings and settings["seed"] not in seeds and
                settings["poses"]>0 and settings["trays"]>0, "Need fresh matched training crops and trays")
        seeds.add(settings["seed"])
        sources = style["capture_sources"]
        require(sources, "Missing camera sources")
        group = None
        for s in sources:
            require(s["job"] in revisions and revisions[s["job"]]==s["revision"],
                    "Matched die references a held-out, missing or changed approval")
            a = records[s["job"]][4]["annotation"]
            require(1<=s["position"]<=len(a["dice"]), "Invalid die position")
            d = a["dice"][s["position"]-1]
            identity = (d.get("set",a["set"]),d["dice_type"],d["die_id"])
            require(identity==(s["set"],s["type"],s["die_id"]) and settings["sides"]==[int(s["type"][1:])],
                    "Training style differs from the approved die")
            name = "approved/"+"/".join(identity)
            require(group in (None,name),"Fit one physical die per profile")
            group = name
        profile_hash = digest(profile)
        proofs = [p for p in history[group] if p["status"]=="Reviewed close" and p["profile_sha256"]==profile_hash]
        require(proofs, "No current, independently reviewed close proof for this profile")
        require(all(p["status"]=="Reviewed close" for p in history[group] if p["profile_sha256"]==profile_hash),
                "Conflicting or pending proof. Resolve every review of this profile.")
        proof = (root/proofs[-1]["path"]).parent
        tasks = read_json(proof/"tasks.json")["tasks"]
        require(all(t["source"] in revisions and revisions[t["source"]]==t["revision"] and
                    digest(proof/t["sheet"])==t["sha256"] for t in tasks), "Stale or held-out proof view")
        require(all(r["verdict"]=="close" for r in read_json(proof/"review.json")["reviews"]),
                "Resolve outstanding proof differences first")
        expected = []
        for filename,count in [("labels.jsonl",settings["poses"]*settings["sides"][0]*len(settings["rigs"])),
                               ("scenes.jsonl",(settings["trays"]+1)*len(settings["rigs"]))]:
            rows = [json.loads(line) for line in (folder/filename).read_text(encoding="utf8").splitlines()]
            require(len(rows)==count>0 and all(r["split"]=="train" and r["source"]=="synthetic" and
                    all((folder/r[k]).resolve().is_relative_to(folder) for k in ("file","mask")) for r in rows),
                    f"Incomplete or invalid training data in {folder/filename}")
            for row in rows:
                for die in ([row] if filename=="labels.jsonl" else row["dice"]):
                    require(die["style"]=="photo" and die["dice_type"]==identity[1],
                            "Synthetic label differs from matched die")
                    expected.append((row["file"],die["mask_id"],die["value"]))
        pixels = json.loads((folder/"pixels.json").read_text(encoding="utf8"))
        require(sorted(expected)==sorted((p["file"],p["mask_id"],p["value"]) for p in pixels)
                and all(p["iou"]>=.97 and p["sides"]==settings["sides"][0] for p in pixels),
                "Pixel audit does not cover the matched training labels or failed mask overlap")
        result.append(dict(validated=batch_receipt.verify(folder),group=group, folder=str(folder), profile=str(profile), profile_sha256=profile_hash,
                           sources=sources, proof=str(proof), receipt_sha256=digest(proof/"verified.json"),
                           hashes={k:digest(folder/k) for k in ("settings.json","labels.jsonl","scenes.jsonl",
                                                               "audit.json","audit.npz","pixels.json")}))
    return result


def background_batches(root, records, folders, revisions):
    from capture_policy import validate_surface_note
    output=[]
    for path in folders:
        folder=path.resolve()
        require(folder.is_relative_to((REPO/"render-review/datasets").resolve()),"Use a training batch")
        info=read_json(folder/"settings.json")
        profile=info["surface_profile"]
        require(info["split"]=="train" and info["group"]=="locator" and profile["job"] in records and
                records[profile["job"]][4],"Unapproved or held-out surface")
        job = profile["job"]
        require(job in revisions and revisions[job] == profile["revision"], "Changed surface approval")
        validate_surface_note(profile, root, records[job].decision["annotation"])
        stamp=read_json(folder/"surface-review.json")
        require(stamp["inputs"]==batch_receipt.inputs(folder,True) and stamp["sheet"]==digest(folder/"surface.jpg")
                and stamp["reviewer"] and stamp["notes"],
                "Invalid or changed surface review")
        output.append(dict(folder=str(folder),profile=profile,receipt=digest(folder/"surface-review.json")))
    return output
