using System;
using System.Diagnostics;
using System.Drawing;
using System.Linq;
using System.Collections.Generic;

namespace Dice {
    static partial class Check {
        // Benchmark both samplers on identical BGRA bytes, including overscan
        // outside the frame. Camera capture and decode are not timed here.
        static Frame ReferenceSample(Frame frame,Rectangle region,int w,int h) {
            var bytes=new byte[w*h*4];
            int n=Math.Max(1,Math.Min(5,region.Width/w)),m=Math.Max(1,Math.Min(5,region.Height/h));
            for(int y=0;y<h;y++) for(int x=0;x<w;x++) {
                int b=0,g=0,r=0;
                for(int j=0;j<m;j++) {
                    int yy=Math.Max(0,Math.Min(frame.H-1,region.Y+(int)((y+(j+.5)/m)*region.Height/h)));
                    for(int i=0;i<n;i++) {
                        int xx=Math.Max(0,Math.Min(frame.W-1,region.X+(int)((x+(i+.5)/n)*region.Width/w)));
                        int k=(yy*frame.W+xx)*4;
                        b+=frame.Data[k];g+=frame.Data[k+1];r+=frame.Data[k+2];
                    }
                }
                int p=4*(y*w+x);
                bytes[p]=(byte)(b/(n*m));bytes[p+1]=(byte)(g/(n*m));bytes[p+2]=(byte)(r/(n*m));bytes[p+3]=255;
            }
            return new Frame(w,h,bytes);
        }
        static void SampleParity() {
            var frame=Frame.Load("out/DiceReader/sample/mixed.png");
            var rng=new Random(193);
            bool same=true;
            for(int i=0;i<64;i++) {
                var box=new Rectangle(rng.Next(-100,951),rng.Next(-48,531),rng.Next(1,670),rng.Next(1,534));
                int w=rng.Next(1,280),h=rng.Next(1,223);
                same&=ReferenceSample(frame,box,w,h).Data.SequenceEqual(frame.Sample(box,w,h).Data);
            }
            Expect(same,"frame sampling parity across crops, edges and scaling");
        }
        static Frame Upscale(Frame f,int width) {
            // Pad the source horizontally, then uniformly scale to a 16:9 stream.
            int h=f.H,w=16*h/9;
            return f.Sample(new Rectangle((f.W-w)/2,0,w,h),width,width*9/16);
        }
        static void Benchmark() {
            const string folder="out/DiceReader";
            var sample=Frame.Load(folder+"/sample/mixed.png");
            var empty=Frame.Load(folder+"/sample/mixed-empty.png");
            using(var model=new PolyReader(folder)) {
                foreach(int width in new[]{1280,1920,3840}) {
                    var f=Upscale(sample,width);
                    var b=Upscale(empty,width);
                    var before=new List<double>();
                    var after=new List<double>();
                    var read=new List<double>();
                    int correct=0,bad=0;
                    for(int i=0;i<14;i++) {
                        var watch=Stopwatch.StartNew();
                        var one=ReferenceSample(f,f.Full,774,435);
                        double old=watch.Elapsed.TotalMilliseconds;
                        watch.Restart();
                        var two=f.Sample(f.Full,774,435);
                        double now=watch.Elapsed.TotalMilliseconds;
                        if(!one.Data.SequenceEqual(two.Data))throw new Exception("Display sampler drift");
                        watch.Restart();
                        var prediction=Tray.Analyze(f,b,6,model.Predict);
                        double ms=watch.Elapsed.TotalMilliseconds;
                        if(i<2)continue;
                        before.Add(old);after.Add(now);read.Add(ms);
                        if(prediction.Total==40)correct++;
                        else if(prediction.Total.HasValue)bad++;
                    }
                    before.Sort();after.Sort();read.Sort();
                    Console.WriteLine($"{width}x{f.H} preview p50 {before[6]:F2} -> {after[6]:F2} ms, tray p50 {read[6]:F2} max {read.Last():F2} ms, expected total {correct}/12, wrong {bad}");
                }
            }
        }
    }
}
