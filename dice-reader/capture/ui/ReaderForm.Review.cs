using System;
using System.Drawing;
using System.Linq;
using System.Windows.Forms;

namespace Dice {
    sealed partial class ReaderForm {
        StillCapture snapshotWait;
        bool waitForDecision;
        LabelSession lastLabels;
        Roll reviewedRoll, machineRoll;
        int lastSides=6;
        long editingStarted, pausedDuration;
        Control[] underlying;
        internal LabelEditor Editor {get; private set;}
        void RestorePrediction() {
            if(reviewedRoll!=null && ReferenceEquals(shown,reviewedRoll)) {
                shown=null;
                DisplayAutomatic(machineRoll);
            }
            reviewedRoll=machineRoll=null;
        }

        void DisplayReview() {
            if(!simpleView || lastLabels==null || !lastLabels.SameRoll(rollId) || current==null)return;
            if(reviewedRoll==null) {
                machineRoll=shown;
                reviewedRoll=new Roll {Problem=lastLabels.Complete?"":"Labels incomplete"};
                foreach(var item in lastLabels.Items)
                    reviewedRoll.Dice.Add(new Read {Box=item.Box(),Sides=int.Parse(item.dice_type.Substring(1)),
                        Guess=item.value??0,Accepted=item.readable});
            }
            shown=reviewedRoll;
            status.Text=!lastLabels.Complete?"Labels incomplete":reviewedRoll.Dice.Count==0?"No dice":reviewedRoll.Total.HasValue?"Your total   "+reviewedRoll.Total:"Labels saved";
            status.ForeColor=lastLabels.Complete?Teal:Amber;
            detail.Text=string.Join("     ",reviewedRoll.Dice.Select(d=>d.Text));
            caption.Text="Your labels    /    Space to review"+(camera==null?"":"    /    Roll again when ready");
            canvas.Invalidate();
        }

        void RequestCapture() => RequestCapture(false);
        void RequestCapture(bool freshPhoto) {
            if(Editor!=null || snapshotWait!=null)return;
            diagnostics?.Event("request",rollId,new {fresh=freshPhoto});
            if(!freshPhoto && camera!=null && CanLabelHeld(CaptureTime)) {LabelHeld();return;}
            if(camera==null || (!simpleView && (locked || paused))) {LabelSnapshot();return;}
            timer.Stop();
            WaitForPhoto(CaptureTime,simpleView && !freshPhoto);
            captureTimer.Start();
        }

        internal bool CanLabelHeld(long now) => simpleView && automatic.Fresh(now) &&
            automatic.RollId==rollId && source.StartsWith("AUTO") &&
            (automatic.Selected!=null && ReferenceEquals(shown,automatic.Decision) ||
             reviewedRoll!=null && ReferenceEquals(shown,reviewedRoll) && lastLabels!=null && lastLabels.SameRoll(rollId));

        string savedRoll;
        void QuickSave() {
            if(Editor!=null || snapshotWait!=null)return;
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
            bool reviewed=reviewedRoll!=null && ReferenceEquals(shown,reviewedRoll);
            current=reviewed?lastLabels.Image:automatic.Selected;
            if(reviewed)shown=lastLabels.Prediction;
            confirmed=(reviewed?lastLabels.Confirmed:!automatic.SingleFrame)?current:null;
            try {save();}
            finally {confirmed=before;current=preview;shown=visible;}
        }

        internal void WaitForPhoto(long now,bool useDecision=false) {
            waitForDecision=useDecision;
            snapshotWait=new StillCapture(now);
            SourceControls(false);footer.Enabled=false;
            status.Text=useDecision?"Waiting for the reading":"Let the camera settle";
            detail.Text="Esc cancels the snapshot.";
            caption.Text="";
        }

        void EndWait(string message) {
            snapshotWait=null;
            SourceControls(true);footer.Enabled=true;
            if(!simpleView || camera==null)captureTimer.Stop();
            if(message!=null) {
                diagnostics?.Event(message=="Snapshot cancelled"?"cancel_wait":"timeout",rollId,new {waitForDecision});
                if(!simpleView) {burst.Reset();ReadAgain();}
                else {shown=null;DisplayAutomatic(automatic.Decision); DisplayReview();}
                caption.Text=message;
            }
        }

        object LiveDecision(LensSnapshot saved) {
            if(confirmed!=null || !simpleView || !source.StartsWith("AUTO") || automatic.RollId!=rollId)return null;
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
                if(reviewedRoll!=null && ReferenceEquals(shown,reviewedRoll))shown=machineRoll;
                if(simpleView && (camera!=null || source.StartsWith("PHOTO") || source.StartsWith("AUTO"))) {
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
                    shown?.Dice.ToArray()??Array.Empty<Read>(),camera==null?"":setName,camera==null?"":lighting,lastSides,lastLabels,optics) { Prediction=shown, Confirmed=confirmed!=null, Log=diagnostics };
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
                lastSides=record.Sides;
                RestorePrediction();
                lastLabels=record;
                if(!simpleView)ObserveAdvanced(record.Image);
                if(simpleView && automatic.RollId==rollId) {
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
            if(simpleView && automatic.RollId==rollId)confirmed=null;
            caption.Text=saved?"Labels saved":"Photo saved without labels";
            DisplayReview();
            if(camera!=null) {
                if(simpleView)captureTimer.Start();
                else if(!locked && !paused)ReadAgain();
            }
        }
    }
}
