"""Evaluate the actual Windows ZIPs from images. Keep truth outside the reader process.

Run with Python in dice-reader. Each study gets independent JSONs for each
version and a record of file hashes. Resume only when the archive,
source images, empty references and ground-truth rows are byte identical.
"""
import argparse
from collections import Counter,defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from evaluate_checkpoint import DATA,RENDER,ROOT,LAB
from build_preview_gallery import iou, dimensions


def require(condition,message):
    if not condition:
        raise ValueError(message)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def key(row):
    return Path(row["file"]).stem


def load(group):
    src=RENDER/DATA[group]
    manifest=src/"scenes.jsonl"
    rows=list(map(json.loads,manifest.read_text(encoding="utf8").splitlines()))
    require(len(set(map(key,rows)))==len(rows)>0,"Invalid tray IDs")
    for r in rows:
        require(r["source"]=="synthetic","Source must be a synthetic render")
        if group in ("blind","blindcam","clean","dozen"):
            require(r["split"]=="test","Expected untouched test split")
        require(0<=len(r["dice"])<=12,"Unsupported roll size")
        for name in (r["file"],r["empty_file"]):
            require((src/name).resolve().is_relative_to(src.resolve()),"Unexpected scene path")
    return src,rows


def match_boxes(truth,guesses):
    # No two true boxes should claim the same result. Match on location only.
    edges=sorted(((iou(a["die_xywh"],g["die_xywh"]),i,j)
                  for i,a in enumerate(truth) for j,g in enumerate(guesses)),reverse=True)
    pairs={}
    used=set()
    for score,i,j in edges:
        if score>=.5 and i not in pairs and j not in used:
            pairs[i]=j
            used.add(j)
    return pairs


def classify(row,output):
    n=len(row["dice"])
    guesses=output["dice"]
    require(output["schema"]==1 and output["mode"]=="mixed" and
            output["expected"]==max(n,1),"Wrong reader or count")
    for g in guesses:
        if g["accepted"]:
            t=g["dice_type"]
            require(t in ("d4","d6","d8","d10","d12","d20"),"Type not in scope")
            require(1<=g["value"]<=int(t[1:]) and
                    g["text"]==("0" if t=="d10" and g["value"]==10 else str(g["value"])),
                    "Illegal score or printed symbol")
        else:
            require(all(g[k] is None for k in ("dice_type","value","text")),"Unconfirmed score")
    if output["total"] is not None:
        require(len(guesses)==max(1,n) and all(d["accepted"] for d in guesses) and
                sum(d["value"] for d in guesses)==output["total"],"Inconsistent released total")
    if not n:
        return dict(state="false_total" if output["total"] is not None else "empty",
                    extra=len(guesses),items=[],sum_wrong=output["total"] is not None)
    pairs=match_boxes(row["dice"],guesses)
    items=[]
    for i,truth in enumerate(row["dice"]):
        guess=guesses[pairs[i]] if i in pairs else None
        if guess is None:
            state="miss"
        elif not guess["accepted"]:
            state="held"
        elif truth["dice_type"]!=guess["dice_type"]:
            state="type"
        elif truth["value"]!=guess["value"]:
            state="value"
        else:
            state="correct"
        items.append(dict(type=truth["dice_type"],value=truth["value"],style=truth["style"],state=state,
                          pred_type=guess["dice_type"] if guess else None,pred_value=guess["value"] if guess else None,
                          reason=guess["reason"] if guess else "No matching box"))
    extras=len(guesses)-len(pairs)
    expected=sum(a["value"] for a in row["dice"])
    total=output["total"]
    same=not extras and total==expected and all(item["state"]=="correct" for item in items)
    return dict(state="exact" if same else "held" if total is None else "wrong",
                extra=extras,items=items,sum_wrong=total is not None and total!=expected)


def run(group,folder,archive,verify=False):
    src,rows=load(group)
    target=folder/group
    target.mkdir(parents=True,exist_ok=True)
    info=folder/(group+".json")
    paths=sorted({r[k] for r in rows for k in ("file","empty_file")})
    description=dict(archive=digest(archive),manifest=digest(src/"scenes.jsonl"),
                     images={p:digest(src/p) for p in paths})
    if info.exists():
        require(json.loads(info.read_text())==description,"Different archive or inputs")
    else:
        require(not verify and not any(target.iterdir()),"Missing run record")
        info.write_text(json.dumps(description,indent=2))
    with TemporaryDirectory(dir=LAB,prefix="mixed dice ") as work:
        exe=Path(work).resolve()/"DiceReader"/"DiceReader.exe"
        if not verify:
            with ZipFile(archive) as z:
                for name in z.namelist():
                    require((Path(work)/name).resolve().is_relative_to(exe.parent),"Unexpected archive entry")
                z.extractall(work)
        for i,row in enumerate(rows):
            dest=(target/(key(row)+".json")).resolve()
            png=(src/row["file"]).resolve()
            empty=(src/row["empty_file"]).resolve()
            code=None
            if not dest.exists():
                require(not verify,f"Missing reading for {png.name}")
                cmd=[exe,"--read",empty,png,str(max(1,len(row["dice"]))),dest]
                p=subprocess.run(list(map(str,cmd)),cwd=work,timeout=90,capture_output=True)
                code=p.returncode
                require(code in (0,2),f"{png.name}: {code} {p.stderr[-280:]!r}")
            result=json.loads(dest.read_text(encoding="utf-8-sig"))
            require(dimensions(png)==[result["width"],result["height"]]==dimensions(empty),
                    f"Wrong resolution for {png.name}")
            require(code is None or code==(2 if result["total"] is None else 0),"Bad exit code")
            classify(row,result)
            if (i+1)%40==0:
                print(folder.name,group,i+1,"/",len(rows),flush=True)
    require(len(list(target.glob("*.json")))==len(rows),"Unexpected result files")
    summarize(group,folder,rows)


def subset(records):
    counted=Counter(r["state"] for r in records)
    return dict(n=len(records),exact=counted["exact"],wrong=counted["wrong"],held=counted["held"],
                bad_sum=sum(r["sum_wrong"] for r in records),extras=sum(r["extra"] for r in records))


def table(path,rows):
    with path.open("w",encoding="utf8",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def summarize(group,folder,rows):
    records=[]
    items=[]
    empty=Counter()
    for r in rows:
        raw=json.loads((folder/group/(key(r)+".json")).read_text(encoding="utf-8-sig"))
        result=classify(r,raw)
        dice=r["dice"]
        if not dice:
            empty[result["state"]]+=1
            empty["detections"]+=result["extra"]
            continue
        items.extend(dict(file=r["file"],slot=i+1,**item) for i,item in enumerate(result.pop("items")))
        types=set(d["dice_type"] for d in dice)
        records.append(dict(file=r["file"],rig=r["rig"],n=len(dice),mixed=len(types)>1,
                            six_types=len(types)==6,repeat=len(types)<len(dice),
                            true_total=sum(d["value"] for d in dice),total=raw["total"],**result))
    by_type=defaultdict(Counter)
    for d in items:
        by_type[d["type"]][d["state"]]+=1
    rollgroups={"all":records}
    for keyname in ("mixed","six_types","repeat"):
        rollgroups[keyname]=[r for r in records if r[keyname]]
    for field in ("n","rig"):
        for value in sorted(set(r[field] for r in records)):
            rollgroups[str(value)]=[r for r in records if r[field]==value]
    detail={k:subset(v) for k,v in rollgroups.items()}
    report=dict(rolls=detail,empty=empty,types=by_type)
    table(folder/(group+"-rolls.csv"),records)
    table(folder/(group+"-dice.csv"),items)
    (folder/(group+"-report.json")).write_text(json.dumps(report,indent=2))
    print(folder.name,group,detail["all"],"mixed",detail["mixed"],"empty",dict(empty),flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    p.add_argument("archive",type=Path)
    p.add_argument("groups",nargs="+",choices=list(DATA))
    p.add_argument("--verify",action="store_true")
    args=p.parse_args()
    require(Path.cwd()==ROOT,"Run from dice-reader")
    for group in args.groups:
        run(group,args.folder,args.archive,args.verify)


if __name__=="__main__":
    main()
