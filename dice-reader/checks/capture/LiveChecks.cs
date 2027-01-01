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
            Expect(DieLocator.Contours(mat,null,out _).Length==0,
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
                var boxes=DieLocator.Contours(roll,prior,out var warning);
                Expect(warning=="" && boxes.Length==2 && boxes[0].Contains(740,450) &&
                    boxes[1].Contains(1170,510),"solid die and separated strokes survive exposure drift");
            }
            var clipped=Patch(roll,0,300,90,200);
            var result=AutomaticReader.Single(clipped,null,(image,r)=>
                new Read{Accepted=true,Guess=3,Sides=6,Score=.97,Box=r},DieLocator.Contours);
            Expect(result.Dice.Count==3 && result.Problem.Contains("edge") && !result.Total.HasValue,
                "clipping blocks a total even if every model guess is confident");
        }

        static void BorderChecks() {
            var size=new Size(1280,720);
            var corner=new Rectangle(0,0,64,64);
            var middle=new Rectangle(500,260,160,160);
            var boxes=new System.Collections.Generic.List<Rectangle>();
            var proposals=new System.Collections.Generic.List<DieLocator.Proposal>();
            string Layout(Rectangle contour) => DieLocator.CheckLayout(size,boxes,proposals,
                new[]{contour},new[]{contour},false,DieLocator.ContourAtEdge,"");
            Expect(Layout(corner)==AutomaticReader.NoDice,"border noise alone is not a clipped die");
            boxes.Add(middle);
            Expect(Layout(corner)=="","corner noise does not veto an unrelated center die");
            var cut=new Rectangle(0,200,110,155);
            proposals.Add(new DieLocator.Proposal{Box=new Rectangle(-30,200,140,155),Votes=3,Die=4});
            Expect(Layout(cut)==DieLocator.Clipped,"weak model proposal corroborates a clipped contour");
            proposals.Clear();
            boxes.Add(cut);
            Expect(Layout(corner)==DieLocator.Clipped,"a returned box at the boundary withholds a total");
            boxes.Clear();
            boxes.Add(new Rectangle(500,95,155,160));
            Expect(Layout(new Rectangle(480,0,350,275))==DieLocator.CloseDice,
                "a large unexplained region next to a die can still hide another one");

            var reader=new AutomaticReader((Frame f,Frame background,out string issue)=>{
                issue=AutomaticReader.NoDice;
                return Array.Empty<Rectangle>();
            });
            var tray=new Frame(640,360,new byte[640*360*4]);
            for(int i=1;i<=10;i++)reader.Observe(tray,100*i,null);
            Expect(reader.HeldEmpty && !reader.Clear && reader.Background==null,
                "a person can confirm an empty result without trusting it as a reference");
        }

        static void LocatorChecks() {
            BorderChecks();
            var bounds=new Rectangle(600,240,1280,720);
            var cut=new Frame(bounds.Width,bounds.Height,new byte[bounds.Width*bounds.Height*4]);
            var views=DieLocator.Views(cut);
            var view=views.First();
            int cols=73,plane=41*cols;
            var y=Enumerable.Repeat(-20f,7*plane).ToArray();
            for(int x=200;x<=208;x+=8) {
                int k=(192-32)/8*cols+(x-32)/8;
                y[k]=9;
                y[k+plane]=(204-x)/8f;
                y[k+2*plane]=0;
                y[k+3*plane]=y[k+4*plane]=0;
                y[k+5*plane]=4;
                y[k+6*plane]=2;
            }
            var hit=DieLocator.Decode(cut,views,y).Single();
            Expect(hit.Votes==2 && hit.Obstruction==2,"merge duplicate centers and keep obstruction signal");
            Expect(hit.Box.Contains(bounds.Width/2,bounds.Height/2) &&
                Math.Abs(hit.Box.Width-32.0*bounds.Width/view.Width)<1,"tray pixels restored without padding");
            var sensor=hit.Box;
            sensor.Offset(bounds.Location);
            Expect(sensor.Contains(bounds.X+bounds.Width/2,bounds.Y+bounds.Height/2),
                "add sensor origin once for a selected tray");
            var reference=Patch(cut,100,100,90,210);
            Expect(DieLocator.Aligned(reference,cut) && !DieLocator.Aligned(cut,null),
                "a new die may cover part of a registered reference");
            var shifted=Patch(cut,0,0,720,130);
            Expect(!DieLocator.Aligned(shifted,cut),"reject a large exposure or registration change");
        }

        static void SmallLocatorChecks(string root) {
            using(var detector=DieLocator.Bundled(root)) {
                // Isolate scale and tile seams using the packaged smoke
                // image. These resized views are not independent rolls.
                var source=Frame.Load(System.IO.Path.Combine(root,"sample/mixed.png"));
                var background=Frame.Load(System.IO.Path.Combine(root,"sample/mixed-empty.png"));
                var boxes=detector.Locate(source,background,out _);
                Expect(boxes.Length==6,"six source boxes for paired scale test");
                int direct=0,zoom=0,combined=0;
                foreach(var b in boxes) {
                    var mat=new Frame(3840,2160,new byte[3840*2160*4]);
                    int w=(int)Math.Round(100.0*b.Width/Math.Min(b.Width,b.Height));
                    int h=(int)Math.Round(100.0*b.Height/Math.Min(b.Width,b.Height));
                    var crop=source.Sample(b,w,h);
                    var region=new Rectangle(1920-w/2,1080-h/2,w,h);
                    for(int y=0;y<h;y++)Array.Copy(crop.Data,4*y*w,mat.Data,
                        ((region.Y+y)*mat.W+region.X)*4,w*4);
                    var views=DieLocator.Views(mat);
                    var result=DieLocator.Decode(mat,views,detector.Run(DieLocator.Pixels(mat,views)));
                    if(result.Any(p=>Tray.IoU(p.Box,region)>=.5))direct++;
                    if(detector.Detail(mat).Any(p=>Tray.IoU(p.Box,region)>=.5))zoom++;
                    var proposed=detector.Locate(mat,null,out _);
                    if(proposed.Any(p=>Tray.IoU(p,region)>=.5))combined++;
                    Expect(proposed.All(r=>mat.Full.Contains(r)),"detail pass returns valid sensor coordinates");
                }
                Console.WriteLine($"100px demo boxes, initial {direct}, detail {zoom}, accepted {combined} of 6");
                Expect(zoom>=direct && zoom>0,"detail pass retains small die proposals at tile seams");
            }
        }

        static void LiveChecks() {
            LocatorChecks();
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

            var reader=new AutomaticReader(DieLocator.Contours);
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
