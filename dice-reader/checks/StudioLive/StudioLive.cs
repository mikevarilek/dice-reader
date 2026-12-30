using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Globalization;
using System.Collections.Generic;
using System.Web.Script.Serialization;
using System.Windows.Forms;

namespace Dice {
    // A separate executable. Nothing from this folder is linked into the
    // release application or Check.exe.
    static class StudioLive {
        [STAThread]
        public static int Main(string[] args) {
            try {
                if(args.Length!=2 || (args[1]!="Normal" && args[1]!="BelowNormal"))
                    throw new ArgumentException("Use checks/StudioLive/Run.ps1");
                CultureInfo.CurrentCulture=CultureInfo.InvariantCulture;
                Process.GetCurrentProcess().PriorityClass=args[1]=="BelowNormal"
                    ? ProcessPriorityClass.BelowNormal : ProcessPriorityClass.Normal;
                string folder=Path.GetFullPath(args[0]);
                Application.EnableVisualStyles();
                using(var ui=new ReaderForm(Path.GetFullPath("out/DiceReader/marks.onnx"),Path.Combine(folder,"fixture"))) {
                    ui.StartPosition=FormStartPosition.Manual;
                    ui.Location=new Point(-10000,-10000);
                    ui.ShowInTaskbar=false;
                    ui.Show();
                    Application.DoEvents(); // no real timer dispatch during injection
                    ui.ReplayThrows(folder);
                    ui.Close();
                }
                return 0;
            } catch(Exception ex) {
                Console.Error.WriteLine(ex);
                return 1;
            }
        }
    }

    sealed class DieTruth {
        public string dice_type {get;set;}
        public int value {get;set;}
        public double[] die_xywh {get;set;}
        public double[] mark_xywh {get;set;}
        static Rectangle Rect(double[] a) => new Rectangle((int)a[0],(int)a[1],(int)a[2],(int)a[3]);
        public Rectangle Body => Rect(die_xywh);
        public Rectangle Mark => Rect(mark_xywh);
        public bool Matches(Read r) => r.Accepted && dice_type=="d"+r.Sides && value==r.Guess;
    }

    sealed class Exposure {
        public string file {get;set;}
        public string empty_file {get;set;}
        public DieTruth[] dice {get;set;}
        internal Frame Image;
        internal string Name => Path.GetFileNameWithoutExtension(file);

        internal static Exposure Load(string set,string name,string packageImage=null) {
            string folder=Path.Combine("../render-review",set);
            var json=new JavaScriptSerializer();
            var row=File.ReadLines(Path.Combine(folder,"scenes.jsonl"))
                .Where(line=>line.Contains("trays/"+name+".png"))
                .Select(line=>json.Deserialize<Exposure>(line)).First(x=>x.file=="trays/"+name+".png");
            row.Image=Frame.Load(packageImage==null ? Path.Combine(folder,row.file)
                : Path.Combine("out/DiceReader/sample",packageImage));
            return row;
        }

        static void Paste(Frame dest,Frame src,Rectangle area) {
            if(dest.Full!=src.Full || !dest.Full.Contains(area))throw new Exception("Unexpected frame size");
            for(int y=area.Top;y<area.Bottom;y++) {
                int i=4*(y*dest.W+area.Left);
                Buffer.BlockCopy(src.Data,i,dest.Data,i,area.Width*4);
            }
        }
        // Transition frames only, never scored. Approximate staggered placement
        // or removal with a subset of the visible bodies on the paired tray.
        internal Exposure Half(Exposure empty) {
            var im=new Frame(Image.W,Image.H,(byte[])empty.Image.Data.Clone());
            foreach(var die in dice.Take(dice.Length/2))Paste(im,Image,die.Body);
            return new Exposure{file=Name+"_partial",Image=im};
        }
        internal Exposure ChangeD10(Exposure other) {
            var first=dice.Single(d=>d.dice_type=="d10");
            var second=other.dice.Single(d=>d.dice_type=="d10");
            var area=Rectangle.Union(first.Mark,second.Mark);
            area.Inflate(6,6);
            if(first.Body!=second.Body || !first.Body.Contains(area) || first.value!=4 || second.value!=10)
                throw new Exception("Unexpected demo alignment");
            var im=new Frame(Image.W,Image.H,(byte[])Image.Data.Clone());
            Paste(im,other.Image,area);
            Console.WriteLine($"In-place d10 patch {area} from {other.Name}");
            return new Exposure{file="d10_zero",Image=im,dice=dice.Select(d=>d==first?second:d).ToArray()};
        }

        // The driver supplies a die count. Only this post-decision scorer
        // sees type, value and position labels on scored scenes.
        internal string Score(Roll result,out int found,out int correct,out int wrong) {
            var truth=dice.ToList();
            var reads=result.Dice.ToList();
            var pairs=(from d in dice from r in result.Dice
                       let overlap=Tray.IoU(d.Body,r.Box)
                       where overlap>=.5 orderby overlap descending
                       select new {d,r}).ToArray();
            found=correct=0;
            foreach(var p in pairs) {
                if(!truth.Contains(p.d) || !reads.Contains(p.r))continue;
                truth.Remove(p.d);reads.Remove(p.r);
                found++;
                if(p.d.Matches(p.r))correct++;
            }
            wrong=result.Dice.Count(r=>r.Accepted)-correct;
            if(!result.Total.HasValue)return dice.Length==0?"empty":"withheld";
            return correct==dice.Length && reads.Count==0 && result.Total==dice.Sum(d=>d.value)?"exact":"wrong";
        }
    }

    sealed partial class ReaderForm {
        internal void ReplayThrows(string folder) {
            if(mixed==null)throw new Exception("Expected the full Studio package");
            var startup=Exposure.Load("studio-demos","aurora_startup","mixed.png");
            var ten=startup.ChangeD10(Exposure.Load("studio-demos","aurora_diagnostic","review.png"));
            var demoTray=Exposure.Load("studio-demos","empty","mixed-empty.png");
            var tray=Exposure.Load("studio-dozen","ashwood_000_empty");
            var rolls=Enumerable.Range(0,5).Select(i=>Exposure.Load("studio-dozen","ashwood_tray_"+i.ToString("D4"))).ToArray();
            if(rolls.Any(r=>r.empty_file!=tray.file) || !rolls.Select(r=>r.dice.Length).SequenceEqual(new[]{6,12,6,12,6}))
                throw new Exception("Unexpected Studio Dozen references");

            using(var trace=new StreamWriter(Path.Combine(folder,"ticks.jsonl")){AutoFlush=true})
            using(var report=new StreamWriter(Path.Combine(folder,"decisions.jsonl")){AutoFlush=true})
            using(var notes=new StreamWriter(Path.Combine(folder,"summary.txt")){AutoFlush=true}) {
                void Log(string line){Console.WriteLine(line);notes.WriteLine(line);}
                Log("Process priority "+Process.GetCurrentProcess().PriorityClass);
                void Require(bool ok,string detail) {
                    if(!ok)throw new Exception("Replay state failure: "+detail);
                }
                var json=new JavaScriptSerializer();
                var frames=new Dictionary<int,Exposure>();
                var outcomes=new List<string>();
                int calls=0,fetched=0;
                long last=-timer.Interval;
                int Stamp(Frame f)=>f==null?0:f.Data[3]+256*f.Data[7];
                void Begin(Exposure background) {
                    Stop();
                    demo=cropped=false;
                    lockOnRead.Checked=true;
                    camera=new Camera(Local); // never Start or enumerate devices
                    SetArea(Rectangle.Empty,background.Image.Full.Size);
                    ShowInput(background.Image,"SIMULATED CAMERA");
                    SetEmpty();
                    count.Value=6;
                    fresh=clock.ElapsedMilliseconds;
                    timer.Start();
                    Log("Empty reference "+background.Name);
                }
                void Poll(Exposure scene,string phase) {
                    int wait=(int)(last+timer.Interval-clock.ElapsedMilliseconds);
                    if(wait>0)System.Threading.Thread.Sleep(wait);
                    long now=clock.ElapsedMilliseconds,gap=calls==0?0:now-last;
                    last=now;
                    int before=fetched;
                    bool wasLocked=locked;
                    Frame Latest() {
                        frames.Add(++fetched,scene);
                        var data=(byte[])scene.Image.Data.Clone();
                        // Stamp unused alpha bytes without touching classifier RGB.
                        data[3]=(byte)fetched;data[7]=(byte)(fetched>>8);
                        return new Frame(scene.Image.W,scene.Image.H,data);
                    }
                    Tick(Latest,()=>clock.ElapsedMilliseconds);
                    trace.WriteLine(json.Serialize(new {
                        tick=++calls,phase,input=scene.Name,now,gap_ms=gap,callback_ms=clock.ElapsedMilliseconds-now,
                        acquired=fetched-before,latest=fetched,preview=Stamp(current),evidence=Stamp(confirmed),
                        expected=(int)count.Value,roll_id=rollId,wasLocked,locked,armed=burst.Armed,
                        moved=burst.Moved,reading=burst.Reading,status=status.Text,total=shown?.Total
                    }));
                    Require(fetched-before==(wasLocked?0:1),"frame acquisition");
                    Require(timer.Enabled!=locked,"timer and lock disagree");
                    Require(shown==burst.Decision,"a provisional reading was shown");
                }

                void Hold(Exposure scene,Exposure alternative) {
                    var decision=shown;
                    var image=confirmed;
                    string id=rollId;
                    bool wasLocked=locked;
                    for(int i=0;i<5;i++) {
                        Poll(wasLocked?alternative:scene,wasLocked?"locked-ignore":"auto-hold");
                        Require(locked==wasLocked && shown==decision && confirmed==image && rollId==id,
                            "held result changed");
                        Require(locked?current==confirmed:Stamp(current)==fetched,"wrong preview on hold");
                    }
                }
                string Settle(Exposure scene,string kind) {
                    Require(!locked && shown==null,"old result survived into settling");
                    int before=fetched;
                    long startMs=clock.ElapsedMilliseconds;
                    while(shown==null && clock.ElapsedMilliseconds-startMs<45000)Poll(scene,kind);
                    long elapsed=clock.ElapsedMilliseconds-startMs;
                    if(shown==null)Log($"No decision on {scene.Name} in {elapsed} ms, {fetched-before} polls");
                    Require(shown!=null,"45 s timeout on "+scene.Name);
                    int exposure=Stamp(confirmed);
                    Require(exposure>before && exposure<fetched && frames[exposure]==scene,
                        "result uses stale or unverified pixels on "+scene.Name);
                    Require(locked==(lockOnRead.Checked && shown.Total.HasValue),"unexpected lock state");
                    Require(locked?current==confirmed:Stamp(current)==fetched,"incorrect display at commitment");
                    var outcome=scene.Score(shown,out int matched,out int correct,out int wrong);
                    if(kind=="throw")outcomes.Add(outcome);
                    string layout=string.Join(" ",shown.Dice.OrderBy(d=>d.Box.X).Select(d=>d.Accepted?"d"+d.Sides+"="+d.Guess:"?"));
                    report.WriteLine(json.Serialize(new {
                        scene=scene.Name,kind,roll_id=rollId,lock_requested=lockOnRead.Checked,locked,
                        expected=(int)count.Value,truth=scene.dice.Sum(d=>d.value),actual=shown.Total,
                        outcome,status=shown.Status,found=shown.Dice.Count,matched,correct,wrong,layout,
                        polls=fetched-before,elapsed_ms=elapsed,exposure,last_frame=fetched
                    }));
                    Log($"{kind} {scene.Name} expected {scene.dice.Sum(d=>d.value)}, {shown.Status}, {outcome}, "+
                        $"matched {matched}/{scene.dice.Length}, accepted correct {correct}, wrong {wrong}, "+
                        $"{fetched-before} polls in {elapsed} ms, locked {locked}");
                    return layout;
                }
                void Retry(Exposure scene,string previous) {
                    string id=rollId;
                    var prior=confirmed;
                    ReadAgain();
                    Require(rollId==id && shown==null && !locked && !burst.Armed && current==null,
                        "Read again did not clear the prior image or changed roll identity");
                    string next=Settle(scene,"retry");
                    Require(rollId==id && confirmed!=prior && next==previous,"same-image retry changed result or used old pixels");
                }
                void Reroll(Exposure old,int expected) {
                    string prior=rollId;
                    NewRoll();
                    string requested=rollId;
                    count.Value=expected;
                    Require(requested!=prior && burst.Armed && shown==null && !locked,"manual rearm");
                    for(int i=0;i<4;i++) {
                        Poll(old,"waiting-for-change");
                        Require(rollId==requested && burst.Armed && shown==null && !burst.Reading,
                            "same scene was read after New roll");
                    }
                    Log($"New roll at count {expected} ignored four old frames");
                }
                void Release(Exposure replacement) {
                    var prior=shown;
                    string id=rollId;
                    Require(prior!=null && !locked,"release without an automatic result");
                    int attempts=0;
                    while(shown==prior && attempts<3) {
                        Poll(replacement,"motion");
                        attempts++;
                    }
                    Log($"Motion into {replacement.Name} cleared prior decision after {attempts} poll(s)");
                    Require(shown==null && burst.Moved && rollId!=id && confirmed==null,"motion failed to release");
                }

                try {
                    Begin(demoTray);
                    string first=Settle(startup,"demo");
                    Require(locked && shown.Total==40,"startup demo should lock");
                    Hold(startup,ten);
                    Retry(startup,first);
                    lockOnRead.Checked=false; // the real control clears a hard lock
                    Require(!locked && shown==null,"switching to automatic");
                    Settle(startup,"demo-auto");
                    Hold(startup,ten);
                    Release(ten);
                    Settle(ten,"in-place");
                    Hold(ten,startup);
                    Release(startup);
                    Settle(startup,"demo-return");
                    lockOnRead.Checked=true;
                    Require(locked,"manual lock of the automatic decision");
                    Hold(startup,demoTray);

                    Begin(tray);
                    Poll(rolls[0].Half(tray),"arrival");
                    Settle(rolls[0],"throw");
                    Hold(rolls[0],rolls[2]);
                    Reroll(rolls[0],6);
                    Poll(tray,"removal");
                    Settle(rolls[2],"throw");
                    Hold(rolls[2],rolls[1]);
                    Reroll(rolls[2],12);
                    lockOnRead.Checked=false;
                    Poll(tray,"removal");
                    Settle(rolls[1],"throw");
                    Hold(rolls[1],rolls[3]);
                    Release(rolls[3]);
                    Settle(rolls[3],"throw");
                    Hold(rolls[3],tray);
                    Release(rolls[3].Half(tray));
                    Settle(tray,"empty");
                    Require(!shown.Total.HasValue && shown.Dice.Count==0,"empty tray showed dice");
                    Hold(tray,rolls[4]);

                    Reroll(tray,6);
                    // Interrupt a live analysis after settling, before it can vote.
                    for(int i=0;i<3;i++)Poll(rolls[0],"interrupted");
                    Require(burst.Reading && shown==null,"missing pending read before motion");
                    Poll(rolls[4],"interrupt");
                    Require(burst.Moved && !burst.Reading && shown==null,"pre-motion work was retained");
                    string final=Settle(rolls[4],"throw");
                    Hold(rolls[4],tray);
                    Retry(rolls[4],final);
                    Log($"Five Studio Dozen throws: {outcomes.Count(x=>x=="exact")} exact, "+
                        $"{outcomes.Count(x=>x=="wrong")} wrong, {outcomes.Count(x=>x=="withheld")} withheld.");
                    Log($"State checks passed. {calls} tick attempts, {fetched} exposures acquired.");
                } finally { Stop(); }
            }
        }
    }
}
