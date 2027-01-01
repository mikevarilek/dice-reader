using System;
using System.Drawing;
using System.Linq;
using System.IO;
using System.Web.Script.Serialization;
using Json = System.Collections.Generic.Dictionary<string,object>;
using System.Windows.Forms;

namespace Dice {
    sealed partial class ReaderForm {
        internal LabelSession CroppedLensFixture(Size sensor,Point offset,AngleGuide manual) {
            LabelSession labels=null;
            var crop=trayArea;
            var original=current.CaptureLens;
            var mode=new VideoMode {Width=sensor.Width,Height=sensor.Height};
            PressWithCamera(mode,0,()=>{
                try {
                    cameraSize=sensor;
                    trayArea=new Rectangle(offset,current.Full.Size);
                    if(manual!=null) {
                        current.CaptureLens=AngleGuide.Calibrated(sensor,1100,1100,990,540);
                        SetGuide(manual,GuideMethod.Measure);
                        ToggleAngles();
                    }
                    labels=PrepareLabels();
                } finally {
                    current.CaptureLens=original;
                    trayArea=crop;
                    guide=null;
                }
            });
            return labels;
        }
    }

    static partial class Check {
        static Json LensFile(LabelSession labels,string file) =>
            (Json)new JavaScriptSerializer().DeserializeObject(File.ReadAllText(Path.Combine(labels.Folder,file+".json")));
        static void CheckPinnedLens(LabelSession labels,Json data,AngleGuide expected) {
            var lens=(Json)data["camera_lens"];
            var read=(Json)((System.Collections.IList)data["predictions"])[0];
            Expect((string)lens["source"]=="driver_frame" &&
                   Math.Abs(Convert.ToDouble(lens["horizontal_fov_deg"])-expected.Horizontal)<.00001 &&
                   Math.Abs(Convert.ToDouble(read["view_angle_deg"])-expected.Angle(labels.Body,Point.Empty))<.00001,
                   "hidden guides save the chosen exposure's lens and prediction angle");
        }
        static void LensChecks(ReaderForm form) {
            var sensor=new Size(1920,1080);
            var offset=new Point(280,130);
            var missing=form.CroppedLensFixture(sensor,offset,null);
            var raw=(Json)new JavaScriptSerializer().DeserializeObject(missing.Snapshot.PredictionJson);
            Expect(raw["camera_lens"]==null && ((Json)((object[])raw["predictions"])[0])["view_angle_deg"]==null,
                   "unavailable driver calibration saves unknown angles without prompting");
            var manual=AngleGuide.Measured(sensor,100,50);
            var labels=form.CroppedLensFixture(sensor,offset,manual);
            var data=(Json)new JavaScriptSerializer().DeserializeObject(labels.Snapshot.PredictionJson);
            var lens=(Json)data["camera_lens"];
            Expect(form.ActiveGuide==null && (string)lens["source"]=="measured" &&
                   Math.Abs(Convert.ToDouble(lens["horizontal_fov_deg"])-90)<.0001 &&
                   Math.Abs(Convert.ToDouble(lens["vertical_fov_deg"])-manual.Vertical)<.0001 &&
                   Math.Abs(Convert.ToDouble(lens["diagonal_fov_deg"])-manual.Diagonal)<.0001 &&
                   Math.Abs(Convert.ToDouble(((object[])lens["focal_length_px"])[0])-960)<.0001 &&
                   Convert.ToDouble(((object[])lens["principal_point_px"])[1])==540,
                   "a hidden measured calibration overrides the driver and retains full-sensor geometry");
            var before=labels.Body;
            labels.Adjust(10,0,false);
            var after=labels.Body;
            labels.Add();
            while(!labels.Body.IsEmpty)labels.Skip();
            labels.Save();
            Expect(File.ReadAllText(Path.Combine(labels.Folder,"prediction.json"))==labels.Snapshot.PredictionJson,
                "saving keeps the original lens and prediction");
            var die=(Json)((object[])LensFile(labels,"annotation")["dice"])[0];
            Expect(before!=after && Math.Abs(Convert.ToDouble(die["view_angle_deg"])-manual.Angle(after,offset))<.00001 &&
                   Math.Abs(manual.Angle(before,offset)-manual.Angle(after,offset))>.01,
                   "confirmed angle uses the corrected box and the original tray offset");
        }

        static void AngleChecks(ReaderForm form,Action<string> screen,Action<Keys> press) {
            var sensor=new Size(1920,1080);
            var full=new RectangleF(0,0,1920,1080);
            var lens=AngleGuide.FromField(sensor,90,false);
            var edge=new Rectangle(1910,530,20,20);
            var center=new Rectangle(950,530,20,20);
            Expect(lens.Angle(center,Point.Empty)==0 && Math.Abs(lens.Angle(edge,Point.Empty)-45)<.001,
                   "center and side angles use the full horizontal field");
            var diagonal=AngleGuide.FromField(sensor,90,true);
            Expect(Math.Abs(diagonal.Angle(new Rectangle(1910,1070,20,20),Point.Empty)-45)<.001,
                   "diagonal field reaches the corners");
            Expect(AngleGuide.Measured(sensor,100,50).Horizontal==AngleGuide.Measured(sensor,50,25).Horizontal,
                   "moving closer with unchanged optics preserves the circle");
            var ring=lens.Ring(10,Point.Empty,full,1);
            Expect(Math.Abs(ring.Width-338.55)<.1 && ring.Width==ring.Height,"ten degree circle");
            var zoom=AngleGuide.FromField(new Size(3840,2160),90,false);
            Expect(zoom.Ring(10,Point.Empty,full,.5f)==ring,"same FOV at 4K and 1080p");
            var shifted=AngleGuide.Calibrated(sensor,980,990,900,490);
            var offset=new Point(600,300);
            var crop=shifted.Ring(20,offset,new RectangleF(12,50,320,240),.5f);
            Expect(Math.Abs(crop.X+crop.Width/2-162)<.001 && Math.Abs(crop.Y+crop.Height/2-145)<.001 &&
                shifted.Angle(new Rectangle(290,180,20,20),offset)==0,"optical center survives crop and letterbox");
            Expect(AngleGuide.FromField(sensor,0,false)==null && AngleGuide.Measured(sensor,100,0)==null &&
                AngleGuide.Calibrated(sensor,float.NaN,900,960,540)==null,"reject invalid lens metadata");
            Expect(Math.Abs(diagonal.Diagonal-90)<.001,"diagonal angle recovered from calibration");
            byte[] Reply(uint size,uint x,uint y=0) {
                var bytes=new byte[size];
                bytes[0]=1;
                BitConverter.GetBytes(uint.MaxValue).CopyTo(bytes,4);
                BitConverter.GetBytes(size).CopyTo(bytes,8);
                BitConverter.GetBytes(x).CopyTo(bytes,32);
                BitConverter.GetBytes(y).CopyTo(bytes,36);
                return bytes;
            }
            int requests=0;
            byte[] Read(uint id,uint size) {requests++;return Reply(size,90);}
            var found=DriverLens.Find(sensor,shifted,()=>lens,Read,out bool estimate);
            Expect(found==shifted && !estimate && requests==0,"frame calibration wins over format and device");
            found=DriverLens.Find(sensor,zoom,()=>lens,Read,out estimate);
            Expect(found==lens && requests==0 && !estimate,"wrong-sized frame falls back to active format");
            found=DriverLens.Find(sensor,null,()=>throw new Exception(),Read,out estimate);
            Expect(estimate && found.Source=="driver_diagonal_estimate" && requests==1 && Math.Abs(found.Diagonal-90)<.001,"format failure falls back to current diagonal");
            found=DriverLens.Find(sensor,null,()=>null,(id,size)=>id==46?new byte[2]:Reply(size,18,12),out estimate);
            Expect(estimate && found.Source=="driver_35mm_estimate" && Math.Abs(found.Horizontal-90)<.001,"legacy focal lengths work after a truncated response");
            found=DriverLens.Find(sensor,null,()=>zoom,(id,size)=>id==46?Reply(size,180):throw new Exception(),out estimate);
            Expect(found==null && !estimate,"invalid angles and unsupported controls leave the manual option");
            Expect(form.ActiveGuide==null,"angle guides are opt-in");
            var before=form.DisplayedRoll;
            var picture=form.Controls.OfType<PictureBox>().Single().Image;
            void SaveDialog(Form dialog,string name) {
                using(var bitmap=new Bitmap(dialog.Width,dialog.Height)) {
                    dialog.DrawToBitmap(bitmap,new Rectangle(Point.Empty,bitmap.Size));
                    bitmap.Save("out/evaluations/capture/"+name+".png",System.Drawing.Imaging.ImageFormat.Png);
                }
            }
            bool ready=false;
            Button Action(Form dialog,string text)=>dialog.Controls.OfType<Button>().Single(b=>b.Text==text);
            form.ConfigureAngles(dialog=>dialog.Shown+=(sender,args)=>{
                try {
                    var entry=dialog.Controls.OfType<TextBox>().Where(t=>t.Visible).OrderBy(b=>b.Left).ToArray();
                    var apply=(Button)dialog.AcceptButton;
                    if(apply.Enabled || entry.Length!=2 || Action(dialog,"Use camera").Visible)return;
                    SaveDialog(dialog,"guide-settings");
                    entry[0].Text="100";
                    if(apply.Enabled)return;
                    entry[1].Text="50";
                    if(!apply.Enabled)return;
                    Action(dialog,"Enter a known angle").PerformClick();
                    if(apply.Enabled)return;
                    dialog.Controls.OfType<TextBox>().Single(t=>t.Visible).Text="90";
                    if(!apply.Enabled)return;
                    Action(dialog,"Measure instead").PerformClick();
                    if(!apply.Enabled || entry[0].Text!="100")return;
                    Action(dialog,"Enter a known angle").PerformClick();
                    ready=apply.Enabled;
                } finally { dialog.DialogResult=ready?DialogResult.OK:DialogResult.Cancel; }
            },testLens:()=>null);
            Expect(ready && form.ActiveGuide!=null,"manual guide works without device metadata");
            screen("angle-guides");
            press(Keys.G);
            Expect(form.ActiveGuide==null,"G hides guide");
            press(Keys.G);
            Expect(form.ActiveGuide!=null && form.DisplayedRoll==before &&
                form.Controls.OfType<PictureBox>().Single().Image==picture,"guide preserves photo and predictions");
            form.Demo(true);
            Expect(form.ActiveGuide==null,"another image cannot inherit calibration");
            Size frameSize=form.Controls.OfType<PictureBox>().Single().Image.Size;
            var supplied=AngleGuide.FromField(frameSize,78,true);
            ready=false;
            form.ConfigureAngles(dialog=>dialog.Shown+=(sender,args)=>{
                try {
                    if(!((Button)dialog.AcceptButton).Enabled || dialog.Controls.OfType<TextBox>().Any(t=>t.Visible))return;
                    SaveDialog(dialog,"guide-auto");
                    Action(dialog,"Enter a known angle").PerformClick();
                    var degrees=dialog.Controls.OfType<TextBox>().Single(t=>t.Visible);
                    if(degrees.Text!="78")return;
                    dialog.Controls.OfType<ComboBox>().Single().SelectedIndex=1;
                    if(Math.Abs(double.Parse(degrees.Text)-supplied.Horizontal)>.01)return;
                    Action(dialog,"Use camera").PerformClick();
                    ready=true;
                } finally {dialog.DialogResult=ready?DialogResult.OK:DialogResult.Cancel;}
            },testLens:()=>supplied);
            Expect(ready && form.ActiveGuide==supplied,"camera setup needs no entry and prefills both manual angles");
            form.Demo(true);
            form.ConfigureAngles(dialog=>dialog.Shown+=(s,e)=>dialog.DialogResult=DialogResult.Cancel,true,()=>supplied);
            Expect(form.ActiveGuide==supplied,"first shortcut uses available calibration without prompting");
            foreach(bool typing in new[]{false,true}) {
                form.Demo(true);
                int probes=0;
                ready=false;
                using(var check=new Timer {Interval=100}) {
                    form.ConfigureAngles(dialog=>dialog.Shown+=(sender,args)=>{
                        var width=dialog.Controls.OfType<TextBox>().First(t=>t.Visible);
                        if(typing)width.Text="72";
                        int timeout=30;
                        check.Tick+=(s,e)=>{
                            if(--timeout>0 && probes<2)return;
                            check.Stop();
                            ready=typing ? width.Visible && width.Text=="72" && Action(dialog,"Use camera").Visible :
                                !width.Visible && ((Button)dialog.AcceptButton).Enabled;
                            dialog.DialogResult=ready && !typing?DialogResult.OK:DialogResult.Cancel;
                        };
                        check.Start();
                    },testLens:()=>++probes==1?null:supplied);
                }
                Expect(ready && (typing?form.ActiveGuide==null:form.ActiveGuide==supplied),
                       "late lens information respects user input, typing "+typing);
            }
        }
    }
}
