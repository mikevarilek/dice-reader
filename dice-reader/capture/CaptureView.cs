using System;
using System.Drawing;
using System.Linq;
using System.Threading.Tasks;
using System.Windows.Forms;
using DeviceInformation=Windows.Devices.Enumeration.DeviceInformation;

namespace Dice {
    sealed partial class ReaderForm {
        readonly Timer captureTimer = new Timer { Interval=100 };
        readonly AutomaticReader automatic = new AutomaticReader();
        StillCapture waiting;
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
            if(!compact) { ResetCaptureRoll(); NewRoll(); return; }
            if(camera!=null)BeginAutomatic();
            else { ResetCaptureRoll(); ShowInput(null,"OFFLINE"); ClearResult("Open a photo or start the camera"); }
        }

        void ReadCurrent(bool emptyTray) {
            if(camera==null || current==null || !source.StartsWith("AUTO") || !automatic.Fresh(CaptureTime))
                throw new InvalidOperationException("Wait for a fresh camera frame.");
            if(emptyTray) {
                SetEmpty();
                BeginAutomatic();
                return;
            }
            if(lastLabels!=null && lastLabels.SameRoll(rollId))
                throw new InvalidOperationException("This roll has corrections. Press Space to review or Ctrl+R for a new roll.");
            automatic.ReadNow(current,CaptureTime,Predict);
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
            EnableCameraAdvice(activeMode??(()=>camera?.Active));
            var top=Controls.OfType<Button>().ToArray();
            var advanced=sidebar.Controls.Cast<Control>().Where(c=>c.Top>=119 && c!=inspector && c!=teaching).ToArray();
            var oldSave=advanced.Single(c=>c.Text=="Save raw frame + result");
            var save=ActionAt(sidebar,"Snapshot + label",16,274,274,RequestCapture);
            var simple=Add(sidebar,new Panel(),0,131,306,440);
            var snapshot=ActionAt(simple,"Label snapshot      Space",16,0,274,RequestCapture,true);
            snapshot.Height=46;
            ActionAt(simple,"New session    Ctrl+Shift+R",16,55,274,()=>NewSession());
            sessionInfo=TextAt(simple,"Choose a group before saving.",16,94,274,28,14,Teal,true);
            ActionAt(simple,"Set empty tray",16,132,132,()=>ReadCurrent(true));
            ActionAt(simple,"Read now    R",156,132,134,()=>ReadCurrent(false));
            TextAt(simple,"Clear the tray before setting it. Read now checks one frame without waiting for motion to stop.",16,169,274,76,15,Gray);
            TextAt(simple,"Label a photo",16,245,274,30,18,Color.White,true);
            TextAt(simple,"Press Space, then let the camera settle. Check each die with Tab, the number keys and Enter.",16,275,274,78,15,Gray);
            ActionAt(simple,"Open photo",16,365,132,OpenCapturePhoto);
            ActionAt(simple,"Roll lab",156,365,134,OpenRollLab);
            ActionAt(simple,"New roll      Ctrl+R",16,404,274,NextCaptureRoll).Height=34;
            options=ActionAt(this,"More tools",ClientSize.Width-162,15,140,()=>Toggle(!compact));
            options.Anchor=AnchorStyles.Right|AnchorStyles.Top;

            void Toggle(bool basic) {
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
                    automatic.Reset();
                    lastLabels=null;human=original=null;
                } else if(compact && IsHandleCreated) {
                    BeginInvoke(new Action(()=>{if(!IsDisposed && compact && camera!=null)BeginAutomatic();}));
                }
            };

            cameraSettings.Click+=(s,e)=>{if(compact && camera!=null)BeginAutomatic();};
            mode.SelectedIndexChanged+=(s,e)=>{if(compact)teaching.Visible=inspector.Visible=false;};
            captureTimer.Tick+=(s,e)=>PollCapture();
            FormClosing+=(s,e)=>{if(Editor!=null && !Editor.AllowClose())e.Cancel=true;};
            FormClosed+=(s,e)=>captureTimer.Dispose();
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
            automatic.Reset(empty);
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
                DisplayAutomatic(AutomaticReader.Single(current,null,Predict));
                ShowReviewed();
            }
        }

        protected override bool ProcessCmdKey(ref Message msg,Keys key) {
            bool repeated=(msg.LParam.ToInt64() & (1L<<30))!=0;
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
            else if(key==(Keys.Control|Keys.Shift|Keys.R))act=()=>NewSession();
            else if(key==Keys.Space)act=RequestCapture;
            else if(compact && key==Keys.C)act=()=>start.PerformClick();
            else if(compact && key==Keys.R)act=()=>ReadCurrent(false);
            else if(compact && key==Keys.O)act=OpenCapturePhoto;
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
                    caption.Text="When the dice are still, press R to read one frame.";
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
            status.ForeColor=result.Total.HasValue || result.Dice.Count==0?Teal:Amber;
            detail.Text=string.Join("     ",result.Dice.Select(d=>d.Accepted?"d"+d.Sides+"   "+d.Guess:"?"));
            caption.Text=result.Dice.Count==0?"Space to label a photo":result.Dice.Count+" found    /    Check the count and values before use";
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

        void RequestCapture() {
            if(Editor!=null || waiting!=null)return;
            if(camera!=null && collection==null && !NewSession())return;
            if(camera==null || (!compact && (locked || paused))) {LabelSnapshot();return;}
            timer.Stop();
            WaitForPhoto(CaptureTime);
            captureTimer.Start();
        }

        internal void WaitForPhoto(long now) {
            waiting=new StillCapture(now);
            SourceControls(false);footer.Enabled=false;
            status.Text="Let the camera settle";
            detail.Text="Esc cancels the snapshot.";
            caption.Text="";
        }

        void EndWait(string message) {
            waiting=null;
            SourceControls(true);footer.Enabled=true;
            if(!compact || camera==null)captureTimer.Stop();
            if(message!=null) {
                if(!compact) {burst.Reset();ReadAgain();}
                else {shown=null;DisplayAutomatic(automatic.Decision); ShowReviewed();}
                caption.Text=message;
            }
        }

        void PollCapture() {
            if(camera==null || Editor!=null) {captureTimer.Stop();return;}
            if(!Enabled || Application.OpenForms.Cast<Form>().Any(f=>f.Modal))return;
            try {
                long startTime=CaptureTime;
                var raw=camera.Latest();
                ReceiveFrame(raw,CaptureTime,()=>CaptureTime-startTime>=80);
            } catch(Exception ex) {
                if(waiting!=null)EndWait(null);
                captureTimer.Stop();
                Disconnect("Camera stopped");
                MessageBox.Show(this,ex.Message,"Camera");
            }
        }

        internal void ReceiveFrame(Frame raw, long now, Func<bool> timeUp, Func<Frame,Rectangle,Read> predict=null) {
            if(predict==null)predict=Predict;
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
                automatic.Observe(frame,now,predict,timeUp);
                if(rollId!=automatic.RollId) {
                    lastLabels=null;human=original=null;
                    rollId=automatic.RollId;
                }
                empty=automatic.Background;
                if(waiting==null) {
                    DisplayAutomatic(automatic.Decision);
                    return;
                }
                if(automatic.Decision==null && human==null)shown=null;
            }
            if(waiting==null || !waiting.Ready(frame,now))return;
            EndWait(null);
            if(compact) {
                // Space records a fresh exposure. Score those exact pixels once,
                // leaving the live vote intact while the editor is open.
                RestoreMachine();
                shown=null;
                DisplayAutomatic(AutomaticReader.Single(frame,empty,predict));
            } else {
                burst.Reset();
                ClearResult("Snapshot ready");
                if(empty!=null)Analyze(false);
            }
            Guard(LabelSnapshot);
            if(Editor==null && !compact)ReadAgain();
        }

        object LiveDecision() {
            if(!compact || !source.StartsWith("AUTO") || automatic.RollId!=rollId)return null;
            var result=automatic.Decision;
            if(result==null)return null;
            return new {roll_id=rollId,single_frame=automatic.SingleFrame,decision=result.Status,total=result.Total,
                predictions=result.Dice.Select(d=>new {
                    box=new[]{d.Box.X,d.Box.Y,d.Box.Width,d.Box.Height},
                    d.Sides,d.Guess,d.Accepted,d.Score,d.Reason})};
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
                if(camera!=null) {
                    if(collection==null)throw new InvalidOperationException("Start a session before saving.");
                    collection.Register();
                }
                var path=WriteSnapshot(out Frame frame,out string id);
                record=new LabelSession(frame,path,session,rollId,id,demo,
                    shown?.Dice.ToArray()??Array.Empty<Read>(),setName,lighting,lastType,lastLabels,
                    camera==null?null:collection);
                return path;
            } finally {shown=visible;}
        }

        internal void LabelSnapshot() {
            if(current==null)throw new InvalidOperationException("Open a photo or start the camera first.");
            if(Editor!=null)return;
            editingStarted=clock.ElapsedMilliseconds;
            WriteLabelSnapshot(out LabelSession record);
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
            var panel=Editor;
            var record=panel.Session;
            if(saved) {
                if(camera!=null || collection==null) {setName=record.Set;lighting=record.Lighting;}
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
