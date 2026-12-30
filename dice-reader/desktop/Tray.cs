using System;
using System.Collections.Generic;
using System.Drawing;
using System.Linq;

namespace Dice {
    sealed class Roll {
        public List<Read> Dice=new List<Read>();
        public string Problem="";
        public int? Total => Problem=="" && Dice.Count>0 && Dice.All(d=>d.Accepted)
            ? (int?)Dice.Sum(d=>d.Guess) : null;
        public string Status => Problem!="" ? Problem : Dice.Count==0 ? "Empty tray" :
            Total.HasValue ? "Total   "+Total : "Check dice";
    }

    static partial class Tray {
        public static Frame Preview(Frame f) {
            int w=Math.Min(f.W,560);
            return f.Sample(f.Full,w,Math.Max(1,f.H*w/f.W));
        }
        // One analysis always uses one full-resolution exposure. The camera can
        // yield between dice without mixing observations or sharing a model
        // between threads. File/replay callers run the same steps in one go.
        internal sealed class Analysis {
            internal readonly Frame Image;
            internal readonly List<Rectangle> Boxes;
            internal readonly Roll Result=new Roll();
            internal bool Done => Result.Dice.Count==Boxes.Count;

            internal Analysis(Frame frame,Frame empty,int expected) {
                Image=frame;
                if(frame.Full.Size!=empty.Full.Size) {
                    Boxes=new List<Rectangle>();
                    Result.Problem="Frame changed. Capture the empty tray again.";
                    return;
                }
                Boxes=Detect(Preview(empty),Preview(frame),frame.Full.Size,out Result.Problem);
                if(Boxes.Count>12) {
                    Result.Problem="Clear the tray or reset the background";
                    Boxes.Clear();
                } else if(Boxes.Count!=expected && Result.Problem=="")
                    Result.Problem=$"Found {Boxes.Count} of {expected} expected";
            }
            internal void Next(Func<Frame,Rectangle,Read> predict) {
                var box=Boxes[Result.Dice.Count];
                var read=predict(Image,box);
                if(Math.Min(box.Width,box.Height)<46) {
                    read.Accepted=false;read.Reason="Move the camera closer";
                }
                Result.Dice.Add(read);
                if(Done && Result.Problem=="")
                    Result.Problem=Result.Dice.FirstOrDefault(d=>!d.Accepted)?.Reason??"";
            }
        }
        public static Roll Analyze(Frame frame,Frame empty,int expected,Func<Frame,Rectangle,Read> predict) {
            var analysis=new Analysis(frame,empty,expected);
            while(!analysis.Done)analysis.Next(predict);
            return analysis.Result;
        }

        public static double IoU(Rectangle a,Rectangle b) {
            var c=Rectangle.Intersect(a,b);
            double area=c.Width*c.Height;
            return area/Math.Max(1,(double)a.Width*a.Height+b.Width*b.Height-area);
        }
    }

    // One bounded vote per still scene. Continue checking pixels after a
    // decision so a reroll can invalidate it without another classifier pass.
    sealed class Burst {
        const int Limit=7;
        public const int StaleMs=800;
        Tray.Analysis pending;
        readonly List<Roll> samples=new List<Roll>();
        readonly List<(Rectangle Box,Frame Image)> patches=new List<(Rectangle,Frame)>();
        Frame anchor,armed;
        Size size;
        long lastTime;
        int still,possibleMotion;
        public Roll Decision {get;private set;}
        public bool Reading => (pending!=null || samples.Count>0) && Decision==null;
        public bool Armed => armed!=null;
        public bool Moved {get;private set;}

        public void Reset() {
            pending=null;
            anchor=armed=null;
            Decision=null;
            samples.Clear();
            patches.Clear();
            still=possibleMotion=0;
            lastTime=0;
        }
        static Frame Thumbnail(Frame f) => f.Sample(f.Full,256,144);
        public void Interrupt() {
            if(Armed) possibleMotion=0;
            else Reset();
        }
        public void Arm(Frame previousImage,IEnumerable<Rectangle> supplied=null) {
            if(Armed) {possibleMotion=0;return;}
            var boxes=supplied?.ToArray()??patches.Select(p=>p.Box).ToArray();
            Reset();
            if(previousImage==null)return;
            armed=Thumbnail(previousImage);
            foreach(var box in boxes)
                patches.Add((box,previousImage.Sample(box,36,36)));
        }

        // Ignore modest, uniform changes of illumination. A small cluster of
        // nearby changed pixels is stronger motion evidence than isolated noise.
        enum Motion { Quiet, Local, Large }
        static Motion Compare(Frame a,Frame b,bool dieRegion=false) {
            var left=a.Data;var right=b.Data;
            int shift=0;
            for(int i=0;i<left.Length;i+=4)
                shift+=right[i]+right[i+1]+right[i+2]-left[i]-left[i+1]-left[i+2];
            shift=Math.Max(-24,Math.Min(24,shift/(3*a.W*a.H)));
            int[] columns=new int[a.W];
            int coherent=0,large=0;
            for(int y=0;y<a.H;y++) {
                int changed=0;
                for(int x=0;x<a.W;x++) {
                    int p=(y*a.W+x)*4;
                    int delta=Math.Abs(right[p]-left[p]-shift)+Math.Abs(right[p+1]-left[p+1]-shift)
                        +Math.Abs(right[p+2]-left[p+2]-shift);
                    // Rolling three-row bit mask, with a three-column window.
                    columns[x]=((columns[x]<<1)&7) | (delta>66?1:0);
                    changed+=Bits[columns[x]];
                    if(x>=3) changed-=Bits[columns[x-3]];
                    if(changed>=5) coherent++;
                    if(delta>110) large++;
                }
            }
            // Require spatial coverage as well as adjacency. A few glint
            // pixels used to cancel the entire decision on a single frame.
            int strongArea=a.W*a.H/(dieRegion?10:32);
            if(large>strongArea && coherent>strongArea/2) return Motion.Large;
            return coherent>=Math.Max(8,a.W*a.H/600)?Motion.Local:Motion.Quiet;
        }
        static readonly int[] Bits={0,1,1,2,1,2,2,3};

        bool ConfirmMotion(Motion motion) {
            if(motion==Motion.Quiet) possibleMotion=0;
            return motion==Motion.Large || (motion==Motion.Local && ++possibleMotion>=3);
        }

        Motion CompareFrame(Frame reference,Frame thumb,Frame f) {
            var motion=Compare(reference,thumb);
            if(motion==Motion.Large)return motion;
            foreach(var p in patches) {
                var local=Compare(p.Image,f.Sample(p.Box,36,36),true);
                if(local==Motion.Large) {
                    // A tiny camera bump can move every letter edge at once.
                    // Debounce it only if a single translation explains the
                    // entire scene. A persistent shift still forces a reread.
                    return CameraBump(reference,f,p)?Motion.Local:Motion.Large;
                }
                if(local>motion)motion=local;
            }
            return motion;
        }
        bool CameraBump(Frame reference,Frame f,(Rectangle Box,Frame Image) suspect) {
            for(int y=-1;y<=1;y++)for(int x=-1;x<=1;x++) {
                if(x==0 && y==0)continue;
                bool Quiet((Rectangle Box,Frame Image) p) {
                    var box=p.Box;
                    box.Offset(x,y);
                    return Compare(p.Image,f.Sample(box,36,36),true)==Motion.Quiet;
                }
                if(!Quiet(suspect) || !patches.All(Quiet))continue;
                var area=f.Full;
                area.Offset(x,y);
                if(Compare(reference,f.Sample(area,reference.W,reference.H))==Motion.Quiet)return true;
            }
            return false;
        }
        public bool Ready(Frame f,long ms) {
            Moved=false;
            var thumb=Thumbnail(f);
            if(armed!=null) {
                if(!ConfirmMotion(CompareFrame(armed,thumb,f))) return false;
                armed=null;
            }
            bool restart=anchor==null || size!=f.Full.Size || ms<=lastTime || ms-lastTime>StaleMs;
            if(!restart) {
                restart=ConfirmMotion(CompareFrame(anchor,thumb,f));
                Moved=restart && (Reading || Decision!=null);
            }
            if(restart) {
                Reset();
                anchor=thumb;
                size=f.Full.Size;
            } else if(possibleMotion==0) still++;
            lastTime=ms;
            // Keep a settled overlay visible during an isolated disturbance.
            // Don't count a disturbed frame toward a new consensus.
            return Decision!=null || (still>=2 && possibleMotion==0);
        }

        static bool Matches(Read a,Read b) => a.Accepted && b.Accepted &&
            a.Sides==b.Sides && a.Guess==b.Guess && Tray.IoU(a.Box,b.Box)>.60;
        static bool SameLayout(Roll a,Roll b) => a.Total.HasValue && b.Total.HasValue &&
            a.Dice.Count==b.Dice.Count &&
            a.Dice.All(d=>b.Dice.Count(p=>Matches(d,p))==1) &&
            b.Dice.All(d=>a.Dice.Count(p=>Matches(d,p))==1);

        void Track(Frame frame,IEnumerable<Rectangle> boxes) {
            if(patches.Count==0)
                foreach(var box in boxes)patches.Add((box,frame.Sample(box,36,36)));
        }

        // Call once per fresh, Ready, undecided camera frame. Only vote the
        // previous exposure after this frame passed motion and timing checks.
        // Reset drops unfinished work and completed but unverified results.
        public Frame Advance(Frame frame,Frame empty,int expected,Func<Frame,Rectangle,Read> predict,Func<bool> timeUp) {
            if(pending!=null && pending.Done) {
                var completed=pending;
                pending=null;
                Confirm(completed.Result,completed.Image);
                if(Decision!=null)return completed.Image;
            }
            if(pending==null) {
                pending=new Tray.Analysis(frame,empty,expected);
                Track(frame,pending.Boxes);
                if(timeUp())return null;
            }
            while(!pending.Done) {
                pending.Next(predict);
                if(timeUp())break;
            }
            return null;
        }

        public Roll Confirm(Roll r,Frame frame=null) {
            if(Decision!=null) return Decision;
            if(frame!=null)Track(frame,r.Dice.Select(d=>d.Box));
            samples.Add(r);
            // Vote on actual complete layouts, never on just the sum. A
            // lone bad frame or an abstention need not restart the vote.
            var best=samples.Where(s=>s.Total.HasValue)
                .Select(s=>new {Roll=s,Votes=samples.Count(t=>SameLayout(s,t))})
                .OrderByDescending(s=>s.Votes).FirstOrDefault();
            if(best!=null && SameLayout(best.Roll,r) && best.Votes>=3 && best.Votes*2>samples.Count &&
               best.Votes-samples.Count(s=>s.Total.HasValue && !SameLayout(best.Roll,s))>=2)
                // The display, close-up and saved prediction all refer to the
                // confirming frame, including its actual (slightly jittery) boxes.
                Decision=r;
            else if(samples.Count==Limit)
                Decision=Unresolved();
            return Decision ?? new Roll{Problem="Reading dice..."};
        }

        Roll Unresolved() {
            var common=samples.GroupBy(s=>s.Problem).OrderByDescending(g=>g.Count()).First();
            var result=new Roll{Problem=common.Count()>Limit/2 && !string.IsNullOrEmpty(common.Key)
                ? common.Key : "Uncertain roll. Read again or reposition dice."};
            // Use one observed layout for the overlay. Unstable values become
            // question marks even when the last frame happened to accept them.
            foreach(var d in samples.Last().Dice) {
                if(samples.Count(s=>s.Dice.Count(p=>Matches(d,p))==1)>=5)
                    result.Dice.Add(d);
                else result.Dice.Add(new Read{Box=d.Box,Center=d.Center,Evidence=d.Evidence,
                    Reason=!d.Accepted && !string.IsNullOrEmpty(d.Reason)?d.Reason:"Unstable reading"});
            }
            return result;
        }
    }
}
