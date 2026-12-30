using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using DeviceInformation=Windows.Devices.Enumeration.DeviceInformation;

namespace Dice {
    // Exercise the production save path using only the bundled synthetic demo
    // and an isolated directory. No hardware or user profile is involved.
    static partial class Check {
        internal static void SaveTests() {
            string dir=Directory.CreateDirectory("out/save-tests-"+Guid.NewGuid().ToString("N")).FullName;
            string path=Path.Combine(dir,"set.json");
            File.WriteAllText(path,"[null]");
            File.WriteAllText(path+".bak","null");
            Expect(Personal.Recover(path,out string notice).Count==0 && notice!="",
                "two invalid profiles leave calibration empty without blocking the reader");
            var sig=new float[960];sig[0]=1;
            var good=new Personal(new[]{new Example{Sides=6,Value=1,Mark="1",Signature=sig}});
            File.Move(path+".bak",path+".bad-backup");
            good.Save(path+".bak");
            var backup=File.ReadAllText(path+".bak");
            string partial=Directory.CreateDirectory(Path.Combine(dir,"partial-package")).FullName;
            File.WriteAllText(Path.Combine(partial,"shape.onnx"),"incomplete package fixture");
            bool missing=false;
            try {using(var broken=new ReaderForm(Path.Combine(partial,"marks.onnx"),dir)) {}}
            catch(FileNotFoundException ex) {missing=ex.Message.Contains("guard.onnx");}
            Expect(missing,"partial mixed model package reports missing files before loading networks");
            using(var ui=new ReaderForm(Path.GetFullPath("out/DiceReader/marks.onnx"),dir)) {
                ui.StartPosition=FormStartPosition.Manual;ui.Location=new Point(-10000,-10000);
                ui.ShowInTaskbar=false;ui.Show();Application.DoEvents();
                ui.SaveChecks(Expect);
                ui.Close();
            }
            Expect(File.ReadAllText(path)=="[null]" && File.ReadAllText(path+".bak")==backup,
                "opening damaged profile leaves primary and backup untouched");
            good.Save(path);
            Expect(Personal.Load(path).Count==1 && File.ReadAllText(path+".bak")==backup &&
                File.ReadAllText(Directory.GetFiles(dir,"set.json.*.invalid").Single())=="[null]",
                "saving after recovery keeps the known good backup and archives corrupt bytes");
        }
    }

    sealed partial class ReaderForm {
        static Dictionary<string,object> PredictionAt(string dir) {
            return new JavaScriptSerializer().Deserialize<Dictionary<string,object>>(
                File.ReadAllText(Path.Combine(dir,"prediction.json")));
        }
        internal void SaveChecks(Action<bool,string> expect) {
            expect(profile.Count==1 && profileNotice!="" && shown!=null,
                "startup recovers backup and runs demo");
            lockOnRead.Checked=false;burst.Reset();
            for(int i=0;i<5;i++)UpdateLiveResult(i*110);
            var held=shown;var original=current;string roll=rollId;
            expect(confirmed==original && burst.Decision==held && held!=null,"prepare held save fixture");
            var disturbed=new Frame(original.W,original.H,(byte[])original.Data.Clone());
            disturbed.Data[0]^=255;
            ShowInput(disturbed,"LIVE");
            string block=Path.Combine(Local,"captures");
            File.WriteAllText(block,"simulate blocked output directory");
            string failure=null;
            Guard(()=>WriteSnapshot(out _,out _),error=>failure=error);
            expect(!string.IsNullOrEmpty(failure) && shown==held && confirmed==original && burst.Decision==held && rollId==roll,
                "save failure preserves held frame and roll");
            File.Move(block,block+".blocker");
            string folder=WriteSnapshot(out Frame saved,out string id);
            var data=PredictionAt(folder);
            expect(saved==original && Frame.Load(Path.Combine(folder,"frame.png")).Data[0]==original.Data[0]
                && File.Exists(Path.Combine(folder,"empty.png")) && !(bool)data["manual_boxes"]
                && (bool)data["confirmed_frame"] && (string)data["roll_id"]==roll && (string)data["frame_id"]==id,
                "retry stores the confirmed image instead of a temporary preview disturbance");
            lockOnRead.Checked=true;
            CheckFailedLookup(expect);
            CheckReviewRetry(saved,folder,id,expect);
            expect(locked && shown==held && current==original && confirmed==original && rollId==roll,
                "review errors and retry preserve locked roll and frame");
            expect(CheckDisconnect() && canvas.Image==null && burst.Decision==null,
                "disconnect clears locked result, held frame and preview");
            bool refused=false;
            try {WriteSnapshot(out _,out _);}catch(InvalidOperationException){refused=true;}
            expect(refused,"stale input cannot be saved after disconnect");
            var slow=new TaskCompletionSource<DeviceInformation[]>();
            var pending=EnsureCameras(()=>slow.Task);
            ReplayPhoto(original,held.Dice.Select(d=>d.Box).ToArray());
            var photoResult=shown;
            slow.SetException(new InvalidOperationException("late simulated failure"));
            Application.DoEvents();
            expect(pending.IsCompleted && !pending.Result && shown==photoResult && shown!=null && cropped,
                "a late dropdown failure cannot erase an intervening photo result");
            var photo=WriteSnapshot(out _,out _);
            var manual=PredictionAt(photo);
            expect((bool)manual["manual_boxes"] && !(bool)manual["confirmed_frame"] &&
                !File.Exists(Path.Combine(photo,"empty.png")),"photo boxes marked as manual");
            expect(CheckDisconnect() && canvas.Image==null && burst.Decision==null && selections.Count==0,
                "disconnect clears displayed and saved frame state");
        }

        void CheckFailedLookup(Action<bool,string> expect) {
            int calls=0;
            var delayed=new TaskCompletionSource<DeviceInformation[]>();
            Task<DeviceInformation[]> Lookup() {calls++;return delayed.Task;}
            var old=shown;var frame=current;var message=status.Text;
            var dropdown=EnsureCameras(Lookup);
            StartStop(Lookup);
            expect(calls==1 && !dropdown.IsCompleted && !sidebar.Enabled,
                "dropdown and camera startup share pending lookup");
            delayed.SetException(new InvalidOperationException("simulated failure"));
            Application.DoEvents();
            expect(dropdown.IsCompleted && !dropdown.Result && sidebar.Enabled && start.Enabled && devices.Enabled
                && locked && shown==old && frame==current && confirmed==frame && message==status.Text,
                "failed enumeration keeps locked roll and restores controls");
            var retry=EnsureCameras(()=>Task.FromResult(new DeviceInformation[0]));
            expect(retry.IsCompleted && !retry.Result && devices.Text.StartsWith("No cameras")
                && locked && shown==old,"empty retry is local to the camera list");
        }

        void CheckReviewRetry(Frame saved,string folder,string id,Action<bool,string> expect) {
            string path=Path.Combine(folder,"annotation.json");
            Directory.CreateDirectory(path); // Deliberately block writing the file once.
            var boxes=shown.Dice.OrderBy(d=>d.Sides).Select(d=>d.Box).ToArray();
            int[] truth={3,3,3,4,7,20};
            Exception error=null;
            using(var drive=new Timer{Interval=75}) {
                drive.Tick+=(o,e)=>{
                    var form=Application.OpenForms.Cast<Form>().FirstOrDefault(f=>f.Text.StartsWith("Frame saved locally"));
                    if(form==null)return;
                    drive.Stop();
                    try {
                        var picture=form.Controls.OfType<PictureBox>().Single();
                        var shape=form.Controls.OfType<ComboBox>().Single();
                        var face=form.Controls.OfType<TextBox>().Single(t=>t.MaxLength==2);
                        void Click(string text)=>form.Controls.OfType<Button>().Single(b=>b.Text==text).PerformClick();
                        void Mouse(string method,int x,int y) {
                            typeof(Control).GetMethod(method,BindingFlags.Instance|BindingFlags.NonPublic)
                                .Invoke(picture,new object[]{new MouseEventArgs(MouseButtons.Left,1,x,y,0)});
                        }
                        void Select(int index,bool supplied) {
                            var body=boxes[index];
                            double s=Math.Min((double)picture.Width/saved.W,(double)picture.Height/saved.H);
                            int X(int x)=>(int)Math.Round(picture.Width*.5+(x-saved.W*.5)*s);
                            int Y(int y)=>(int)Math.Round(picture.Height*.5+(y-saved.H*.5)*s);
                            if(supplied) {
                                int u=X(body.X+body.Width/2),v=Y(body.Y+body.Height/2);
                                Mouse("OnMouseDown",u,v);Mouse("OnMouseUp",u,v);
                            } else {
                                Mouse("OnMouseDown",X(body.Left),Y(body.Top));
                                Mouse("OnMouseUp",X(body.Right),Y(body.Bottom));
                            }
                        }
                        Select(0,true);
                        shape.SelectedIndex=0;face.Text="5";Click("Add die");
                        expect(face.Text=="5" && shape.SelectedIndex==0,"invalid d4 label stays editable");
                        face.Text=truth[0].ToString();Click("Add die");
                        for(int i=1;i<boxes.Length;i++) {
                            Select(i,i!=1);
                            shape.SelectedIndex=i;face.Text=truth[i].ToString();Click("Add die");
                        }
                        Click("Save labels");
                        expect(form.Visible && form.Controls.OfType<Label>().Any(l=>l.Text.StartsWith("Labels not saved")),
                            "blocked annotation keeps review open");
                        Directory.Move(path,path+".blocker");
                        Click("Save labels");
                    } catch(Exception ex){error=ex;}
                    finally {form.Close();}
                };
                drive.Start();
                Review(saved,folder,rollId,id,boxes);
            }
            if(error!=null)throw error;
            var labels=new JavaScriptSerializer().Deserialize<Check.ReviewLabels>(File.ReadAllText(path));
            expect(labels.dice.Length==6 && labels.dice[0].suggested && labels.dice[0].Box()==boxes[0]
                && !labels.dice[1].suggested && Tray.IoU(labels.dice[1].Box(),boxes[1])>.95
                && labels.dice.Select(d=>d.value.Value).SequenceEqual(truth),
                "annotation retry retains clicked and hand-drawn boxes with separate provenance");
        }
    }
}

