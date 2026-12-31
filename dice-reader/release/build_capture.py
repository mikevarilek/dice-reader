"""Build Capture from the published Studio assets without changing Studio."""
import argparse
import shutil
from uuid import uuid4
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from verify_release import ASSETS, OUT, PROJECT, check, pack

APP = OUT / "capture" / "DiceReader"
REPORT = OUT / "evaluations" / "capture"


def latest(pattern):
    matches = sorted(Path("C:/").glob(pattern))
    if not matches:
        raise FileNotFoundError(f"Install VS 2022 build tools and a Windows SDK. Missing {pattern}")
    return matches[-1]


def compile_app(target, tests=False):
    compiler = latest("Program Files*/Microsoft Visual Studio/2022/*/MSBuild/Current/Bin/Roslyn/csc.exe")
    framework = Path("C:/Windows/Microsoft.NET/Framework64/v4.0.30319")
    references = [
        latest("Program Files (x86)/Windows Kits/10/UnionMetadata/10.*/Windows.winmd"),
        latest("Program Files (x86)/Reference Assemblies/Microsoft/Framework/.NETFramework/v4.*/Facades/System.Runtime.dll"),
        *(framework / f"System.{name}.dll" for name in
          ("Runtime.WindowsRuntime", "Runtime.InteropServices.WindowsRuntime", "Drawing", "Windows.Forms", "Web.Extensions"))
    ]
    sources = [*PROJECT.glob("desktop/*.cs"), *PROJECT.glob("capture/*.cs")]
    if tests:
        sources.extend(PROJECT.glob("checks/*.cs"))
        sources.extend(PROJECT.glob("checks/capture/*.cs"))
    target.parent.mkdir(parents=True, exist_ok=True)
    # Studio unconditionally reads and scores a sample in its constructor.
    # Adapt the two call sites in a build-only copy of the frozen source.
    studio = PROJECT / "desktop/ReaderForm.cs"
    code = studio.read_text(encoding="utf-8-sig")
    demo = 'Demo(mixed!=null && File.Exists(Path.Combine(Root,"sample","mixed.png")));'
    captures = 'Path.Combine(Local,"captures",session,id)'
    if code.count(demo) != 1 or code.count(captures) != 1:
        raise ValueError("Studio startup changed. Review the Capture entry point.")
    with TemporaryDirectory(dir=target.parent) as work:
        form = Path(work) / studio.name
        # Route only snapshot files to the checkout. Camera settings and
        # personal calibration still use their existing Windows location.
        code = code.replace(demo, "").replace(captures, "Path.Combine(CaptureRoot,session,id)")
        # Keep the frozen Studio build byte-identical. Capture owns these hooks.
        hooks = {
            "if(missing.Length>0 && missing.Length<required.Length)": "if(missing.Length>0)",
            "if(settings.Changed) {": "if(settings.Changed) { ResetCaptureRoll();",
            "confirmed_frame=confirmed!=null,": "confirmed_frame=confirmed!=null,live_decision=LiveDecision(),",
            "frame=CameraView(frame);": "frame=CameraView(frame); ObserveAdvanced(frame);",
            'if(!burst.Armed)rollId=Guid.NewGuid().ToString("N");': "ResetCaptureRoll();",
            'File.WriteAllText(Path.Combine(path,"prediction.json"),': 'PublishPrediction(Path.Combine(path,"prediction.json"),',
        }
        for old, new in hooks.items():
            if code.count(old)!=1:
                raise ValueError("Review Capture integration with Studio at "+old)
            code = code.replace(old,new)
        form.write_text(code, encoding="utf-8-sig")
        sources[sources.index(studio)] = form
        # Preserve Studio's threshold on its normal previews. Capture supplies
        # a fixed component minimum on larger views to retain small dice.
        detector = PROJECT / "desktop/Detection.cs"
        code = detector.read_text(encoding="utf-8-sig")
        old = "int min=Math.Max(12,Math.Min(w,h)/28);"
        if code.count(old) != 1:
            raise ValueError("Review Capture's small-die detection threshold")
        adapted = Path(work) / detector.name
        adapted.write_text(code.replace(old, "int min=w>560?12:Math.Max(12,Math.Min(w,h)/28);"),
                           encoding="utf-8-sig")
        sources[sources.index(detector)] = adapted
        subprocess.run([compiler, "/nologo", "/langversion:latest", "/optimize+", "/platform:x64",
                        "/target:exe" if tests else "/target:winexe",
                        "/main:Dice.CaptureChecks" if tests else "/main:Dice.CaptureApp",
                        f"/out:{target}", *(f"/r:{r}" for r in references), *sorted(sources)], check=True)


def build(archive, package):
    catalog = {p: h for h, p in (line.split("  ", 1) for line in
               (PROJECT / "checks/release.sha256").read_text().splitlines())}
    if sha256(archive.read_bytes()).hexdigest() != catalog["out/DiceReader-Studio-win-x64.zip"]:
        raise ValueError("Expected the published Studio ZIP.")
    if package and package.exists():
        raise FileExistsError("Choose a new ZIP name.")
    APP.parent.mkdir(parents=True,exist_ok=True)
    REPORT.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=APP.parent,prefix="build-") as stage:
        work=Path(stage)
        app=work/"DiceReader"
        with ZipFile(archive) as studio:
            for name in ASSETS:
                if name == "DiceReader.exe":
                    continue
                path=app/name
                path.parent.mkdir(parents=True, exist_ok=True)
                data=studio.read("DiceReader/"+name)
                if name=="QUICKSTART.txt":
                    data=(PROJECT/"capture"/name).read_bytes()
                path.write_bytes(data)
        compile_app(app/"DiceReader.exe")
        runner=work/"CaptureChecks.exe"
        compile_app(runner,tests=True)
        subprocess.run([runner,"capture",app],cwd=PROJECT,check=True)
        # Exercise the extracted distribution even for a normal EXE build.
        bundle=work/"Capture.zip"
        pack(bundle,app)
        check(bundle,app,capture=True)
        if package:
            package.parent.mkdir(parents=True,exist_ok=True)
            with bundle.open("rb") as src, package.open("xb") as dest:
                shutil.copyfileobj(src,dest)
        publish([(app,APP),(runner,REPORT/runner.name)])
    print(APP/"DiceReader.exe")


def publish(pairs):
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
    args = parser.parse_args()
    build(args.studio, args.pack)
