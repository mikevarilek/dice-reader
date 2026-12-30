using System;
using System.IO;
using System.Linq;
using System.Text;
using System.Web.Script.Serialization;

namespace Dice {
    // Noninteractive mode shares the exact detector and predictor used for
    // a single still in the desktop UI. It uses no profile or camera.
    static class FileReader {
        public static int Run(string root,string[] args) {
            if(args.Length!=5 || !int.TryParse(args[3],out int count) || count<1 || count>12 ||
                !string.Equals(Path.GetExtension(args[4]),".json",StringComparison.OrdinalIgnoreCase))
                throw new ArgumentException("Use --read empty.png roll.png expected-count new-result.json");
            var empty=Frame.Load(args[1]);
            var image=Frame.Load(args[2]);
            Roll roll;
            using(var reader=new PolyReader(root)) {
                roll=Tray.Analyze(image,empty,count,reader.Predict);
            }
            var summary=new {
                schema=1,mode="mixed",width=image.W,height=image.H,expected=count,
                total=roll.Total,status=roll.Status,
                dice=roll.Dice.Select(d=>new {
                    die_xywh=new[]{d.Box.X,d.Box.Y,d.Box.Width,d.Box.Height},
                    accepted=d.Accepted,reason=d.Reason,
                    dice_type=d.Accepted?"d"+d.Sides:null,
                    value=d.Accepted?(int?)d.Guess:null,
                    text=d.Accepted?(d.Sides==10 && d.Evidence.Token==0?"0":d.Guess.ToString()):null,
                    mark_center=d.Evidence==null?null:new[]{d.Center.X,d.Center.Y}
                }).ToArray()
            };
            string json=new JavaScriptSerializer().Serialize(summary);
            using(var file=new FileStream(args[4],FileMode.CreateNew,FileAccess.Write,FileShare.None))
            using(var writer=new StreamWriter(file,new UTF8Encoding(false)))writer.WriteLine(json);
            return roll.Total.HasValue?0:2;
        }
    }
}
