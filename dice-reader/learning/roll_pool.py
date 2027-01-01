"""Route original frames together by roll. Only accepted training views supply examples."""
from collections import defaultdict
from hashlib import sha256
from pathlib import Path

from capture_policy import fingerprint, registry, roll_key
from review_jobs import save_json, read_json
from review_captures import require, iou
from review_labels import assess, original_labels, differences, agent_result

STAGES=("incoming","processing","needs-review","dataset/training","dataset/validation","dataset/test","excluded")


def prepare(root):
    root.mkdir(parents=True,exist_ok=True)
    for name in STAGES:
        (root/name).mkdir(parents=True,exist_ok=True)


def automatic_labels(record):
    """A user-confirmed roll needs a complete independent reading. Never train from guesses alone."""
    _,p,a,job,decision=record
    if decision or (job/"hold.json").exists() or not a or not a.get("complete",True) or a.get("skipped_boxes"):
        return
    if (job/"resolution.json").exists():
        return
    human=original_labels(a)
    labels,reasons,_,stage=assess(job,p,human)
    if stage!="human":
        return
    draft=agent_result(job,"draft",p,[])
    if not draft or not draft["complete"] or not isinstance(draft.get("run_id"),str) or not draft["run_id"].strip():
        return
    def consistent(reply):
        dice=reply["dice"]
        if len(dice)<=len(human["dice"]):
            return not differences(human,reply)
        # Two readers can recover an extra, separate die. Never overturn an explicit
        # empty tray, an existing value, an unreadable mark or a rejected region.
        if not human["dice"] or not all(d["mark"] and d["text"] for d in dice):
            return False
        existing=[d for d in dice if any(iou(h["box"],d["box"])>.1 for h in human["dice"])]
        return not differences(human,dict(reply,dice=existing))

    if not consistent(labels) or not consistent(draft["labels"]):
        return
    if any(d["text"] is not None and not d["mark"] for d in draft["labels"]["dice"]):
        return
    # Flagged orientation, sampled checks and model mistakes need two matching reviewers.
    if reasons or (job/"check.json").exists():
        second=agent_result(job,"check",p,[])
        if (not second or not second["complete"] or not isinstance(second.get("run_id"),str) or not second["run_id"].strip() or
            second["run_id"].strip()==draft["run_id"].strip() or differences(draft["labels"],second["labels"]) or
            not consistent(second["labels"])):
            return
    if any(d["text"] is not None and not d["mark"] for d in labels["dice"]):
        return
    labels["set"]=human.get("set") or p.get("set") or ""
    return labels


def move(folder,root,stage):
    target=root/stage/folder.parent.name/folder.name
    if folder==target:
        return folder
    require(folder.resolve()==folder and target.resolve()==target,"Unexpected linked capture path")
    target.parent.mkdir(parents=True,exist_ok=True)
    require(not target.exists(),f"Duplicate destination {target}")
    folder.rename(target)
    return target


def organize(root,records,links,skip_corrupt=False):
    """Persist ownership before moving anything. A retry resumes a partial move."""
    from capture_loop import approve, resolve
    prepare(root)
    state=registry(root)
    roles=state.setdefault("rolls",{})
    owners=state.setdefault("owners",{})
    groups=defaultdict(list)
    for folder,(p,a,_,digest) in links.items():
        groups[roll_key(p)].append((folder,digest.hex()))
    duplicate=set()
    # Original files have a single owner, even when another roll reuses the pixels.
    for key in sorted(groups,key=lambda k:(k not in roles,k)):
        hashes={d for _,d in groups[key]}
        if any(owners.get(d,key)!=key for d in hashes):
            if key in roles:
                raise ValueError(f"Duplicate image connects previously assigned rolls at {key}")
            duplicate.add(key)
        else:
            owners.update(dict.fromkeys(hashes,key))
    pending=[]
    for job,record in records.items():
        if roll_key(record[1]) in duplicate:
            continue
        labels=automatic_labels(record)
        if labels is not None:
            pending.append(dict(id=job,labels=labels))
    if pending:
        approve(root,pending,skip_corrupt,automatic=True)
        records,_=resolve(root,skip_corrupt)
    active={roll_key(r[1]):r for r in records.values()}
    new=[k for k,r in active.items() if r[4] and k not in roles and k not in duplicate]
    new.sort(key=lambda k:sha256(("roll-v1/"+k).encode()).digest())
    held=list(roles.values()).count("validation")
    for key in new:
        n=len(roles)+1
        target=max(int(n>1),(15*n+50)//100)
        roles[key]="validation" if held<target else "training"
        held+=roles[key]=="validation"
    for key,views in groups.items():
        if key in roles:
            for _,digest in views:
                require(state["images"].setdefault(digest,roles[key])==roles[key],"Conflicting image role")
    save_json(root/"roles.json",state)
    (root/"review").mkdir(exist_ok=True)
    (root/"review/roles-required").touch()
    (root/"review/rolls-required").touch()
    for key,views in groups.items():
        if key not in active:
            continue
        folder,p,a,job,decision=active[key]
        if key in duplicate:
            stage="excluded"
        elif decision:
            stage="dataset/"+roles[key]
        elif (job/"hold.json").exists() or assess(job,p,original_labels(a))[-1]=="human":
            stage="needs-review"
        else:
            stage="processing"
        for path,_ in views:
            if path!=folder:
                old=root/"review"/fingerprint(path)[:20]/"hold.json"
                if decision and old.exists():
                    old.rename(old.with_name("superseded-"+sha256(old.read_bytes()).hexdigest()+".json"))
            moved=move(path,root,stage)
            summary=moved/"review.json"
            status=(dict(job=job.name,stage=stage,decision=decision) if path==folder else
                    dict(stage=stage,superseded_by=job.name))
            if not summary.exists() or read_json(summary)!=status:
                save_json(summary,status)
    return resolve(root,skip_corrupt)[0]


def selected(root,records,role):
    state=registry(root)
    return {k:r for k,r in records.items() if r[4] and state["rolls"].get(roll_key(r[1]))==role
            and r[0].parent.parent==root/"dataset"/role}


def process(root,skip_corrupt=False):
    from capture_loop import resolve
    prepare(root)
    links={}
    records,_=resolve(root,skip_corrupt,links=links)
    return organize(root,records,links,skip_corrupt)


def validation(root,runner,skip_corrupt=False):
    from capture_loop import resolve
    from benchmarks import digest, geometry, INPUTS, HERE
    import benchmarks
    records,_=resolve(root,skip_corrupt)
    rows=[]
    for key,(folder,p,_,job,decision) in sorted(selected(root,records,"validation").items()):
        a=decision["annotation"]
        hashes={k:digest(folder/k) for k in INPUTS if (folder/k).is_file()}
        stamp=digest(job/"approved.json")
        rows.append(dict(session=p["session"],frame_id=p["frame_id"],roll_id=p["roll_id"],
            time_ms=int(p["time"][6:-2]),set=a["set"],reference="reviewed",hashes=hashes,
            truth=a,width=p["width"],height=p["height"],sensor=geometry(p),camera=p["camera"],
            camera_fps=p.get("camera_fps"),format=p.get("format"),verified=stamp,verification_id=key,
            approval=stamp,stage="dataset/validation"))
    require(rows,"No accepted validation rolls. Process at least two different rolls.")
    return dict(role="comparison",unit="roll",skip_corrupt=skip_corrupt,frames=rows,excluded=[],expected=len(rows),runner=digest(runner),
        code={f.name:digest(f) for f in (Path(__file__),Path(benchmarks.__file__),HERE/"review_captures.py",
            HERE/"webcam_profiles.py",HERE.parent/"evaluation/compare_capture.py")})
