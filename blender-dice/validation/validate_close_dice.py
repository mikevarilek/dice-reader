"""Independent projection and contact checks for the Studio proximity experiment."""
import argparse
from collections import Counter
from itertools import combinations
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image

from validate_dataset import Inspector, require, validate_fonts, expect_empty
from audit_geometry import check_pose, close, visible_text
from audit_pixels import box, check_silhouette


def minkowski_gap(a,b):
    """Signed distance from zero to the convex hull of all pair differences."""
    cloud=np.asarray(a)[:,None]-np.asarray(b)[None,:]
    points=sorted(set(map(tuple,cloud.reshape(-1,2))))
    def chain(seq):
        result=[]
        for x,y in seq:
            while len(result)>1:
                u,v=result[-2]
                s,t=result[-1]
                if (s-u)*(y-v)>(t-v)*(x-u):
                    break
                result.pop()
            result.append((x,y))
        return result[:-1]
    hull=np.array(chain(points)+chain(reversed(points)))
    edge=np.roll(hull,-1,axis=0)-hull
    outward=edge[:,[1,0]]*[1,-1]
    along=np.clip(-(hull*edge).sum(1)/(edge*edge).sum(1),0,1)
    distance=np.linalg.norm(hull+edge*along[:,None],axis=1).min()
    return float(-distance if ((outward*hull).sum(1)>=0).all() else distance)


def geometry(d,inspector):
    n=int(d["dice_type"][1:])
    local=inspector.data[f"{d['style']}_d{n}_vertices"]
    return local*d["radius"]@np.array(d["rotation"]).T+d["center"]


def contact(row,inspector,meta):
    a,b=row["dice"][:2]
    spacing=row["spacing"]
    measured=minkowski_gap(a["silhouette"],b["silhouette"])
    close(measured,spacing["gap_px"],"projected separation",.003)
    axis=np.array(spacing["support_axis"])
    close(np.linalg.norm(axis),1.,"unit separation axis",1.e-6)
    first,second=geometry(a,inspector),geometry(b,inspector)
    left=(first[:,:2]@axis).max()
    right=(second[:,:2]@axis).min()
    close(right-left,spacing["clearance"],"plane separation",2.e-6)
    if spacing["physical_contact"]:
        point=np.asarray(spacing["contact_point"])
        close([left,right],point[:2]@axis,"support plane contact",2.e-6)
        # One point on a shared supporting plane proves actual contact when
        # the point lies on both solids. The cube wall can be hit mid-face.
        for d,vertices in ((a,first),(b,second)):
            if np.linalg.norm(vertices-point,axis=1).min()<2.e-6:
                continue
            require(d["dice_type"]=="d6","contact is not on a support vertex")
            local=(point-d["center"])@np.array(d["rotation"])/d["radius"]
            plane=np.sort(abs(local))
            close(plane[-1],1/math.sqrt(3),"cube contact wall",3.e-6)
            bevel=meta["assets"]["d6_"+d["style"]]["bevel_width"]
            require(plane[1]<plane[2]-bevel,"contact over rounded edge")
            normal_dim=int(np.argmax(abs(local)))
            tangent=[i for i in range(3) if i!=normal_dim]
            for detail in inspector.meshes[d["style"],6]["details"]:
                quad=np.array(detail["quad"])
                if np.max(abs(quad[:,normal_dim]-local[normal_dim]))>.06:
                    continue
                low,high=quad[:,tangent].min(0),quad[:,tangent].max(0)
                pt=local[tangent]
                require(((pt<low-.001)|(pt>high+.001)).any(),"contact over recessed paint")
        require(measured<.004,"disconnected silhouettes")
    else:
        require(right>left and ((3<=measured<=8) or (9<=measured<=16)),"wrong spacing")
        for i,j in combinations(range(len(row["dice"])),2):
            if (i,j)==(0,1):
                continue
            d,e=row["dice"][i],row["dice"][j]
            require(math.dist(d["center"][:2],e["center"][:2])>d["radius"]+e["radius"],"collision")
            require(minkowski_gap(d["silhouette"],e["silhouette"])>18.99,"another nearer pair")
    return measured


def validate_distractors(row,d,inspector,mask):
    n=int(d["dice_type"][1:])
    require(d["text"]==visible_text(n,d["value"]),"wrong result")
    check_pose(inspector.specs[n],d["value"],np.array(d["rotation"]),4.e-6)
    world=geometry(d,inspector)
    expected=0.
    if row["challenge"]=="stacked" and d["mask_id"]==2:
        expected=geometry(row["dice"][0],inspector)[:,2].max()
        close(expected,row["prop"]["support_height"],"support height",3.e-6)
    close(world[:,2].min(),expected,"stack or table contact",3.e-6)
    matrix=np.asarray(row["camera_projection"])
    proj=world@matrix[:,:3].T+matrix[:,3]
    screen=(proj[:,:2]/proj[:,3:]*[1,-1]+1)*[row["width"]/2,row["height"]/2]
    check_silhouette(screen,np.asarray(d["silhouette"]))
    close(box(screen),d["full_die_xywh"],"unclipped box",.003)
    cropped=np.clip(screen,[0,0],[row["width"],row["height"]])
    close(box(cropped),d["die_xywh"],"visible box",.003)
    visible=np.count_nonzero(mask==d["mask_id"])
    require(visible==d["visible_pixels"],"paint mask count")
    require(d["unobstructed_pixels"]>0,"missing paint")
    ratio=visible/d["unobstructed_pixels"]
    close(ratio,d["visible_fraction"],"occlusion fraction",1.e-6)
    require((ratio==1 if d["readable"] else ratio<=.25),"occlusion condition")


def check(base,audit):
    inspector=Inspector(audit/"standard",False)
    result=dict(font=validate_fonts({"standard":inspector}))
    low,high,probes=0,0,[]
    for subset in ("tight","contact","challenge"):
        folder=base/subset
        meta=json.loads((folder/"settings.json").read_text(encoding="utf8"))
        refs,ids,by_count,cases={},set(),Counter(),Counter()
        marks=[]
        with (folder/"scenes.jsonl").open(encoding="utf8") as stream:
            for line in stream:
                row=json.loads(line)
                require(row["split"]==meta["split"] and row["source"]=="synthetic","origin")
                require(row["roll_id"] not in ids,"duplicate roll")
                ids.add(row["roll_id"])
                with Image.open(folder/row["file"]) as im:
                    rgb=np.asarray(im.convert("RGB"))
                with Image.open(folder/row["mask"]) as im:
                    mask=np.asarray(im)
                require(rgb.shape[:2]==mask.shape==(row["height"],row["width"]),"dimensions")
                n=len(row["dice"])
                require(n==row["expected_count"]==row["physical_count"],"inconsistent expected count")
                require(mask.max()<=n,"invalid mask ID")
                if not n:
                    require(row["file"]==row["empty_file"],"empty image")
                    refs[row["file"]]=row
                    continue
                expect_empty(row,refs[row["empty_file"]])
                by_count[n]+=1
                cases[row["arrangement"]]+=1
                if row["spacing"]:
                    measured=contact(row,inspector,meta)
                    if subset=="tight":
                        low+=int(measured<8.5)
                        high+=int(measured>8.5)
                if subset=="challenge":
                    require(row["reject_roll"] and not row["dice"][0]["readable"],"clear rejection reason")
                for code,d in enumerate(row["dice"],1):
                    require(d["mask_id"]==code,"mask sequence")
                    if subset=="challenge":
                        validate_distractors(row,d,inspector,mask)
                    else:
                        require(d["visible_fraction"]==1. and d["readable"],"unexpected occlusion")
                        inspector.rays=f"rays_{row['roll_id']}_{code}" in inspector.data
                        record=inspector.check_die(row,rgb,mask,d)
                        if inspector.rays:
                            probes.append(record["iou"])
                        marks.extend(m["guess"]==record["text"] for m in record["marks"])
        require(len(refs)==3 and len(ids)==meta["frames"],"reference or frame count")
        dev=meta["split"]=="dev"
        if subset=="tight":
            require(by_count=={n:12 if dev else 6 for n in (2,4,6)} and low==high,"tight plan")
        elif subset=="contact":
            require(by_count=={2:12},"contact plan")
        else:
            require(cases=={k:6 if dev else 3 for k in ("hand","clipped","touching","stacked")},"invalid plan")
        result[subset]=dict(counts=by_count,cases=cases,rgb_matches=sum(marks),marks=len(marks))
    if probes:
        require(min(probes)>=.97,"camera mask mismatch")
    result.update(near=low,far=high,ray_probes=len(probes),worst_iou=min(probes) if probes else None)
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split",type=Path)
    parser.add_argument("audit",type=Path)
    parser.add_argument("--report",type=Path)
    args=parser.parse_args()
    text=json.dumps(check(args.split,args.audit),indent=2)
    print(text)
    if args.report:
        with args.report.open("x",encoding="utf8") as stream:
            stream.write(text+"\n")
