"""Verify a Studio batch with independent mesh, font and image audit routines.

No trained reader runs here. Known geometry and font contours test whether paint
matches its annotations. Keep blind RGB and any model scores out of development.
"""
import argparse
from collections import Counter, defaultdict
from itertools import combinations
import json
import math
from pathlib import Path
import sys

import numpy as np
from PIL import Image

sys.dont_write_bytecode=True
from audit_geometry import Failure, require
from audit_fonts import inspect as inspect_type
from audit_pixels import Inspector


def validate_fonts(inspectors):
    records=[]
    for inspector in inspectors.values():
        records.extend(inspect_type(inspector.meshes.values(),inspector.data,Path("C:/Windows/Fonts")))
    for r in records:
        require(r["target"]==r["guess"] and r["iou"]>.8,f"unrecognized stencil {r}")
        require(r["rotated_or_flipped"]<=r["iou"]+.015,f"orientation {r}")
        if r["mirror_asymmetry"]>.08:
            require(r["mirror"]<r["iou"],f"mirror {r}")
    return dict(verified=len(records),min_iou=min(r["iou"] for r in records),
                median_iou=float(np.median([r["iou"] for r in records])))


def check_pair(d,e,gap=0.):
    # The circumspheres give a conservative, yaw-independent collision bound.
    distance=math.dist(d["center"][:2],e["center"][:2])
    require(distance>d["radius"]+e["radius"],"physical die overlap")
    l,t,w,h=d["die_xywh"]
    x,y,r,s=e["die_xywh"]
    require(l+w+gap<x or x+r+gap<l or t+h+gap<y or y+s+gap<t,"overlapping projected bounds")


def expect_empty(row,empty):
    for what in ("camera_position","camera_projection","width","height","fstop","focus","lighting","lens","rig"):
        require(row[what]==empty[what],"unpaired reference "+what)
    require(abs(row["exposure"]-empty["exposure"])<.04001,"reference exposure mismatch")


def check(args):
    base=args.batch
    meta=json.loads((base/"settings.json").read_text(encoding="utf8"))
    require(meta.get("studio"),"Expected Studio settings")
    layouts={d["layout"] for d in meta["assets"].values()}
    inspectors={layout:Inspector(args.audit/layout,False) for layout in layouts}
    font_report=validate_fonts(inspectors)
    print("Glyphs",font_report,flush=True)
    crops,nonempty,per_count=Counter(),Counter(),Counter()
    uncertain=[]
    family,types,arrangements=Counter(),Counter(),Counter()
    distinct=defaultdict(set)
    duplicate=Counter()
    counted=Counter()
    matching=Counter()
    dozen=meta["group"]=="dozen"
    seen,seenfiles,seenmasks,refs=set(),set(),set(),{}
    result_marks={"labels":[],"scenes":[]}
    jaccard=[]
    total=0
    for group in ("scenes","labels"):
        with (base/(group+".jsonl")).open(encoding="utf8") as stream:
            for line in stream:
                row=json.loads(line)
                require(row["source"]=="synthetic" and row["split"]==meta["split"] and
                        row["group"]==meta["group"],"source provenance")
                require(row["roll_id"] not in seen and row["file"] not in seenfiles and
                        row["mask"] not in seenmasks,"duplicate record or output file")
                seen.add(row["roll_id"])
                seenfiles.add(row["file"])
                seenmasks.add(row["mask"])
                require(row["rig"] in meta["rigs"],"unknown surface")
                camera=np.asarray(row["camera_projection"])@np.r_[row["camera_position"],1.]
                require(np.max(abs(camera[[0,1,3]]))<.0001,"camera origin disagrees with projection")
                with Image.open(base/row["file"]) as im:
                    rgb=np.asarray(im.convert("RGB"))
                with Image.open(base/row["mask"]) as im:
                    mask=np.asarray(im)
                require(rgb.shape[:2]==mask.shape==(row["height"],row["width"]),"dimensions")
                dice=row.get("dice",[row])
                require(set(np.unique(mask))==set(range(len(dice)+1)),"unexpected mask ID")
                if group=="scenes":
                    require(len(dice)==row["expected_count"],"incorrect expected count")
                    if dice:
                        nonempty[row["rig"]]+=1
                        per_count[len(dice)]+=1
                        if dozen:
                            n=len(dice)
                            counted[row["rig"],n]+=1
                            require(n in (6,12),"invalid full set count")
                            expected=Counter({f"d{x}":n//6 for x in meta["sides"]})
                            require(Counter(d["dice_type"] for d in dice)==expected,"incomplete set")
                            if row["arrangement"]=="matching":
                                matching[row["rig"],n]+=1
                            if row["arrangement"]=="two_sets":
                                styles={d["style"] for d in dice}
                                require(len(styles)==2 and all(
                                    {d["dice_type"] for d in dice if d["style"]==s}==set(expected)
                                    for s in styles),"incomplete pair of sets")
                        arrangements[row["arrangement"]]+=1
                        distinct[row["rig"]].update((d["dice_type"],d["value"]) for d in dice)
                        if len({(d["style"],d["dice_type"],d["value"]) for d in dice})<len(dice):
                            duplicate[row["rig"]]+=1
                        if row["arrangement"]=="matching":
                            require(len({d["style"] for d in dice})==1,"matching set changed")
                        if row["arrangement"]=="pair":
                            require(len(set((d["style"],d["dice_type"]) for d in dice))<len(dice),"missing pair")
                    else:
                        require(row["file"]==row["empty_file"],"missing empty tray")
                        refs[row["file"]]=row
                else:
                    crops[row["rig"],row["style"],row["dice_type"],row["value"]]+=1
                for d,e in combinations(dice,2):
                    check_pair(d,e,.009*row["width"]-.002 if dozen else 0.)
                if "empty_file" in row:
                    require(row["empty_file"] in refs,"background not declared before use")
                    expect_empty(row,refs[row["empty_file"]])
                for code,die in enumerate(dice,1):
                    require(die["mask_id"]==code,"mask out of sequence")
                    inspector=inspectors[die["layout"]]
                    key=f"rays_{row['roll_id']}_{code}"
                    inspector.rays=key in inspector.data
                    try:
                        out=inspector.check_die(row,rgb,mask,die)
                    except Failure as exc:
                        raise Failure(f"{row['file']} #{code}: {exc}") from exc
                    if inspector.rays:
                        jaccard.append(out["iou"])
                    for mark in out["marks"]:
                        result_marks[group].append(mark["guess"]==out["text"])
                    mat=meta["styles"][die["style"]]["family"]
                    if "material_family" in die:
                        require(mat==die["material_family"],"material family")
                        rule={"d4":"apex","d10":"zero-ten"}.get(die["dice_type"],"top")
                        require(die["scoring_rule"]==rule,"score convention")
                    if out["print_uncertain"]:
                        uncertain.append(dict(file=out["file"],mask_id=code,type=die["dice_type"],
                                              value=die["value"],material=mat,mark_pixels=out["pixels"],
                                              partial=out["partial_scoring_ink"]))
                    family[mat]+=1
                    types[die["dice_type"]]+=1
                    total+=1
    require(len(seen)==meta["frames"],"settings frame count")
    for rig in meta["rigs"]:
        require(nonempty[rig]==meta["trays"]+4*int(meta.get("large",False)),"tray coverage")
        if dozen:
            require(sum(r["rig"]==rig for r in refs.values())==1,"unexpected number of references")
            for group_size in (6,12):
                require(counted[rig,group_size]==meta["trays"]//2,"unbalanced totals")
                require(matching[rig,group_size]>0,"missing matching sets")
            if meta["trays"]>=14:
                require(len(distinct[rig])==sum(meta["sides"]),"missing tray outcome")
        elif meta["split"]=="test" and meta["trays"]>=72:
            require(len(distinct[rig])==sum(meta["sides"]),"missing tray outcome")
            require(meta["all_types"] or duplicate[rig]>0,"missing repeated score pairs")
        for style in meta["styles"]:
            for n in meta["sides"]:
                expected=meta["poses"]+{4:2,20:1}.get(n,0)*meta["extra"]
                if n==4:
                    expected+=meta.get("extra_d4",0)
                for value in range(1,n+1):
                    count=0 if meta["quick"] and value>1 else expected
                    require(crops[rig,style,f"d{n}",value]==count,"value coverage")
    require(len(jaccard)==sum(key.startswith("rays_") for a in inspectors.values() for key in a.data),
            "unmatched ray sidecars")
    if jaccard:
        require(min(jaccard)>=args.min_iou,f"paint ray IoU {min(jaccard):.4f}")
    return dict(group=meta["group"],seed=meta["seed"],frames=len(seen),crops=sum(crops.values()),
                trays=sum(nonempty.values()),empty=len(refs),poses=total,types=types,
                family=family,arrangements=arrangements,by_count=per_count,fonts=font_report,
                distinct_tray_results={rig:len(d) for rig,d in distinct.items()},duplicate_rolls=duplicate,
                camera_ray_probes=len(jaccard),worst_ray_intersection=min(jaccard) if jaccard else None,
                uncertain_prints=uncertain,
                rgb_oracle={g:dict(matched=sum(rows),marks=len(rows)) for g,rows in result_marks.items()})


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch",type=Path)
    parser.add_argument("audit",type=Path)
    parser.add_argument("--min-iou",type=float,default=.97)
    parser.add_argument("--report",type=Path)
    args=parser.parse_args()
    report=check(args)
    text=json.dumps(report,indent=2)
    print(text)
    if args.report:
        with args.report.open("x",encoding="utf8") as out:
            out.write(text+"\n")
