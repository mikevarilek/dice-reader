using System;
using System.Collections.Generic;
using System.Drawing;
using System.Linq;

namespace Dice {
    static partial class Tray {
        // A link may be visited but only supported pixels count toward
        // a measured component. Clear the pending bit when enqueueing.
        const byte PendingPixel=1,BodyPixel=2;

        public static List<Rectangle> Detect(Frame background,Frame current,Size source,out string issue) {
            issue="";
            var boxes=new List<Rectangle>();
            var sparse=Rectangle.Empty;
            int w=current.W,h=current.H;
            if(w!=background.W || h!=background.H) {
                issue="Frame changed. Capture the empty tray again.";
                return boxes;
            }
            var mask=Foreground(background,current);
            Rectangle Scale(Rectangle r) => new Rectangle(r.X*source.Width/w,r.Y*source.Height/h,
                r.Width*source.Width/w,r.Height*source.Height/h);
            int[] queue=new int[w*h];
            int min=Math.Max(12,Math.Min(w,h)/28);
            for(int i=0;i<mask.Length;i++) {
                if(mask[i]!=(PendingPixel|BodyPixel)) continue;
                int left=w,right=0,top=h,bottom=0,tail=1,count=0;
                queue[0]=i;mask[i]=BodyPixel;
                for(int k=0;k<tail;k++) {
                    int index=queue[k],x=index%w,y=index/w;
                    // Faint changes only link fragments. Measure the box and
                    // try splitting it using the supported pixels. Compact
                    // the visited prefix in place as count never exceeds k+1.
                    if((mask[index]&BodyPixel)!=0) {
                        queue[count++]=index;
                        left=Math.Min(left,x); right=Math.Max(right,x);
                        top=Math.Min(top,y); bottom=Math.Max(bottom,y);
                    }
                    for(int j=-w;j<=w;j+=w) for(int t=-1;t<=1;t++) {
                        int next=index+j+t;
                        if((mask[next]&PendingPixel)!=0) {
                            mask[next]&=BodyPixel;
                            queue[tail++]=next;
                        }
                    }
                }
                int bw=right-left+1,bh=bottom-top+1;
                if(count<min*min*.55) continue;
                if(left<=1 || top<=1 || right>=w-2 || bottom>=h-2) issue="Move dice away from the edge";
                if(bw*bh>w*h*.36) issue="Separate the dice and clear the tray";
                if(count>=2*min*min && count<.72*bw*bh && TryPair(queue,count,w,min,out var a1,out var a2)) {
                    // A large number of weak links across a sparse pair can
                    // carry isolated shadow pixels far beyond either body.
                    if(count<.8*tail && count<.5*bw*bh) {
                        a1=TrimScatter(mask,w,a1,min);
                        a2=TrimScatter(mask,w,a2,min);
                    }
                    boxes.Add(Scale(a1));boxes.Add(Scale(a2));
                } else {
                    var box=new Rectangle(left,top,bw,bh);
                    boxes.Add(Scale(box));
                    if(count<.65*bw*bh && bw*bh>sparse.Width*sparse.Height)sparse=box;
                }
            }
            var outer=JoinFragments(boxes);
            if(outer.Any(r=>Math.Max(r.Width,r.Height)>1.65*Math.Min(r.Width,r.Height)))
                issue="Separate the dice and clear the tray";
            // A textured shadow may broaden one die even when the number of
            // boxes is right. Require one dominant component. Preserve other
            // dice, clipping warnings and the output of the pair splitter.
            if(issue=="" && outer.Count==1 && Math.Min(sparse.Width,sparse.Height)>=32 &&
               IoU(outer[0],Scale(sparse))>.90) {
                var trimmed=TrimScatter(mask,w,sparse,min,true);
                if(trimmed!=sparse)outer[0]=Scale(trimmed);
            }
            return outer;
        }

        // Colored shadows can connect otherwise separate dice through
        // scattered points. Bound dense lobes using their solid interior.
        static Rectangle TrimScatter(byte[] mask,int stride,Rectangle box,int min,bool isolated=false) {
            int r=isolated ? Math.Min(min/2,Math.Min(box.Width,box.Height)/16) : min/4;
            int left=box.Right,right=0,top=box.Bottom,bottom=0,n=0,measured=0;
            for(int y=box.Top;y<box.Bottom;y++) for(int x=box.Left;x<box.Right;x++) {
                if(mask[y*stride+x]!=BodyPixel) continue;
                measured++;
                if(x<box.Left+r || x>=box.Right-r || y<box.Top+r || y>=box.Bottom-r) continue;
                bool inside=true;
                for(int dy=-r;dy<=r && inside;dy++) for(int dx=-r;dx<=r;dx++)
                    if(mask[(y+dy)*stride+x+dx]!=BodyPixel) { inside=false; break; }
                if(!inside) continue;
                left=Math.Min(left,x-r); right=Math.Max(right,x+r+1);
                top=Math.Min(top,y-r); bottom=Math.Max(bottom,y+r+1);
                n++;
            }
            // Keep the original unless most measured pixels sit well inside
            // a coherent body and the correction materially changes its area.
            int width=right-left,height=bottom-top,area=width*height;
            if(Math.Min(width,height)<min || 2*n<measured || 2*n<area ||
               area>(isolated?2.0/3:.8)*box.Width*box.Height || Math.Max(width,height)>1.5*Math.Min(width,height))
                return box;
            return Rectangle.FromLTRB(left,top,right,bottom);
        }

        // A slight camera nudge moves the empty tray texture as well as the
        // dice. Compare local gradients in the green channel on a coarse
        // grid. Clip errors from foreground objects and require an unambiguous
        // improvement before moving the reference. Keep the scene untouched.
        static byte[] AlignReference(byte[] a,byte[] b,int w,int h) {
            const int margin=8,step=19,radius=6;
            if(w<160 || h<100) return a;
            int samples=((w-2*margin+step-1)/step)*((h-2*margin+step-1)/step);
            int Error(int dx,int dy) {
                int score=0,d=4*(dy*w+dx);
                for(int y=margin;y<h-margin;y+=step)
                    for(int x=margin;x<w-margin;x+=step) {
                        int p=4*(y*w+x)+1;
                        int center=a[p+d]-b[p];
                        int right=a[p+d+8]-b[p+8];
                        int down=a[p+d+8*w]-b[p+8*w];
                        score+=Math.Min(24,Math.Abs(center-right)+Math.Abs(center-down));
                    }
                return score;
            }
            int original=Error(0,0);
            if(original<6*samples) return a;
            int best=original,sx=0,sy=0;
            const int stride=2*radius+1;
            var errors=new int[stride*stride];
            int Index(int x,int y) => (y+radius)*stride+x+radius;
            for(int dy=-radius;dy<=radius;dy++) for(int dx=-radius;dx<=radius;dx++) {
                int value=(dx==0 && dy==0) ? original : Error(dx,dy);
                errors[Index(dx,dy)]=value;
                if(value<best) { best=value; sx=dx; sy=dy; }
            }
            // Two adjacent offsets often describe the same subpixel shift.
            // Demand a clear lead over genuinely different translations.
            const double maxRatio=.87;
            if(best>=maxRatio*original) return a;
            for(int dy=-radius;dy<=radius;dy++) for(int dx=-radius;dx<=radius;dx++) {
                if(Math.Abs(dx-sx)<=1 && Math.Abs(dy-sy)<=1) continue;
                if(best>=maxRatio*errors[Index(dx,dy)]) return a;
            }
            var aligned=new byte[a.Length];
            int left=Math.Max(0,-sx),rightEdge=Math.Min(w,w-sx);
            for(int y=0;y<h;y++) {
                int row=Math.Max(0,Math.Min(h-1,y+sy))*w;
                int start=y*w;
                Buffer.BlockCopy(a,4*(row+left+sx),aligned,4*(start+left),4*(rightEdge-left));
                for(int x=0;x<left;x++) Buffer.BlockCopy(a,4*row,aligned,4*(start+x),4);
                for(int x=rightEdge;x<w;x++) Buffer.BlockCopy(a,4*(row+w-1),aligned,4*(start+x),4);
            }
            return aligned;
        }

        static int ChannelRange(int b,int g,int r) => Math.Max(b,Math.Max(g,r))-Math.Min(b,Math.Min(g,r));

        static byte[] Foreground(Frame background,Frame current) {
            int w=current.W,h=current.H;
            byte[] b=current.Data, a=AlignReference(background.Data,b,w,h);
            // A median brightness ratio tolerates foreground dice when most of
            // the preview still shows the tray. Add three levels per channel
            // to limit the influence of dark and clipped pixels.
            var hist=new int[257];
            for(int p=0;p<a.Length;p+=4)
                hist[Math.Min(256,100*(b[p]+b[p+1]+b[p+2]+9)/(a[p]+a[p+1]+a[p+2]+9))]++;
            int med=Median(hist,w*h);
            var backgroundTone=new int[256];
            for(int i=0;i<256;i++) backgroundTone[i]=med*i/100;
            // Estimate each channel's change from background to current frame.
            // Compare a gain with a constant offset using clipped absolute error.
            // A sparse grid and the median keep foreground dice from dictating
            // the exposure model. Normalize both views at the new exposure.
            int[] Calibration(int channel) {
                var ratio=new int[257];
                var residual=new int[257];
                int n=0;
                for(int p=channel;p<a.Length;p+=4*31) {
                    ratio[Math.Min(256,100*(backgroundTone[a[p]]+3)/(b[p]+3))]++;
                    residual[Math.Min(256,Math.Max(0,backgroundTone[a[p]]-b[p]+128))]++;
                    n++;
                }
                int gain=Median(ratio,n),shift=Median(residual,n)-128;
                if(Math.Abs(shift)<4) return Enumerable.Range(0,256).ToArray();
                int scaleError=0,shiftError=0;
                for(int p=channel;p<a.Length;p+=4*31) {
                    scaleError+=Math.Min(8,Math.Abs(backgroundTone[a[p]]-gain*b[p]/100));
                    shiftError+=Math.Min(8,Math.Abs(backgroundTone[a[p]]-b[p]-shift));
                }
                var lut=new int[256];
                for(int i=0;i<256;i++) lut[i]=scaleError<=shiftError ? gain*i/100 : i+shift;
                return lut;
            }
            int[] blue=Calibration(0),green=Calibration(1),red=Calibration(2);
            // Sample the chroma residual sparsely. Independent channel noise
            // can otherwise fill the mask when using a low threshold on gray.
            var spread=new int[41];
            int samples=0;
            for(int p=0;p<a.Length;p+=4*31) {
                int db=blue[b[p]]-backgroundTone[a[p]];
                int dg=green[b[p+1]]-backgroundTone[a[p+1]];
                int dr=red[b[p+2]]-backgroundTone[a[p+2]];
                spread[Math.Min(ChannelRange(db,dg,dr),40)]++;
                samples++;
            }
            int noise=Median(spread,samples);
            int floor=Math.Min(40,2*noise);
            // The strong and link bits occupy separate nibbles. The other
            // states are pending decisions until the 9x9 window is complete.
            const byte Strong=1,Changed=2,Faint=4,Rising=8,Link=16;
            var hit=new byte[w*h];
            // Keep the last two rows to compare local changes in brightness
            // against the same differences in the calibrated empty tray.
            // This recovers mottled dice which match the tray's mean color.
            var delta=new short[2*w];
            var level=new short[2*w];
            int edge=Math.Max(36,6*noise);
            var texture=new int[9*w];
            var columns=new int[w];
            for(int y=0;y<h;y++) {
                int total=0,row=(y%2)*w,slot=(y%9)*w;
                for(int x=0;x<w;x++) {
                    int i=y*w+x,p=i*4,j=row+x;
                    int b0=backgroundTone[a[p]],g0=backgroundTone[a[p+1]],r0=backgroundTone[a[p+2]];
                    int db=blue[b[p]]-b0,dg=green[b[p+1]]-g0,dr=red[b[p+2]]-r0;
                    int hi=Math.Max(db,Math.Max(dg,dr)),lo=Math.Min(db,Math.Min(dg,dr));
                    int reference=b0+g0+r0,change=db+dg+dr;
                    // Pack four 9x9 counts in one integer. No count exceeds
                    // 81. Pixels within one level of the reference can still
                    // contribute gradients but never foreground evidence.
                    int flags=0;
                    if(hi>=2 || lo<=-2) {
                        // A cast shadow can darken each channel by the same fraction.
                        // On colored trays, that creates very different channel
                        // differences. Compare with a locally dimmed tray at the
                        // observed pixel brightness. Skip near-black references.
                        int peak=Math.Max(a[p],Math.Max(a[p+1],a[p+2]));
                        int span=peak-Math.Min(a[p],Math.Min(a[p+1],a[p+2]));
                        int chroma=hi-lo,tolerance=Math.Max(9+span/2,peak/7);
                        if(lo<=-8 && change<0 && reference>=12) {
                            // Remove change proportional to the reference RGB.
                            // Delay division until after comparing the channels.
                            int cb=reference*db-change*b0,cg=reference*dg-change*g0;
                            int cr=reference*dr-change*r0;
                            chroma=ChannelRange(cb,cg,cr)/reference;
                            // Account for hue noise on brighter shadows.
                            tolerance=Math.Max(9,peak/7+noise/3);
                        }
                        int dark=Math.Max(56,peak*med/200);
                        tolerance=Math.Max(floor,Math.Min(20,tolerance));
                        if(hi>=21 || chroma>=tolerance || (hi< -32 && lo< -dark)) {
                            hit[i]=Strong;
                            flags=1<<16;
                        } else {
                            // Weak edges and marks can link a dim face. Limit
                            // these links to dark trays so reflected color on a
                            // bright surface cannot bridge an entire shadow.
                            bool faint=reference<3*64 && (lo<=-4 || hi>=5) &&
                                       chroma>=Math.Max(floor,Math.Max(3,peak/12));
                            hit[i]=faint ? Faint : Changed;
                            // A die can be only a little brighter than the tray.
                            // Look for a patch of color on dim surfaces or a
                            // patch of brightening among marks on pale surfaces.
                            if((faint && change>=12 && chroma>=9) ||
                               (reference>=3*128 && hi>=Math.Max(8,floor+4) && change>=0)) {
                                hit[i]|=Rising;
                                flags|=1<<24;
                            }
                        }
                    }
                    // On a bright tray, even a modest change in shadow depth
                    // can exceed the fixed dark-tray texture threshold.
                    int gradient=Math.Max(edge,reference/6);
                    if(x>=2 && Math.Abs(change-delta[j-2])>gradient+Math.Abs(reference-level[j-2])/2) flags|=1;
                    if(y>=2 && Math.Abs(change-delta[j])>gradient+Math.Abs(reference-level[j])/2) flags|=256;
                    delta[j]=(short)change;
                    level[j]=(short)reference;
                    columns[x]+=flags-texture[slot+x];
                    texture[slot+x]=flags;
                    total+=columns[x];
                    if(x>=9) total-=columns[x-9];
                    if(x<8 || y<8) continue;
                    int horizontal=total&255,vertical=(total>>8)&255;
                    int strong=(total>>16)&255,rising=total>>24;
                    int center=i-4*w-4;
                    // A smooth highlight on a pale tray has no nearby strong
                    // marks. A one-pixel blurred edge has too few rising pixels.
                    if((hit[center]&Rising)!=0 && rising>=12 &&
                       ((hit[center]&Faint)!=0 || strong>=3)) hit[center]=Strong;
                    else if(hit[center]>=Changed && horizontal>=23 && vertical>=23 && strong<=40) hit[center]=Strong;
                    else if((hit[center]&Faint)!=0 && strong>=4 && horizontal>=2 && vertical>=2) hit[center]=Link;
                }
            }
            // Remove isolated sensor noise and bridge small breaks in the mask.
            // Each 3x3 support count fits in four bits. Count the stronger
            // pixels separately so links cannot grow a silhouette into glare.
            const int Support=Strong|Link;
            var mask=new byte[w*h];
            // Keep a narrow strip of background between two real edges.
            // Check beyond the 3x3 filter to distinguish an extended seam
            // from a few dark pixels at the tip of a single silhouette.
            bool Between(int p,int step) => (hit[p]&Support)==0 && (hit[p-step]&hit[p+step]&Strong)!=0;
            for(int y=1;y<h-1;y++) {
                // Reuse the last two columns of each 3x3 neighborhood.
                int left=0,center=0;
                for(int x=0,i=y*w;x<w;x++,i++) {
                    int right=(hit[i-w]&Support)+(hit[i]&Support)+(hit[i+w]&Support);
                    if(x>=2) {
                        int neighborhood=left+center+right;
                        int stable=neighborhood&(Link-1);
                        if(stable>=4) {
                            int p=i-1;
                            bool gapX=center==0 &&
                                (y>=2 && Between(p-2*w,1) || y<h-2 && Between(p+2*w,1));
                            bool gapY=((hit[p-1]|hit[p]|hit[p+1])&Support)==0 &&
                                (x>=3 && Between(p-2,w) || x<w-1 && Between(p+2,w));
                            if(!gapX && !gapY) mask[p]=PendingPixel|BodyPixel;
                        }
                        else if(stable+neighborhood/Link>=4) mask[i-1]=PendingPixel;
                    }
                    left=center;center=right;
                }
            }
            return mask;
        }

        // An engraving or dark streak may split one silhouette into separate
        // components. Join strongly overlapping boxes only if their union
        // remains die-shaped. Do not merge adjacent, similarly sized dice.
        static List<Rectangle> JoinFragments(List<Rectangle> boxes) {
            var result=new List<Rectangle>();
            foreach(var box in boxes.OrderByDescending(r=>r.Width*r.Height)) {
                int size=box.Width*box.Height, best=-1, overlap=0;
                for(int j=0;j<result.Count;j++) {
                    var other=result[j];
                    if(other.Contains(box)) {best=j;break;}
                    var shared=Rectangle.Intersect(other,box);
                    int area=shared.Width*shared.Height;
                    if(area<=overlap || area<.33*size || size>.8*other.Width*other.Height) continue;
                    var union=Rectangle.Union(other,box);
                    if(Math.Max(union.Width,union.Height)>1.5*Math.Min(union.Width,union.Height)) continue;
                    best=j;overlap=area;
                }
                if(best<0) result.Add(box);
                else result[best]=Rectangle.Union(result[best],box);
            }
            return result.OrderBy(r=>r.Left).ToList();
        }

        // A thin bridge can connect two touching dice in the binary mask.
        // Look for two dense lobes separated by a deep valley in the projection
        // along the component's principal axis. Ambiguous shapes stay intact.
        static bool TryPair(int[] points,int count,int stride,int min,out Rectangle first,out Rectangle last) {
            first=last=Rectangle.Empty;
            double sx=0,sy=0,xx=0,yy=0,xy=0;
            for(int i=0;i<count;i++) {
                int x=points[i]%stride,y=points[i]/stride;
                sx+=x; sy+=y; xx+=x*x; yy+=y*y; xy+=x*y;
            }
            xx-=sx*sx/count; yy-=sy*sy/count; xy-=sx*sy/count;
            double delta=Math.Sqrt((xx-yy)*(xx-yy)+4*xy*xy);
            if(delta<.4*(xx+yy)) return false;
            double angle=.5*Math.Atan2(2*xy,xx-yy), u=Math.Cos(angle),v=Math.Sin(angle);
            double Position(int p) => u*(p%stride)+v*(p/stride);
            double lo=double.MaxValue,hi=double.MinValue;
            for(int i=0;i<count;i++) {
                double t=Position(points[i]);
                lo=Math.Min(lo,t); hi=Math.Max(hi,t);
            }
            if(hi-lo<2*min) return false;
            var profile=new int[24];
            for(int i=0;i<count;i++) profile[Math.Min(23,(int)(24*(Position(points[i])-lo)/(hi-lo)))]++;
            int cut=12;
            int Depth(int k) => profile[k-1]+profile[k];
            for(int i=9;i<=15;i++) if(Depth(i)<Depth(cut)) cut=i;
            int leftPeak=0,rightPeak=0;
            for(int i=2;i<cut-1;i++) leftPeak=Math.Max(leftPeak,Depth(i));
            for(int i=cut+2;i<23;i++) rightPeak=Math.Max(rightPeak,Depth(i));
            int peak=Math.Min(leftPeak,rightPeak);
            bool shallow=Depth(cut)>.40*peak;
            // A wider contact can still be a pair when both sides are
            // compact. Require clear elongation and a visible indentation.
            if(shallow && (3*Depth(cut)>2*peak || delta<.5*(xx+yy))) return false;
            var boxes=new Rectangle[2];
            int[] sizes=new int[2];
            for(int i=0;i<count;i++) {
                int p=points[i],k=Position(p)<lo+(hi-lo)*cut/24 ? 0 : 1;
                var r=new Rectangle(p%stride,p/stride,1,1);
                boxes[k]=sizes[k]++==0?r:Rectangle.Union(boxes[k],r);
            }
            for(int k=0;k<2;k++) {
                int w=boxes[k].Width,h=boxes[k].Height;
                if(Math.Min(w,h)<min || Math.Max(w,h)>1.45*Math.Min(w,h)
                   || sizes[k]<.4*w*h || sizes[k]<.25*count) return false;
                if(shallow && (Math.Max(w,h)>1.3*Math.Min(w,h)
                   || sizes[k]<.5*w*h || sizes[k]<.3*count)) return false;
            }
            first=boxes[0];last=boxes[1];
            return true;
        }

        static int Median(int[] histogram,int count) {
            int i=0,sum=0;
            while(i<histogram.Length-1 && (sum+=histogram[i])<(count+1)/2) i++;
            return i;
        }
    }
}
