using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;
using System.Windows.Forms;

namespace Dice {
    sealed partial class ReaderForm {
        internal bool AreaReset(Frame original,Rectangle bounds) {
            SetArea(bounds,original.Full.Size);
            var region=CameraView(original);
            empty=region;
            bool inside=region.Full.Size==bounds.Size && chooseArea.Text=="Full frame";
            var resized=CameraView(new Frame(640,480,new byte[640*480*4]));
            return inside && resized.W==640 && empty==null && trayArea.IsEmpty && chooseArea.Text=="Tray area";
        }
    }
    static partial class Check {
        static Frame Embed(Frame src,Rectangle target,byte outside) {
            var buf=new byte[3840*2160*4];
            if(outside!=0)for(int i=0;i<buf.Length;i++)buf[i]=outside;
            for(int i=0;i<src.H;i++)
                Buffer.BlockCopy(src.Data,i*4*src.W,buf,4*((target.Y+i)*3840+target.X),4*src.W);
            return new Frame(3840,2160,buf);
        }

        static void AreaTests(ReaderForm ui) {
            var roll=Frame.Load("out/DiceReader/sample/mixed.png");
            var empty=Frame.Load("out/DiceReader/sample/mixed-empty.png");
            var bounds=new Rectangle(1573,836,roll.W,roll.H);
            var full=Embed(roll,bounds,0);
            var cropped=TrayArea.Extract(full,bounds);
            Expect(roll.Data.SequenceEqual(cropped.Data),"preserve every native tray pixel at 4K");
            Expect(TrayArea.Extract(full,Rectangle.Empty)==full && TrayArea.Extract(full,full.Full)==full,
                "uncropped camera bypass");
            bool rejected=false;
            try {TrayArea.Extract(full,new Rectangle(3600,0,320,240));}
            catch(ArgumentException){rejected=true;}
            Expect(rejected,"area outside the sensor");
            using(var reader=new PolyReader("out/DiceReader")) {
                var blank=TrayArea.Extract(Embed(empty,bounds,255),bounds);
                var result=Tray.Analyze(cropped,blank,6,reader.Predict);
                Expect(result.Total==40 && result.Dice.All(d=>cropped.Full.Contains(d.Box)),
                    "4K area ignores changed surroundings");
                var motion=new Burst();
                for(int i=0;i<5;i++)if(motion.Ready(cropped,i*110))motion.Confirm(result,cropped);
                var changed=TrayArea.Extract(Embed(roll,bounds,255),bounds);
                Expect(motion.Ready(changed,550) && motion.Decision==result,"outside motion cannot restart reading");
            }
            using(var form=new TrayArea(roll)) {
                form.ShowInTaskbar=false;form.StartPosition=FormStartPosition.Manual;
                form.Location=new Point(-10000,-10000);form.Show();Application.DoEvents();
                var button=form.Controls.OfType<Button>().Single(b=>b.Text=="Use area");
                Expect(!button.Enabled,"area requires a selection");
                form.SelectArea(new Point(414,237),new Point(431,255));
                Expect(!button.Enabled,"reject a tiny selection");
                form.SelectArea(new Point(824,474),Point.Empty);
                Expect(button.Enabled && form.Selected==roll.Full,"reversed drag respects pillarboxing");
                form.SelectArea(new Point(87,36),new Point(719,442));
                using(var bmp=new Bitmap(form.Width,form.Height)) {
                    form.DrawToBitmap(bmp,new Rectangle(Point.Empty,bmp.Size));
                    bmp.Save("out/evaluations/desktop/tray-area.png",ImageFormat.Png);
                }
                Expect(button.Enabled && form.Selected.Width<roll.W && form.Selected.Height<roll.H,
                    "usable native selection");
            }
            Expect(ui.AreaReset(full,bounds),"resolution change drops area and reference");
        }
    }
}
