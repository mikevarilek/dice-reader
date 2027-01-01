"""Select Capture sources and adapt temporary copies of frozen Studio files."""


def capture_sources(project, work, tests, detector_hash):
    sources = [p for p in project.glob("desktop/*.cs") if not p.name.startswith("RollLab")]
    sources.extend((project / "capture").rglob("*.cs"))
    if tests:
        sources.extend(p for p in project.glob("checks/*.cs") if p.name not in {"RollLabTests.cs", "LabImages.cs"})
        sources.extend(project.glob("checks/capture/*.cs"))

    # Adapt build-only copies. Fail loudly if a frozen integration point changes.
    def adapt(name, hooks, folder="desktop"):
        source = project / folder / name
        code = source.read_text(encoding="utf-8-sig")
        for old, new in hooks.items():
            if code.count(old) != 1:
                raise ValueError(f"Review Capture integration with {name} at {old}")
            code = code.replace(old, new)
        adapted = work / name
        adapted.write_text(code, encoding="utf-8-sig")
        sources[sources.index(source)] = adapted

    if tests:
        adapt("Check.cs", {
            'if(args.Length==1 && args[0]=="labimages") {LabImages();return 0;}': "",
            'if(args.Length==1 && args[0]=="rolllab") {RunIsolated(()=>RollLabChecks());return 0;}': "",
        }, "checks")
    adapt("DieLocator.cs", {'ExpectedHash=""': f'ExpectedHash="{detector_hash}"'}, "capture/recognition")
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
    return sources
