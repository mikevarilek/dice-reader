using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;
using System.Windows.Forms;
using System.Web.Script.Serialization;

namespace Dice {
    // The partial below is linked into Check.exe only. The production assembly
    // has no test handles, fixture answers or replay hooks from this file.
    sealed partial class ReaderForm {
        internal void ReplayPhoto(Frame image,Rectangle[] boxes) {
            Stop();
            demo=false;cropped=true;empty=null;
            updating=true;count.Value=boxes.Length;updating=false;
            ShowInput(image,"PHOTO");
            selections.AddRange(boxes);
            RefreshRead();
        }
        internal bool ToggleTeaching() {
            mode.SelectedIndex=2;
            bool active=teaching.Visible && !inspector.Visible && profileInfo.Visible;
            mode.SelectedIndex=0;
            return active && inspector.Visible && !teaching.Visible;
        }
        internal bool CheckDisconnect() {
            Disconnect("Camera stopped");
            return empty==null && current==null && confirmed==null && !teach.Enabled &&
                !locked && shown==null && source=="OFFLINE";
        }
        internal bool SourceGuard() {
            SourceControls(false);
            bool paused=!sidebar.Enabled && !canvas.Enabled && Controls.OfType<Button>().All(b=>!b.Enabled);
            SourceControls(true);
            return paused && sidebar.Enabled && canvas.Enabled && Controls.OfType<Button>().All(b=>b.Enabled);
        }
        internal bool SidebarFits() {
            var previous=Size;
            Size=MinimumSize;
            bool fits=chooseArea.Bottom<=sidebar.Height && inspector.Bottom<=chooseArea.Top &&
                teaching.Bottom<=chooseArea.Top && inspectionNotes.Bottom<=inspector.Height &&
                profileInfo.Bottom<=teaching.Height;
            Size=previous;
            return fits;
        }
        internal bool CheckAutoLock() {
            lockOnRead.Checked=false;
            burst.Reset();
            for(int i=0;i<5;i++)UpdateLiveResult(i*110);
            Frame before=current;
            if(confirmed==null || shown?.Total!=40)return false;
            var glare=new Frame(before.W,before.H,(byte[])before.Data.Clone());
            glare.Data[0]=255;
            ShowInput(glare,"LIVE");
            UpdateLiveResult(550);
            lockOnRead.Checked=true;
            return locked && current==before && shown?.Total==40;
        }
        internal void ReplayReview(Frame image,Rectangle box,string folder) {
            var timer=new Timer{Interval=100};
            timer.Tick+=(o,e)=>{
                var form=Application.OpenForms.Cast<Form>().FirstOrDefault(f=>f.Text.StartsWith("Frame saved locally"));
                if(form==null)return;
                timer.Stop();
                try {
                    using(var bmp=new Bitmap(form.Width,form.Height)) {
                        form.DrawToBitmap(bmp,new Rectangle(Point.Empty,bmp.Size));
                        bmp.Save("out/evaluations/desktop/labels-preview.png",ImageFormat.Png);
                    }
                    form.Controls.OfType<TextBox>().Single(t=>t.Multiline).Text="Replay example";
                    form.Controls.OfType<Button>().Single(b=>b.Text=="Save labels").PerformClick();
                } finally {form.Close();}
            };
            timer.Start();
            try { Review(image,folder,"sample-roll","frame",new[]{box}); }
            finally { timer.Dispose(); }
        }
    }

    static partial class Check {
        static void MixedDesktop(ReaderForm ui) {
            var sample=Frame.Load("out/DiceReader/sample/mixed.png");
            var roll=ui.DisplayedRoll;
            var answers=roll.Dice.OrderBy(d=>d.Sides).Select(d=>d.Guess).ToArray();
            Expect(roll.Total==40 && roll.Dice.Select(d=>d.Sides).OrderBy(d=>d).SequenceEqual(Personal.Types)
                && answers.SequenceEqual(new[]{3,3,3,4,7,20}),"mixed demo all types and values");
            var boxes=roll.Dice.Select(d=>d.Box).ToArray();
            ui.StartPosition=FormStartPosition.Manual;ui.Location=new Point(-10000,-10000);
            ui.ShowInTaskbar=false;ui.Show();Application.DoEvents();
            Expect(ui.SourceGuard(),"input sources cannot race camera startup");
            Expect(ui.SidebarFits(),"tray area and setup remain visible at minimum size");
            ui.TestCount(5);
            Expect(!ui.DisplayedTotal.HasValue,"no partial mixed sum");
            ui.TestCount(6);
            for(int i=0;i<5;i++)ui.UpdateLiveResult(i*110);
            Expect(ui.Locked && ui.DisplayedTotal==40,"mixed replay lock");
            var snapshot=ui.DisplayedRoll;
            for(int i=5;i<150;i++)ui.UpdateLiveResult(i*110);
            Expect(ReferenceEquals(ui.DisplayedRoll,snapshot) && ui.DisplayedTotal==40,"never reread locked mixed roll");
            ui.Demo(true);
            Expect(ui.CheckAutoLock(),"switching to locked restores the actual accepted pixels");
            ui.Demo(true,true);
            Expect(!ui.DisplayedTotal.HasValue && ui.DisplayedRoll.Dice.Count==6 &&
                ui.DisplayedRoll.Dice.Single(d=>!d.Accepted).Sides==4,"a single uncertain mark withholds the mixed demo");
            Expect(ui.DisplayedRoll.Dice.Any(d=>d.Sides==10 && d.Guess==10 && d.Evidence.Token==0 && d.Accepted),
                "printed zero in the demo scores ten");
            using(var bmp=new Bitmap(ui.Width,ui.Height)) {
                ui.DrawToBitmap(bmp,new Rectangle(Point.Empty,bmp.Size));
                bmp.Save("out/evaluations/desktop/review-preview.png",ImageFormat.Png);
            }
            ui.ReplayPhoto(sample,boxes);
            Expect(ui.DisplayedTotal==40 && !ui.Locked,"drawn boxes use the same CPU reader");
            Expect(ui.ToggleTeaching() && ui.DisplayedTotal==40,"personal panel and return to mixed");
            var folder=Directory.CreateDirectory(Path.Combine(fixtureRoot,"review")).FullName;
            ui.ReplayReview(sample,boxes[0],folder);
            var labels=new JavaScriptSerializer().Deserialize<ReviewLabels>(File.ReadAllText(Path.Combine(folder,"annotation.json")));
            Expect(labels.dice.Length==0 && !labels.empty && labels.actual=="Replay example",
                "suggested rectangles are never silently converted to truth");
            AreaTests(ui);
            Expect(ui.CheckDisconnect(),"disconnect clears source, references and captured results");
            ui.Hide();
        }
        public class ReviewLabels {
            public Observation[] dice {get;set;}
            public string actual {get;set;}
            public bool empty {get;set;}
        }
    }
}
