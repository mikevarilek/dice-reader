using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;

namespace Dice {
    sealed partial class PolyReader {
        // A noisy boundary changes how much of a keycap's rim is visible.
        // Ask the existing object guard for two neighboring crop scales.
        internal Read PredictLocated(Frame image,Rectangle box) {
            var read=PredictCapture(image,box);
            if(read.Accepted && read.Sides==6 &&
                    read.Evidence?.BackgroundScore>=.1 && GuardRisk(image,box)>=.20) {
                read.Accepted=false;
                read.Reason="Possible non-die";
            }
            return read;
        }

        double GuardRisk(Frame image,Rectangle box) {
            var probs=new double[7];
            for(int i=0;i<Angles;i++)
                Patch(image,box.X+box.Width*.5,box.Y+box.Height*.5,
                    Math.Max(box.Width,box.Height)*(i%2==0?1.08:1.36),i*2*Math.PI/Angles,true,i);
            Vote(guard.Run(body),Angles,7,10,out _,totals:probs);
            return probs[0]/Angles;
        }
    }

    // One valid-convolution pass over three views. Adjacent images have a
    // 64-pixel gutter so no scored receptive field can see another view.
    sealed class DieLocator : IDisposable {
        const int Width=640,Height=384,Stride=8,Radius=32;
        const int Cols=(Width-64)/Stride+1,Rows=(Height-64)/Stride+1;
        readonly Network net;
        // The Capture build embeds the digest of the required detector.
        static readonly string ExpectedHash="";
        internal static DieLocator Bundled(string root) {
            string file=Path.Combine(root,"locator.onnx");
            if(!File.Exists(file) || ReaderForm.HashFile(file)!=ExpectedHash)
                throw new InvalidDataException("Package incomplete or locator.onnx changed");
            return new DieLocator(file);
        }
        internal DieLocator(string path) {
            net=new Network(path,1,3,Height,"images","outputs",Width);
        }
        public void Dispose() => net.Dispose();

        static Rectangle Fit(Frame f,Rectangle area) {
            double scale=Math.Min((double)area.Width/f.W,(double)area.Height/f.H);
            int w=Math.Max(1,(int)Math.Round(f.W*scale)),h=Math.Max(1,(int)Math.Round(f.H*scale));
            return new Rectangle(area.X+(area.Width-w)/2,area.Y+(area.Height-h)/2,w,h);
        }

        internal static Rectangle[] Views(Frame image) => new[]{
            Fit(image,new Rectangle(32,32,344,320)),
            Fit(image,new Rectangle(440,32,168,144)),
            Fit(image,new Rectangle(440,240,104,112))
        };

        internal static float[] Pixels(Frame image,Rectangle[] views) {
            const int plane=Width*Height;
            var input=new float[3*plane];
            for(int i=0;i<input.Length;i++)input[i]=-1;
            foreach(var v in views) {
                var f=image.Sample(image.Full,v.Width,v.Height);
                for(int y=0;y<f.H;y++)
                    for(int x=0;x<f.W;x++) {
                        int i=(y+v.Y)*Width+x+v.X,j=(y*f.W+x)*4;
                        for(int k=0;k<3;k++)input[i+k*plane]=f.Data[j+2-k]/128f-1;
                    }
            }
            return input;
        }

        internal float[] Run(float[] input) => net.Run(input);
        internal sealed class Proposal {
            public Rectangle Box;
            public double Logit,Die,Obstruction;
            public int Votes;
        }

        static double Overlap(Rectangle a,Rectangle b) {
            var i=Rectangle.Intersect(a,b);
            double area=(double)i.Width*i.Height;
            return area/((double)a.Width*a.Height+(double)b.Width*b.Height-area);
        }

        internal static List<Proposal> Decode(Frame image,Rectangle[] views,float[] y) {
            int plane=Cols*Rows;
            if(y.Length!=6*plane && y.Length!=7*plane)throw new InvalidDataException("Unexpected locator output size");
            var raw=new List<Proposal>();
            foreach(var view in views) {
                double sx=(double)image.W/view.Width,sy=(double)image.H/view.Height;
                for(int i=0;i<plane;i++) {
                    if(y[i]<-1.5)continue;
                    int x=Radius+Stride*(i%Cols),v=Radius+Stride*(i/Cols);
                    if(!view.Contains(x,v))continue;
                    double cx=(x+Stride*y[plane+i]-view.X)*sx;
                    double cy=(v+Stride*y[2*plane+i]-view.Y)*sy;
                    double w=32*Math.Exp(y[3*plane+i]/2)*sx,h=32*Math.Exp(y[4*plane+i]/2)*sy;
                    if(!(w>=sx*12 && h>=sy*12 && w<=sx*72 && h<=sy*72))continue;
                    raw.Add(new Proposal{Box=new Rectangle((int)Math.Round(cx-w/2),(int)Math.Round(cy-h/2),
                        (int)Math.Round(w),(int)Math.Round(h)),Logit=y[i],Die=y[5*plane+i],
                        Obstruction=y.Length==7*plane?y[6*plane+i]:-20});
                }
            }
            var proposals=new List<Proposal>();
            foreach(var best in raw.OrderByDescending(p=>p.Logit)) {
                if(best.Logit<0 || proposals.Any(p=>Duplicate(p.Box,best.Box)))continue;
                var group=raw.Where(p=>Overlap(p.Box,best.Box)>.55).ToArray();
                int Average(Func<Rectangle,int> value) => (int)Math.Round(group.Average(p=>(double)value(p.Box)));
                proposals.Add(new Proposal{Box=new Rectangle(Average(b=>b.X),Average(b=>b.Y),
                    Average(b=>b.Width),Average(b=>b.Height)),Logit=best.Logit,
                    Die=group.Average(p=>p.Die),Obstruction=group.Average(p=>p.Obstruction),Votes=group.Length});
                if(proposals.Count>=64)break;
            }
            return proposals;
        }

        static bool Duplicate(Rectangle a,Rectangle b) {
            var i=Rectangle.Intersect(a,b);
            return Overlap(a,b)>.30 || (double)i.Width*i.Height >
                .65*Math.Min((double)a.Width*a.Height,(double)b.Width*b.Height);
        }

        internal static bool Aligned(Frame image,Frame reference) {
            if(reference==null || reference.Full!=image.Full)return false;
            var a=image.Sample(image.Full,80,48).Data;
            var b=reference.Sample(reference.Full,80,48).Data;
            int similar=0;
            for(int i=0;i<a.Length;i+=4)
                if(Math.Abs(a[i]-b[i])+Math.Abs(a[i+1]-b[i+1])+Math.Abs(a[i+2]-b[i+2])<=24)
                    similar++;
            return similar>=80*48*.60;
        }

        // A die spanning 100 pixels at 4K is only nine pixels wide in
        // the coarsest full view. Reuse the same graph on overlapping
        // quadrants for a 960 x 544 detail pass. Keep 32 px of context
        // beyond the internal seams and map every result to sensor pixels.
        internal List<Proposal> Detail(Frame image) {
            var view=Fit(image,new Rectangle(0,0,960,544));
            var thumb=image.Sample(image.Full,view.Width,view.Height);
            var found=new List<Proposal>();
            for(int j=0;j<2;j++)for(int i=0;i<2;i++) {
                int x0=Math.Max(0,i*thumb.W/2-32),y0=Math.Max(0,j*thumb.H/2-32);
                int x1=Math.Min(thumb.W,(i+1)*thumb.W/2+32),y1=Math.Min(thumb.H,(j+1)*thumb.H/2+32);
                var tile=thumb.Sample(new Rectangle(x0,y0,x1-x0,y1-y0),x1-x0,y1-y0);
                var regions=new[]{new Rectangle(Radius,Radius,tile.W,tile.H)};
                foreach(var p in Decode(tile,regions,Run(Pixels(tile,regions)))) {
                    var b=p.Box;
                    int x=x0+b.X+b.Width/2, y=y0+b.Y+b.Height/2;
                    if(x<i*thumb.W/2 || x>=(i+1)*thumb.W/2 || y<j*thumb.H/2 || y>=(j+1)*thumb.H/2)continue;
                    if(Math.Max(b.Width,b.Height)>57)continue;
                    p.Box=new Rectangle((x0+b.X)*image.W/thumb.W,(y0+b.Y)*image.H/thumb.H,
                        b.Width*image.W/thumb.W,b.Height*image.H/thumb.H);
                    found.Add(p);
                }
            }
            return found;
        }

        internal List<Proposal> Last { get; private set; }

        // A connected contour may include a second, touching die. Withhold
        // the total when a substantial neighboring region remains unexplained.
        static bool Unresolved(Rectangle edge,List<Rectangle> boxes) {
            if(boxes.Count==0 || boxes.Any(b=>Overlap(b,edge)>=.35))return false;
            double area=(double)edge.Width*edge.Height;
            if(boxes.Sum(b=>{var i=Rectangle.Intersect(b,edge);return (double)i.Width*i.Height;})>.6*area)
                return false;
            return boxes.Any(b=>{
                var near=b;
                near.Inflate(b.Width/2,b.Height/2);
                return near.IntersectsWith(edge) && area>.46*b.Width*b.Height &&
                    edge.Width<2.5*b.Width && edge.Height<2.5*b.Height;
            });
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

        internal static Rectangle[] Contours(Frame image, Frame reference, out string issue) {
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

        // Tray.Detect also reports this for shadows or print touching the image boundary.
        internal const string ContourAtEdge="Move dice away from the edge";
        internal const string Clipped="Check the tray edge";
        internal const string CloseDice="Check dice near each other";

        static bool AtEdge(Rectangle box,Size size) =>
            box.Left<=1 || box.Top<=1 || box.Right>=size.Width-1 || box.Bottom>=size.Height-1;

        internal static string CheckLayout(Size size,List<Rectangle> boxes,List<Proposal> proposals,
                Rectangle[] contours,Rectangle[] border,bool aligned,string warning,string issue) {
            // A partially visible die can score too low to enter the final set of boxes.
            // Keep the warning when a model proposal and contour agree on that location.
            if(boxes.Any(b=>AtEdge(b,size)) || border.Any(edge=>proposals.Any(p=>
                    p.Votes>=2 && p.Die>=-3 && AtEdge(p.Box,size) && Overlap(p.Box,edge)>=.35)))
                return Clipped;
            if(issue!="")return issue;
            if(!aligned && (warning=="" || warning==ContourAtEdge) && contours.Any(e=>Unresolved(e,boxes)))
                return CloseDice;
            // Don't promote an unexplained border shape to an automatic empty reference.
            if(boxes.Count==0 && warning==ContourAtEdge)return AutomaticReader.NoDice;
            return "";
        }

        internal object LastScan {get;private set;}
        internal Rectangle[] BorderContours {get;private set;}
        internal bool Measure;
        internal Rectangle[] Locate(Frame image,Frame reference,out string issue) {
            bool tiled=false;
            var views=Views(image);
            Last=Decode(image,views,Run(Pixels(image,views)));
            // The network proposes the dice. Where their boundaries also
            // have a clear contour, retain the finer full-tray localization.
            // No contour (including one hidden by a contaminated reference)
            // may veto a learned detection.
            bool aligned=Aligned(image,reference);
            var edges=Contours(image,aligned?reference:null,out string warning);
            if(image.W>=1600 && edges.Any(b=>Math.Max(b.Width,b.Height)<image.W*.067 &&
                    !Last.Any(p=>p.Logit>=4 && Overlap(p.Box,b)>=.5))) {
                tiled=true;
                foreach(var p in Detail(image).OrderByDescending(p=>p.Logit))
                    if(edges.Any(b=>Overlap(b,p.Box)>=.5))Last.Insert(0,p);
            }
            issue="";
            var boxes=new List<Rectangle>();
            foreach(var p in Last) {
                var edge=edges.OrderByDescending(b=>Overlap(p.Box,b)).FirstOrDefault();
                double agreement=Overlap(edge,p.Box);
                // Ink on an almost black die can make its learned box
                // noticeably smaller than the connected contour.
                bool supported=agreement>=.50;
                if(p.Votes<2 || p.Die < -3)continue;
                if(!supported && (p.Logit<5.5 || p.Votes<6))continue;
                if(p.Obstruction>=0)issue="Separate dice and clear obstructions";
                Rectangle box=Rectangle.Intersect(p.Box,image.Full);
                if(supported && warning=="" && (aligned || agreement>=.65 || edge.Width>=box.Width))box=edge;
                if(boxes.Any(b=>Duplicate(b,box)))continue;
                if(box.Width<1 || box.Height<1)continue;
                boxes.Add(box);
            }
            // A matching empty exposure can recover camouflaged dice when
            // all learned proposals for a region were weak. Do not promote
            // an object the locator has positively rejected as a lookalike.
            int beforeReference=boxes.Count;
            if(aligned) {
                foreach(var edge in edges) {
                    if(boxes.Any(b=>Duplicate(b,edge)))continue;
                    if(Last.Any(p=>p.Die < -3 && Overlap(edge,p.Box)>=.5)) {
                        if(boxes.Count>0)issue="Check dice";
                        continue;
                    }
                    if(warning!="" && (edge.Width>image.W*.45 || edge.Height>image.H*.6))continue;
                    boxes.Add(edge);
                }
            }
            BorderContours=edges.Where(b=>b.Width<image.W*.45 && b.Height<image.H*.5 &&
                (b.Left<3 || b.Top<3 || b.Right>image.W-3 || b.Bottom>image.H-3)).ToArray();
            issue=CheckLayout(image.Full.Size,boxes,Last,edges,BorderContours,aligned,warning,issue);
            if(Measure)LastScan=new {reference=reference!=null,aligned,tiled,contours=edges.Length,
                contour_warning=warning,border=BorderContours.Select(ReaderLog.Box).ToArray(),layout=issue,
                proposals=Last.Count,from_reference=boxes.Count-beforeReference,
                candidates=Last.Take(16).Select(p=>new {box=ReaderLog.Box(p.Box),votes=p.Votes,
                    logit=Math.Round(p.Logit,3),die=Math.Round(p.Die,3),obstruction=Math.Round(p.Obstruction,3)}).ToArray()};
            if(boxes.Count>12) {
                issue="Check the tray area";
                return Array.Empty<Rectangle>();
            }
            return boxes.OrderBy(b=>b.Left).ToArray();
        }
    }
}
