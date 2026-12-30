"""Print or run a stage of the local polyhedral experiment, from dice-reader/."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
BLENDER=Path("C:/Program Files/Blender Foundation/Blender 5.0/blender.exe")
RENDERS={
    "train":"--styles citrus,pearl,orchid,ruby,amber,ivory --rigs mat,felt,hide --poses 5 --trays 36 --samples 18 --seed 17381 --split train",
    "dev":"--styles lime,ivory,pearl --rigs mat,hide,felt --poses 2 --trays 24 --samples 20 --seed 77417 --split dev",
    "examples":"--styles ruby,citrus,ivory,pearl,amber,orchid --rigs mat,hide --all-types --poses 0 --trays 14 --samples 48 --seed 55390 --split dev",
    "variants":"--styles citrus,pearl,orchid,ruby,ivory,amber --rigs gray,hide,mat,slate --diverse --poses 3 --trays 12 --samples 15 --seed 81472 --split train",
    "variants2":"--styles citrus,pearl,orchid,ruby,ivory,amber --rigs slate,gray,felt --diverse --poses 3 --trays 12 --samples 15 --seed 42013 --split train",
    "cal":"--calibrated --rigs black,grain,mat --poses 3 --trays 32 --samples 18 --seed 53147 --split train",
    "cal-dev":"--calibrated --rigs black,woven --poses 1 --trays 18 --samples 20 --seed 7804 --split dev",
    "test":"--styles ocean,ivory,ruby,citrus --rigs mat,felt,hide,wood --poses 2 --trays 30 --samples 24 --seed 92851 --split test",
    "analogue":"--calibrated --rigs black,grain --poses 1 --trays 24 --samples 22 --seed 63857 --split test",
    **{"neighbors-"+layout:f"--layout {layout} --styles ocean,ruby,pearl --rigs wood --poses 1 --trays 18 --samples 24 --seed 82157 --all-types --split test"
       for layout in ("standard","reflected","scrambled")},
}
MODELS=[
    "token out/checkpoints/poly/letters --steps 4300 --batch 96 --seed 725 --report 400",
    "shape out/checkpoints/poly/shape1 --dataset out/cache/poly/train --dev out/cache/poly/dev --steps 8000 --batch 64 --seed 3642 --report 400",
    "token out/checkpoints/poly/mark1 --dataset out/cache/poly/train --dev out/cache/poly/dev --start out/checkpoints/poly/letters.npz --steps 9500 --batch 96 --lr .0013 --seed 4824 --report 500",
    "refine out/checkpoints/poly/refine1 --dataset out/cache/poly/train --dev out/cache/poly/dev --steps 7200 --batch 48 --seed 7284 --lr .0018 --report 400",
    "token out/checkpoints/poly/mark2 --start out/checkpoints/poly/mark1.npz --lr .00085 --steps 9900 --batch 96 --seed 9384 --glyph-ratio .12 --dataset out/cache/poly/train --extra out/cache/poly/variants out/cache/poly/variants2 out/cache/poly/trays --dev out/cache/poly/dev --robust --report 500",
    "shape out/checkpoints/poly/shape2 --start out/checkpoints/poly/shape1.npz --lr .0010 --steps 7200 --batch 64 --seed 2738 --dataset out/cache/poly/train --extra out/cache/poly/variants out/cache/poly/variants2 out/cache/poly/trays --dev out/cache/poly/dev --robust --report 500",
    "refine out/checkpoints/poly/refine2 --start out/checkpoints/poly/refine1.npz --lr .0010 --steps 8200 --batch 48 --seed 1481 --dataset out/cache/poly/train --extra out/cache/poly/variants out/cache/poly/variants2 out/cache/poly/trays --dev out/cache/poly/dev --robust --report 500",
    "shape out/checkpoints/poly/hard1 --start out/checkpoints/poly/shape1.npz --dataset out/cache/poly/train --extra out/cache/poly/variants out/cache/poly/variants2 out/cache/poly/trays --negatives out/cache/poly/negatives --negative-ratio .19 --steps 1450 --lr .0005 --batch 48 --seed 7928 --report 250 --robust",
    "token out/checkpoints/poly/wide1 --wide --start out/checkpoints/poly/mark1.npz --dataset out/cache/poly/train --extra out/cache/poly/variants out/cache/poly/variants2 out/cache/poly/trays --dev out/cache/poly/dev --lr .0011 --steps 9000 --batch 80 --seed 13521 --glyph-ratio .06 --report 500 --robust",
    "token out/checkpoints/poly/wide3 --wide --start out/checkpoints/poly/wide1.npz --lr .0008 --steps 5400 --batch 80 --seed 4716 --glyph-ratio .06",
    "shape out/checkpoints/poly/hard3 --start out/checkpoints/poly/hard1.npz --dataset out/cache/poly/train --extra out/cache/poly/variants out/cache/poly/variants2 out/cache/poly/trays out/cache/poly/cal --negatives out/cache/poly/negatives --negative-ratio .14 --lr .00043 --batch 48 --seed 9523 --report 500 --steps 2400 --robust",
    "shape out/checkpoints/poly/shape3 --start out/checkpoints/poly/shape1.npz --lr .00065 --steps 5200 --batch 64 --seed 3851",
    "refine out/checkpoints/poly/refine3 --start out/checkpoints/poly/refine2.npz --lr .00060 --steps 4800 --batch 48 --seed 11845",
    "token out/checkpoints/poly/mark3 --start out/checkpoints/poly/mark2.npz --lr .00075 --steps 6200 --batch 96 --glyph-ratio .10 --seed 4102",
]
CAL_ARGS=" --dataset out/cache/poly/train --extra out/cache/poly/variants out/cache/poly/variants2 out/cache/poly/trays out/cache/poly/cal --dev out/cache/poly/dev --extra-dev out/cache/poly/cal-dev --report 400 --robust"


def stages():
    py=[sys.executable,"-s","-B","-u"]
    blender=[str(BLENDER),"--background","--factory-startup","--python-exit-code","1","--python"]
    def render_path(key):
        train=key.startswith("negatives") or "--split train" in RENDERS.get(key,"")
        return "../render-review/"+("datasets/" if train else "")+"poly-"+key
    for key,options in RENDERS.items():
        yield "render-"+key,blender+["../blender-dice/renderer/render_polyhedra.py","--","--out",render_path(key)]+options.split()
    yield "negative-objects",blender+["../blender-dice/renderer/render_distractors.py","--","--out",render_path("negatives"),"--samples","10","--splits","train"]
    yield "challenges",blender+["../blender-dice/renderer/render_distractors.py","--","--out",render_path("challenge"),"--samples","12","--cpu"]
    yield "checks",["powershell.exe","-NoProfile","-ExecutionPolicy","RemoteSigned","-File","build.ps1","-ChecksOnly"]
    yield "sensors",py+["evaluation/simulate_camera_frames.py",render_path("dev"),render_path("sensor")]
    for key in ("train","dev","variants","variants2","cal","cal-dev"):
        split="dev" if key.endswith("dev") else "train"
        yield "pack-"+key,py+["learning/poly_data.py",render_path(key),"out/cache/poly/"+key,"--split",split]
    pack=py+["learning/pack_regions.py"]
    yield "pack-trays",pack+["out/cache/poly/trays","--trays",render_path("train"),render_path("variants")]
    yield "pack-photos",pack+["out/cache/poly/real","--d6","../dice-image-set/real-images/d6"]
    yield "negative-boxes",["out/Check.exe","hard",render_path("negatives/train"),"out/cache/poly/negatives.csv"]
    yield "pack-negatives",pack+["out/cache/poly/negatives","--negatives",render_path("negatives/train"),"out/cache/poly/negatives.csv"]
    # Proposals initially came from an earlier detection revision. A fresh
    # mining pass may not recover exactly the same hard examples.
    yield "pack-recorded",pack+["out/cache/poly/negatives","--negatives",render_path("negatives/train"),"checks/negative_boxes.csv"]
    for options in MODELS:
        name=Path(options.split()[1]).name
        if name in ("shape3","refine3","mark3","wide3"):
            options+=CAL_ARGS
        yield name,py+["learning/train_mixed.py"]+options.split()
    for kind in ("shape","token"):
        yield "fold-"+kind,py+["learning/adapt_d6_photos.py",kind,"out/checkpoints/poly/adapt"]
    bases="--shape out/checkpoints/poly/shape3 --token out/checkpoints/poly/mark3 --refine out/checkpoints/poly/refine3".split()
    sources="out/cache/poly/train out/cache/poly/variants out/cache/poly/variants2 out/cache/poly/cal".split()
    for kind in ("shape","token","score"):
        cmd=py+["learning/adapt_d6_photos.py",kind,"out/checkpoints/poly/adapt3"]+bases+["--datasets",*sources]
        if kind=="score":
            cmd+=["--production","--guard","out/checkpoints/poly/hard3","--name","release"]
        yield "fold3-"+kind,cmd
    for kind,settings in (
        ("shape","--start out/checkpoints/poly/shape3.npz --lr .00036 --batch 48 --seed 4004 --steps 640 --report 640"),
        ("token","--start out/checkpoints/poly/mark3.npz --lr .00042 --batch 64 --seed 3086 --steps 780 --report 780 --glyph-ratio .14"),
    ):
        yield kind+"-control",py+["learning/train_mixed.py",kind,"out/checkpoints/poly/"+kind+"-control"]+settings.split()+[
            "--dataset",sources[0],"--extra",*sources[1:]]
    yield "context",py+["learning/train_mixed.py"]+(
        "token out/checkpoints/poly/context --start out/checkpoints/poly/mark3.npz --context --lr .00060 --steps 3600 --batch 80 "
        "--glyph-ratio .06 --seed 15767"+CAL_ARGS).split()
    shell=["powershell.exe","-NoProfile","-ExecutionPolicy","RemoteSigned","-File"]
    yield "marks",py+["learning/train_d6_marks.py","--data","mixed","--out","out/checkpoints/d6/marks.npz"]
    yield "export-marks",py+["learning/export_onnx.py","out/checkpoints/d6/marks.npz","--output-dir","out"]
    yield "stage",shell+["learning/stage_poly.ps1"]
    yield "desktop",shell+["build.ps1"]
    yield "regression",["out/Check.exe","test"]
    yield "stream",["out/Check.exe","sequence"]
    yield "perf",["out/Check.exe","perf"]
    flags=["--production","--refine=out/refine.onnx","--guard=out/guard.onnx"]
    for name,shape,token in (("control","shape-control","token-control"),("render","shape3","mark3")):
        yield "real-"+name,["out/Check.exe","poly",f"out/checkpoints/poly/{shape}.onnx",f"out/checkpoints/poly/{token}.onnx",
                           "real","out/evaluations/poly/release-"+name+"-real",*flags]
    for name,batch,subset in (
        ("dev","dev",""),("cal","cal-dev",""),("sensor","sensor","trays"),("ex","examples","trays"),
        ("ch-dev","challenge/dev","challenge"),("test","test",""),("analogue","analogue",""),
        ("standard","neighbors-standard",""),("reflected","neighbors-reflected",""),
        ("scrambled","neighbors-scrambled",""),("challenge","challenge/test","challenge"),
    ):
        yield "read-"+name,["out/Check.exe","poly","out/shape.onnx","out/token.onnx",render_path(batch),
                             "out/evaluations/poly/release-"+name,*subset.split(),*flags]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=dict(stages())
    parser.add_argument("steps",nargs="*",help="Stage names, run in the order given")
    parser.add_argument("--run",action="store_true",help="Execute the selected stages. Omit to print commands.")
    args=parser.parse_args()
    if args.run and not args.steps:
        parser.error("Name the stages to run")
    if set(args.steps)-commands.keys():
        parser.error("Unknown stage. Run without arguments for the list.")
    for name in args.steps or commands:
        command=commands[name]
        print(name,subprocess.list2cmdline(command),flush=True)
        if args.run:
            for folder in ("cache","checkpoints","evaluations"):
                (ROOT/"out"/folder/"poly").mkdir(parents=True,exist_ok=True)
            subprocess.run(command,cwd=ROOT,env=dict(os.environ,OPENBLAS_NUM_THREADS="1"),check=True)


if __name__=="__main__":
    main()
