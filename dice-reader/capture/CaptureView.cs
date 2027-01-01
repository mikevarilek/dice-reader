using System;
using System.Drawing;
using System.Linq;
using System.Threading.Tasks;
using System.Windows.Forms;
using DeviceInformation=Windows.Devices.Enumeration.DeviceInformation;

namespace Dice {
    sealed partial class ReaderForm {
        readonly Timer captureTimer = new Timer { Interval=100 };
        AutomaticReader automatic;
        // WinML bindings and scratch buffers are mutable. Keep the live worker
        // independent from manual reads, the label editor and advanced tools.
        Lazy<PolyReader> liveModel;
        DieLocator liveDetector, photoDetector;
        Read PredictLive(Frame image, Rectangle box) => liveModel.Value.PredictLocated(image,box);
        Read PredictPhoto(Frame image, Rectangle box) => mixed.PredictLocated(image,box);
        StillCapture waiting;
        bool waitForDecision;
        LabelSession lastLabels;
        Frame advancedAnchor;
        TrayDetail advancedDetail;
        internal string CaptureRollId => rollId;

        internal void ResetCaptureRoll() {
            rollId=Guid.NewGuid().ToString("N");
            advancedAnchor=null;
            advancedDetail=null;
            lastLabels=null;
            human=original=null;
        }

        // Track throws even when More tools has no empty tray for recognition.
        internal void ObserveAdvanced(Frame image) {
            if(compact)return;
            var thumb=image.Sample(image.Full,240,160);
            if(advancedAnchor!=null) {
                advancedDetail.Changed(image);
                if(advancedDetail.Moved) {
                    ResetCaptureRoll();
                    burst.Reset();
                } else if(StillCapture.Changed(advancedAnchor,thumb))ResetCaptureRoll();
            }
            if(advancedAnchor==null) {
                advancedAnchor=thumb;
                advancedDetail=new TrayDetail(image);
            }
        }

        void NextCaptureRoll() {
            diagnostics?.Event("new_roll",rollId);
            if(!compact) { ResetCaptureRoll(); NewRoll(); return; }
            if(camera!=null)BeginAutomatic();
            else { ResetCaptureRoll(); ShowInput(null,"OFFLINE"); ClearResult("Open a photo or start the camera"); }
        }

        void ReadCurrent(bool emptyTray) {
            if(camera==null || current==null || !source.StartsWith("AUTO") || !automatic.Fresh(CaptureTime))
                throw new InvalidOperationException("Wait for a fresh camera frame.");
            if(emptyTray) {
                diagnostics?.Event("set_empty",rollId);
                SetEmpty();
                BeginAutomatic();
                return;
            }
            if(lastLabels!=null && lastLabels.SameRoll(rollId))
                throw new InvalidOperationException("This roll has corrections. Press Space to review or Ctrl+R for a new roll.");
            automatic.ReadNow(current,CaptureTime,PredictPhoto,photoDetector.Locate);
            DisplayAutomatic(automatic.Decision);
        }
        Roll human, original;
        int lastType=6;
        bool compact;
        long editingStarted, pausedDuration;
        Button options;
        Control[] underlying;
        internal LabelEditor Editor {get; private set;}
        long CaptureTime => clock.ElapsedMilliseconds - pausedDuration;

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
            TextAt(simple,"Check every die. Shift+Space saves this result. Space lets you correct it. Ctrl+Space takes a fresh photo.",16,275,274,84,15,Gray);
            ActionAt(simple,"Open photo",16,365,132,OpenCapturePhoto);
            recordButton=ActionAt(simple,"Record   F9",156,365,134,ToggleRecording);
            ActionAt(simple,"New roll  Ctrl+R",16,404,132,NextCaptureRoll).Height=34;
            ActionAt(simple,"Recordings",156,404,134,OpenRecordings).Height=34;
            recordingTimer.Tick+=(s,e)=>UpdateRecording();
            var guides=ActionAt(this,"Angle guides   G",ClientSize.Width-310,15,140,ConfigureAngles);
            guides.Anchor=AnchorStyles.Right|AnchorStyles.Top;
            options=ActionAt(this,"More tools",ClientSize.Width-162,15,140,()=>Toggle(!compact));
            options.Anchor=AnchorStyles.Right|AnchorStyles.Top;

            void Toggle(bool basic) {
                if(!basic)StopRecording();
                diagnostics?.Event("mode",rollId,new {automatic=basic});
                compact=basic;
                advancedAnchor=null;
                advancedDetail=null;
                captureTimer.Stop();
                timer.Stop();
                RestoreMachine();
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
                    else ShowReviewed();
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
                    lastLabels=null;human=original=null;
                } else if(compact && IsHandleCreated) {
                    BeginInvoke(new Action(()=>{if(!IsDisposed && compact && camera!=null)BeginAutomatic();}));
                }
            };

            cameraSettings.Click+=(s,e)=>{StopRecording();if(compact && camera!=null)BeginAutomatic();};
            mode.SelectedIndexChanged+=(s,e)=>{if(compact)teaching.Visible=inspector.Visible=false;};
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
            Toggle(true);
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

        void BeginAutomatic() {
            timer.Stop();
            UnlockFrame();
            paused=false;pause.Text="Freeze";
            lockOnRead.Checked=false;
            burst.Reset();
            FlushPolls(clock.ElapsedMilliseconds);
            sensor=Size.Empty;
            lastPoll=0;
            automatic.Reset(empty,"restart");
            lastLabels=null;human=original=null;
            rollId=automatic.RollId;
            ClearResult("Waiting for the camera");
            captureTimer.Start();
        }

        void OpenCapturePhoto() {
            var before=rollId;
            OpenFile(0);
            if(camera!=null || (before==rollId && !cropped))return;
            if(before!=rollId)lastLabels=null;
            human=original=null;
            if(cropped && current!=null) {
                // Keep the original pixels and allow the editor to draw missed boxes.
                cropped=false;
                source="PHOTO    /    "+source.Substring(source.IndexOf('/')+1).Trim();
                origin.Text=source;
                DisplayAutomatic(AutomaticReader.Single(current,null,PredictPhoto,photoDetector.Locate,diagnostics,rollId));
                ShowReviewed();
            }
        }

        protected override bool ProcessCmdKey(ref Message msg,Keys key) {
            bool repeated=(msg.LParam.ToInt64() & (1L<<30))!=0;
            if(key==Keys.F9 && Editor==null && compact) {
                if(!repeated && (waiting==null || recording!=null))Guard(ToggleRecording);
                return true;
            }
            if(key==Keys.F8 && Editor==null) {
                if(!repeated) {
                    FlushPolls(clock.ElapsedMilliseconds);
                    bool marked=diagnostics?.Event("flag",rollId,new {reading=automatic.Reading,
                        pending=waiting!=null,reviewed=human!=null && ReferenceEquals(shown,human),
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
            if(waiting!=null) {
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
            else if(compact && key==Keys.C)act=()=>start.PerformClick();
            else if(compact && key==Keys.R)act=()=>ReadCurrent(false);
            else if(compact && key==Keys.O)act=OpenCapturePhoto;
            else if(compact && key==Keys.G)act=ToggleAngles;
            if(act==null)return base.ProcessCmdKey(ref msg,key);
            if(!repeated)Guard(act);
            return true;
        }

        void DisplayAutomatic(Roll result) {
            if(human!=null && ReferenceEquals(shown,human) && lastLabels!=null && lastLabels.SameRoll(rollId))return;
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
            status.Text=result.Dice.Count==0 && result.Problem==""?
                (camera==null?"No dice found":"Ready to roll"):result.Status;
            if(result.Problem=="" && result.Dice.Count>0 && !result.Total.HasValue)
                status.Text=result.Dice.Count==1?"Check this die":
                    "Read "+result.Dice.Count(d=>d.Accepted)+" of "+result.Dice.Count+" dice";
            status.ForeColor=result.Total.HasValue || result.Dice.Count==0 && (result.Problem=="" ||
                result.Problem=="No dice detected")?Teal:Amber;
            detail.Text=string.Join("     ",result.Dice.Select(d=>d.Accepted?"d"+d.Sides+"   "+d.Guess:"?"));
            caption.Text=result.Dice.Count==0?"Space to label this photo":
                result.Dice.Count+" found    /    Check count and values    /    Space to label";
            if(automatic.SingleFrame && ReferenceEquals(result,automatic.Decision)) {
                if(result.Dice.Count==0 && result.Problem=="")status.Text="No dice found";
                caption.Text="Single frame    /    Check the count and values before use";
            }
            canvas.Invalidate();
        }

        void RestoreMachine() {
            if(human!=null && ReferenceEquals(shown,human)) {
                shown=null;
                DisplayAutomatic(original);
            }
            human=original=null;
        }

        void ShowReviewed() {
            if(!compact || lastLabels==null || !lastLabels.SameRoll(rollId) || current==null)return;
            if(human==null) {
                original=shown;
                human=new Roll {Problem=lastLabels.Complete?"":"Labels incomplete"};
                foreach(var item in lastLabels.Items)
                    human.Dice.Add(new Read {Box=item.Box(),Sides=int.Parse(item.dice_type.Substring(1)),
                        Guess=item.value??0,Accepted=item.readable});
            }
            shown=human;
            status.Text=!lastLabels.Complete?"Labels incomplete":human.Dice.Count==0?"No dice":human.Total.HasValue?"Your total   "+human.Total:"Labels saved";
            status.ForeColor=lastLabels.Complete?Teal:Amber;
            detail.Text=string.Join("     ",human.Dice.Select(d=>d.Text));
            caption.Text="Your labels    /    Space to review"+(camera==null?"":"    /    Roll again when ready");
            canvas.Invalidate();
        }

        void RequestCapture() => RequestCapture(false);
        void RequestCapture(bool freshPhoto) {
            if(Editor!=null || waiting!=null)return;
            diagnostics?.Event("request",rollId,new {fresh=freshPhoto});
            if(!freshPhoto && camera!=null && CanLabelHeld(CaptureTime)) {LabelHeld();return;}
            if(camera==null || (!compact && (locked || paused))) {LabelSnapshot();return;}
            timer.Stop();
            WaitForPhoto(CaptureTime,compact && !freshPhoto);
            captureTimer.Start();
        }

        internal bool CanLabelHeld(long now) => compact && automatic.Fresh(now) &&
            automatic.RollId==rollId && source.StartsWith("AUTO") &&
            (automatic.Selected!=null && ReferenceEquals(shown,automatic.Decision) ||
             human!=null && ReferenceEquals(shown,human) && lastLabels!=null && lastLabels.SameRoll(rollId));

        string savedRoll;
        void QuickSave() {
            if(Editor!=null || waiting!=null)return;
            if(!CanLabelHeld(CaptureTime) || !ReferenceEquals(shown,automatic.Decision) ||
               !(shown.Total.HasValue || automatic.Clear)) {
                diagnostics?.Event("save_blocked",rollId,new {reason="no_steady_result"});
                caption.Text="Nothing saved. Wait for a steady result or press Space to label.";
                return;
            }
            if(rollId==savedRoll) {
                diagnostics?.Event("save_blocked",rollId,new {reason="duplicate"});
                caption.Text="Already saved. Press Space to correct this roll.";
                return;
            }
            WithHeldFrame(()=>{
                try {
                    editingSnapshot=true;
                    WriteLabelSnapshot(out var record);
                    record.ConfirmShown();
                } finally {EndEditing();}
                savedRoll=rollId;
                caption.Text="Saved as shown. Roll again when ready.";
            });
        }

        internal void LabelHeld() => WithHeldFrame(LabelSnapshot);

        void WithHeldFrame(Action save) {
            // The best layout and the pixels that produced it travel together.
            // No new prediction or camera exposure may overwrite either one.
            var before=confirmed;
            var preview=current;
            var visible=shown;
            bool reviewed=human!=null && ReferenceEquals(shown,human);
            current=reviewed?lastLabels.Image:automatic.Selected;
            if(reviewed)shown=lastLabels.Prediction;
            confirmed=(reviewed?lastLabels.Confirmed:!automatic.SingleFrame)?current:null;
            try {save();}
            finally {confirmed=before;current=preview;shown=visible;}
        }

        internal void WaitForPhoto(long now,bool useDecision=false) {
            waitForDecision=useDecision;
            waiting=new StillCapture(now);
            SourceControls(false);footer.Enabled=false;
            status.Text=useDecision?"Waiting for the reading":"Let the camera settle";
            detail.Text="Esc cancels the snapshot.";
            caption.Text="";
        }

        void EndWait(string message) {
            waiting=null;
            SourceControls(true);footer.Enabled=true;
            if(!compact || camera==null)captureTimer.Stop();
            if(message!=null) {
                diagnostics?.Event(message=="Snapshot cancelled"?"cancel_wait":"timeout",rollId,new {waitForDecision});
                if(!compact) {burst.Reset();ReadAgain();}
                else {shown=null;DisplayAutomatic(automatic.Decision); ShowReviewed();}
                caption.Text=message;
            }
        }

        void PollCapture() {
            if(camera==null || Editor!=null) {captureTimer.Stop();return;}
            if(!Enabled || Application.OpenForms.Cast<Form>().Any(f=>f.Modal))return;
            try {
                long startPoll=clock.ElapsedMilliseconds;
                var raw=feed!=null && !finishing?feed.Take():camera.Latest();
                long received=clock.ElapsedMilliseconds;
                ReceiveFrame(raw,CaptureTime,asynchronous:true);
                CountPoll(raw,received,received-startPoll);
                maxPoll=Math.Max(maxPoll,clock.ElapsedMilliseconds-startPoll);
                if(received-windowStart>=10000 || polls>=100)FlushPolls(received);
            } catch(Exception ex) {
                diagnostics?.Error("camera_poll",ex,rollId);
                if(waiting!=null)EndWait(null);
                captureTimer.Stop();
                Disconnect("Camera stopped");
                MessageBox.Show(this,ex.Message,"Camera");
            }
        }

        internal void ReceiveFrame(Frame raw, long now, Func<Frame,Rectangle,Read> predict=null, bool asynchronous=false) {
            if(predict==null)predict=PredictPhoto;
            if(waiting!=null && waiting.Expired(now)) {
                EndWait("No steady image. Nothing saved. Press Space to try again.");
                return;
            }
            if(raw==null) {
                if(compact && automatic.Stale(now)) {
                    lastLabels=null;human=original=null;
                    ShowInput(null,"CAMERA");
                    ClearResult("Waiting for fresh frames");
                }
                return;
            }
            var frame=CameraView(raw);
            ObserveAdvanced(frame);
            ShowInput(frame,(compact?"AUTO":"LIVE")+"    /    "+frame.W+" x "+frame.H);
            if(compact) {
                automatic.Observe(frame,now,asynchronous ? (Func<Frame,Rectangle,Read>)PredictLive : predict,asynchronous);
                if(rollId!=automatic.RollId) {
                    lastLabels=null;human=original=null;
                    rollId=automatic.RollId;
                }
                empty=automatic.Background;
                RecordFrame(raw,frame);
                if(waiting==null) {
                    DisplayAutomatic(automatic.Decision);
                    return;
                }
                if(waitForDecision) {
                    if(automatic.Decision==null) {shown=null;return;}
                    EndWait(null);
                    DisplayAutomatic(automatic.Decision);
                    Guard(LabelHeld);
                    return;
                }
                if(automatic.Decision==null && human==null)shown=null;
            }
            if(waiting==null || !waiting.Ready(frame,now))return;
            EndWait(null);
            if(compact) {
                // Ctrl+Space records a fresh exposure. Score those exact pixels once,
                // leaving the live vote intact while the editor is open.
                RestoreMachine();
                shown=null;
                DisplayAutomatic(AutomaticReader.Single(frame,empty,predict,photoDetector.Locate,diagnostics,rollId,"fresh"));
            } else {
                burst.Reset();
                ClearResult("Snapshot ready");
                if(empty!=null)Analyze(false);
            }
            Guard(LabelSnapshot);
            if(Editor==null && !compact)ReadAgain();
        }

        object LiveDecision(LensSnapshot saved) {
            if(confirmed!=null || !compact || !source.StartsWith("AUTO") || automatic.RollId!=rollId)return null;
            var result=automatic.Decision;
            if(result==null || ReferenceEquals(result,shown))return null;
            var optics=automatic.Selected?.CaptureLens!=null ? SnapshotLens(automatic.Selected) : saved;
            return new {roll_id=rollId,single_frame=automatic.SingleFrame,decision=result.Status,total=result.Total,
                camera_lens=optics.Metadata,
                predictions=result.Dice.Select(d=>new {
                    box=new[]{d.Box.X,d.Box.Y,d.Box.Width,d.Box.Height},
                    view_angle_deg=optics.Angle(d.Box),d.Sides,d.Guess,d.Accepted,d.Score,d.Reason})};
        }

        internal string WriteLabelSnapshot(out LabelSession record) {
            // Human corrections can be shown on the canvas, but must never be
            // serialized into prediction.json as the reader's answer.
            var visible=shown;
            try {
                if(human!=null && ReferenceEquals(shown,human))shown=original;
                if(compact && (camera!=null || source.StartsWith("PHOTO") || source.StartsWith("AUTO"))) {
                    updating=true;
                    try {count.Value=Math.Max(1,Math.Min(12,shown?.Dice.Count??0));}
                    finally {updating=false;}
                }
                long startSave=clock.ElapsedMilliseconds;
                var path=WriteSnapshot(out Frame frame,out string id,out LensSnapshot optics);
                if(recording!=null && !finishing)recording.Mark("snapshot",rollId,frame,id,shown);
                diagnostics?.Event("snapshot",rollId,new {frame_id=id,synthetic=demo,camera=camera!=null,
                    confirmed=confirmed!=null,reference=empty!=null,save_ms=clock.ElapsedMilliseconds-startSave,
                    result=ReaderLog.Reading(shown)});
                record=new LabelSession(frame,path,session,rollId,id,demo,
                    shown?.Dice.ToArray()??Array.Empty<Read>(),camera==null?"":setName,camera==null?"":lighting,lastType,lastLabels,optics) { Prediction=shown, Confirmed=confirmed!=null, Log=diagnostics };
                return path;
            } catch(Exception ex) {
                diagnostics?.Error("snapshot",ex,rollId);
                throw;
            } finally {shown=visible;}
        }

        void EndEditing() {
            editingSnapshot=false;
            editLease?.Dispose();
            editLease=null;
        }

        internal void LabelSnapshot() {
            if(current==null)throw new InvalidOperationException("Open a photo or start the camera first.");
            if(Editor!=null)return;
            feed?.Pause(true);
            editingStarted=clock.ElapsedMilliseconds;
            LabelSession record;
            string message=status.Text;
            try {
                status.Text="Saving photo...";
                status.Refresh();
                editingSnapshot=true;
                WriteLabelSnapshot(out record);
            } catch {feed?.Pause(false);EndEditing();throw;}
            finally {status.Text=message;}
            var editor=new LabelEditor(record,ClientSize,FinishLabels) {Dock=DockStyle.Fill};
            captureTimer.Stop();timer.Stop();
            Editor=editor;
            underlying=Controls.Cast<Control>().Where(c=>c.Visible).ToArray();
            foreach(var c in underlying)c.Visible=false;
            Controls.Add(editor);
            editor.BringToFront();
            editor.Focus();
        }

        void FinishLabels(bool saved) {
            EndEditing();
            var panel=Editor;
            var record=panel.Session;
            if(!saved)record.LogCancelled();
            lastPoll=0;
            if(saved) {
                if(camera!=null) {setName=record.Set;lighting=record.Lighting;}
                lastType=record.Sides;
                RestoreMachine();
                lastLabels=record;
                if(!compact)ObserveAdvanced(record.Image);
                if(compact && automatic.RollId==rollId) {
                    // Skipped boxes might contain a missed die. Track them and
                    // disqualify this frame as an automatic empty reference.
                    automatic.HoldReview(record.Image,record.Items.Select(d=>d.Box()).Concat(record.SkippedBoxes).ToArray(),
                                         record.NoDieBoxes.ToArray());
                    empty=automatic.Background;
                }
            }
            Editor=null;
            Controls.Remove(panel);
            panel.Dispose();
            foreach(var c in underlying)c.Visible=true;
            underlying=null;
            pausedDuration+=clock.ElapsedMilliseconds-editingStarted;
            feed?.Pause(false);
            if(compact && automatic.RollId==rollId)confirmed=null;
            caption.Text=saved?"Labels saved":"Photo saved without labels";
            ShowReviewed();
            if(camera!=null) {
                if(compact)captureTimer.Start();
                else if(!locked && !paused)ReadAgain();
            }
        }
    }
}
