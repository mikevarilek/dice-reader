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
    "token out/poly/letters --steps 4300 --batch 96 --seed 725 --report 400",
    "shape out/poly/shape1 --dataset out/poly/train --dev out/poly/dev --steps 8000 --batch 64 --seed 3642 --report 400",
    "token out/poly/mark1 --dataset out/poly/train --dev out/poly/dev --start out/poly/letters.npz --steps 9500 --batch 96 --lr .0013 --seed 4824 --report 500",
    "refine out/poly/refine1 --dataset out/poly/train --dev out/poly/dev --steps 7200 --batch 48 --seed 7284 --lr .0018 --report 400",
    "token out/poly/mark2 --start out/poly/mark1.npz --lr .00085 --steps 9900 --batch 96 --seed 9384 --glyph-ratio .12 --dataset out/poly/train --extra out/poly/variants out/poly/variants2 out/poly/trays --dev out/poly/dev --robust --report 500",
    "shape out/poly/shape2 --start out/poly/shape1.npz --lr .0010 --steps 7200 --batch 64 --seed 2738 --dataset out/poly/train --extra out/poly/variants out/poly/variants2 out/poly/trays --dev out/poly/dev --robust --report 500",
    "refine out/poly/refine2 --start out/poly/refine1.npz --lr .0010 --steps 8200 --batch 48 --seed 1481 --dataset out/poly/train --extra out/poly/variants out/poly/variants2 out/poly/trays --dev out/poly/dev --robust --report 500",
    "shape out/poly/hard1 --start out/poly/shape1.npz --dataset out/poly/train --extra out/poly/variants out/poly/variants2 out/poly/trays --negatives out/poly/negatives --negative-ratio .19 --steps 1450 --lr .0005 --batch 48 --seed 7928 --report 250 --robust",
    "token out/poly/wide1 --wide --start out/poly/mark1.npz --dataset out/poly/train --extra out/poly/variants out/poly/variants2 out/poly/trays --dev out/poly/dev --lr .0011 --steps 9000 --batch 80 --seed 13521 --glyph-ratio .06 --report 500 --robust",
    "token out/poly/wide3 --wide --start out/poly/wide1.npz --lr .0008 --steps 5400 --batch 80 --seed 4716 --glyph-ratio .06",
    "shape out/poly/hard3 --start out/poly/hard1.npz --dataset out/poly/train --extra out/poly/variants out/poly/variants2 out/poly/trays out/poly/cal --negatives out/poly/negatives --negative-ratio .14 --lr .00043 --batch 48 --seed 9523 --report 500 --steps 2400 --robust",
    "shape out/poly/shape3 --start out/poly/shape1.npz --lr .00065 --steps 5200 --batch 64 --seed 3851",
    "refine out/poly/refine3 --start out/poly/refine2.npz --lr .00060 --steps 4800 --batch 48 --seed 11845",
    "token out/poly/mark3 --start out/poly/mark2.npz --lr .00075 --steps 6200 --batch 96 --glyph-ratio .10 --seed 4102",
]
CAL_ARGS=" --dataset out/poly/train --extra out/poly/variants out/poly/variants2 out/poly/trays out/poly/cal --dev out/poly/dev --extra-dev out/poly/cal-dev --report 400 --robust"


def stages():
    py=[sys.executable,"-s","-B","-u"]
    blender=[str(BLENDER),"--background","--factory-startup","--python-exit-code","1","--python"]
    loc="../render-review/poly-"
    for key,options in RENDERS.items():
        yield "render-"+key,blender+["../blender-dice/renderer/render_polyhedra.py","--","--out",loc+key]+options.split()
    yield "negative-objects",blender+["../blender-dice/renderer/render_distractors.py","--","--out",loc+"negatives","--samples","10","--splits","train"]
    yield "challenges",blender+["../blender-dice/renderer/render_distractors.py","--","--out",loc+"challenge","--samples","12","--cpu"]
    yield "checks",["powershell.exe","-NoProfile","-ExecutionPolicy","RemoteSigned","-File","build.ps1","-ChecksOnly"]
    yield "sensors",py+["learning/simulate_webcam.py",loc+"dev",loc+"sensor"]
    for key in ("train","dev","variants","variants2","cal","cal-dev"):
        split="dev" if key.endswith("dev") else "train"
        yield "pack-"+key,py+["learning/poly_data.py",loc+key,"out/poly/"+key,"--split",split]
    pack=py+["learning/pack_regions.py"]
    yield "pack-trays",pack+["out/poly/trays","--trays",loc+"train",loc+"variants"]
    yield "pack-photos",pack+["out/poly/real","--d6","../dice-image-set/real-images/d6"]
    yield "negative-boxes",["out/Check.exe","hard",loc+"negatives/train","out/poly/negatives.csv"]
    yield "pack-negatives",pack+["out/poly/negatives","--negatives",loc+"negatives/train","out/poly/negatives.csv"]
    # Proposals initially came from an earlier detection revision. A fresh
    # mining pass may not recover exactly the same hard examples.
    yield "pack-recorded",pack+["out/poly/negatives","--negatives",loc+"negatives/train","checks/negative_boxes.csv"]
    for options in MODELS:
        name=Path(options.split()[1]).name
        if name in ("shape3","refine3","mark3","wide3"):
            options+=CAL_ARGS
        yield name,py+["learning/train_mixed.py"]+options.split()
    for kind in ("shape","token"):
        yield "fold-"+kind,py+["learning/adapt_d6_photos.py",kind,"out/poly/adapt"]
    bases="--shape out/poly/shape3 --token out/poly/mark3 --refine out/poly/refine3".split()
    sources="out/poly/train out/poly/variants out/poly/variants2 out/poly/cal".split()
    for kind in ("shape","token","score"):
        cmd=py+["learning/adapt_d6_photos.py",kind,"out/poly/adapt3"]+bases+["--datasets",*sources]
        if kind=="score":
            cmd+=["--production","--guard","out/poly/hard3","--name","release"]
        yield "fold3-"+kind,cmd
    for kind,settings in (
        ("shape","--start out/poly/shape3.npz --lr .00036 --batch 48 --seed 4004 --steps 640 --report 640"),
        ("token","--start out/poly/mark3.npz --lr .00042 --batch 64 --seed 3086 --steps 780 --report 780 --glyph-ratio .14"),
    ):
        yield kind+"-control",py+["learning/train_mixed.py",kind,"out/poly/"+kind+"-control"]+settings.split()+[
            "--dataset",sources[0],"--extra",*sources[1:]]
    yield "context",py+["learning/train_mixed.py"]+(
        "token out/poly/context --start out/poly/mark3.npz --context --lr .00060 --steps 3600 --batch 80 "
        "--glyph-ratio .06 --seed 15767"+CAL_ARGS).split()
    shell=["powershell.exe","-NoProfile","-ExecutionPolicy","RemoteSigned","-File"]
    yield "marks",py+["learning/train_d6_marks.py","--data","mixed","--out","out/marks.npz"]
    yield "export-marks",py+["learning/export_onnx.py","out/marks.npz"]
    yield "stage",shell+["learning/stage_poly.ps1"]
    yield "desktop",shell+["build.ps1"]
    yield "regression",["out/Check.exe","test"]
    yield "stream",["out/Check.exe","sequence"]
    yield "perf",["out/Check.exe","perf"]
    flags=["--production","--refine=out/refine.onnx","--guard=out/guard.onnx"]
    for name,shape,token in (("control","shape-control","token-control"),("render","shape3","mark3")):
        yield "real-"+name,["out/Check.exe","poly",f"out/poly/{shape}.onnx",f"out/poly/{token}.onnx",
                           "real","out/poly/release-"+name+"-real",*flags]
    for name,batch,subset in (
        ("dev","dev",""),("cal","cal-dev",""),("sensor","sensor","trays"),("ex","examples","trays"),
        ("ch-dev","challenge/dev","challenge"),("test","test",""),("analogue","analogue",""),
        ("standard","neighbors-standard",""),("reflected","neighbors-reflected",""),
        ("scrambled","neighbors-scrambled",""),("challenge","challenge/test","challenge"),
    ):
        yield "read-"+name,["out/Check.exe","poly","out/shape.onnx","out/token.onnx",loc+batch,
                             "out/poly/release-"+name,*subset.split(),*flags]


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
            (ROOT/"out/poly").mkdir(parents=True,exist_ok=True)
            subprocess.run(command,cwd=ROOT,env=dict(os.environ,OPENBLAS_NUM_THREADS="1"),check=True)


if __name__=="__main__":
    main()
