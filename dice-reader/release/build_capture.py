"""Build Capture from the published Studio assets without changing Studio."""
import argparse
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
        form.write_text(code, encoding="utf-8-sig")
        sources[sources.index(studio)] = form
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
    with ZipFile(archive) as studio:
        for name in ASSETS:
            if name == "DiceReader.exe":
                continue
            path = APP / name
            path.parent.mkdir(parents=True, exist_ok=True)
            data = studio.read("DiceReader/" + name)
            if name == "QUICKSTART.txt":
                data = (PROJECT / "capture" / name).read_bytes()
            path.write_bytes(data)
    compile_app(APP / "DiceReader.exe")
    runner = REPORT / "CaptureChecks.exe"
    compile_app(runner, tests=True)
    subprocess.run([runner, "capture"], cwd=PROJECT, check=True)
    if package:
        pack(package, APP)
        check(package, APP)
    print(APP / "DiceReader.exe")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--studio", type=Path, default=OUT / "releases/DiceReader-Studio-win-x64.zip")
    parser.add_argument("--pack", type=Path, help="Create and check a new ZIP here")
    args = parser.parse_args()
    build(args.studio, args.pack)
