using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Text;
using System.Web.Script.Serialization;

namespace Dice {
    // The caller selects the frames. No ground truth, counts or proposed boxes
    // are passed to the reader. Both models see exactly the same decoded pixels.
    static class ReplayCapture {
        sealed class Input {
            public int index {get;set;}
            public string frame {get;set;}
            public string empty {get;set;}
        }

        static object Read(PolyReader reader,Frame image,Frame reference,DieLocator locator) {
            var watch=Stopwatch.StartNew();
            Roll roll=AutomaticReader.Single(image,reference,reader.PredictLocated,locator.Locate);
            watch.Stop();
            return new {
                latency_ms=watch.Elapsed.TotalMilliseconds, decision=roll.Status, total=roll.Total,
                predictions=roll.Dice.Select(d=>new {
                    box=new[]{d.Box.X,d.Box.Y,d.Box.Width,d.Box.Height},
                    d.Sides,d.Guess,d.Accepted,d.Score,d.Reason,
                    evidence=d.Evidence==null?null:new {d.Evidence.X,d.Evidence.Y,d.Evidence.Span,
                        d.Evidence.TypeScore,d.Evidence.TokenScore,d.Evidence.BackgroundScore}
                }).ToArray()
            };
        }

        // Fixed development body boxes. Center, scale, type and branch come
        // entirely from the deployed reader. No annotated tip is supplied.
        public static void ScoreTips(string models,string input,string output) {
            var codec=new JavaScriptSerializer();
            using(var reader=new PolyReader(models))
            using(var file=new StreamWriter(new FileStream(output,FileMode.CreateNew,FileAccess.Write),new UTF8Encoding(false))) {
                foreach(string line in File.ReadLines(input)) {
                    var row=codec.Deserialize<TipInput>(line);
                    var f=Frame.Load(row.image);
                    int[] b=row.box;
                    var box=new Rectangle(b[0],b[1],b[2],b[3]);
                    if(!f.Full.Contains(box))throw new InvalidDataException("Bad development box");
                    var result=reader.Predict(f,box);
                    var vote=result.Evidence?.Arms;
                    file.WriteLine(codec.Serialize(new {result.Sides,result.Guess,result.Accepted,
                        branch=vote==null?"other":vote.Span<27?"small":"arms"}));
                }
            }
        }
        sealed class TipInput {
            public string image {get;set;}
            public int[] box {get;set;}
        }

        public static void Run(string[] args) {
            if(args.Length!=5)throw new ArgumentException(
                "--replay INSTALLED CANDIDATE INPUT.jsonl OUTPUT.jsonl");
            var codec=new JavaScriptSerializer();
            using(var installed=DieLocator.Bundled(args[1]))
            using(var candidate=new DieLocator(Path.Combine(args[2],"locator.onnx")))
            using(var a=new PolyReader(args[1]))
            using(var b=new PolyReader(args[2]))
            using(var output=new StreamWriter(new FileStream(args[4],FileMode.CreateNew,FileAccess.Write),new UTF8Encoding(false))) {
                foreach(var line in File.ReadLines(args[3],Encoding.UTF8)) {
                    var trial=codec.Deserialize<Input>(line);
                    var image=Frame.Load(trial.frame);
                    var reference=trial.empty==null?null:Frame.Load(trial.empty);
                    if(reference!=null && reference.Full!=image.Full)
                        throw new InvalidDataException("Reference and frame sizes differ");
                    // Alternate processing order to distribute first-use costs.
                    bool first=trial.index%2==0;
                    var one=Read(first?a:b,image,reference,first?installed:candidate);
                    var two=Read(first?b:a,image,reference,first?candidate:installed);
                    output.WriteLine(codec.Serialize(new {
                        trial.index, installed=first?one:two, candidate=first?two:one
                    }));
                }
            }
        }
    }
}
