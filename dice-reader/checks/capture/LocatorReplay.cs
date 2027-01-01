using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Text;
using System.Web.Script.Serialization;

namespace Dice {
    static class LocatorReplay {
        sealed class Input {
            public string frame {get;set;}
            public string empty {get;set;}
            public int[][] boxes {get;set;}
        }

        internal static void Parity(string[] args) {
            if(args.Length!=4)throw new ArgumentException("--locator-parity MODEL FRAME OUTPUT");
            var image=Frame.Load(args[2]);
            var x=DieLocator.Pixels(image,DieLocator.Views(image));
            using(var detector=new DieLocator(args[1]))
            using(var file=new BinaryWriter(new FileStream(args[3],FileMode.CreateNew,FileAccess.Write))) {
                var y=detector.Run(x);
                foreach(float t in x)file.Write(t);
                foreach(float t in y)file.Write(t);
            }
        }

        internal static void Run(string[] args) {
            if(args.Length!=5)throw new ArgumentException("--locator APP installed|supplied|MODEL INPUT OUTPUT");
            var codec=new JavaScriptSerializer();
            bool supplied=args[2]=="supplied";
            using(var detector=supplied ? null : args[2]=="installed" ? DieLocator.Bundled(args[1]) : new DieLocator(args[2]))
            using(var reader=new PolyReader(args[1]))
            using(var output=new StreamWriter(new FileStream(args[4],FileMode.CreateNew,FileAccess.Write),new UTF8Encoding(false))) {
                foreach(string line in File.ReadLines(args[3])) {
                    var row=codec.Deserialize<Input>(line);
                    if(supplied!=(row.boxes!=null))throw new InvalidDataException("Check evaluation mode");
                    var frame=Frame.Load(row.frame);
                    var background=row.empty==null?null:Frame.Load(row.empty);
                    string issue="";
                    var clock=Stopwatch.StartNew();
                    var boxes=supplied ? row.boxes.Select(b=>new Rectangle(b[0],b[1],b[2],b[3])).ToArray()
                        : detector.Locate(frame,background,out issue);
                    double locate=clock.Elapsed.TotalMilliseconds;
                    var roll=AutomaticReader.Recognize(frame,boxes,issue,reader.PredictLocated);
                    clock.Stop();
                    output.WriteLine(codec.Serialize(new { row.frame,row.empty,locate,ms=clock.Elapsed.TotalMilliseconds,
                        issue,roll.Total,border=detector?.BorderContours.Select(ReaderLog.Box).ToArray(), proposals=detector?.Last.Select(p=>new {
                            box=new[]{p.Box.X,p.Box.Y,p.Box.Width,p.Box.Height},p.Logit,p.Votes,p.Die,p.Obstruction
                        }).ToArray(), predictions=roll.Dice.Select(d=>new {
                            box=new[]{d.Box.X,d.Box.Y,d.Box.Width,d.Box.Height},
                            d.Sides,d.Guess,d.Accepted,d.Reason,d.Score,background=d.Evidence?.BackgroundScore
                        }).ToArray()
                    }));
                }
            }
        }
    }
}
