"""Fine-tune experimental readers, verify Windows ML, and replay paired development rolls."""
import argparse
import os
import shutil
import subprocess
import sys

from capture_loop import export, resolve
from review_captures import require, read_json
from review_jobs import DATA, REPO, save_json
from review_labels import valid_name

PROJECT = REPO/"dice-reader"
OUT = PROJECT/"out"
sys.path.insert(0, str(PROJECT/"evaluation"))
import compare_capture as replay


def train_options(cache, steps, focus):
    """Fixed-budget experiments. Selection never looks at the comparison scores."""
    positives = (cache/"photos").is_dir()
    negatives = (cache/"no-die").is_dir()
    common = ["--dataset", str(OUT/"cache/poly/train"), "--robust", "--steps", str(steps),
              "--report", str(steps), "--batch", "32", "--lr", ".00010", "--glyph-ratio", "0"]
    if focus:
        common.append("--focus-errors")
    photos = ["--photos", str(cache/"photos"), "--holdout", "all", "--photo-ratio", ".125"] if positives else []
    rejects = ["--extra-negative", str(cache/"no-die"), "--negative-ratio", ".125"] if negatives else []
    require(positives or negatives, "No patches available")
    recipes = {"shape": common + ["--deep", "--seed", "4004"] + photos + rejects}
    if positives:
        recipes["token"] = common + ["--seed", "3086"] + photos
    if negatives:
        recipes["guard"] = common + ["--deep", "--seed", "54812"] + rejects
    return recipes


def run(root, destination, name, steps=100, focus=True):
    require(valid_name(name) and steps > 0, "Choose a new trial name and a positive update count")
    cache = destination/"cache/trials"/name
    models = destination/"checkpoints/trials"/name
    results = destination/"evaluations/trials"/name
    require(not any(path.exists() for path in (cache,models,results)), "Choose a new trial name")
    require(any(record[4] for record in resolve(root)[0].values()), "Approve training rolls before starting a trial")
    rules = read_json(root/"splits.json")
    require(rules.get("comparison_sessions") and rules.get("comparison_sets"),
            "Assign separate development comparison sessions and sets in splits.json")
    split_hash = replay.digest(root/"splits.json")
    require(replay.RUNNER.is_file(), "Build Capture to produce its Windows ML checker")
    export(root, cache)
    manifest = cache/"assisted.json"
    replay.select(root,manifest)  # Refuse missing or overlapping evaluation data before training.
    recipes = train_options(cache,steps,focus)
    catalog = read_json(PROJECT/"learning/studio_weights.json")
    installed = replay.model_hashes(replay.INSTALLED)
    record = dict(name=name, updates=steps, focus_errors=focus, installed=installed,
                  training_manifest_sha256=replay.digest(manifest), splits_sha256=split_hash,
                  synthetic_index_sha256=replay.digest(OUT/"cache/poly/train/index.json"), runs={})
    models.mkdir(parents=True,exist_ok=False)
    for key, stem in catalog.items():
        if key not in recipes:
            shutil.copyfile(replay.INSTALLED/(key+".onnx"), models/(key+".onnx"))
            continue
        start = OUT/"checkpoints/studio"/stem
        require(replay.digest(start.with_suffix(".onnx")) == installed[key+".onnx"],
                f"Installed {key} differs from the checkpoint export")
        kind = "shape" if key == "guard" else key
        args = [sys.executable, "-B", str(PROJECT/"learning/train_mixed.py"), kind, str(models/key),
                "--start", str(start.with_suffix(".npz")), *recipes[key]]
        record["runs"][key] = dict(command=args, start_sha256=replay.digest(start.with_suffix(".npz")))
        print("Training experimental", key, flush=True)
        with (models/(key+".log")).open("x", encoding="utf8") as log:
            subprocess.run(args, check=True, cwd=PROJECT, stdout=log, stderr=subprocess.STDOUT,
                           env=dict(os.environ,OPENBLAS_NUM_THREADS="1"))
    parity = subprocess.run([replay.RUNNER, "--check-models", *[models/(k+".onnx") for k in recipes]],
                            check=True, cwd=PROJECT, capture_output=True, timeout=120)
    record["windows_ml"] = parity.stdout.decode(errors="replace")
    require(record["windows_ml"].count("max logit error") == len(recipes), "Rebuild the Capture checker")
    record["candidate"] = replay.model_hashes(models)
    save_json(models/"trial.json", record)
    require(replay.digest(root/"splits.json")==split_hash and replay.digest(manifest)==record["training_manifest_sha256"]
            and replay.model_hashes(replay.INSTALLED)==installed, "Inputs changed during training")
    report = replay.compare(root, models, manifest, results)
    for role in replay.ROLES:
        c = report[role]["counts"]
        print(f'{role}: {c["exact"]}/{c["readable_rolls"]} exact rolls, '
              f'{c["empty_sent"]}/{c["empty"]} empty trays with a total')
    print(results/"index.html")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    parser.add_argument("--steps", type=int, default=100)
    parser.add_argument("--uniform", action="store_true", help="Use the original sampler as a control")
    args = parser.parse_args()
    try:
        run(DATA, OUT, args.name, args.steps, not args.uniform)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as err:
        parser.error(str(err))
