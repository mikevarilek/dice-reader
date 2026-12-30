"""Run one immutable development or release snapshot across the named batches.

Run in dice-reader. A snapshot owns its weights, reference tensors, checker and
command history. The automatic picker of best checkpoints may change source
files during training so run a parity check on the copy before using it.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import time

ROOT=Path(__file__).resolve().parents[1]
OUT=Path("out")
LAB=OUT/"evaluations/studio"
CHECKPOINTS=OUT/"checkpoints/studio"
RENDER=Path("../render-review")
DATA={
    "dev":"poly-dev", "cal":"poly-cal-dev", "ex":"poly-examples", "sensor":"poly-sensor",
    "main":"poly-test", "analogue":"poly-analogue",
    **{key:"poly-neighbors-"+key for key in ("standard","reflected","scrambled")},
    "rejections":"poly-challenge/dev", "challenge":"poly-challenge/test",
    "pilot":"studio-pilot", "new":"studio-dev", "cam":"studio-dev-camera",
    "dozen":"studio-dozen", "blind":"studio-blind", "blindcam":"studio-blind-camera", "clean":"studio-clean",
    "pilotb":"studio-pilot-b", "lab":"rolllab-dev", "soft":"studio-soft", "demos":"studio-demos",
    "tight":"studio-close/dev/tight","contact":"studio-close/dev/contact",
    "occluded":"studio-close/dev/challenge", "lookalikes":"studio-guard-dev",
    "heldtight":"studio-close/test/tight","heldcontact":"studio-close/test/contact",
    "heldinvalid":"studio-close/test/challenge",
}
PRIMARY=("shape","token","refine","guard")
EXTRA=("face","apex","alternate","arms","interior","small","oriented")
PRESETS={
    "dev":["dev","cal","ex","sensor","rejections"],
    "regress":["main","analogue","standard","reflected","scrambled","challenge"],
    "fresh":["new","cam"],
    "close":["heldtight","heldcontact","heldinvalid"],
}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def snapshot(folder,args):
    folder.mkdir(parents=True,exist_ok=False)
    model_dir=folder/"weights"
    model_dir.mkdir()
    sources={}
    files={}
    for kind in PRIMARY+EXTRA:
        src=getattr(args,kind)
        if not src:
            continue
        tag=Path(src)
        sources[kind]=str(tag)
        for ext in (".onnx",".check"):
            dst=model_dir/(kind+ext)
            shutil.copyfile(tag.with_suffix(ext),dst)
            files[dst.name]=digest(dst)
    exe=model_dir/"Check.exe"
    shutil.copyfile(args.check,exe)
    files[exe.name]=digest(exe)
    (folder/"weights.json").write_text(json.dumps(dict(sources=sources,files=files,consensus=args.consensus),indent=2))
    return model_dir


def command(model_dir):
    metadata=json.loads((model_dir.parent/"weights.json").read_text())
    files=metadata["files"]
    for name,value in files.items():
        if digest(model_dir/name)!=value:
            raise ValueError("Changed model or checker "+name)
    cmd=[model_dir/"Check.exe","poly",model_dir/"shape.onnx",model_dir/"token.onnx"]
    flags=["--production"]
    if metadata.get("consensus"):
        flags.append("--consensus")
    for key in ("refine","guard")+EXTRA:
        if key+".onnx" in files:
            flags.append(f"--{key}={model_dir}/{key}.onnx")
    return cmd,flags


def evaluate(folder,groups,crops):
    cmd,flags=command(folder/"weights")
    for group in groups:
        tag=folder/group
        source=RENDER/DATA[group]
        challenge=group in ("challenge","rejections","occluded","lookalikes","heldinvalid")
        if group in ("sensor","ex","cam","blind","blindcam","clean","standard","reflected","scrambled","lab") or not crops:
            subset=["trays"]
        else:
            subset=[]
        if challenge:
            subset=["challenge"]
        full=list(map(str,[*cmd,source,tag,*subset,*flags]))
        inputs={name:digest(source/name) for name in ("labels.jsonl","scenes.jsonl") if (source/name).is_file()}
        record=dict(inputs=inputs,command=full)
        tag.with_suffix(".json").open("x").write(json.dumps(record,indent=2))
        start=time.perf_counter()
        with tag.with_suffix(".log").open("x") as out,tag.with_suffix(".err").open("x") as err:
            p=subprocess.run(full,stdout=out,stderr=err)
        if p.returncode:
            raise RuntimeError(tag.with_suffix(".err").read_text()[-1500:])
        lines=tag.with_suffix(".log").read_text().splitlines()
        print(group,round(time.perf_counter()-start,1),"seconds",flush=True)
        for line in lines:
            if line.startswith(("rolls ","all n ")) or challenge and " correct " in line:
                print("  ",line,flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    p.add_argument("groups",nargs="+",help="Use @dev, @regress, @fresh or named batches")
    for model in PRIMARY+EXTRA:
        p.add_argument("--"+model,type=Path,default=(OUT/model if model in PRIMARY else None))
    p.add_argument("--check",type=Path,default=OUT/"Check.exe")
    p.add_argument("--crops",action="store_true")
    p.add_argument("--installed",action="store_true",
                   help="Require all selected models to match the built app")
    p.add_argument("--consensus",action="store_true")
    p.add_argument("--append",action="store_true",help="Run more sets on previously frozen weights")
    args=p.parse_args()
    if Path.cwd()!=ROOT:
        p.error("Run in dice-reader")
    groups=[]
    for name in args.groups:
        groups.extend(PRESETS[name[1:]] if name.startswith("@") else [name])
    if any(name not in DATA for name in groups) or len(set(groups))!=len(groups):
        p.error("Unknown or duplicate dataset")
    if args.installed:
        if args.append:
            p.error("Use --installed only when taking the initial snapshot")
        weights=json.loads(Path("learning/studio_weights.json").read_text())
        for name in PRIMARY+EXTRA:
            path=OUT/name
            if name in weights:
                expected=digest(CHECKPOINTS/(weights[name]+".onnx"))
                if expected!=digest(path.with_suffix(".onnx")) or expected!=digest(OUT/"DiceReader"/(name+".onnx")):
                    p.error("Staged weights differ from selection or app for "+name)
                setattr(args,name,path)
            elif name in PRIMARY:
                p.error("No selected checkpoint for "+name)
            else:
                setattr(args,name,None)
        args.consensus=True
    if not args.append:
        snapshot(args.folder,args)
    evaluate(args.folder,groups,args.crops)


if __name__=="__main__":
    main()
