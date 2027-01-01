"""Paired resolution sweep on the reserved 96 large synthetic rolls.

The only variable is pixel sampling. Use identical images and empty plates
resampled with the same filter, preserving the field of view and aspect ratio.
No output from this script belongs in training.
"""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import statistics
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from PIL import Image
from replay_releases import load, require, key, digest, classify
from build_preview_gallery import dimensions
from evaluate_checkpoint import RENDER, ROOT, LAB

OUT=LAB/"sizes"
PLATES=RENDER/"studio-sizes"
PACKAGE=ROOT/"out/releases/DiceReader-Studio-win-x64.zip"
LEVELS=(960,720,480,360,240)


def make_plate(source,path,height,verify):
    with Image.open(source) as full:
        require(full.size==(1440,960),"Unexpected original dimensions")
        small=full.convert("RGB").resize((height*3//2,height),Image.Resampling.LANCZOS)
        if path.exists():
            with Image.open(path) as found:
                require(found.size==small.size and found.tobytes()==small.tobytes(),"Plate changed")
        else:
            require(not verify,"Missing plate")
            path.parent.mkdir(exist_ok=True,parents=True)
            small.save(path,compress_level=2)


def plate(base,name,height):
    return base/name if height==960 else PLATES/str(height)/Path(name).name


def resize(row,height):
    factor=height/960
    return dict(row,dice=[dict(d,die_xywh=[a*factor for a in d["die_xywh"]],
                               mark_xywh=[a*factor for a in d["mark_xywh"]]) for d in row["dice"]])


def source_record(src,rows):
    files=sorted({r[k] for r in rows for k in ("file","empty_file")})
    return dict(archive=digest(PACKAGE),manifest=digest(src/"scenes.jsonl"),
                images={name:digest(src/name) for name in files})


def run(src,rows,exe,verify,levels):
    for height in levels:
        if height==960:
            require(source_record(src,rows)==json.loads((LAB/"deployed/after/dozen.json").read_text()),
                    "Dozen replay input mismatch")
            continue
        folder=OUT/str(height)
        folder.mkdir(parents=True,exist_ok=True)
        for j,row in enumerate(rows):
            image=plate(src,row["file"],height)
            empty=plate(src,row["empty_file"],height)
            make_plate(src/row["file"],image,height,verify)
            if not empty.exists():
                make_plate(src/row["empty_file"],empty,height,verify)
            dest=(folder/(key(row)+".json")).resolve()
            code=None
            if not dest.exists():
                require(not verify,"Missing app result")
                args=[exe,"--read",empty.resolve(),image.resolve(),str(max(1,len(row["dice"]))),dest]
                cmd=subprocess.run(args,timeout=90,capture_output=True,cwd=exe.parent)
                code=cmd.returncode
                require(code in (0,2),f"App error {code} on {image.name}")
            out=json.loads(dest.read_text(encoding="utf-8-sig"))
            require([out["width"],out["height"]]==dimensions(image)==dimensions(empty),"Bad dimensions")
            require(code is None or code==(0 if out["total"] is not None else 2),"Wrong exit code")
            classify(resize(row,height),out)
            if (j+1)%25==0:
                print(height,j+1,"of",len(rows),flush=True)


def analyze(src,rows):
    rolls=[]
    details=[]
    view=[]
    for row in rows:
        case=dict(file=Path(row["file"]).name,rig=row["rig"],n=len(row["dice"]),levels=[])
        for height in LEVELS:
            folder=LAB/"deployed/after/dozen" if height==960 else OUT/str(height)
            answer=json.loads((folder/(key(row)+".json")).read_text(encoding="utf-8-sig"))
            truth=resize(row,height)
            score=classify(truth,answer)
            png=plate(src,row["file"],height)
            require(dimensions(png)==[answer["width"],answer["height"]],"Different image")
            record=dict(file=case["file"],rig=case["rig"],n=case["n"],height=height,
                        state=score["state"],extra=score["extra"],expected=sum(d["value"] for d in truth["dice"]),
                        total=answer["total"])
            rolls.append(record)
            items=[]
            for j,(d,result) in enumerate(zip(truth["dice"],score["items"])):
                body=max(d["die_xywh"][2:])
                mark=max(d["mark_xywh"][2:])
                details.append(dict(file=case["file"],n=case["n"],height=height,slot=j+1,body=round(body,1),
                                    mark=round(mark,1),**result))
                items.append(dict(box=[round(t,2) for t in d["die_xywh"]],mark=round(mark),**result))
            case["levels"].append(dict(state=score["state"],total=answer["total"],status=answer["status"],
                                       expected=record["expected"],items=items,extra=score["extra"],
                                       path=png.relative_to(RENDER).as_posix()))
        if case["n"]:
            view.append(case)
    require(len(view)==96 and len(details)==864*len(LEVELS),"Missing rolls")
    for name,records in (("rolls",rolls),("dice",details)):
        with (OUT/(name+".csv")).open("w",newline="",encoding="utf8") as output:
            writer=csv.DictWriter(output,fieldnames=list(records[0]))
            writer.writeheader()
            writer.writerows(records)
    result=[]
    for h in LEVELS:
        dice=[d for d in details if d["height"]==h]
        summary=dict(height=h,body=round(statistics.median(d["body"] for d in dice)),
                     mark=round(statistics.median(d["mark"] for d in dice)),
                     dice=Counter(d["state"] for d in dice))
        for n in (0,6,12):
            summary[str(n)]=Counter(d["state"] for d in rolls if d["height"]==h and d["n"]==n)
        result.append(summary)
        print(h,summary)
    (OUT/"summary.json").write_text(json.dumps(result,indent=2))
    template=Path(__file__).with_suffix(".html").read_text(encoding="utf8")
    content=json.dumps(dict(cases=view,stats=result),separators=(",",":"),allow_nan=False)
    require(template.count("/*RESULTS*/{}")==1,"Template changed")
    (RENDER/"studio-camera.html").write_text(template.replace("/*RESULTS*/{}",content.replace("<","\\u003c")),encoding="utf8")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--verify",action="store_true",help="Check saved images and rebuild the report only")
    p.add_argument("--downsample-only",action="store_true",help="Prepare paired views during the original-size replay")
    args=p.parse_args()
    require(Path.cwd()==ROOT,"Run in dice-reader")
    src,rows=load("dozen")
    OUT.mkdir(exist_ok=True,parents=True)
    metadata=source_record(src,rows)
    info=OUT/"record.json"
    if info.exists():
        require(json.loads(info.read_text())==metadata,"Different package or originals")
    else:
        require(not args.verify and not any(OUT.iterdir()) and not PLATES.exists(),"Use fresh output folders")
        info.write_text(json.dumps(metadata,indent=2))
    with TemporaryDirectory(dir=LAB,prefix="paired sizes ") as work:
        exe=Path(work).resolve()/"DiceReader/DiceReader.exe"
        if not args.verify:
            with ZipFile(PACKAGE) as z:
                require(all((Path(work)/name).resolve().is_relative_to(exe.parent) for name in z.namelist()),
                        "Unexpected package member")
                z.extractall(work)
        run(src,rows,exe,args.verify,LEVELS[1:] if args.downsample_only else LEVELS)
    if not args.downsample_only:
        analyze(src,rows)


if __name__=="__main__":
    main()
