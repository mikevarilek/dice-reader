"""Assemble and audit the Studio split from the original Blender outputs."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from itertools import chain
import numpy as np

from pack_regions import trays, store
from poly_data import pack, SIDES, targets
from augment_camera import training, trays as replay

ROOT=Path(__file__).resolve().parents[1]
RENDER=ROOT.parent/"render-review"
LAB=ROOT/"out/cache/studio"
BATCH={"a":"train-a","b":"train-b","c":"train-c","stone":"train-stone","tip":"train-tip","print":"train-print","dev":"dev","lab":"lab","blind":"blind","clean":"clean","dozen":"dozen"}
SPLIT={"a":"train","b":"train","c":"train","stone":"train","tip":"train","print":"train","dev":"dev","lab":"demo","blind":"test","clean":"test","dozen":"test"}
ALL={(f"d{s}",v) for s in SIDES for v in range(1,s+1)}


def require(ok,message):
    if not ok:
        raise ValueError(message)


def source(group):
    return (RENDER/"datasets" if SPLIT[group]=="train" else RENDER)/("studio-"+BATCH[group])


def rows(path):
    with path.open(encoding="utf8") as lines:
        for line in lines:
            yield json.loads(line)


def check(group):
    base=source(group)
    data=json.loads((base/"settings.json").read_text(encoding="utf8"))
    require(data["studio"] and data["group"]==group and data["split"]==SPLIT[group],
            f"Unexpected group or split in {base}")
    return data


def prepare(group):
    check(group)
    if group not in ("a","b","c","stone","dev","tip","print"):
        raise ValueError("No training or selection inputs may come from release tests or Roll Lab.")
    pack(source(group),LAB/group,SPLIT[group])
    if group in ("tip","print"):
        return
    if group=="dev":
        replay(source(group),RENDER/"studio-dev-camera",104773,.63,"dev")
        return
    t=LAB/(group+"-trays")
    store(t,trays(source(group)),"synthetic")
    training([LAB/group,t],LAB/(group+"-sensor"),{"a":134581,"b":456391,"c":813407,"stone":359313}[group])


def validate_packed(group,records):
    selected={group:[(r,d) for r,d in records if r["arrangement"]=="crop"]}
    if group not in ("dev","tip","print"):
        selected[group+"-trays"]=[(r,d) for r,d in records if r["arrangement"]!="crop"]
    ids=[]
    for key,items in selected.items():
        folder=LAB/key
        index=json.loads((folder/"index.json").read_text())
        require(index["split"]==SPLIT[group] and index["rolls"]==[r["roll_id"] for r,_ in items],
                f"{key} packed IDs differ")
        ids.extend(index["rolls"])
        y=np.load(folder/"targets.npy",allow_pickle=False)
        actual=np.array([targets(d) for _,d in items])
        columns=8 if key==group else 2
        require(np.allclose(y[:,:columns],actual[:,:columns]),f"Packed targets differ in {key}")
    if group not in ("dev","tip","print"):
        sensor=json.loads((LAB/(group+"-sensor")/"index.json").read_text())
        require(sensor["split"]=="train" and sensor["rolls"]==ids,"Sensor source order changed")


def audit(groups,packed,legacy):
    lookup={}
    summary={}
    def remember(kind,key,label,split):
        old=lookup.setdefault((kind,key),(label,split))
        require(old[1]==split,f"{kind} duplicated in {label} and {old[0]}: {key}")

    if legacy:
        for role in ("train","dev"):
            folder=(RENDER/"datasets" if role=="train" else RENDER)/("studio-guard-"+role)
            kept={"guard-neg":[],"guard-pos":[]}
            for r in rows(folder/"scenes.jsonl"):
                require(r["split"]==role and r["source"]=="synthetic","Guard source changed")
                if r["challenge"]=="empty":
                    continue
                remember("ID",r["roll_id"],"guard-"+role,role)
                remember("pair",r["pair_id"],"guard-"+role,role)
                remember("PNG",sha256((folder/r["file"]).read_bytes()).hexdigest(),"guard-"+role,role)
                key="guard-neg" if r["reject_roll"] else "guard-pos"
                require(len(r["dice"])==int(key=="guard-pos"),"Invalid matched control")
                kept[key].append(r["roll_id"])
            if packed and role=="train":
                for key,ids in kept.items():
                    index=json.loads((LAB/key/"index.json").read_text())
                    require(index["rolls"]==ids,"Guard examples differ from training inventory")
            print("Guard",role,len(kept["guard-pos"]),"controls",len(kept["guard-neg"]),"negatives")
        for name in ("train","variants","variants2","cal","negatives/train"):
            folder=RENDER/"datasets"/("poly-"+name)
            for suffix in ("labels","scenes"):
                manifest=folder/(suffix+".jsonl")
                if not manifest.exists():
                    continue
                for r in rows(manifest):
                    if r.get("dice")==[] and not r.get("challenge"):
                        continue
                    require(r["split"]=="train" and r["source"]=="synthetic","Legacy source changed")
                    remember("ID",r["roll_id"],name,"train")
                    remember("PNG",sha256((folder/r["file"]).read_bytes()).hexdigest(),name,"train")
    for group in groups:
        base=source(group)
        cfg=check(group)
        split=SPLIT[group]
        annotations=[]
        seen=set()
        empty=set()
        refs=set()
        styles={}
        outcomes=set()
        layouts=Counter()
        rolls=Counter()
        arr=Counter()
        mixed=0
        images=sha256()
        for r in chain(rows(base/"labels.jsonl"),rows(base/"scenes.jsonl")):
            key=r["roll_id"]
            require(r["source"]=="synthetic" and r["split"]==split and r["group"]==group,key)
            require(key not in seen,"Duplicate roll "+key)
            seen.add(key)
            remember("ID",key,group,split)
            remember("pair",r["pair_id"],group,split)
            file=base/r["file"]
            require(file.resolve().is_relative_to(base.resolve()),"Unexpected render path")
            digest=sha256(file.read_bytes()).hexdigest()
            images.update(f"{r['file']} {digest}\n".encode())
            if "dice" in r:
                if not r["dice"]:
                    empty.add(r["file"])
                    continue
                dice=r["dice"]
                n=len(dice)
                require(1<=n<=12 and n==r["expected_count"],key)
                refs.add(r["empty_file"])
                rolls[n]+=1
                arr[r["arrangement"]]+=1
                mixed+=len(set(d["dice_type"] for d in dice))>=2
            else:
                dice=[r]
            remember("PNG",digest,group,split)
            for d in dice:
                item=(d["dice_type"],d["value"])
                require(item in ALL,key)
                require(str(d["text"])==str(0 if item==("d10",10) else item[1]),key)
                require(d["convention"]==("apex" if item[0]=="d4" else "top"),key)
                require(d["style"] in cfg["styles"],key)
                if "dice" not in r:
                    styles.setdefault(d["style"],set()).add(item)
                else:
                    outcomes.add(item)
                layouts[d["layout"]]+=1
                annotations.append((r,d))
        require(refs<=empty,"Missing empty reference")
        if styles:
            expected={item for item in ALL if item[0]=="d4"} if group=="tip" else ALL
            require(set(styles)==set(cfg["styles"]) and all(v==expected for v in styles.values()),
                    f"Missing crop outcomes in {group}")
        if packed and group in ("a","b","c","stone","dev","tip","print"):
            validate_packed(group,annotations)
        fonts=sorted({v["font"].casefold() for v in cfg["styles"].values()})
        summary[group]=dict(split=split,images=len(seen),dice=len(annotations),empty=len(empty),
            rolls=dict(sorted(rolls.items())),mixed=mixed,layouts=dict(layouts),arrangements=dict(arr),
            tray_outcomes=len(outcomes),seed=cfg["seed"],fonts=fonts,styles=sorted(cfg["styles"]),
            image_manifest=images.hexdigest())
        print(group,split,len(seen),"images",len(annotations),"dice",sum(rolls.values()),"rolls",mixed,"mixed",flush=True)
    for group in groups:
        for k in ("styles","fonts"):
            prior={x for g in groups if SPLIT[g]=="train" for x in summary[g][k]}
            summary[group][k+"_in_studio_train"]=sorted(prior.intersection(summary[group][k]))
    return summary


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=["pack","audit","camera"])
    p.add_argument("groups",nargs="+",choices=list(BATCH))
    p.add_argument("--packed",action="store_true")
    p.add_argument("--legacy",action="store_true")
    p.add_argument("--report",type=Path)
    args=p.parse_args()
    if args.action=="pack":
        for g in args.groups:
            prepare(g)
    elif args.action=="camera":
        if args.groups!=["blind"]:
            p.error("Release camera replay requires the blind set")
        check("blind")
        replay(source("blind"),RENDER/"studio-blind-camera",339251,.63,"test")
    else:
        stats=audit(args.groups,args.packed,args.legacy)
        if args.report:
            args.report.parent.mkdir(parents=True,exist_ok=True)
            args.report.write_text(json.dumps(stats,indent=2),encoding="utf8")
