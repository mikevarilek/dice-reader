"""Rebuild local mixed-reader weights. Call from dice-reader with packed data.

Without --run this prints the requested commands. A finished model gets a
training record with source hashes. Existing checkpoints are never replaced.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

FIRST={
    "sensor1":"learning/augment_camera.py train out/cache/studio/sensor1 out/cache/poly/train out/cache/poly/variants out/cache/poly/variants2 out/cache/poly/cal out/cache/poly/trays",
    "shape1":"learning/train_mixed.py shape out/checkpoints/studio/shape1 --dataset out/cache/poly/train --extra out/cache/poly/variants out/cache/poly/variants2 out/cache/poly/cal out/cache/poly/trays out/cache/studio/sensor1 --dev out/cache/poly/dev --extra-dev out/cache/poly/cal-dev --deep --batch 56 --steps 15400 --lr .00155 --seed 25991 --robust --report 700",
    "face1":"learning/train_face.py face out/checkpoints/studio/face1 --datasets out/cache/poly/train out/cache/poly/variants out/cache/poly/variants2 out/cache/poly/cal out/cache/poly/trays --dev out/cache/poly/dev out/cache/poly/cal-dev --steps 18600 --seed 18319",
    "apex1":"learning/train_face.py apex out/checkpoints/studio/apex1 --datasets out/cache/poly/train out/cache/poly/variants out/cache/poly/variants2 out/cache/poly/cal out/cache/poly/trays --dev out/cache/poly/dev out/cache/poly/cal-dev --steps 8500 --batch 48 --seed 42753 --report 250",
    "digit1":"learning/train_mixed.py token out/checkpoints/studio/digit1 --dataset out/cache/poly/train --extra out/cache/poly/variants out/cache/poly/variants2 out/cache/poly/cal out/cache/poly/trays --dev out/cache/poly/dev --extra-dev out/cache/poly/cal-dev --deep --batch 80 --steps 28500 --lr .00175 --seed 35289 --robust --glyph-ratio .14 --report 1000",
    "refine1":"learning/train_mixed.py refine out/checkpoints/studio/refine1 --dataset out/cache/poly/train --extra out/cache/poly/variants out/cache/poly/variants2 out/cache/poly/cal out/cache/poly/trays out/cache/studio/sensor1 out/cache/studio/a out/cache/studio/a-trays out/cache/studio/a-sensor --dev out/cache/poly/dev --extra-dev out/cache/poly/cal-dev --deep --batch 48 --steps 14300 --lr .00165 --seed 4957 --robust --report 650",
    "arms1":"learning/train_d4_arms.py out/checkpoints/studio/arms1 --datasets out/cache/poly/train out/cache/poly/variants out/cache/poly/variants2 out/cache/poly/cal out/cache/studio/a out/cache/studio/a-sensor --dev out/cache/poly/dev out/cache/poly/cal-dev out/cache/studio/dev --steps 9200 --report 400",
}
ORIGINAL="out/cache/poly/train out/cache/poly/variants out/cache/poly/variants2 out/cache/poly/cal out/cache/poly/trays"
DEV="out/cache/poly/dev out/cache/poly/cal-dev out/cache/studio/dev"


def sources(groups):
    return ORIGINAL+" out/cache/studio/sensor1 "+" ".join(
        "out/cache/studio/"+g+suffix for g in groups for suffix in ("","-trays","-sensor"))


WORKFLOWS=("production","evaluation","experiments","locator")


def commands(workflow="production"):
    if workflow=="locator":
        base="learning/train_locator.py out/checkpoints/locator/"
        return {
            "objects":base+"objects --steps 10500 --seed 44153",
            "prints":base+"prints --steps 4800 --prints 4 --seed 174719 "
                      "--start out/checkpoints/locator/objects/step-6000.npz",
            "occlusion":base+"occlusion --near --steps 6000 --prints 4 --seed 72649 "
                         "--start out/checkpoints/locator/prints/step-4800.npz",
        }
    result=dict(FIRST)
    def add(name,kind,start,options,groups="ab",tip=False):
        base="learning/train_mixed.py "+kind
        data=sources(groups)
        args="--dataset "+data.replace(" "," --extra ",1)+" --dev "+DEV.replace(" "," --extra-dev ",1)+" --robust"
        if kind=="arms":
            base="learning/train_d4_arms.py"
            data=ORIGINAL.rsplit(" ",1)[0]+" "+" ".join(
                "out/cache/studio/"+g+suffix for g in groups for suffix in ("","-sensor"))
            args="--datasets "+data+" --dev "+DEV
        if kind in ("face","apex"):
            base="learning/train_face.py "+kind
            args="--datasets "+data+" --dev "+DEV
        if tip:
            if kind not in ("arms","apex"):
                raise ValueError("Apex-only data must stay out of general models")
            args=args.replace(" --dev "," out/cache/studio/tip --dev ")
        result[name]=f"{base} out/checkpoints/studio/{name} --start out/checkpoints/{start}.npz {args} {options}"
    add("guard2","shape","poly/hard3","--negatives out/cache/poly/negatives --negative-ratio .12 --batch 48 --lr .00048 --steps 4300 --report 430 --seed 8389")
    add("shape2","shape","studio/shape1","--deep --batch 48 --lr .00068 --steps 6500 --report 500 --seed 34560")
    add("primary2","token","poly/mark3","--batch 80 --lr .00069 --steps 7700 --report 550 --seed 12964 --glyph-ratio .13 --engraved")
    add("apex2","apex","studio/apex1","--batch 48 --lr .00072 --steps 5100 --report 300 --seed 32418")
    add("arms2","arms","studio/arms1","--batch 64 --lr .00071 --steps 5400 --report 300 --seed 48970")
    add("face2","face","studio/face1","--batch 56 --lr .00076 --steps 8100 --report 450 --seed 45290")
    add("refine2","refine","studio/refine1","--deep --batch 48 --lr .00066 --steps 5600 --report 400 --seed 49882")
    add("digit2","token","studio/digit1","--deep --batch 72 --lr .00069 --steps 7400 --report 400 --seed 65362 --glyph-ratio .12 --engraved")
    add("shape3","shape","studio/shape2","--deep --batch 48 --lr .00047 --steps 4800 --report 400 --seed 19216","abc")
    add("guard3","shape","studio/guard2","--negatives out/cache/poly/negatives --negative-ratio .125 --batch 48 --lr .00039 --steps 4400 --report 400 --seed 38603","abc")
    add("primary3","token","studio/primary2","--batch 72 --lr .00056 --steps 6500 --report 500 --seed 50804 --glyph-ratio .10 --engraved","abc")
    add("digit3","token","studio/digit2","--deep --batch 72 --lr .00053 --steps 6300 --report 450 --seed 64918 --glyph-ratio .10 --engraved","abc")
    add("face3","face","studio/face2","--batch 56 --lr .00056 --steps 6700 --report 450 --seed 83785","abc")
    add("refine3","refine","studio/refine2","--deep --batch 48 --lr .00044 --steps 4400 --report 400 --seed 50527","abc")
    add("arms3","arms","studio/arms2","--batch 64 --lr .00077 --steps 7900 --report 400 --seed 42305","abc",True)
    add("apex3","apex","studio/apex2","--batch 48 --lr .00068 --steps 6200 --report 400 --seed 55210","abc",True)
    final=("a","b","c","stone")
    add("shape4","shape","studio/shape3","--deep --batch 56 --lr .00042 --steps 5100 --report 425 --seed 52851",final)
    add("guard4","shape","studio/guard3","--negatives out/cache/poly/negatives --negative-ratio .25 --batch 56 --lr .00035 --steps 4000 --report 500 --seed 82945",final)
    add("refine4","refine","studio/refine3","--deep --batch 48 --lr .00042 --steps 4250 --report 425 --seed 64654",final)
    add("face4","face","studio/face3","--batch 48 --lr .00047 --steps 5300 --report 400 --seed 76302",final)
    add("digit4","token","studio/digit3","--deep --batch 72 --lr .00047 --steps 5300 --report 400 --seed 47472 --glyph-ratio .11 --engraved",final)
    add("primary4","token","studio/primary3","--batch 72 --lr .00045 --steps 5350 --report 400 --seed 92758 --glyph-ratio .11 --engraved",final)
    add("interior","shape","studio/shape4","--deep --interior --batch 64 --lr .00076 --steps 9000 --report 600 --seed 57233",final)
    result["small"]=("learning/train_d4_arms.py out/checkpoints/studio/small --start out/checkpoints/studio/arms3.npz --webcam "
        "--datasets out/cache/poly/train out/cache/poly/cal out/cache/poly/variants out/cache/poly/variants2 out/cache/studio/a "
        "out/cache/studio/b out/cache/studio/c out/cache/studio/tip out/cache/studio/stone --dev "+DEV+
        " --batch 64 --lr .00053 --steps 6500 --report 500 --seed 39116")
    for name,base,ratio,seed in (("guard5","guard4",".20",12517),("guard6","guard3",".12",50423)):
        add(name,"shape","studio/"+base,
            f"--negatives out/cache/poly/negatives --extra-negative out/cache/studio/guard-neg --negative-ratio {ratio} "
            f"--batch 48 --lr .00044 --steps 4500 --report 450 --seed {seed}",final)
        result[name]=result[name].replace(" --dev "," out/cache/studio/guard-pos --dev ")
    for name,start,extra,seed in (("guard7","guard4","",97850),("guard8","shape4"," --deep",56839)):
        add(name,"shape","studio/"+start,
            "--negatives out/cache/poly/negatives --negative-ratio .10 --paired out/cache/studio/guard-pos out/cache/studio/guard-neg "
            f"--batch 48 --lr .00061 --steps 5400 --report 450 --seed {seed}"+extra,final)
    add("guard9","shape","studio/guard8",
        "--negatives out/cache/poly/negatives --negative-ratio .12 --paired out/cache/studio/guard-pos out/cache/studio/guard-neg "
        "--batch 56 --lr .00037 --steps 3800 --report 380 --seed 54812 --deep --cubes",final)
    result["guard9"]=result["guard9"].replace(" --dev "," out/cache/studio/print --dev ")
    # Leave photo-adapted weights alone. The new print views affect only
    # the independent readers, so all held-out folds can use the same ones.
    for name,kind,start,opt in (
        ("arms5","arms","arms3","--batch 64 --lr .00056 --steps 6100 --report 500 --seed 78213"),
        ("apex5","apex","apex3","--batch 48 --lr .00046 --steps 4450 --report 400 --seed 17852"),
        ("face5","face","face4","--batch 48 --lr .00049 --steps 5800 --report 400 --seed 25341"),
        ("digit5","token","digit4","--deep --batch 72 --lr .00042 --steps 5600 --report 400 --seed 75183 --glyph-ratio .08 --engraved")):
        add(name,kind,"studio/"+start,opt,final,kind in ("arms","apex"))
        # Oversample the new lettering twice relative to a similar size set.
        result[name]=result[name].replace(" --dev "," out/cache/studio/print out/cache/studio/print --dev ")
    result["oriented"]=("learning/train_oriented.py out/checkpoints/studio/oriented --start out/checkpoints/studio/face4.npz "
        "--datasets out/cache/poly/train out/cache/poly/variants out/cache/poly/variants2 out/cache/poly/cal "
        "out/cache/studio/a out/cache/studio/b out/cache/studio/c out/cache/studio/stone out/cache/studio/print "
        "out/cache/studio/a-sensor out/cache/studio/b-sensor out/cache/studio/c-sensor out/cache/studio/stone-sensor --dev "+DEV)
    for kind,base,options in (
        ("shape","shape4","--deep --steps 640 --report 640 --lr .00036 --batch 48 --seed 4004"),
        ("token","primary4","--steps 780 --report 780 --lr .00042 --batch 64 --seed 3086 --glyph-ratio .14 --engraved")):
        data=sources(final)
        result[kind+"-control"]=(f"learning/train_mixed.py {kind} out/checkpoints/studio/{kind}-control "
                                 f"--start out/checkpoints/studio/{base}.npz --dataset "+data.replace(" "," --extra ",1)+
                                 " --robust "+options)
        adapt=(f"learning/adapt_d6_photos.py {kind} out/checkpoints/studio/adapt --deep-shape --engraved "
            "--robust --shape out/checkpoints/studio/shape4 --token out/checkpoints/studio/primary4 --datasets "+data)
        result[kind+"-all"]=adapt+" --scope deployment"
        result[kind+"-folds"]=adapt+" --scope held-out"
    experiments={f"guard{i}" for i in range(2,8)}
    evaluation={"shape-control","token-control","shape-folds","token-folds"}
    selected={"production":result.keys()-experiments-evaluation,
              "experiments":experiments,"evaluation":evaluation}[workflow]
    return {name:cmd for name,cmd in result.items() if name in selected}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(name,command):
    folder=Path("out/checkpoints/studio")
    folder.mkdir(exist_ok=True,parents=True)
    record=folder/(name+".json")
    if any((folder/(name+ext)).exists() for ext in (".json",".npz",".onnx",".check",".log")):
        raise FileExistsError("Use a fresh staging folder for "+name)
    if name=="sensor1" and Path("out/cache/studio/sensor1").exists():
        raise FileExistsError("Archive the existing sensor cache before retraining")
    parts=command.split()
    stems=[folder/name]
    if name.endswith(("-all","-folds")):
        kind=parts[1]
        photos=Path("out/cache/poly/real/index.json")
        groups=sorted(set(json.loads(photos.read_text())["styles"])) if name.endswith("-folds") else ["all"]
        stems=[folder/"adapt"/f"{kind}-{group}" for group in groups]
        for stem in stems:
            if any(stem.with_suffix(ext).exists() for ext in (".npz",".onnx",".check",".json",".log")):
                raise FileExistsError("Archive the existing photo checkpoint first: "+str(stem))
        parts_to_hash=[*parts, str(photos), "checks/d6_boxes.csv", "learning/train_mixed.py",
                       parts[parts.index("--"+kind)+1]+".npz"]
    else:
        parts_to_hash=parts
    inputs={}
    for part in parts_to_hash:
        file=Path(part)
        if file.is_dir() and (file/"index.json").is_file():
            file=file/"index.json"
        if file.is_file():
            inputs[str(file)]=digest(file)
    with (folder/(name+".log")).open("x",encoding="utf8") as out:
        subprocess.run([sys.executable,"-s","-B","-u",*parts],env=dict(os.environ,OPENBLAS_NUM_THREADS="1"),
                       check=True,stdout=out)
    files=[stem.with_suffix(ext) for stem in stems for ext in (".onnx",".check",".npz")]
    if name=="sensor1":
        files=[Path("out/cache/studio/sensor1/index.json")]
    outputs={str(file):digest(file) for file in files}
    with record.open("x",encoding="utf8") as dest:
        json.dump(dict(command=command,inputs=inputs,outputs=outputs),dest,indent=2)
    print(name,"complete",len(outputs),"files verified",flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workflow",choices=WORKFLOWS,default="production")
    p.add_argument("stages",nargs="*")
    p.add_argument("--run",action="store_true")
    args=p.parse_args()
    stages=commands(args.workflow)
    unknown=set(args.stages)-stages.keys()
    if unknown:
        p.error(f"Unknown {args.workflow} stages: {sorted(unknown)}")
    if args.run and not args.stages:
        p.error("Name at least one stage")
    if Path.cwd()!=Path(__file__).resolve().parents[1]:
        p.error("Run in dice-reader")
    for name in args.stages or stages:
        print(name,stages[name],flush=True)
        if args.run:
            if args.workflow=="locator":
                subprocess.run([sys.executable,"-s","-B","-u",*stages[name].split()],
                               env=dict(os.environ,OPENBLAS_NUM_THREADS="1"),check=True)
            else:
                run(name,stages[name])
