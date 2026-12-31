"""Paired full-frame locator comparison. Inputs to automatic runs carry no labels."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/"dice-reader/out"
SUITES = ("studio-guard-dev", "studio-dev", "studio-dev-camera")


def scenes(suites):
    for suite in suites:
        directory = ROOT/"render-review"/suite
        for line in (directory/"scenes.jsonl").read_text().splitlines():
            r = json.loads(line)
            yield suite,r,dict(frame=str(directory/r["file"]),empty=str(directory/r["empty_file"]))


def iou(a,b):
    x,y,w,h = a
    u,v,m,n = b
    area = max(0,min(x+w,u+m)-max(x,u))*max(0,min(y+h,v+n)-max(y,v))
    return area/(w*h+m*n-area)


def score(truth, result):
    expected = truth["dice"]
    reads = result["predictions"]
    matched, used = {},set()
    for overlap,i,j in sorted(((iou(d["die_xywh"],r["box"]),i,j)
                              for i,d in enumerate(expected) for j,r in enumerate(reads)), reverse=True):
        if overlap >= .5 and i not in matched and j not in used:
            matched[i] = reads[j]
            used.add(j)
    roll = Counter(frames=1, extra=len(reads)-len(used))
    per_die = []
    for i,die in enumerate(expected):
        read = matched.get(i)
        right_type = bool(read and "d"+str(read["Sides"]) == die["dice_type"])
        right = bool(right_type and read["Guess"] == die["value"])
        counts = Counter(dice=1, matched=int(bool(read)),miss=int(not read),
                         type_error=int(bool(read) and not right_type),
                         value_error=int(right_type and not right),
                         correct=int(right and read["Accepted"]),
                         wrong_accepted=int(bool(read and read["Accepted"]) and not right))
        roll.update(counts)
        per_die.append(counts)
    if truth.get("reject_roll") and expected:
        roll.update(incomplete=1,unsafe_total=int(result["Total"] is not None))
    elif expected:
        issued = result["Total"] is not None
        exact = issued and roll["correct"] == len(expected) and roll["extra"] == 0
        roll.update(positive=1,exact=int(exact),withheld=int(not issued),
                    wrong=int(issued and not exact),false_empty=int(not reads and not result["issue"]))
    else:
        roll.update(negative=1,false_total=int(result["Total"] is not None))
    return roll,per_die


def summarize(pairs, results):
    groups = defaultdict(Counter)
    delays = []
    suites = {p[0] for p in pairs}
    for (suite,r,trial), out in zip(pairs,results,strict=True):
        if trial["frame"] != out["frame"] or trial["empty"] != out["empty"]:
            raise ValueError("Replay order changed")
        roll,dice = score(r,out)
        for key in [suite, suite+"/"+r["rig"], suite+"/count-"+str(len(dice))]:
            groups[key].update(roll)
        for d,counts in zip(r["dice"],dice):
            size = min(d["die_xywh"][2:])
            for key in [d["dice_type"],"small" if size < 100 else "large"]:
                groups[suite+"/"+key].update(counts)
        delays.append([out["locate"],out["ms"]])
    for group,stats in groups.items():
        if stats["dice"]:
            stats["recall"] = stats["matched"]/stats["dice"]
        if group in suites or group.split("/")[-1] in ("flecks","stitch","leather"):
            print(group, "exact",stats["exact"],"/",stats["positive"],"wrong",stats["wrong"],
                  "miss",stats["miss"],"extra",stats["extra"],"false totals",stats["false_total"],
                  "incomplete totals",stats["unsafe_total"])
    timing = dict(first=delays[0],p50=np.median(delays,axis=0).tolist(),
                  p95=np.percentile(delays,95,axis=0).tolist())
    print("ms (locator, full read)",timing)
    return dict(groups=groups,ms=timing)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode",help="installed, supplied, or detector ONNX path")
    cli.add_argument("output",type=Path)
    cli.add_argument("--suite",action="append")
    cli.add_argument("--reference",action="store_true")
    cli.add_argument("--runner",type=Path,default=OUT/"evaluations/capture/CaptureChecks.exe")
    cli.add_argument("--app",type=Path,default=OUT/"capture/DiceReader")
    args = cli.parse_args()
    if args.mode=="supplied" and args.reference:
        cli.error("Supplied boxes bypass localization")
    pairs=list(scenes(args.suite or SUITES))
    args.output.mkdir(parents=True,exist_ok=False)
    manifest,results = args.output/"inputs.jsonl",args.output/"results.jsonl"
    with manifest.open("x",encoding="utf8") as f:
        for _,r,trial in pairs:
            if not args.reference:
                trial["empty"]=None
            if args.mode=="supplied":
                trial["boxes"]=[[round(x) for x in d["die_xywh"]] for d in r["dice"]]
            print(json.dumps(trial),file=f)
    binaries=[args.runner,args.app/"DiceReader.exe",*sorted(args.app.glob("*.onnx"))]
    if args.mode not in ("installed","supplied"):
        binaries.append(Path(args.mode))
    recipe=dict(command=sys.argv,hashes={p.name:sha256(p.read_bytes()).hexdigest() for p in binaries})
    (args.output/"recipe.json").write_text(json.dumps(recipe,indent=2))
    subprocess.run([args.runner,"--locator",args.app,args.mode,manifest,results],check=True)
    stats=summarize(pairs,map(json.loads,results.read_text(encoding="utf8").splitlines()))
    (args.output/"summary.json").write_text(json.dumps(stats,indent=2))


if __name__=="__main__":
    main()
