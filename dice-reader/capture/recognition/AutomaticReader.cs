using System;
using System.Drawing;
using System.Diagnostics;
using System.Linq;
using System.Threading.Tasks;

namespace Dice {
    // Monitor fresh frames after a decision. Only movement, a source change
    // or a stale stream reopens the vote. The first frame may contain dice.
    sealed class AutomaticReader {
        internal delegate Rectangle[] FindBoxes(Frame image, Frame reference, out string issue);
        readonly FindBoxes locate;
        internal ReaderLog Log;
        long sceneStart,firstAttempt;
        int suspects,attempts;
        static double Ms(long start) => Math.Round((Stopwatch.GetTimestamp()-start)*1000.0/Stopwatch.Frequency,2);

        internal AutomaticReader(FindBoxes locate) {
            this.locate = locate ?? throw new ArgumentNullException(nameof(locate));
        }
        readonly LiveVote vote = new LiveVote();
        // One inference at a time. Discard abandoned work even if a camera
        // change or a manual retry happens to reuse the same frame object.
        sealed class Job {
            internal volatile bool Cancelled;
            internal volatile Rectangle[] Boxes;
            internal bool Tracked;
            internal Task<Roll> Result;
        }
        Job work;
        Task active;
        Frame exposure, candidate;
        Roll single;
        TrayDetail detail;
        Size size;
        long last, exposureAt;
        bool tracking,holding;
        int clearViews,emptyViews,still;
        internal Frame Background { get; private set; }
        internal string RollId { get; private set; } = Guid.NewGuid().ToString("N");
        internal Roll Decision => single ?? vote.Decision;
        internal Frame Selected {get;private set;}
        internal bool Reading => work != null || vote.Reading;
        internal bool SingleFrame => single != null;
        internal bool Fresh(long now) => tracking && now >= last && now - last <= Burst.StaleMs;
        internal const string NoDice="No dice detected";
        internal bool HeldEmpty => Decision!=null && Decision.Dice.Count==0 && emptyViews==3;
        internal bool Clear => Decision != null && Decision.Dice.Count == 0 && clearViews == 3 &&
            (Background != null || candidate != null);

        internal void Reset(Frame background = null,string reason="reset") {
            if(tracking)Log?.Event("release",RollId,new {reason,held=Decision!=null || holding,
                reading=Reading,attempts,suspects,span_ms=last-sceneStart,
                reference=background!=null,promoted=candidate!=null && ReferenceEquals(candidate,background)});
            attempts=suspects=0;
            Background = background;
            candidate = null;
            detail = null;
            tracking = holding = false;
            Selected = null;
            still = 0;
            vote.Reset();
            single = null;
            clearViews = emptyViews = 0;
            DropWork();
            RollId = Guid.NewGuid().ToString("N");
        }

        void DropWork() {
            if (work != null) work.Cancelled = true;
            work = null;
            exposure = null;
        }

        internal void Stop() {
            DropWork();
            if (active != null) {
                try { active.GetAwaiter().GetResult(); }
                catch (Exception) when (active.IsFaulted) { /* The camera has closed. */ }
                active = null;
            }
        }

        // Explicit one-frame read. Monitor the same scene for movement without
        // promoting this exposure to an empty reference or adding a vote.
        internal void ReadNow(Frame frame, long now, Func<Frame,Rectangle,Read> predict, FindBoxes manual) {
            string roll = RollId;
            Reset(Background?.Full.Size == frame.Full.Size ? Background : null,"retry");
            RollId = roll;
            sceneStart=now;
            single = Single(frame, Background, predict, manual,Log,roll,"manual");
            Selected = frame;
            detail = new TrayDetail(frame);
            detail.Track(frame, single.Dice.Select(d => d.Box).ToArray());
            tracking = true;
            size = frame.Full.Size;
            last = now;
        }

        void NextScene() {
            // A candidate is never used to detect or save the scene it came from.
            // Only observed motion can promote it. Stalls and retries discard it.
            Reset(Background ?? candidate,detail.Large?"large_motion":detail.Moved?"local_motion":"scene_change");
        }

        internal void HoldReview(Frame image, Rectangle[] dice, Rectangle[] rejected = null) {
            // Track the corrected locations too, including dice missed by the detector.
            DropWork();
            if (Decision == null) vote.Reset();
            holding = true;
            detail = new TrayDetail(image);
            if (dice.Length > 0) {
                candidate = null;
                // A corrected die which is also present in the earlier reference
                // invalidates it. Keep a clean reference when the die is new.
                if (Background != null && dice.Any(box => MatchesBackground(image, box)))
                    Background = null;
            } else if (Background == null) {
                // Explicitly confirmed empty, still wait until the next scene.
                candidate = image;
            }
            detail.Track(image, dice.Concat(rejected ?? Array.Empty<Rectangle>()).ToArray());
        }

        bool MatchesBackground(Frame image, Rectangle box) {
            var a = image.Sample(box, 24, 24).Data;
            var b = Background.Sample(box, 24, 24).Data;
            int different = 0;
            for (int i = 0; i < a.Length; i += 4)
                if (Math.Abs(a[i]-b[i])+Math.Abs(a[i+1]-b[i+1])+Math.Abs(a[i+2]-b[i+2]) > 36)
                    different++;
            return different < 24*24/10;
        }

        internal bool Stale(long now) {
            if (!tracking || now - last <= Burst.StaleMs) return false;
            Reset(Background,"stale");
            return true;
        }

        static Read ReadBox(Frame image, Rectangle box, Func<Frame,Rectangle,Read> predict) {
            var read = predict(image, box);
            if (Math.Min(box.Width, box.Height) < 46) {
                read.Accepted = false;
                read.Reason = "Move the camera closer";
            }
            return read;
        }

        internal static Roll Single(Frame image, Frame background, Func<Frame,Rectangle,Read> predict,
                                    FindBoxes locate,ReaderLog log=null,string id=null,string mode="photo") {
            long started=Stopwatch.GetTimestamp();
            var detected = locate(image,background,out var issue);
            double detect=Ms(started);
            var result=Recognize(image, detected, issue, predict);
            log?.Event("single",id,new {mode,detect_ms=detect,read_ms=Math.Round(Ms(started)-detect,2),
                scan=(locate.Target as DieLocator)?.LastScan,result=ReaderLog.Reading(result)});
            return result;
        }

        internal static Roll Recognize(Frame image, Rectangle[] detected, string issue, Func<Frame,Rectangle,Read> predict) {
            var roll = new Roll { Problem = issue };
            foreach (var box in detected) roll.Dice.Add(ReadBox(image, box, predict));
            return roll;
        }

        internal void Observe(Frame frame, long now, Func<Frame,Rectangle,Read> predict, bool asynchronous = false) {
            if (frame == null) { Stale(now); return; }
            if (Background != null && Background.Full.Size != frame.Full.Size) Reset(null,"format");
            if (tracking && size != frame.Full.Size) Reset(null,"format");
            if (tracking && (now <= last || now-last > Burst.StaleMs)) Reset(Background,now<=last?"clock":"stale");
            // Register the worker's regions before testing edge flicker.
            // Tracking must not wait for every value model to finish.
            if(work!=null && !work.Tracked && vote.Count==0 && work.Boxes!=null) {
                detail.Track(exposure,work.Boxes);
                work.Tracked=true;
            }
            bool suspect = detail != null && detail.Changed(frame);
            if(suspect)suspects++;
            if (suspect && (detail.Large || detail.Moved || (!holding && Decision==null && !Reading)))
                NextScene();
            if(!tracking)sceneStart=now;
            tracking = true;
            last = now;
            size = frame.Full.Size;
            if (detail == null) { detail = new TrayDetail(frame); return; }
            if (holding || Decision != null) return;
            // A transient local disturbance cannot confirm a vote. Keep work
            // on the original exposure until it clears or movement resets it.
            if (suspect) return;
            if (still < 2) still++;
            if (still < 2) return;

            // Confirm only after the following exposure passed the motion check.
            if (active != null) {
                if (!active.IsCompleted) return;
                var finished = active;
                active = null;
                if (work == null) {
                    // Observe exceptions from a discarded job without applying
                    // its result to another roll.
                    _ = finished.Exception;
                }
            }
            if (work != null) {
                var result = work.Result.GetAwaiter().GetResult();
                if(vote.Count==0 && !work.Tracked)detail.Track(exposure,work.Boxes);
                // Blur and focus changes last longer than one camera tick.
                // Space out retries on unclear dice without delaying a lock.
                if (vote.Count < 2 && result.Problem == "" && result.Dice.Count > 0 &&
                    !result.Total.HasValue && now - exposureAt < 180) return;
                if (result.Dice.Count == 0 && (result.Problem == "" || result.Problem == NoDice)) {
                    emptyViews++;
                    if (result.Problem == "") clearViews++;
                }
                Log?.Event("vote",RollId,new {attempt=attempts,exposure_ms=exposureAt-sceneStart,
                    confirm_ms=now-exposureAt,result=ReaderLog.Reading(result)});
                vote.Confirm(result, exposure);
                if (Decision != null && clearViews == 3) {
                    if (Background == null && new TrayDetail(exposure).Plain()) candidate = exposure;
                    Decision.Problem = Clear ? "" : NoDice;
                }
                DropWork();
                if (Decision != null) {
                    Selected = vote.Image;
                    Log?.Event("decision",RollId,new {attempts,suspects,scene_ms=now-sceneStart,
                        vote_ms=now-firstAttempt,selected=vote.SelectedAttempt,reference=Background!=null,
                        clear=Clear,result=ReaderLog.Reading(Decision)});
                    detail.Track(Selected, Decision.Dice.Select(d => d.Box).ToArray());
                    return;
                }
            }

            exposure = frame;
            exposureAt = now;
            var background = Background;
            var job = work = new Job();
            if(++attempts==1)firstAttempt=now;
            var id=RollId;
            int attempt=attempts;
            Log?.Event("queued",id,new {attempt,scene_ms=now-sceneStart});
            long queued=Stopwatch.GetTimestamp();
            Roll Infer() {
                if(job.Cancelled)return null;
                long started=Stopwatch.GetTimestamp();
                try {
                    var boxes = locate(frame,background,out var issue);
                    double detect=Ms(started);
                    job.Boxes=boxes;
                    var roll = new Roll { Problem = issue };
                    foreach (var box in boxes) {
                        if (job.Cancelled) break;
                        roll.Dice.Add(ReadBox(frame, box, predict));
                    }
                    double total=Ms(started);
                    Log?.Event("inference",id,new {attempt,cancelled=job.Cancelled,detect_ms=detect,
                        read_ms=Math.Round(total-detect,2),elapsed_ms=total,boxes=boxes.Length,
                        queue_ms=Math.Round((started-queued)*1000.0/Stopwatch.Frequency,2),
                        scan=(locate.Target as DieLocator)?.LastScan});
                    return roll;
                } catch(Exception ex) {
                    Log?.Error("inference",ex,id);
                    throw;
                }
            }
            job.Result = asynchronous ? Task.Run((Func<Roll>)Infer) : Task.FromResult(Infer());
            active = job.Result;
        }
    }
}
