using System;
using System.IO;
using System.Linq;
using System.Drawing;
using System.Windows.Forms;

namespace Dice {
    static class CaptureChecks {
        [STAThread]
        public static int Main() {
            Application.EnableVisualStyles();
            try {Check.CaptureSuite();return 0;}
            catch(Exception ex) {Console.Error.WriteLine(ex);return 1;}
        }
    }

    static partial class Check {
        internal static void CaptureSuite() {
            RunIsolated(()=>{
                var watch=new StillCapture(0);
                var f=new Frame(240,160,new byte[240*160*4]);
                var moved=new Frame(240,160,new byte[240*160*4]);
                for(int y=0;y<8;y++)for(int x=0;x<8;x++)moved.Data[(y*240+x)*4]=200;
                Expect(!watch.Ready(f,200) && !watch.Ready(f,799),"key bounce");
                for(int i=800;i<=1200;i+=100)Expect(!watch.Ready(f,i),"not settled");
                Expect(!watch.Ready(moved,1300),"shake resets wait");
                Expect(!watch.Ready(null,1800) && !watch.Ready(moved,1900),"driver stall");
                for(int i=2000;i<2400;i+=100)Expect(!watch.Ready(moved,i),"fresh views required");
                Expect(watch.Ready(moved,2400) && watch.Expired(8000) && !watch.Ready(moved,8100),"bounded wait");
                using(var form=new ReaderForm("out/capture/DiceReader/marks.onnx",fixtureRoot)) {
                    form.EnableCapture();
                    form.StartPosition=FormStartPosition.Manual;
                    form.Location=new Point(-10000,-10000);form.ShowInTaskbar=false;
                    form.Show();Application.DoEvents();
                    Expect(form.DisplayedTotal==40,"mixed startup");
                    var toggle=form.Controls.OfType<Button>().Single(b=>b.Text=="More tools");
                    var count=form.Controls.OfType<Panel>().SelectMany(p=>p.Controls.OfType<Panel>())
                        .Where(p=>p.Visible).SelectMany(p=>p.Controls.OfType<NumericUpDown>()).Single(n=>n.Visible);
                    Expect(count.Value==6,"compact count");
                    toggle.PerformClick();
                    Expect(toggle.Text=="Back" && count.Visible,"advanced count");
                    toggle.PerformClick();
                    Expect(count.Visible && form.DisplayedTotal==40,"return to compact tools");
                    var path=form.WriteLabelSnapshot(out LabelSession session);
                    Expect(session.Remaining==5 && session.Suggested && session.Score=="","six boxes without guesses");
                    using(var editor=new LabelWindow(session)) {
                        editor.StartPosition=FormStartPosition.Manual;
                        editor.Location=new Point(-10000,-10000);editor.ShowInTaskbar=false;
                        editor.Show();Application.DoEvents();
                        using(var b=new Bitmap(editor.Width,editor.Height)) {
                            editor.DrawToBitmap(b,new Rectangle(Point.Empty,b.Size));
                            b.Save("out/evaluations/capture/labels.png",System.Drawing.Imaging.ImageFormat.Png);
                        }
                        void Press(Keys key) {Expect(editor.HandleKey(key),key.ToString());}
                        Press(Keys.F4);Press(Keys.D0);Press(Keys.Enter);
                        Expect(session.Items[0].text=="0" && session.Items[0].value==10,"printed zero");
                        Press(Keys.Control|Keys.Z);Press(Keys.Control|Keys.Right);
                        Press(Keys.F6);Press(Keys.D2);Press(Keys.D0);Press(Keys.Enter);
                        Expect(session.Items[0].value==20 && session.Items[0].suggested,"edited proposal");
                        Press(Keys.F1);Press(Keys.D8);Press(Keys.Enter);
                        Expect(session.Items.Count==1,"reject impossible result");
                        Press(Keys.U);Press(Keys.Enter);
                        Expect(!session.Items[1].readable,"unreadable");
                        for(int i=0;i<4;i++)Press(Keys.Delete);
                        Press(Keys.A);Press(Keys.Shift|Keys.Down);Press(Keys.M);Press(Keys.F2);Press(Keys.D4);Press(Keys.Enter);
                        Expect(session.Items.Count==3 && !session.Items[2].suggested && session.Items[2].mark_xywh!=null,"missed die with scoring box");
                        Press(Keys.Control|Keys.S);
                        Expect(File.Exists(Path.Combine(path,"annotation.json")),"keyboard save");
                    }
                    form.WriteLabelSnapshot(out LabelSession other);
                    bool rejected=false;
                    try {other.Save();} catch(ArgumentException){rejected=true;}
                    Expect(rejected,"reject unfinished");
                    while(!other.Body.IsEmpty)other.Skip();
                    other.SetEmpty();other.Save();
                    Expect(other.Empty && other.Items.Count==0,"explicit empty");
                    form.Close();
                }
            });
            Console.WriteLine(tests+" capture checks passed");
        }
    }
}
