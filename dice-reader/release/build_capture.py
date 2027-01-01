"""Build Capture from the published Studio assets without changing Studio."""
import argparse
from contextlib import ExitStack
import shutil
from uuid import uuid4
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from studio_adapter import capture_sources
from verify_release import CAPTURE_ASSETS, OUT, PROJECT, check, pack

APP = OUT / "capture" / "DiceReader"
REPORT = OUT / "evaluations" / "capture"
LOCATOR_HASH = "466ab14fc14635038dc3002dfeda51a176395963e13c47ebd7af26f97dfa8037"


def load_locator(path):
    if not path.is_file():
        raise FileNotFoundError(f"Missing {path}. Put locator.onnx beside the Studio ZIP or pass --locator PATH.")
    data = path.read_bytes()
    if sha256(data).hexdigest() != LOCATOR_HASH:
        raise ValueError(f"Unexpected detector in {path}. Expected SHA-256 {LOCATOR_HASH}")
    return data


def latest(pattern):
    matches = sorted(Path("C:/").glob(pattern))
    if not matches:
        raise FileNotFoundError(f"Install VS 2022 build tools and a Windows SDK. Missing {pattern}")
    return matches[-1]


def compile_app(target, tests=False, detector_hash=LOCATOR_HASH):
    compiler = latest("Program Files*/Microsoft Visual Studio/2022/*/MSBuild/Current/Bin/Roslyn/csc.exe")
    framework = Path("C:/Windows/Microsoft.NET/Framework64/v4.0.30319")
    references = [
        latest("Program Files (x86)/Windows Kits/10/UnionMetadata/10.*/Windows.winmd"),
        latest("Program Files (x86)/Reference Assemblies/Microsoft/Framework/.NETFramework/v4.*/Facades/System.Runtime.dll"),
        *(framework / f"System.{name}.dll" for name in
          ("Runtime.WindowsRuntime", "Runtime.InteropServices.WindowsRuntime", "Drawing", "Windows.Forms", "Web.Extensions",
           "Numerics", "Numerics.Vectors"))
    ]
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as work:
        sources = capture_sources(PROJECT, Path(work), tests, detector_hash)
        subprocess.run([compiler, "/nologo", "/langversion:latest", "/optimize+", "/platform:x64",
                        "/target:exe" if tests else "/target:winexe",
                        "/main:Dice.CaptureChecks" if tests else "/main:Dice.CaptureApp",
                        f"/out:{target}", *(f"/r:{r}" for r in references), *sorted(sources)], check=True)


def build(archive, package, locator=None, *, preview=None, candidate=None):
    if preview is None:
        if candidate is not None:
            raise ValueError("A candidate needs a separate preview folder")
        detector = load_locator(locator if locator is not None else archive.with_name("locator.onnx"))
        destination, report = APP, REPORT
    else:
        preview.mkdir(parents=True,exist_ok=False)
        destination,report=preview/"DiceReader",preview
        detector=(candidate/"locator.onnx").read_bytes()
    detector_hash=sha256(detector).hexdigest()
    catalog = {p: h for h, p in (line.split("  ", 1) for line in
               (PROJECT / "checks/release.sha256").read_text().splitlines())}
    if sha256(archive.read_bytes()).hexdigest() != catalog["out/DiceReader-Studio-win-x64.zip"]:
        raise ValueError("Expected the published Studio ZIP.")
    if package and package.exists():
        raise FileExistsError("Choose a new ZIP name.")
    destination.parent.mkdir(parents=True,exist_ok=True)
    report.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=destination.parent,prefix="build-") as stage:
        work=Path(stage)
        app=work/"DiceReader"
        with ZipFile(archive) as studio:
            for name in CAPTURE_ASSETS:
                if name in ("DiceReader.exe", "locator.onnx"):
                    continue
                path=app/name
                path.parent.mkdir(parents=True, exist_ok=True)
                data=studio.read("DiceReader/"+name)
                if name=="QUICKSTART.txt":
                    data=(PROJECT/"capture"/name).read_bytes()
                path.write_bytes(data)
        (app/"locator.onnx").write_bytes(detector)
        if preview:
            for path in candidate.glob("*.onnx"):
                if path.name not in CAPTURE_ASSETS:
                    raise ValueError("Unexpected model")
                shutil.copyfile(path,app/path.name)
        print("Capture detector", detector_hash)
        compile_app(app/"DiceReader.exe",detector_hash=detector_hash)
        runner=work/"CaptureChecks.exe"
        compile_app(runner,tests=True,detector_hash=detector_hash)
        subprocess.run([runner,"capture",app],cwd=PROJECT,check=True)
        # Exercise the extracted distribution even for a normal EXE build.
        bundle=work/"Capture.zip"
        pack(bundle,app,capture=True)
        check(bundle,app,capture=True)
        if package:
            package.parent.mkdir(parents=True,exist_ok=True)
            with bundle.open("rb") as src, package.open("xb") as dest:
                shutil.copyfileobj(src,dest)
        if preview:
            shutil.copytree(app,destination,copy_function=shutil.copyfile)
            shutil.copyfile(runner,report/runner.name)
        else:
            publish([(app,destination),(runner,report/runner.name)])
    print(destination/"DiceReader.exe")


def publish(pairs):
    # Windows keeps the private ACL of a TemporaryDirectory on a same-volume
    # rename. Create fresh files under each destination so the person running
    # Capture inherits the project's access even when another account built it.
    prepared = []
    with ExitStack() as cleanup:
        for source, target in pairs:
            stage = target.parent / (".publish-" + uuid4().hex)
            stage.mkdir()
            cleanup.callback(shutil.rmtree, stage)
            ready = stage / target.name
            if source.is_dir():
                shutil.copytree(source, ready, copy_function=shutil.copyfile)
            else:
                shutil.copyfile(source, ready)
            prepared.append((ready, target))
        install(prepared)


def install(pairs):
    # Keep existing builds (including any extra local files) outside the
    # temporary directory so an interrupted rollback cannot delete them.
    backup=OUT/"capture"/"previous"/uuid4().hex
    backup.mkdir(parents=True)
    saved=[]
    installed=[]
    try:
        for source,target in pairs:
            if target.exists():
                old=backup/target.name
                target.rename(old)
                saved.append((old,target))
            source.rename(target)
            installed.append((target,source))
    except OSError:
        for new,source in reversed(installed):
            new.rename(source)
        for old,target in reversed(saved):
            old.rename(target)
        raise
    if saved:
        print("Previous build retained in",backup)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--studio", type=Path, default=OUT / "releases/DiceReader-Studio-win-x64.zip")
    parser.add_argument("--pack", type=Path, help="Create and check a new ZIP here")
    parser.add_argument("--locator", type=Path, help="Path to the pinned Capture detector (default beside the Studio ZIP)")
    args = parser.parse_args()
    build(args.studio, args.pack, args.locator)
