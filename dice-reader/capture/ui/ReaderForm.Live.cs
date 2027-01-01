using System;
using System.Drawing;
using System.Linq;
using System.Threading.Tasks;
using System.Windows.Forms;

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
        Frame advancedAnchor;
        TrayDetail advancedDetail;
        internal string CaptureRollId => rollId;

        internal void ResetCaptureRoll() {
            rollId=Guid.NewGuid().ToString("N");
            advancedAnchor=null;
            advancedDetail=null;
            lastLabels=null;
            reviewedRoll=machineRoll=null;
        }

        // Track throws even when More tools has no empty tray for recognition.
        internal void ObserveAdvanced(Frame image) {
            if(simpleView)return;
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
            if(!simpleView) { ResetCaptureRoll(); NewRoll(); return; }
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
        long CaptureTime => clock.ElapsedMilliseconds - pausedDuration;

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
            lastLabels=null;reviewedRoll=machineRoll=null;
            rollId=automatic.RollId;
            ClearResult("Waiting for the camera");
            captureTimer.Start();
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
                if(snapshotWait!=null)EndWait(null);
                captureTimer.Stop();
                Disconnect("Camera stopped");
                MessageBox.Show(this,ex.Message,"Camera");
            }
        }

        internal void ReceiveFrame(Frame raw, long now, Func<Frame,Rectangle,Read> predict=null, bool asynchronous=false) {
            if(predict==null)predict=PredictPhoto;
            if(snapshotWait!=null && snapshotWait.Expired(now)) {
                EndWait("No steady image. Nothing saved. Press Space to try again.");
                return;
            }
            if(raw==null) {
                if(simpleView && automatic.Stale(now)) {
                    lastLabels=null;reviewedRoll=machineRoll=null;
                    ShowInput(null,"CAMERA");
                    ClearResult("Waiting for fresh frames");
                }
                return;
            }
            var frame=CameraView(raw);
            ObserveAdvanced(frame);
            ShowInput(frame,(simpleView?"AUTO":"LIVE")+"    /    "+frame.W+" x "+frame.H);
            if(simpleView) {
                automatic.Observe(frame,now,asynchronous ? (Func<Frame,Rectangle,Read>)PredictLive : predict,asynchronous);
                if(rollId!=automatic.RollId) {
                    lastLabels=null;reviewedRoll=machineRoll=null;
                    rollId=automatic.RollId;
                }
                empty=automatic.Background;
                RecordFrame(raw,frame);
                if(snapshotWait==null) {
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
                if(automatic.Decision==null && reviewedRoll==null)shown=null;
            }
            if(snapshotWait==null || !snapshotWait.Ready(frame,now))return;
            EndWait(null);
            if(simpleView) {
                // Ctrl+Space records a fresh exposure. Score those exact pixels once,
                // leaving the live vote intact while the editor is open.
                RestorePrediction();
                shown=null;
                DisplayAutomatic(AutomaticReader.Single(frame,empty,predict,photoDetector.Locate,diagnostics,rollId,"fresh"));
            } else {
                burst.Reset();
                ClearResult("Snapshot ready");
                if(empty!=null)Analyze(false);
            }
            Guard(LabelSnapshot);
            if(Editor==null && !simpleView)ReadAgain();
        }
    }
}
