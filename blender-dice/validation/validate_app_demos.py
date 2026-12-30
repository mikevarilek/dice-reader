"""Verify demo pairs, including the sight lines blocked by the paper disc."""
import argparse
from itertools import combinations
import json
from pathlib import Path

import numpy as np
from PIL import Image

from validate_dataset import Inspector, check_pair, expect_empty, require, validate_fonts
from audit_geometry import close


def verify_disc(row,d,inspector,clean,mask,rgb):
    for field in ("die_xywh","mark_xywh","rotation","center","radius","value","style","yaw","layout"):
        require(d[field]==clean[field],"misaligned d4")
    require(not d["readable"] and d["visible_pixels"]==d["visible_fraction"]==0,"readable d4 in diagnostic")
    require(d["unobstructed_pixels"]==clean["visible_pixels"],"inconsistent d4 paint area")
    require(not (mask==d["mask_id"]).any(),"secret score in visible mask")
    marks=[m for m in d["marks"] if m["scoring"]]
    require(len(marks)==3 and all(m["visible_ink_pixels"]==0 for m in marks),"uncovered apex")
    prop=row["prop"]
    require(prop["kind"]=="matte_disc","missing disc")
    center=np.asarray(prop["center"])
    vertices=inspector.data[d["style"]+"_d4_vertices"]
    world=d["center"]+d["radius"]*vertices@np.array(d["rotation"]).T
    close(center[:2],d["center"][:2],"disc center",1.e-6)
    close(center[2],world[:,2].max(),"disc touches tip",2.e-6)
    # A 128-sided disc has a guaranteed solid interior out to its inradius.
    # Check every pixel that an independently raycast d4 would expose.
    rays=inspector.data[f"rays_{row['roll_id']}_{d['mask_id']}"]
    require(len(rays)>0,"missing camera rays")
    y,x=np.divmod(rays,row["width"])
    plane=np.column_stack(((x+.5)*2/row["width"]-1,1-(y+.5)*2/row["height"],
                           np.zeros(len(x)),np.ones(len(x))))
    xyz=plane@np.linalg.inv(row["camera_projection"]).T
    eye=np.array(row["camera_position"])
    directions=xyz[:,:3]/xyz[:,3:]-eye
    points=eye+directions*((center[2]-eye[2])/directions[:,2])[:,None]
    gap=prop["radius"]*np.cos(np.pi/128)-np.linalg.norm(points-center,axis=1).max()
    require(gap>0.,"disc misses a scoring ray")
    sample=rgb[y,x].astype(float)
    require(sample.max()<115 and np.ptp(sample.mean(axis=1))<31,"unexpected surface through disc")
    return len(x)


def audit(base,sidecar):
    meta=json.loads((base/"settings.json").read_text(encoding="utf8"))
    require(meta["group"]=="demos" and meta["split"]=="demo","wrong purpose")
    inspector=Inspector(sidecar/"standard",True)
    require(len(meta["assets"])==len(inspector.meshes),"missing mesh")
    result=dict(font=validate_fonts({"standard":inspector}))
    seen=set()
    startups={}
    refs={}
    scores={4:3,6:3,8:3,10:4,12:7,20:20}
    blocked,agreement,matches=0,[],[]
    with (base/"scenes.jsonl").open(encoding="utf8") as stream:
        for line in stream:
            row=json.loads(line)
            require(row["group"]=="demos" and row["split"]=="demo","wrong split")
            require(row["roll_id"] not in seen,"repeated roll")
            seen.add(row["roll_id"])
            with Image.open(base/row["file"]) as im:
                rgb=np.asarray(im.convert("RGB"))
            with Image.open(base/row["mask"]) as im:
                mask=np.asarray(im)
            require(rgb.shape[:2]==mask.shape==(800,1200),"image dimensions")
            dice=row["dice"]
            require(len(dice)==row["expected_count"],"incorrect count")
            if not dice:
                require(row["arrangement"]=="empty" and not mask.any(),"invalid reference")
                refs[row["file"]]=row
                continue
            expect_empty(row,refs[row["empty_file"]])
            kind,name=row["arrangement"],row["design"]
            require(len(dice)==6 and kind in ("startup","diagnostic"),"wrong scene")
            if kind=="startup":
                require(name not in startups and not row["reject_roll"] and row["expected_total"]==40,"startup")
                startups[name]=dice
            else:
                require(name in startups and row["reject_roll"] and row["expected_total"] is None,"diagnostic")
            for a,b in combinations(dice,2):
                check_pair(a,b)
            for code,(n,d) in enumerate(zip(scores,dice),1):
                require(d["dice_type"]==f"d{n}" and d["mask_id"]==code,"wrong die")
                require(d["value"]==(10 if kind=="diagnostic" and n==10 else scores[n]),"wrong score")
                require(d["style"]==meta["designs"][name][str(n)][0],"wrong style")
                if kind=="diagnostic" and n==4:
                    blocked+=verify_disc(row,d,inspector,startups[name][0],mask,rgb)
                    continue
                require(d["readable"] and d["visible_fraction"]==1.,"unexpected occlusion")
                require(np.count_nonzero(mask==code)==d["visible_pixels"],"paint area")
                out=inspector.check_die(row,rgb,mask,d)
                agreement.append(out["iou"])
                matches.extend(m["guess"]==out["text"] for m in out["marks"])
    count=len(meta["designs"])
    require(len(refs)==1 and len(startups)==count and len(seen)==2*count+1,"paired coverage")
    require(min(agreement)>.97,"paint silhouette mismatch")
    result.update(pairs=count,readable_views=len(agreement),first_hit_min=min(agreement),
                  known_location_matches=sum(matches),marks=len(matches),blocked_paint_rays=blocked)
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch",type=Path)
    parser.add_argument("audit",type=Path)
    parser.add_argument("--report",type=Path)
    args=parser.parse_args()
    text=json.dumps(audit(args.batch,args.audit),indent=2)
    print(text)
    if args.report:
        with args.report.open("x",encoding="utf8") as stream:
            stream.write(text+"\n")

