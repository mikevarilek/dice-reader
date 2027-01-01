"""Run audited, whole-inventory adaptation with paired development replay and early stopping."""
from pathlib import Path
import json
import shutil
import subprocess
import sys

import benchmarks
from capture_loop import export
from cohorts import current_training
from epoch_sampler import Trainer
from review_jobs import read_json, save_json, REPO
from review_labels import valid_name
from review_captures import require
from trial_inputs import approved_frames, matched_batches
from poly_data import pack
from webcam_profiles import MIX, SEED

PROJECT=REPO/"dice-reader"
OUT=PROJECT/"out"
sys.path.insert(0,str(PROJECT/"evaluation"))
import compare_capture as replay
from compare_capture import digest


def score(counts):
    # One wrong displayed roll costs two exact rolls. Prefer fewer detection
    # errors, then more correctly read dice. Ties retain the earlier epoch.
    unsafe=sum(counts[k] for k in ("wrong_roll","empty_sent","unreadable_sent"))
    return (counts["exact"]-2*unsafe,-unsafe,-counts["missed"]-counts["extra"],counts["right"])


def sources(records):
    return {r["job"]:r["revision"] for r in approved_frames(records)}


def check_sources(root,record,records):
    live=sources(records)
    require(all(live.get(k)==v for k,v in record["approvals"].items()),
            "A model source has changed or been withdrawn. Restart from a clean ancestor.")
    pairs=[(Path(b["profile"]),Path(b["folder"])) for b in record["matched"]]
    require(matched_batches(root,records,pairs)==record["matched"],"Changed render or proof")
    if record.get("backgrounds"):
        from trial_inputs import background_batches
        require(background_batches(root,records,[Path(b["folder"]) for b in record["backgrounds"]])==
                record["backgrounds"],"Changed background source")


def verify_trial(root,models,manifest):
    rec=read_json(models/"trial.json")
    require(rec["candidate"]==replay.model_hashes(models) and
            rec["training_manifest_sha256"]==digest(manifest) and
            all(digest(models/k)==v for k,v in rec["checkpoints"].items()),"Changed candidate or manifest")
    records=current_training(root,rec["skip_corrupt"])
    check_sources(root,rec,records)
    for ancestor in rec["ancestors"]:
        check_sources(root,ancestor,records)
    return rec


def starting_points(root,records):
    catalog=read_json(PROJECT/"learning/studio_weights.json")
    starts={k:(OUT/"checkpoints/studio"/v).with_suffix(".npz") for k,v in catalog.items()}
    starts["locator"]=OUT/"checkpoints/locator/prints/step-4800.npz"
    receipt=replay.INSTALLED/"lineage.json"
    ancestors=[]
    if receipt.exists():
        prior=read_json(receipt)
        require(prior["candidate"]==replay.model_hashes(replay.INSTALLED),"Installed models differ from receipt")
        ancestors=prior["ancestors"]+[{k:prior[k] for k in ("approvals","matched","backgrounds","candidate")}]
        for record in ancestors:
            check_sources(root,record,records)
        for name,stamp in prior["checkpoints"].items():
            path=replay.INSTALLED/"checkpoints"/name
            require(digest(path)==stamp,"Damaged installed checkpoint")
            starts[path.stem]=path
    return starts,ancestors


def parity(models,frames,keys):
    args=[models/(k+".onnx") for k in keys if k!="locator"]
    log=""
    if args:
        result=subprocess.run([replay.RUNNER,"--check-models",*args],check=True,cwd=PROJECT,
                              capture_output=True,timeout=120)
        log=result.stdout.decode(errors="replace")
        require(log.count("max logit error")==len(args),"Rebuild the Capture checker")
    proc=subprocess.run([sys.executable,"-B",PROJECT/"evaluation/check_locator.py",models/"locator.npz",
                         REPO/frames[0]["file"]],check=True,capture_output=True,text=True)
    return log+proc.stdout


def run_epochs(root,destination,name,epochs=5,patience=2,focus=True,seed_offset=0,skip_corrupt=False,
               matched=(),backgrounds=(),detail=960,diagnostics=True,previous=None):
    require(valid_name(name) and epochs>0 and patience>0 and seed_offset>=0 and detail in (480,960),
            "Use a new trial ID, positive epochs and patience and a nonnegative seed offset")
    cache,models,results=[destination/k/"trials"/name for k in ("cache","checkpoints","evaluations")]
    require(not any(path.exists() for path in (cache,models,results)),"Choose a fresh trial ID")
    records=current_training(root,skip_corrupt)
    frames=approved_frames(records)
    require(frames,"No approved training rolls")
    starts,ancestors=starting_points(root,records)
    installed=replay.model_hashes(replay.INSTALLED)
    benchmark=benchmarks.seal(root,"comparison",replay.RUNNER,skip_corrupt=skip_corrupt)
    batches=matched_batches(root,records,matched)
    scenes=[]
    if backgrounds:
        from trial_inputs import background_batches
        scenes=background_batches(root,records,backgrounds)
    export(root,cache,records=records,allow_trays=True)
    manifest=cache/"assisted.json"
    benchmarks.load(root,benchmark,"comparison",replay.RUNNER,manifest)
    if previous:
        from trial_diagnostics import prior_inputs
        old,prior_manifest=prior_inputs(root,models,manifest,previous)
        benchmarks.load(root,benchmark,"comparison",replay.RUNNER,prior_manifest)
    save_json(cache/"validation.json",dict(path=str(benchmark)))
    rec=dict(name=name,installed=installed,ancestors=ancestors,approvals=sources(records),skip_corrupt=skip_corrupt,
             epochs=epochs,patience=patience,focus_errors=focus,detail=detail,webcam=dict(mix=MIX,seed=SEED),
             training_manifest_sha256=digest(manifest),splits_sha256=replay.split_digest(root,manifest),
             benchmark=benchmark.stem,matched=batches,backgrounds=scenes,history=[])
    synthetic=[OUT/"cache/poly/train"]
    for i,batch in enumerate(batches):
        folder=cache/f"matched-{i}"
        pack(Path(batch["folder"]),folder,"train")
        synthetic.append(folder)
    patches=[cache/k for k in ("photos","no-die") if (cache/k).exists()]
    rec["packed"]={str(p):digest(p) for path in synthetic+patches for p in path.iterdir() if p.is_file()}
    recipes={"locator":174720}
    if patches:
        recipes["shape"]=4004
    if cache/"photos" in patches:
        recipes["token"]=3086
    if cache/"no-die" in patches:
        recipes["guard"]=54812
    trainers={}
    for key,seed in recipes.items():
        print("Loading",key,flush=True)
        trainer=Trainer(key,seed+seed_offset,starts[key],replay.INSTALLED,focus)
        if key=="locator":
            trainer.scenes(cache,frames,[Path(b["folder"]) for b in batches+scenes],detail)
        else:
            trainer.patches(synthetic+[p for p in patches if key!="token" or p.name=="photos"])
        trainers[key]=trainer
    rec["scenes_sha256"]=digest(cache/"training.jsonl")
    rec["excluded_patches"]=[dict(job=r["id"],position=i,reason="unreadable" if not d["readable"] else "d10 printed 10")
        for r in json.loads(manifest.read_text(encoding="utf8")) for i,d in enumerate(r["dice"])
        if not d["readable"] or (d["dice_type"]=="d10" and d["text"]=="10")]
    models.mkdir(parents=True)
    best=None
    for number in range(1,epochs+1):
        folder=models/"epochs"/str(number)
        folder.mkdir(parents=True)
        for file in installed:
            if Path(file).stem not in trainers:
                shutil.copyfile(replay.INSTALLED/file,folder/file)
        coverage={}
        for key,trainer in trainers.items():
            print("Epoch",number,key,len(trainer.items),"examples",flush=True)
            coverage[key]=trainer.epoch(number,folder)
        dev=replay.compare(root,folder,manifest,folder/"validation",benchmark=benchmark)
        counts=dev["candidate"]["counts"]
        rank=score(counts)
        rec["history"].append(dict(epoch=number,coverage=coverage,score=rank,counts=counts))
        if best is None or rank>best:
            best=rank
            rec["selected"]=number
        if number-rec["selected"]>=patience:
            break
    chosen=models/"epochs"/str(rec["selected"])
    for path in chosen.iterdir():
        if path.suffix in (".npz",".check",".onnx"):
            shutil.copyfile(path,models/path.name)
    for key in ("locator","shape","guard","token"):
        if key not in trainers:
            shutil.copyfile(starts[key],models/(key+".npz"))
    rec["windows_ml"]=parity(models,frames,trainers)
    rec["candidate"]=replay.model_hashes(models)
    rec["checkpoints"]={p.name:digest(p) for p in models.glob("*.npz")}
    require(replay.model_hashes(replay.INSTALLED)==installed and
            rec["splits_sha256"]==replay.split_digest(root,manifest) and
            all(digest(Path(k))==v for k,v in rec["packed"].items()),"Training inputs changed")
    save_json(models/"trial.json",rec)
    verify_trial(root,models,manifest)
    report=replay.compare(root,models,manifest,results,benchmark=benchmark)
    if diagnostics:
        from trial_diagnostics import diagnose
        diagnose(root,models,manifest,results,benchmark,report,previous)
    print("Selected epoch",rec["selected"],results/"index.html")
    return report
