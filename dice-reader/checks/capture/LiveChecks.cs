using System;
using System.Drawing;
using System.Linq;
using System.Threading;

namespace Dice {
    static partial class Check {
        static void DarkMatChecks() {
            const int w=1920,h=1080;
            var mat=new Frame(w,h,new byte[w*h*4]);
            var reference=new Frame(w,h,new byte[w*h*4]);
            // A dark woven surface gets brighter when the camera adjusts.
            var random=new Random(15);
            for(int y=0;y<h;y++)for(int x=0;x<w;x++) {
                int p=4*(y*w+x);
                int tone=18+30*x/w+random.Next(-10,11);
                for(int k=p;k<p+3;k++) {
                    mat.Data[k]=(byte)tone;
                    reference.Data[k]=(byte)(tone/3);
                }
            }
            Expect(AutomaticReader.Locate(mat,null,out _).Length==0,
                "uneven dark mat needs no calibration to stay clear");
            var roll=Patch(mat,650,360,180,180);
            // On a dark die only strokes stand out from the background.
            for(int y=440;y<596;y+=28)for(int x=1100;x<1256;x+=28)
                if(x==1100 || x==1240 || y==440 || y==580)
                    for(int v=y;v<y+15;v++)for(int u=x;u<x+15;u++) {
                        int p=4*(v*w+u);
                        roll.Data[p+2]=215;
                    }
            foreach(var prior in new Frame[]{null,reference}) {
                var boxes=AutomaticReader.Locate(roll,prior,out var warning);
                Expect(warning=="" && boxes.Length==2 && boxes[0].Contains(740,450) &&
                    boxes[1].Contains(1170,510),"solid die and separated strokes survive exposure drift");
            }
            var clipped=Patch(roll,0,300,90,200);
            var result=AutomaticReader.Single(clipped,null,(image,r)=>
                new Read{Accepted=true,Guess=3,Sides=6,Score=.97,Box=r});
            Expect(result.Dice.Count==3 && result.Problem.Contains("edge") && !result.Total.HasValue,
                "clipping blocks a total even if every model guess is confident");
        }

        static void LiveChecks() {
            DarkMatChecks();
            var bodies=new System.Collections.Generic.List<RectangleF>{
                new RectangleF(80,50,80,80), new RectangleF(100,135,80,80)
            };
            var label=ReaderForm.PlaceLabel(new Size(320,240),bodies[1],new SizeF(70,26),bodies);
            Expect(!bodies.Any(b=>b.IntersectsWith(label)) && label.Bottom<=240,
                "a label above the lower die would cover the other die");
            var vote=new LiveVote();
            var box=new Rectangle(240,120,130,130);
            var plain=new Frame(640,360,new byte[640*360*4]);
            var die=Patch(plain,240,120,130,180);
            var glare=Patch(die,270,160,8,235);
            Roll Guess(int value,double score) => new Roll {
                Dice={new Read{Box=box,Accepted=true,Sides=6,Guess=value,Score=score}}
            };
            vote.Confirm(Guess(3,.96),die);
            Expect(vote.Decision==null && vote.Image==null,"one exposure is provisional");
            vote.Confirm(Guess(3,.88),glare);
            Expect(vote.Decision?.Total==3 && vote.Image==die,"keep the stronger of two agreeing exposures");
            vote.Reset();
            vote.Confirm(Guess(5,.99),glare);
            vote.Confirm(Guess(3,.80),glare);
            Expect(vote.Decision==null,"conflicting first read requires more evidence");
            vote.Confirm(Guess(3,.92),die);
            Expect(vote.Decision?.Total==3 && vote.Image==die,"outvote an overconfident first read");
            vote.Reset();
            for(int i=1;i<=3;i++)vote.Confirm(Guess(i,.98),die);
            Expect(vote.Decision!=null && vote.Decision.Total==null && !vote.Decision.Dice.Single().Accepted,
                "conflict stops without publishing a guess");

            var reader=new AutomaticReader();
            var ink=Patch(die,265,148,45,10);
            var flipped=Patch(die,305,180,45,10);
            long now=0;
            int calls=0;
            Read Predict(Frame frame,Rectangle region) {
                calls++;
                return new Read {Box=region,Accepted=true,Sides=6,Guess=frame==flipped?4:2,Score=.95};
            }
            void Feed(Frame image,int n) {
                for(int i=0;i<n;i++)reader.Observe(image,now+=100,Predict);
            }
            Feed(ink,10);
            string first=reader.RollId;
            Expect(reader.Decision?.Total==2 && calls==2,"two strong live exposures suffice");
            Feed(Patch(Patch(plain,243,119,130,180),268,147,45,10),8);
            Expect(reader.RollId==first && calls==2,"small desk shift does not reopen a vote");
            Feed(flipped,10);
            Expect(reader.RollId!=first && reader.Decision?.Total==4 && calls==4,"new print at the same spot");
            reader.Reset();
            using(var started=new ManualResetEventSlim())
            using(var resume=new ManualResetEventSlim()) {
                Read Slow(Frame image,Rectangle region) {
                    started.Set();
                    if(!resume.Wait(3000))throw new TimeoutException();
                    return Predict(image,region);
                }
                try {
                    for(int i=0;i<3;i++)reader.Observe(ink,now+=100,Slow,true);
                    Expect(started.Wait(3000) && reader.Reading && reader.Decision==null,"background read started");
                    Feed(plain,3);
                    Expect(reader.Decision==null && !reader.Reading,"movement interrupts a running job");
                } finally {
                    resume.Set();
                    reader.Stop();
                }
                Feed(flipped,10);
                Expect(reader.Decision?.Total==4 && reader.Selected==flipped,"abandoned result never enters the next vote");
            }

            var gray=new Frame(128,128,new byte[128*128*4]);
            Expect(!PolyReader.SeparateInk(gray),"no color retry for a neutral patch");
            var color=Patch(gray,52,52,24,180);
            Expect(PolyReader.SeparateInk(color) && Math.Abs(color.Data[0]-color.Data[(64*128+64)*4])>120,
                "isolate colored ink while ignoring neutral highlights");
        }
    }
}
