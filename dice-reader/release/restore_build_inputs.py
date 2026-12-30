"""Stage the published models and demo artwork for build.ps1 on a new checkout."""
import argparse
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

from verify_release import ASSETS, PROJECT

SAMPLES = {
    "empty.png": "numbered-d6/trays/wood_empty.png",
    "roll.png": "numbered-d6/trays/wood_tray_003.png",
    "mixed-empty.png": "studio-demos/trays/empty.png",
    "mixed.png": "studio-demos/trays/aurora_startup.png",
    "review.png": "studio-demos/trays/aurora_diagnostic.png",
}


def restore(archive, project=PROJECT):
    manifest = (project / "checks/release.sha256").read_text(encoding="ascii")
    hashes = {path: digest for digest, path in (row.split("  ", 1) for row in manifest.splitlines())}
    if sha256(archive.read_bytes()).hexdigest() != hashes["out/DiceReader-Studio-win-x64.zip"]:
        raise ValueError("This ZIP does not match the recorded Studio release.")

    # Only use known names. Never extract a program from the input archive.
    targets = {name: project / "out" / name for name in ASSETS
               if name.endswith(".onnx") or name.startswith("RollLab/")}
    targets.update({"sample/" + name: project.parent / "render-review" / path
                    for name, path in SAMPLES.items()})
    pending = {}
    with ZipFile(archive) as package:
        for name, target in targets.items():
            data = package.read("DiceReader/" + name)
            if sha256(data).hexdigest() != hashes["out/DiceReader/" + name]:
                raise ValueError(f"Unexpected asset digest for {name}")
            if not target.resolve().is_relative_to(project.parent.resolve()):
                raise ValueError(f"Destination outside the checkout: {target}")
            if not target.exists():
                pending[target] = data
            elif target.read_bytes() != data:
                raise FileExistsError(f"Conflicting local asset. Use a clean checkout: {target}")

    # Check all existing files before writing anything, including existing training outputs.
    for target, data in pending.items():
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write(data)
    print(f"Verified {len(targets)} build inputs. Restored {len(pending)} missing files.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="Path to the existing DiceReader-Studio-win-x64.zip")
    restore(parser.parse_args().archive)
