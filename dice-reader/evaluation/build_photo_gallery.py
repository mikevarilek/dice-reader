"""Local-only triage of matched held-group d6 labels, synthetic and adapted results."""
from collections import Counter
import csv
import json
from math import isfinite
from pathlib import Path
import re

from build_preview_gallery import dimensions, RENDER
from replay_first_preview import ROOT
from replay_releases import require

SOURCE = ROOT.parent / "dice-image-set/real-images/d6"
INPUTS = [
    "checkpoints/poly/adapt3/release/combined-crops.csv",
    "evaluations/studio/control-release-crops.csv",
    "checkpoints/studio/adapt/release/combined-crops.csv"
]


def index(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        data = list(csv.DictReader(f))
    items = {r["file"]:r for r in data}
    require(len(items)==len(data)==240, f"Expected all 240 photos exactly once in {path}")
    return items


def prediction(actual, row, mark):
    check = ["value","x","y","w","h"]
    require(all(actual[k]==row[k] for k in check) and row["rig"]=="real" and
            row["style"]==actual["reviewed_appearance"] and row["sides"]=="6" and
            row["found"]=="True" and float(row["iou"])==1, "Different label, style or body box")
    require(row["accepted"] in ("True","False"), "Missing decision")
    accepted = row["accepted"]=="True"
    right = row["type"]=="6" and row["guess"]==actual["value"]
    # Recover the scoring location from the same normalized error that was logged.
    px = float(row["px"])
    center = [mark[i]+mark[i+2]/2+float(row[k])*px for i,k in enumerate(("dx","dy"))]
    require(all(isfinite(c) for c in center) and px>0, "Invalid coordinates")
    return dict(state=("correct" if right else "wrong") if accepted else "held",
                text=("d"+row["type"]+" · "+row["guess"]) if accepted else "Withheld",
                note=row["reason"], center=[round(c,1) for c in center])


def records():
    photos = index(ROOT/"checks/d6_boxes.csv")
    inputs = [index(ROOT/"out"/f) for f in INPUTS]
    require(all(rows.keys()==photos.keys() for rows in inputs), "Different files")
    rows = []
    for name,actual in sorted(photos.items()):
        require(re.fullmatch(r"[\w.-]+\.png",name), "Unexpected image name")
        w,h = dimensions(SOURCE/name)
        box = [int(actual[k]) for k in ("x","y","w","h")]
        mark = [int(actual[k]) for k in ("mx","my","mw","mh")]
        for x,y,bw,bh in (box,mark):
            require(bw>0 and bh>0 and 0<=x<=w-bw and 0<=y<=h-bh,"Bad annotation")
        rows.append(dict(name=name,width=w,height=h,group=actual["reviewed_appearance"],
                         value=int(actual["value"]),box=box,mark=mark,
                         results=[prediction(actual,table[name],mark) for table in inputs]))
    return rows


def main():
    rows = records()
    for group in ["all"]+sorted({r["group"] for r in rows}):
        subset = [r["results"] for r in rows if group=="all" or r["group"]==group]
        totals = [Counter(r[i]["state"] for r in subset) for i in range(3)]
        print(group, len(subset), *[dict(h) for h in totals])
    for earlier in (0,1):
        print(earlier,"to adapted",Counter((r["results"][earlier]["state"],r["results"][2]["state"]) for r in rows))
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf8")
    placeholder = "/*DATA*/[]"
    require(template.count(placeholder)==1, "Missing placeholder")
    data = json.dumps(rows,allow_nan=False,separators=(",",":")).replace("<",r"\u003c")
    (RENDER/"studio-photos.html").write_text(template.replace(placeholder,data),encoding="utf8")


if __name__=="__main__":
    main()
