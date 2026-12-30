using System;
using System.Collections.Generic;
using System.Drawing;
using System.Linq;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace Dice {
    sealed class CameraDialog : Form {
        static readonly Color TextColor=Color.FromArgb(232,240,250),Muted=Color.FromArgb(177,195,211),
            Ink=Color.FromArgb(16,22,30),PanelColor=Color.FromArgb(28,37,49),
            Accent=Color.FromArgb(107,232,191),Amber=Color.FromArgb(255,190,108);
        readonly ICameraSettings camera;
        readonly PictureBox preview=new PictureBox();
        readonly ComboBox modes=new ComboBox();
        readonly Panel controls=new Panel();
        readonly Label actual,message;
        readonly Timer live=new Timer {Interval=130};
        readonly Button apply,close;
        readonly List<Row> rows=new List<Row>();
        bool busy,loading;
        DateTime lastFrame;
        public bool Changed {get;private set;}

        sealed class Row {
            public CameraAdjustment Setting;
            public CheckBox Auto;
            public NumericUpDown Value;
            public bool Dirty => (Setting.Automatic==true)!=Auto.Checked ||
                (!Auto.Checked && Setting.Snap((double)Value.Value)!=Setting.Snap(Setting.Value));
        }

        static T Place<T>(Control parent,T control,int x,int y,int w,int h) where T:Control {
            control.SetBounds(x,y,w,h);parent.Controls.Add(control);return control;
        }
        static Label LabelAt(Control parent,string text,int x,int y,int w,int h,Color color,bool bold=false) {
            return Place(parent,new Label{Text=text,ForeColor=color,TextAlign=ContentAlignment.MiddleLeft,
                Font=new Font("Segoe UI",bold?15:14,bold?FontStyle.Bold:FontStyle.Regular,GraphicsUnit.Pixel)},x,y,w,h);
        }
        Button MakeButton(string text,int x,int width,bool primary) {
            var b=Place(this,new Button{Text=text,FlatStyle=FlatStyle.Flat,ForeColor=primary?Ink:TextColor,
                BackColor=primary?Accent:PanelColor,Font=new Font("Segoe UI",15,FontStyle.Bold,GraphicsUnit.Pixel)},x,512,width,39);
            b.FlatAppearance.BorderSize=0;
            return b;
        }

        public CameraDialog(ICameraSettings camera) {
            this.camera=camera;
            Text="Camera settings";
            Font=new Font("Segoe UI",14,GraphicsUnit.Pixel);
            BackColor=Ink;ForeColor=TextColor;AutoScaleMode=AutoScaleMode.None;
            FormBorderStyle=FormBorderStyle.FixedDialog;MinimizeBox=MaximizeBox=false;
            StartPosition=FormStartPosition.CenterParent;ClientSize=new Size(946,570);
            LabelAt(this,"Capture format",20,12,400,28,TextColor,true);
            modes.AccessibleName="Capture format";modes.DropDownStyle=ComboBoxStyle.DropDownList;
            modes.FlatStyle=FlatStyle.Flat;modes.MaxDropDownItems=12;
            Place(this,modes,20,47,404,30);
            modes.Items.AddRange(camera.Modes);
            modes.SelectedItem=camera.Active;
            modes.SelectedIndexChanged+=(o,e)=>Dirty();
            actual=LabelAt(this,"Waiting for camera",20,80,404,30,Accent,true);
            preview.SizeMode=PictureBoxSizeMode.Zoom;preview.BackColor=Color.Black;
            Place(this,preview,20,115,404,246);
            LabelAt(this,"The preview fits this window. Saved images use the full received resolution.",20,369,404,48,Muted);
            LabelAt(this,"Turn off Auto to set a value manually. Apply to check the result here. Set the empty tray again after changes.",20,424,404,64,Muted);
            LabelAt(this,"Camera controls",447,12,456,28,TextColor,true);
            Place(this,controls,447,47,479,433);
            controls.AutoScroll=true;controls.BackColor=PanelColor;
            message=LabelAt(this,"",20,492,596,72,Accent);
            apply=MakeButton("Apply changes",634,168,true);
            close=MakeButton("Done",814,112,false);
            CancelButton=close;
            apply.Click+=async (o,e)=>await ApplyChanges();
            close.Click+=(o,e)=>Close();
            FormClosing+=(o,e)=>{
                if(busy) {e.Cancel=true;return;}
                if(apply.Enabled && camera.Streaming && MessageBox.Show(this,"Discard unapplied changes?",
                   Text,MessageBoxButtons.YesNo)!=DialogResult.Yes) e.Cancel=true;
            };
            FormClosed+=(o,e)=>{live.Stop();live.Dispose();preview.Image?.Dispose();};
            live.Tick+=(o,e)=>Preview();
            Shown+=(o,e)=>{lastFrame=DateTime.UtcNow;Preview();};
            Reload();
        }
        void Dirty() {
            if(loading || busy) return;
            apply.Enabled=camera.Streaming && (modes.SelectedItem!=camera.Active || rows.Any(r=>r.Dirty));
            if(apply.Enabled) { message.ForeColor=Muted;message.Text="Changes pending"; }
            else message.Text="";
        }
        void Reload() {
            loading=true;
            modes.SelectedItem=camera.Active;
            var settings=camera.Adjustments();
            controls.SuspendLayout();
            controls.AutoScrollPosition=Point.Empty;
            while(controls.Controls.Count!=0) controls.Controls[0].Dispose();
            rows.Clear();
            if(settings.Count==0) LabelAt(controls,"No manual controls were reported by this camera.",14,8,420,70,Muted);
            foreach(var setting in settings) AddRow(setting);
            controls.ResumeLayout(true);
            loading=false;apply.Enabled=false;
            message.ForeColor=Muted;
            message.Text=settings.Any(s=>s.Name.StartsWith("Exposure") && s.Name!="Exposure bias")?
                "The selected format is remembered for this camera. Other settings follow the driver.":
                "This camera did not report manual exposure in the current mode.";
        }
        void AddRow(CameraAdjustment s) {
            int y=rows.Count*72;
            LabelAt(controls,s.Name,12,y+3,200,26,TextColor,true);
            var auto=Place(controls,new CheckBox{Text="Auto",Visible=s.Automatic.HasValue,
                Checked=s.Automatic==true,AccessibleName="Auto "+s.Name},359,y+4,90,24);
            var slider=Place(controls,new TrackBar{Minimum=0,Maximum=1000,TickStyle=TickStyle.None,
                AutoSize=false,Value=s.ToSlider(s.Value),AccessibleName=s.Name},5,y+33,331,32);
            var number=Place(controls,new NumericUpDown{
                Minimum=(decimal)s.Min,Maximum=(decimal)s.Max,Increment=(decimal)(s.Step>0?s.Step:(s.Max-s.Min)/500),
                DecimalPlaces=s.Step>=1 && s.Step%1==0?0:4,Value=(decimal)s.Snap(s.Value),
                AccessibleName=s.Name+" value"},339,y+32,108,28);
            rows.Add(new Row{Setting=s,Auto=auto,Value=number});
            bool sync=false;
            auto.CheckedChanged+=(o,e)=>{number.Enabled=slider.Enabled=!auto.Checked;Dirty();};
            slider.ValueChanged+=(o,e)=>{
                if(sync)return;
                sync=true;number.Value=(decimal)s.FromSlider(slider.Value);sync=false;Dirty();
            };
            number.ValueChanged+=(o,e)=>{
                if(sync)return;
                sync=true;slider.Value=s.ToSlider((double)number.Value);sync=false;Dirty();
            };
            slider.Enabled=number.Enabled=!auto.Checked;
        }

        internal async Task ApplyChanges() {
            if(busy || !apply.Enabled) return;
            var pending=rows.Where(r=>r.Dirty).ToArray();
            busy=Changed=true;
            apply.Enabled=controls.Enabled=modes.Enabled=close.Enabled=false;
            message.Text="Applying settings...";message.ForeColor=Muted;
            live.Stop();
            var errors=new List<string>();
            try {
                var selected=(VideoMode)modes.SelectedItem;
                if(selected!=camera.Active) {
                    preview.Image?.Dispose();preview.Image=null;actual.Text="Switching format...";
                    await camera.Switch(selected);
                }
                var refreshed=camera.Adjustments();
                foreach(var row in pending) {
                    string name=row.Setting.Name;
                    var target=refreshed.FirstOrDefault(a=>a.Name==name);
                    try {
                        if(target==null || (row.Auto.Checked && !target.Automatic.HasValue))
                            throw new InvalidOperationException("Unavailable in this mode.");
                        await target.Write(target.Snap((double)row.Value.Value),row.Auto.Checked);
                    } catch(Exception e) { errors.Add(name+"  "+e.Message); }
                }
            } catch(Exception e) {errors.Add(e.Message);}
            finally {
                busy=false;
                close.Enabled=true;
                controls.Enabled=modes.Enabled=camera.Streaming;
                if(camera.Streaming) {
                    Reload();
                    lastFrame=DateTime.UtcNow;live.Start();
                }
                message.ForeColor=errors.Count==0?Accent:Amber;
                message.Text=errors.Count==0?"Applied. Check the preview, then capture a new empty tray.":string.Join("  ",errors);
            }
        }

        void Preview() {
            // Schedule from completion so slow 4K conversions leave time for controls.
            live.Stop();
            bool resume=true;
            try {
                var f=camera.Latest();
                if(f==null) {
                    if((DateTime.UtcNow-lastFrame).TotalSeconds>1) actual.Text="Waiting for fresh frames";
                    return;
                }
                lastFrame=DateTime.UtcNow;
                actual.Text=$"Receiving   {f.W} x {f.H}";
                var old=preview.Image;
                preview.Image=f.Sample(f.Full,preview.Width,Math.Max(1,preview.Width*f.H/f.W)).Bitmap();
                old?.Dispose();
            } catch(Exception e) {resume=false;actual.Text="Preview unavailable";message.ForeColor=Amber;message.Text=e.Message;}
            finally {if(resume && !busy && camera.Streaming && !IsDisposed)live.Start();}
        }
    }
}
