"""Select validation rolls or verify and freeze a separate test set for replay."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import webbrowser

from capture_policy import SAFE, INPUTS, fingerprint, identifiers, registry, DATA
from review_decisions import approved_annotation, load_reviews
from roll_pool import selected
from cohorts import current_training, assignments
from review_jobs import save_json, validate_input
from review_labels import differences, original_labels, valid_name
from review_captures import check, require, read_json
from webcam_profiles import geometry

HERE=Path(__file__).resolve().parent
ROLES=("comparison","reserved")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def first_views(root, role):
    require(role in ROLES,"Invalid benchmark role")
    policy=assignments(root)
    sessions=set(policy[role+"_sessions"])
    sets=set(policy[role+"_sets"])
    require(sessions and sets,"Assign sessions and physical sets before verifying")
    views={}
    excluded=[]
    for session in sorted((root/"captures").iterdir()):
        if session.name.casefold() not in sessions:
            continue
        require(session.resolve()==session and session.is_dir(),"Invalid session")
        sessions.remove(session.name.casefold())
        first={}
        for folder in sorted(session.iterdir()):
            if not folder.is_dir():
                continue
            require(SAFE.fullmatch(folder.name) and all((folder/k).resolve()==folder/k for k in INPUTS),
                    "Linked or invalid capture")
            p=read_json(folder/"prediction.json")
            require((p["session"],p["frame_id"])==(session.name,folder.name) and SAFE.fullmatch(p["roll_id"])
                    and re.fullmatch(r"/Date\((\d+)\)/",p["time"]),"Invalid first-frame identity or time")
            if p["synthetic"] or not p.get("camera") or p.get("manual_boxes"):
                excluded.append([session.name,folder.name,"non-camera"])
                continue
            require(p.get("collection",role) in ("pool",role) and identifiers(p)<=sets and
                    all(k.casefold() in sets for k in p.get("session_sets",[])), "Conflicting session assignment")
            a=read_json(folder/"annotation.json") if (folder/"annotation.json").exists() else None
            validate_input(folder,p,a)
            key=fingerprint(folder)[:20]
            job=root/"review"/key
            require(not (job/"hold.json").exists(),f"Resolve hold on {key} before scoring")
            roll=p["roll_id"]
            item=(int(p["time"][6:-2]),folder,key,p,a,job)
            if roll in first:
                excluded.append([session.name,max(item,first[roll])[1].name,"repeat"])
                item=min(item,first[roll])
            first[roll]=item
        require(first,f"No camera frames in {session}")
        for time,folder,key,p,a,job in sorted(first.values()):
            approval=job/"approved.json"
            labels=read_json(approval)["labels"] if approval.exists() else None
            rev=digest(approval) if labels else "original"
            path=root/"verification"/role/key/rev
            views[key]=(time,folder,p,a,labels,path)
    require(not sessions and views,"Missing benchmark sessions")
    return views,excluded


def declare(root,count):
    """Lock the next total before collecting any of the additional exposures."""
    file=root/"verification/reserved/expected.json"
    file.parent.mkdir(parents=True,exist_ok=True)
    require(count>0,"Declare a positive total")
    prior=None
    if file.exists():
        previous=read_json(file)
        if previous["count"]==count:
            return
        views,_=first_views(root,"reserved")
        require(previous["count"]==len(views)<count and all((v[-1]/"verified.json").exists() for v in views.values()),
                "Complete the declared inventory before adding more throws")
        prior=digest(file)
        archive=file.with_name(prior+".json")
        if not archive.exists():
            archive.write_bytes(file.read_bytes())
    save_json(file,dict(count=count,previous=prior))


def reopen(root,role,key):
    views,_=first_views(root,role)
    require(key in views,"Unknown verification ID")
    folder=views[key][-1]
    verified=folder/"verified.json"
    version=digest(verified)
    history=folder/"history"/version
    history.mkdir(parents=True,exist_ok=False)
    for name in ("verified.json","dispute.json"):
        if (folder/name).exists():
            (folder/name).rename(history/name)
    save_json(folder/"revision.json",dict(previous=version))


def revision(path):
    if (path/"dispute.json").exists():
        return digest(path/"dispute.json")
    if (path/"revision.json").exists():
        return digest(path/"revision.json")
    return None if path.name=="original" else path.name


def prepare(root,role,expected=None,*,skip_corrupt=False):
    from capture_policy import pool_mode
    if role=="comparison" and pool_mode(root):
        current_training(root,skip_corrupt)
        return None
    require(role!="reserved" or not skip_corrupt,"Resolve damaged records before final evaluation")
    current_training(root,skip_corrupt)
    views,excluded=first_views(root,role)
    if role=="reserved":
        file=root/"verification"/role/"expected.json"
        if expected is not None:
            require(expected>0,"Predeclare a positive final roll count")
            file.parent.mkdir(parents=True,exist_ok=True)
            require(file.exists() and read_json(file)["count"]==expected,
                    "Use --declare before collection. The predeclared final roll count is locked")
        require(file.exists() and read_json(file)["count"]==len(views),"Use --declare before collection and reconcile final roll count")
    cards=[]
    for key,(_,folder,p,a,approved,path) in views.items():
        if (path/"verified.json").exists():
            continue
        draft=path/"dispute.json"
        current=read_json(draft) if draft.exists() else None
        image=(folder/"frame.png").relative_to(root).as_posix()
        labels=dict(set=(approved or {}).get("set") or (a or {}).get("set") or p.get("set",""),dice=[],no_die=[],view="unknown")
        reasons=[]
        if current:
            labels=current["labels"]
            reasons=["Resolve disagreement and confirm your final answer. "+json.dumps(current["conflict"])]
        cards.append(dict(id=key,revision=revision(path),verify=role,labels=labels,
                          session=p["session"],roll=p["roll_id"],frame=p["frame_id"],image=image,preview=image,
                          width=p["width"],height=p["height"],status="check" if current else "ready",
                          stage="human",notes="Draw every die and scoring mark from this exact exposure.",
                          reasons=reasons,skipped_boxes=[],predictions=[],human=None))
    page=root/("verify-"+role+".html")
    print(role,len(views),"first exposures,",len(excluded),"excluded,",len(cards),"awaiting verification")
    template=(HERE/"review_template.html").read_text(encoding="utf8")
    page.write_text(template.replace("/*DATA*/null",json.dumps(cards).replace("<","\\u003c")),encoding="utf8")
    if cards:
        print(page)
        return page


def truth(root,role,p,labels,policy=None):
    a=approved_annotation(p,None,labels)
    policy=policy or assignments(root)
    require(identifiers(a)<=set(policy[role+"_sets"]),"Unassigned physical set in verification")
    require(valid_name(a.get("surface")),"Identify the surface")
    for other in ("training",*ROLES):
        if other!=role:
            require(a.get("artwork") not in policy[other+"_artwork"],"Artwork overlaps another group")
    a["assisted"]=False
    for d in a["dice"]:
        d["suggested"]=False
    for d in a["no_die_boxes"]:
        d.update(suggested=False,proposal_xywh=None)
    check(p,a,p["width"],p["height"],allow_unscored=True)
    return a


def accept(root,payload):
    role=payload["verify"]
    views,_=first_views(root,role)
    pending={}
    require(payload["decisions"],"Empty verification")
    for item in payload["decisions"]:
        key=item["id"]
        require(key in views and key not in pending,"Stale or repeated verification")
        _,folder,p,original,approved,path=views[key]
        draft=path/"dispute.json"
        target=path/"verified.json"
        require(not target.exists() and item["revision"]==revision(path),
                "Stale verification. Reopen the verification page.")
        labels=item["labels"]
        a=truth(root,role,p,labels)
        conflict={}
        previous=None
        if (path/"revision.json").exists():
            old=read_json(path/"revision.json")["previous"]
            previous=read_json(path/"history"/old/"verified.json")["labels"]
        for source,prior in (("saved",original_labels(original)),("approved",approved),("previous",previous)):
            if prior:
                issues=set(differences(prior,labels))-{"no-die regions"}
                if issues:
                    conflict[source]=dict(issues=sorted(issues),dice=prior["dice"])
        if conflict and not draft.exists():
            target=draft
        pending[key]=target,dict(id=key,role=role,source=fingerprint(folder),labels=labels,truth=a,
                                 conflict=conflict,revision=item["revision"])
    state=registry(root)
    for target,value in pending.values():
        art=value["truth"].get("artwork")
        if art:
            require(state["artwork"].setdefault(art,role)==role,"Artwork belongs to another role")
    save_json(root/"roles.json",state)
    for target,value in pending.values():
        target.parent.mkdir(parents=True,exist_ok=True)
        save_json(target,value)


def validation_rolls(root,runner,skip_corrupt=False):
    records,_=load_reviews(root,skip_corrupt)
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
        code={f.name:digest(f) for f in (HERE/"roll_pool.py", Path(__file__), HERE/"review_decisions.py",HERE/"review_captures.py",
            HERE/"webcam_profiles.py",HERE.parent/"evaluation/compare_capture.py")})


def inventory(root,role,runner,skip_corrupt=False):
    from capture_policy import pool_mode
    if role=="comparison" and pool_mode(root):
        return validation_rolls(root,runner,skip_corrupt)
    views,excluded=first_views(root,role)
    if role=="reserved":
        require(read_json(root/"verification/reserved/expected.json")["count"]==len(views),"Final roll count changed")
    rows=[]
    missing=[]
    policy=assignments(root)
    seen=set()
    for key,(time,folder,p,a,approved,path) in views.items():
        verified=path/"verified.json"
        if not verified.exists():
            missing.append((key,"dispute" if (path/"dispute.json").exists() else "missing"))
            continue
        data=read_json(verified)
        answer=truth(root,role,p,data["labels"],policy)
        require(data["source"]==fingerprint(folder) and data["truth"]==answer and data["role"]==role and
                data["id"]==key and data["revision"]==revision(path) and (not data["conflict"] or (path/"dispute.json").exists()),
                "Invalid verification")
        hashes={k:digest(folder/k) for k in INPUTS if (folder/k).is_file()}
        require(hashes["frame.png"] not in seen,"Duplicate first photo")
        seen.add(hashes["frame.png"])
        rows.append(dict(session=p["session"],frame_id=p["frame_id"],roll_id=p["roll_id"],time_ms=time,
                         set=answer["set"],reference="empty" if answer["empty"] else "drawn",
                         hashes=hashes,truth=answer,width=p["width"],height=p["height"],sensor=geometry(p),
                         camera=p["camera"],camera_fps=p.get("camera_fps"),format=p.get("format"),
                         verified=digest(verified),verification_id=key,approval=path.name))
    require(not missing,f"Verified {len(rows)}/{len(views)} first frames. Run benchmarks.py {role}. {missing}")
    return dict(role=role,frames=rows,excluded=excluded,expected=len(views),runner=digest(runner),
                code={f.name:digest(f) for f in (Path(__file__),HERE/"review_captures.py",
                       HERE/"webcam_profiles.py",HERE.parent/"evaluation/compare_capture.py")})


def seal(root,role,runner,*,skip_corrupt=False):
    batch=inventory(root,role,runner,skip_corrupt)
    payload=json.dumps(batch,sort_keys=True,ensure_ascii=True,allow_nan=False).encode()
    target=root/"benchmarks"/role/(sha256(payload).hexdigest()+".json")
    target.parent.mkdir(parents=True,exist_ok=True)
    if not target.exists():
        with target.open("xb") as f:
            f.write(payload)
    require(digest(target)==target.stem,"Modified benchmark")
    return target


def load(root,path,role,runner,manifest):
    batch=read_json(path)
    require(path.stem==digest(path) and batch==json.loads(json.dumps(inventory(root,role,runner,batch.get("skip_corrupt",False)))),"Benchmark changed. Verify a new version.")
    training=json.loads(manifest.read_text(encoding="utf8"))
    require(training,"Empty training manifest")
    if batch.get("unit")=="roll":
        from capture_policy import roll_key
        train={roll_key(t) for t in training}
        images={t["image_sha256"] for t in training}
        for row in batch["frames"]:
            require(roll_key(row) not in train and not images.intersection(row["hashes"].values()),"Training overlap")
        return batch
    sessions={t["session"].casefold() for t in training}
    sets=set().union(*(identifiers(t) for t in training))
    images={t["image_sha256"] for t in training}
    artwork={t["artwork"] for t in training if t.get("artwork")}
    for row in batch["frames"]:
        require(row["session"].casefold() not in sessions and not sets & identifiers(row["truth"]) and
                not images.intersection(row["hashes"].values()) and row["truth"].get("artwork") not in artwork,
                "Training overlap")
    return batch


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("role",choices=ROLES)
    parser.add_argument("--skip-corrupt",action="store_true",help="Skip damaged training inputs only")
    parser.add_argument("--expected",type=int)
    parser.add_argument("--declare",type=int,help="Predeclare the total reserved inventory before collection")
    parser.add_argument("--recheck",help="Archive a verification and request a new blind reading by ID")
    parser.add_argument("--open",action="store_true")
    args=parser.parse_args()
    if args.declare is not None:
        require(args.role=="reserved","Only final inventories have a declared total")
        declare(DATA,args.declare)
        print("Declared",args.declare,"reserved rolls")
        raise SystemExit(0)
    if args.recheck:
        reopen(DATA,args.role,args.recheck)
    page=prepare(DATA,args.role,args.expected,skip_corrupt=args.skip_corrupt)
    if not page:
        print(seal(DATA,args.role,HERE.parent/"out/evaluations/capture/CaptureChecks.exe",skip_corrupt=args.skip_corrupt))
    elif args.open:
        webbrowser.open(page.as_uri())
