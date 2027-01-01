"""Developer packaging and offline smoke test for Dice Reader on Windows."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

PROJECT=Path(__file__).resolve().parents[1]
OUT=PROJECT/"out"
APP=OUT/"DiceReader"
ASSETS=("DiceReader.exe","QUICKSTART.txt","marks.onnx","guard.onnx","shape.onnx",
        "face.onnx","apex.onnx","alternate.onnx","arms.onnx","interior.onnx","small.onnx","oriented.onnx",
        "refine.onnx","token.onnx","sample/roll.png","sample/empty.png",
        "sample/mixed.png","sample/mixed-empty.png","sample/review.png",
        "RollLab/rolllab.json","RollLab/tray.png","RollLab/set0.png","RollLab/set1.png",
        "RollLab/set2.png","RollLab/set3.png")
CAPTURE_ASSETS=tuple(name for name in ASSETS if not name.startswith("RollLab/"))+("locator.onnx",)


def require(ok,message):
    if not ok:
        raise ValueError(message)


def verify_hashes():
    def catalog(name):
        lines=(PROJECT/"checks"/name).read_text(encoding="ascii").splitlines()
        return {path:digest for digest,path in (line.split("  ",1) for line in lines)}

    # Only test harness sources can differ from the published catalog.
    frozen=catalog("release.sha256")
    runner=catalog("runner.sha256")
    checks={f"checks/{p.name}" for p in (PROJECT/"checks").glob("*.cs")}
    require(checks=={f for f in frozen if f.startswith("checks/") and f.endswith(".cs")},
            "Checker source inventory changed")
    require(runner.keys()<=checks,"Only checker sources may have revised digests")
    for relative,expected in frozen.items():
        path=PROJECT/relative
        if relative=="out/DiceReader-Studio-win-x64.zip":
            path=OUT/"releases"/path.name
        digest=sha256(path.read_bytes()).hexdigest()
        require(digest==runner.get(relative,expected),f"Changed file: {relative}")
    print(f"Frozen package, desktop and inputs match. Verified {len(runner)} updated test sources separately.")


def record(path,output):
    # Capture the full shipping allowlist as well as sources which affect
    # the interpretation of the reported numbers. Refuse to erase a record.
    sources=[PROJECT/"build.ps1",PROJECT/"QUICKSTART.txt",*sorted((PROJECT/"desktop").glob("*.cs")),
             *sorted((PROJECT/"checks").glob("*.cs")),PROJECT/"checks/d6_boxes.csv",
             PROJECT/"checks/negative_boxes.csv",PROJECT/"learning/studio_weights.json"]
    paths=[path.resolve(),*[APP/name for name in ASSETS],*sources]
    lines=[f"{sha256(f.read_bytes()).hexdigest()}  {f.relative_to(PROJECT).as_posix()}" for f in paths]
    with output.open("x",encoding="ascii",newline="\n") as f:
        f.write("\n".join(lines)+"\n")


def pack(path,app=APP,*,capture=False):
    assets=CAPTURE_ASSETS if capture else ASSETS
    missing=[name for name in assets if not (app/name).is_file()]
    if missing:
        raise ValueError(f"Build first. Missing {missing}")
    # The output directory can also contain tests, local photos and profiles.
    # Include only known shipping files even when a build folder has been reused.
    path.parent.mkdir(parents=True,exist_ok=True)
    with ZipFile(path,"x",compression=ZIP_DEFLATED) as z:
        for name in assets:
            z.write(app/name,"DiceReader/"+name)


def check(path,app=APP,*,capture=False):
    assets=CAPTURE_ASSETS if capture else ASSETS
    with TemporaryDirectory(dir=OUT,prefix="verify with spaces ") as work:
        tmp=Path(work)
        with ZipFile(path) as z:
            expected=["DiceReader/"+name for name in assets]
            require(sorted(z.namelist())==sorted(expected),"Unexpected package contents")
            for file,name in zip(expected,assets):
                require(z.read(file)==(app/name).read_bytes(),f"Stale packaged file: {name}")
            z.extractall(tmp)
        folder=tmp/"DiceReader"
        exe=folder/"DiceReader.exe"
        def run(code,*args):
            p=subprocess.run([str(exe),*map(str,args)],capture_output=True,cwd=tmp,timeout=45)
            require(p.returncode==code,f"{args} returned {p.returncode} instead of {code}. {p.stderr[-180:]!r}")
        frame=tmp/"sample screen.png"
        run(0,"--preview",frame)
        require(frame.read_bytes()[:8]==b"\x89PNG\r\n\x1a\n","No startup preview")
        empty=folder/"sample/mixed-empty.png"
        roll=folder/"sample/mixed.png"
        out=tmp/"read one.json"
        run(0,"--read",empty,roll,6,out)
        original=out.read_bytes()
        result=json.loads(original)
        expected={"d4":3,"d6":3,"d8":3,"d10":4,"d12":7,"d20":20}
        require(result["total"]==40 and len(result["dice"])==6 and
                {d["dice_type"]:d["value"] for d in result["dice"]}==expected,"Mixed demo changed")
        run(1,"--read",empty,roll,5,out)
        require(out.read_bytes()==original,"Existing result changed")
        for count in (0,13):
            target=tmp/f"invalid-{count}.json"
            run(1,"--read",empty,roll,count,target)
            require(not target.exists(),"Invalid count wrote a result")
        for name,image,count in (("count",roll,5),("empty",empty,1),
                                 ("uncertain",folder/"sample/review.png",6)):
            target=tmp/f"{name}.json"
            run(2,"--read",empty,image,count,target)
            r=json.loads(target.read_bytes())
            require(r["total"] is None,"Unsafe partial total")
            if name=="uncertain":
                require(any(not d["accepted"] and d["value"] is None and d["dice_type"] is None
                            for d in r["dice"]),"Unconfirmed label disclosed")
                require(any(d["dice_type"]=="d10" and d["value"]==10 and d["text"]=="0"
                            for d in r["dice"]),"Lost printed d10 zero")
        if capture:
            auto=tmp/"automatic.json"
            run(0,"--auto-read",roll,auto)
            result=json.loads(auto.read_bytes())
            require(result["total"]==40 and len(result["dice"])==6 and
                    {d["dice_type"]:d["value"] for d in result["dice"]}==expected,"Automatic count changed")
            blank=tmp/"automatic-empty.json"
            run(2,"--auto-read",empty,blank)
            require(json.loads(blank.read_bytes())==dict(total=None,dice=[]),"Empty tray produced dice")
        # Damage only the disposable copy. Partial extractions should fail
        # rather than switch to weaker models without telling the user.
        if capture:
            original_locator=(folder/"locator.onnx").read_bytes()
            (folder/"locator.onnx").write_bytes(original_locator+b"changed")
            run(1,"--auto-read",roll,tmp/"changed.json")
            require(not (tmp/"changed.json").exists(),"Modified locator accepted")
            (folder/"locator.onnx").unlink()
            run(1,"--preview",tmp/"no-locator.png")
            detail=(tmp/"no-locator.png.log").read_text(encoding="utf-8-sig")
            require("locator.onnx" in detail and "incomplete" in detail,"Missing detector diagnosis")
            run(1,"--auto-read",roll,tmp/"no-locator.json")
            require(not (tmp/"no-locator.json").exists(),"Missing detector produced a result")
            (folder/"locator.onnx").write_bytes(original_locator)
        (folder/"arms.onnx").unlink()
        run(1,"--preview",tmp/"missing.png")
        detail=(tmp/"missing.png.log").read_text(encoding="utf-8-sig")
        require("arms.onnx" in detail and "incomplete" in detail,"Missing model diagnosis")
        run(1,"--read",empty,roll,6,tmp/"missing.json")
        require(not (tmp/"missing.json").exists(),"Missing model produced a result")
        if capture:
            for model in folder.glob("*.onnx"):
                if model.name!="marks.onnx":
                    model.unlink()
            run(1,"--preview",tmp/"all-missing.png")
            require("incomplete" in (tmp/"all-missing.png.log").read_text(encoding="utf-8-sig"),
                    "No diagnosis when the mixed models are missing")
            run(1,"--auto-read",roll,tmp/"all-missing.json")
            require(not (tmp/"all-missing.json").exists(),"Incomplete package accepted")
            print("Automatic count, empty tray and all mixed files missing passed")
        print("Startup, all six types, d10 zero, uncertain mark, empty tray, count, overwrite and missing model checks passed")
    print(path.name,path.stat().st_size,"bytes",sha256(path.read_bytes()).hexdigest())


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack",type=Path,help="Build and test a new ZIP from out/DiceReader")
    parser.add_argument("--record",type=Path,help="Write a fresh digest list after packing and verifying")
    args=parser.parse_args()
    if args.record and not args.pack:
        parser.error("Use --record with --pack")
    if args.pack:
        pack(args.pack)
    else:
        verify_hashes()
    check(args.pack or OUT/"releases/DiceReader-Studio-win-x64.zip")
    if args.record:
        record(args.pack,args.record)
