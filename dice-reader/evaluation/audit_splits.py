"""Check identities, exact image duplicates, packed indices and d6 exclusion groups.

Run in dice-reader with NumPy and Pillow. This checks the saved release inputs.
The readings on the same 240 development photographs are still exploratory.
"""
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
PACK=ROOT/"out/cache/poly"
sys.path.insert(0,str(ROOT/"learning"))
from poly_data import Dice

SETS={
    "train":("train","variants","variants2","cal","negatives/train"),
    "dev":("dev","cal-dev","examples","challenge/dev"),
    "test":("test","analogue","neighbors-standard","neighbors-reflected","neighbors-scrambled","challenge/test"),
}


def require(ok,message):
    if not ok:
        raise ValueError(message)


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def packed(name):
    return json.loads((PACK/name/"index.json").read_text(encoding="utf8"))


def inventory():
    # Equal IDs across paired layouts are valid within the test split.
    # Empty shots are compared separately because some rigs reuse the background.
    roles={}
    seen_files={}
    by_batch={}
    empty=Counter()
    overlaps=Counter()
    split_counts=Counter()
    for split,batches in SETS.items():
        for batch in batches:
            base=ROOT.parent/"render-review"/("datasets" if split=="train" else "")/("poly-"+batch)
            ids=set()
            regions=[]
            singles=[]
            negatives=set()
            for filename in ("labels.jsonl","scenes.jsonl"):
                manifest=base/filename
                if filename=="labels.jsonl" and not manifest.exists() and "/" in batch:
                    continue
                with manifest.open(encoding="utf8") as rows:
                    for line in rows:
                        row=json.loads(line)
                        key=row["roll_id"]
                        sample=(batch,row["file"])
                        require(key not in ids,f"Duplicate ID {key}")
                        ids.add(key)
                        require((row["source"],row["split"])==("synthetic",split),str(sample))
                        family=row.get("pair_id",key)
                        for identifier in {key,family}:
                            previous=roles.setdefault(identifier,split)
                            require(previous==split,f"ID overlap {key}: {previous} vs {split}")
                        if filename=="labels.jsonl":
                            singles.append(key)
                        else:
                            if batch=="negatives/train" and row["reject_roll"]:
                                negatives.add(key)
                            regions.extend([key]*len(row["dice"]))
                        is_empty=filename=="scenes.jsonl" and not row["dice"] and row.get("challenge","empty")=="empty"
                        digest=sha(base/row["file"])
                        if is_empty:
                            empty[split]+=1
                        else:
                            split_counts[split]+=1
                        if digest in seen_files:
                            old_split,old_empty,other=seen_files[digest]
                            if old_split!=split:
                                require(is_empty and old_empty,f"Image repeated across splits {sample}, {other}")
                                overlaps["empty"]+=1
                            elif not is_empty:
                                overlaps[split]+=1
                        else:
                            seen_files[digest]=(split,is_empty,sample)
            by_batch[batch]=(singles,regions,negatives)
            if batch in ("train","variants","variants2","cal","dev","cal-dev"):
                index=packed(batch)
                require(index["split"]==split and index["rolls"]==singles,f"Packed corpus mismatch: {batch}")
            print(batch,len(ids),"rendered files",flush=True)
    expected=by_batch["train"][1]+by_batch["variants"][1]
    require(packed("trays")["rolls"]==expected,"Training trays include other scenes")
    neg=packed("negatives")["rolls"]
    require(len(neg)==376 and set(neg)<=by_batch["negatives/train"][2],"Unverified negative proposals")
    print("Scored or challenge images by split",dict(split_counts))
    print("Empty controls by split",dict(empty))
    print("Repeated files within split and any repeated cross-split empty files",dict(overlaps))
    print("No exact nonempty file or roll/family IDs cross synthetic splits")


def photos(adaptation=ROOT/"out/checkpoints/studio/adapt",deployed=ROOT/"out/DiceReader"):
    if not (adaptation/"release").is_dir():
        raise FileNotFoundError("Run the group-excluded release replay for "+str(adaptation))
    with (ROOT/"checks/d6_boxes.csv").open(encoding="utf-8-sig") as f:
        rows=list(csv.DictReader(f))
    names=[r["file"] for r in rows]
    labels=np.array([r["reviewed_appearance"] for r in rows])
    meta=packed("real")
    require(meta["rolls"]==names and meta["styles"]==labels.tolist(),"Repack the reviewed photo set")
    require(len(names)==len(set(names))==240,"Missing, duplicate or extra photo rows")
    require(Counter(r["value"] for r in rows)=={str(i):40 for i in range(1,7)},"Wrong face counts")
    contents={}
    dup=0
    for name,style in zip(names,labels):
        digest=sha(ROOT.parent/"dice-image-set/real-images/d6"/name)
        dup+=int(digest in contents)
        require(contents.setdefault(digest,style)==style,"Photo duplicates across appearances")
    print("Exact same-group duplicate files",dup)
    seen=set()
    for style in sorted(set(labels)) + ["all"]:
        train=Dice(PACK/"real","development",True,style)
        allowed=set(np.flatnonzero(labels!=style))
        for groups in (train.groups,train.token_groups):
            eligible={int(i) for g in groups for i in g}
            require(eligible==allowed,"Incorrect training sampler population "+style)
        for kind in ("shape","token"):
            stem=adaptation/f"{kind}-{style}"
            info=json.loads(stem.with_suffix(".json").read_text())
            cmd=info["train_command"]
            require(cmd[cmd.index("--holdout")+1]==info["group"]==style and info["kind"]==kind,
                    "Wrong training group "+style)
            if style=="all":
                require(sha(stem.with_suffix(".onnx"))==sha(deployed/(kind+".onnx")),
                        "Published model does not match full-data checkpoint")
            else:
                require(sha(stem.with_suffix(".onnx"))!=sha(deployed/(kind+".onnx")),
                        "All-photo checkpoint in held-out fold")
        if style=="all":
            continue
        with (adaptation/"release"/f"{style}-crops.csv").open(encoding="utf-8-sig") as f:
            scores=list(csv.DictReader(f))
        withheld=set(names)-{names[i] for i in allowed}
        require({r["file"] for r in scores}==withheld and len(scores)==len(withheld),"Wrong evaluation rows")
        require(all(r["style"]==style for r in scores) and not seen.intersection(withheld),"Overlapping fold")
        seen.update(withheld)
        print(style,len(allowed),"eligible training images,",len(scores),"excluded and scored")
    require(seen==set(names),"Some photos not scored")


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--first-preview",action="store_true")
    parser.add_argument("--photos-only",action="store_true")
    args=parser.parse_args()
    if args.first_preview:
        photos(ROOT/"out/checkpoints/poly/adapt3",ROOT/"out/evaluations/studio/baseline")
    else:
        photos()
    if not args.photos_only:
        inventory()
