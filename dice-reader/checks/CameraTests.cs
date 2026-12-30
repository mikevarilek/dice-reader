using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Imaging;
using System.Linq;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace Dice {
    static partial class Check {
        static VideoMode Mode(int w,int h,uint rate,string stream="Preview") {
            return new VideoMode{Width=w,Height=h,Numerator=rate,Denominator=1,Codec="MJPG",Stream=stream};
        }
        sealed class CameraDouble : ICameraSettings {
            public VideoMode[] Modes {get;}={Mode(3840,2160,30,"Record"),Mode(1280,720,30)};
            public VideoMode Active {get;private set;}
            public bool Streaming => true;
            public bool Refuse,Auto=true,NoControls;
            public double Time=8;
            public int Writes;
            readonly Frame sample=Frame.Load("out/DiceReader/sample/roll.png");
            public CameraDouble() { Active=Modes[1]; }
            public Task Switch(VideoMode requested) {
                if(Refuse) throw new InvalidOperationException("Unsupported mode");
                Active=requested;
                return Task.CompletedTask;
            }
            public List<CameraAdjustment> Adjustments() {
                var items=new List<CameraAdjustment>();
                if(NoControls) return items;
                items.Add(new CameraAdjustment{Name="Exposure (ms)",Min=.125,Max=125,Value=Time,
                    Step=.125,Automatic=Auto,LogScale=true,Write=(n,a)=>{
                        Time=n;Auto=a;Writes++;
                        return Task.CompletedTask;
                    }});
                foreach(string name in new[]{"Focus","White balance","Brightness","Contrast","Zoom","Backlight","Hue","Pan","Tilt"})
                    items.Add(new CameraAdjustment{Name=name,Min=0,Max=100,Step=1,Value=45,
                        Automatic=name=="Focus" || name=="White balance"?(bool?)true:null,
                        Write=(v,a)=>throw new InvalidOperationException("Driver refused this value")});
                return items;
            }
            Frame generated;
            public Frame Latest() {
                if(generated==null || generated.W!=Active.Width || generated.H!=Active.Height)
                    generated=sample.Sample(sample.Full,Active.Width,Active.Height);
                return generated;
            }
        }

        static void CameraChecks() {
            var hd=Mode(1280,720,30);
            var uhd=Mode(3840,2160,30,"Record");
            var slow=Mode(4096,2160,5);
            var sorted=VideoMode.Order(new[]{hd,slow,uhd,Mode(3840,2160,60),hd},null);
            Expect(sorted[0]==uhd && sorted.Length==4,"4K from recording stream, unique modes");
            Expect(sorted.Contains(slow),"low rate modes available");
            Expect(VideoMode.Order(sorted,hd.Key)[0]==hd,"per-camera format override");
            Expect(VideoMode.Order(sorted,"missing")[0]==uhd,"missing saved mode");
            Expect(VideoMode.Startup(sorted).Contains(hd),"lower resolution fallback");
            var recordOnly=Mode(1920,1080,30,"Record");
            Expect(VideoMode.Startup(new[]{uhd,sorted[1],recordOnly}).Contains(recordOnly),"record-only fallback");
            var negative=new CameraAdjustment{Min=-13,Max=-1,Step=1};
            Expect(negative.Snap(-5.2)==-5 && negative.Snap(-16)==-13 && negative.FromSlider(1000)==-1,"negative exposure range");
            var cam=new CameraDouble();
            var exp=cam.Adjustments()[0];
            Expect(exp.FromSlider(0)==.125 && exp.FromSlider(1000)==125 && exp.FromSlider(500)<5,"exposure scale");

            using(var ui=new CameraDialog(cam)) {
                ui.StartPosition=FormStartPosition.Manual;ui.ShowInTaskbar=false;
                ui.Location=new Point(-10000,-10000);ui.Show();Application.DoEvents();
                var modes=ui.Controls.OfType<ComboBox>().Single();
                var panel=ui.Controls.OfType<Panel>().Single();
                var auto=panel.Controls.OfType<CheckBox>().First();
                var number=panel.Controls.OfType<NumericUpDown>().First();
                Expect(!number.Enabled && auto.Checked && cam.Writes==0,"no writes on open");
                auto.Checked=false;
                Expect(number.Enabled,"manual exposure enabled");
                number.Value=4.07m;
                modes.SelectedIndex=0;
                ui.ApplyChanges().GetAwaiter().GetResult();
                Expect(ui.Changed && cam.Active.Width==3840 && !cam.Auto && cam.Time==4.125 && cam.Writes==1,
                    "4K and exposure applied together");
                // Drive a preview tick to verify the arrived resolution, not just the dropdown.
                var wait=System.Diagnostics.Stopwatch.StartNew();
                while(wait.ElapsedMilliseconds<1600 && !ui.Controls.OfType<Label>().Any(l=>l.Text.Contains("3840 x 2160"))) {
                    Application.DoEvents();System.Threading.Thread.Sleep(10);
                }
                Expect(ui.Controls.OfType<Label>().Any(l=>l.Text.Contains("3840 x 2160")),"received frame dimensions");
                ui.Text="Camera settings    /    Simulated controls and synthetic preview";
                using(var bmp=new Bitmap(ui.Width,ui.Height)) {
                    ui.DrawToBitmap(bmp,new Rectangle(Point.Empty,bmp.Size));
                    bmp.Save("out/evaluations/desktop/camera-settings.png",ImageFormat.Png);
                }
                panel.Controls.OfType<CheckBox>().First().Checked=true;
                ui.ApplyChanges().GetAwaiter().GetResult();
                Expect(cam.Auto && cam.Writes==2,"restore auto");
                cam.Refuse=true;
                modes.SelectedIndex=1;
                ui.ApplyChanges().GetAwaiter().GetResult();
                Expect(modes.SelectedItem==cam.Active && cam.Active.Width==3840 && cam.Writes==2,"rejected mode reset");
                panel.Controls.OfType<NumericUpDown>().Single(n=>n.AccessibleName=="Brightness value").Value=32;
                ui.ApplyChanges().GetAwaiter().GetResult();
                Expect(ui.Controls.OfType<Label>().Any(l=>l.Text.Contains("Driver refused")),"driver refusal shown");
                ui.Close();
            }
            cam.NoControls=true;
            using(var ui=new CameraDialog(cam))
                Expect(ui.Controls.OfType<Panel>().Single().Controls.OfType<NumericUpDown>().Count()==0,"no invented controls");
        }
    }
}
