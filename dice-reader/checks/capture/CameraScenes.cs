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

        static void CameraScenes() {
            var reader=new AutomaticReader();
            int calls=0;
            long time=0;
            Read Predict(Frame frame,Rectangle box) {
                calls++;
                return new Read{Box=box,Sides=6,Guess=2,Accepted=true};
            }
            void Feed(Frame frame,int count=14) {
                for(int i=0;i<count;i++)reader.Observe(frame,time+=100,Predict,()=>false);
            }
            var clear=new Frame(3840,2160,new byte[3840*2160*4]);
            var die=Patch(clear,1190,838,60,200);
            var pair=Patch(die,3011,1098,60,180);
            var tiny=Patch(clear,2800,600,48,180);
            var timer=Stopwatch.StartNew();
            var detected=AutomaticReader.Locate(tiny,clear,out var issue);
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
            var labels=new LabelSession(die,"","s","r","a",false,new[]{oldRead},"","",6);
            labels.Digit(4);
            labels.Add();
            var offsetRead=Predict(die,new Rectangle(1191,838,60,60));
            var reopened=new LabelSession(die,"","s","r","b",false,new[]{offsetRead},"","",6,labels);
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
