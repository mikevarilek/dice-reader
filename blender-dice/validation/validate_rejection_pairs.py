"""Validate matched dice and distractors without invoking the desktop reader."""
import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path

import numpy as np
from PIL import Image

from validate_dataset import Inspector, expect_empty, require, validate_fonts
from audit_geometry import close


def changed_pixels(rgb,reference,box):
    """Pixels with a channel change > 16 inside the object's own projected box."""
    x,y,w,h=box
    require(min(w,h)>=46 and min(x,y)>=5 and x+w<=rgb.shape[1]-5 and y+h<=rgb.shape[0]-5,
            "small or clipped object")
    region=np.s_[int(y):int(y+h),int(x):int(x+w)]
    delta=rgb[region].astype(np.int16)-reference[region]
    return int(np.count_nonzero((abs(delta)>16).any(axis=2)))


def check(base,audit):
    meta=json.loads((base/"settings.json").read_text(encoding="utf8"))
    require(meta["group"]=="guard" and meta["split"] in ("train","dev"),"wrong dataset")
    inspector=Inspector(audit/"standard",False) if audit else None
    if inspector:
        require(len(inspector.meshes)==len(meta["assets"]),"wrong catalog")
    report=dict(split=meta["split"],seed=meta["seed"])
    refs,controls={},{}
    seen,files=set(),set()
    counts,sides,values,style_counts,props=Counter(),Counter(),Counter(),Counter(),Counter()
    records=defaultdict(list)
    marks,probes,changed=[],[],[]
    with (base/"labels.jsonl").open(encoding="utf8") as stream:
        for line in stream:
            row=json.loads(line)
            require(row["roll_id"] not in controls,"repeated alias")
            controls[row["roll_id"]]=row
    with (base/"scenes.jsonl").open(encoding="utf8") as stream:
        for line in stream:
            row=json.loads(line)
            name,ident=row["file"],row["roll_id"]
            require(row["group"]=="guard" and row["split"]==meta["split"] and
                    row["source"]=="synthetic","mixed sources")
            require(ident not in seen and name not in files,"duplicate frame")
            seen.add(ident)
            files.add(name)
            case=row["challenge"]
            counts[case]+=1
            with Image.open(base/name) as im:
                rgb=np.asarray(im.convert("RGB"))
            with Image.open(base/row["mask"]) as im:
                mask=np.asarray(im)
            require(rgb.shape[:2]==mask.shape==(row["height"],row["width"])==(512,768),"dimensions")
            is_control=case=="control"
            require(row["expected_count"]==int(case!="empty"),"wrong count to attempt")
            require(row["physical_count"]==len(row["dice"])==int(is_control),"wrong physical dice count")
            require(row["reject_roll"]==(case not in ("control","empty")),"wrong decision")
            require(bool(mask.any())==is_control,"unexpected scoring paint")
            if case=="empty":
                require(row["empty_file"]==name and row["rig"] not in refs,"duplicate reference")
                refs[row["rig"]]=(row,rgb)
                continue
            records[row["pair_id"]].append(row)
            ref,background=refs[row["rig"]]
            require(row["empty_file"]==ref["file"],"missing reference")
            expect_empty(row,ref)
            if is_control:
                alias=dict(row)
                die=alias.pop("dice")[0]
                alias.update(die)
                require(alias==controls.pop(ident),"labels.jsonl differs from control")
                require(die["readable"] and die["visible_fraction"]==1.,"occluded control")
                changed.append(changed_pixels(rgb,background,die["die_xywh"]))
                sides[die["dice_type"]]+=1
                style_counts[die["style"]]+=1
                values[row["rig"],die["dice_type"],die["style"],die["value"]]+=1
                if inspector:
                    inspector.rays=f"rays_{ident}_1" in inspector.data
                    result=inspector.check_die(row,rgb,mask,die)
                    if inspector.rays:
                        probes.append(result["iou"])
                    marks.extend(m["guess"]==result["text"] for m in result["marks"])
            else:
                info=row["prop"]
                require(info["prop"]==("keycap" if case=="object" else case),"wrong prop")
                require(info["text"] in "0123456789" and len(info["text"])==1,"missing glyph")
                props[info["prop"],info["variant"]]+=1
                changed.append(changed_pixels(rgb,background,info["xywh"]))
    require(not controls and len(seen)==meta["frames"],"unmatched frames")
    require(counts==meta["counts"] and set(refs)==set(meta["rigs"]),"incomplete render")
    for pair,rows in records.items():
        require(len(rows)==2,"incomplete pair")
        positive,negative=rows
        require(positive["challenge"]=="control" and negative["reject_roll"],"wrong order")
        for field in ("lighting","exposure","render_seed","camera_projection","camera_position",
                      "lens","fstop","focus","rig","empty_file"):
            require(positive[field]==negative[field],"different pair "+field)
        d,prop=positive["dice"][0],negative["prop"]
        require(prop["font"]==d["font"],"unmatched font")
        close(d["center"][:2],prop["anchor"],"object anchor",1.e-6)
        close(d["yaw"],prop["yaw"],"yaw",1.e-6)
    if not meta["quick"]:
        training=meta["split"]=="train"
        require(len(records)==(624 if training else 84),"unexpected pair count")
        for rig in refs:
            for style in meta["styles"]:
                for n in range(1,7):
                    require(values[rig,"d6",style,n]==(2 if training else 1),"d6 coverage")
    require(min(changed)>=35,"missing object against reference")
    report.update(frames=len(seen),pairs=len(records),counts=counts,controls=sides,styles=style_counts,
                  props={f"{k}/{v}":n for (k,v),n in sorted(props.items())},least_changed_pixels=min(changed))
    if inspector:
        require(probes and min(probes)>.97,"paint geometry")
        report.update(font=validate_fonts({"standard":inspector}),ray_views=len(probes),
                      worst_iou=min(probes),known_position_matches=sum(marks),marks=len(marks))
    return report


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch",type=Path)
    parser.add_argument("audit",type=Path,nargs="?")
    parser.add_argument("--report",type=Path)
    args=parser.parse_args()
    text=json.dumps(check(args.batch,args.audit),indent=2)
    print(text)
    if args.report:
        with args.report.open("x",encoding="utf8") as stream:
            stream.write(text+"\n")

