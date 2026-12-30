"""Build the local comparison gallery. Read package JSONs and held-group CSVs. No network."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

from replay_first_preview import ROOT, SOURCES, read_csv

RENDER=ROOT.parent/"render-review"


def iou(a,b):
    x,y,w,h=a
    i,j,u,v=b
    shared=max(0,min(x+w,i+u)-max(x,i))*max(0,min(y+h,j+v)-max(y,j))
    return shared/(w*h+u*v-shared)


def status(result,d):
    if result is None:
        return "miss"
    if not result["accepted"]:
        return "review"
    return "ok" if d and (d["dice_type"],d["value"])==(result["dice_type"],result["value"]) else "wrong"


def dimensions(path):
    with path.open("rb") as f:
        header=f.read(24)
    if header[:8]!=b"\x89PNG\r\n\x1a\n":
        raise ValueError(path)
    return [int.from_bytes(header[j:j+4],"big") for j in (16,20)]


def check_path(path):
    # All inputs are produced by the local render scripts or the reviewed inventory.
    if not re.fullmatch(r"[\w./-]+",path) or ".." in path:
        raise ValueError(path)
    return path


def tray_examples(name,output):
    directory="poly-"+SOURCES[name]
    src=RENDER/directory
    refs=read_csv(ROOT/"out/evaluations/poly"/f"release-{name}-rolls.csv")
    verified=0
    for line in (src/"scenes.jsonl").read_text(encoding="utf8").splitlines():
        scene=json.loads(line)
        key=check_path(scene["file"])
        package_path=(output/name/Path(key).name).with_suffix(".json")
        result=json.loads(package_path.read_text(encoding="utf8"))
        if not scene["dice"]:
            if result["total"] is not None:
                raise ValueError(f"Spurious total {name}/{key}")
            continue
        actual=scene["dice"]
        found=result["dice"]
        size=dimensions(src/key)
        if size!=[result["width"],result["height"]]:
            raise ValueError("image dimensions changed")
        remaining=set(range(len(found)))
        lines=[]
        for die in actual:
            best=max(remaining,key=lambda i:iou(found[i]["die_xywh"],die["die_xywh"]),default=None)
            guess=None
            if best is not None and iou(found[best]["die_xywh"],die["die_xywh"])>=.5:
                remaining.remove(best)
                guess=found[best]
            lines.append(dict(actual={k:die[k] for k in ("dice_type","value","die_xywh","mark_xywh","style")},
                              result=guess,kind=status(guess,die)))
        for i in remaining:
            lines.append(dict(actual=None,result=found[i],kind=status(found[i],None)))
        lines.sort(key=lambda r:(r["actual"] or r["result"])["die_xywh"][0])
        t=sum(d["value"] for d in actual)
        same=all(d["kind"]=="ok" for d in lines) and result["total"]==t
        if same!=(refs[key]["exact"]=="True") or len(found)!=int(refs[key]["found"]):
            raise ValueError(f"Layout differs from reference {name}/{key}")
        verified+=1
        yield dict(image=directory+"/"+key,empty=directory+"/"+check_path(scene["empty_file"]),
                   label=Path(key).stem.replace("_"," "),shape=size,items=lines,score=t,pred=result["total"],
                   state="ok" if same else "review" if result["total"] is None else "wrong",
                   note=result["status"] if not same else "")
    print(name,verified,"fully compared layouts")


def photographs():
    labels=read_csv(ROOT/"checks/d6_boxes.csv")
    values=read_csv(ROOT/"out/checkpoints/poly/adapt3/release/combined-crops.csv")
    if set(labels)!=set(values) or len(labels)!=240:
        raise ValueError("Use all 240 group-excluded predictions")
    for key,d in values.items():
        a=labels[check_path(key)]
        path="dice-image-set/real-images/d6/"+key
        if d["style"]!=a["reviewed_appearance"] or d["value"]!=a["value"]:
            raise ValueError("Annotation changed")
        box=[int(a[k]) for k in ("x","y","w","h")]
        mark=[int(a[k]) for k in ("mx","my","mw","mh")]
        loc=[round(mark[0]+mark[2]/2+float(d["dx"])*float(d["px"])),
             round(mark[1]+mark[3]/2+float(d["dy"])*float(d["px"]))]
        actual=dict(dice_type="d6",value=int(d["value"]),style=d["style"],die_xywh=box,mark_xywh=mark)
        yes=d["accepted"]=="True"
        guess=dict(dice_type="d"+d["type"] if yes else None,value=int(d["guess"]) if yes else None,
                   accepted=yes,reason=d["reason"],die_xywh=box,mark_center=loc)
        state=status(guess,actual)
        yield dict(image="../"+path,label=d["style"]+" group",shape=dimensions(ROOT.parent/path),
                   items=[dict(actual=actual,result=guess,kind=state)],score=actual["value"],pred=guess["value"],
                   state=state,note=guess["reason"])


def face_table(trays):
    """An example must be part of a fully correct roll, never a partial sum."""
    lines=[
        "# Every result on the main synthetic test",
        "",
        "Each row uses the actual type and score. The example link selects the first instance "
        "in a completely correct roll from the extracted executable. Other dice on the same tray "
        "may share its image. Counts include every instance, including those in withheld rolls. "
        "The final two columns group held and missed dice together and count dice on exact rolls. "
        "A d10 score of 10 is printed as 0. These data are rendered. Physical accuracy is unknown.",
        "",
        "| Score and example | Instances | Accepted right | Accepted wrong | Withheld or missed | On exact rolls |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    covered=0
    for sides in (4,6,8,10,12,20):
        for face in range(1,sides+1):
            matches=[(scene,i,d["kind"]) for scene in trays for i,d in enumerate(scene["items"],1)
                     if d["actual"] and d["actual"]["dice_type"]==f"d{sides}" and d["actual"]["value"]==face]
            kinds=Counter(k for _,_,k in matches)
            examples=[(scene,i) for scene,i,_ in matches if scene["state"]=="ok"]
            label=f"d{sides} showing {face}"
            if examples:
                covered+=1
                scene,i=examples[0]
                key=Path(scene["image"]).name
                label=f"[{label}](reader-results.html#batch=test&file={key}&die={i})"
            lines.append(f"| {label} | {len(matches)} | {kinds['ok']} | {kinds['wrong']} | "
                         f"{kinds['review']+kinds['miss']} | {len(examples)} |")
    lines.insert(2,f"**{covered} of 60 outcomes** appeared on at least one exact roll.\n")
    (RENDER/"reader-values.md").write_text("\n".join(lines)+"\n",encoding="utf8")
    print(covered,"outcomes on exact rolls")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path,help="Output directory of replay_first_preview.py")
    args=p.parse_args()
    data={k:list(tray_examples(k,args.output)) for k in SOURCES if k!="challenge"}
    data["photos"]=list(photographs())
    face_table(data["test"])
    for k,rows in data.items():
        print(k,dict(Counter(d["state"] for d in rows)))
    page=Path(__file__).with_name("preview_gallery.html").read_text(encoding="utf-8")
    payload=json.dumps(data,separators=(",",":")).replace("<",r"\u003c")
    (RENDER/"reader-results.html").write_text(page.replace("/*DATA*/{}",payload),encoding="utf-8")


if __name__=="__main__":
    main()
