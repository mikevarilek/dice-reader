"""Build optional real training patches from explicitly named, human-labeled camera sessions.

This tool never updates reader weights. Without --out it only audits eligibility.
For the current roll pool use capture_loop.py export instead.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
import re
from pathlib import Path

from PIL import Image

from pack_regions import store
from webcam_profiles import geometry
from capture_policy import eligible, identifiers, DATA
from review_jobs import policy, validate_input
from review_captures import CAPTURE_ROOT, check, read_json, region


def overlaps_die(box, dice):
    x,y,u,v=region(box)
    for d in dice:
        i,j,k,l=region(d["die_xywh"])
        if max(x,i)<min(u,k) and max(y,j)<min(v,l):
            return True
    return False


def collect(root,sessions,held_sets,*,no_die=False,skip_corrupt=False):
    # Select by existing directory name. Never interpret a session ID as a path.
    allowed=set(sessions)
    held={s.strip().casefold() for s in held_sets}
    root=root.resolve()
    permitted=None
    skipped=Counter()
    approved={}
    if root.is_relative_to(DATA) and root!=DATA/"captures":
        raise ValueError("Use capture_loop.py export for the reviewed roll dataset")
    if root==DATA/"captures":
        from cohorts import current_training
        approved={folder:(decision["annotation"],dict(job=key,revision=sha256((job/"approved.json").read_bytes()).hexdigest()))
                  for key,(folder,_,_,job,decision) in current_training(DATA,skip_corrupt,export_only=True).items() if decision}
    if root.name=="captures":
        reserved,sets=(policy(root.parent) if (root.parent/"splits.json").exists() or (root.parent/"review").exists()
                       else (set(),set()))
        if reserved & {item.casefold() for item in allowed}:
            raise ValueError("Reserved session selected for training")
        held.update(sets)
        active,errors=eligible(root.parent,reserved,held,skip_corrupt=skip_corrupt,validate=validate_input)
        permitted={folder for folder,_,_ in active}
        skipped.update(errors)
    directories=sorted(d for d in root.iterdir() if d.is_dir() and d.name in allowed)
    missing=allowed-{d.name for d in directories}
    if not allowed or missing:
        raise ValueError(f"Select existing training sessions. Missing {sorted(missing)}")
    candidates=[]
    for directory in directories:
        reviews=[]
        latest={}
        for path in sorted(directory.glob("*/prediction.json")):
            if permitted is not None and path.parent not in permitted:
                continue
            label=path.with_name("annotation.json")
            if root==DATA/"captures" and path.parent not in approved:
                skipped["no current approval"]+=1
                continue
            if not label.is_file() and path.parent not in approved:
                skipped["no annotation"]+=1
                continue
            p,a=read_json(path),approved[path.parent][0] if path.parent in approved else read_json(label)
            if p["session"]!=directory.name or p["frame_id"]!=path.parent.name:
                raise ValueError(f"Folder and capture IDs disagree in {path}")
            if p["synthetic"] or not p.get("camera") or p.get("manual_boxes"):
                skipped["not a camera view"]+=1
                continue
            if p.get("collection", "training") not in ("pool", "training"):
                skipped["reserved session"]+=1
                continue
            if a.get("schema")==2 and "no_die_boxes" in a:
                # On rolls reviewed in the new editor, take the latest saved
                # review for both exports. An undo can change either class.
                time=re.fullmatch(r"/Date\((\d+)\)/",p["time"])
                if not time or any(p[key]!=a[key] for key in ("session","roll_id","frame_id")):
                    raise ValueError(f"Invalid capture identity or timestamp: {path}")
                roll=p["roll_id"]
                latest[roll]=max(latest.get(roll,()),(int(time[1]),p["frame_id"]))
            reviews.append((path,p,a))
        for path,p,a in reviews:
            if p["roll_id"] in latest and p["frame_id"]!=latest[p["roll_id"]][1]:
                skipped["superseded review"]+=1
                continue
            if not a.get("complete", True) or a.get("skipped_boxes"):
                check(p,a,p["width"],p["height"],allow_unscored=True)
                skipped["incomplete labels"]+=1
                continue
            if a.get("schema")!=2 or not a.get("no_die_boxes" if no_die else "dice"):
                skipped["no explicit no-die boxes" if no_die else "no labeled dice"]+=1
                continue
            image=path.with_name("frame.png")
            with Image.open(image) as im:
                check(p,a,*im.size,allow_unscored=True)
            group=a.get("set","").strip().casefold()
            if not group or group=="all":
                raise ValueError(f"Each physical training set needs an ID other than 'all' in {path.parent}")
            if group in held:
                skipped["reserved physical set"]+=1
                continue
            # A negative is an explicit human decision, even for an assisted
            # box. A skipped proposal or an empty frame supplies no target.
            dice=[]
            if no_die:
                for label in a["no_die_boxes"]:
                    if overlaps_die(label["box_xywh"],a["dice"]):
                        skipped["no-die box intersects a die"]+=1
                    else:
                        dice.append(dict(die_xywh=label["box_xywh"],style=group,
                                         suggested=label["suggested"]))
            else:
                for d in a["dice"]:
                    if not d["readable"] or not d["mark_xywh"]:
                        skipped["unreadable or missing scoring box"]+=1
                    elif d.get("suggested") is not False:
                        skipped["no independent die box"]+=1
                    elif d["dice_type"]=="d10" and d["text"]=="10":
                        skipped["unsupported printed ten"]+=1
                    else:
                        dice.append(dict(d,style=(d.get("set") or group).strip().casefold()))
            if dice:
                row=dict(file=image,roll_id=p["session"]+"/"+p["roll_id"],
                         frame_id=p["frame_id"],rig=p["session"],dice=dice,sets=sorted(identifiers(a)),sensor=geometry(p))
                if root==DATA/"captures":
                    row["capture_sources"]=[approved[path.parent][1]]
                candidates.append(row)
    # One image per roll. Prefer more complete annotations, never better predictions.
    rows=[]
    used=set()
    content={}
    for row in sorted(candidates,key=lambda r:(r["roll_id"],-len(r["dice"]),r["frame_id"])):
        if row["roll_id"] in used:
            skipped["repeat view"]+=1
            continue
        key=sha256(row["file"].read_bytes()).hexdigest()
        if key in content:
            raise ValueError(f"Same PNG under different roll IDs: {row['file']} and {content[key]}")
        content[key]=row["file"]
        used.add(row["roll_id"])
        rows.append(row)
    return rows,skipped


def write(out,rows):
    if not rows:
        raise ValueError("No eligible labeled regions")
    no_die="dice_type" not in rows[0]["dice"][0]
    if any(("dice_type" not in d)!=no_die for r in rows for d in r["dice"]):
        raise ValueError("Keep no-die and positive patches separate")
    out.mkdir(parents=True,exist_ok=False)
    store(out,rows,"negative" if no_die else "real",webcam=True)
    # Frame IDs allow auditing exactly which view supplied a training patch.
    manifest=[dict(roll_id=r["roll_id"],frame_id=r["frame_id"],set=r["dice"][0]["style"],
                   sets=sorted({d["style"] for d in r["dice"]}),types=[d.get("dice_type","no die") for d in r["dice"]]) for r in rows]
    if no_die:
        for entry,row in zip(manifest,rows):
            entry["no_die_boxes"]=[dict(box_xywh=d["die_xywh"],suggested=d["suggested"]) for d in row["dice"]]
    (out/"sources.json").write_text(json.dumps(manifest,indent=2),encoding="utf8")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,
        default=CAPTURE_ROOT)
    parser.add_argument("--train-session",action="append",required=True)
    parser.add_argument("--exclude-set",action="append",default=[])
    parser.add_argument("--out",type=Path,help="New output folder, omit to inspect only")
    parser.add_argument("--no-die",action="store_true",help="Prepare only explicitly reviewed no-die boxes for shape training")
    parser.add_argument("--skip-corrupt",action="store_true",help="Exclude damaged camera records and warn")
    args=parser.parse_args()
    try:
        rows,excluded=collect(args.root,args.train_session,args.exclude_set,no_die=args.no_die,skip_corrupt=args.skip_corrupt)
    except (OSError,ValueError,KeyError,TypeError) as exc:
        parser.error(str(exc))
    print(len(rows),"training frames")
    print("Eligible",dict(Counter((d["style"],d.get("dice_type","no die")) for r in rows for d in r["dice"])))
    print("Excluded frames or annotations",dict(excluded))
    if args.out:
        write(args.out,rows)
