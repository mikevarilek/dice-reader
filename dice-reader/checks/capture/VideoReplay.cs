using System;
using System.Collections.Concurrent;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Threading;
using System.Web.Script.Serialization;

namespace Dice {
    // Time the live CPU path at the recording's timestamps. The input is a
    // stream of sampled, tightly packed limited-range BT.709 NV12 frames.
    static class VideoReplay {
        static byte Clip(int value) => (byte)Math.Max(0,Math.Min(255,value>>8));

        static Frame Decode(int w,int h,byte[] a) {
            byte[] b=new byte[checked(w*h*4)];
            System.Threading.Tasks.Parallel.For(0,h,new System.Threading.Tasks.ParallelOptions {MaxDegreeOfParallelism=4},y=>{
                int c=w*h+(y/2)*w;
                for(int x=0;x<w;x+=2) {
                    int u=a[c++]-128,v=a[c++]-128;
                    for(int k=w*y+x;k<=w*y+x+1;k++) {
                        int l=298*(a[k]-16)+128,p=k*4;
                        b[p]=Clip(l+541*u);
                        b[p+1]=Clip(l-55*u-136*v);
                        b[p+2]=Clip(l+459*v);
                        b[p+3]=255;
                    }
                }
            });
            return new Frame(w,h,b);
        }

        internal static void Run(string[] args) {
            var tray=Rectangle.Empty;
            if(args.Length>=10 && args[args.Length-5]=="--tray") {
                int[] rect=args.Skip(args.Length-4).Select(int.Parse).ToArray();
                tray=new Rectangle(rect[0],rect[1],rect[2],rect[3]);
                args=args.Take(args.Length-5).ToArray();
            }
            if((args.Length!=5 && args.Length!=6) || (args[4]!="auto" && args[4]!="reference"))
                throw new ArgumentException("--video-replay MODELS INPUT OUTPUT auto|reference [LOCATOR]");
            var codec=new JavaScriptSerializer();
            var calls=new ConcurrentQueue<object>();
            var timestamps=new System.Runtime.CompilerServices.ConditionalWeakTable<Frame,Stamp>();
            var clock=new Stopwatch();
            using(var detector=args.Length==6?new DieLocator(args[5]):DieLocator.Bundled(args[1]))
            using(var log=args[0]=="--video-replay-log" ? new ReaderLog(args[3]+".diagnostics",
                Guid.NewGuid().ToString("N"),new {replay=true,reader_sha256=ReaderForm.HashFile(
                    Path.Combine(args[1],"DiceReader.exe")),model_sha256=Directory.GetFiles(args[1],"*.onnx")
                    .ToDictionary(f=>Path.GetFileName(f),f=>ReaderForm.HashFile(
                        args.Length==6 && Path.GetFileName(f)=="locator.onnx"?args[5]:f))}) : null)
            using(var model=new LazyModel(args[1]))
            using(var input=new BinaryReader(File.OpenRead(args[2])))
            using(var output=new StreamWriter(new FileStream(args[3],FileMode.CreateNew,FileAccess.Write))) {
                detector.Measure=log!=null;
                var reader=new AutomaticReader(detector.Locate){Log=log};
                log?.Event("start");
                int first=-1,index=0;
                string prior="";
                try {
                    while(input.BaseStream.Position<input.BaseStream.Length) {
                        int ms=input.ReadInt32(),w=input.ReadInt32(),h=input.ReadInt32();
                        if(w<2 || h<2 || w%2!=0 || h%2!=0 || w>8192 || h>8192)
                            throw new InvalidDataException("Invalid frame dimensions.");
                        int length=checked(w*h*3/2);
                        var raw=input.ReadBytes(length);
                        if(raw.Length!=length)throw new EndOfStreamException();
                        var image=TrayArea.Extract(Decode(w,h,raw),tray);
                        timestamps.Add(image,new Stamp{Time=ms});
                        if(first<0) {
                            first=ms;
                            if(args[4]=="reference")reader.Reset(image);
                            clock.Start();
                        }
                        var delay=ms-first-clock.ElapsedMilliseconds;
                        if(delay>0)Thread.Sleep((int)delay);
                        double begin=clock.Elapsed.TotalMilliseconds;
                        var preview=image.Sample(image.Full,900,506);
                        double show=clock.Elapsed.TotalMilliseconds-begin;
                        Read Predict(Frame frame,Rectangle box) {
                            var net=model.Value;
                            var t=clock.Elapsed.TotalMilliseconds;
                            var read=net.PredictLocated(frame,box);
                            calls.Enqueue(new {at=ms,ms=clock.Elapsed.TotalMilliseconds-t,
                                read.Accepted,read.Sides,read.Guess,read.Score,read.Reason});
                            return read;
                        }
                        reader.Observe(image,ms,Predict,true);
                        double end=clock.Elapsed.TotalMilliseconds;
                        if(prior!=reader.RollId) {index++;prior=reader.RollId;}
                        var result=reader.Decision;
                        var completed=new System.Collections.Generic.List<object>();
                        while(calls.TryDequeue(out object c))completed.Add(c);
                        output.WriteLine(codec.Serialize(new {ms,index,elapsed=end-begin,show,lag=begin+first-ms,
                            presented=first+end,selected=reader.Selected==null?(int?)null:
                                timestamps.GetValue(reader.Selected,_=>throw new InvalidDataException()).Time,
                            calls=completed,reference=reader.Background!=null,reading=reader.Reading,
                            status=result?.Status,total=result?.Total,boxes=result?.Dice.Select(d=>new{
                                box=new[]{d.Box.X,d.Box.Y,d.Box.Width,d.Box.Height},d.Accepted,d.Guess,d.Sides,d.Score,d.Reason})}));
                    }
                    if(first<0)throw new InvalidDataException("No frames.");
                } finally {
                    reader.Stop();
                    log?.Event("closed");
                }
            }
        }

        sealed class Stamp { public int Time; }

        sealed class LazyModel : IDisposable {
            readonly Lazy<PolyReader> net;
            public LazyModel(string folder) { net=new Lazy<PolyReader>(()=>new PolyReader(folder)); }
            public PolyReader Value => net.Value;
            public void Dispose() { if(net.IsValueCreated)net.Value.Dispose(); }
        }
    }
}
