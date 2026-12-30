using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Web.Script.Serialization;

namespace Dice {
    static partial class Check {
        // No classifier or supplied count. Exercise the binary foreground and
        // component geometry separately from the live decision state.
        static void DetectionChecks() {
            const int w=320,h=200;
            Frame Solid(int value) => new Frame(w,h,Enumerable.Repeat((byte)value,w*h*4).ToArray());
            void Paint(Frame frame,Rectangle area,int blue,int green,int red) {
                for(int y=area.Top;y<area.Bottom;y++) for(int x=area.Left;x<area.Right;x++) {
                    int p=4*(x+y*w);
                    frame.Data[p]=(byte)blue; frame.Data[p+1]=(byte)green; frame.Data[p+2]=(byte)red;
                }
            }
            var bg=Solid(30);
            var low=Solid(30);
            var square=new Rectangle(112,70,48,48);
            Paint(low,square,35,27,22);
            var found=Tray.Detect(bg,low,new Size(640,400),out string issue);
            Expect(issue=="" && found.Count==1 && Tray.IoU(found[0],new Rectangle(224,140,96,96))>.95,
                   "recover low-contrast colored die at source resolution");

            // Connected streaks mimic a textured shadow extending well
            // beyond the body. Preserve the die and its clipping warning
            // when the same silhouette reaches the edge of the image.
            Frame Shadow(int top) {
                var scene=Solid(30);
                Paint(scene,new Rectangle(108,top+30,88,4),90,40,36);
                Paint(scene,new Rectangle(150,top-12,4,88),90,40,36);
                Paint(scene,new Rectangle(120,top,64,64),150,86,72);
                return scene;
            }
            found=Tray.Detect(bg,Shadow(68),bg.Full.Size,out issue);
            Expect(issue=="" && found.Count==1 && Tray.IoU(found[0],new Rectangle(120,68,64,64))>.90,
                   "trim scattered extensions of one dense die");
            found=Tray.Detect(bg,Shadow(12),bg.Full.Size,out issue);
            Expect(issue!="" && found.Count==1 && found[0].Top<=1,"never hide a clipped edge by trimming");
            var triangle=Solid(30);
            for(int y=0;y<72;y++)Paint(triangle,new Rectangle(160-y/2,54+y,y+1,1),150,86,72);
            found=Tray.Detect(bg,triangle,bg.Full.Size,out issue);
            Expect(issue=="" && found.Count==1 && Tray.IoU(found[0],new Rectangle(125,54,72,72))>.87,
                   "preserve the corners of a sparse triangular silhouette");

            var pair=Solid(30);
            var first=new Rectangle(68,46,58,58);
            var second=new Rectangle(122,103,58,58);
            Paint(pair,first,180,130,40);
            Paint(pair,second,70,180,210);
            found=Tray.Detect(bg,pair,pair.Full.Size,out issue);
            Expect(issue=="" && found.Count==2 && Tray.IoU(first,found[0])>.88 && Tray.IoU(second,found[1])>.88,
                   "resolve narrow diagonal contact");
            var longBar=Solid(30);
            Paint(longBar,new Rectangle(35,40,190,30),170,170,170);
            found=Tray.Detect(bg,longBar,longBar.Full.Size,out issue);
            Expect(issue!="" && found.Count==1,"reject wide obstruction instead of inventing a pair");

            foreach(bool vertical in new[]{false,true}) {
                // The cleanup kernel spans three pixels. Preserve a complete
                // one-pixel seam when both edges give independent support.
                var close=Solid(30);
                var a=new Rectangle(60,36,52,52);
                var b=vertical ? new Rectangle(a.Left,a.Bottom+1,52,52) :
                                 new Rectangle(a.Right+1,a.Top,52,52);
                Paint(close,a,55,175,200);
                Paint(close,b,180,35,61);
                found=Tray.Detect(bg,close,close.Full.Size,out issue);
                Expect(issue=="" && found.Count==2 && found.Any(r=>Tray.IoU(r,a)>.95) &&
                       found.Any(r=>Tray.IoU(r,b)>.95),"preserve a narrow gap between two dice");
                var strip=vertical ? new Rectangle(a.Left,a.Bottom,a.Width,1) :
                                     new Rectangle(a.Right,a.Top,1,a.Height);
                Paint(close,strip,55,175,200);
                found=Tray.Detect(bg,close,close.Full.Size,out issue);
                Expect(issue!="" && found.Count==1,"withhold a broad contact without an observable gap");
            }

            // A smooth highlight can be as bright as a pale die. Only
            // accept the faint region when there are nearby stronger marks.
            var light=Solid(170);
            var marble=Solid(170);
            Paint(marble,square,181,181,181);
            found=Tray.Detect(light,marble,marble.Full.Size,out issue);
            Expect(issue=="" && found.Count==0,"ignore a smooth highlight on a pale tray");
            for(int y=square.Top+2;y<square.Bottom;y+=6)
                for(int x=square.Left+2;x<square.Right;x+=6)
                    Paint(marble,new Rectangle(x,y,2,2),65,58,60);
            found=Tray.Detect(light,marble,marble.Full.Size,out issue);
            Expect(issue=="" && found.Count==1 && Tray.IoU(found[0],square)>.90,
                   "recover a textured pale die on a similarly bright background");

            // Two compact lobes with a shadow that partly fills the gap.
            var joined=Solid(30);
            Paint(joined,new Rectangle(97,63,31,25),80,48,36);
            for(int y=-26;y<=26;y++) {
                int radius=26-Math.Abs(y);
                Paint(joined,new Rectangle(86-radius,75+y,2*radius+1,1),80,140,225);
                Paint(joined,new Rectangle(138-radius,75+y,2*radius+1,1),220,115,80);
            }
            found=Tray.Detect(bg,joined,joined.Full.Size,out issue);
            Expect(issue=="" && found.Count==2 && Tray.IoU(found[0],new Rectangle(60,49,53,53))>.90 &&
                   Tray.IoU(found[1],new Rectangle(112,49,53,53))>.90,
                   "separate two compact silhouettes across a moderate bridge");

            var split=Solid(30);
            Paint(split,new Rectangle(60,40,70,50),120,70,50);
            Paint(split,new Rectangle(60,90,40,20),120,70,50);
            Paint(split,new Rectangle(111,98,20,15),120,70,50);
            found=Tray.Detect(bg,split,split.Full.Size,out issue);
            Expect(issue=="" && found.Count==1 && Tray.IoU(found[0],new Rectangle(60,40,71,73))>.96,
                   "join fragments of a dark face");
            Paint(split,new Rectangle(134,98,22,22),190,170,110);
            found=Tray.Detect(bg,split,split.Full.Size,out issue);
            Expect(issue=="" && found.Count==2,"keep a smaller neighboring object distinct");

            var edge=Solid(30);
            Paint(edge,new Rectangle(0,35,45,50),140,160,180);
            found=Tray.Detect(bg,edge,edge.Full.Size,out issue);
            Expect(issue!="" && found.Count==1,"clipped die requires repositioning");

            var drift=Solid(48);
            var rng=new Random(1827);
            for(int p=0;p<drift.Data.Length;p+=4)
                for(int j=0;j<3;j++) drift.Data[p+j]=(byte)(48+rng.Next(-10,11));
            found=Tray.Detect(bg,drift,drift.Full.Size,out issue);
            Expect(issue=="" && found.Count==0,"exposure drift plus independent color noise");
            Paint(drift,square,52,88,135);
            found=Tray.Detect(bg,drift,drift.Full.Size,out issue);
            Expect(issue=="" && found.Count==1 && Tray.IoU(found[0],square)>.90,
                   "die remains located during exposure drift");

            var bright=Solid(150);
            var balanced=Solid(150);
            Paint(balanced,balanced.Full,174,150,126);
            found=Tray.Detect(bright,balanced,balanced.Full.Size,out issue);
            Expect(issue=="" && found.Count==0,"a global white balance shift leaves an empty tray");
            Paint(balanced,square,80,170,192);
            found=Tray.Detect(bright,balanced,balanced.Full.Size,out issue);
            Expect(issue=="" && found.Count==1 && Tray.IoU(found[0],square)>.95,
                   "recover colored die after white balance change");

            var shadow=Solid(150);
            Paint(shadow,new Rectangle(123,64,49,58),86,101,101);
            Paint(shadow,new Rectangle(65,64,58,58),60,190,215);
            Paint(shadow,new Rectangle(172,64,58,58),70,175,185);
            found=Tray.Detect(bright,shadow,shadow.Full.Size,out issue);
            Expect(issue=="" && found.Count==2 && found[0].Right<found[1].Left-40,
                   "cast shadow on a bright tray does not join separated dice");

            var mottled=Solid(30);
            for(int y=square.Top;y<square.Bottom;y++) for(int x=square.Left;x<square.Right;x++) {
                int p=4*(x+y*w);
                byte gray=(byte)rng.Next(11,50);
                mottled.Data[p]=mottled.Data[p+1]=mottled.Data[p+2]=gray;
            }
            found=Tray.Detect(bg,mottled,mottled.Full.Size,out issue);
            Expect(issue=="" && found.Count==1 && Tray.IoU(found[0],square)>.75,
                   "recover a patterned die whose mean brightness matches the mat");

            var textured=Solid(40);
            var moved=Solid(40);
            for(int p=0;p<textured.Data.Length;p+=4) {
                byte gray=(byte)rng.Next(8,100);
                textured.Data[p]=textured.Data[p+1]=textured.Data[p+2]=gray;
            }
            for(int y=0;y<h;y++) for(int x=0;x<w;x++) {
                int src=Math.Max(0,y-3)*w+Math.Min(w-1,x+4);
                Buffer.BlockCopy(textured.Data,4*src,moved.Data,4*(y*w+x),4);
            }
            found=Tray.Detect(textured,moved,moved.Full.Size,out issue);
            Expect(issue=="" && found.Count==0,"small camera translation on textured tray");
            Paint(moved,square,80,180,150);
            found=Tray.Detect(textured,moved,moved.Full.Size,out issue);
            Expect(issue=="" && found.Count==1 && Tray.IoU(found[0],square)>.95,
                   "registration retains current-frame coordinates");

            var velvet=Solid(0);
            Paint(velvet,velvet.Full,26,16,35);
            var rose=new Frame(w,h,(byte[])velvet.Data.Clone());
            Paint(rose,square,27,18,48);
            found=Tray.Detect(velvet,rose,rose.Full.Size,out issue);
            Expect(issue=="" && found.Count==1 && Tray.IoU(found[0],square)>.95,
                   "recover faint brightening on a similarly colored dark tray");

            Paint(rose,new Rectangle(square.Left,square.Top-1,square.Width,1),27,18,48);
            Paint(rose,square,70,140,210);
            found=Tray.Detect(velvet,rose,rose.Full.Size,out issue);
            Expect(issue=="" && found.Count==1 && found[0]==square,
                   "a one-pixel fringe does not enlarge a high-contrast die");

            // A proportional shadow on a colored tray changes channels by
            // very different amounts. A red die can do the reverse.
            var amber=Solid(0);
            Paint(amber,amber.Full,48,70,108);
            var stained=new Frame(w,h,(byte[])amber.Data.Clone());
            var gap=new Rectangle(square.Right,square.Top,24,square.Height);
            Paint(stained,gap,27,39,60);
            found=Tray.Detect(amber,stained,stained.Full.Size,out issue);
            Expect(issue=="" && found.Count==0,"a dimmer patch of the same tray color is a shadow");
            var neighbor=new Rectangle(gap.Right,square.Top,48,48);
            Paint(stained,square,25,39,92);
            Paint(stained,neighbor,168,140,64);
            found=Tray.Detect(amber,stained,stained.Full.Size,out issue);
            Expect(issue=="" && found.Count==2 && Tray.IoU(found[0],square)>.95 &&
                   Tray.IoU(found[1],neighbor)>.95,"recover a red die beside a shadow on a warm tray");

            // Weak color can connect stronger paint flecks inside a die.
            // It should not enlarge the silhouette or seed a detection.
            var dim=Solid(42);
            var flecks=Solid(42);
            Paint(flecks,Rectangle.Inflate(square,10,10),33,27,32);
            found=Tray.Detect(dim,flecks,flecks.Full.Size,out issue);
            Expect(issue=="" && found.Count==0,"a faint uniform color shift alone is insufficient");
            for(int y=square.Top+2;y<square.Bottom;y+=6)
                for(int x=square.Left+2;x<square.Right;x+=6)
                    Paint(flecks,new Rectangle(x,y,2,2),145,118,124);
            found=Tray.Detect(dim,flecks,flecks.Full.Size,out issue);
            Expect(issue=="" && found.Count==1 && square.Contains(found[0]) && Tray.IoU(found[0],square)>.75,
                   "join a low-contrast textured face without adding the color halo");

            // Glints on a textured surface can connect two otherwise solid
            // dice through a wide, faint colored patch. Measure their bodies.
            foreach(int offset in new[]{28,40}) {
                var glints=Solid(42);
                var left=new Rectangle(85,72,48,48);
                var right=new Rectangle(left.Right+16,left.Top+offset,48,48);
                foreach(var die in new[]{left,right}) {
                    var patch=Rectangle.Inflate(die,10,10);
                    Paint(glints,patch,33,27,32);
                    for(int y=patch.Top+2;y<patch.Bottom;y+=6)
                        for(int x=patch.Left+2;x<patch.Right;x+=6)
                            Paint(glints,new Rectangle(x,y,2,2),145,118,124);
                }
                Paint(glints,left,125,90,65);
                Paint(glints,right,90,160,202);
                found=Tray.Detect(dim,glints,glints.Full.Size,out issue);
                Expect(issue=="" && found.Count==2 && Tray.IoU(found[0],left)>.95 &&
                       Tray.IoU(found[1],right)>.95,"exclude reflected glints from two solid bodies");
            }

            // A shadow on a bright surface can have a faint color cast
            // with sparse highlights. It must not link two nearby dice.
            var pale=Solid(160);
            var cast=Solid(160);
            var other=new Rectangle(square.Right+30,square.Top,square.Width,square.Height);
            Paint(cast,square,30,188,211);
            Paint(cast,other,100,71,75);
            Paint(cast,new Rectangle(square.Right,square.Top,30,square.Height),106,121,121);
            for(int y=square.Top+2;y<square.Bottom;y+=6)
                for(int x=square.Right+2;x<other.Left;x+=6)
                    Paint(cast,new Rectangle(x,y,2,2),119,141,141);
            found=Tray.Detect(pale,cast,cast.Full.Size,out issue);
            Expect(issue=="" && found.Count==2 && Tray.IoU(found[0],square)>.95 &&
                   Tray.IoU(found[1],other)>.95,"preserve a textured cast shadow between dice");

            // Resample by half a pixel. Two neighboring integer translations
            // now explain the tray equally well, unlike unrelated offsets.
            var softened=Solid(0);
            var fractional=Solid(0);
            for(int y=0;y<h;y++) for(int x=0;x<w;x++) {
                int p=4*(x+y*w),dx=x+1<w ? 4 : 0,dy=y+1<h ? 4*w : 0;
                byte gray=(byte)((textured.Data[p]+textured.Data[p+dx]+
                                  textured.Data[p+dy]+textured.Data[p+dx+dy])/4);
                softened.Data[p]=softened.Data[p+1]=softened.Data[p+2]=gray;
            }
            for(int y=0;y<h;y++) for(int x=0;x<w;x++) {
                int p=4*(x+y*w),from=4*(Math.Max(0,y-2)*w+Math.Min(w-2,x+3));
                byte gray=(byte)((softened.Data[from]+softened.Data[from+4])/2);
                fractional.Data[p]=fractional.Data[p+1]=fractional.Data[p+2]=gray;
            }
            found=Tray.Detect(softened,fractional,fractional.Full.Size,out issue);
            Expect(issue=="" && found.Count==0,"fractional translation on a textured empty tray");
            Paint(fractional,square,60,165,198);
            found=Tray.Detect(softened,fractional,fractional.Full.Size,out issue);
            Expect(issue=="" && found.Count==1 && Tray.IoU(found[0],square)>.94,
                   "registration after a fractional shift preserves the die's current location");
        }

        // Detection-only replay. Empty reference handling matches TrayTests,
        // including independent empty controls for the second d6 capture.
        public class DetectionScene : Scene {
            public string empty_file {get;set;}
        }

        static void DetectionScenes(string folder) {
            var json=new JavaScriptSerializer();
            var backgrounds=new Dictionary<string,Frame>();
            var elapsed=new List<double>();
            var overlaps=new List<double>();
            int matched=0,extra=0,empty=0,emptyErrors=0,exact=0,rolls=0;
            bool replay=string.Equals(new DirectoryInfo(folder).FullName.TrimEnd(Path.DirectorySeparatorChar),
                                      Path.GetFullPath("out/replay"),StringComparison.OrdinalIgnoreCase);
            foreach(string line in File.ReadLines(Path.Combine(folder,"scenes.jsonl"))) {
                var row=json.Deserialize<DetectionScene>(line);
                var source=Frame.Load(Path.Combine(folder,row.file));
                var image=Tray.Preview(source);
                string root=replay && row.dice.Length==0 ? "../render-review/numbered-d6" : folder;
                string path=Path.Combine(root,row.empty_file??Path.Combine("trays",row.rig+"_empty.png"));
                if(!backgrounds.TryGetValue(path,out Frame bg)) backgrounds[path]=bg=Tray.Preview(Frame.Load(path));
                var clock=Stopwatch.StartNew();
                var boxes=Tray.Detect(bg,image,source.Full.Size,out string issue);
                elapsed.Add(clock.Elapsed.TotalMilliseconds);
                int found=0;
                foreach(var die in row.dice) {
                    var best=boxes.OrderByDescending(b=>Tray.IoU(die.Box,b)).FirstOrDefault();
                    double overlap=Tray.IoU(die.Box,best);
                    overlaps.Add(overlap);
                    if(overlap<.5) continue;
                    boxes.Remove(best);
                    matched++;found++;
                }
                extra+=boxes.Count;
                if(row.dice.Length==0) {
                    empty++;
                    if(boxes.Count>0 || issue!="") emptyErrors++;
                } else {
                    rolls++;
                    if(found==row.dice.Length && boxes.Count==0 && issue=="") exact++;
                }
            }
            if(elapsed.Count==0) throw new InvalidDataException("No scenes in "+folder);
            elapsed.Sort();
            Console.WriteLine($"{folder} detection only, IoU >= 0.5. {matched}/{overlaps.Count} matched, "+
                              $"{overlaps.Count-matched} missed, {extra} extra, {exact}/{rolls} complete, "+
                              $"{emptyErrors}/{empty} empty errors, mean overlap {overlaps.DefaultIfEmpty().Average():F3}, "+
                              $"detect p50/p95 {elapsed[elapsed.Count/2]:F1}/{elapsed[(int)(elapsed.Count*.95)]:F1} ms");
        }
    }
}
