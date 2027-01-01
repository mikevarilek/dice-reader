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
    sources = [p for p in PROJECT.glob("desktop/*.cs") if not p.name.startswith("RollLab")]
    sources.extend(PROJECT.glob("capture/*.cs"))
    if tests:
        sources.extend(p for p in PROJECT.glob("checks/*.cs") if p.name not in {"RollLabTests.cs", "LabImages.cs"})
        sources.extend(PROJECT.glob("checks/capture/*.cs"))
    target.parent.mkdir(parents=True, exist_ok=True)
    # Adapt build-only copies. Fail loudly if a frozen integration point changes.
    with TemporaryDirectory(dir=target.parent) as work:
        def adapt(name, hooks, folder="desktop"):
            source = PROJECT / folder / name
            code = source.read_text(encoding="utf-8-sig")
            for old, new in hooks.items():
                if code.count(old) != 1:
                    raise ValueError(f"Review Capture integration with {name} at {old}")
                code = code.replace(old, new)
            adapted = Path(work) / name
            adapted.write_text(code, encoding="utf-8-sig")
            sources[sources.index(source)] = adapted

        if tests:
            adapt("Check.cs", {
                'if(args.Length==1 && args[0]=="labimages") {LabImages();return 0;}': "",
                'if(args.Length==1 && args[0]=="rolllab") {RunIsolated(()=>RollLabChecks());return 0;}': "",
            }, "checks")
        adapt("DieLocator.cs", {'ExpectedHash=""': f'ExpectedHash="{detector_hash}"'}, "capture")
        adapt("Vision.cs", {"sealed class Frame {": "sealed class Frame { internal AngleGuide CaptureLens;"})
        adapt("TrayArea.cs", {
            "return TrayArea.Extract(raw,trayArea);":
                "var view=TrayArea.Extract(raw,trayArea);view.CaptureLens=raw.CaptureLens;return view;",
        })
        adapt("ReaderForm.cs", {
            'var labBtn=ActionAt(this,"Roll lab",551,15,100,OpenRollLab,true);': "",
            'new[]{labBtn,demoBtn,': 'new[]{demoBtn,',
            'void ConfigureCamera() {': 'void ConfigureCamera() { StopRecording();',
            'void Stop() {': 'void Stop() { StopRecording();',
            'if(!locked && burst.Decision==null && shown==null)ClearResult("Action failed");':
                'diagnostics?.Error("action",ex,rollId);if(!locked && burst.Decision==null && shown==null)ClearResult("Action failed");',
            'if(found.Length==0) {NoCameras': 'diagnostics?.Event("cameras",data:new {count=found.Length});if(found.Length==0) {NoCameras',
            'if(!IsDisposed)NoCameras(': 'diagnostics?.Error("enumerate",ex);if(!IsDisposed)NoCameras(',
            'if(next!=camera) ReleaseCamera(next);': 'diagnostics?.Error("open_camera",ex);if(next!=camera) ReleaseCamera(next);',
            'catch(Exception ex) {Disconnect("Camera stopped");':
                'catch(Exception ex) {diagnostics?.Error("advanced_camera",ex,rollId);Disconnect("Camera stopped");',
            "net=new Network(modelPath);": "modelHashes=ModelHashes(Root);net=new Network(modelPath);",
            "string WriteSnapshot(out Frame saved,out string id) {":
                "string WriteSnapshot(out Frame saved,out string id,out LensSnapshot optics) {",
            "saved=confirmed??current;": "saved=confirmed??current;var settings=CameraSettings(camera);"
                "var lens=SnapshotLens(saved);optics=lens;",
            "point=new[]{d.Center.X,d.Center.Y},": "point=new[]{d.Center.X,d.Center.Y},view_angle_deg=lens.Angle(d.Box),",
            "camera=camera==null?null:devices.Text,":
                "camera=camera==null?null:devices.Text,camera_settings=settings,"
                "camera_fps=camera?.Active.Fps>0?camera.Active.Fps:(double?)null,"
                'collection=camera==null?null:"pool",set=camera==null?null:setName,'
                "reader_version=app.GetName().Version.ToString(),reader_sha256=readerHash,model_sha256=modelHashes,",
            'Demo(mixed!=null && File.Exists(Path.Combine(Root,"sample","mixed.png")));': "",
            'Path.Combine(Local,"captures",session,id)': "Path.Combine(CaptureRoot,session,id)",
            "var required=PolyReader.RequiredFiles;":
                'var required=PolyReader.RequiredFiles.Concat(new[]{"locator.onnx"}).ToArray();',
            "if(missing.Length>0 && missing.Length<required.Length)": "if(missing.Length>0)",
            "if(settings.Changed) {": "if(settings.Changed) { camera.ResetLens(); guide=null; ResetCaptureRoll();",
            "confirmed_frame=confirmed!=null,": "confirmed_frame=confirmed!=null,camera_lens=lens.Metadata,live_decision=LiveDecision(lens),",
            "frame=CameraView(frame);": "frame=CameraView(frame); ObserveAdvanced(frame);",
            'if(!burst.Armed)rollId=Guid.NewGuid().ToString("N");': "ResetCaptureRoll();",
            'File.WriteAllText(Path.Combine(path,"prediction.json"),': 'PublishPrediction(Path.Combine(path,"prediction.json"),',
        })
        adapt("Network.cs", {
            'string outputName="logits")': 'string outputName="logits",int width=0)',
            "count,channels,side,side": "count,channels,side,width==0?side:width",
            "new LearningModelSession(model, new LearningModelDevice(LearningModelDeviceKind.Cpu))":
                "CpuSession.Create(model)",
        })
        adapt("Detection.cs", {
            "int min=Math.Max(12,Math.Min(w,h)/28);": "int min=w>560?12:Math.Max(12,Math.Min(w,h)/28);",
        })
        # Match the full-tray motion gate to Capture's fine grid. Keep the
        # close-up comparison sensitive to a changed numeral in a known box.
        adapt("Tray.cs", {
            "int[] columns=new int[a.W];":
                "int floor=dieRegion?66:TrayDetail.NoiseFloor(left,right,4,66,out _,out _,out _);"
                "int[] columns=new int[a.W];",
            "delta>66?1:0": "delta>floor?1:0",
        })
        adapt("Camera.cs", {
            "sealed class Camera :": "sealed partial class Camera :",
            "Active=mode;": "Active=mode; ResetLens(); ObserveLens(frame);",
            "return new Frame(w,h,buffer);": "return new Frame(w,h,buffer){CaptureLens=FrameLens};",
            "stamp=frame.SystemRelativeTime;": "stamp=frame.SystemRelativeTime; ObserveLens(frame);",
            "public List<CameraAdjustment> Adjustments() {":
                "internal object Gain()=>ReaderForm.Gain(device.VideoDeviceController);"
                "public List<CameraAdjustment> Adjustments() {",
            ".OrderByDescending(m=>m.Key==saved)": ".OrderByDescending(m=>m.Key==saved).ThenByDescending(m=>CameraSupport.Rank(m)>0 && m.Fps>=29.9).ThenByDescending(CameraSupport.Rank)",
            "new[]{3840,1920,1280,640}": "new[]{3840,2560,1920,1280,640}",
        })
        adapt("CameraDialog.cs", {
            "The preview fits this window. Saved images use the full received resolution.":
                "Minimum 1080p at 15 fps. Choose 1440p or 4K when available. The preview fits this window.",
            'actual.Text=$"Receiving   {f.W} x {f.H}";':
                'actual.Text=CameraSupport.Receiving(f.Full.Size,camera.Active.Fps);'
                'actual.ForeColor=CameraSupport.FormatNotice(f.Full.Size,camera.Active.Fps)==""?Accent:Amber;',
        })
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
