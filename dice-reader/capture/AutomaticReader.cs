using System;
using System.Drawing;
using System.Linq;

namespace Dice {
    // Monitor fresh frames after a decision. Only movement, a source change
    // or a stale stream reopens the vote. The first frame may contain dice.
    sealed class AutomaticReader {
        readonly Burst vote = new Burst();
        readonly Burst reviewed = new Burst();
        Roll work;
        Frame exposure, candidate;
        TrayDetail detail;
        Rectangle[] boxes;
        Size size;
        long last;
        bool tracking;
        int clearViews;
        internal Frame Background { get; private set; }
        internal string RollId { get; private set; } = Guid.NewGuid().ToString("N");
        internal Roll Decision => vote.Decision;
        internal bool Clear => Decision != null && Decision.Dice.Count == 0 && clearViews == 7 &&
            (Background != null || candidate != null);

        internal void Reset(Frame background = null) {
            Background = background;
            candidate = null;
            detail = null;
            tracking = false;
            vote.Reset();
            reviewed.Reset();
            clearViews = 0;
            DropWork();
            RollId = Guid.NewGuid().ToString("N");
        }

        void DropWork() { work = null; boxes = null; exposure = null; }

        void NextScene() {
            // A candidate is never used to detect or save the scene it came from.
            // Only observed motion can promote it. Stalls and retries discard it.
            Reset(Background ?? candidate);
        }

        internal void HoldReview(Frame image, Rectangle[] dice, Rectangle[] rejected = null) {
            // Track the corrected locations too, including dice missed by the detector.
            DropWork();
            reviewed.Reset();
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
            reviewed.Arm(image, dice.Concat(rejected ?? Array.Empty<Rectangle>()));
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

        internal static Rectangle[] Locate(Frame image, Frame reference, out string issue) {
            // At 4K a 60 px die falls below the component cutoff in a 560 px view.
            // Use the larger view only for detection, never during a stationary lock.
            int width = Math.Min(image.W, Math.Max(560, image.W/4));
            int height = Math.Max(1, image.H*width/image.W);
            var preview = image.Sample(image.Full, width, height);
            var background = reference == null ? Estimate(preview) : reference.Sample(reference.Full, width, height);
            var found = Tray.Detect(background, preview, image.Full.Size, out issue);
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

        internal void Observe(Frame frame, long now, Func<Frame,Rectangle,Read> predict, Func<bool> timeUp) {
            if (frame == null) { Stale(now); return; }
            if (Background != null && Background.Full.Size != frame.Full.Size) Reset();
            if (tracking && size != frame.Full.Size) Reset();
            if (tracking && (now <= last || now-last > Burst.StaleMs)) Reset(Background);
            bool suspect = detail != null && detail.Changed(frame);
            if (suspect && detail.Moved) NextScene();
            if (reviewed.Armed) {
                reviewed.Ready(frame, now);
                if (reviewed.Armed) {
                    last = now;
                    return;
                }
                NextScene();
            }
            bool ready = vote.Ready(frame, now);
            if (vote.Moved) {
                NextScene();
                vote.Ready(frame, now);
            }
            if (detail == null) detail = new TrayDetail(frame);
            else if (suspect) ready = false;
            tracking = true;
            last = now;
            size = frame.Full.Size;
            if (!ready) { DropWork(); return; }
            if (Decision != null) return;

            // Confirm only after the following exposure passed the motion check.
            if (work != null && work.Dice.Count == boxes.Length) {
                if (boxes.Length == 0 && work.Problem == "") clearViews++;
                vote.Confirm(work, exposure);
                if (Decision != null && clearViews == 7) {
                    if (Background == null && new TrayDetail(exposure).Plain()) candidate = exposure;
                    Decision.Problem = Clear ? "" : "Check the tray or set an empty reference";
                }
                DropWork();
                if (Decision != null) return;
            }
            if (work == null) {
                exposure = frame;
                boxes = Locate(frame, Background, out string issue);
                work = new Roll { Problem = issue };
                if (timeUp()) return;
            }
            while (work.Dice.Count < boxes.Length) {
                work.Dice.Add(ReadBox(exposure, boxes[work.Dice.Count], predict));
                if (timeUp()) break;
            }
        }
    }
}
