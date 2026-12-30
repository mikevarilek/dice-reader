using System;
using System.IO;
using System.Linq;
using System.Drawing;
using System.Globalization;
using System.Collections.Generic;
using System.Diagnostics;

namespace Dice {
    static partial class Check {
        static int correct, accepted, wrong, count;
        static List<double> times=new List<double>();
        static void Reset() {correct=accepted=wrong=count=0;times.Clear();}
        static void Record(Read r,int face) {
            count++;
            if(r.Guess==face) correct++;
            if(r.Accepted) {accepted++; if(r.Guess!=face) wrong++;}
        }
        static void Summary(string label) {
            times.Sort();
            Console.WriteLine($"{label}: raw {correct}/{count}, accepted {accepted}, wrong accepted {wrong}, unresolved {count-accepted}, p50 {times[times.Count/2]:F1} ms p95 {times[(int)(times.Count*.95)]:F1} ms");
        }
        static Network Open(string path) {
            var net=new Network(path);
            var a=new float[64*576];
            var b=new float[8*7];
            using(var f=new BinaryReader(File.OpenRead(Path.ChangeExtension(path,".check")))) {
                for(int i=0;i<8*576;i++) a[i]=f.ReadSingle();
                for(int i=0;i<b.Length;i++) b[i]=f.ReadSingle();
            }
            var actual=net.Run(a);
            float err=b.Select((x,i)=>Math.Abs(x-actual[i])).Max();
            if(!(err<.001)) throw new Exception("ONNX mismatch "+err);
            Console.WriteLine(path+" parity "+err);
            return net;
        }

        static void Photos(string kind) {
            var groups=File.ReadLines("d6_centers.csv").Skip(1).Select(l=>l.Split(',')).GroupBy(a=>a[1]);
            using(var csv=new StreamWriter("out/evaluations/desktop/"+kind+".csv")) {
                csv.WriteLine("file,appearance,value,guess,accepted,score,x,y,manual_guess,manual_accepted,ms");
                var assisted=new List<Tuple<Read,int>>();
                Reset();
                foreach(var group in groups) {
                    string path="out/checkpoints/d6/"+kind+(kind=="synthetic"?"":"-"+group.Key)+".onnx";
                    using(var net=Open(path)) {
                        var reader=new Numerals(net);
                        foreach(var row in group) {
                            var f=Frame.Load("../dice-image-set/real-images/d6/"+row[0]);
                            int face=int.Parse(Path.GetFileNameWithoutExtension(row[0]).Split('_').Last());
                            var clock=Stopwatch.StartNew();
                            var r=reader.Predict(f);
                            times.Add(clock.Elapsed.TotalMilliseconds);
                            var hand=reader.Predict(f,null,new PointF(float.Parse(row[2]),float.Parse(row[3])));
                            assisted.Add(Tuple.Create(hand,face));
                            Record(r,face);
                            csv.WriteLine($"{row[0]},{row[1]},{face},{r.Guess},{r.Accepted},{r.Score:F4},{r.Center.X},{r.Center.Y},{hand.Guess},{hand.Accepted},{times.Last():F2}");
                        }
                    }
                }
                Summary(kind);
                Console.WriteLine("Supplied center "+assisted.Count(x=>x.Item1.Guess==x.Item2)+"/"+assisted.Count);
            }
        }
        static string fixtureRoot;
        static void RunIsolated(Action test) {
            string path=Path.GetFullPath(Path.Combine("out","test-"+Guid.NewGuid().ToString("N")));
            if(Directory.Exists(path)) throw new IOException("Test directory already exists");
            fixtureRoot=Directory.CreateDirectory(path).FullName;
            try { test(); }
            finally {
                fixtureRoot=null;
                if(Directory.Exists(path)) Directory.Delete(path,true);
            }
        }

        [STAThread]
        public static int Main(string[] args) {
            CultureInfo.CurrentCulture=CultureInfo.InvariantCulture;
            try {
                Directory.CreateDirectory("out/evaluations/desktop");
                if(args.Length==1 && args[0]=="labimages") {LabImages();return 0;}
                if(args.Length==1 && args[0]=="rolllab") {RunIsolated(()=>RollLabChecks());return 0;}
                if(args.Length==1 && args[0]=="sequence") {SequenceReplay();return 0;}
                if(args.Length==1 && args[0]=="live") {RunIsolated(LiveReplay);return 0;}
                if(args.Length==1 && args[0]=="perf") {Benchmark();return 0;}
                if(args.Length==3 && args[0]=="hard") {ExportNegatives(args[1],args[2]);return 0;}
                if(args.Length==2 && args[0]=="detect") {DetectionScenes(args[1]);return 0;}
                if(args.Length>0 && args[0]=="poly") {PolyCheck(args);return 0;}
                foreach(string arg in args) {
                    if(arg.EndsWith(".onnx")) Open(arg).Dispose();
                    else if(arg=="trays") Scenes("../render-review/numbered-d6");
                    else if(arg=="fresh") Scenes("out/replay");
                    else if(arg=="test") RunIsolated(Regression);
                    else Photos(arg);
                }
                return 0;
            } catch(Exception e) { Console.Error.WriteLine(e);return 1; }
        }
    }
}
