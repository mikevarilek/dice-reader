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
        Frame exposure;
        Rectangle[] boxes;
        Size size;
        long last;
        bool tracking;
        int clearViews;
        internal Frame Background { get; private set; }
        internal string RollId { get; private set; } = Guid.NewGuid().ToString("N");
        internal Roll Decision => vote.Decision;
        internal bool Clear => Decision != null && Decision.Dice.Count == 0 && clearViews == 7;

        internal void Reset(Frame background = null) {
            Background = background;
            tracking = false;
            vote.Reset();
            reviewed.Reset();
            clearViews = 0;
            DropWork();
            RollId = Guid.NewGuid().ToString("N");
        }

        void DropWork() { work = null; boxes = null; exposure = null; }

        internal void HoldReview(Frame image, Rectangle[] boxes) {
            // Track the corrected locations too, including dice missed by the detector.
            DropWork();
            reviewed.Reset();
            reviewed.Arm(image, boxes);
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
            var preview = Tray.Preview(image);
            var background = reference == null ? Estimate(preview) : Tray.Preview(reference);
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
            if (reviewed.Armed) {
                reviewed.Ready(frame, now);
                if (reviewed.Armed) {
                    last = now;
                    return;
                }
                Reset(Background);
            }
            bool ready = vote.Ready(frame, now);
            if (vote.Moved) {
                Reset(Background);
                vote.Ready(frame, now);
            }
            tracking = true;
            last = now;
            size = frame.Full.Size;
            if (!ready) { DropWork(); return; }
            if (Decision != null) return;

            // Confirm only after the following exposure passed the motion check.
            if (work != null && work.Dice.Count == boxes.Length) {
                if (boxes.Length == 0 && work.Problem == "") clearViews++;
                vote.Confirm(work, exposure);
                DropWork();
                if (Decision != null) {
                    if (Clear) {
                        Background = frame;
                        Decision.Problem = "";
                    }
                    return;
                }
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
