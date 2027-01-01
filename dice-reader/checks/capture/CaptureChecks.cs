using System;
using System.IO;
using System.Linq;
using System.Drawing;
using System.Threading.Tasks;
using System.Windows.Forms;
using DeviceInformation=Windows.Devices.Enumeration.DeviceInformation;

namespace Dice {
    static class CaptureChecks {
        [STAThread]
        public static int Main(string[] args) {
            Application.EnableVisualStyles();
            try {
                if(args.Length==4 && args[0]=="--d4-dev")ReplayCapture.ScoreTips(args[1],args[2],args[3]);
                else if(args.Length>0 && (args[0]=="--video-replay" || args[0]=="--video-replay-log"))VideoReplay.Run(args);
                else if(args.Length>0 && args[0]=="--locator")LocatorReplay.Run(args);
                else if(args.Length>0 && args[0]=="--locator-parity")LocatorReplay.Parity(args);
                else if(args.Length>0 && args[0]=="--replay")ReplayCapture.Run(args);
                else if(args.Length>1 && args[0]=="--check-models")Check.TrialParity(args.Skip(1).ToArray());
                else Check.CaptureSuite(args.Length>1?args[1]:"out/capture/DiceReader",args.Length>2?args[2]:null);
                return 0;
            }
            catch(Exception ex) {Console.Error.WriteLine(ex);return 1;}
        }
    }

    static partial class Check {
        internal static void TrialParity(string[] paths) {
            foreach(var path in paths) {
                switch(Path.GetFileNameWithoutExtension(path)) {
                    case "shape": case "guard": case "refine": case "interior": Parity(path,16,2,48,10); break;
                    case "token": case "alternate": Parity(path,32,1,32,26); break;
                    case "face": case "oriented": Parity(path,16,2,48,36); break;
                    case "apex": Parity(path,16,2,48,8); break;
                    case "arms": case "small": Parity(path,24,2,32,5); break;
                    default: throw new ArgumentException("Unknown trial model");
                }
            }
        }
        internal static void CaptureSuite(string app,string videoExample=null) {
            RunIsolated(()=>{
                DiagnosticChecks(fixtureRoot);
                RecordingRateChecks(fixtureRoot);
                Expect(typeof(ReaderForm).Assembly.GetType("Dice.RollLab")==null,"Capture excludes the Studio compositor");
                LiveChecks();
                CameraScenes();
                CollectionChecks();
                var watch=new StillCapture(0);
                var f=new Frame(240,160,new byte[240*160*4]);
                var moved=new Frame(240,160,new byte[240*160*4]);
                for(int y=0;y<8;y++)for(int x=0;x<8;x++)moved.Data[(y*240+x)*4]=200;
                Expect(!watch.Ready(f,200) && !watch.Ready(f,799),"key bounce");
                for(int i=800;i<=1200;i+=100)Expect(!watch.Ready(f,i),"not settled");
                Expect(!watch.Ready(moved,1300),"shake resets wait");
                Expect(!watch.Ready(null,1800) && !watch.Ready(moved,1900),"driver stall");
                for(int i=2000;i<2400;i+=100)Expect(!watch.Ready(moved,i),"fresh views required");
                Expect(watch.Ready(moved,2400) && watch.Expired(8000) && !watch.Ready(moved,8100),"bounded wait");
                string root=Path.GetFullPath(app)+Path.DirectorySeparatorChar;
                Expect(ReaderForm.CheckoutCaptures(root)==Path.GetFullPath("../local-data/incoming"),
                    "checkout snapshots follow the executable");
                Expect(ReaderForm.CheckoutCaptures(Path.GetPathRoot(Path.GetFullPath(root)))==null,
                    "portable copy uses Windows storage");
                SmallLocatorChecks(root);
                using var detector=DieLocator.Bundled(root);
                var foreground=Frame.Load(root+"sample/mixed.png");
                var clear=Frame.Load(root+"sample/mixed-empty.png");
                var found=detector.Locate(foreground,null,out var issue);
                Console.WriteLine("Cold start: "+found.Length+" "+issue+" "+string.Join(" ",found));
                Console.WriteLine("Clear: "+detector.Locate(clear,null,out issue).Length+" "+issue);
                var reader=new AutomaticReader(detector.Locate);
                int calls=0;
                long now=0;
                Read ReadDie(Frame frame,Rectangle box) {
                    calls++;
                    return new Read{Box=box,Accepted=true,Sides=6,Guess=3};
                }
                void Feed(Frame frame,int n=15) {
                    for(int i=0;i<n;i++)reader.Observe(frame,now+=100,ReadDie);
                }
                Feed(clear);
                Expect(reader.Clear && reader.Background==null,"never subtract a tray from its own roll");
                var emptyId=reader.RollId;
                Feed(foreground);
                Expect(reader.RollId!=emptyId && reader.Background==clear && reader.Decision?.Dice.Count==6,"previous clear scene used for six dice");
                int held=calls;
                var first=reader.RollId;
                Feed(foreground,40);
                Expect(calls==held && reader.RollId==first,"no duplicate reads while stationary");
                Feed(clear);
                Expect(reader.Clear && reader.RollId!=first,"clear tray releases previous roll");
                Feed(foreground);
                Expect(reader.Decision?.Dice.Count==6 && reader.RollId!=first,"reroll at same positions");
                Expect(reader.Stale(now+900) && reader.Decision==null,"stale stream drops old labels");
                reader.Reset();
                Feed(foreground);
                Expect(reader.Decision?.Dice.Count==6 && reader.Background==null,"cold start with dice visible");
                var firstClock=reader.RollId;
                Feed(clear,1);
                Expect(reader.RollId!=firstClock && reader.Decision==null,"never reuse moved roll");
                Feed(clear);
                Expect(reader.Clear,"recover after motion");
                Feed(f,1);
                Expect(reader.Background==null && reader.Decision==null,"format change drops reference");

                reader.Reset();
                Feed(f,3);
                var untouched=reader.RollId;
                reader.HoldReview(f,new[]{new Rectangle(0,0,14,14)});
                int beforeHold=calls;
                Feed(f,25);
                Expect(calls==beforeHold && reader.RollId==untouched,"manual box held before model vote");
                Feed(moved,4);
                Expect(reader.RollId!=untouched,"small change inside manually added box clears corrections");

                using(var form=new ReaderForm(root+"marks.onnx",fixtureRoot))
                using(var log=form.StartDiagnostics(10)) {
                    Expect(form.CaptureRoot==Path.Combine(Path.GetFullPath(fixtureRoot),"captures"),
                        "isolated snapshots stay outside the review queue");
                    Expect(form.DisplayedRoll==null,"no demo inference during construction");
                    int lookups=0;
                    var lookup=new TaskCompletionSource<DeviceInformation[]>();
                    VideoMode simulatedMode=null;
                    form.EnableCapture(enumerate:()=>{lookups++;return lookup.Task;},activeMode:()=>simulatedMode);
                    form.StartPosition=FormStartPosition.Manual;
                    form.Location=new Point(-10000,-10000);form.ShowInTaskbar=false;
                    form.Show();Application.DoEvents();
                    void Screen(string name) {
                        Application.DoEvents();
                        using(var b=new Bitmap(form.Width,form.Height)) {
                            form.DrawToBitmap(b,new Rectangle(Point.Empty,b.Size));
                            b.Save("out/evaluations/capture/"+name+".png",System.Drawing.Imaging.ImageFormat.Png);
                        }
                    }
                    Expect(lookups==1 && form.DisplayedRoll==null,"startup requests the camera once");
                    lookup.SetResult(Array.Empty<DeviceInformation>());
                    Application.DoEvents();
                    var cameraButton=form.Controls.OfType<Panel>().SelectMany(p=>p.Controls.OfType<Button>())
                        .Single(b=>b.Text=="Start camera");
                    Expect(cameraButton.Enabled && form.DisplayedRoll==null &&
                        form.Controls.OfType<Panel>().SelectMany(p=>p.Controls.OfType<Label>())
                            .Any(l=>l.Text=="No camera found"),"no camera leaves a retry without a demo");
                    Screen("no-camera");
                    form.Demo(true);
                    Screen("main");
                    Expect(form.DisplayedTotal==40,"explicit mixed demo");
                    var toggle=form.Controls.OfType<Button>().Single(b=>b.Text=="More tools");
                    toggle.PerformClick();
                    Expect(toggle.Text=="Back","advanced tools");
                    toggle.PerformClick();
                    Expect(form.DisplayedTotal==40,"return to automatic tools");
                    int windows=Application.OpenForms.Count;
                    void Key(Keys key) {
                        Control target=form;
                        while(target is ContainerControl c && c.ActiveControl!=null)target=c.ActiveControl;
                        var msg=Message.Create(target.Handle,0x100,(IntPtr)key,IntPtr.Zero);
                        Expect(target.PreProcessMessage(ref msg),"keyboard routing "+key);
                    }
                    AngleChecks(form,Screen,Key);
                    LensChecks(form);
                    Key(Keys.Space);
                    var editor=form.Editor;
                    var session=editor.Session;
                    Expect(editor.Parent==form && editor.Visible && !toggle.Visible && Application.OpenForms.Count==windows,"inline review");
                    var firstRead=form.DisplayedRoll.Dice.OrderBy(d=>d.Box.Left).First();
                    Expect(session.Remaining==5 && session.Suggested && session.Sides==firstRead.Sides &&
                        session.Score==firstRead.Guess.ToString() && session.Items.Count==0,"latest read, unconfirmed");
                    Screen("labels");
                    void Press(Keys key) {Expect(form.Editor.HandleKey(key),key.ToString());}
                    Press(Keys.Control|Keys.S);
                    Expect(!Directory.Exists(session.Folder),"an unconfirmed save writes nothing");
                    Key(Keys.Tab);Press(Keys.Shift|Keys.Tab);
                    Expect(session.Sides==firstRead.Sides,"type cycle");
                    void Choose(int n) {
                        for(int i=0;i<6 && form.Editor.Session.Sides!=n;i++)Press(Keys.Tab);
                    }
                    session.DieSet="mint";session.DieId="mint-1";
                    Choose(10);Press(Keys.D0);Press(Keys.Enter);
                    Expect(session.Items[0].text=="0" && session.Items[0].value==10,"printed zero");
                    Press(Keys.Control|Keys.Z);Press(Keys.Control|Keys.Right);
                    Expect(session.DieSet=="mint" && session.DieId=="mint-1","undo preserves individual ID and set");
                    Choose(20);Press(Keys.D2);Press(Keys.D0);Press(Keys.Enter);
                    Expect(session.Items[0].value==20 && session.Items[0].suggested,"edited proposal");
                    Choose(4);Press(Keys.D8);Press(Keys.Enter);
                    Expect(session.Items.Count==1,"reject impossible result");
                    Press(Keys.U);Press(Keys.Enter);
                    Expect(!session.Items[1].readable,"unreadable");
                    for(int i=0;i<4;i++)Press(Keys.Delete);
                    Press(Keys.A);Press(Keys.Shift|Keys.Down);Press(Keys.M);Choose(6);Press(Keys.D4);Press(Keys.Enter);
                    Expect(session.Items.Count==3 && !session.Items[2].suggested && session.Items[2].mark_xywh!=null,"missed die with scoring box");
                    Key(Keys.Enter);
                    Expect(form.Editor==null && File.Exists(Path.Combine(session.Folder,"annotation.json")),"return to reader");
                    Expect(!session.Complete && !session.Empty && session.SkippedBoxes.Count()==4 &&
                        form.DisplayedTotal==null && Labels(session).Contains("\"complete\":false") &&
                        Labels(session).Contains("\"die_id\":\"mint-1\""),"draft suppresses partial total and saves identity");
                    form.LabelSnapshot();
                    var again=form.Editor.Session;
                    Expect(again.DieSet=="mint" && File.ReadAllText(Path.Combine(session.Folder,"annotation.json")).Contains("\"set\":\"mint\""),
                        "individual set survives save and revisit");
                    Expect(again.Revisited && again.Score=="20" && again.Sides==20 && again.Remaining==6 &&
                        again.DieId=="mint-1" && again.Items.Count==0,"same roll reopens skipped boxes and IDs");
                    var json=again.Snapshot.PredictionJson;
                    Expect(json.Contains("\"total\":40"),"corrections never replace predictions");
                    var priorLabels=Labels(session);
                    Press(Keys.N);
                    Press(Keys.Escape);
                    Expect(form.Editor!=null && !Directory.Exists(again.Folder),"discard asks before dropping edits");
                    Press(Keys.Escape);
                    Expect(form.Editor==null && !Directory.Exists(again.Folder) && Labels(session)==priorLabels,
                        "discarding changes preserves the earlier save");
                    form.Demo(true);
                    form.LabelSnapshot();
                    Expect(!form.Editor.Session.Revisited && form.Editor.Session.Remaining==5,"new roll drops corrections");
                    var mixed=form.Editor.Session;
                    var rejected=mixed.Body;
                    Key(Keys.N);
                    Expect(mixed.NoDieBoxes.Single()==rejected && mixed.Items.Count==0 && mixed.Remaining==4,
                        "No die advances without confirming a value");
                    Press(Keys.Control|Keys.Z);
                    Expect(!mixed.NoDieBoxes.Any() && mixed.Body==rejected && mixed.Suggested && mixed.Score=="3",
                        "undo restores rejected suggestion");
                    Key(Keys.Enter);
                    var second=mixed.Body;
                    Press(Keys.Control|Keys.Right);
                    var adjusted=mixed.Body;
                    var rejectButton=form.Editor.Controls.OfType<Panel>().SelectMany(p=>p.Controls.OfType<Button>())
                        .Single(b=>b.Text.StartsWith("No die"));
                    rejectButton.PerformClick();
                    Expect(second!=adjusted && mixed.NoDieBoxes.Single()==adjusted,"button rejects adjusted region");
                    Press(Keys.Control|Keys.Z);
                    Expect(mixed.Body==adjusted && mixed.Items.Count==1 && !mixed.NoDieBoxes.Any(),"mixed undo order");
                    for(int i=0;i<5;i++)Key(Keys.N);
                    Key(Keys.Enter);
                    string Labels(LabelSession data)=>File.ReadAllText(Path.Combine(data.Folder,"annotation.json"));
                    string Box(Rectangle r)=>$"[{r.X},{r.Y},{r.Width},{r.Height}]";
                    Expect(form.DisplayedTotal==3 && Labels(mixed).Contains("\"empty\":false") &&
                        Labels(mixed).Contains("\"no_die_boxes\":[{\"box_xywh\":"+Box(adjusted)) &&
                        Labels(mixed).Contains("\"proposal_xywh\":"+Box(second)),"mixed labels and original proposal");
                    form.LabelSnapshot();
                    var reopened=form.Editor.Session;
                    Expect(reopened.Revisited && reopened.Remaining==0 && reopened.NoDieBoxes.Count()==5,
                        "same roll keeps rejected regions");
                    Key(Keys.N);
                    Key(Keys.Enter);
                    Expect(reopened.Empty && reopened.NoDieBoxes.Count()==6 && form.DisplayedRoll.Dice.Count==0 &&
                        Labels(reopened).Contains("\"dice\":[]"),"all rejected means no dice");
                    form.LabelSnapshot();
                    Expect(form.Editor.Session.Body.IsEmpty && form.Editor.Session.NoDieBoxes.Count()==6,"empty review remembered");
                    Press(Keys.Control|Keys.Z);
                    Expect(form.Editor.Session.Body==rejected,"can restore a previous rejection");
                    Press(Keys.Escape);Press(Keys.Escape);
                    form.Demo(true);
                    form.LabelSnapshot();
                    var manual=form.Editor.Session;
                    var blank=new Rectangle(55,350,100,100);
                    Key(Keys.A);
                    manual.SelectBody(blank);
                    Key(Keys.N);
                    Expect(manual.NoDieBoxes.Single()==blank && manual.Total==7 && manual.Remaining==5,
                        "manually labeled background keeps all suggestions");
                    Screen("no-die");
                    for(int i=0;i<7;i++)Key(Keys.Enter);
                    Expect(form.DisplayedTotal==40 && Labels(manual).Contains("\"proposal_xywh\":null"),
                        "manual negative has no proposal and leaves actual dice intact");
                    form.Demo(true);
                    long when=0;
                    void Stream(Frame image, int n) {
                        for(int i=0;i<n;i++)form.ReceiveFrame(image,when+=110);
                    }
                    Stream(foreground,12);
                    Console.WriteLine("Cold-start sample with installed models: "+form.DisplayedRoll?.Status+" "+string.Join(", ",form.DisplayedRoll.Dice.Select(d=>d.Text)));
                    Expect(form.DisplayedRoll.Dice.Count==6 && form.DisplayedTotal==40,"live startup with dice already present");
                    form.PressWithCamera(Mode(1920,1080,30),when,()=>form.SimulatePollGap(foreground));
                    Key(Keys.F9);
                    Expect(form.ActiveRecording==null,"recording requires a camera");
                    form.PressWithCamera(Mode(1200,800,30),when,()=>Key(Keys.F9));
                    var clip=form.ActiveRecording;
                    Expect(clip!=null,"F9 starts recording with a fresh camera");
                    int tick=0;
                    void RecordScene(Frame input,int count=12) {
                        for(int i=0;i<count;i++) {
                            for(int j=0;j<3;j++) {
                                form.DeliverVideo(input,tick++*1000.0/30);
                                System.Threading.Thread.Sleep(30);
                            }
                            form.ReceiveFrame(form.TakeVideo(),when+=100);
                        }
                    }
                    RecordScene(foreground);
                    Screen("recording");
                    Key(Keys.F8);
                    Expect(form.Editor==null && form.DisplayedTotal==40,"diagnostic flag keeps held result");
                    RecordScene(clear);
                    Expect(form.DisplayedRoll.Dice.Count==0,"available clear frame becomes a reference");
                    RecordScene(foreground);
                    form.PressWithCamera(Mode(1200,800,30),when,()=>Key(Keys.Space));
                    string captured=Path.GetFileName(form.Editor.Session.Folder);
                    form.DeliverVideo(clear,5000);
                    Expect(form.TakeVideo()==null,"editing pauses the independent camera feed");
                    Key(Keys.Escape);
                    tick+=90;
                    RecordScene(foreground,1);
                    Key(Keys.F9);
                    clip.Completion.GetAwaiter().GetResult();
                    form.CheckRecordingFinished();
                    Expect(form.ActiveRecording==null && clip.Written+clip.Dropped==111 &&
                        File.Exists(clip.Video) && new FileInfo(clip.Video).Length>1024,"F9 finalizes the video");
                    var eventsFile=Path.Combine(Path.GetDirectoryName(clip.Video),"events.jsonl");
                    var timeline=File.ReadAllLines(eventsFile);
                    Expect(timeline.First().Contains("\"nominal_fps\":30") && clip.Elapsed==3667 &&
                        Math.Abs(clip.Rate-30)<.1 && timeline.Count(line=>line.Contains("\"kind\":\"sample\""))==37,
                        "30 real exposures per second with 10 reader samples per second");
                    Expect(timeline.Any(line=>line.Contains("\"flag\"")) &&
                        timeline.Count(line=>line.Contains("\"kind\":\"frame\""))==clip.Written &&
                        timeline.Last().Contains("\"kind\":\"end\""),"F8 joins the clip timeline");
                    Expect(timeline.Any(line=>line.Contains("\"snapshot\"") && line.Contains(captured)
                        && !line.Contains("\"image_ms\":null")),"snapshot time links to its selected video exposure");
                    if(videoExample!=null) {
                        Directory.CreateDirectory(videoExample);
                        File.Copy(clip.Video,Path.Combine(videoExample,"roll.mp4"));
                        File.Copy(eventsFile,Path.Combine(videoExample,"events.jsonl"));
                    }
                    Expect(form.DisplayedTotal==40,"automatically counted real model replay");
                    form.WaitForPhoto(when);
                    Stream(foreground,13);
                    Expect(form.Editor!=null && form.Editor.Session.Sides==8 && form.Editor.Session.Score=="3","snapshot predicts the same print on identical pixels");
                    Key(Keys.D5);
                    Key(Keys.Enter);
                    for(int i=0;i<5;i++) Key(Keys.Enter);
                    Key(Keys.Enter);
                    Expect(form.DisplayedTotal==42,"reviewed values shown after saving");
                    Stream(foreground,5);
                    Expect(form.DisplayedTotal==42,"stationary corrections held");
                    Expect(form.CanLabelHeld(when),"reviewed roll can reopen without taking a new photo");
                    form.LabelHeld();
                    Expect(form.Editor.Session.Revisited && form.Editor.Session.Score=="5" &&
                        form.Editor.Session.Prediction.Total==40 && !form.Editor.Session.Confirmed,
                        "review uses the same fresh exposure with the machine output kept separate");
                    Key(Keys.Escape);
                    Screen("reviewed");
                    form.WaitForPhoto(when);
                    Stream(foreground,13);
                    Expect(form.Editor.Session.Revisited && form.Editor.Session.Score=="5","repeat Space uses latest corrections");
                    Key(Keys.Escape);
                    Stream(clear,12);
                    Stream(foreground,12);
                    Expect(form.DisplayedTotal==40,"motion drops old corrections on identical reroll");
                    form.WaitForPhoto(when);
                    Stream(clear,13);
                    Expect(form.Editor!=null && form.Editor.Session.Body.IsEmpty,"snapshot follows movement after keypress");
                    var none=form.Editor.Session;
                    Key(Keys.Enter);
                    Expect(none.Empty && File.Exists(Path.Combine(none.Folder,"annotation.json")),"zero dice reviewed without a special key");
                    form.WaitForPhoto(when);
                    Stream(null,74);
                    Expect(form.Editor==null && form.DisplayedRoll==null,"stalled snapshot cancelled");
                    // Two exposures with identical layout and a small print change.
                    // The predictor reads a single mark inside the generated die.
                    var plain=new Frame(1280,720,new byte[1280*720*4]);
                    var three=Patch(plain,400,300,160,200);
                    // A uniform gray square can be a negative for the learned
                    // locator. Use a rendered body and control only its center
                    // pixel for the snapshot pairing test.
                    var body=foreground.Sample(found[0],160,160);
                    for(int row=0;row<160;row++)
                        Array.Copy(body.Data,row*640,three.Data,((300+row)*three.W+400)*4,640);
                    three=Patch(three,480,380,6,200);
                    var five=Patch(three,480,380,6,30);
                    three.CaptureLens=AngleGuide.Calibrated(three.Full.Size,900,905,640,360);
                    five.CaptureLens=AngleGuide.Calibrated(five.Full.Size,1000,1005,620,380);
                    int passes=0;
                    Read Printed(Frame image,Rectangle box) {
                        passes++;
                        int guess=image.Data[(380*image.W+480)*4]==30?5:3;
                        return new Read {Box=box,Sides=6,Guess=guess,Accepted=true};
                    }
                    void Send(Frame image,int n) {
                        for(int i=0;i<n;i++)form.ReceiveFrame(image,when+=110,Printed);
                    }
                    // The negotiated mode reports 4K. Use the delivered 720p
                    // dimensions for advice even if that mode changed in flight.
                    simulatedMode=Mode(3840,2160,30);
                    Send(plain,14);
                    var advisory=form.Controls.OfType<Label>().Single(l=>l.Text.StartsWith("Unsupported resolution"));
                    var preview=form.Controls.OfType<PictureBox>().Single();
                    Expect(advisory.Visible && advisory.Top>=preview.Bottom,"resolution message leaves the tray visible");
                    Screen("camera-advice");
                    form.WaitForPhoto(when);
                    Send(plain,13);
                    Expect(form.Editor.Session.Snapshot.Reference==null,
                        "automatic reference from this roll is never saved with the photo");
                    Key(Keys.Escape);
                    Send(three,14);
                    int lockedCalls=passes;
                    var priorId=form.CaptureRollId;
                    Expect(form.DisplayedTotal==3,"live decision before snapshot");
                    Send(five,1);
                    Expect(form.CanLabelHeld(when) && !form.CanLabelHeld(when+901),"pin only a fresh held reading");
                    string[] Saved()=>Directory.GetFiles(form.CaptureRoot,"annotation.json",SearchOption.AllDirectories);
                    var earlier=Saved();
                    form.PressWithCamera(simulatedMode,when,()=>Key(Keys.Shift|Keys.Space));
                    var quick=Saved().Except(earlier).Single();
                    Expect(form.Editor==null && passes==lockedCalls && form.DisplayedTotal==3 &&
                        File.ReadAllText(quick).Contains("\"confirmed_as_shown\":true") &&
                        File.ReadAllText(quick).Contains("\"value\":3") &&
                        Frame.Load(Path.Combine(Path.GetDirectoryName(quick),"frame.png")).Data[(380*five.W+480)*4]==200,
                        "Shift+Space saves the displayed value and exact selected exposure without editing");
                    form.PressWithCamera(simulatedMode,when,()=>Key(Keys.Shift|Keys.Space));
                    Expect(Saved().Length==earlier.Length+1,"quick save ignores repeated keys on one roll");
                    form.PressWithCamera(simulatedMode,when,()=>Key(Keys.Space));
                    Expect(form.Editor!=null && Application.OpenForms.Count==windows,"first camera Space opens inline labels directly");
                    var pinned=form.Editor.Session;
                    Expect(!Directory.Exists(pinned.Folder),"opening the editor creates no capture");
                    var originalPixels=pinned.Image;
                    var pinnedData=new System.Web.Script.Serialization.JavaScriptSerializer()
                        .Deserialize<System.Collections.Generic.Dictionary<string,object>>(
                            pinned.Snapshot.PredictionJson);
                    Expect((string)pinnedData["collection"]=="pool" && (string)pinnedData["set"]=="" &&
                        !pinnedData.ContainsKey("session_sets") &&
                        (string)pinnedData["session"]==Directory.GetParent(pinned.Folder).Name &&
                        !File.Exists(Path.Combine(fixtureRoot,"splits.json")),"automatic session has no split or required IDs");
                    CheckPinnedLens(pinned,pinnedData,three.CaptureLens);
                    Expect(passes==lockedCalls && pinned.Score=="3" && ReferenceEquals(pinned.Image,three) &&
                        originalPixels.Data[(380*five.W+480)*4]==200 && (int)pinnedData["total"]==3 &&
                        (bool)pinnedData["confirmed_frame"] && pinnedData["live_decision"]==null,
                        "Space pins the chosen exposure and its exact vote without re-reading");
                    Key(Keys.Escape);
                    Expect(!Directory.Exists(pinned.Folder) && File.Exists(quick) && Saved().Length==earlier.Length+1,
                        "discard leaves only the earlier quick save");
                    form.WaitForPhoto(when);
                    Send(five,13);
                    var fresh=form.Editor.Session;
                    var savedPixels=fresh.Image;
                    var codec=new System.Web.Script.Serialization.JavaScriptSerializer();
                    var snapshot=codec.Deserialize<System.Collections.Generic.Dictionary<string,object>>(
                        fresh.Snapshot.PredictionJson);
                    var live=(System.Collections.Generic.Dictionary<string,object>)snapshot["live_decision"];
                    var hashes=(System.Collections.Generic.Dictionary<string,object>)snapshot["model_sha256"];
                    Expect(hashes.Count==13 && hashes.ContainsKey("locator.onnx")
                        && hashes.ContainsKey("marks.onnx") && hashes.Values.All(v=>((string)v).Length==64)
                        && ((string)snapshot["reader_sha256"]).Length==64 && snapshot["reader_version"]!=null &&
                        snapshot["camera_settings"]==null && snapshot["camera_fps"]==null,"reader provenance without camera");
                    Expect(priorId==form.CaptureRollId && passes==lockedCalls+1 && fresh.Score=="5" &&
                        savedPixels.Data[(380*five.W+480)*4]==30 && (int)snapshot["total"]==5 &&
                        !(bool)snapshot["confirmed_frame"] && (int)live["total"]==3 && (string)live["roll_id"]==priorId,
                        "one fresh read of the saved print, live vote recorded separately");
                    Expect(fresh.Snapshot.Reference!=null,"retain preceding empty tray for replay");
                    Key(Keys.Escape);
                    Expect(!Directory.Exists(fresh.Folder),"discard drops the fresh photo and its reference");
                    Send(five,2);
                    Expect(passes==lockedCalls+1 && form.DisplayedTotal==3,"snapshot leaves the live vote intact");

                    // The live vote must not leak into a different roll.
                    form.WaitForPhoto(when);
                    Send(plain,13);
                    var next=form.Editor.Session;
                    Expect(priorId!=form.CaptureRollId && next.Body.IsEmpty &&
                        !next.Snapshot.PredictionJson.Contains("\"total\":3"),
                        "movement during Space cannot attach the old live result");
                    Key(Keys.Escape);

                    int beforePending=passes;
                    Send(three,1);
                    form.WaitForPhoto(when,true);
                    for(int i=0;i<9 && form.Editor==null;i++)Send(three,1);
                    Expect(form.Editor!=null && passes==beforePending+3 && form.Editor.Session.Score=="3" &&
                           form.Editor.Session.Confirmed,"Space during acquisition uses the first decision without a fourth read");
                    Key(Keys.Escape);
                    Send(three,10);
                    var warnedRoll=form.DisplayedRoll;
                    warnedRoll.Problem=DieLocator.Clipped;
                    var visibleDie=warnedRoll.Dice.Single();
                    var priorFiles=Saved();
                    void SaveShown(long time)=>form.PressWithCamera(simulatedMode,time,()=>Key(Keys.Shift|Keys.Space));
                    SaveShown(when+901);
                    Expect(Saved().Length==priorFiles.Length,"stale warning cannot save");
                    visibleDie.Accepted=false;
                    SaveShown(when);
                    Expect(Saved().Length==priorFiles.Length,"a question mark needs an edit before saving");
                    visibleDie.Accepted=true;
                    SaveShown(when);
                    string checkedPhoto=Saved().Except(priorFiles).Single();
                    Expect(form.DisplayedTotal==null && form.Editor==null &&
                        File.ReadAllText(checkedPhoto).Contains("\"value\":3") &&
                        File.ReadAllText(checkedPhoto).Contains("\"confirmed_as_shown\":true") &&
                        File.ReadAllText(Path.Combine(Path.GetDirectoryName(checkedPhoto),"prediction.json"))
                            .Contains(DieLocator.Clipped),
                        "human confirmation preserves the machine warning and withheld total");
                    SaveShown(when);
                    Expect(Saved().Length==priorFiles.Length+1,"only one confirmation for the warned roll");
                    simulatedMode=null;
                    Send(plain,1);
                    Expect(!advisory.Visible,"no camera warnings after disconnect");
                    var more=form.Controls.OfType<Button>().Single(b=>b.Text=="More tools");
                    more.PerformClick();
                    form.ObserveAdvanced(clear);
                    string firstAdvanced=form.CaptureRollId;
                    form.ObserveAdvanced(clear);
                    Expect(form.CaptureRollId==firstAdvanced,"unchanged advanced frame keeps roll");
                    form.ObserveAdvanced(foreground);
                    Expect(form.CaptureRollId!=firstAdvanced,"advanced motion without reference starts new roll");
                    var wide=new Frame(3840,2160,new byte[3840*2160*4]);
                    form.ObserveAdvanced(wide);
                    var emptyAdvanced=form.CaptureRollId;
                    var tiny=Patch(wide,111,111,48,200);
                    for(int i=0;i<3;i++)form.ObserveAdvanced(tiny);
                    Expect(form.CaptureRollId!=emptyAdvanced,"advanced view observes small 4K motion");
                    var advancedId=form.CaptureRollId;
                    form.ResetCaptureRoll();
                    Expect(form.CaptureRollId!=advancedId,"camera setting change invalidates advanced labels");
                    more.PerformClick();
                    Stream(foreground,12);
                    form.PressWithCamera(Mode(1200,800,30),when,()=>Key(Keys.F9));
                    var lastClip=form.ActiveRecording;
                    tick=0;
                    RecordScene(foreground,2);
                    form.Close();
                    Expect(lastClip!=null && lastClip.Ended && File.Exists(lastClip.Video),
                        "closing the form finishes an active clip");
                }
                VerifyDiagnostics(fixtureRoot);
            });
            Console.WriteLine(tests+" capture checks passed");
        }
    }
}
