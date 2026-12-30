"""Compare the trained checker and the frozen ZIP on exactly the same PNGs.

From dice-reader, use --run once to populate a new checker directory. Without
--run this audits the existing checker CSVs against the original CLI replies.
The application is never told the values, boxes, type or scoring regions.
"""
import argparse
from collections import Counter, defaultdict
import csv
import json
from math import hypot
from pathlib import Path
from subprocess import run
import sys

from compare_camera_angles import ANGLES, PACKAGE
from evaluate_checkpoint import PRIMARY, EXTRA, DATA, ROOT, LAB, command
from replay_releases import classify, digest, key, load, require

GROUPS = ("blind","clean","blindcam","dozen","eleven",*("tilt"+a for a in ANGLES))
DATA["eleven"] = "studio-eleven"
for a in ANGLES:
    DATA["tilt"+a] = "studio-angle/"+a


def read(path):
    with path.open(newline="",encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def verify_group(folder,group,rolls,stats):
    root = LAB/("angle" if group.startswith("tilt") else "deployed/after")
    src,scenes = load(group)
    original = json.loads((root/(group+".json")).read_text())
    refhash = digest(src/"scenes.jsonl")
    require(original["archive"]==digest(PACKAGE) and original["manifest"]==refhash,"Archive or manifest changed")
    spec = json.loads((folder/(group+".json")).read_text())
    require(spec["inputs"]["scenes.jsonl"]==refhash,"Checker inputs changed")
    for filename,recorded in original["images"].items():
        require(digest(src/filename)==recorded,"Image changed "+filename)
    csv_rolls = read(folder/(group+"-rolls.csv"))
    by_file = defaultdict(list)
    for item in read(folder/(group+"-trays.csv")):
        by_file[item["file"]].append(item)
    require(len(csv_rolls)==len(scenes),"Incomplete roll export")
    require(set(by_file)=={s["file"] for s in scenes if s["dice"]},"Unexpected die records")
    for row,scene in zip(csv_rolls,scenes):
        ans = json.loads((root/group/(key(scene)+".json")).read_text(encoding="utf-8-sig"))
        report = classify(scene,ans)
        where = group+"/"+scene["file"]
        require(row["file"]==scene["file"] and int(row["expected"])==len(scene["dice"]) and
                int(row["found"])==len(ans["dice"]) and int(row["extra"])==report["extra"] and
                row["total"]==("" if ans["total"] is None else str(ans["total"])) and
                (row["exact"]=="True")== (report["state"]=="exact"),"Roll mismatch "+where)
        rolls[report["state"]]+=1
        items = by_file[scene["file"]]
        require(len(items)==len(scene["dice"]),"Die count mismatch "+where)
        for r,d in zip(items,report["items"]):
            require("d"+r["sides"]==d["type"] and int(r["value"])==d["value"] and r["style"]==d["style"],
                    "Mismatched die "+where)
            require((r["found"]=="True")== (d["state"]!="miss"),"Missing-box mismatch "+where)
            accepted = r["accepted"]=="True"
            require(accepted==(d["state"] in ("correct","type","value")),"Acceptance mismatch "+where)
            if accepted:
                require("d"+r["type"]==d["pred_type"] and int(r["guess"])==d["pred_value"],
                        "Prediction mismatch "+where)
            counts = stats[d["type"]]
            counts["n"]+=1
            counts[d["state"]]+=1
            if r["found"]=="True":
                counts["detected"]+=1
                if r["type"]==r["sides"]:
                    counts["shape"]+=1
                    if r["guess"]==r["value"]:
                        counts["joint"]+=1
                if r["dx"] and r["dy"] and hypot(float(r["dx"]),float(r["dy"]))>.5:
                    counts["large_offset"]+=1
            if r["oracle"]==r["value"]:
                counts["given_mark"]+=1


def verify(folder):
    # Recompute the snapshot digests before making any claim of equivalence.
    command(folder/"weights")
    weights = json.loads((folder/"weights.json").read_text())
    require(weights["consensus"],"Different production settings")
    for k in PRIMARY+EXTRA:
        require(weights["files"][k+".onnx"]==digest(ROOT/"out/DiceReader"/(k+".onnx")),"Wrong weights")
    batches = {}
    for name,groups in [("primary",("blind","clean"))]+[(g,(g,)) for g in GROUPS[2:]]:
        totals = Counter()
        dice = defaultdict(Counter)
        for group in groups:
            verify_group(folder,group,totals,dice)
        counts = sum(dice.values(),Counter())
        print(name,dict(totals),dict(counts),flush=True)
        batches[name] = dict(rolls=totals,dice=dice,all=counts)
    print(sum(sum(g["rolls"].values()) for g in batches.values()),"frames,",
          sum(g["all"]["n"] for g in batches.values()),"labeled dice compared")
    return batches


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    parser.add_argument("--run",action="store_true")
    args=parser.parse_args()
    require(Path.cwd()==ROOT,"Run from dice-reader")
    if args.run:
        require(not args.folder.exists(),"Use fresh checker output")
        run([sys.executable,"-s","-B","-u","evaluation/evaluate_checkpoint.py",args.folder,
             "--installed","blind","clean","blindcam","dozen"],check=True)
        from evaluate_checkpoint import evaluate
        evaluate(args.folder,GROUPS[4:],False)
    results=verify(args.folder)
    report=args.folder/"equivalence.json"
    if report.exists():
        require(json.loads(report.read_text())==results,"Report no longer matches")
    else:
        report.write_text(json.dumps(results,indent=2))


if __name__=="__main__":
    main()
