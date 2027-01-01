"""Verify a candidate and its training inputs before replay, reuse or installation."""
from pathlib import Path

from cohorts import training_snapshot
from model_files import digest, model_hashes
from review_captures import read_json, require
from trial_inputs import approved_frames, background_batches, matched_batches


def approval_revisions(frames):
    return {frame["job"]: frame["revision"] for frame in frames}


def check_sources(root, record, records, revisions):
    require(all(revisions.get(job) == revision for job, revision in record["approvals"].items()),
            "A model source has changed or been withdrawn. Restart from a clean ancestor.")
    pairs = [(Path(batch["profile"]), Path(batch["folder"])) for batch in record["matched"]]
    require(matched_batches(root, records, pairs, revisions=revisions) == record["matched"], "Changed render or proof")
    if record.get("backgrounds"):
        folders = [Path(batch["folder"]) for batch in record["backgrounds"]]
        require(background_batches(root, records, folders, revisions) == record["backgrounds"],
                "Changed background source")


def verify_trial(root, models, manifest):
    trial = read_json(models / "trial.json")
    require(trial["candidate"] == model_hashes(models) and
            trial["training_manifest_sha256"] == digest(manifest) and
            all(digest(models / name) == expected for name, expected in trial["checkpoints"].items()),
            "Changed candidate or manifest")
    records = training_snapshot(root, trial["skip_corrupt"])
    revisions = approval_revisions(approved_frames(records))
    for generation in (trial, *trial["ancestors"]):
        check_sources(root, generation, records, revisions)
    return trial
