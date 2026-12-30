"""Publish an auditable per-face inventory from the two ZIP replays.

Use only the diverse and diffuse originals for the main count. The simulated
camera is a paired perturbation and gets its own column.
"""
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
from urllib.parse import urlencode

from evaluate_checkpoint import RENDER, LAB
from replay_releases import require

SIDES=(4,6,8,10,12,20)
ALL=[(f"d{s}",v) for s in SIDES for v in range(1,s+1)]


def read(folder,study,part):
    with (folder/(study+"-"+part+".csv")).open(encoding="utf8",newline="") as f:
        return list(csv.DictReader(f))


def index(root,study):
    previous=root/"before"
    current=root/"after"
    def metadata(path):
        return json.loads((path/(study+".json")).read_text())
    a,b=metadata(previous),metadata(current)
    require(a.pop("archive")!=b.pop("archive") and a==b,"Mismatched study images")
    rolls={}
    paired=Counter()
    for version in (previous,current):
        items=read(version,study,"rolls")
        rolls[version]={r["file"]:r for r in items}
        require(len(items)==len(rolls[version]),"Duplicate roll")
    old,new=rolls[previous],rolls[current]
    require(old.keys()==new.keys(),"Mismatched roll inventory")
    for path in old:
        paired[old[path]["state"],new[path]["state"]]+=1
    dice=read(current,study,"dice")
    counts=Counter(r["file"] for r in dice)
    require(counts=={k:int(r["n"]) for k,r in new.items()},"Missing or extra dice")
    groups=defaultdict(list)
    for d in dice:
        key=(d["type"],int(d["value"]))
        roll=new[d["file"]]
        require(key in ALL and (roll["state"]!="exact" or d["state"]=="correct"),"Inconsistent result")
        groups[key].append((study,d,roll))
    require(set(groups)==set(ALL),"Incomplete value coverage")
    return groups,paired


def link(record):
    group,d,r=record
    path=Path(d["file"]).name
    query=urlencode(dict(batch=group,file=path,die=d["slot"],view="after"))
    return f"[{d['style']}, {r['n']} dice](studio-results.html#{query})"


def counted(records):
    states=Counter(d["state"] for _,d,_ in records)
    return f"{states['correct']}/{len(records)}"


def build(root):
    data={}
    lines=["# Every printed result in the Studio comparison","",
           "Each sample links to the die inside its original image. Choose **Before** or **After** in the gallery to compare builds. "
           "Counts include every original roll, including ones where a different die prevented a total. A single die succeeds when the reader accepts the right type and value at the right location.","",
           "The originals combine the diverse and diffuse renders. The simulated camera changes only the diverse images and appears separately. These are synthetic results. A d10 showing 0 contributes 10.","",
           "## Changes on the same images","",
           "| Study | Both exact | Gained exact | Lost exact | Neither exact |",
           "|---|---:|---:|---:|---:|"]
    for study,title in (("blind","Diverse"),("clean","Diffuse"),("blindcam","Camera simulation")):
        data[study],pairs=index(root,study)
        both=pairs["exact","exact"]
        gains=sum(n for (_,a),n in pairs.items() if a=="exact")-both
        lost=sum(n for (b,_),n in pairs.items() if b=="exact")-both
        lines.append(f"| {title} | {both} | {gains} | {lost} | {sum(pairs.values())-both-gains-lost} |")
    proof=0
    mixed=0
    for side in SIDES:
        t=f"d{side}"
        lines+=["",f"## {t}","",
                "| Score | Originals correct | Wrong die reads | Withheld or missed | Camera correct | Example on an exact roll |",
                "|---:|---:|---:|---:|---:|---|"]
        for value in range(1,side+1):
            key=(t,value)
            group=data["blind"][key]+data["clean"][key]
            wrong=sum(d["state"] in ("type","value") for _,d,_ in group)
            skipped=sum(d["state"] in ("miss","held") for _,d,_ in group)
            exact=[r for r in group if r[2]["state"]=="exact"]
            proof+=bool(exact)
            mixed+=any(r["mixed"]=="True" for _,_,r in exact)
            # Prefer genuine mixed rolls for the linked illustrations.
            best=max(exact,key=lambda r:(r[2]["mixed"]=="True",r[2]["six_types"]=="True",int(r[2]["n"]))) if exact else None
            example=link(best) if best else "No exact roll"
            lines.append(f"| {value} | {counted(group)} | {wrong} | {skipped} | {counted(data['blindcam'][key])} | {example} |")
    lines.insert(2,f"**{proof} of 60 outcomes** appeared in at least one completely correct original roll. "
                   f"**{mixed} of 60** appeared in a completely correct roll with two or more types.\n")
    (RENDER/"studio-values.md").write_text("\n".join(lines)+"\n",encoding="utf8")
    print(lines[2])


if __name__=="__main__":
    build(LAB/"deployed")
