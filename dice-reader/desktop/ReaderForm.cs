using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Windows.Forms;
using System.Web.Script.Serialization;
using DeviceInformation=Windows.Devices.Enumeration.DeviceInformation;

namespace Dice {
    sealed partial class ReaderForm : Form {
        static readonly Color Ink=Color.FromArgb(16,22,30),PanelColor=Color.FromArgb(28,37,49),
            Teal=Color.FromArgb(107,232,191),Gray=Color.FromArgb(174,192,208),Amber=Color.FromArgb(255,190,108);
        readonly string Root;
        readonly string Local,Profile;
        readonly Network net;
        readonly Numerals marks;
        readonly PolyReader mixed;
        readonly Stopwatch clock=Stopwatch.StartNew();
        readonly Timer timer=new Timer{Interval=110};
        readonly Burst burst=new Burst();
        readonly PictureBox canvas=new PictureBox();
        readonly ComboBox mode=new ComboBox(), devices=new ComboBox(), kind=new ComboBox();
        readonly NumericUpDown count=new NumericUpDown(),value=new NumericUpDown();
        readonly CheckBox zero=new CheckBox(),lockOnRead=new CheckBox();
        readonly Panel sidebar=new Panel(),footer=new Panel();
        readonly Label origin,status,detail,caption,profileInfo;
        readonly Button start,pause,teach,cameraSettings,retry,setEmpty;
        Personal profile;
        string profileNotice;
        readonly System.Collections.Generic.Dictionary<string,string> fileIds=
            new System.Collections.Generic.Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
        Camera camera;
        DeviceInformation[] choices;
        Task<bool> cameraLookup;
        long fresh;
        bool cropped,paused,demo,updating,locked;
        string source;
        Frame current,empty,confirmed;
        Roll shown;
        readonly string session=Guid.NewGuid().ToString("N");
        string rollId=Guid.NewGuid().ToString("N"),setName="",lighting="";

        static Font Face(float size,bool bold=false) {
            return new Font("Segoe UI",size,bold?FontStyle.Bold:FontStyle.Regular,GraphicsUnit.Pixel);
        }
        static T Add<T>(Control parent,T widget,int x,int y,int width,int height) where T:Control {
            widget.SetBounds(x,y,width,height);
            parent.Controls.Add(widget);
            return widget;
        }
        static Label TextAt(Control p,string s,int x,int y,int w,int h,int size,Color color,bool bold=false) {
            return Add(p,new Label{Text=s,Font=Face(size,bold),ForeColor=color,AutoEllipsis=true,
                TextAlign=ContentAlignment.MiddleLeft},x,y,w,h);
        }
        Button ActionAt(Control p,string name,int x,int y,int w,Action action,bool primary=false) {
            var b=Add(p,new Button{Text=name,FlatStyle=FlatStyle.Flat,ForeColor=primary?Ink:Color.White,
                Font=Face(14,true),BackColor=primary?Teal:Color.FromArgb(45,59,75),Cursor=Cursors.Hand},x,y,w,35);
            b.FlatAppearance.BorderSize=0;
            b.Click+=(o,e)=>Guard(action);
            return b;
        }
        static void SelectAt(Control parent,ComboBox list,int x,int y,int width,params string[] labels) {
            list.DropDownStyle=ComboBoxStyle.DropDownList;
            list.FlatStyle=FlatStyle.Flat;
            list.Font=Face(16);
            list.Items.AddRange(labels);
            if(labels.Length>0) list.SelectedIndex=0;
            Add(parent,list,x,y,width,30);
        }
        static void NumberAt(Control parent,NumericUpDown n,int x,int y,int max) {
            n.Font=Face(16);
            n.Minimum=1; n.Maximum=max;
            Add(parent,n,x,y,62,30);
        }
        void Guard(Action a,Action<string> reportError=null) {
            try {a();}
            catch(Exception ex) {
                if(!locked && burst.Decision==null && shown==null)ClearResult("Action failed");
                if(reportError!=null)reportError(ex.Message);
                else MessageBox.Show(this,ex.Message,"Dice Reader",MessageBoxButtons.OK,MessageBoxIcon.Warning);
            }
        }

        public ReaderForm(string modelPath) : this(modelPath,Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"DiceReader")) {}
        internal ReaderForm(string modelPath,string localData) {
            Local=Path.GetFullPath(localData);
            Profile=Path.Combine(Local,"set.json");
            Root=Path.GetDirectoryName(Path.GetFullPath(modelPath));
            var required=PolyReader.RequiredFiles;
            var missing=required.Where(name=>!File.Exists(Path.Combine(Root,name))).ToArray();
            if(missing.Length>0 && missing.Length<required.Length)
                throw new FileNotFoundException("Mixed dice package is incomplete. Extract the full package again. Missing "+
                    string.Join(", ",missing)+".");
            net=new Network(modelPath);
            marks=new Numerals(net);
            if(missing.Length==0)mixed=new PolyReader(Root);
            profile=Personal.Recover(Profile,out profileNotice);
            AutoScaleMode=AutoScaleMode.None;
            ClientSize=new Size(1140,735);
            MinimumSize=new Size(962,728);
            StartPosition=FormStartPosition.CenterScreen;
            Text="Dice Reader    /    Offline preview";
            BackColor=Ink;ForeColor=Color.White;Font=Face(14);
            TextAt(this,"Dice Reader",22,8,180,48,26,Color.White,true);
            origin=TextAt(this,"",211,12,360,44,14,Teal,true);
            var labBtn=ActionAt(this,"Roll lab",551,15,100,OpenRollLab,true);
            var demoBtn=ActionAt(this,"Demos",659,15,79,ShowDemos);
            var cropBtn=ActionAt(this,"Open photo",746,15,106,()=>OpenFile(0));
            var emptyBtn=ActionAt(this,"Open empty tray",860,15,139,()=>OpenFile(1));
            var trayBtn=ActionAt(this,"Open roll",1007,15,112,()=>OpenFile(2));
            foreach(var b in new[]{labBtn,demoBtn,cropBtn,emptyBtn,trayBtn}) b.Anchor=AnchorStyles.Top|AnchorStyles.Right;
            origin.Width=332;origin.Anchor=AnchorStyles.Left|AnchorStyles.Top|AnchorStyles.Right;
            Add(this,canvas,22,65,774,523);
            canvas.BackColor=Color.FromArgb(7,11,16);
            canvas.SizeMode=PictureBoxSizeMode.Zoom;
            canvas.Anchor=AnchorStyles.Top|AnchorStyles.Left|AnchorStyles.Bottom|AnchorStyles.Right;
            canvas.Paint+=PaintResults;
            AttachPhotoTools();
            Add(this,footer,22,598,774,118);
            footer.Anchor=AnchorStyles.Bottom|AnchorStyles.Left|AnchorStyles.Right;
            footer.BackColor=PanelColor;
            status=TextAt(footer,"",15,6,744,46,25,Teal,true);
            detail=TextAt(footer,"",16,50,744,29,17,Color.White);
            caption=TextAt(footer,"",16,81,744,28,14,Gray);
            foreach(var l in new[]{status,detail,caption}) l.Anchor=AnchorStyles.Left|AnchorStyles.Right|AnchorStyles.Top;
            Add(this,sidebar,813,65,306,651);
            sidebar.BackColor=PanelColor;
            sidebar.Anchor=AnchorStyles.Right|AnchorStyles.Top|AnchorStyles.Bottom;
            retry=ActionAt(footer,"Read again",footer.Width-144,12,128,ReadAgain);
            retry.Anchor=AnchorStyles.Right|AnchorStyles.Top;
            retry.Visible=false;
            lockOnRead.Text="Lock on read";
            lockOnRead.Checked=true;
            lockOnRead.ForeColor=Teal;
            Add(footer,lockOnRead,footer.Width-144,55,132,30);
            lockOnRead.Anchor=AnchorStyles.Top|AnchorStyles.Right;
            detail.Width=footer.Width-168;
            lockOnRead.CheckedChanged+=(o,e)=>{
                if(locked && !lockOnRead.Checked) ReadAgain();
                else if(lockOnRead.Checked && burst.Decision?.Total!=null && shown==burst.Decision) LockFrame();
            };
            TextAt(sidebar,"CAMERA",16,6,105,26,13,Gray,true);
            cameraSettings=ActionAt(sidebar,"Camera settings",132,4,158,ConfigureCamera);
            cameraSettings.Height=29;cameraSettings.Enabled=false;
            SelectAt(sidebar,devices,16,38,274,"Choose camera");
            devices.DropDown+=async (o,e)=>{await EnsureCameras(Camera.List);};
            start=ActionAt(sidebar,"Start camera",16,76,132,()=>StartStop(Camera.List),true);
            pause=ActionAt(sidebar,"Freeze",156,76,134,Freeze);
            pause.Enabled=false;
            setEmpty=ActionAt(sidebar,"Set empty tray",16,119,132,SetEmpty);
            ActionAt(sidebar,"New roll",156,119,134,NewRoll);
            TextAt(sidebar,"READING MODE",16,167,270,22,13,Gray,true);
            SelectAt(sidebar,mode,16,194,274,"Mixed dice   /   preview","Numbered d6","My dice   /   calibrated");
            TextAt(sidebar,"Expected dice",16,231,180,30,16,Color.White);
            NumberAt(sidebar,count,228,233,12);
            ActionAt(sidebar,"Save raw frame + result",16,274,274,SaveFrame);
            TextAt(sidebar,"TEACH MY DICE",16,325,270,22,13,Gray,true);
            TextAt(sidebar,"Freeze one die on the tray. Teach every value before trying a roll.",16,350,274,50,15,Gray);
            SelectAt(sidebar,kind,16,412,86,"d4","d6","d8","d10","d12","d20");
            TextAt(sidebar,"Value",120,411,80,30,15,Color.White);
            NumberAt(sidebar,value,228,412,4);
            zero.Text="Printed 0 means 10";zero.Visible=false;
            Add(sidebar,zero,14,447,274,25);
            teach=ActionAt(sidebar,"Teach face",16,482,133,Teach);
            ActionAt(sidebar,"Undo last",156,482,134,Undo);
            profileInfo=TextAt(sidebar,"",16,521,274,63,14,Teal);
            chooseArea=ActionAt(sidebar,"Tray area",16,593,132,ChooseArea);
            var help=ActionAt(sidebar,"Setup guide",156,593,134,Help);
            SetUpInspector();
            // Windows can constrain the initial window to the working area.
            // Leave the final row reachable even on short displays.
            void FitSidebar() {
                int y=Math.Min(593,sidebar.Height-43);
                chooseArea.Top=help.Top=y;
                teaching.Height=inspector.Height=y-inspector.Top;
                inspectionNotes.Height=inspector.Height-inspectionNotes.Top-2;
                profileInfo.Height=teaching.Height-profileInfo.Top-2;
            }
            sidebar.SizeChanged+=(o,e)=>FitSidebar();
            FitSidebar();
            kind.SelectedIndexChanged+=(o,e)=>NextFace();
            value.ValueChanged+=(o,e)=>{zero.Visible=Sides==10 && value.Value==10;zero.Checked=false;};
            mode.SelectedIndexChanged+=(o,e)=>{ShowInspector();RefreshRead();};
            count.ValueChanged+=(o,e)=>RefreshRead();
            timer.Tick+=(o,e)=>Tick(()=>camera.Latest(),()=>clock.ElapsedMilliseconds);
            FormClosed+=(o,e)=>{Stop();timer.Dispose();canvas.Image?.Dispose();DisposeCloseup();mixed?.Dispose();net.Dispose();};
            NextFace();
            Demo(mixed!=null && File.Exists(Path.Combine(Root,"sample","mixed.png")));
        }
        internal int? DisplayedTotal => shown?.Total;
        internal Roll DisplayedRoll => shown;
        internal void TestCount(int n) {count.Value=n;}
        int Sides => Personal.Types[kind.SelectedIndex];
        void NextFace() {
            value.Maximum=Sides;value.Value=Math.Max(1,profile.Missing(Sides));
            zero.Visible=Sides==10 && value.Value==10;zero.Checked=false;
            profileInfo.Text=profileNotice!=""?profileNotice:profile.Count+" saved views"+Environment.NewLine+
                (profile.Remaining==""?(profile.Count==0?"No dice taught yet":"Profile ready"):"Next   "+profile.Remaining);
        }
        void ClearResult(string message) {
            confirmed=null;shown=null;retry.Visible=false;status.Width=footer.Width-30;
            if(inspected!=null)Inspect(null);
            status.ForeColor=Amber;status.Text=message;
            detail.Text="";caption.Text="";canvas.Invalidate();
        }
        void ShowInput(Frame frame,string name) {
            current=frame;source=name;origin.Text=name;
            chooseArea.Enabled=camera!=null && frame!=null && !locked;
            canvas.Cursor=cropped && frame!=null?Cursors.Cross:Cursors.Default;
            var old=canvas.Image;
            // Retain the full frame for recognition and saving. Only the live
            // preview needs a display-sized bitmap when streaming 4K.
            if(camera!=null && frame!=null && frame.W>canvas.Width*2 && canvas.Width>0)
                canvas.Image=frame.Sample(frame.Full,canvas.Width,Math.Max(1,canvas.Width*frame.H/frame.W)).Bitmap();
            else canvas.Image=frame?.Bitmap();
            old?.Dispose();
            teach.Enabled=frame!=null && !demo && !cropped && empty!=null && (camera==null || paused);
        }
        void Analyze(bool burstMode,Func<bool> timeUp=null) {
            if(current==null) {ClearResult("Open a photo or start the camera");return;}
            if(mode.SelectedIndex==0 && mixed==null) {ClearResult("Missing mixed dice models");return;}
            if(!cropped && empty==null) {ClearResult("Set the empty tray first");return;}
            // A failed file analysis must not leave the last roll over a new
            // image or attach that old prediction when the new image is saved.
            if(!burstMode)ClearResult("Reading dice...");
            var watch=Stopwatch.StartNew();
            if(burstMode) {
                // Synchronous replay supplies one whole observation at a
                // time. Live capture always supplies a work budget.
                var evidence=current;
                if(timeUp==null)burst.Confirm(Tray.Analyze(current,empty,(int)count.Value,Predict),current);
                else evidence=burst.Advance(current,empty,(int)count.Value,Predict,timeUp);
                if(burst.Decision==null) {
                    ClearResult("Reading dice...");
                    return;
                }
                confirmed=evidence;
                shown=burst.Decision;
            } else {
                shown=cropped?PhotoRoll():Tray.Analyze(current,empty,(int)count.Value,Predict);
            }
            retry.Visible=burstMode;
            status.Width=footer.Width-(burstMode?168:30);
            status.Text=shown.Status;
            status.ForeColor=shown.Total.HasValue?Teal:Amber;
            detail.Text=string.Join("     ",shown.Dice.Select(d=>d.Accepted?"d"+d.Sides+"   "+d.Guess:"?"));
            caption.Text=burstMode ? "Held until movement    /    "+(shown.Total.HasValue?"Check before use":"No total") :
                (demo?"Rendered example":"Single image")+"    /    "+current.W+" x "+current.H+
                "    /    "+watch.ElapsedMilliseconds+" ms    /    "+(shown.Total.HasValue?"Check before use":"No total");
            if(cropped) PhotoHint();
            Inspect(shown.Dice.FirstOrDefault(d=>!d.Accepted)??shown.Dice.FirstOrDefault());
            if(burstMode && lockOnRead.Checked && shown.Total.HasValue) LockFrame();
            canvas.Invalidate();
        }
        // Store the displayed pixels and decision together. No camera noise,
        // exposure change or delayed frame can reactivate the classifier.
        void LockFrame() {
            // In automatic mode the live preview can have moved beyond the
            // accepted frame, including during a brief disturbance.
            if(confirmed!=null && confirmed!=current)ShowInput(confirmed,source);
            locked=true;
            timer.Stop();
            chooseArea.Enabled=setEmpty.Enabled=pause.Enabled=false;
            teach.Enabled=!demo && shown.Dice.Count==1;
            canvas.Cursor=Cursors.Hand;
            source=origin.Text=$"LOCKED FRAME    /    {current.W} x {current.H}";
            caption.Text="Locked   /   New roll for the next throw, or Read again to retry.";
        }
        void UnlockFrame() {
            if(!locked) return;
            locked=false;canvas.Cursor=Cursors.Default;
            setEmpty.Enabled=true;
            chooseArea.Enabled=camera!=null && current!=null;
            pause.Enabled=camera!=null;
        }
        void ReadAgain() {
            UnlockFrame();
            burst.Reset();
            ClearResult("Waiting for a still roll");
            if(camera!=null && !paused) {
                ShowInput(null,"CAMERA");
                fresh=clock.ElapsedMilliseconds;
                timer.Start();
            }
        }
        void RefreshRead() {
            if(updating) return;
            Guard(()=>{
                if(burst.Armed && camera!=null && !paused) {
                    burst.Interrupt();ClearResult("Waiting for a new roll");
                } else if(locked || (camera!=null && !paused)) ReadAgain();
                else {burst.Reset();Analyze(false);}
            });
        }
        void ShowDemos() {
            var menu=new ContextMenuStrip();
            if(mixed!=null && File.Exists(Path.Combine(Root,"sample","mixed.png"))) {
                menu.Items.Add("Mixed dice",null,(o,e)=>Guard(()=>Demo(true)));
                if(File.Exists(Path.Combine(Root,"sample","review.png")))
                    menu.Items.Add("Mixed dice with a difficult mark",null,(o,e)=>Guard(()=>Demo(true,true)));
            }
            menu.Items.Add("Numbered d6",null,(o,e)=>Guard(()=>Demo(false)));
            menu.Closed+=(o,e)=>{if(IsHandleCreated)BeginInvoke(new Action(menu.Dispose));else menu.Dispose();};
            var btn=Controls.OfType<Button>().First(b=>b.Text=="Demos");
            menu.Show(btn,new Point(0,btn.Height));
        }
        internal void Demo(bool poly,bool difficult=false) {
            string folder=Path.Combine(Root,"sample");
            var background=Frame.Load(Path.Combine(folder,poly?"mixed-empty.png":"empty.png"));
            var image=Frame.Load(Path.Combine(folder,difficult?"review.png":poly?"mixed.png":"roll.png"));
            Stop();
            rollId=Guid.NewGuid().ToString("N");
            updating=true;
            try {
                cropped=false;demo=true;mode.SelectedIndex=poly?0:1;count.Value=poly?6:5;
                empty=background;
                ShowInput(image,"DEMO    /    SYNTHETIC");
            } finally {updating=false;}
            Analyze(false);
        }
        void OpenFile(int type) {
            using(var picker=new OpenFileDialog{Filter="Pictures|*.png;*.jpg;*.jpeg;*.bmp",Title="Choose a local image"}) {
                if(picker.ShowDialog(this)!=DialogResult.OK) return;
                var image=Frame.Load(picker.FileName);
                var key=picker.FileName+"|"+File.GetLastWriteTimeUtc(picker.FileName).Ticks;
                if(camera!=null || demo) empty=null;
                Stop();
                demo=false;cropped=type==0;
                if(cropped) {
                    empty=null;
                    updating=true;
                    try {count.Value=1;} finally {updating=false;}
                }
                if(type==1) empty=image;
                if(!fileIds.TryGetValue(key,out rollId))fileIds[key]=rollId=Guid.NewGuid().ToString("N");
                ShowInput(image,(cropped?"CROP":type==1?"EMPTY":"ROLL")+"    /    "+Path.GetFileName(picker.FileName));
                if(type==1) ClearResult("Open a roll from this camera");
                else Analyze(false);
            }
        }
        // Start may be pressed while the dropdown is still enumerating. Both
        // await one update, so a late list cannot replace the active selection.
        Task<bool> EnsureCameras(Func<Task<DeviceInformation[]>> enumerate) {
            if(choices!=null && choices.Length>0)return Task.FromResult(true);
            if(cameraLookup==null || cameraLookup.IsCompleted)cameraLookup=ListCameras(enumerate);
            return cameraLookup;
        }
        void NoCameras(string message) {
            choices=null;
            devices.Items.Clear();devices.Items.Add(message);devices.SelectedIndex=0;
        }
        async Task<bool> ListCameras(Func<Task<DeviceInformation[]>> enumerate) {
            try {
                var found=await enumerate();
                if(IsDisposed)return false;
                if(found.Length==0) {NoCameras("No cameras found. Retry.");return false;}
                choices=found;devices.Items.Clear();
                foreach(var d in found) devices.Items.Add(d.Name);
                devices.SelectedIndex=0;
                return true;
            } catch(Exception ex) {
                // Enumeration is independent of the displayed photo or roll.
                if(!IsDisposed)NoCameras("Camera lookup failed. "+ex.Message);
                return false;
            }
        }
        void SourceControls(bool enabled) {
            foreach(var b in Controls.OfType<Button>())b.Enabled=enabled;
            canvas.Enabled=sidebar.Enabled=enabled;
        }
        async void StartStop(Func<Task<DeviceInformation[]>> enumerate) {
            if(!start.Enabled)return;
            if(camera!=null) {Disconnect("Camera stopped",false);return;}
            SourceControls(false);
            start.Enabled=devices.Enabled=false;
            Camera next=null;
            try {
                if(!await EnsureCameras(enumerate) || IsDisposed)return;
                if(devices.SelectedIndex<0) throw new InvalidOperationException("No camera available");
                next=new Camera(Local);
                ClearResult("Opening camera");
                empty=null;demo=cropped=false;
                ShowInput(null,"CAMERA");
                await next.Start(choices[devices.SelectedIndex].Id);
                if(IsDisposed){ReleaseCamera(next);return;}
                camera=next;devices.Enabled=false;start.Text="Stop camera";pause.Enabled=cameraSettings.Enabled=true;
                ClearSelections();cropped=demo=false;empty=null;current=null;
                rollId=Guid.NewGuid().ToString("N");
                updating=true;try {count.Value=1;}finally {updating=false;}
                burst.Reset();fresh=clock.ElapsedMilliseconds;timer.Start();
                ClearResult("Clear the tray, then set empty tray");
                ShowInput(null,"CAMERA");
            } catch(Exception ex) {
                if(next!=camera) ReleaseCamera(next);
                if(!IsDisposed){Disconnect("Camera unavailable");MessageBox.Show(this,ex.Message,"Camera");}
            }
            finally {if(!IsDisposed){SourceControls(true);start.Enabled=true;devices.Enabled=camera==null;}}
        }
        static void ReleaseCamera(Camera previous) {
            // Unplugged drivers may refuse cleanup. A failed release must not
            // restore the prior camera or keep its frame available for saving.
            try {previous?.Dispose();}
            catch(System.Runtime.InteropServices.COMException) {}
            catch(InvalidOperationException) {}
        }
        void Stop() {
            UnlockFrame();timer.Stop();burst.Reset();ClearSelections();
            var previous=camera;
            camera=null;paused=false;
            SetArea(Rectangle.Empty,Size.Empty);chooseArea.Enabled=false;
            start.Text="Start camera";pause.Text="Freeze";devices.Enabled=true;pause.Enabled=cameraSettings.Enabled=false;
            ReleaseCamera(previous);
        }
        void Disconnect(string message,bool forgetCamera=true) {
            try {Stop();}
            finally {
                empty=null;demo=cropped=false;
                ShowInput(null,"OFFLINE");ClearResult(message);
                if(forgetCamera)NoCameras("Choose camera");
            }
        }
        void ConfigureCamera() {
            if(camera==null)return;
            timer.Stop();
            try {
                using(var settings=new CameraDialog(camera)) {
                    settings.ShowDialog(this);
                    if(settings.Changed) {
                        UnlockFrame();burst.Reset();paused=false;pause.Text="Freeze";
                        SetArea(Rectangle.Empty,Size.Empty);
                        empty=null;
                        ShowInput(null,"CAMERA");
                        ClearResult("Set the empty tray again");
                    }
                }
            } finally {
                if(camera!=null && !camera.Streaming) {
                    Disconnect("Restart the camera");
                } else if(camera!=null && !paused && !locked) {
                    burst.Interrupt();fresh=clock.ElapsedMilliseconds;timer.Start();
                    ClearResult(empty==null?"Set the empty tray again":burst.Armed?"Waiting for a new roll":"Waiting for a still roll");
                }
            }
        }
        internal bool Locked => locked;
        internal void UpdateLiveResult(long now,Func<bool> timeUp=null) {
            if(locked)return;
            if(!burst.Ready(current,now)) {
                if(burst.Moved)rollId=Guid.NewGuid().ToString("N");
                ClearResult(burst.Armed?"Waiting for a new roll":burst.Reading?"Reading dice...":"Waiting for a still roll");
                if(burst.Armed) {retry.Visible=true;status.Width=footer.Width-168;}
                return;
            }
            // Keep updating preview pixels independently of the held overlays.
            if(burst.Decision==null) Analyze(true,timeUp);
        }
        void Tick(Func<Frame> latest,Func<long> milliseconds) {
            if(locked || paused || camera==null)return;
            try {
                long started=milliseconds();
                var frame=latest();
                // A stalled driver can block inside Latest. Timestamp the
                // delivered frame after the call but charge the whole tick.
                long now=milliseconds();
                if(frame==null) {
                    if(now-fresh>Burst.StaleMs) {burst.Interrupt();ShowInput(null,"CAMERA");ClearResult("Waiting for new camera frames");}
                    return;
                }
                fresh=now;
                frame=CameraView(frame);
                if(empty!=null && empty.Full.Size!=frame.Full.Size) {
                    empty=null;burst.Reset();ClearResult("Set the empty tray again");
                }
                ShowInput(frame,trayArea.IsEmpty?$"LIVE    /    {frame.W} x {frame.H}":
                    $"LIVE    /    {cameraSize.Width} x {cameraSize.Height}    /    Area {frame.W} x {frame.H}");
                if(empty==null) {
                    ClearResult("Clear the tray, then set empty tray");
                    detail.Text=camera.Notice??"Use Camera settings to adjust resolution and exposure.";
                    caption.Text=camera.Active.ToString();
                    return;
                }
                // Leave time in the 110 ms poll interval for preview and UI
                // work. Yield between dice and recheck pixels before voting.
                UpdateLiveResult(now,()=>milliseconds()-started>=80);
            } catch(Exception ex) {Disconnect("Camera stopped");MessageBox.Show(this,ex.Message,"Dice Reader");}
        }
        void SetEmpty() {
            if(current==null || demo || cropped) throw new InvalidOperationException("Start the camera with the tray empty or open an empty tray image.");
            empty=current;rollId=Guid.NewGuid().ToString("N");burst.Reset();ClearResult("Tray ready. Roll the dice.");
        }
        void NewRoll() {
            ClearSelections();
            if(!burst.Armed)rollId=Guid.NewGuid().ToString("N");
            if(camera!=null) {
                burst.Arm(current,shown?.Dice.Select(d=>d.Box));
                UnlockFrame();paused=false;pause.Text="Freeze";
                ShowInput(null,"CAMERA");
                ClearResult("Waiting for a new roll");
                fresh=clock.ElapsedMilliseconds;timer.Start();
            } else {
                UnlockFrame();burst.Reset();ShowInput(null,"OFFLINE");
                ClearResult("Open the next roll or start the camera");
            }
        }
        void Freeze() {
            if(locked || camera==null || (!paused && current==null)) return;
            paused=!paused;burst.Reset();
            if(paused) {
                timer.Stop();pause.Text="Resume";ShowInput(current,$"FROZEN    /    {current.W} x {current.H}");Analyze(false);
            } else {
                pause.Text="Freeze";ClearResult("Waiting for a still roll");teach.Enabled=false;timer.Start();
            }
        }
        void Teach() {
            if(demo || current==null || cropped || empty==null || (camera!=null && !paused && !locked))
                throw new InvalidOperationException("Freeze a single die or open an empty tray and a roll.");
            if(empty.Full.Size!=current.Full.Size)throw new InvalidOperationException("Capture the empty tray again.");
            var boxes=Tray.Detect(Tray.Preview(empty),Tray.Preview(current),current.Full.Size,out string issue);
            if(boxes.Count!=1 || issue!="") throw new InvalidOperationException("Show exactly one clear die. "+issue);
            var revised=profile.Add(current,boxes[0],Sides,(int)value.Value,zero.Checked);
            Directory.CreateDirectory(Local);revised.Save(Profile);profile=revised;profileNotice="";
            NextFace();
            if(locked) {
                // Teaching changes the profile. Keep the capture as a normal
                // frozen image until Resume instead of re-reading the example.
                UnlockFrame();burst.Reset();paused=true;pause.Text="Resume";
                source=origin.Text=$"FROZEN    /    {current.W} x {current.H}";
            }
            ClearResult("Example saved. Move the die.");
            teach.Enabled=false;
        }
        void Undo() {
            if(profile.Count==0) return;
            var revised=profile.Undo();revised.Save(Profile);profile=revised;profileNotice="";
            NextFace();RefreshRead();
        }
        // Persist the snapshot before opening the optional annotation dialog.
        // An I/O failure must leave the decision, its pixels and its ID intact.
        string WriteSnapshot(out Frame saved,out string id) {
            if(current==null) throw new InvalidOperationException("No current image");
            saved=confirmed??current;
            id=Guid.NewGuid().ToString("N");
            string path=Path.Combine(Local,"captures",session,id);
            Directory.CreateDirectory(path);
            using(var image=saved.Bitmap()) image.Save(Path.Combine(path,"frame.png"),ImageFormat.Png);
            if(empty!=null && !cropped)
                using(var background=empty.Bitmap()) background.Save(Path.Combine(path,"empty.png"),ImageFormat.Png);
            var data=new {session,roll_id=rollId,frame_id=id,source,mode=mode.Text,expected=(int)count.Value,
                manual_boxes=cropped && selections.Count>0,
                sensor_wh=camera==null?null:new[]{cameraSize.Width,cameraSize.Height},
                tray_xywh=trayArea.IsEmpty?null:new[]{trayArea.X,trayArea.Y,trayArea.Width,trayArea.Height},
                camera=camera==null?null:devices.Text,format=camera?.Active.Key,width=saved.W,height=saved.H,synthetic=demo,confirmed_frame=confirmed!=null,
                time=DateTime.UtcNow,total=shown?.Total,decision=shown?.Status,predictions=shown?.Dice.Select(d=>new {
                    box=new[]{d.Box.X,d.Box.Y,d.Box.Width,d.Box.Height},d.Accepted,d.Sides,d.Guess,d.Score,d.Reason,
                    point=new[]{d.Center.X,d.Center.Y},evidence=d.Evidence})};
            File.WriteAllText(Path.Combine(path,"prediction.json"),new JavaScriptSerializer().Serialize(data));
            return path;
        }
        void SaveFrame() {
            var path=WriteSnapshot(out Frame saved,out string id);
            Review(saved,path,rollId,id,shown?.Dice.Select(d=>d.Box).ToArray()??new Rectangle[0]);
        }
        void Help() {
            MessageBox.Show(this,"1. Fix the camera above a matte tray with even lighting. Start camera. Use Camera settings for resolution and exposure. Use Tray area to limit reading and saved pixels to a rectangle. Full frame restores the view. Clear the tray, then click Set empty tray.\n\n"+
                "2. Choose the expected count and roll separated dice. Use New roll for a reroll. Lock on read holds the frame and total until New roll or Read again. Uncheck it for automatic motion tracking. A question mark blocks the total. Freeze inspects just one image.\n\n"+
                "3. Mixed dice tries numbered d4, d6, d8, d10, d12 and d20 without teaching. Read d4 at its top vertex and d10 zero as 10. No pips, base-reading d4s or percentiles. Use Numbered d6 for cubes only. My dice needs examples of each value in your set.\n\n"+
                "4. For files, open an empty tray followed by a roll from the same camera. Or use Open photo, choose the expected count and drag a tight box around each die. Right-click a box to remove it.\n\n"+
                "All processing is local. Examples and saved frames live in "+Local+". This experimental reader can make incorrect predictions.","Setup guide");
        }
        void PaintResults(object sender,PaintEventArgs e) {
            if(shown==null || current==null)return;
            float scale=Math.Min((float)canvas.Width/current.W,(float)canvas.Height/current.H);
            float ox=(canvas.Width-current.W*scale)/2,oy=(canvas.Height-current.H*scale)/2;
            using(var font=Face(17,true))
            foreach(var d in shown.Dice) {
                Color color=d.Accepted?Teal:Amber;
                float x=ox+d.Box.X*scale,y=oy+d.Box.Y*scale,w=d.Box.Width*scale,h=d.Box.Height*scale;
                using(var pen=new Pen(color,2))
                using(var brush=new SolidBrush(color))
                using(var dark=new SolidBrush(Ink)) {
                    e.Graphics.DrawRectangle(pen,x+1,y+1,Math.Max(1,w-2),Math.Max(1,h-2));
                    string text=d.Text;
                    float tw=e.Graphics.MeasureString(text,font).Width+12;
                    float tx=Math.Min(x,canvas.Width-tw),ty=y>=28?y-26:y+1;
                    e.Graphics.FillRectangle(brush,tx,ty,tw,26);
                    e.Graphics.DrawString(text,font,dark,tx+6,ty+1);
                }
            }
        }
    }
}
