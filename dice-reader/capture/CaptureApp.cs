using System;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Windows.Forms;

namespace Dice {
    static class CaptureApp {
        [STAThread]
        static int Main(string[] args) {
            if(args.Length>0 && args[0]=="--read")return Program.Main(args);
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            try {
                using(var form=new ReaderForm(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"marks.onnx"))) {
                    form.EnableCapture();
                    if(args.Length==2 && args[0]=="--preview") {
                        form.ShowInTaskbar=false;
                        form.StartPosition=FormStartPosition.Manual;
                        form.Location=new Point(-10000,-10000);
                        form.Show();Application.DoEvents();
                        using(var bmp=new Bitmap(form.Width,form.Height)) {
                            form.DrawToBitmap(bmp,new Rectangle(Point.Empty,bmp.Size));
                            bmp.Save(args[1],System.Drawing.Imaging.ImageFormat.Png);
                        }
                    } else Application.Run(form);
                }
                return 0;
            } catch(Exception ex) {
                if(args.Length==2 && args[0]=="--preview")File.WriteAllText(args[1]+".log",ex.ToString());
                else MessageBox.Show(ex.Message,"Dice Reader");
                return 1;
            }
        }
    }

    sealed partial class ReaderForm {
        bool compact, settingBackground, editing;
        StillCapture pendingCapture;
        readonly Timer settleTimer=new Timer{Interval=100};
        Button snapshot,background,options;
        int lastType=6;

        internal void EnableCapture() {
            Text="Dice Reader";
            var top=Controls.OfType<Button>().ToArray();
            var basics=sidebar.Controls.Cast<Control>().Where(c=>c.Top<161).ToArray();
            var advanced=sidebar.Controls.Cast<Control>().Except(basics).Where(c=>c!=count && c!=inspector && c!=teaching).ToArray();
            var next=basics.Single(c=>c.Text=="New roll");
            setEmpty.Visible=false;
            background=ActionAt(sidebar,"Set empty tray",16,119,132,()=>RequestCapture(true));
            setEmpty.EnabledChanged+=(s,e)=>background.Enabled=setEmpty.Enabled;
            var simple=Add(sidebar,new Panel(),0,174,306,410);
            TextAt(simple,"Dice in the roll",16,0,180,32,16,Color.White);
            snapshot=ActionAt(simple,"Snapshot + label     Space",16,55,274,()=>RequestCapture(false),true);
            snapshot.Height=46;
            TextAt(simple,"Live snapshots wait for the camera to settle. You can label a photo even without an empty tray.",16,113,274,78,15,Gray);
            TextAt(simple,"SHORTCUTS",16,210,270,26,13,Teal,true);
            TextAt(simple,"C     Start or stop camera\nE     Set empty tray\nN     New roll\nO     Open photo\nF2    Snapshot + label",16,238,274,117,15,Color.White);
            ActionAt(simple,"Open photo",16,365,132,()=>OpenFile(0));
            ActionAt(simple,"Roll lab",156,365,134,OpenRollLab);
            options=ActionAt(this,"More tools",ClientSize.Width-162,15,140,()=>Toggle(!compact));
            options.Anchor=AnchorStyles.Right|AnchorStyles.Top;
            void Toggle(bool basic) {
                compact=basic;
                foreach(var b in top)b.Visible=!basic;
                options.Text=basic?"More tools":"Back";
                options.Left=basic?ClientSize.Width-162:202;
                options.Width=basic?140:80;
                options.Anchor=basic?AnchorStyles.Right|AnchorStyles.Top:AnchorStyles.Left|AnchorStyles.Top;
                origin.Left=basic?212:292;
                origin.Width=Math.Max(1,ClientSize.Width-origin.Left-(basic?325:603));
                simple.Visible=basic;
                foreach(var c in advanced)c.Visible=!basic;
                if(basic) {
                    mode.SelectedIndex=0;
                    teaching.Visible=inspector.Visible=false;
                } else ShowInspector();
                count.Parent=basic?simple:sidebar;
                count.Top=basic?2:233;
                count.BringToFront();
                pause.Visible=!basic;
                start.Width=basic?274:132;
                lockOnRead.Visible=!basic;
                if(basic)lockOnRead.Checked=true;
                next.Text=basic?"New roll    N":"New roll";
            }
            mode.SelectedIndexChanged+=(s,e)=>{if(compact)teaching.Visible=inspector.Visible=false;};
            settleTimer.Tick+=(s,e)=>PollCapture();
            FormClosed+=(s,e)=>settleTimer.Dispose();
            Toggle(true);
        }

        protected override bool ProcessCmdKey(ref Message msg,Keys key) {
            if(pendingCapture!=null) {
                if(key==Keys.Escape)EndWait("Snapshot cancelled");
                return true;
            }
            if(!sidebar.Enabled || editing || devices.DroppedDown || mode.DroppedDown || kind.DroppedDown)
                return base.ProcessCmdKey(ref msg,key);
            Action act=null;
            if(key==Keys.F2 || (compact && key==Keys.Space))act=()=>RequestCapture(false);
            else if(compact && key==Keys.C)act=()=>start.PerformClick();
            else if(compact && key==Keys.E)act=()=>background.PerformClick();
            else if(compact && key==Keys.N)act=NewRoll;
            else if(compact && key==Keys.O)act=()=>OpenFile(0);
            if(act==null)return base.ProcessCmdKey(ref msg,key);
            if((msg.LParam.ToInt64() & (1L<<30))==0)Guard(act);
            return true;
        }

        void RequestCapture(bool reference) {
            if(editing || pendingCapture!=null)return;
            if(camera==null || locked || paused) {
                if(reference) {
                    if(locked)throw new InvalidOperationException("Choose New roll before resetting the tray.");
                    SetEmpty();
                } else LabelSnapshot();
                return;
            }
            timer.Stop();
            settingBackground=reference;
            pendingCapture=new StillCapture(clock.ElapsedMilliseconds);
            SourceControls(false);footer.Enabled=false;
            ClearResult(reference?"Setting the empty tray":"Taking a snapshot");
            detail.Text="Let the camera settle. Press Esc to cancel.";
            burst.Interrupt();
            settleTimer.Start();
        }

        void EndWait(string message) {
            settleTimer.Stop();pendingCapture=null;
            SourceControls(true);footer.Enabled=true;
            if(message!=null) {
                ClearResult(message);
                if(camera!=null && !locked && !paused) {fresh=clock.ElapsedMilliseconds;timer.Start();}
            }
        }

        void PollCapture() {
            if(pendingCapture==null)return;
            try {
                var raw=camera.Latest();
                long now=clock.ElapsedMilliseconds;
                if(pendingCapture.Expired(now)) {
                    EndWait("No still frame. Try again.");
                    MessageBox.Show(this,"No image saved. Wait for a steady camera feed, then try again.","Dice Reader");
                    return;
                }
                if(raw==null)return;
                var frame=CameraView(raw);
                if(empty!=null && empty.Full.Size!=frame.Full.Size)empty=null;
                ShowInput(frame,"LIVE    /    Waiting for a still frame");
                if(!pendingCapture.Ready(frame,now))return;
                EndWait(null);
                burst.Reset();fresh=now;
                if(settingBackground) {
                    SetEmpty();timer.Start();return;
                }
                paused=true;pause.Text="Resume";
                ShowInput(frame,"SNAPSHOT    /    "+frame.W+" x "+frame.H);
                ClearResult("Snapshot ready");
                if(empty!=null)Guard(()=>Analyze(false));
                Guard(LabelSnapshot);
            } catch(Exception ex) {
                EndWait(null);Disconnect("Camera stopped");
                MessageBox.Show(this,ex.Message,"Camera");
            }
        }

        internal string WriteLabelSnapshot(out LabelSession record) {
            var path=WriteSnapshot(out Frame frame,out string id);
            record=new LabelSession(frame,path,session,rollId,id,demo,shown?.Dice.Select(d=>d.Box).ToArray()
                ??new Rectangle[0],setName,lighting,lastType);
            return path;
        }

        void LabelSnapshot() {
            if(current==null)throw new InvalidOperationException("Open a photo or start the camera first.");
            editing=true;
            try {
                var path=WriteLabelSnapshot(out LabelSession record);
                using(var window=new LabelWindow(record)) {
                    bool saved=window.ShowDialog(this)==DialogResult.OK;
                    if(saved) {setName=record.Set;lighting=record.Lighting;lastType=record.Sides;}
                    caption.Text=(saved?"Labels saved":"Photo saved without labels")+
                        (camera!=null?"    /    N for the next roll":"    /    "+Path.GetFileName(path));
                }
            } finally {editing=false;}
        }
    }
}
