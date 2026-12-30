"""Build optional real training patches from explicitly named, human-labeled camera sessions.

This tool never updates reader weights. Without --out it only audits eligibility.
Use different physical sets AND sessions for evaluation.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path

from PIL import Image

from pack_regions import store
from review_captures import check, read_json


def collect(root,sessions,held_sets):
    # Select by existing directory name. Never interpret a session ID as a path.
    allowed=set(sessions)
    held={s.strip().casefold() for s in held_sets}
    directories=sorted(d for d in root.iterdir() if d.is_dir() and d.name in allowed)
    missing=allowed-{d.name for d in directories}
    if not allowed or missing:
        raise ValueError(f"Select existing training sessions. Missing {sorted(missing)}")
    skipped=Counter()
    candidates=[]
    for directory in directories:
        for path in sorted(directory.glob("*/prediction.json")):
            label=path.with_name("annotation.json")
            if not label.is_file():
                skipped["no annotation"]+=1
                continue
            p,a=read_json(path),read_json(label)
            if p["session"]!=directory.name or p["frame_id"]!=path.parent.name:
                raise ValueError(f"Folder and capture IDs disagree in {path}")
            if p["synthetic"] or not p.get("camera") or p.get("manual_boxes"):
                skipped["not a camera view"]+=1
                continue
            if a.get("schema")!=2 or not a.get("dice"):
                skipped["no labeled dice"]+=1
                continue
            image=path.with_name("frame.png")
            with Image.open(image) as im:
                check(p,a,*im.size,allow_unscored=True)
            group=a.get("set","").strip().casefold()
            if not group or group=="all":
                raise ValueError(f"Each physical training set needs an ID other than 'all': {label}")
            if group in held:
                skipped["reserved physical set"]+=1
                continue
            # Never derive geometry, score, readability or text from a prediction.
            dice=[]
            for d in a["dice"]:
                if not d["readable"] or not d["mark_xywh"]:
                    skipped["unreadable or missing scoring box"]+=1
                elif d.get("suggested") is not False:
                    skipped["no independent die box"]+=1
                elif d["dice_type"]=="d10" and d["text"]=="10":
                    skipped["unsupported printed ten"]+=1
                else:
                    dice.append(dict(d,style=group))
            if dice:
                candidates.append(dict(file=image,roll_id=p["session"]+"/"+p["roll_id"],
                                       frame_id=p["frame_id"],rig=p["session"],dice=dice))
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
        raise ValueError("No independent, readable die and mark pairs")
    out.mkdir(parents=True,exist_ok=False)
    store(out,rows,"real")
    # Frame IDs allow auditing exactly which view supplied a training patch.
    manifest=[dict(roll_id=r["roll_id"],frame_id=r["frame_id"],set=r["dice"][0]["style"],
                   types=[d["dice_type"] for d in r["dice"]]) for r in rows]
    (out/"sources.json").write_text(json.dumps(manifest,indent=2),encoding="utf8")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,
        default=Path(os.environ.get("LOCALAPPDATA","."))/"DiceReader/captures")
    parser.add_argument("--train-session",action="append",required=True)
    parser.add_argument("--exclude-set",action="append",default=[])
    parser.add_argument("--out",type=Path,help="New output folder, omit to inspect only")
    args=parser.parse_args()
    rows,excluded=collect(args.root,args.train_session,args.exclude_set)
    print(len(rows),"training frames")
    print("Eligible",dict(Counter((d["style"],d["dice_type"]) for r in rows for d in r["dice"])))
    print("Excluded frames or annotations",dict(excluded))
    if args.out:
        write(args.out,rows)
