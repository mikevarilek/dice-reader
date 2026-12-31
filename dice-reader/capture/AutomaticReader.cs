using System;
using System.Drawing;
using System.Linq;
using System.Threading.Tasks;

namespace Dice {
    // Monitor fresh frames after a decision. Only movement, a source change
    // or a stale stream reopens the vote. The first frame may contain dice.
    sealed class AutomaticReader {
        readonly LiveVote vote = new LiveVote();
        // One inference at a time. Discard abandoned work even if a camera
        // change or a manual retry happens to reuse the same frame object.
        sealed class Job {
            internal volatile bool Cancelled;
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
        int clearViews,still;
        internal Frame Background { get; private set; }
        internal string RollId { get; private set; } = Guid.NewGuid().ToString("N");
        internal Roll Decision => single ?? vote.Decision;
        internal Frame Selected {get;private set;}
        internal bool Reading => work != null || vote.Reading;
        internal bool SingleFrame => single != null;
        internal bool Fresh(long now) => tracking && now >= last && now - last <= Burst.StaleMs;
        internal bool Clear => Decision != null && Decision.Dice.Count == 0 && clearViews == 3 &&
            (Background != null || candidate != null);

        internal void Reset(Frame background = null) {
            Background = background;
            candidate = null;
            detail = null;
            tracking = holding = false;
            Selected = null;
            still = 0;
            vote.Reset();
            single = null;
            clearViews = 0;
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
        internal void ReadNow(Frame frame, long now, Func<Frame,Rectangle,Read> predict) {
            string roll = RollId;
            Reset(Background?.Full.Size == frame.Full.Size ? Background : null);
            RollId = roll;
            single = Single(frame, Background, predict);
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
            Reset(Background ?? candidate);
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
            Reset(Background);
            return true;
        }

        // Estimate the color of a plain mat. Never save this estimate as a photo.
        static Frame Estimate(Frame preview) {
            var sample = preview.Sample(preview.Full, 25, 19);
            var pixels = new byte[preview.Data.Length];
            for (int channel = 0; channel < 3; channel++) {
                var values = new byte[sample.W * sample.H];
                for (int i = 0; i < values.Length; i++) values[i] = sample.Data[4*i+channel];
                Array.Sort(values);
                byte median = values[values.Length / 2];
                for (int i = channel; i < pixels.Length; i += 4) pixels[i] = median;
            }
            return new Frame(preview.W, preview.H, pixels);
        }

        // Only smooth the enlarged detection preview. Recognition and saving
        // always use the original frame, including the full detail of the ink.
        static Frame Smooth(Frame f) {
            int stride=f.W*4;
            var a=f.Data;
            var b=(byte[])a.Clone();
            for(int y=1;y<f.H-1;y++)for(int x=1;x<f.W-1;x++) {
                int p=y*stride+4*x;
                for(int k=p;k<p+3;k++)
                    b[k]=(byte)((a[k-stride-4]+a[k-stride]+a[k-stride+4]+a[k-4]+a[k]+a[k+4]+
                                 a[k+stride-4]+a[k+stride]+a[k+stride+4]+4)/9);
            }
            return new Frame(f.W,f.H,b);
        }

        static void ReduceShading(Frame preview) {
            // With no reference, a dark mat lit more strongly on one side
            // can form a single huge component. Estimate its brightness spread
            // from the darker half to avoid letting bright dice set the range.
            var sample=preview.Sample(preview.Full,25,19);
            var levels=new int[sample.W*sample.H];
            for(int i=0;i<levels.Length;i++)
                levels[i]=(sample.Data[4*i]+sample.Data[4*i+1]+sample.Data[4*i+2])/3;
            Array.Sort(levels);
            int median=levels[levels.Length/2];
            int range=Math.Min(42,3*(median-levels[levels.Length/10]));
            if(median>=96 || range<12)return;
            var b=preview.Data;
            for(int i=0;i<b.Length;i+=4) {
                int level=(b[i]+b[i+1]+b[i+2])/3;
                int extra=Math.Min(range,Math.Max(0,(level-median)*3/4));
                for(int p=i;p<i+3;p++)b[p]=(byte)Math.Max(0,b[p]-extra);
            }
        }

        internal static Rectangle[] Locate(Frame image, Frame reference, out string issue) {
            var found = Tray.OnDarkMat(image, reference, out issue);
            if (found == null) {
                // At 4K a 60 px die falls below the component cutoff in a 560 px view.
                // Use the larger view only for detection, never during a stationary lock.
                int width = Math.Min(image.W, Math.Max(560, image.W/4));
                int height = Math.Max(1, image.H*width/image.W);
                var preview = image.Sample(image.Full, width, height);
                var background = reference == null ? Estimate(preview) : reference.Sample(reference.Full, width, height);
                if (width > 560) {
                    preview = Smooth(preview);
                    if (reference == null) ReduceShading(preview);
                    else background = Smooth(background);
                }
                found = Tray.Detect(background, preview, image.Full.Size, out issue);
            }
            if (found.Count > 12 || found.Any(b => (double)b.Width*b.Height > .55*image.W*image.H)) {
                issue = "Use a plain mat or select a smaller tray area";
                return Array.Empty<Rectangle>();
            }
            return found.ToArray();
        }

        static Read ReadBox(Frame image, Rectangle box, Func<Frame,Rectangle,Read> predict) {
            var read = predict(image, box);
            if (Math.Min(box.Width, box.Height) < 46) {
                read.Accepted = false;
                read.Reason = "Move the camera closer";
            }
            return read;
        }

        internal static Roll Single(Frame image, Frame background, Func<Frame,Rectangle,Read> predict) {
            var detected = Locate(image, background, out string issue);
            var roll = new Roll { Problem = issue };
            foreach (var box in detected) roll.Dice.Add(ReadBox(image, box, predict));
            return roll;
        }

        internal void Observe(Frame frame, long now, Func<Frame,Rectangle,Read> predict, bool asynchronous = false) {
            if (frame == null) { Stale(now); return; }
            if (Background != null && Background.Full.Size != frame.Full.Size) Reset();
            if (tracking && size != frame.Full.Size) Reset();
            if (tracking && (now <= last || now-last > Burst.StaleMs)) Reset(Background);
            bool suspect = detail != null && detail.Changed(frame);
            if (suspect && (detail.Large || detail.Moved || (!holding && Decision==null && !Reading)))
                NextScene();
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
                // Blur and focus changes last longer than one camera tick.
                // Space out retries on unclear dice without delaying a lock.
                if (vote.Count < 2 && result.Problem == "" && result.Dice.Count > 0 &&
                    !result.Total.HasValue && now - exposureAt < 180) return;
                if (result.Dice.Count == 0 && result.Problem == "") clearViews++;
                vote.Confirm(result, exposure);
                if (Decision != null && clearViews == 3) {
                    if (Background == null && new TrayDetail(exposure).Plain()) candidate = exposure;
                    Decision.Problem = Clear ? "" : "No dice detected";
                }
                DropWork();
                if (Decision != null) {
                    Selected = vote.Image;
                    detail.Track(Selected, Decision.Dice.Select(d => d.Box).ToArray());
                    return;
                }
            }

            exposure = frame;
            exposureAt = now;
            var boxes = Locate(frame, Background, out string issue);
            if (vote.Count == 0) detail.Track(frame, boxes);
            var job = work = new Job();
            Roll Infer() {
                var roll = new Roll { Problem = issue };
                foreach (var box in boxes) {
                    if (job.Cancelled) break;
                    roll.Dice.Add(ReadBox(frame, box, predict));
                }
                return roll;
            }
            job.Result = asynchronous && boxes.Length > 0 ? Task.Run((Func<Roll>)Infer) : Task.FromResult(Infer());
            active = job.Result;
        }
    }
}
