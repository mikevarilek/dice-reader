using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Imaging;
using System.Linq;
using System.Runtime.InteropServices;

namespace Dice {
    // A single pixel representation for camera, replay and evaluation.
    sealed class Frame {
        public readonly int W,H;
        public readonly byte[] Data;
        public Frame(int width,int height,byte[] bytes) {
            if(width<1 || height<1 || bytes.Length!=checked(width*height*4))
                throw new ArgumentException("Invalid BGRA image");
            W=width; H=height; Data=bytes;
        }

        public static Frame Load(string path) {
            using(var b=new Bitmap(path)) return FromBitmap(b);
        }

        public static Frame FromBitmap(Bitmap b) {
            var data=new byte[b.Width*b.Height*4];
            var map=b.LockBits(new Rectangle(0,0,b.Width,b.Height),ImageLockMode.ReadOnly,PixelFormat.Format32bppArgb);
            try {
                for(int y=0;y<b.Height;y++)
                    Marshal.Copy(map.Scan0+y*map.Stride,data,y*b.Width*4,b.Width*4);
            } finally { b.UnlockBits(map); }
            return new Frame(b.Width,b.Height,data);
        }

        public Bitmap Bitmap() {
            var b=new Bitmap(W,H,PixelFormat.Format32bppRgb);
            var m=b.LockBits(new Rectangle(0,0,W,H),ImageLockMode.WriteOnly,b.PixelFormat);
            Marshal.Copy(Data,0,m.Scan0,Data.Length);
            b.UnlockBits(m);
            return b;
        }

        static int[] SampleOffsets(int origin,int span,int length,int subpixels,int pixels,int stride) {
            var offsets=new int[length*subpixels];
            for(int i=0;i<length;i++) for(int j=0;j<subpixels;j++) {
                int p=origin+(int)((i+(j+.5)/subpixels)*span/length);
                offsets[i*subpixels+j]=Math.Max(0,Math.Min(pixels-1,p))*stride;
            }
            return offsets;
        }

        public Frame Sample(Rectangle box,int w,int h) {
            var a=new byte[w*h*4];
            int stepX=Math.Max(1,Math.Min(5,box.Width/w)), stepY=Math.Max(1,Math.Min(5,box.Height/h));
            // Each axis is independent. Resolve and clamp a position once
            // instead of doing floating-point divides per 4K source sample.
            var cols=SampleOffsets(box.X,box.Width,w,stepX,W,4);
            var rows=SampleOffsets(box.Y,box.Height,h,stepY,H,4*W);
            for(int y=0;y<h;y++) for(int x=0;x<w;x++) {
                int blue=0,green=0,red=0;
                for(int j=0;j<stepY;j++) {
                    int row=rows[y*stepY+j];
                    for(int i=0;i<stepX;i++) {
                        int p=row+cols[x*stepX+i];
                        blue+=Data[p];green+=Data[p+1];red+=Data[p+2];
                    }
                }
                int t=(y*w+x)*4, n=stepX*stepY;
                a[t]=(byte)(blue/n); a[t+1]=(byte)(green/n); a[t+2]=(byte)(red/n); a[t+3]=255;
            }
            return new Frame(w,h,a);
        }

        public Rectangle Full => new Rectangle(0,0,W,H);
        public static Rectangle Square(Rectangle b,double multiplier) {
            int side=(int)Math.Round(Math.Max(b.Width,b.Height)*multiplier);
            return new Rectangle(b.X+(b.Width-side)/2,b.Y+(b.Height-side)/2,side,side);
        }
    }

    sealed class Read {
        public Rectangle Box;
        public Point Center;
        public int Sides, Guess;
        public bool Accepted;
        public double Score;
        public PolyEvidence Evidence;
        public string Reason;
        public string Text => Accepted ? "d"+Sides+"   "+Guess : "?";
    }

    sealed class Numerals {
        const int N=128;
        readonly Network net;
        public Numerals(Network network) { net=network; }

        // Look for an island of edges within a quieter surround. Search several
        // scales so the die need not fill exactly half the training crop.
        struct Spot { public int X,Y,R; public double Rank; }

        static List<Spot> Locate(Frame a,bool localized) {
            int[,] integral=new int[N+1,N+1];
            for(int y=0;y<N;y++) {
                int row=0;
                for(int x=0;x<N;x++) {
                    int p=(y*N+x)*4, strength=0;
                    if(x>=2 && x<N-2 && y>=2 && y<N-2)
                        for(int c=p;c<p+3;c++)
                            strength+=Math.Abs(a.Data[c-8]-a.Data[c+8])+Math.Abs(a.Data[c-8*N]-a.Data[c+8*N]);
                    row+=strength;
                    integral[y+1,x+1]=integral[y,x+1]+row;
                }
            }
            int Area(int x,int y,int r) {
                int x1=x-r,y1=y-r,x2=x+r,y2=y+r;
                return integral[y2,x2]+integral[y1,x1]-integral[y1,x2]-integral[y2,x1];
            }
            var all=new List<Spot>();
            foreach(int r in new[]{10,13,16}) {
                int edge=Math.Max(localized?42:0,r+7);
                for(int y=edge;y<=N-edge;y+=2) for(int x=edge;x<=N-edge;x+=2) {
                    double inside=Area(x,y,r)/(4.0*r*r);
                    double ring=(Area(x,y,r+7)-Area(x,y,r+2))/(4.0*(10*r+45));
                    double dist=(x-64)*(x-64)+(y-64)*(y-64);
                    double rank=inside/(32+ring)/(1+dist/(localized?320:3800));
                    if(inside>20) all.Add(new Spot{X=x,Y=y,R=r,Rank=rank});
                }
            }
            var chosen=new List<Spot>();
            foreach(var s in all.OrderByDescending(z=>z.Rank)) {
                if(chosen.Any(p=>(p.X-s.X)*(p.X-s.X)+(p.Y-s.Y)*(p.Y-s.Y)<25)) continue;
                chosen.Add(s);
                if(chosen.Count==32) break;
            }
            return chosen;
        }

        static void Patch(Frame a,Spot spot,int turn,float[] buffer,int offset) {
            // Match training normalization, using the channel with strongest ink contrast.
            double theta=turn*Math.PI/4;
            double scale=(spot.R*2+2)*((turn%2==0)?1.44:1.74)/24;
            double c=Math.Cos(theta)*scale,s=Math.Sin(theta)*scale;
            int[] sum=new int[3],sq=new int[3],index=new int[576];
            for(int t=0;t<576;t++) {
                double x=t%24-11.5,y=t/24-11.5;
                int xx=Math.Max(0,Math.Min(N-1,(int)(spot.X+c*x-s*y)));
                int yy=Math.Max(0,Math.Min(N-1,(int)(spot.Y+s*x+c*y)));
                int p=index[t]=4*(yy*N+xx);
                for(int ch=0;ch<3;ch++) {
                    int v=a.Data[p+ch];sum[ch]+=v;sq[ch]+=v*v;
                }
            }
            int best=0; double sd=0;
            for(int i=0;i<3;i++) {
                double var=sq[i]/576.0-Math.Pow(sum[i]/576.0,2);
                if(var>sd) { best=i; sd=var; }
            }
            sd=Math.Max(6,Math.Sqrt(sd));
            for(int i=0;i<576;i++)
                buffer[offset+i]=(float)Math.Max(-3,Math.Min(3,(a.Data[index[i]+best]-sum[best]/576.0)/sd));
        }

        public Read Predict(Frame f,Rectangle? box=null,PointF? supplied=null) {
            var region=box.HasValue?Frame.Square(box.Value,2):f.Full;
            var result=Classify(f,box,supplied,region,out bool conflict);
            if(box.HasValue && !supplied.HasValue && result.Accepted) {
                // Vary the search width by roughly one normalized pixel each
                // way. A competing mark in a single crop may be resampling
                // noise. Count only uncontested reads of the same mark.
                int step=Math.Max(1,(int)Math.Round(region.Width/(2.0*N)));
                int Support(int delta) {
                    var view=region;
                    view.Inflate(delta,delta);
                    var other=Classify(f,box,null,view,out bool disputed);
                    if(disputed || !other.Accepted)return 0;
                    if(other.Guess!=result.Guess)return -2; // veto an accepted contradiction
                    return Math.Abs(result.Center.X-other.Center.X)<=region.Width/16 &&
                        Math.Abs(result.Center.Y-other.Center.Y)<=region.Width/16 ? 1:0;
                }
                // A disputed base view needs two confirmations. A clear one
                // needs one. Widen only if both neighbors abstain.
                int votes=Support(-step)+Support(step);
                if(!conflict && votes==0)
                    votes=Support(-2*step)+Support(2*step);
                conflict=votes<(conflict?2:1);
            }
            if(conflict) {
                result.Accepted=false;
                result.Reason="Conflicting numbers. Reposition the die";
            }
            return result;
        }

        Read Classify(Frame f,Rectangle? box,PointF? supplied,Rectangle region,out bool conflict) {
            conflict=false;
            var im=f.Sample(region,N,N);
            var result=new Read{Box=box??f.Full,Sides=6,Reason="No clear numeral"};
            var spots=supplied.HasValue ?
                new List<Spot>{new Spot{X=(int)Math.Round(supplied.Value.X*N),Y=(int)Math.Round(supplied.Value.Y*N),R=13,Rank=1}} :
                Locate(im,box.HasValue);
            if(spots.Count==0) return result;
            // Rerank candidate centers with a coarse classification pass before
            // averaging the full set of rotations. The gradient peak alone often
            // lands on the side of the die or on a streak in the resin.
            var input=new float[64*576];
            if(spots.Count>1) {
                for(int i=0;i<spots.Count;i++) {
                    var s=spots[i];
                    s.R=(s.R+13)/2;
                    spots[i]=s;
                    Patch(im,s,0,input,i*1152);
                    Patch(im,s,3,input,i*1152+576);
                }
                var preliminary=net.Run(input);
                double Score(int i) {
                    double best=-100;
                    for(int j=1;j<=6;j++) {
                        int k=i*14;
                        double odds=0;
                        for(int offset=k;offset<=k+7;offset+=7) {
                            double sum=0;
                            for(int h=0;h<=6;h++) if(h!=j)
                                sum+=Math.Exp(preliminary[offset+h]-preliminary[offset+j]);
                            odds+=1/(1+sum);
                        }
                        best=Math.Max(best,odds);
                    }
                    return best*Math.Pow(spots[i].Rank,.18);
                }
                spots=Enumerable.Range(0,spots.Count).OrderByDescending(Score).Take(8)
                    .Select(i=>spots[i]).OrderByDescending(p=>p.Rank).ToList();
            }
            for(int i=0;i<spots.Count;i++)
                for(int k=0;k<8;k++) Patch(im,spots[i],k,input,(i*8+k)*576);
            var logits=net.Run(input);
            double best=0;
            double[] support=new double[7];
            for(int i=0;i<spots.Count;i++) {
                double[] votes=new double[7];
                for(int k=0;k<8;k++) {
                    int start=(i*8+k)*7;
                    double peak=logits[start],total=0;
                    for(int j=1;j<7;j++) peak=Math.Max(peak,logits[start+j]);
                    for(int j=0;j<7;j++) total+=Math.Exp(logits[start+j]-peak);
                    for(int j=0;j<7;j++) votes[j]+=Math.Exp(logits[start+j]-peak)/total/8;
                }
                int face=1;
                for(int j=2;j<=6;j++) if(votes[j]>votes[face]) face=j;
                var p=spots[i];
                double rank=votes[face]*Math.Pow(p.Rank/spots[0].Rank,box.HasValue?.24:.13);
                support[face]=Math.Max(support[face],rank);
                if(rank<=best) continue;
                best=rank;
                result.Center=new Point(region.X+p.X*region.Width/N,region.Y+p.Y*region.Height/N);
                result.Guess=face;
                result.Score=votes[face];
                result.Accepted=votes[face]>=.89 && rank>=.76 && p.Rank>=.6 && Math.Min(f.W,f.H)>=80 &&
                    (!box.HasValue || Math.Min(box.Value.Height,box.Value.Width)>=46);
                result.Reason=result.Accepted?"":"Move closer or reduce glare";
            }
            conflict=support.Where((v,j)=>j!=result.Guess).Max()>best-.14;
            return result;
        }
    }
}
