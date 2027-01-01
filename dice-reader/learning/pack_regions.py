"""Prepare manually labeled photo regions or crops from full training trays.

Crops always contain the entire die box, with enough context for rotating it.
The same crop is used by all three networks. Keep source and roll IDs distinct.
"""
from pathlib import Path
import argparse
import csv
import json

from PIL import Image
import numpy as np

from poly_data import targets
from capture_policy import validate_sources


def d6_rows(folder):
    base=Path(__file__).resolve().parents[1]
    with (base/"checks/d6_boxes.csv").open(encoding="utf-8-sig",newline="") as csvfile:
        for row in csv.DictReader(csvfile):
            die=dict(dice_type="d6",style=row["reviewed_appearance"],value=int(row["value"]),
                     die_xywh=[int(row[k]) for k in ("x","y","w","h")],
                     mark_xywh=[int(row[k]) for k in ("mx","my","mw","mh")])
            yield dict(source="real",rig="photo",split="development",dice=[die],
                       roll_id=row["file"],file=folder/row["file"])


def trays(folder):
    settings=json.loads((folder/"settings.json").read_text(encoding="utf8"))
    style=settings.get("photo_style",{})
    if settings.get("surface_profile"):
        raise ValueError("Use the full-scene detector workflow for background matches")
    if style:
        from trial_inputs import batch_receipt
        batch_receipt.verify(folder)
    validate_sources(style)
    with (folder/"scenes.jsonl").open(encoding="utf8") as stream:
        for line in stream:
            row=json.loads(line)
            if row["source"]!="synthetic" or row["split"]!="train":
                raise ValueError("Only training renders are eligible")
            if "capture_sources" in style:
                row["capture_sources"]=style["capture_sources"]
            row["file"]=folder/row["file"]
            yield row


def negatives(folder,boxes):
    with (folder/"scenes.jsonl").open(encoding="utf8") as f:
        scenes={d["file"]:d for d in map(json.loads,f)}
    with boxes.open(encoding="utf-8-sig",newline="") as f:
        for row in csv.DictReader(f):
            scene=scenes[row["file"]]
            if not scene["reject_roll"] or scene["split"]!="train" or scene["source"]!="synthetic":
                raise ValueError("Requires training-only negative examples")
            yield dict(file=folder/scene["file"],rig=scene["rig"],roll_id=scene["roll_id"],
                       dice=[dict(style=scene["challenge"],die_xywh=[int(row[k]) for k in ("x","y","w","h")])])


def transform(image,die):
    if "dice_type" in die:
        t,v,cx,cy,span,mx,my,size=targets(die)
    else:
        x,y,w,h=die["die_xywh"]
        cx,cy=x+w/2,y+h/2
        t,v,span,mx,my,size=0,21,max(w,h),cx,cy,0
    side=round(1.75*span)
    left,top=round(cx-side/2),round(cy-side/2)
    # Use edge pixels when padding clipped photographs, just as for Frame.
    im=np.asarray(image)
    x=np.arange(left,left+side).clip(0,im.shape[1]-1)
    y=np.arange(top,top+side).clip(0,im.shape[0]-1)
    patch=Image.fromarray(im[y[:,None],x]).resize((320,320),Image.Resampling.LANCZOS)
    a=320/side
    return np.asarray(patch),(t,v,(cx-left)*a,(cy-top)*a,span*a,(mx-left)*a,(my-top)*a,size*a)


def store(out,rows,source,*,webcam=False):
    rows=list(rows)
    count=sum(len(r["dice"]) for r in rows)
    if not count:
        raise ValueError("No labeled regions")
    out.mkdir(exist_ok=True,parents=True)
    if (out/"index.json").exists():
        raise FileExistsError("Use a fresh output folder")
    pictures=np.lib.format.open_memmap(out/"rgb.npy","w+",np.uint8,(count,320,320,3))
    marks=[]
    index=dict(source=source,split={"synthetic":"train","real":"development","negative":"negative"}[source],
               rolls=[],styles=[],rigs=[])
    views={}
    if webcam:
        from webcam_profiles import MIX, SEED, SIZES, simulate
        index["webcam"]=dict(mix=MIX,seed=SEED,frames={})
        for profile in SIZES:
            views[profile]=np.lib.format.open_memmap(out/f"rgb-{profile}.npy","w+",np.uint8,pictures.shape)
    if any("sets" in row for row in rows):
        index["roll_sets"]={row["roll_id"]:row["sets"] for row in rows}
    if any("raw_source" in row for row in rows):
        index["raw_sources"]=[row["raw_source"] for row in rows]
    sources={s["job"]:s for r in rows for s in r.get("capture_sources",[])}
    if sources:
        index["capture_sources"]=list(sources.values())
    for row in rows:
        with Image.open(row["file"]) as im:
            image=im.convert("RGB")
        if webcam:
            roll=row["roll_id"]
            info=dict(sensor=row["sensor"],frame_id=row["frame_id"])
            for profile,array in views.items():
                simulated,info[profile]=simulate(image,row["sensor"],roll,profile)
                for i,die in enumerate(row["dice"],start=len(marks)):
                    array[i],_=transform(simulated,die)
                del simulated
            index["webcam"]["frames"][roll]=info
        for die in row["dice"]:
            patch,target=transform(image,die)
            pictures[len(marks)]=patch
            marks.append(target)
            index["rolls"].append(row["roll_id"])
            index["styles"].append(die["style"])
            index["rigs"].append(row["rig"])
    for array in views.values():
        array.flush()
    pictures.flush()
    np.save(out/"targets.npy",np.asarray(marks,"f"))
    (out/"index.json").write_text(json.dumps(index),encoding="utf8")
    print(out,len(marks),"regions from",len(set(index["rolls"])),"source images")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("out",type=Path)
    parser.add_argument("--d6",type=Path)
    parser.add_argument("--trays",type=Path,nargs="+")
    parser.add_argument("--negatives",type=Path,nargs=2,metavar=("FOLDER","BOXES"))
    args=parser.parse_args()
    if sum(bool(arg) for arg in (args.trays,args.d6,args.negatives))!=1:
        parser.error("Use one of --d6, --trays or --negatives")
    if args.negatives:
        store(args.out,negatives(*args.negatives),"negative")
    elif args.d6:
        store(args.out,d6_rows(args.d6),"real")
    else:
        store(args.out,(row for folder in args.trays for row in trays(folder)),"synthetic")
