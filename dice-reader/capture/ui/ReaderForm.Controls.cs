using System;
using System.Drawing;
using System.Linq;
using System.Threading.Tasks;
using System.Windows.Forms;
using DeviceInformation=Windows.Devices.Enumeration.DeviceInformation;

namespace Dice {
    sealed partial class ReaderForm {
        bool simpleView;
        Button options;
        internal void EnableCapture(bool preview=false, Func<Task<DeviceInformation[]>> enumerate=null,
                                    Func<VideoMode> activeMode=null) {
            Text="Dice Reader";
            canvas.Paint-=PaintResults;
            canvas.Paint+=PaintCapture;
            EnableCameraAdvice(activeMode??(()=>camera?.Active));
            var top=Controls.OfType<Button>().ToArray();
            var advanced=sidebar.Controls.Cast<Control>().Where(c=>c.Top>=119 && c!=inspector && c!=teaching).ToArray();
            var oldSave=advanced.Single(c=>c.Text=="Save raw frame + result");
            var save=ActionAt(sidebar,"Snapshot + label",16,274,274,RequestCapture);
            var simple=Add(sidebar,new Panel(),0,131,306,440);
            var snapshot=ActionAt(simple,"Label snapshot      Space",16,0,274,RequestCapture,true);
            snapshot.Height=46;
            ActionAt(simple,"Save as shown   Shift+Space",16,55,274,QuickSave);
            TextAt(simple,"F8 flags an issue locally.",16,94,274,28,14,Teal,true);
            ActionAt(simple,"Set empty tray",16,132,132,()=>ReadCurrent(true));
            ActionAt(simple,"Read now    R",156,132,134,()=>ReadCurrent(false));
            TextAt(simple,"Start with dice in view. On printed mats, set an empty tray first. Check the count on each roll.",16,169,274,76,15,Gray);
            TextAt(simple,"Label a photo",16,245,274,30,18,Color.White,true);
            TextAt(simple,"Check the count and values. Shift+Space confirms them. Space edits. Ctrl+Space takes a new photo.",16,275,274,84,15,Gray);
            ActionAt(simple,"Open photo",16,365,132,OpenCapturePhoto);
            recordButton=ActionAt(simple,"Record   F9",156,365,134,ToggleRecording);
            ActionAt(simple,"New roll  Ctrl+R",16,404,132,NextCaptureRoll).Height=34;
            ActionAt(simple,"Recordings",156,404,134,OpenRecordings).Height=34;
            recordingTimer.Tick+=(s,e)=>UpdateRecording();
            var guides=ActionAt(this,"Angle guides   G",ClientSize.Width-310,15,140,ConfigureAngles);
            guides.Anchor=AnchorStyles.Right|AnchorStyles.Top;
            options=ActionAt(this,"More tools",ClientSize.Width-162,15,140,()=>SetSimpleView(!simpleView));
            options.Anchor=AnchorStyles.Right|AnchorStyles.Top;

            void SetSimpleView(bool basic) {
                if(!basic)StopRecording();
                diagnostics?.Event("mode",rollId,new {automatic=basic});
                simpleView=basic;
                advancedAnchor=null;
                advancedDetail=null;
                captureTimer.Stop();
                timer.Stop();
                RestorePrediction();
                foreach(var b in top)b.Visible=!basic;
                options.Text=basic?"More tools":"Back";
                options.Left=basic?ClientSize.Width-162:202;
                options.Width=basic?140:80;
                options.Anchor=basic?AnchorStyles.Right|AnchorStyles.Top:AnchorStyles.Left|AnchorStyles.Top;
                origin.Left=basic?212:292;
                origin.Width=Math.Max(1,ClientSize.Width-origin.Left-(basic?325:603));
                simple.Visible=basic;
                guides.Visible=basic;
                foreach(var c in advanced)c.Visible=!basic && c!=oldSave;
                save.Visible=!basic;
                pause.Visible=!basic;
                start.Width=basic?274:132;
                lockOnRead.Visible=!basic;
                if(basic) {
                    mode.SelectedIndex=0;
                    teaching.Visible=inspector.Visible=false;
                    if(camera!=null) BeginAutomatic();
                    else DisplayReview();
                } else {
                    ShowInspector();
                    if(camera!=null && !locked && !paused) {
                        ResetCaptureRoll();
                        burst.Reset();
                        ClearResult(empty==null?"Set a reference or return to automatic mode":"Waiting for a still roll");
                        fresh=clock.ElapsedMilliseconds;
                        timer.Start();
                    }
                }
            }
            // Studio opens the device asynchronously and starts its timer after
            // setting the button text. Take ownership once that handler returns.
            start.TextChanged+=(s,e)=>{
                if(camera==null) {
                    captureTimer.Stop();
                    FlushPolls(clock.ElapsedMilliseconds);
                    StopRecording();
                    diagnostics?.Event("camera_stopped",rollId);
                    automatic.Reset(null,"camera_stopped");
                    lastLabels=null;reviewedRoll=machineRoll=null;
                } else if(simpleView && IsHandleCreated) {
                    BeginInvoke(new Action(()=>{if(!IsDisposed && simpleView && camera!=null)BeginAutomatic();}));
                }
            };

            cameraSettings.Click+=(s,e)=>{StopRecording();if(simpleView && camera!=null)BeginAutomatic();};
            mode.SelectedIndexChanged+=(s,e)=>{if(simpleView)teaching.Visible=inspector.Visible=false;};
            captureTimer.Tick+=(s,e)=>PollCapture();
            FormClosing+=(s,e)=>{if(Editor!=null && !Editor.AllowClose())e.Cancel=true;};
            liveModel = new Lazy<PolyReader>(()=>new PolyReader(Root));
            FormClosed+=(s,e)=>{
                FlushPolls(clock.ElapsedMilliseconds);
                StopRecording();
                UpdateRecording(true);
                recordingTimer.Dispose();
                captureTimer.Dispose();
                automatic.Stop();
                liveDetector.Dispose();
                photoDetector?.Dispose();
                if(liveModel.IsValueCreated)liveModel.Value.Dispose();
            };
            liveDetector=DieLocator.Bundled(Root);
            automatic=new AutomaticReader(liveDetector.Locate){Log=diagnostics};
            photoDetector=DieLocator.Bundled(Root);
            liveDetector.Measure=photoDetector.Measure=diagnostics!=null;
            SetSimpleView(true);
            if(preview) {
                // Explicit command-line previews must never photograph the user.
                Demo(true);
                return;
            }
            ShowInput(null,"CAMERA");
            ClearResult("Looking for a camera");
            start.EnabledChanged+=(s,e)=>{
                if(!start.Enabled || camera!=null || current!=null || choices!=null)return;
                ShowInput(null,"OFFLINE");
                ClearResult(devices.Text.StartsWith("No cameras")?"No camera found":"Camera unavailable");
                detail.Text="Connect a camera or check camera access, then press C to retry.";
                caption.Text="You can also open a photo with O or choose More tools for demos.";
            };
            // Wait for the window and its UI context before enumerating devices.
            Shown+=(s,e)=>{
                if(!IsDisposed && current==null && camera==null)StartStop(enumerate??Camera.List);
            };
        }

        void OpenCapturePhoto() {
            var before=rollId;
            OpenFile(0);
            if(camera!=null || (before==rollId && !cropped))return;
            if(before!=rollId)lastLabels=null;
            reviewedRoll=machineRoll=null;
            if(cropped && current!=null) {
                // Keep the original pixels and allow the editor to draw missed boxes.
                cropped=false;
                source="PHOTO    /    "+source.Substring(source.IndexOf('/')+1).Trim();
                origin.Text=source;
                DisplayAutomatic(AutomaticReader.Single(current,null,PredictPhoto,photoDetector.Locate,diagnostics,rollId));
                DisplayReview();
            }
        }

        protected override bool ProcessCmdKey(ref Message msg,Keys key) {
            bool repeated=(msg.LParam.ToInt64() & (1L<<30))!=0;
            if(key==Keys.F9 && Editor==null && simpleView) {
                if(!repeated && (snapshotWait==null || recording!=null))Guard(ToggleRecording);
                return true;
            }
            if(key==Keys.F8 && Editor==null) {
                if(!repeated) {
                    FlushPolls(clock.ElapsedMilliseconds);
                    bool marked=diagnostics?.Event("flag",rollId,new {reading=automatic.Reading,
                        pending=snapshotWait!=null,reviewed=reviewedRoll!=null && ReferenceEquals(shown,reviewedRoll),
                        result=ReaderLog.Reading(shown)})==true;
                    if(recording!=null && !finishing && recording.Mark("flag",rollId,current))
                        caption.Text="Issue marked in the video timeline. Space saves a photo.";
                    else caption.Text=marked?"Issue marked in the local log. Space saves a photo.":"Local diagnostics unavailable.";
                }
                return true;
            }
            if(Editor!=null) {
                if(repeated && (key==Keys.Space || key==Keys.Enter || key==Keys.Escape ||
                    (key==Keys.N && !Editor.ActiveControlIsTextBox)))return true;
                return Editor.HandleKey(key) || base.ProcessCmdKey(ref msg,key);
            }
            if(snapshotWait!=null) {
                if(key==Keys.Escape)EndWait("Snapshot cancelled");
                return true;
            }
            if(!sidebar.Enabled || devices.DroppedDown || mode.DroppedDown || kind.DroppedDown)
                return base.ProcessCmdKey(ref msg,key);
            Action act=null;
            if(key==(Keys.Control|Keys.R))act=NextCaptureRoll;
            else if(key==Keys.Space)act=RequestCapture;
            else if(key==(Keys.Shift|Keys.Space))act=QuickSave;
            else if(key==(Keys.Control|Keys.Space))act=()=>RequestCapture(true);
            else if(simpleView && key==Keys.C)act=()=>start.PerformClick();
            else if(simpleView && key==Keys.R)act=()=>ReadCurrent(false);
            else if(simpleView && key==Keys.O)act=OpenCapturePhoto;
            else if(simpleView && key==Keys.G)act=ToggleAngles;
            if(act==null)return base.ProcessCmdKey(ref msg,key);
            if(!repeated)Guard(act);
            return true;
        }

        void DisplayAutomatic(Roll result) {
            if(reviewedRoll!=null && ReferenceEquals(shown,reviewedRoll) && lastLabels!=null && lastLabels.SameRoll(rollId))return;
            if(result==null) {
                string message=automatic.Reading?"Reading dice...":"Waiting for a still roll";
                if(shown!=null || status.Text!=message) {
                    ClearResult(message);
                    caption.Text=automatic.Reading?"Space to label when ready":"Press R to read one frame.";
                }
                return;
            }
            if(ReferenceEquals(shown,result))return;
            confirmed=null;
            shown=result;
            retry.Visible=false;
            status.Width=footer.Width-30;
            bool live=camera!=null && ReferenceEquals(result,automatic.Decision);
            bool empty=result.Dice.Count==0;
            bool noDice=empty && (result.Problem=="" || result.Problem==AutomaticReader.NoDice);
            bool readable=LabelSession.ValuesShown(result);
            string count=result.Dice.Count==1?"1 die":result.Dice.Count+" dice";
            status.Text=result.Status;
            if(noDice)status.Text=AutomaticReader.NoDice;
            else if(result.Problem==DieLocator.Clipped)status.Text="A die may be cut off";
            else if(result.Problem==DieLocator.CloseDice)status.Text="Check for touching dice";
            else if(result.Problem=="Check dice" && readable)status.Text="Check the dice count";
            else if(!empty && !readable && (result.Problem=="" || result.Problem=="Check dice"))
                status.Text=result.Dice.Count==1?"Could not read this die":
                    "Read "+result.Dice.Count(d=>d.Accepted)+" of "+result.Dice.Count+" dice";
            status.ForeColor=result.Total.HasValue || noDice?Teal:Amber;
            detail.Text=string.Join("     ",result.Dice.Select(d=>d.Accepted?"d"+d.Sides+"   "+d.Guess:"?"));
            if(empty) {
                caption.Text=live && automatic.HeldEmpty
                    ?"Empty tray? Shift+Space confirms it. Press Space to add missed dice."
                    :"Press Space to add missed dice or confirm an empty tray.";
            } else if(!readable) {
                caption.Text="Press Space to fill in the missing values or correct the boxes.";
            } else {
                caption.Text=count+" found. Check the count and values. "+
                    (live?"Shift+Space confirms. Space edits.":"Press Space to edit.");
            }
            if(live && automatic.SingleFrame)caption.Text="Single frame. "+caption.Text;
            canvas.Invalidate();
        }
    }
}
