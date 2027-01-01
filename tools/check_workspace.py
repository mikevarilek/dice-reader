"""Run source-only regression tests from a checkout, without a camera or model files."""
import argparse
import ast
from graphlib import CycleError, TopologicalSorter
from hashlib import sha256
from pathlib import Path
import re
import subprocess
from urllib.parse import unquote
import sys

ROOT = Path(__file__).resolve().parents[1]
READER = ROOT / "dice-reader"
TESTS = (
    "blender-dice/renderer/build_geometry_viewer.py",
    "blender-dice/validation/audit_geometry.py",
    "blender-dice/validation/test_polyhedra.py",
    "blender-dice/validation/test_mark_masks.py",
    "blender-dice/validation/test_batch_receipt.py",
    "blender-dice/validation/test_custom_rolls.py",
    "blender-dice/validation/test_photo_style.py",
    "dice-reader/evaluation/test_roll_gallery.py",
    "dice-reader/learning/test_training_workflows.py",
    "dice-reader/learning/test_pixel_sampling.py",
    "dice-reader/learning/test_prepare_captures.py",
    "dice-reader/learning/test_review_captures.py",
    "dice-reader/learning/test_capture_loop.py",
    "dice-reader/learning/test_capture_intake.py",
    "blender-dice/validation/test_reproduction.py",
    "dice-reader/learning/test_die_identity.py",
    "dice-reader/learning/test_capture_plan.py",
    "dice-reader/evaluation/test_compare_capture.py",
    "dice-reader/evaluation/test_reader_diagnostics.py",
    "dice-reader/evaluation/test_trial_changes.py",
    "dice-reader/learning/test_trial_inputs.py",
    "dice-reader/learning/test_epoch_loop.py",
    "dice-reader/learning/test_roll_pool.py",
    "dice-reader/evaluation/test_evaluate_locator.py",
    "dice-reader/learning/test_locator.py",
    "dice-reader/release/test_build_capture.py",
)


def check_git():
    def git(*args, **kwargs):
        return subprocess.check_output(["git", *args], cwd=ROOT, **kwargs).decode("utf8")

    # Include untracked files so a dry run is useful before the first git add.
    files = set(git("ls-files", "--cached", "--others", "--exclude-standard", "-z").split("\0")) - {""}
    existing = {name for name in files if (ROOT / name).is_file()}
    samples = {"local-data/recordings/clip/roll.mp4", "local-data/recordings/clip/events.jsonl",
               "local-data/diagnostics/reader-abc-000000.jsonl", "local-data/index.html", "local-data/review/job/draft.json", ".env", ".local/backup.txt", "dice-reader/out/DiceReader/DiceReader.exe",
               "dice-reader/out/cache/studio/a/index.json", "dice-reader/captures/roll/prediction.json",
               "dice-image-set/real-images/d6/photo.png", "render-review/run/settings.json",
               "render-review/studio-results.html", "blender-dice/dice-creator.blend1",
               "dice-reader/learning/weights.onnx", "assets/surfaces/Wood051_2K-PNG/Wood051_2K-PNG_Color.png"}
    ignored = set(git("check-ignore", "--no-index", "--stdin", "-z",
                      input=("\0".join(sorted(samples)) + "\0").encode()).split("\0"))
    missing = samples - ignored
    ignored_tracked = set(git("ls-files", "--cached", "--ignored", "--exclude-standard", "-z").split("\0")) - {""}
    missing.update(existing & ignored_tracked)
    if ignored_tracked - existing:
        print(f"Ignored paths pending removal from Git: {sorted(ignored_tracked - existing)}", flush=True)
    required = set(TESTS) | {"Review Dice.cmd", "docs/architecture/index.html",
                             "dice-reader/learning/review_template.html", "dice-reader/learning/capture_loop.py",
                             "skills/process-captures/SKILL.md", "skills/process-captures/agents/openai.yaml",
                             "skills/train-captures/SKILL.md", "skills/train-captures/agents/openai.yaml",
                             "dice-reader/learning/capture_intake.py", "dice-reader/learning/intake_template.html",
                             "skills/match-dice/SKILL.md", "skills/match-dice/agents/openai.yaml",
                             "dice-reader/capture/CaptureApp.cs", "dice-reader/release/build_capture.py",
                             "dice-reader/checks/capture/CaptureChecks.cs",
                             "assets/surfaces/maps.sha256", "dice-reader/release/restore_build_inputs.py",
                             "dice-reader/build.ps1", "dice-reader/desktop/Program.cs",
                             "blender-dice/renderer/render_dataset.py", "dice-image-set/build_labels.py"}
    if required - existing:
        raise SystemExit(f"Missing source files: {sorted(required - existing)}")
    # An ignore rule alone cannot protect files already in the index.
    for name in sorted(files):
        path = ROOT / name
        if name.startswith(("dice-reader/out/", "dice-image-set/real-images/", ".local/", "local-data/")):
            missing.add(name)
        if path.suffix.lower() in {".onnx", ".npz", ".npy", ".exe", ".zip", ".png", ".jpg", ".jsonl"}:
            missing.add(name)
        if path.is_file() and path.stat().st_size > 5 * 1024 * 1024:
            missing.add(name)
    if missing:
        raise SystemExit(f"Review local artifacts or missing ignore rules: {sorted(missing)}")
    check_source_links(existing)
    print(f"Checked {len(existing)} working files and {len(samples)} ignore rules.", flush=True)


def check_source_links(files):
    """Check links against checkout contents, including when local media is present."""
    sources = {ROOT / name for name in files}
    missing = []
    pages = {}
    anchors = {}
    for doc in sources:
        # Other HTML files are templates with paths relative to generated output.
        if doc.suffix == ".md" or (doc.suffix == ".html" and doc.is_relative_to(ROOT / "docs")):
            body = doc.read_text(encoding="utf8")
            if doc.suffix == ".md":
                body = re.sub(r"^(~~~|```).*?^\1\s*$", "", body, flags=re.M | re.S)
                headings = re.findall(r"^#{1,6}\s+(.+)$", body, re.M)
                anchors[doc] = {re.sub(r"[^\w -]", "", title.lower()).replace(" ", "-")
                                for title in headings}
                pages[doc] = re.findall(r"\]\(([^)]+)\)", body)
            else:
                anchors[doc] = set(re.findall(r'\bid="([^"]+)"', body))
                pages[doc] = re.findall(r'href="([^"]+)"', body)
    for doc, links in pages.items():
        for link in links:
            if link.startswith(("http:", "https:", "mailto:")):
                continue
            name, _, fragment = unquote(link).partition("#")
            target = (doc.parent / name).resolve() if name else doc
            problem = f"{doc.relative_to(ROOT)} -> {link}"
            if target in sources:
                if fragment and target in anchors and fragment not in anchors[target]:
                    missing.append(problem)
                continue
            if target.is_relative_to(READER / "out"):
                continue
            if target.is_relative_to(ROOT / "render-review") and (
                    target.suffix == ".html" or target.name.endswith("-values.md")):
                continue  # Generated by the evaluation tools.
            if target.suffix.lower() in {".md", ".html", ".cs", ".py", ".ps1", ".sha256", ".cmd"}:
                missing.append(problem)
    if missing:
        raise SystemExit("Missing source links:\n" + "\n".join(sorted(missing)))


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


def check_imports():
    """Include imports inside functions so delaying an import cannot hide a cycle."""
    blender = ROOT / "blender-dice"
    folders = (READER / "learning", READER / "evaluation", READER / "release",
               blender / "renderer", blender / "galleries", blender / "validation",
               ROOT / "dice-image-set", ROOT / "tools")
    modules = {}
    for folder in folders:
        for path in folder.glob("*.py"):
            if path.stem.startswith("test_"):
                continue
            if path.stem in modules:
                raise SystemExit(f"Ambiguous module name in {path} and {modules[path.stem]}")
            modules[path.stem] = path

    graph = TopologicalSorter()
    for name, path in modules.items():
        imports = set()
        for node in ast.walk(ast.parse(path.read_bytes(), filename=str(path))):
            if isinstance(node, ast.ImportFrom):
                imports.add(node.module)
            elif isinstance(node, ast.Import):
                imports.update(alias.name for alias in node.names)
        graph.add(name, *sorted(imports.intersection(modules)))
    try:
        graph.prepare()
    except CycleError as error:
        raise SystemExit("Circular import: " + " -> ".join(error.args[1])) from None


def check_recipes():
    # The recipes print commands without executing them unless --run is supplied.
    for name, options in (("run_baseline_pipeline", []), ("run_training", []),
                          ("run_training", ["--workflow", "locator"]),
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
    check_imports()
    check_recipes()
    for test in TESTS:
        subprocess.run([sys.executable, "-B", test], cwd=ROOT, check=True)
    print("Workspace checks passed.")
