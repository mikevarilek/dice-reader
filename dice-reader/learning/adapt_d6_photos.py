"""Fine-tune type and/or token with a small real d6 fraction. Evaluate held-out groups only.

All paths relative to dice-reader. The 'all' weights are for deployment only.
Training and export are deterministic given the same CPU libraries and sources.
"""
from pathlib import Path
import argparse
import csv
import json
import os
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evaluation"))
from summarize_predictions import summary


def run(command,report):
    print(report.stem,flush=True)
    with report.open("w",encoding="utf8") as log:
        result=subprocess.run(list(map(str,command)),stdout=log,stderr=subprocess.STDOUT,
                              env=dict(os.environ,OPENBLAS_NUM_THREADS="1"))
    if result.returncode:
        raise RuntimeError(report.read_text(encoding="utf8",errors="replace")[-1200:])


def train(args,kind,group):
    tag=args.folder/f"{kind}-{group}"
    is_token=kind=="token"
    src=args.token if is_token else args.shape
    steps=args.token_steps if is_token else args.shape_steps
    base=[sys.executable,"-s","-B","-u","learning/train_mixed.py",kind,tag,
          "--start",src.with_suffix(".npz"),"--dataset",args.datasets[0],
          "--steps",steps,"--holdout",group,"--photos",args.photos,"--report",steps,
          "--lr",.00042 if is_token else .00036,"--batch",64 if is_token else 48,
          "--seed",3086 if is_token else 4004,"--photo-ratio",.125 if is_token else .104]
    if is_token:
        base+=["--glyph-ratio",.14]
    if (is_token and args.deep_token) or (not is_token and args.deep_shape):
        base+=["--deep"]
    if is_token and args.engraved:
        base+=["--engraved"]
    if args.robust:
        base+=["--robust"]
    if len(args.datasets)>1:
        base+=["--extra",*args.datasets[1:]]
    run(base,tag.with_suffix(".log"))
    info=dict(group=group,kind=kind,source=str(src),train_command=list(map(str,base)))
    tag.with_suffix(".json").write_text(json.dumps(info,indent=2),encoding="utf8")


def evaluate(args,groups,index):
    all_rows=[]
    reports=args.folder/args.name
    reports.mkdir(exist_ok=True)
    for group in groups:
        outputs=[]
        for kind in ("shape","token"):
            if args.baseline==kind:
                outputs.append(getattr(args,kind).with_suffix(".onnx"))
            else:
                stem=args.folder/f"{kind}-{group}"
                info=json.loads(stem.with_suffix(".json").read_text())
                if info["group"]!=group or info["kind"]!=kind:
                    raise ValueError("Mismatched adaptation checkpoint")
                outputs.append(stem.with_suffix(".onnx"))
        prefix=reports/group
        cmd=[args.check,"poly",*outputs,"real",prefix,"--refine="+str(args.refine.with_suffix(".onnx")),
             "--group="+group]
        if args.guard:
            cmd.append("--guard="+str(args.guard.with_suffix(".onnx")))
        if args.wide:
            cmd.append("--wide="+str(args.wide.with_suffix(".onnx")))
        for key in ("face","apex","arms","alternate","interior","small","oriented"):
            weight=getattr(args,key)
            if weight:
                cmd.append("--"+key+"="+str(weight.with_suffix(".onnx")))
        if args.consensus:
            cmd.append("--consensus")
        for k in ("compact","search","low","colors","context","production"):
            if getattr(args,k):
                cmd.append("--"+k)
        run(cmd,prefix.with_suffix(".log"))
        with (reports/f"{group}-crops.csv").open(encoding="utf-8-sig",newline="") as stream:
            rows=list(csv.DictReader(stream))
        if not rows or any(r["style"]!=group for r in rows):
            raise ValueError("Wrong fold")
        print(summary(group,rows),flush=True)
        all_rows.extend(rows)
    if sorted(r["file"] for r in all_rows)!=sorted(index["rolls"]):
        raise ValueError("Incomplete or duplicated group evaluation")
    with (reports/"combined-crops.csv").open("w",encoding="utf8",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=list(all_rows[0]))
        writer.writeheader()
        writer.writerows(all_rows)
    print(summary("all",all_rows),flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=["shape","token","score"])
    p.add_argument("folder",type=Path)
    p.add_argument("--scope",choices=("both","deployment","held-out"),default="both")
    p.add_argument("--photos",type=Path,default=Path("out/cache/poly/real"))
    p.add_argument("--datasets",nargs="+",type=Path,default=[Path("out/cache/poly")/f for f in ("train","variants","variants2")])
    p.add_argument("--check",type=Path,default=Path("out/Check.exe"))
    p.add_argument("--shape",type=Path,default=Path("out/checkpoints/poly/shape1"))
    p.add_argument("--token",type=Path,default=Path("out/checkpoints/poly/mark1"))
    p.add_argument("--refine",type=Path,default=Path("out/checkpoints/poly/refine1"))
    p.add_argument("--guard",type=Path)
    p.add_argument("--wide",type=Path)
    for key in ("face","apex","arms","alternate","interior","small","oriented"):
        p.add_argument("--"+key,type=Path)
    p.add_argument("--deep-shape",action="store_true")
    p.add_argument("--deep-token",action="store_true")
    p.add_argument("--engraved",action="store_true")
    p.add_argument("--robust",action="store_true")
    p.add_argument("--consensus",action="store_true")
    p.add_argument("--shape-steps",type=int,default=640)
    p.add_argument("--token-steps",type=int,default=780)
    p.add_argument("--baseline",choices=["shape","token"],help="Use synthetic-only weights for one stage")
    p.add_argument("--name",default="scores")
    p.add_argument("--search",action="store_true")
    p.add_argument("--compact",action="store_true")
    p.add_argument("--colors",action="store_true")
    p.add_argument("--context",action="store_true")
    p.add_argument("--production",action="store_true")
    p.add_argument("--low",action="store_true")
    args=p.parse_args()
    args.folder.mkdir(exist_ok=True,parents=True)
    index=json.loads((args.photos/"index.json").read_text())
    with Path("checks/d6_boxes.csv").open(encoding="utf-8-sig",newline="") as f:
        labels=[(r["file"],r["reviewed_appearance"]) for r in csv.DictReader(f)]
    if labels!=list(zip(index["rolls"],index["styles"])):
        raise ValueError("Photo names or appearance groups changed. Repack and retrain all folds.")
    groups=sorted(set(index["styles"]))
    if index["source"]!="real" or index["split"]!="development" or "all" in groups:
        raise ValueError("Expected a labeled real development set")
    if args.action=="score":
        evaluate(args,groups,index)
    else:
        # Keep the deployment checkpoint separate. Never evaluate that model on
        # the same photos and report the result as an unseen appearance score.
        selected={"deployment":["all"],"held-out":groups,"both":["all"]+groups}[args.scope]
        for group in selected:
            for suffix in (".npz",".onnx",".check",".json",".log"):
                output=args.folder/f"{args.action}-{group}{suffix}"
                if output.exists():
                    raise FileExistsError(f"Archive existing training output first: {output}")
        for group in selected:
            train(args,args.action,group)


if __name__=="__main__":
    main()
