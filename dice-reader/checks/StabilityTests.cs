using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;
using System.Windows.Forms;

namespace Dice {
    static partial class Check {
        // Separate from the deterministic tests. Elapsed times depend on CPU
        // speed and contention. Only the packaged synthetic demo is loaded.
        static void LiveReplay() {
            Application.EnableVisualStyles();
            string local=Path.GetFullPath("out/live-fixture-"+Guid.NewGuid().ToString("N"));
            using(var ui=new ReaderForm(Path.GetFullPath("out/DiceReader/marks.onnx"),local)) {
                ui.StartPosition=FormStartPosition.Manual;
                ui.Location=new Point(-10000,-10000);
                ui.ShowInTaskbar=false;
                ui.Show();Application.DoEvents();
                ui.LivePulse(1,Expect);
                ui.LivePulse(2,Expect);
                ui.Close();
            }
        }

        static void StabilityChecks(Frame sample, Frame empty,Func<Frame,Rectangle,Read> model) {
            SlowTrayChecks();
            MotionReplay(sample,empty,model);
            var region=new Rectangle(200,40,392,268);
            // The detector now recovers the red die as a single box.
            // Competing numeral candidates keep the close-up unresolved.
            MotionReplay(sample.Sample(region,392,268),empty.Sample(region,392,268),model,1,null);
            region=new Rectangle(520,12,392,288);
            MotionReplay(sample.Sample(region,392,288),empty.Sample(region,392,288),model,1,5);
            var burst=new Burst();
            Read Die(int x,int face) => new Read {Accepted=true,Sides=6,Guess=face,Box=new Rectangle(x,80,90,90)};
            Roll Single(int value,int offset=0) => new Roll {Dice={Die(140+offset,value)}};
            var unclear=new Roll{Problem="Reduce glare",Dice={new Read{Box=new Rectangle(140,80,90,90)}}};
            var first=burst.Confirm(Single(5));
            Expect(first.Total==null && first.Dice.Count==0,"hide provisional labels");
            burst.Confirm(unclear);
            burst.Confirm(Single(5,-4));
            Expect(burst.Confirm(Single(5,5)).Total==5,"consensus survives one lost frame and box jitter");
            var held=burst.Decision;
            Expect(held.Dice.Single().Box.X==145,"the held annotation uses the confirming frame");
            Expect(held==burst.Confirm(Single(2)) && held==burst.Confirm(unclear),"hold the entire overlay");
            burst.Reset();
            for(int i=0;i<7;i++) burst.Confirm(i%2==0?Single(3):Single(2));
            Expect(burst.Decision!=null && burst.Decision.Total==null && burst.Decision.Dice.Single().Text=="?",
                "close vote becomes one retry");
            Expect(burst.Confirm(Single(1))==burst.Decision && burst.Decision.Total==null,"retry stays held");
            burst.Reset();
            for(int i=0;i<7;i++) burst.Confirm(unclear);
            Expect(burst.Decision?.Status=="Reduce glare","keep useful retry reason");
            burst.Reset();
            for(int i=0;i<6;i++)burst.Confirm(unclear);
            var last=new Read{Box=new Rectangle(146,80,90,90),Evidence=new PolyEvidence{Span=22},Reason="Unclear numeral"};
            burst.Confirm(new Roll{Problem="Unclear numeral",Dice={last}});
            var uncertain=burst.Decision.Dice.Single();
            Expect(!uncertain.Accepted && uncertain.Box==last.Box && uncertain.Evidence==last.Evidence &&
                uncertain.Reason=="Unclear numeral","inspect the actual withheld mark without publishing a guess");

            burst.Reset();
            var pair=new Roll{Dice={Die(100,2),Die(300,5)}};
            var swapped=new Roll{Dice={Die(100,5),Die(300,2)}};
            for(int i=0;i<7;i++) burst.Confirm(i%2==0?pair:swapped);
            Expect(burst.Decision!=null && !burst.Decision.Total.HasValue,"equal sums with different layouts");
            burst.Reset();
            burst.Confirm(pair);burst.Confirm(new Roll{Dice={Die(299,5),Die(105,2)}});
            Expect(burst.Confirm(pair).Total==7,"match by position despite list order");

            // Replay a brightening camera with small independent sensor noise and
            // scattered bad pixels. A held roll must stop consuming inference.
            burst.Reset();
            var rng=new Random(227);
            const int frames=90;
            int calls=0;
            var noisy=new Frame(sample.W,sample.H,new byte[sample.Data.Length]);
            for(int i=0;i<frames;i++) {
                int shift=(int)((i<5?3:20)*Math.Sin(i*.3));
                for(int j=0;j<sample.Data.Length;j+=4) {
                    int jitter=shift+rng.Next(-6,7);
                    for(int k=j;k<j+3;k++) noisy.Data[k]=(byte)Math.Max(0,Math.Min(255,sample.Data[k]+jitter));
                }
                for(int j=0;j<90;j++) {
                    int pixel=rng.Next(sample.W*sample.H)*4;
                    noisy.Data[pixel]=noisy.Data[pixel+1]=noisy.Data[pixel+2]=255;
                }
                if(burst.Ready(noisy,i*110) && burst.Decision==null) {
                    calls++;
                    burst.Confirm(Tray.Analyze(noisy,empty,5,model),noisy);
                }
                if(i>=4 && burst.Decision?.Total!=19) throw new Exception("Lost still result at frame "+i+" "+burst.Decision?.Status);
            }
            Expect(calls==3,"90 frames with lighting drift and noise, only three predictions");
            Expect(!burst.Ready(empty,frames*110) && burst.Decision==null,"removal clears held result immediately");

            // A small mark on a distant die can be smaller than a thumbnail pixel.
            burst.Reset();
            var large=new Frame(3840,2160,new byte[3840*2160*4]);
            for(int i=0;i<5;i++) if(burst.Ready(large,110*i)) burst.Confirm(Single(4),large);
            Expect(burst.Decision?.Total==4,"4K stationary");
            for(int y=119;y<131;y++) for(int x=179;x<191;x++) large.Data[4*(y*large.W+x)+1]=255;
            Expect(burst.Ready(large,550) && burst.Ready(large,660) && burst.Decision?.Total==4,"debounce local 4K disturbance");
            Expect(!burst.Ready(large,770) && burst.Decision==null,"persistent same-position change at 4K");
            for(int i=8;i<12;i++) if(burst.Ready(large,i*110)) burst.Confirm(Single(6),large);
            Expect(burst.Decision?.Total==6,"same-position replacement can settle");
            var armed=new Burst();
            armed.Arm(large,burst.Decision.Dice.Select(d=>d.Box));
            armed.Interrupt();armed.Arm(null);
            Expect(armed.Armed && !armed.Ready(large,3000),"reroll guard survives interruption and repeated New roll");
            for(int y=119;y<131;y++) for(int x=179;x<191;x++)large.Data[4*(y*large.W+x)+1]=0;
            for(int i=0;i<7;i++) if(armed.Ready(large,3110+110*i))armed.Confirm(Single(4),large);
            Expect(!armed.Armed && armed.Decision?.Total==4,"explicit reroll checks small 4K numeral changes");
            Expect(!burst.Ready(large,2200) && burst.Decision==null,"stale after lock");
            // Fine lettering moves dramatically within a patch after a tiny
            // camera nudge. Independent movement of two dice is not a nudge.
            Frame Pattern(int left,int right) {
                var im=new Frame(640,360,new byte[640*360*4]);
                var noise=new Random(81);
                foreach(int start in new[]{100,300})
                    for(int y=86;y<163;y++)for(int x=start+6;x<start+83;x++) {
                        int px=4*(y*im.W+x+(start==100?left:right));
                        im.Data[px]=im.Data[px+1]=im.Data[px+2]=(byte)noise.Next(256);
                    }
                return im;
            }
            burst.Reset();
            var stable=Pattern(0,0);
            for(int i=0;i<5;i++)if(burst.Ready(stable,110*i))burst.Confirm(pair,stable);
            Expect(burst.Ready(Pattern(1,1),550) && burst.Decision==pair,"common one-pixel camera bump");
            Expect(burst.Ready(stable,660) && burst.Decision==pair,"no reread after bump");
            Expect(!burst.Ready(Pattern(-1,1),770) && burst.Decision==null,
                "different displacements cannot be explained by camera movement");
            Console.WriteLine("Stationary replay: 90 noisy frames, "+calls+" full tray analyses, total held at 19 after settling");
        }

        // A slow CPU still gets fresh motion checks between individual dice.
        // Keep time virtual so the regression does not sleep for each label.
        static void SlowTrayChecks() {
            var empty=new Frame(560,360,new byte[560*360*4]);
            var frame=new Frame(empty.W,empty.H,new byte[empty.Data.Length]);
            for(int i=0;i<12;i++)
                for(int y=30;y<90;y++)for(int x=40;x<100;x++) {
                    int p=4*(x+135*(i%4)+frame.W*(y+120*(i/4)));
                    frame.Data[p]=frame.Data[p+1]=frame.Data[p+2]=180;
                }
            var changed=new Frame(frame.W,frame.H,(byte[])frame.Data.Clone());
            for(int y=40;y<80;y++)for(int x=50;x<90;x++) {
                int p=4*(x+frame.W*y);
                changed.Data[p]=changed.Data[p+1]=changed.Data[p+2]=80;
            }
            var b=new Burst();
            long now=0;
            int predictions=0;
            Frame source=null,evidence=null;
            bool unsure=false;
            Read Slow(Frame image,Rectangle box) {
                if(predictions%12==0)source=image;
                if(image!=source)throw new Exception("Mixed exposures during a live tray read");
                predictions++;
                now+=100;
                return new Read{Box=box,Sides=6,Guess=3,Accepted=!unsure,Reason=unsure?"Unclear":""};
            }
            void Poll(Frame pixels) {
                long start=now;
                var fresh=new Frame(pixels.W,pixels.H,pixels.Data);
                if(b.Ready(fresh,start) && b.Decision==null)
                    evidence=b.Advance(fresh,empty,12,Slow,()=>now-start>=80);
                now=Math.Max(now,start+110);
            }
            void Start() {
                b.Reset();predictions=0;evidence=null;
                Poll(frame);Poll(frame);
            }
            Start();
            for(int i=0;i<36;i++)Poll(frame);
            Expect(predictions==36 && b.Reading && b.Decision==null && evidence==null,
                   "three slow votes stay provisional until a new exposure");
            Poll(frame);
            Expect(b.Decision?.Total==36 && evidence==source && now==39*110,
                   "12 dice at 100 ms each settle on their original exposure");
            var held=b.Decision;
            for(int i=0;i<20;i++)Poll(frame);
            Expect(predictions==36 && held==b.Decision,"automatic hold after a slow vote");

            Start();
            Poll(frame);Poll(changed);
            Expect(b.Moved && !b.Reading && predictions==1,"check die patches before even the first vote finishes");
            Start();
            for(int i=0;i<36;i++)Poll(frame);
            Poll(changed);
            Expect(b.Moved && !b.Reading && b.Decision==null && evidence==null,
                   "motion after last inference blocks pre-motion lock");
            Start();
            for(int i=0;i<36;i++)Poll(frame);
            now+=900;Poll(frame);
            Expect(!b.Reading && b.Decision==null && evidence==null,"late exposure cannot confirm a slow read");
            Start();
            unsure=true;
            for(int i=0;i<90;i++)Poll(frame);
            Expect(predictions==84 && b.Decision?.Problem=="Unclear" && b.Decision.Total==null,
                   "a slow refusal still ends after seven votes");
        }

        // Unlike independent sensor noise, focus and reflections affect
        // contiguous pixels. No dice move in these frames.
        static Frame Disturb(Frame frame,int i,int x0,int y0) {
            var changed=new Frame(frame.W,frame.H,(byte[])frame.Data.Clone());
            int shift=i%2;
            if(shift!=0)
                for(int y=0;y<frame.H;y++)
                    Buffer.BlockCopy(frame.Data,y*frame.W*4,changed.Data,(y*frame.W+shift)*4,(frame.W-shift)*4);
            for(int y=y0;y<y0+6;y++) for(int x=x0;x<x0+6;x++)
                for(int c=0;c<3;c++) changed.Data[(y*frame.W+x)*4+c]=(byte)(i%3==1?240:30);
            return changed;
        }

        static void MotionReplay(Frame sample, Frame empty,Func<Frame,Rectangle,Read> model,int count=5,int? expected=19) {
            var b=new Burst();
            int analyses=0,lost=0;
            for(int i=0;i<55;i++) {
                var f=i%10==5?Disturb(sample,i,count==1?164:364,count==1?158:198):sample;
                if(b.Ready(f,i*110) && b.Decision==null) {
                    analyses++;
                    var read=Tray.Analyze(f,empty,count,model);
                    b.Confirm(read,f);
                }
                if(i>=(expected.HasValue?4:9) && (b.Decision==null || b.Decision.Total!=expected ||
                    (!expected.HasValue && b.Decision.Problem!="Conflicting numbers. Reposition the die"))) lost++;
            }
            Expect(analyses==(expected.HasValue?3:7) && lost==0,"suppress transient glare and camera shift");
            Console.WriteLine($"Transient replay (expected count {count}): {b.Decision.Status}, {analyses} analyses, {lost} frames without original result after settling");
        }

        static void StableDesktop(ReaderForm ui) {
            ui.StartPosition=FormStartPosition.Manual;
            ui.ShowInTaskbar=false;
            ui.Location=new Point(-10000,-10000);
            ui.Show();
            Application.DoEvents();
            var retry=ui.Controls.OfType<Panel>().SelectMany(p=>p.Controls.OfType<Button>()).Single(b=>b.Text=="Read again");
            for(int i=0;i<4;i++) ui.UpdateLiveResult(i*110);
            Expect(!retry.Visible && ui.DisplayedTotal==null,"desktop pending");
            for(int i=4;i<20;i++) ui.UpdateLiveResult(i*110);
            Expect(retry.Visible && ui.DisplayedTotal==19 && ui.Locked,"desktop held roll");
            var toggle=ui.Controls.OfType<Panel>().SelectMany(p=>p.Controls.OfType<CheckBox>()).Single(c=>c.Text=="Lock on read");
            Expect(toggle.Checked,"hard lock by default");
            ui.UpdateLiveResult(10000);
            Expect(ui.Locked && ui.DisplayedTotal==19,"locked frame is independent of camera timing");
            using(var bmp=new Bitmap(ui.Width,ui.Height)) {
                ui.DrawToBitmap(bmp,new Rectangle(Point.Empty,bmp.Size));
                bmp.Save("out/held-result.png",ImageFormat.Png);
            }
            retry.PerformClick();
            Expect(ui.DisplayedTotal==null && !retry.Visible && !ui.Locked,"desktop retry clears result");
            for(int i=20;i<25;i++) ui.UpdateLiveResult(i*110);
            Expect(ui.DisplayedTotal==19,"new decision on same pixels");
            toggle.Checked=false;
            Expect(!ui.Locked && ui.DisplayedTotal==null,"switch back to automatic mode");
            for(int i=25;i<30;i++) ui.UpdateLiveResult(i*110);
            Expect(!ui.Locked && ui.DisplayedTotal==19,"automatic mode");
            toggle.Checked=true;
            Expect(ui.Locked && ui.DisplayedTotal==19,"manual lock of settled result");
            ui.TestCount(4);
            Expect(!ui.Locked && ui.DisplayedTotal==null,"count change discards locked frame");
            ui.CheckSlowCamera(Expect);
            ui.Close();
        }
    }

    // Compile this adapter only into Check.exe. Feed the real camera tick
    // numbered-d6 demo pixels, with a fake clock and no hardware access.
    sealed partial class ReaderForm {
        // Feed new full-resolution buffers through the production timer
        // callback. Never start a camera or open a user's saved examples.
        internal void LivePulse(int copies,Action<bool,string> expect) {
            if(mixed==null)throw new InvalidOperationException("Build the full desktop package first.");
            Demo(true);
            Frame Repeat(Frame input) {
                if(copies==1)return input;
                var bytes=new byte[input.Data.Length*copies];
                int stride=input.W*4;
                for(int y=0;y<input.H;y++)for(int i=0;i<copies;i++)
                    Buffer.BlockCopy(input.Data,y*stride,bytes,(y*copies+i)*stride,stride);
                return new Frame(input.W*copies,input.H,bytes);
            }
            var scene=Repeat(current);
            empty=Repeat(empty);
            SetArea(Rectangle.Empty,scene.Full.Size);
            camera=new Camera(Local);demo=false;
            updating=true;count.Value=6*copies;updating=false;
            ClearResult("Waiting for a still roll");
            int polls=0;
            Frame Next() {
                polls++;
                var data=(byte[])scene.Data.Clone();
                // The first two unused alpha bytes identify the exposure.
                data[3]=(byte)polls;data[7]=(byte)(polls>>8);
                return new Frame(scene.W,scene.H,data);
            }
            var watch=Stopwatch.StartNew();
            long last=-timer.Interval,maxGap=0,busy=0;
            while(shown==null && watch.ElapsedMilliseconds<30000) {
                int wait=(int)(timer.Interval+last-watch.ElapsedMilliseconds);
                if(wait>0)System.Threading.Thread.Sleep(wait);
                long start=watch.ElapsedMilliseconds;
                if(polls>0)maxGap=Math.Max(maxGap,start-last);
                last=start;
                Tick(Next,()=>watch.ElapsedMilliseconds);
                busy+=watch.ElapsedMilliseconds-start;
            }
            int stamp=confirmed==null?0:confirmed.Data[3]+256*confirmed.Data[7];
            Console.WriteLine($"Live {scene.W}x{scene.H}   {shown?.Status??"Timeout"}   "+
                $"{watch.ElapsedMilliseconds} ms, {polls} polls, longest gap {maxGap} ms, "+
                $"in callback {busy} ms, exposure {stamp}, locked {locked}");
            expect(locked && !timer.Enabled && shown?.Total==40*copies,"mixed live total and lock");
            expect(current==confirmed && stamp>0 && stamp<polls,"verified earlier exposure is displayed");
            // aurora_startup, ordered by the left edge within each copy.
            string[] truth={"8=3","4=3","10=4","12=7","6=3","20=20"};
            var reads=shown.Dice.OrderBy(d=>d.Box.Left).Select(d=>d.Sides+"="+d.Guess);
            expect(reads.SequenceEqual(Enumerable.Repeat(truth,copies).SelectMany(a=>a)),"live layout");
            int stopped=polls;
            Tick(Next,()=>watch.ElapsedMilliseconds);
            expect(polls==stopped,"no frame polling after lock");
            Stop();
        }

        internal void CheckSlowCamera(Action<bool,string> expect) {
            Demo(false);
            var roll=current;
            SetArea(Rectangle.Empty,roll.Full.Size);
            camera=new Camera(Local);
            demo=false;
            ClearResult("Waiting for a still roll");
            long now=0;
            int polls=0;
            void Poll(Frame f) {
                int calls=0;
                // Detection and each prediction consume one tick each.
                Tick(()=>{polls++;return f;},()=>now+(calls++==0?0:100));
                now+=110;
            }
            Frame Pending() {
                Frame evidence=null;
                for(int i=0;i<20;i++) {
                    var copy=new Frame(roll.W,roll.H,roll.Data);
                    if(i==14)evidence=copy;
                    Poll(copy);
                }
                expect(burst.Reading && !locked && confirmed==null && shown==null,"camera hides unverified votes");
                return evidence;
            }
            Pending();
            Poll(empty);
            expect(!burst.Reading && shown==null && !locked,"no stale total when the tray clears at lock time");
            ReadAgain();timer.Stop();
            Pending();
            for(int i=0;i<8;i++)Poll(null);
            expect(!burst.Reading && shown==null && current==null && !locked,"stalled camera drops pending lock");
            Pending();
            Tick(()=>{now+=900;return roll;},()=>now);
            expect(!burst.Reading && shown==null && !locked,"slow acquisition cannot verify a stale vote");
            ReadAgain();timer.Stop();
            var last=Pending();
            Poll(roll);
            expect(locked && shown?.Total==19 && current==last && confirmed==last && !timer.Enabled,
                   "camera locks and restores the analyzed exposure after a fresh check");
            int stopped=polls;
            now+=9000;Poll(empty);
            expect(stopped==polls && locked && shown?.Total==19,"locked camera stops even acquiring frames");
            NewRoll();timer.Stop();
            for(int i=0;i<6;i++)Poll(roll);
            expect(!locked && shown==null && burst.Armed,"manual reroll does not reuse a prior slow result");
            Poll(empty);Poll(roll);Poll(roll);Poll(roll);
            expect(burst.Reading,"camera starts a clean analysis after movement");
            TestCount(4);timer.Stop();
            expect(!burst.Reading && current==null && shown==null,"count change cancels unfinished inference");
            Stop();
        }
    }
}
