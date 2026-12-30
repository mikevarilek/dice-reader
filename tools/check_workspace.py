"""Run source-only regression tests from a checkout, without a camera or model files."""
import argparse
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
READER = ROOT / "dice-reader"
TESTS = (
    "blender-dice/renderer/build_geometry_viewer.py",
    "blender-dice/validation/audit_geometry.py",
    "blender-dice/validation/test_polyhedra.py",
    "blender-dice/validation/test_custom_rolls.py",
    "dice-reader/evaluation/test_roll_gallery.py",
    "dice-reader/learning/test_training_workflows.py",
    "dice-reader/learning/test_prepare_captures.py",
    "dice-reader/learning/test_review_captures.py",
)


def check_git():
    def git(*args, **kwargs):
        return subprocess.check_output(["git", *args], cwd=ROOT, **kwargs).decode("utf8")

    # Include untracked files so a dry run is useful before the first git add.
    files = set(git("ls-files", "--cached", "--others", "--exclude-standard", "-z").split("\0")) - {""}
    existing = {name for name in files if (ROOT / name).is_file()}
    samples = {".env", ".local/backup.txt", "dice-reader/out/DiceReader/DiceReader.exe",
               "dice-reader/out/cache/studio/a/index.json", "dice-reader/captures/roll/prediction.json",
               "dice-image-set/real-images/d6/photo.png", "render-review/run/settings.json",
               "render-review/studio-results.html", "blender-dice/dice-creator.blend1",
               "dice-reader/learning/weights.onnx", "assets/surfaces/Wood051_2K-PNG/Wood051_2K-PNG_Color.png"}
    ignored = set(git("check-ignore", "--no-index", "--stdin", "-z",
                      input=("\0".join(sorted(samples)) + "\0").encode()).split("\0"))
    missing = samples - ignored
    required = set(TESTS) | {"assets/surfaces/maps.sha256", "dice-reader/release/restore_build_inputs.py",
                             "dice-reader/build.ps1", "dice-reader/desktop/Program.cs",
                             "blender-dice/renderer/render_dataset.py", "dice-image-set/build_labels.py"}
    if required - existing:
        raise SystemExit(f"Missing source files: {sorted(required - existing)}")
    # An ignore rule alone cannot protect files already in the index.
    for name in sorted(files):
        path = ROOT / name
        if name.startswith(("dice-reader/out/", "dice-image-set/real-images/", ".local/")):
            missing.add(name)
        if path.suffix.lower() in {".onnx", ".npz", ".npy", ".exe", ".zip", ".png", ".jpg", ".jsonl"}:
            missing.add(name)
        if path.is_file() and path.stat().st_size > 5 * 1024 * 1024:
            missing.add(name)
    if missing:
        raise SystemExit(f"Review local artifacts or missing ignore rules: {sorted(missing)}")
    print(f"Checked {len(existing)} working files and {len(samples)} ignore rules.", flush=True)


def check_surfaces():
    folder = ROOT / "assets" / "surfaces"
    records = (folder / "maps.sha256").read_text(encoding="ascii").splitlines()
    failed = []
    for record in records:
        digest, name = record.split("  ", 1)
        path = folder / name
        if not path.is_file() or sha256(path.read_bytes()).hexdigest() != digest:
            failed.append(name)
    if failed:
        raise SystemExit("Missing or changed surface maps. See assets/surfaces/README.md\n" + "\n".join(failed))
    print(f"Verified {len(records)} tabletop maps.", flush=True)


def check_recipes():
    # The recipes print commands without executing them unless --run is supplied.
    for name, options in (("run_baseline_pipeline", []), ("run_training", []),
                          ("run_training", ["--workflow", "evaluation"]),
                          ("run_training", ["--workflow", "experiments"])):
        result = subprocess.check_output(
            [sys.executable, "-B", f"learning/{name}.py", *options], cwd=READER, text=True)
        for command in result.splitlines():
            for token in command.split():
                if token.endswith((".py", ".ps1")) and not (READER / token).is_file():
                    raise SystemExit(f"Missing script in {name}: {token}")
        print(f"Checked {len(result.splitlines())} stages in {name} {options[-1] if options else 'default'}.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--git", action="store_true", help="Also review Git paths and local-only rules")
    parser.add_argument("--surfaces", action="store_true", help="Also verify local tabletop textures")
    args = parser.parse_args()
    if args.surfaces:
        check_surfaces()
    if args.git:
        check_git()
    check_recipes()
    for test in TESTS:
        subprocess.run([sys.executable, "-B", test], cwd=ROOT, check=True)
    print("Workspace checks passed.")
