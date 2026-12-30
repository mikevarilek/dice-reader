using System;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Web.Script.Serialization;

namespace Dice {
    static partial class Check {
        // Export compositor truth directly. This command never loads a reader.
        static void LabImages() {
            var lab=new RollLab("out/RollLab");
            LabAssert(lab.Names.SequenceEqual(new[]{"Citron","Lagoon","Scarlet","Shell"}),
                      "labimages requires the four original finishes");
            const string destination="../render-review/rolllab-dev";
            bool verify=Directory.Exists(destination);
            string folder=verify?destination:destination+".preparing-"+Guid.NewGuid().ToString("N");
            if(!verify)Directory.CreateDirectory(Path.Combine(folder,"trays"));

            void Publish(string file,byte[] bytes) {
                string path=Path.Combine(folder,file);
                if(!verify) {
                    using(var output=File.Open(path,FileMode.CreateNew))output.Write(bytes,0,bytes.Length);
                    return;
                }
                var old=File.ReadAllBytes(path);
                if(old.Length!=bytes.Length)throw new InvalidDataException("Size changed for "+path);
                for(int i=0;i<bytes.Length;i++)
                    if(old[i]!=bytes[i])throw new InvalidDataException("Content changed for "+path);
            }

            object Truth(LabPose pose) {
                var face=pose.Face;
                var box=pose.Box;
                // Include all three repeated scoring inscriptions for the d4.
                var points=pose.Marks.SelectMany(quad=>quad).ToArray();
                double x=points.Min(p=>p.X),y=points.Min(p=>p.Y);
                var marks=new[]{x,y,points.Max(p=>p.X)-x,points.Max(p=>p.Y)-y};
                return new {
                    dice_type="d"+face.sides, value=face.value,
                    text=face.sides==10 && face.value==10?"0":face.value.ToString(),
                    style=lab.Names[face.Finish].ToLowerInvariant(),
                    die_xywh=new[]{box.X,box.Y,box.Width,box.Height},
                    mark_xywh=marks.Select(v=>Math.Round(v,3)).ToArray()
                };
            }

            const string empty="trays/lab_empty.png";
            var lines=new StringBuilder();
            var json=new JavaScriptSerializer();
            int count=0,diceCount=0;
            void Add(string name,string series,int seed,Frame image,LabPose[] poses) {
                string file="trays/"+name+".png";
                byte[] bytes;
                using(var bitmap=image.Bitmap())
                using(var stream=new MemoryStream()) {
                    bitmap.Save(stream,ImageFormat.Png);
                    bytes=stream.ToArray();
                }
                Publish(file,bytes);
                string hash;
                using(var sha=SHA256.Create())
                    hash=BitConverter.ToString(sha.ComputeHash(bytes)).Replace("-","").ToLowerInvariant();
                lines.Append(json.Serialize(new {
                    file, empty_file=empty, rig="lab", roll_id="rolllab_"+name, layout="standard",
                    source="synthetic", split="demo", group="lab", series, seed, sha256=hash,
                    width=image.W, height=image.H, expected_count=poses.Length, dice=poses.Select(Truth).ToArray()
                })).Append('\n');
                count++;
                diceCount+=poses.Length;
            }

            Add("lab_empty","empty",0,lab.Empty,new LabPose[0]);
            int index=0;
            foreach(var scene in LabReplayScenes(lab))
                Add($"replay_{index++:D3}","replay",LabReplaySeed,scene.Image,scene.Dice);

            void Series(string name,int seed,int n,int[] counts,int finish) {
                var rng=new Random(seed);
                for(int i=0;i<n;i++) {
                    var scene=lab.Compose(rng,lab.Choose(rng,counts,finish));
                    Add($"{name}_{i:D3}",name,seed,scene.Image,scene.Dice);
                }
            }
            Series("mixed",402917,40,new[]{1,1,1,1,1,1},-1);
            Series("shell",170616,20,new[]{0,0,2,1,0,0},Array.IndexOf(lab.Names,"Shell"));
            LabAssert(count==101 && diceCount==540,"incomplete lab export");
            Publish("scenes.jsonl",Encoding.UTF8.GetBytes(lines.ToString()));
            if(!verify)Directory.Move(folder,destination);
            Console.WriteLine((verify?"Verified ":"Exported ")+destination+
                " (100 demo rolls, 540 dice, 1 reference). Synthetic development only.");
        }
    }
}
