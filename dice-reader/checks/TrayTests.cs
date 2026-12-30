using System;
using System.Drawing;
using System.Linq;
using System.IO;
using System.Collections.Generic;
using System.Web.Script.Serialization;
using System.Diagnostics;

namespace Dice {
    static partial class Check {
        public class Scene {public string file {get;set;} public string rig {get;set;} public Die[] dice {get;set;} }
        public class Die {
            public int value {get;set;}
            public double[] die_xywh {get;set;}
            public Rectangle Box => new Rectangle((int)die_xywh[0],(int)die_xywh[1],(int)die_xywh[2],(int)die_xywh[3]);
        }
        static void Scenes(string folder) {
            var json=new JavaScriptSerializer();
            var rows=File.ReadLines(folder+"/scenes.jsonl").Select(line=>json.Deserialize<Scene>(line)).ToArray();
            int dice=0,found=0,extra=0,exact=0,attempts=0,acceptedRolls=0,empty=0,emptyFalse=0,wrongRolls=0;
            using(var net=Open("out/marks.onnx"))
            using(var csv=new StreamWriter(folder=="out/replay"?"out/evaluations/desktop/fresh.csv":"out/evaluations/desktop/scenes.csv")) {
                Reset();
                var model=new Numerals(net);
                csv.WriteLine("file,expected,detected,matches,correct,accepted,exact,problem,guesses");
                foreach(var row in rows) {
                    var f=Frame.Load(folder+"/"+row.file);
                    string background=folder=="out/replay" && row.dice.Length==0?"../render-review/numbered-d6":folder;
                    var bg=Frame.Load(background+"/trays/"+row.rig+"_empty.png");
                    var watch=Stopwatch.StartNew();
                    var roll=Tray.Analyze(f,bg,Math.Max(1,row.dice.Length),(im,b)=>model.Predict(im,b));
                    times.Add(watch.Elapsed.TotalMilliseconds);
                    var remaining=new List<Read>(roll.Dice);
                    int matches=0,right=0;
                    foreach(var d in row.dice) {
                        var r=remaining.OrderByDescending(p=>Tray.IoU(d.Box,p.Box)).FirstOrDefault();
                        if(r==null || Tray.IoU(r.Box,d.Box)<.5) continue;
                        remaining.Remove(r);matches++;
                        Record(r,d.value);
                        if(r.Guess==d.value && r.Accepted)right++;
                    }
                    dice+=row.dice.Length;found+=matches;extra+=remaining.Count;
                    if(row.dice.Length==0) {empty++;if(roll.Dice.Count>0)emptyFalse++;}
                    else attempts++;
                    bool ok=right==row.dice.Length && remaining.Count==0 && roll.Total.HasValue;
                    if(roll.Total.HasValue) {acceptedRolls++; if(ok) exact++;else wrongRolls++;}
                    csv.WriteLine($"{row.file},{row.dice.Length},{roll.Dice.Count},{matches},{right},{roll.Total.HasValue},{ok},{roll.Problem},{string.Join(" ",roll.Dice.Select(d=>d.Guess+"@"+d.Score.ToString("F2")))}");
                }
                Summary("matches");
                Console.WriteLine($"detected {found}/{dice} extra {extra} exact {exact}/{attempts} accepted {acceptedRolls} wrong {wrongRolls} empty with detections {emptyFalse}/{empty}");
            }
        }
    }
}
