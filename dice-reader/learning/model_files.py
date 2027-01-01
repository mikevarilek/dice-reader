"""Paths and file hashes shared by training, replay and release checks."""
from hashlib import sha256
import json
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
INSTALLED = PROJECT / "out/capture/DiceReader"
RUNNER = PROJECT / "out/evaluations/capture/CaptureChecks.exe"
CATALOG = PROJECT / "learning/studio_weights.json"
MODELS = tuple(name + ".onnx" for name in json.loads(CATALOG.read_text(encoding="utf-8")))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def model_hashes(folder):
    return {name: digest(folder / name) for name in (*MODELS, "locator.onnx")}
