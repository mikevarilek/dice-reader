using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;
using System.Threading;
using System.Windows.Forms;

namespace Dice {
    // These controls and deterministic seeds exist only in the checks build.
    sealed partial class ReaderForm {
        internal sealed partial class LabDialog {
            internal LabDialog(string folder,PolyReader model,int seed):this(folder,model) {
                rng=new Random(seed);
            }

            void WaitForLab() {
                var watch=Stopwatch.StartNew();
                while(working) {
                    Application.DoEvents();
                    if(watch.ElapsedMilliseconds>45000)throw new TimeoutException("Roll lab did not finish.");
                    Thread.Sleep(5);
                }
                Check.LabAssert(report!=null && error==null,"simulation returned a report");
            }

            void Screenshot(string path) {
                using(var bmp=new Bitmap(Width,Height)) {
                    DrawToBitmap(bmp,new Rectangle(Point.Empty,bmp.Size));
                    bmp.Save(path,ImageFormat.Png);
                }
            }
            void CheckLabels() {
                foreach(var label in new[]{selectionNote,selectionStatus,selectedDie,summary,subtitle,footnote,dimensions,cameraLabel}) {
                    var extent=TextRenderer.MeasureText(label.Text,label.Font,new Size(label.Width,1000),TextFormatFlags.WordBreak);
                    Check.LabAssert(extent.Height<=label.Height && extent.Width<=label.Width,
                        "clipped text in "+label.Text);
                }
                Check.LabAssert(test.Right<=cameraLabel.Left && cameraLabel.Right<=preset.Left &&
                    preset.Right<=half.Left && half.Right<=boxes.Left && preset.Items.Cast<string>().All(text=>
                    TextRenderer.MeasureText(text,preset.Font).Width+SystemInformation.VerticalScrollBarWidth+6<=preset.Width),
                    "camera selector fits");
            }

            void CheckCamera(string output) {
                var original=scene;
                int index=selected;
                foreach(var camera in new[]{LabCamera.SoftFocus,LabCamera.LightShift,LabCamera.Clean}) {
                    preset.SelectedIndex=(int)camera;
                    Check.LabAssert(working && !preset.Enabled && !half.Enabled,"one read per preset change");
                    WaitForLab();
                    Check.LabAssert(scene==original && selected==index && report.Camera==camera &&
                        report.Image.W==scene.Image.W && report.TrueTotal==scene.Dice.Sum(d=>d.Face.value) &&
                        report.Rows.Take(scene.Dice.Length).Select(row=>row.Actual).SequenceEqual(scene.Dice),
                        "presets preserve the same roll and selected die");
                    Check.LabAssert(ReferenceEquals(report.Image,scene.Image)==(camera==LabCamera.Clean),
                        "return to the unaltered source");
                    CheckLabels();
                    if(camera!=LabCamera.Clean)Screenshot(Path.Combine(output,camera+".png"));
                }
            }

            void CheckVerdicts() {
                var original=report;
                var fake=new Roll();
                foreach(var pose in scene.Dice)
                    fake.Dice.Add(new Read{Box=pose.Box,Sides=pose.Face.sides,Guess=pose.Face.value,Accepted=true});
                var mistaken=fake.Dice[2];
                mistaken.Sides=20; // d8 and d20, same digit and total
                ShowReport(new LabReport(scene.Image,scene.Dice,fake,10),2);
                Check.LabAssert(selectionStatus.Text=="Wrong type" && actualTotal.Text==readerTotal.Text &&
                    summary.Text.Contains("Same sum") && !report.Exact,"wrong type with equal sum is visible");
                CheckLabels();
                mistaken.Accepted=false;
                mistaken.Reason="Move the camera closer";
                ShowReport(new LabReport(scene.Image,scene.Dice,fake,10),2);
                Check.LabAssert(readerTotal.Text=="–" && selectionStatus.Text=="No decision",
                    "withheld result suppresses total");
                CheckLabels();
                fake.Dice.RemoveAt(2);
                fake.Dice.Add(new Read{Box=new Rectangle(0,0,18,18)});
                ShowReport(new LabReport(scene.Image,scene.Dice,fake,10),2);
                Check.LabAssert(selectionStatus.Text=="Missed die","missing location");
                CheckLabels();
                SelectRow(6);
                Check.LabAssert(selectionStatus.Text=="Extra box" && !setFace.Enabled,"extra detection is not editable");
                CheckLabels();
                ShowReport(original,0);
            }
            void CheckBatch(string output) {
                preset.SelectedIndex=(int)LabCamera.SoftFocus;
                WaitForLab();
                SetCounts(new[]{0,0,2,1,0,0});
                finish.SelectedIndex=lab.Names.Length;
                test.PerformClick();
                Check.LabAssert(testing && !roll.Enabled && test.Enabled && !preset.Enabled && !half.Enabled,
                    "batch has a cancel button and fixed camera settings");
                test.PerformClick();
                WaitForLab();
                Check.LabAssert(Reviewing && trials.Count==1 && report.Count==3 && !after.Enabled &&
                    report.Camera==LabCamera.SoftFocus && report.Image.W==600 && !preset.Enabled,
                    "cancel keeps only the in-flight result");
                test.PerformClick();
                Check.LabAssert(!Reviewing && trials.Count==0 && !navigation.Visible && preset.Enabled,
                    "exit test clears history");
                var stopped=scene;
                preset.SelectedIndex=(int)LabCamera.Clean;
                WaitForLab();
                Check.LabAssert(scene==stopped && report.Camera==LabCamera.Clean && report.Image.W==600,
                    "change camera after a batch without rerolling");
                test.PerformClick();
                WaitForLab();
                Check.LabAssert(Reviewing && trials.Count==20 && picker.Items.Count==20 &&
                    trials.All(t=>t.Report.Image.W==600 &&
                        t.Scene.Dice.Select(d=>d.Face.sides).SequenceEqual(new[]{8,8,10}) &&
                        t.Scene.Dice.All(d=>d.Face.Finish==lab.Names.Length-1)),"batch preserves settings");
                int good=trials.Count(t=>t.Report.Exact);
                int held=trials.Count(t=>t.Report.Reader.Total==null);
                int bad=20-good-held;
                Check.LabAssert(exact.Text==good+" exact" && wrong.Text==bad+" wrong" &&
                    withheld.Text==held+" withheld" && !setFace.Enabled,"batch counters and read-only inspection");
                int start=picker.SelectedIndex;
                Check.LabAssert(bad>0?!report.Exact && report.Reader.Total.HasValue:
                    held>0?report.Reader.Total==null:report.Exact,"open the first problem");
                CheckLabels();
                Screenshot(Path.Combine(output,"batch.png"));
                var saved=report;
                after.PerformClick();
                Check.LabAssert(picker.SelectedIndex==(start+1)%20 && report==trials[picker.SelectedIndex].Report,
                    "next roll uses stored result");
                before.PerformClick();
                Check.LabAssert(report==saved && scene==trials[start].Scene,"back preserves exact frames and decisions");
                if(issue.Enabled) {
                    issue.PerformClick();
                    Check.LabAssert(!report.Exact && report!=saved,"jump to the next problem");
                }
                test.PerformClick();
                Check.LabAssert(!Reviewing && !navigation.Visible && retry.Enabled && setFace.Enabled,
                    "exit test restores controls");
            }
            internal void Exercise(string output) {
                WaitForLab();
                Check.LabAssert(scene.Dice.Select(d=>d.Face.sides).SequenceEqual(Personal.Types),"one of each on open");
                Check.LabAssert(report.Count==6 && ReferenceEquals(report.Image,scene.Image),"full resolution on open");
                SelectRow(0);
                CheckLabels();
                Screenshot(Path.Combine(output,"lab.png"));
                CheckVerdicts();
                SelectRow(3);
                PopulateFaces();
                Check.LabAssert(faceMenu.Items.Count==10 && faceMenu.Items[9].Text=="0  (scores 10)",
                    "d10 menu uses printed zero");
                if(scene.Dice[3].Face.value==10) {
                    faceMenu.Items[0].PerformClick();
                    WaitForLab();
                    PopulateFaces();
                }
                var previous=scene;
                faceMenu.Items[9].PerformClick();
                WaitForLab();
                Check.LabAssert(selected==3 && scene.Dice[3].Face.value==10 &&
                    scene.Dice.Where((d,i)=>i!=3).SequenceEqual(previous.Dice.Where((d,i)=>i!=3)),
                    "set a specific result without moving other dice");
                var p=previous.Dice[3];
                bool changed=false;
                for(int y=0;y<scene.Image.H;y++)for(int x=0;x<scene.Image.W;x++) {
                    int offset=4*(x+y*scene.Image.W);
                    for(int c=0;c<3;c++)if(scene.Image.Data[offset+c]!=previous.Image.Data[offset+c]) {
                        changed=true;
                        Check.LabAssert(Math.Abs(x-p.X)<p.Reach+1 && Math.Abs(y-p.Y)<p.Reach+1,
                            "face edit changed unrelated pixels");
                    }
                }
                Check.LabAssert(changed,"set face must change observed pixels");
                guides.Checked=true;
                CheckLabels();
                Screenshot(Path.Combine(output,"zero.png"));
                CheckCamera(output);
                var initial=report;
                clear.PerformClick();
                Check.LabAssert(!roll.Enabled && !retry.Enabled && !setFace.Enabled && counts.Sum()==0,
                    "empty selection disabled");
                for(int i=0;i<12;i++)plus[5].PerformClick();
                plus[0].PerformClick();
                Check.LabAssert(counts[5]==12 && counts.Sum()==12 && !retry.Enabled && report==initial,"limit and selection isolation");
                finish.SelectedIndex=1;
                roll.PerformClick();
                WaitForLab();
                var first=scene.Dice.Select(d=>d.Face).ToArray();
                Check.LabAssert(first.Length==12 && first.All(f=>f.sides==20 && f.Finish==0),"twelve of one type");
                Size=MinimumSize;
                var bounds=ScreenBox(report.Rows[11].Box);
                Pick(Point.Round(new PointF(bounds.Left+bounds.Width/2,bounds.Top+bounds.Height/2)));
                Check.LabAssert(selected==11 && !list.VerticalScroll.Visible,"all rows reachable at minimum size");
                Check.LabAssert(amounts[5].Width>=TextRenderer.MeasureText("12",amounts[5].Font).Width,
                    "two-digit counter fits");
                PopulateFaces();
                Check.LabAssert(faceMenu.Items.Count==20 && faceMenu.Items[19].Text=="20","all d20 values selectable");
                CheckLabels();
                guides.Checked=true;
                Screenshot(Path.Combine(output,"twelve.png"));
                var original=scene;
                half.Checked=true;WaitForLab();
                Check.LabAssert(ReferenceEquals(scene,original) && report.Image.W==600 && report.Image.H==400 &&
                    report.Camera==LabCamera.Clean &&
                    selected==11 && report.TrueTotal==first.Sum(f=>f.value),"same positions at half resolution");
                retry.PerformClick();WaitForLab();
                Check.LabAssert(first.SequenceEqual(scene.Dice.Select(d=>d.Face)) &&
                    !scene.Image.Data.SequenceEqual(original.Image.Data),"retry holds values but moves dice");
                if(lab.Names.Length>1) {
                    finish.SelectedIndex=2;
                    retry.PerformClick();WaitForLab();
                    Check.LabAssert(scene.Dice.All(d=>d.Face.Finish==1) &&
                        scene.Dice.Select(d=>d.Face.value).SequenceEqual(first.Select(f=>f.value)),"color retry");
                }
                each.PerformClick();
                Check.LabAssert(counts.All(c=>c==1) && !retry.Enabled,"one each preset");
                random.PerformClick();WaitForLab();
                Check.LabAssert(counts.Count(c=>c>0)>=2 && counts.Sum()==report.Count,"random mixed throw");
                CheckBatch(output);
                roll.PerformClick();
                Close();
                Check.LabAssert(closing && working,"close waits for CPU inference");
            }
        }

        internal void ExerciseLabDialog(string assets,string output) {
            var before=shown;
            var frame=current;
            var tray=empty;
            var id=rollId;
            var selectedMode=mode.SelectedIndex;
            var expected=count.Value;
            Check.LabAssert(Controls.OfType<Button>().Any(b=>b.Text=="Roll lab" && b.Enabled),"main window entry");
            Exception problem=null;
            using(var panel=new LabDialog(assets,mixed,412)) {
                panel.Location=new Point(-10000,-10000);
                panel.StartPosition=FormStartPosition.Manual;
                panel.Shown+=(o,e)=>panel.BeginInvoke(new Action(()=>{
                    try { panel.Exercise(output); }
                    catch(Exception ex) {problem=ex;panel.Close();}
                }));
                PresentRollLab(panel);
            }
            if(problem!=null)throw problem;
            Check.LabAssert(shown==before && frame==current && tray==empty && id==rollId &&
                mode.SelectedIndex==selectedMode && count.Value==expected,"reader state preserved");
            Check.LabAssert(!Directory.Exists(Local),"no profile, capture or training writes");
        }
    }

    static partial class Check {
        internal static void LabAssert(bool ok,string label) {
            if(!ok)throw new InvalidOperationException("Roll lab failed: "+label);
        }
        static void LabCameraChecks(RollLab lab) {
            // Neutral target with a sharp vertical boundary. The two simulated
            // frames should be noisy independently, with no geometric shift.
            const int w=192,h=96;
            var pixels=new byte[4*w*h];
            for(int i=0;i<w*h;i++) {
                byte level=(byte)(i%w<w/2?92:184);
                pixels[4*i]=pixels[4*i+1]=pixels[4*i+2]=level;
                pixels[4*i+3]=255;
            }
            var source=new Frame(w,h,pixels);
            var original=(byte[])pixels.Clone();
            Frame Capture(LabCamera option,bool empty=false,int seed=107) => LabSensor.Capture(source,option,seed,empty);
            var soft=Capture(LabCamera.SoftFocus);
            var reference=Capture(LabCamera.SoftFocus,true);
            var warm=Capture(LabCamera.LightShift);
            var neutral=Capture(LabCamera.LightShift,true);
            LabAssert(ReferenceEquals(Capture(LabCamera.Clean),source) && original.SequenceEqual(source.Data),
                "camera effects leave the original pixels intact");
            LabAssert(Capture(LabCamera.SoftFocus).Data.SequenceEqual(soft.Data) &&
                !Capture(LabCamera.SoftFocus,false,108).Data.SequenceEqual(soft.Data),
                "repeatable within one roll, different on the next");
            double Mean(Frame image,int x,int channel=1) =>
                Enumerable.Range(0,h).Average(y=>(double)image.Data[4*(y*w+x)+channel]);
            LabAssert(Mean(soft,95)>99 && Mean(soft,95)<137 && Mean(soft,96)>139 && Mean(soft,96)<176,
                "soft focus blurs both sides of the edge without shifting it");
            LabAssert(Mean(warm,164,2)-Mean(warm,164,0)>10 &&
                Math.Abs(Mean(neutral,164,2)-Mean(neutral,164,0))<3,
                "light change follows calibration");
            var offsets=Enumerable.Range(0,w*h).Where(i=>i%w<80).Select(i=>4*i+1).ToArray();
            var x0=offsets.Average(i=>(double)soft.Data[i]);
            var y0=offsets.Average(i=>(double)reference.Data[i]);
            double xx=0,yy=0,xy=0;
            foreach(int i in offsets) {
                double x=soft.Data[i]-x0,y=reference.Data[i]-y0;
                xx+=x*x;yy+=y*y;xy+=x*y;
            }
            LabAssert(xx>offsets.Length && yy>offsets.Length && Math.Abs(xy)<.25*Math.Sqrt(xx*yy),
                "independent sensor noise in the empty and roll frames");
            var rng=new Random(361);
            var faces=new[]{lab.Face(0,8,1),lab.Face(1,10,10)};
            var sample=lab.Compose(rng,faces);
            var edit=lab.SetFace(sample,0,4);
            LabAssert(edit.CaptureSeed==sample.CaptureSeed && sample.CaptureSeed!=lab.Compose(rng,faces).CaptureSeed,
                "a face edit preserves the sensor seed");
            var half=sample.Inputs(true,LabCamera.LightShift);
            var clean=sample.Inputs(true,LabCamera.Clean);
            LabAssert(half.Image.W==600 && half.Empty.H==400 && half.Empty.Full==half.Image.Full &&
                clean.Image.Data.SequenceEqual(sample.Image.Sample(sample.Image.Full,600,400).Data) &&
                clean.Empty.Data.SequenceEqual(sample.Empty.Sample(sample.Empty.Full,600,400).Data) &&
                !half.Empty.Data.SequenceEqual(clean.Empty.Data) && !half.Image.Data.SequenceEqual(clean.Image.Data),
                "camera transforms both frames, clean half size stays byte identical");
        }
        static void LabGeometry(RollLab lab) {
            LabCameraChecks(lab);
            var rng=new Random(6011);
            for(int sample=0;sample<144;sample++) {
                int count=1+sample%12;
                var faces=new LabFace[count];
                for(int i=0;i<count;i++) {
                    int n=Personal.Types[rng.Next(6)];
                    faces[i]=lab.Face(rng.Next(lab.Names.Length),n,rng.Next(1,n+1));
                }
                var poses=RollLab.Arrange(rng,faces);
                LabAssert(poses.Length==count,"layout lost dice");
                for(int i=0;i<count;i++) {
                    var p=poses[i];
                    LabAssert(ReferenceEquals(p.Face,faces[i]) && p.X-p.Reach>=0 && p.Y-p.Reach>=0 &&
                        p.X+p.Reach<=lab.Empty.W && p.Y+p.Reach<=lab.Empty.H,"cropped or mislabeled placement");
                    foreach(var q in p.Marks.SelectMany(m=>m))
                        LabAssert(p.Box.Contains(Point.Truncate(q)),"scoring mark outside die");
                    for(int j=0;j<i;j++) {
                        var b=poses[j];
                        double distance=Math.Sqrt((b.X-p.X)*(b.X-p.X)+(b.Y-p.Y)*(b.Y-p.Y));
                        LabAssert(!b.Box.IntersectsWith(p.Box) && distance>p.Reach+b.Radius &&
                            distance>b.Reach+p.Radius,"overlapping bodies or shadows on dice");
                    }
                }
            }

            var truth=new[]{new LabPose(lab.Face(0,4,2),200,200,0,1),
                            new LabPose(lab.Face(0,6,3),700,200,0,1)};
            Read Seen(int i,int n,int v) => new Read{Accepted=true,Sides=n,Guess=v,Box=truth[i].Box};
            LabReport Compare(params Read[] guesses) => new LabReport(lab.Empty,truth,new Roll{Dice=guesses.ToList()},0);
            LabAssert(Compare(Seen(1,6,3),Seen(0,4,2)).Exact,"order-independent spatial comparison");
            var swapped=Compare(Seen(0,4,3),Seen(1,6,2));
            LabAssert(swapped.TrueTotal==swapped.Reader.Total && !swapped.Exact && swapped.Correct==0,
                "same total but wrong dice");
            LabAssert(!Compare(Seen(0,6,2),Seen(1,6,3)).Exact,"correct value on wrong type");
            var uncertain=Seen(1,6,3);uncertain.Accepted=false;
            var check=Compare(Seen(0,4,2),uncertain);
            LabAssert(!check.Exact && !check.Reader.Total.HasValue && check.Rows[1].Verdict==LabVerdict.Check,
                "withheld candidate");
            var duplicate=Compare(Seen(0,4,2),Seen(0,6,3));
            LabAssert(!duplicate.Exact && duplicate.Rows.Count==3 && duplicate.Rows[1].Verdict==LabVerdict.Missed &&
                duplicate.Rows[2].Verdict==LabVerdict.Extra,"one box cannot count twice");
        }

        sealed class LabCounts {
            int count,found,type,joint,accepted,bad,extras,exact,wrong;
            readonly List<long> times=new List<long>();
            public void Add(LabReport report) {
                times.Add(report.Milliseconds);
                count+=report.Count;
                if(report.Exact)exact++;
                else if(report.Reader.Total.HasValue)wrong++;
                foreach(var r in report.Rows) {
                    if(r.Actual==null)extras++;
                    if(r.Seen==null)continue;
                    if(r.Actual!=null)found++;
                    if(r.Seen.Sides==r.Actual?.Face.sides) {
                        type++;
                        if(r.Seen.Guess==r.Actual.Face.value)joint++;
                    }
                    if(r.Seen.Accepted) {
                        accepted++;
                        if(r.Verdict!=LabVerdict.Match)bad++;
                    }
                }
            }
            public void Print(string size) {
                times.Sort();
                Console.WriteLine($"{size} | {count} dice, {found} matched, {extras} extra, {type} type, {joint} joint, {accepted} accepted, {bad} bad");
                Console.WriteLine($"{times.Count} rolls, {exact} exact, {wrong} wrong, {times.Count-exact-wrong} withheld, " +
                    $"analysis p50 {times[times.Count/2]} ms, p95 {times[(int)(times.Count*.95)]} ms");
            }
        }

        const int LabReplaySeed=107213;
        static IEnumerable<LabScene> LabReplayScenes(RollLab lab) {
            // Include every supplied rendering once, in a fixed random order.
            var rng=new Random(LabReplaySeed);
            var all=(from j in Enumerable.Range(0,lab.Names.Length)
                     from n in Personal.Types from v in Enumerable.Range(1,n)
                     orderby rng.Next() select lab.Face(j,n,v)).ToArray();
            for(int i=0;i<all.Length;i+=6)
                yield return lab.Compose(rng,all.Skip(i).Take(6).ToArray());
        }

        static void LabExamples(RollLab lab,PolyReader reader,string output) {
            // Full and half resolution are two views of the same rolls.
            var original=(byte[])lab.Empty.Data.Clone();
            var totals=new[]{new LabCounts(),new LabCounts()};
            using(var csv=new StreamWriter(Path.Combine(output,"results.csv"))) {
                csv.WriteLine("roll,width,slot,finish,type,value,truth_box,found_box,raw_type,raw_value,accepted,verdict,truth_total,reader_total,exact,ms");
                string Box(Rectangle r) => $"{r.X} {r.Y} {r.Width} {r.Height}";
                int roll=0;
                foreach(var scene in LabReplayScenes(lab)) {
                    for(int size=0;size<2;size++) {
                        var report=scene.Read(reader,size==1);
                        totals[size].Add(report);
                        int index=0;
                        foreach(var row in report.Rows) {
                            var f=row.Actual?.Face;
                            var seen=row.Seen;
                            csv.WriteLine(string.Join(",",roll,report.Image.W,++index,
                                f==null?"":lab.Names[f.Finish],f?.sides,f?.value,
                                f==null?"":Box(row.Actual.Box),seen==null?"":Box(seen.Box),
                                seen?.Sides,seen?.Guess,seen?.Accepted,row.Verdict,report.TrueTotal,
                                report.Reader.Total,report.Exact,report.Milliseconds));
                        }
                    }
                    roll++;
                }
            }
            LabAssert(lab.Empty.Data.SequenceEqual(original),"empty tray was modified");
            totals[0].Print("1200x800");totals[1].Print("600x400");
        }

        static void RollLabChecks(string folder="out/DiceReader/RollLab",string reports="out/rolllab-report") {
            Application.EnableVisualStyles();
            string output=Directory.CreateDirectory(reports).FullName;
            using(var ui=new ReaderForm("out/DiceReader/marks.onnx",Path.Combine(output,"scratch-"+Guid.NewGuid().ToString("N")))) {
                ui.ExerciseLabDialog(folder,output);
                ui.Close();
            }
            var lab=new RollLab(folder);
            LabGeometry(lab);
            using(var reader=new PolyReader("out/DiceReader"))LabExamples(lab,reader,output);
            Console.WriteLine("Roll lab passed. Synthetic demonstration assets only.");
        }
    }
}
