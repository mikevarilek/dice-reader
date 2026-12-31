using System;
using System.Drawing;

namespace Dice {
    // Supplement the wide view and known die boxes. Keep the sampling pitch
    // in sensor pixels so a 48 px die still covers about 8 x 8 samples at 4K.
    sealed class TrayDetail {
        const int Pitch=6;
        readonly Size size;
        readonly int width,height,stride;
        readonly byte[] anchor,current,counts,streak;
        public bool Moved {get;private set;}

        internal TrayDetail(Frame frame) {
            size=frame.Full.Size;
            width=frame.W/Pitch;
            height=frame.H/Pitch;
            stride=(width+3)/4+1;
            anchor=new byte[width*height*3];
            current=new byte[anchor.Length];
            counts=new byte[stride*((height+3)/4+1)];
            streak=new byte[counts.Length];
            Sample(frame,anchor);
        }

        void Sample(Frame frame,byte[] target) {
            var src=frame.Data;
            int row=frame.W*4*3, k=0;
            for(int y=0;y<height;y++) {
                int p=((y*Pitch+1)*frame.W+1)*4;
                for(int x=0;x<width;x++,p+=4*Pitch) {
                    for(int c=p;c<p+3;c++)
                        target[k++]=(byte)((src[c]+src[c+12]+src[c+row]+src[c+row+12])/4);
                }
            }
        }

        static int Difference(byte[] a,int i,byte[] b,int j) =>
            Math.Abs(a[i]-b[j])+Math.Abs(a[i+1]-b[j+1])+Math.Abs(a[i+2]-b[j+2]);

        // Sum adjacent 4 x 4 blocks into overlapping windows. A die straddling
        // four block boundaries should have the same effect as a centered one.
        bool Clusters(bool temporal) {
            bool changed=false;
            Moved=false;
            for(int i=stride+1;i<counts.Length;i++) {
                if(i%stride==0)continue;
                // A 24 px compression block can change all 16 samples in a
                // cell. Require broader support for weak changes. Keep the
                // independent empty-tray veto as sensitive as before.
                if(counts[i]+counts[i-1]+counts[i-stride]+counts[i-stride-1]<(temporal?32:16)) {
                    streak[i]=0;
                    continue;
                }
                changed=true;
                if(!temporal)return true;
                if(streak[i]<3)streak[i]++;
                if(streak[i]>=3)Moved=true;
            }
            return changed;
        }

        // Estimate noise sparsely across the frame. A small moving die cannot
        // raise this threshold. Bound it so large changes still interrupt a read.
        internal static int NoiseFloor(byte[] anchor,byte[] current,int channels,int minimum,
                                       out int blue,out int green,out int red) {
            // Exposure and automatic white balance can drift independently.
            blue=green=red=0;
            int n=0;
            for(int i=0;i<anchor.Length;i+=channels*31) {
                blue+=current[i]-anchor[i];
                green+=current[i+1]-anchor[i+1];
                red+=current[i+2]-anchor[i+2];
                n++;
            }
            int Shift(int sum)=>Math.Max(-24,Math.Min(24,sum/Math.Max(1,n)));
            blue=Shift(blue);green=Shift(green);red=Shift(red);
            var histogram=new int[85];
            for(int i=0;i<anchor.Length;i+=channels*31) {
                int delta=Math.Abs(current[i]-anchor[i]-blue)+Math.Abs(current[i+1]-anchor[i+1]-green)
                          +Math.Abs(current[i+2]-anchor[i+2]-red);
                histogram[Math.Min(delta,84)]++;
            }
            int above=n;
            for(int i=0;i<histogram.Length;i++) {
                above-=histogram[i];
                if(above<=n/20)return Math.Max(minimum,Math.Min(84,i+i/4));
            }
            return minimum;
        }

        internal bool Changed(Frame frame) {
            if(frame.Full.Size!=size) {Moved=true;return true;}
            Sample(frame,current);
            int floor=NoiseFloor(anchor,current,3,48,out int blue,out int green,out int red);
            Array.Clear(counts,0,counts.Length);
            int k=0;
            for(int y=0;y<height;y++) {
                int row=(y/4)*stride;
                for(int x=0;x<width;x++,k+=3) {
                    int delta=Math.Abs(current[k]-anchor[k]-blue)+Math.Abs(current[k+1]-anchor[k+1]-green)
                              +Math.Abs(current[k+2]-anchor[k+2]-red);
                    if(delta>floor)counts[row+x/4]+=(byte)(delta>96?2:1);
                }
            }
            return Clusters(true);
        }

        // Check the candidate itself, independently of the box detector.
        // A local boundary or patch of print argues against learning a plain mat.
        internal bool Plain() {
            Array.Clear(counts,0,counts.Length);
            int k=0;
            for(int y=0;y<height;y++) for(int x=0;x<width;x++,k+=3) {
                if((x>=3 && Difference(anchor,k,anchor,k-9)>42) ||
                   (y>=3 && Difference(anchor,k,anchor,k-9*width)>42))
                    counts[(y/4)*stride+x/4]++;
            }
            return !Clusters(false);
        }
    }
}
