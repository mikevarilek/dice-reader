using System;
using System.Diagnostics;
using System.Drawing;
using System.Linq;

namespace Dice {
    static partial class Check {
        static Frame Patch(Frame f,int x,int y,int side,byte level) {
            var pixels=(byte[])f.Data.Clone();
            for(int v=y;v<y+side;v++) for(int u=x;u<x+side;u++) {
                int p=(v*f.W+u)*4;
                pixels[p]=level;
                pixels[p+1]=level;
                pixels[p+2]=(byte)(level/2);
            }
            return new Frame(f.W,f.H,pixels);
        }

        static void NoisyStartup() {
            // Every exposure has different block noise, including the first
            // image. A vote still needs multiple stable exposures.
            var rng=new Random(12);
            var reader=new AutomaticReader(DieLocator.Contours);
            var still=new StillCapture(0);
            int calls=0;
            long time=800;
            bool ready=false;
            Read Predict(Frame frame,Rectangle box) {
                calls++;
                return new Read{Box=box,Sides=6,Guess=2,Accepted=true};
            }
            var id=reader.RollId;
            for(int i=0;i<15;i++,time+=100) {
                const int w=3840,h=2160,block=16;
                var pixels=new byte[w*h*4];
                for(int y=0;y<h;y+=block)for(int x=0;x<w;x+=block) {
                    byte tone=(byte)(95+(rng.Next(12)==0?18:0));
                    for(int v=y;v<y+block;v++)for(int u=x;u<x+block;u++) {
                        int p=4*(v*w+u);
                        pixels[p]=pixels[p+1]=pixels[p+2]=
                            (byte)(u>=1100 && u<1300 && v>=800 && v<1000 ? 210 : tone);
                    }
                }
                var frame=new Frame(w,h,pixels);
                reader.Observe(frame,time,Predict);
                ready|=still.Ready(frame,time);
            }
            Expect(reader.Decision?.Total==2 && calls==3 && id==reader.RollId,
                   "4K block noise during acquisition permits a vote and a stable lock");
            Expect(ready,"4K noise also permits a fresh Space snapshot");
        }

        static void CameraScenes() {
            NoisyStartup();
            var hd=Mode(1280,720,30);
            var minimum=Mode(1920,1080,15);
            var recommended=Mode(2560,1440,30);
            var preferred=Mode(3840,2160,30);
            var modes=VideoMode.Order(new[]{hd,Mode(3840,2160,10),Mode(3200,1000,30),recommended,minimum,preferred},null);
            Expect(modes.Take(3).SequenceEqual(new[]{preferred,recommended,minimum}),"supported modes first, 4K preferred");
            Expect(VideoMode.Order(modes,hd.Key)[0]==hd && VideoMode.Startup(modes).Contains(hd),
                   "saved 720p choice and low resolution fallback remain usable");
            var slow=Mode(3840,2160,15);
            Expect(VideoMode.Order(new[]{slow,recommended},null)[0]==recommended &&
                   VideoMode.Order(new[]{slow,recommended},slow.Key)[0]==slow,"prefer 30 fps unless the saved camera mode overrides it");
            var full=new Size(1920,1080);
            Expect(CameraSupport.FormatNotice(full,15)=="" && CameraSupport.FormatNotice(new Size(1080,1920),29.97)=="",
                   "minimum rate and portrait orientation");
            Expect(CameraSupport.FormatNotice(new Size(1920,1079),60).Contains("Unsupported") &&
                   CameraSupport.Receiving(new Size(1280,720),30).Contains("Below minimum"),"resolution warning");
            Expect(CameraSupport.FormatNotice(full,14.99).Contains("Unsupported") &&
                   CameraSupport.Receiving(full,0).Contains("unknown"),"low and unknown nominal rates");
            var layout=new Roll{Dice={new Read{Accepted=true,Sides=6,Guess=3,Box=new Rectangle(0,0,100,101)}}};
            Expect(CameraSupport.Advice(new Size(3840,2160),30,layout)=="","100 px box on a 4K sensor");
            layout.Dice.Add(new Read{Accepted=true,Sides=6,Guess=1,Box=new Rectangle(0,0,110,99)});
            Expect(CameraSupport.Advice(new Size(3840,2160),30,layout).Contains("99 px") && layout.Total==4,
                   "smallest die triggers advice without withholding the total");
            Expect(CameraSupport.Advice(new Size(1280,720),30,layout).Contains("99 px") &&
                   CameraSupport.Advice(new Size(1280,720),30,layout).Contains("Unsupported"),"combine warnings");
            var reader=new AutomaticReader(DieLocator.Contours);
            int calls=0;
            long time=0;
            Read Predict(Frame frame,Rectangle box) {
                calls++;
                return new Read{Box=box,Sides=6,Guess=2,Accepted=true};
            }
            void Feed(Frame frame,int count=14) {
                for(int i=0;i<count;i++)reader.Observe(frame,time+=100,Predict);
            }
            var clear=new Frame(3840,2160,new byte[3840*2160*4]);
            var die=Patch(clear,1190,838,60,200);
            var pair=Patch(die,3011,1098,60,180);
            var tiny=Patch(clear,2800,600,48,180);
            var timer=Stopwatch.StartNew();
            var detected=DieLocator.Contours(tiny,clear,out var issue);
            timer.Stop();
            Console.WriteLine($"4K detection with reference: {timer.ElapsedMilliseconds} ms, 48 px candidates: {detected.Length}");
            Feed(clear);
            string id=reader.RollId;
            Expect(reader.Clear && reader.Background==null,"4K clear candidate");
            Feed(die,1);
            Feed(clear,4);
            Expect(id==reader.RollId && calls==0,"brief local change leaves the lock alone");
            Feed(die);
            Expect(id!=reader.RollId && reader.Background==clear && reader.Decision?.Dice.Count==1,
                   "4K small die entering clear tray releases lock and is detected");
            id=reader.RollId;
            int held=calls;
            var glint=Patch(die,2500,1500,12,250);
            var shifted=Patch(clear,1191,838,60,200);
            Feed(shifted,1);
            Feed(die,2);
            var noise=new Random(12);
            var noisy=new Frame(die.W,die.H,(byte[])die.Data.Clone());
            for(int i=0;i<noisy.Data.Length;i+=4) {
                int shift=16+noise.Next(-6,7);
                for(int j=i;j<i+3;j++)noisy.Data[j]+=(byte)shift;
            }
            Feed(noisy,4);
            Feed(die,2);
            Expect(reader.RollId==id && calls==held,"brief shift, exposure drift and independent 4K noise keep lock");
            Feed(glint,5);
            Feed(pair,2);
            Feed(die,4);
            Expect(reader.RollId==id && calls==held,"glare and a brief second object leave held result alone");
            Feed(pair);
            Expect(id!=reader.RollId && reader.Decision?.Dice.Count==2,"4K new die outside existing box");
            reader.HoldReview(pair,reader.Decision.Dice.Select(d=>d.Box).ToArray());
            Expect(reader.Background==clear,"distinct reviewed dice preserve earlier clear reference");
            id=reader.RollId;
            Feed(Patch(pair,1500,720,48,200),4);
            Expect(id!=reader.RollId,"4K new die outside reviewed boxes invalidates review");

            // Re-reading a stationary photo can shift the suggested box by
            // a pixel. Keep the edit and reconnect it to this frame's proposal.
            var oldRead=Predict(die,new Rectangle(1190,838,60,60));
            var labels=new LabelSession(new PendingSnapshot(die,"","a","{}"),"s","r",false,new[]{oldRead},"","",6);
            labels.Digit(4);
            labels.Add();
            var offsetRead=Predict(die,new Rectangle(1191,838,60,60));
            var reopened=new LabelSession(new PendingSnapshot(die,"","b","{}"),"s","r",false,new[]{offsetRead},"","",6,labels);
            Expect(reopened.Revisited && reopened.Score=="4" && reopened.Body==oldRead.Box && reopened.Suggested,
                   "fresh proposal jitter preserves corrected position and score");

            var still=new StillCapture(0);
            for(int i=800;i<1300;i+=100)still.Ready(clear,i);
            Expect(!still.Ready(die,1300) && !still.Ready(die,1600) &&
                   !still.Ready(die,1700) && still.Ready(die,1800),"small 4K change restarts Space stability wait");

            reader.Reset();
            Feed(clear);
            Feed(tiny);
            Expect(reader.Decision?.Dice.Count==1 && reader.Decision.Dice[0].Accepted,
                   "4K new 48 px die releases lock and reaches classifier");
            reader.Reset();
            var faint=Patch(clear,680,837,36,18);
            // Nearly gray, below the foreground color threshold.
            for(int y=837;y<873;y++)for(int x=680;x<716;x++)
                faint.Data[4*(y*faint.W+x)+2]=18;
            Feed(faint);
            Expect(reader.Decision?.Dice.Count==0 && !reader.Clear,"unresolved small object vetoes empty candidate");
            Feed(die);
            Expect(reader.Background==null,"suspicious frame never promoted");

            // A very low contrast miss can evade both visual checks.
            var missed=Patch(clear,800,800,60,4);
            Feed(missed);
            Expect(reader.Clear && reader.Background==null,"miss is not its own reference");
            reader.HoldReview(missed,new[]{new Rectangle(800,800,60,60)});
            Feed(die);
            Expect(reader.Background==null,"correcting a miss discards the candidate");
            reader.Reset(missed);
            Feed(missed);
            reader.HoldReview(missed,new[]{new Rectangle(800,800,60,60)});
            Expect(reader.Background==null,"review invalidates a previous contaminated reference");
            reader.Reset();
            Feed(clear);
            reader.Stale(time+=900);
            Feed(die);
            Expect(reader.Background==null,"stale input cannot promote a candidate");

            id=reader.RollId;
            int start=calls;
            reader.ReadNow(die,time,Predict,DieLocator.Contours);
            Expect(reader.SingleFrame && reader.Decision?.Total==2 && id==reader.RollId &&
                   reader.Fresh(time) && !reader.Fresh(time+901),"explicit read uses the current roll and checks age");
            Feed(die,8);
            Expect(calls==start+1 && reader.SingleFrame,"single read stays held without further predictions");
            Feed(pair);
            Expect(reader.RollId!=id && !reader.SingleFrame && reader.Decision?.Total==4,
                   "movement releases explicit read and restarts automatic voting");
            reader.ReadNow(clear,time,Predict,DieLocator.Contours);
            Feed(die);
            Expect(reader.Background==null && reader.Decision?.Total==2,
                   "explicit single read cannot silently calibrate a tray");

            foreach(int w in new[]{1280,1920,3840}) {
                int h=w*9/16;
                var image=w==3840?clear:new Frame(w,h,new byte[w*h*4]);
                reader.Reset();
                Feed(image);
                int before=calls;
                var watch=Stopwatch.StartNew();
                Feed(image,60);
                watch.Stop();
                Expect(calls==before && reader.Clear,"stationary tray needs no more predictions");
                Console.WriteLine($"Held {w}x{h} tray, 60 observations: {watch.Elapsed.TotalMilliseconds/60:F2} ms/frame");
            }
        }
    }
}
