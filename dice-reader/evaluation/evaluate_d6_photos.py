"""Compare group-excluded d6 predictions against an all-synthetic control.

Run from dice-reader after staging the Studio selection and building the app.
Each arm gets the same hand boxes, checker, evidence rules and helper models.
"""
from pathlib import Path
import csv
import json
import subprocess
import sys

from evaluate_checkpoint import digest, ROOT, LAB, OUT, CHECKPOINTS
from audit_splits import photos
sys.path.insert(0, str(ROOT / "learning"))
from summarize_predictions import summary


def run():
    selection=json.loads(Path("learning/studio_weights.json").read_text())
    if selection["shape"]!="adapt/shape-all" or selection["token"]!="adapt/token-all":
        raise ValueError("This comparison requires the two all-data deployment copies.")
    for name,src in selection.items():
        expected=digest(CHECKPOINTS/(src+".onnx"))
        if any(digest(folder/(name+".onnx"))!=expected for folder in (OUT,OUT/"DiceReader")):
            raise ValueError(f"Unexpected checkpoint for {name}")
    LAB.mkdir(parents=True,exist_ok=True)
    folds=CHECKPOINTS/"adapt"
    target=folds/"release"
    control=LAB/"control-release"
    if target.exists() or control.with_suffix(".log").exists() or (LAB/"control-release-crops.csv").exists():
        raise FileExistsError("Archive previous evaluation output before starting a new comparison")
    helpers=[k for k in selection if k not in ("shape","token")]
    flags=["--production","--consensus"]
    synthetic=[OUT/"Check.exe","poly",CHECKPOINTS/"shape-control.onnx",CHECKPOINTS/"token-control.onnx","real",control,
               *flags,*[f"--{k}=out/{k}.onnx" for k in helpers]]
    with control.with_suffix(".log").open("x") as log:
        subprocess.run(synthetic,check=True,stdout=log,stderr=subprocess.STDOUT)
    with (LAB/"control-release-crops.csv").open(encoding="utf-8-sig",newline="") as f:
        rows=list(csv.DictReader(f))
    print(summary("Synthetic",rows),flush=True)
    adapted=[sys.executable,"-s","-B","-u","learning/adapt_d6_photos.py","score",folds,"--name","release",*flags]
    for k in helpers:
        adapted.extend(["--"+k,OUT/k])
    subprocess.run(adapted,check=True)
    with (target/"combined-crops.csv").open(encoding="utf-8-sig",newline="") as f:
        compared=list(csv.DictReader(f))
    def inventory(data):
        return sorted(tuple(row[k] for k in ("file","style","sides","value","x","y","w","h")) for row in data)
    if inventory(rows)!=inventory(compared):
        raise ValueError("Control and adapted inputs differ")
    photos()
    details=dict(check=digest(OUT/"Check.exe"),control=list(map(str,synthetic)),adapted=list(map(str,adapted)),
                 auxiliary={k:digest(OUT/(k+".onnx")) for k in helpers})
    (target/"evaluation.json").write_text(json.dumps(details,indent=2))


if __name__=="__main__":
    if Path.cwd()!=ROOT:
        raise SystemExit("Run in dice-reader")
    run()
