"""Package unchanged demo PNG pairs. No model, executable or physical photos in this ZIP.

From dice-reader use evaluation/package_tabletop_trials.py out/TrayPack --pack out/Trays.zip.
--verify reconstructs every byte of the kit from the recorded inputs.
--replay also reads both packaged PNGs of each trial with a fresh Windows process.
"""
import argparse
from collections import Counter
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED, ZIP_STORED

from evaluate_checkpoint import DATA, ROOT, LAB
from replay_releases import load, key, run, classify, require, digest
from build_preview_gallery import dimensions
from compare_camera_angles import PACKAGE, ANGLES

AFTER = LAB/"deployed/after"
OUT = LAB/"angle"
ALL = {(f"d{s}",v) for s in (4,6,8,10,12,20) for v in range(1,s+1)}
TITLE = "Tabletop trials"
HELP = """TABLETOP TRIALS   /   Dice Reader Studio

Extract this whole folder. Open Start.html in a browser and choose a trial.
The page is an offline answer key. It cannot access your camera or run the
reader. The two input images in each folder have no annotations.

In DiceReader.exe select Mixed dice. Enter the count given on the page.
Select Open empty tray and choose empty.png in that trial's folder.
Choose Open roll and select roll.png from the same folder.
Then select Reveal answers in the browser to check every die.

Some trials have more than one view. Each has its own matching reference.
Switching between them preserves the actual results. The references are
specific to their views. Always open the new empty tray first.

Every example is synthetic. The images are selected for variety and include
mistakes and withheld results. Use them to inspect behavior, not to measure
accuracy. The reader was run on Windows with the Studio model files, a
reference and the expected count. A d10 marked 0 scores 10.
"""


@lru_cache(maxsize=None)
def source(group):
    root = OUT if group.startswith("tilt") else AFTER
    src,rows = load(group)
    info = json.loads((root/(group+".json")).read_text())
    require(info["archive"]==digest(PACKAGE) and info["manifest"]==digest(src/"scenes.jsonl"),
            "Mismatched model or truth")
    return src,root,info,{key(r):r for r in rows if r["dice"]}


def cases(eleven=True):
    # The twelve-die set is selected for score coverage. The three final cases
    # deliberately include an unresolved result and two different wrong totals.
    def single(title,group,stem):
        return title,[(group,stem,"Original")]
    names = ["Single die","Two dice","Three dice","Four dice","Five dice"]
    for i,title in enumerate(names):
        yield single(title,"blind",f"onyx_tray_{i:04d}")
    yield single("One of each","clean","pad_tray_0005")
    yield single("Seven on wood","blind","walnut_tray_0072")
    yield single("Eight on wood","blind","walnut_tray_0073")
    yield single("Nine on wool","blind","wool_tray_0074")
    yield single("Ten on onyx","blind","onyx_tray_0075")
    if eleven:
        yield single("Eleven dice","eleven",sorted(source("eleven")[3])[0])
    for idx,name in enumerate(("ashwood_0019","baize_0001","granite_0007","storm_0001",
                               "storm_0005","ashwood_0003","ashwood_0007","ashwood_0023","storm_0009")):
        surface,n=name.split("_")
        yield single("Two of each · "+chr(65+idx),"dozen",surface+"_tray_"+n)
    yield single("Stylized print","blind","onyx_tray_0010")
    yield single("Red on green","dozen","baize_tray_0013")
    yield "Camera noise",[("blind","wool_tray_0022","Original"),("blindcam","wool_tray_0022","Simulated")]
    yield "Tilt the camera",[("tilt"+a,"roll_008",str(int(a))+"°") for a in ANGLES]


def kit(eleven=True):
    files = {}
    trials = []
    records = []
    coverage = set()
    raw_inputs = []
    counts = set()
    for pos,(title,views) in enumerate(cases(eleven),1):
        trial = dict(title=title,shots=[])
        signature = None
        for i,(group,stem,name) in enumerate(views,1):
            src,root,meta,rows = source(group)
            row = rows[stem]
            answer = json.loads((root/group/(stem+".json")).read_text(encoding="utf-8-sig"))
            score = classify(row,answer)
            n = len(row["dice"])
            counts.add(n)
            current = [(d["dice_type"],d["value"],d["style"]) for d in row["dice"]]
            require(signature is None or signature==current,"View changes a result")
            signature = current
            for d,s in zip(row["dice"],score["items"]):
                s.update(box=d["die_xywh"],mark=d["mark_xywh"])
                if score["state"]=="exact":
                    coverage.add((d["dice_type"],d["value"]))
            trial["total"] = sum(d["value"] for d in row["dice"])
            folder = f"trays/{pos:02d}"+(chr(64+i) if len(views)>1 else "")+f"_{n:02d}_dice/"
            for k,f in (("file","roll.png"),("empty_file","empty.png")):
                path = src/row[k]
                b = path.read_bytes()
                require(meta["images"][row[k]]==sha256(b).hexdigest(),"Source pixels changed")
                require(dimensions(path)==[answer["width"],answer["height"]],"Dimensions changed")
                require(folder+f not in files,"Duplicate tray")
                files[folder+f] = b
            score.update(file=folder+"roll.png",empty=folder+"empty.png",total=answer["total"],
                         width=answer["width"],height=answer["height"],title=name)
            trial["shots"].append(score)
            raw_inputs.append((folder,n,row,answer))
            records.append(dict(index=pos,view=i,folder=folder,n=n,group=group,source=row["file"],
                                truth=trial["total"],decision=answer["total"],verdict=score["state"]))
        trials.append(trial)
    require(coverage==ALL,"Missing exact face coverage")
    require(counts==set(range(1,13))-({11} if not eleven else set()),"Missing counts")
    template = Path(__file__).with_name("compare_camera_angles.html").read_text(encoding="utf8")
    require(template.count("/*SCENES*/[]")==1,"Template marker changed")
    data = json.dumps(trials,allow_nan=False,separators=(",",":")).replace("<",r"\u003c")
    files["Start.html"] = template.replace("/*SCENES*/[]",data).encode("utf8")
    files["Read me.txt"] = HELP.replace("\n","\r\n").encode("utf8")
    manifest = dict(release=digest(PACKAGE),images={k:sha256(v).hexdigest() for k,v in files.items() if k.endswith(".png")},
                    trials=records)
    files["checks.json"] = json.dumps(manifest,indent=2).encode("utf8")
    print(len(trials),"trials,",len(records),"image pairs,",len(coverage),"scores covered",
          Counter(r["verdict"] for r in records),flush=True)
    return files,raw_inputs


def verify_reads(records,folder):
    # The app runs with only the two clean PNGs and the count as input.
    with TemporaryDirectory(dir=LAB,prefix="demo test ") as root:
        root = Path(root).resolve()
        exe = root/"DiceReader/DiceReader.exe"
        with ZipFile(PACKAGE) as package:
            require(all((root/name).resolve().is_relative_to(exe.parent) for name in package.namelist()),
                    "Unexpected release entry")
            package.extractall(root)
        for j,(prefix,n,row,previous) in enumerate(records):
            tray = (folder/prefix).resolve()
            dest = root/(str(j)+".json")
            p = subprocess.run([exe,"--read",tray/"empty.png",tray/"roll.png",str(n),dest],timeout=90,
                               cwd=exe.parent,capture_output=True)
            answer = json.loads(dest.read_text(encoding="utf-8-sig"))
            require(p.returncode==(0 if answer["total"] is not None else 2),"Unexpected exit code")
            require(classify(row,answer)==classify(row,previous) and previous["total"]==answer["total"],
                    "Packaged example no longer matches the key")
        print(len(records),"Windows readings verified against the answer key")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    p.add_argument("--pack",type=Path)
    p.add_argument("--verify",action="store_true")
    p.add_argument("--replay",action="store_true")
    p.add_argument("--without-eleven",action="store_true",help="Preview before the separate eleven-die batch")
    args = p.parse_args()
    require(Path.cwd()==ROOT,"Run from dice-reader")
    for a in ANGLES:
        DATA["tilt"+a]="studio-angle/"+a
    if not args.without_eleven:
        DATA["eleven"]="studio-eleven"
        run("eleven",AFTER,PACKAGE,args.verify)
    files,records = kit(not args.without_eleven)
    if not args.verify:
        args.folder.mkdir(parents=True,exist_ok=False)
        for name,b in files.items():
            target = args.folder/name
            target.parent.mkdir(parents=True,exist_ok=True)
            with target.open("xb") as out:
                out.write(b)
    require({p.relative_to(args.folder).as_posix() for p in args.folder.rglob("*") if p.is_file()}==files.keys(),
            "Unexpected package contents")
    for name,b in files.items():
        require((args.folder/name).read_bytes()==b,"Changed demo file "+name)
    if args.pack:
        if not args.verify:
            with ZipFile(args.pack,"x") as z:
                for name,b in sorted(files.items()):
                    z.writestr(TITLE+"/"+name,b,compress_type=ZIP_STORED if name.endswith(".png") else ZIP_DEFLATED)
        with ZipFile(args.pack) as z:
            require(sorted(z.namelist())==sorted(TITLE+"/"+name for name in files),"Unexpected ZIP entry")
            for name,b in files.items():
                require(z.read(TITLE+"/"+name)==b,"Changed ZIP content")
        print("Verified",args.pack,args.pack.stat().st_size,"bytes",digest(args.pack))
    if args.replay:
        verify_reads(records,args.folder)


if __name__=="__main__":
    main()
