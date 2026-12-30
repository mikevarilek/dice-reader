using System;
using System.IO;
using System.Linq;
using System.Drawing;
using System.Web.Script.Serialization;
using System.Collections.Generic;
using System.Diagnostics;

namespace Dice {
    static partial class Check {
        public class PolyRow : Die {
            public string file {get;set;}
            public string rig {get;set;}
            public string style {get;set;}
            public string dice_type {get;set;}
            public double[] mark_xywh {get;set;}
            public PolyRow[] dice {get;set;}
            public string empty_file {get;set;}
            public string challenge {get;set;}
            public string split {get;set;}
            public bool reject_roll {get;set;}
            public int expected_count {get;set;}
            public int Sides => int.Parse(dice_type.Substring(1));
            public PolyEvidence Label => new PolyEvidence{Sides=Sides,X=mark_xywh[0]+mark_xywh[2]/2,
                Y=mark_xywh[1]+mark_xywh[3]/2,Span=Math.Max(mark_xywh[2],mark_xywh[3])};
        }

        static void Parity(string path,int n,int ch,int size,int outputs) {
            var input=new float[n*ch*size*size];
            var logits=new float[n*outputs];
            using(var f=new BinaryReader(File.OpenRead(Path.ChangeExtension(path,".check")))) {
                for(int i=0;i<input.Length;i++)input[i]=f.ReadSingle();
                for(int i=0;i<logits.Length;i++)logits[i]=f.ReadSingle();
                if(f.BaseStream.Position!=f.BaseStream.Length)throw new Exception("Unexpected reference size");
            }
            using(var net=new Network(path,n,ch,size,"images","outputs")) {
                var result=net.Run(input);
                double delta=logits.Select((v,i)=>Math.Abs(v-result[i])).Max();
                if(!(delta<.002) || logits.Length!=result.Length)throw new Exception("Export error "+delta);
                Console.WriteLine(path+" max logit error "+delta);
            }
        }

        sealed class Counts {
            public int N,Found,Shape,Oracle,Joint,Sent,Bad;
            public bool Record(Read r,PolyRow actual,PolyEvidence oracle) {
                N++;
                if(oracle!=null && oracle.Value==actual.value) Oracle++;
                if(r==null)return false;
                Found++;
                bool same=r.Sides==actual.Sides, correct=same && r.Guess==actual.value;
                if(same)Shape++;
                if(correct)Joint++;
                if(r.Accepted) {Sent++;if(!correct)Bad++;}
                return correct && r.Accepted;
            }
            public override string ToString() {
                return $"n {N} found {Found} shape {Shape} joint {Joint} accepted {Sent} wrong {Bad}"+(Oracle>0?$" oracle {Oracle}":"");
            }
        }

        static IEnumerable<PolyRow> RealD6() {
            // All 240 developer crops, including clipped and uncertain labels.
            foreach(var line in File.ReadLines("checks/d6_boxes.csv").Skip(1)) {
                var cols=line.Split(',');
                if(cols.Length!=13)throw new InvalidDataException("Malformed d6 annotation");
                yield return new PolyRow{file=cols[0],rig="real",style=cols[12],value=int.Parse(cols[2]),
                    dice_type="d6",die_xywh=cols.Skip(3).Take(4).Select(double.Parse).ToArray(),
                    mark_xywh=cols.Skip(7).Take(4).Select(double.Parse).ToArray()};
            }
        }

        static void ExportNegatives(string folder,string output) {
            var json=new JavaScriptSerializer();
            using(var csv=new StreamWriter(output)) {
                csv.WriteLine("file,challenge,x,y,w,h");
                foreach(var line in File.ReadLines(Path.Combine(folder,"scenes.jsonl"))) {
                    var row=json.Deserialize<PolyRow>(line);
                    if(row.split!="train" || !row.reject_roll || row.challenge=="empty")continue;
                    var frame=Frame.Load(Path.Combine(folder,row.file));
                    var bg=Frame.Load(Path.Combine(folder,row.empty_file));
                    var boxes=Tray.Detect(Tray.Preview(bg),Tray.Preview(frame),frame.Full.Size,out string issue);
                    if(boxes.Count!=1 || issue!="")continue;
                    var box=boxes.Single();
                    // A pair where detection recovered just one real die is a counting
                    // error, not evidence that this crop doesn't contain a die.
                    if(row.dice.Any(d=>Tray.IoU(d.Box,box)>.58))continue;
                    if(Math.Min(box.Width,box.Height)<46)continue;
                    csv.WriteLine($"{row.file},{row.challenge},{box.X},{box.Y},{box.Width},{box.Height}");
                }
            }
        }

        static void Challenge(PolyReader reader,string folder,string prefix) {
            var json=new JavaScriptSerializer();
            var groups=File.ReadLines(Path.Combine(folder,"scenes.jsonl"))
                .Select(line=>json.Deserialize<PolyRow>(line)).GroupBy(d=>d.challenge);
            using(var csv=new StreamWriter(prefix+"-challenge.csv")) {
                csv.WriteLine("file,category,reject,found,total,correct,reason,proposals");
                foreach(var group in groups) {
                    if(group.Key=="empty")continue;
                    int n=0,right=0,wrong=0;
                    foreach(var row in group) {
                        var image=Frame.Load(Path.Combine(folder,row.file));
                        var empty=Frame.Load(Path.Combine(folder,row.empty_file));
                        var roll=Tray.Analyze(image,empty,row.expected_count,reader.Predict);
                        bool correct=row.reject_roll?!roll.Total.HasValue:
                            roll.Total.HasValue && row.dice.Length==1 && roll.Dice.Count==1 &&
                            roll.Dice[0].Sides==row.dice[0].Sides && roll.Total==row.dice[0].value &&
                            Tray.IoU(row.dice[0].Box,roll.Dice[0].Box)>=.5;
                        if(correct)right++;
                        else if(roll.Total.HasValue)wrong++;
                        n++;
                        var guesses=string.Join(" ",roll.Dice.Select(d=>$"d{d.Sides}={d.Guess}@{d.Score:F3}/bg{d.Evidence?.BackgroundScore:F3}/shape{d.Evidence?.TypeScore:F3}/token{d.Evidence?.TokenScore:F3}/local{d.Evidence?.LocalType}@{d.Evidence?.LocalScore:F3}"));
                        csv.WriteLine($"{row.file},{group.Key},{row.reject_roll},{roll.Dice.Count},{roll.Total},{correct},{roll.Problem},{guesses}");
                    }
                    Console.WriteLine($"{group.Key} correct {right}/{n} wrong total {wrong}");
                }
            }
        }

        static void PolyCheck(string[] args) {
            if(args.Length<3)throw new ArgumentException("poly <shape.onnx> <token.onnx> [scene directory] [report prefix] [trays|crops]");
            Parity(args[1],16,2,48,10);
            Parity(args[2],32,1,32,26);
            if(args.Length==3)return;
            string folder=args[3],prefix=args.Length>4?args[4]:"out/evaluations/poly/eval";
            if(args.Length==4)Directory.CreateDirectory("out/evaluations/poly");
            var json=new JavaScriptSerializer();
            bool real=folder=="real";
            if(real)folder="../dice-image-set/real-images/d6";
            string refine=args.FirstOrDefault(a=>a.StartsWith("--refine="))?.Substring(9);
            if(refine!=null)Parity(refine,16,2,48,10);
            string guard=args.FirstOrDefault(a=>a.StartsWith("--guard="))?.Substring(8);
            string wide=args.FirstOrDefault(a=>a.StartsWith("--wide="))?.Substring(7);
            if(guard!=null)Parity(guard,16,2,48,10);
            if(wide!=null)Parity(wide,32,1,32,26);
            string ModelOption(string key,int views,int channels,int size,int outputs) {
                string path=args.FirstOrDefault(a=>a.StartsWith(key))?.Substring(key.Length);
                if(path!=null)Parity(path,views,channels,size,outputs);
                return path;
            }
            string face=ModelOption("--face=",16,2,48,36);
            string apex=ModelOption("--apex=",16,2,48,8);
            string alternate=ModelOption("--alternate=",32,1,32,26);
            string arms=ModelOption("--arms=",24,2,32,5);
            string interior=ModelOption("--interior=",16,2,48,10);
            string small=ModelOption("--small=",24,2,32,5);
            string oriented=ModelOption("--oriented=",16,2,48,36);
            using(var reader=new PolyReader(args[1],args[2],refine,guard,wide)) {
                reader.LoadReaders(face,apex,alternate,arms,interior,small,oriented);
                if(args.Contains("--consensus")) {
                    if(face==null || apex==null || alternate==null || arms==null)
                        throw new ArgumentException("Consensus needs all local views");
                    reader.Consensus=true;
                }
                string passes=args.FirstOrDefault(a=>a.StartsWith("--passes="));
                if(passes!=null)reader.Passes=int.Parse(passes.Substring(9));
                reader.Search=args.Contains("--search");
                reader.Context=args.Contains("--context");
                reader.CompactSearch=args.Contains("--compact");
                reader.Colors=args.Contains("--colors");
                if(args.Contains("--low")) {reader.MinToken=.66;reader.MinType=.72;}
                if(args.Contains("--production"))reader.ConfigureProduction();
                if(args.Contains("challenge")) {Challenge(reader,folder,prefix);return;}
                foreach(bool trays in new[]{true,false}) {
                    if(real && trays)continue;
                    string name=trays?"trays":"crops";
                    if(args.Length>5 && !args[5].StartsWith("--") && args[5]!=name)continue;
                    Console.WriteLine(name+" in "+folder);
                    var byType=new SortedDictionary<int,Counts>();
                    Counts all=new Counts();
                    times.Clear();
                    int extra=0,extraAccepted=0,empty=0,dirty=0,falseTotal=0,rolls=0,sent=0,exact=0,badSum=0;
                    using(var report=new StreamWriter(prefix+"-"+name+".csv"))
                    using(var scenes=trays?new StreamWriter(prefix+"-rolls.csv"):null) {
                        report.WriteLine("file,rig,style,sides,value,x,y,w,h,found,iou,type,guess,accepted,type_score,token,token_score,dx,dy,ratio,px,oracle,oracle_score,reason,local_type,local_score,other,primary,primary_score,wide,wide_score,guard_type,guard_score,face,face_score,face_type,face_type_score,face_dx,face_dy,face_ratio,tip,tip_score,tip_dx,tip_dy,tip_ratio,alternate,alternate_score,arms,arms_score,inner_type,inner_score,upright,upright_score");
                        scenes?.WriteLine("file,expected,found,extra,total,exact,problem");
                        var rows=real?RealD6():File.ReadLines(Path.Combine(folder,trays?"scenes.jsonl":"labels.jsonl"))
                            .Select(line=>json.Deserialize<PolyRow>(line));
                        string groupName=args.FirstOrDefault(a=>a.StartsWith("--group="))?.Substring(8);
                        if(groupName!=null && !real)throw new ArgumentException("Group applies only to real d6 photos");
                        if(groupName!=null)rows=rows.Where(row=>row.style==groupName);
                        foreach(var row in rows) {
                            var frame=Frame.Load(Path.Combine(folder,row.file));
                            var bg=trays ? Frame.Load(Path.Combine(folder,row.empty_file)):null;
                            var watch=Stopwatch.StartNew();
                            Roll roll;
                            if(trays) roll=Tray.Analyze(frame,bg,Math.Max(row.dice.Length,1),reader.Predict);
                            else {roll=new Roll();roll.Dice.Add(reader.Predict(frame,row.Box));}
                            times.Add(watch.Elapsed.TotalMilliseconds);
                            var remaining=new List<Read>(roll.Dice);
                            bool ok=true;
                            foreach(var d in trays?row.dice:new[]{row}) {
                                Read r=remaining.OrderByDescending(p=>Tray.IoU(d.Box,p.Box)).FirstOrDefault();
                                if(r!=null && Tray.IoU(r.Box,d.Box)<.5)r=null;
                                if(r!=null)remaining.Remove(r);
                                var oracle=d.Label;
                                reader.Recognize(frame,oracle);
                                if(!byType.ContainsKey(d.Sides))byType.Add(d.Sides,new Counts());
                                ok &= byType[d.Sides].Record(r,d,oracle);
                                all.Record(r,d,oracle);
                                var e=r?.Evidence;
                                var box=d.Box;
                                var iou=r!=null?Tray.IoU(box,r.Box):0;
                                report.WriteLine($"{row.file},{row.rig},{d.style},{d.Sides},{d.value},{box.X},{box.Y},{box.Width},{box.Height},{r!=null},{iou:F3},"+
                                    $"{r?.Sides},{r?.Guess},{r?.Accepted},{e?.TypeScore:F4},{e?.Token},{e?.TokenScore:F4},"+
                                    $"{(e?.X-oracle.X)/oracle.Span:F3},{(e?.Y-oracle.Y)/oracle.Span:F3},{e?.Span/oracle.Span:F3},{oracle.Span},{oracle.Value},{oracle.TokenScore:F4},{r?.Reason},{e?.LocalType},{e?.LocalScore:F4},{e?.BackgroundScore:F4},{e?.PrimaryToken},{e?.PrimaryScore:F4},{e?.WideToken},{e?.WideScore:F4},"+
                                    $"{e?.GuardType},{e?.GuardScore:F4},{e?.Face?.Token},{e?.Face?.Score:F4},{e?.Face?.Sides},{e?.Face?.TypeScore:F4},"+
                                    $"{(e?.Face?.X-oracle.X)/oracle.Span:F3},{(e?.Face?.Y-oracle.Y)/oracle.Span:F3},{e?.Face?.Span/oracle.Span:F3},"+
                                    $"{e?.Apex?.Token},{e?.Apex?.Score:F4},{(e?.Apex?.X-oracle.X)/oracle.Span:F3},{(e?.Apex?.Y-oracle.Y)/oracle.Span:F3},{e?.Apex?.Span/oracle.Span:F3},"+
                                    $"{e?.Alternate?.Token},{e?.Alternate?.Score:F4},{e?.Arms?.Token},{e?.Arms?.Score:F4},{e?.InnerType},{e?.InnerScore:F4},{e?.Upright?.Token},{e?.Upright?.Score:F4}");
                            }
                            extra+=remaining.Count;
                            extraAccepted+=remaining.Count(d=>d.Accepted);
                            if(!trays)continue;
                            if(row.dice.Length==0) {empty++;if(remaining.Count>0)dirty++;if(roll.Total.HasValue)falseTotal++;}
                            else {
                                rolls++;
                                if(roll.Total.HasValue) {
                                    sent++;
                                    if(ok && remaining.Count==0)exact++;
                                    if(roll.Total.Value!=row.dice.Sum(d=>d.value))badSum++;
                                }
                            }
                            scenes.WriteLine($"{row.file},{row.dice.Length},{roll.Dice.Count},{remaining.Count},{roll.Total},{ok && remaining.Count==0 && roll.Total.HasValue},{roll.Problem}");
                        }
                    }
                    if(times.Count==0)throw new ArgumentException("No matching images in "+folder);
                    foreach(var group in byType)Console.WriteLine("d"+group.Key+" "+group.Value);
                    if(trays)Console.WriteLine($"rolls {rolls} exact {exact} wrong {sent-exact} unresolved {rolls-sent}, extras {extra} ({extraAccepted} accepted), sum errors {badSum}, nonempty detections on empty {dirty}/{empty}, false totals {falseTotal}");
                    times.Sort();
                    Console.WriteLine($"all {all} p50 {times[times.Count/2]:F1} p95 {times[(int)(times.Count*.95)]:F1} ms");
                }
            }
        }
    }
}
