"""Descriptive development comparison of d6 framing, light, texture and sharpness.

No reader is used. Resample the die to a common scale, then compare coarse
measurements. The legacy real crop selection is small and biased. These numbers
are not a probability of matching a webcam and say nothing about other shapes.
"""
import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT=Path(__file__).resolve().parents[2]


def real():
    with (ROOT/"dice-reader"/"checks"/"d6_boxes.csv").open(encoding="utf8",newline="") as f:
        for r in csv.DictReader(f):
            if "clipped" in r["flags"]:
                continue
            die=[int(r[k]) for k in ("x","y","w","h")]
            mark=[int(r["m"+k]) for k in ("x","y","w","h")]
            yield ROOT/"dice-image-set"/"real-images"/"d6"/r["file"],die,mark,r["reviewed_appearance"]


def synthetic(folder):
    with (folder/"labels.jsonl").open(encoding="utf8") as f:
        for line in f:
            r=json.loads(line)
            if r["split"]=="test":
                raise ValueError("Reserve test images for evaluation")
            if r["dice_type"]=="d6":
                yield folder/r["file"],r["die_xywh"],r["mark_xywh"],r["style"]


def metrics(path,die,mark):
    x,y,w,h=die
    a,b,c,d=mark
    scale=144/max(w,h)
    with Image.open(path) as source:
        width,height=source.size
        rgb=np.asarray(source.convert("RGB").resize((round(width*scale),round(height*scale)),
                      Image.Resampling.LANCZOS),dtype=np.float32)
    y8=rgb@np.array([.2126,.7152,.0722],np.float32)
    # Tray brightness only outside the axis-aligned box. Exclude the immediate
    # border to avoid counting light from interpolation at a die edge.
    rows,columns=np.ogrid[:len(y8),:y8.shape[1]]
    outside=(columns<x*scale-3)|(columns>(x+w)*scale+3)|(rows<y*scale-3)|(rows>(y+h)*scale+3)
    floor=y8[outside]
    floor_dx=np.diff(y8,axis=1)[outside[:,1:] & outside[:,:-1]]
    def region(image,u,v,r,s):
        return image[round(v*scale):round((v+s)*scale), round(u*scale):round((u+r)*scale)]
    box=region(rgb,x,y,w,h)
    # The scoring ink box is known in both sources. Include a narrow unpainted
    # margin, then divide edge strength by local contrast for scale invariance.
    pad=.07*max(c,d)
    l,t=max(0,a-pad),max(0,b-pad)
    sample=region(y8,l,t,c+2*pad,d+2*pad)
    gradients=np.hypot(*np.gradient(sample))
    span=np.ptp(np.percentile(sample,[5,95]))
    return dict(body_fraction=max(w,h)/min(width,height),mark_fraction=max(c,d)/max(w,h),
                body_aspect=min(w,h)/max(w,h),mark_offset=(b+d*.5-y-h*.5)/h,
                background_median=float(np.median(floor)),
                background_detail=float(np.percentile(abs(floor_dx),90)),
                highlight_fraction=float(np.mean(np.max(box,axis=2)>=250.)),
                score_contrast=float(span),relative_edge=float(np.percentile(gradients,96)/max(10,span)))


def report(rows,by_style):
    groups=defaultdict(list)
    for path,die,mark,style in rows:
        row=metrics(path,die,mark)
        groups["all"].append(row)
        if by_style:
            groups[style].append(row)
    for name,samples in groups.items():
        values={k:np.percentile([s[k] for s in samples],[10,50,90]).round(4).tolist() for k in samples[0]}
        yield name,dict(samples=len(samples),**values)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batches",nargs="+",type=Path)
    parser.add_argument("--by-style",action="store_true")
    parser.add_argument("--report",type=Path)
    args=parser.parse_args()
    result={"development":dict(report(real(),args.by_style))}
    for folder in args.batches:
        result[folder.name]=dict(report(synthetic(folder),args.by_style))
    for key,record in result.items():
        print(key,record["all"]["samples"])
        for name,value in record["all"].items():
            if isinstance(value,list):
                print(f"  {name:22s}  {value}")
    if args.report:
        with args.report.open("x",encoding="utf8") as f:
            json.dump(result,f,indent=2)
            f.write("\n")
