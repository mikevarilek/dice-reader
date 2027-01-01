"""Build a reviewed offline preview, explicitly promote it or restore a retained version."""
import argparse
from pathlib import Path
import shutil
import sys

import build_capture as build
from verify_release import OUT, PROJECT
sys.path.insert(0,str(PROJECT/"learning"))
from model_files import RUNNER, digest, model_hashes
from trial_lineage import verify_trial
from capture_policy import DATA
from review_jobs import save_json
from review_labels import valid_name
from review_captures import require, read_json


def files(folder):
    return {p.relative_to(folder).as_posix():digest(p) for p in sorted(folder.rglob("*")) if p.is_file()
            and p!=folder/"package.json"}


def preview(root,models,manifest,dest):
    record=verify_trial(root,models,manifest)
    require(record["installed"]==model_hashes(build.APP),"Installed baseline changed")
    build.build(OUT/"releases/DiceReader-Studio-win-x64.zip",None,preview=dest,candidate=models)
    app=dest/"DiceReader"
    require(model_hashes(app)==record["candidate"],"Packaged model mismatch")
    (app/"checkpoints").mkdir()
    for name in record["checkpoints"]:
        shutil.copyfile(models/name,app/"checkpoints"/name)
    save_json(app/"lineage.json",record)
    require(verify_trial(root,models,manifest)==record and
            all(digest(app/"checkpoints"/k)==v for k,v in record["checkpoints"].items()),"Preview changed")
    save_json(dest/"package.json",dict(files=files(dest),trial=digest(models/"trial.json"),
              baseline=digest(build.APP/"DiceReader.exe")))


def activate(folder):
    app,runner=folder/"DiceReader",folder/"CaptureChecks.exe"
    require((app/"DiceReader.exe").is_file() and runner.is_file(),"Incomplete application or checker")
    build.publish([(app,build.APP),(runner,build.REPORT/runner.name)])


def promote(root,models,manifest,folder,video,confirmation):
    record=verify_trial(root,models,manifest)
    package=read_json(folder/"package.json")
    require(confirmation==record["name"] and package["files"]==files(folder) and
            digest(models/"trial.json")==package["trial"] and package["baseline"]==digest(build.APP/"DiceReader.exe")
            and record["installed"]==model_hashes(build.APP),"Confirm the exact tested preview and baseline")
    receipt=read_json(video.with_suffix(".replay.json"))
    require(receipt.get("rolls") and receipt["output"]==digest(video) and receipt["models"]==record["candidate"] and
            receipt["runner"]==digest(folder/"CaptureChecks.exe") and receipt["frames"]>0,
            "Replay video with reviewed event intervals and the preview reader and checker first")
    baseline=receipt.get("baseline",{})
    require(receipt.get("comparison") and baseline.get("models")==record["installed"] and
            baseline.get("runner")==digest(RUNNER) and
            baseline.get("output")==digest(video.with_suffix(".installed.jsonl")),
            "Run --compare-installed and inspect the paired motion results")
    for change in receipt["comparison"]:
        if change["warnings"]:
            print("Reviewed motion warning",change)
    activate(folder)
    print("Promoted",confirmation)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=("preview","promote","rollback"))
    cli.add_argument("name",help="Trial ID or backup ID for rollback")
    cli.add_argument("--video",type=Path,help="Replay JSONL from the preview checker")
    cli.add_argument("--confirm-webcam-and-promote",metavar="TRIAL")
    args=cli.parse_args()
    require(valid_name(args.name),"Invalid trial or backup ID")
    models=OUT/"checkpoints/trials"/args.name
    manifest=OUT/"cache/trials"/args.name/"assisted.json"
    folder=OUT/"previews"/args.name
    if args.action=="preview":
        preview(DATA,models,manifest,folder)
    elif args.action=="promote":
        require(args.video and args.confirm_webcam_and_promote==args.name,
                "Review recorded motion and the live webcam before confirming the trial ID")
        promote(DATA,models,manifest,folder,args.video,args.confirm_webcam_and_promote)
    else:
        activate(OUT/"capture/previous"/args.name)
        print("Restored",args.name)
