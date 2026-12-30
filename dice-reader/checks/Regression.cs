using System;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Web.Script.Serialization;
namespace Dice {
    static partial class Check {
        static int tests;
        static void Expect(bool condition,string name) {
            if(!condition) throw new Exception("Failed "+name);
            tests++;
        }
        public class Sample : Die {
            public string file {get;set;}
            public string style {get;set;}
        }
        static void Regression() {
            Rectangle box=new Rectangle(100,100,110,110);
            Roll Guess(int value) {
                return new Roll {Dice={new Read {Accepted=true,Sides=6,Box=box,Guess=value}}};
            }
            var r=Guess(5);
            r.Dice.Add(new Read{Accepted=false,Guess=3});
            Expect(!r.Total.HasValue,"partial total");
            Expect(new Roll().Total==null,"empty");
            var b=new Burst();
            var blank=new Frame(200,200,new byte[160000]);
            var bright=new Frame(200,200,Enumerable.Repeat((byte)200,160000).ToArray());
            Expect(!b.Ready(blank,100) && !b.Ready(blank,200) && b.Ready(blank,300),"settling");
            Expect(!b.Confirm(Guess(5)).Total.HasValue,"wrong first");
            Expect(!b.Confirm(Guess(2)).Total.HasValue && !b.Confirm(Guess(2)).Total.HasValue &&
                b.Confirm(Guess(2)).Total==2,"new consensus");
            Expect(!b.Ready(bright,400),"motion");
            Expect(!b.Ready(bright,500) && b.Ready(bright,600) && b.Confirm(Guess(2)).Total==null,"old cleared");
            Expect(b.Confirm(Guess(3)).Total==null && b.Confirm(Guess(3)).Total==null && b.Confirm(Guess(3)).Total==3,
                "same box reroll");
            Expect(!b.Ready(bright,1700) && b.Confirm(Guess(3)).Total==null,"stale");
            Expect(!b.Ready(bright,1700),"repeated timestamp");
            b.Arm(bright);
            for(int i=1;i<=8;i++) Expect(!b.Ready(bright,1800+i*110),"do not reacquire the old roll");
            Expect(!b.Ready(blank,2800) && !b.Ready(blank,2900) && b.Ready(blank,3000),"resume after motion");
            b.Reset();
            Expect(b.Confirm(Guess(3)).Total==null,"manual reset");
            Expect(!Tray.Analyze(blank,blank,1,(f,x)=>throw new Exception()).Total.HasValue,"empty reference");
            var sample=Frame.Load("out/DiceReader/sample/roll.png");
            var background=Frame.Load("out/DiceReader/sample/empty.png");
            using(var net=Open("out/marks.onnx")) {
                var classifier=new Numerals(net);
                Read Model(Frame f,Rectangle x)=>classifier.Predict(f,x);
                var demo=Tray.Analyze(sample,background,5,Model);
                Expect(demo.Dice.Count==5 && demo.Total==19,"demo");
                Expect(!Tray.Analyze(sample,background,4,Model).Total.HasValue,"count mismatch");
                Expect(!classifier.Predict(blank).Accepted,"blank crop");
                Expect(!Tray.Analyze(blank,background,1,Model).Total.HasValue,"dimension mismatch");
                // Replay actual tray pixels to verify a stable decision disappears on removal.
                b.Reset();Roll decision=null;
                for(int i=0;i<5;i++) if(b.Ready(sample,i*110)) decision=b.Confirm(Tray.Analyze(sample,background,5,Model));
                Expect(decision?.Total==19 && !b.Ready(background,550),"image replay");
                StabilityChecks(sample,background,Model);
            }

            var json=new JavaScriptSerializer();
            var root="../render-review/numbered-d6/";
            var views=File.ReadLines(root+"labels.jsonl").Select(line=>json.Deserialize<Sample>(line))
                .Where(d=>d.style=="ruby" && d.file.StartsWith("crops/mat_")).ToList();
            var profile=new Personal(new Example[0]);
            foreach(var d in views.Take(6)) {
                var frame=Frame.Load(root+d.file);
                profile=profile.Add(frame,d.Box,6,d.value,false);
                if(profile.Count<6) Expect(!profile.Predict(frame,d.Box).Accepted,"incomplete");
            }
            Expect(profile.Missing(6)==0 && profile.Undo().Missing(6)!=0,"undo");
            string path="out/profile-test.json";
            profile.Save(path);
            profile=Personal.Load(path);
            int got=0,errors=0;
            foreach(var d in views) {
                var result=profile.Predict(Frame.Load(root+d.file),d.Box);
                if(views.IndexOf(d)<6) Expect(result.Accepted && result.Guess==d.value,"saved example");
                else if(result.Accepted) {
                    if(result.Guess==d.value) got++; else errors++;
                }
            }
            Console.WriteLine($"Personal mode, one synthetic ruby die, provided boxes, 6 examples then 18 different views: {got} correct, {errors} incorrect, {18-got-errors} unresolved");
            var one=views.First();
            var image=Frame.Load(root+one.file);
            foreach(int sides in Personal.Types) {
                var incomplete=profile.Add(image,one.Box,sides,sides,sides==10);
                Expect(incomplete.Count==7,"supported type");
                bool failed=false;
                try {profile.Add(image,one.Box,sides,sides+1,false);}catch(ArgumentException){failed=true;}
                Expect(failed,"illegal value");
            }
            System.Windows.Forms.Application.EnableVisualStyles();
            SaveTests();
            using(var ui=new ReaderForm(Path.GetFullPath("out/DiceReader/marks.onnx"),
                Path.GetFullPath("out/profile-fixture-"+Guid.NewGuid().ToString("N")))) {
                MixedDesktop(ui);
                ui.Demo(false);
                Expect(ui.DisplayedTotal==19,"desktop sample");
                ui.TestCount(3);
                Expect(ui.DisplayedTotal==null,"desktop count blocks total");
                ui.TestCount(5);
                Expect(ui.DisplayedTotal==19,"desktop replay");
                StableDesktop(ui);
            }
            CameraChecks();
            DetectionChecks();
            MixedContractTests();
            SampleParity();
            Console.WriteLine(tests+" checks passed");
        }
    }
}
