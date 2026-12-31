using System;
using System.Collections.Generic;
using System.Drawing;
using System.Linq;

namespace Dice {
    static partial class Tray {
        // On a dark, nearly neutral mat, modest changes in exposure can make
        // subtraction light up most of the tray. Look for high contrast bodies
        // and ink directly. Keep the general detector for other surfaces.
        internal static List<Rectangle> OnDarkMat(Frame image, Frame reference, out string issue) {
            issue="";
            const int limit=480;
            int w=Math.Min(limit,image.W),h=Math.Max(1,(int)((long)image.H*w/image.W));
            if(w<160 || h<100 || h>960)return null;
            var preview=image.Sample(image.Full,w,h);
            var a=preview.Data;
            var light=new int[256];
            var color=new int[256];
            int samples=0;
            for(int i=0;i<a.Length;i+=4*17) {
                light[(a[i]+a[i+1]+a[i+2])/3]++;
                color[ChannelRange(a[i],a[i+1],a[i+2])]++;
                samples++;
            }
            int tone=Median(light,samples);
            int cast=Median(color,samples);
            if(tone>95 || cast>30)return null;
            // A registered, well-exposed reference can reveal dice whose
            // paint and body are both close to the surface color.
            if(reference!=null) {
                var prior=reference.Sample(reference.Full,w,h).Data;
                var change=new int[256];
                for(int i=0;i<a.Length;i+=4*17)
                    change[(Math.Abs(a[i]-prior[i])+Math.Abs(a[i+1]-prior[i+1])+
                            Math.Abs(a[i+2]-prior[i+2]))/3]++;
                if(Median(change,samples)<=7)return null;
            }
            // A flat mat can support dim gray dice. On a textured mat,
            // keep a wider margin for shading, weave and camera noise.
            int low=0,covered=0;
            while(low<tone && (covered+=light[low])<samples/10)low++;
            int dim=tone+(tone-low<=3 ? 36 : 72);
            // Near black, small colored camera noise and compression blocks
            // can bridge otherwise separate objects. Require visible paint.
            int chroma=Math.Max(16,cast*2+4);
            var mask=new bool[w*h];
            int hits=0;
            for(int p=0;p<mask.Length;p++) {
                int i=4*p;
                int peak=Math.Max(a[i],Math.Max(a[i+1],a[i+2]));
                int hue=ChannelRange(a[i],a[i+1],a[i+2]);
                if(peak>dim || (low<16 ? peak>tone+30 && hue>34 : hue>chroma)) {
                    mask[p]=true;
                    hits++;
                }
            }
            if(hits>mask.Length/3)return null;
            var groups=new List<Rectangle>();
            int min=Math.Max(5,(int)Math.Ceiling(38.0*w/image.W));
            int[] queue=new int[mask.Length];
            // First separate solid bodies, including two dice that touch.
            // Group remaining strokes over a wider radius to find dark dice
            // whose silhouettes have almost the same shade as the mat.
            var ink=new bool[mask.Length];
            for(int pass=0;pass<2;pass++) {
                int radius=pass==0?2:Math.Max(3,h/30);
                if(pass==1)mask=ink;
                for(int start=0;start<mask.Length;start++) {
                    if(!mask[start])continue;
                    int count=1,left=w,right=0,top=h,bottom=0;
                    mask[start]=false;
                    queue[0]=start;
                    for(int k=0;k<count;k++) {
                        int x=queue[k]%w,y=queue[k]/w;
                        left=Math.Min(left,x);right=Math.Max(right,x);
                        top=Math.Min(top,y);bottom=Math.Max(bottom,y);
                        for(int v=Math.Max(0,y-radius);v<=Math.Min(h-1,y+radius);v++)
                            for(int u=Math.Max(0,x-radius);u<=Math.Min(w-1,x+radius);u++) {
                                int j=v*w+u;
                                if(!mask[j])continue;
                                mask[j]=false;queue[count++]=j;
                            }
                    }
                    if(count<3)continue;
                    var box=Rectangle.FromLTRB(left,top,right+1,bottom+1);
                    int span=Math.Max(box.Width,box.Height);
                    if(pass==0 && (span<min || count<.52*box.Width*box.Height ||
                        span<h/7 && count<.84*box.Width*box.Height)) {
                        for(int k=0;k<count;k++)ink[queue[k]]=true;
                        continue;
                    }
                    if(count<Math.Max(10,min*min/(pass==1?10:3)) || span<min)continue;
                    if(pass==1 && count<.08*box.Width*box.Height && span<h/10)continue;
                    if(left<=1 || top<=1 || right>=w-2 || bottom>=h-2)
                        issue="Move dice away from the edge";
                    if(count>=2*min*min && count<.72*box.Width*box.Height &&
                        (TryPair(queue,count,w,min,out var first,out var second) ||
                         pass==1 && span>h/4 && InkPair(queue,count,w,h,min,out first,out second))) {
                        groups.Add(first);groups.Add(second);
                    } else {
                        if(pass==1 && count<.52*box.Width*box.Height) {
                            // Include the rim beyond the outermost printed ink.
                            int side=(int)Math.Round(span*1.16);
                            box.Inflate((side-box.Width)/2,(side-box.Height)/2);
                            box.Intersect(preview.Full);
                        }
                        groups.Add(box);
                    }
                }
            }
            var result=JoinFragments(groups);
            if(result.Any(b=>Math.Max(b.Width,b.Height)>1.65*Math.Min(b.Width,b.Height)) && issue=="")
                issue="Separate the dice and clear the tray";
            return result.Select(b=>Rectangle.FromLTRB(b.Left*image.W/w,b.Top*image.H/h,
                b.Right*image.W/w,b.Bottom*image.H/h)).ToList();
        }

        // Sparse print on two dark dice can form one diagonal cluster. Test
        // the same two-lobe criterion on a small halo around the ink. Keep
        // single-die boxes untouched when the split is inconclusive.
        static bool InkPair(int[] points,int count,int w,int h,int min,out Rectangle a,out Rectangle b) {
            int radius=Math.Max(2,h/65);
            var seen=new bool[w*h];
            var expanded=new int[w*h];
            int n=0;
            for(int i=0;i<count;i++) {
                int x=points[i]%w,y=points[i]/w;
                for(int v=Math.Max(0,y-radius);v<=Math.Min(h-1,y+radius);v++)
                    for(int u=Math.Max(0,x-radius);u<=Math.Min(w-1,x+radius);u++) {
                        int p=v*w+u;
                        if(seen[p])continue;
                        seen[p]=true;
                        expanded[n++]=p;
                    }
            }
            return TryPair(expanded,n,w,min,out a,out b);
        }
    }
}
