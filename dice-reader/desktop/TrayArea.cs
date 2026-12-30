using System;
using System.Drawing;
using System.Windows.Forms;

namespace Dice {
    // Restrict analysis before doing any resizing. The preview, motion tests,
    // reference frame and annotations must all use the same coordinate system.
    sealed class TrayArea : Form {
        readonly Size sensor;
        readonly PictureBox view;
        readonly Button apply;
        readonly Label info;
        bool drawing;
        Point start;
        public Rectangle Selected {get;private set;}

        public static Frame Extract(Frame frame,Rectangle area) {
            if(area==Rectangle.Empty || area==frame.Full)return frame;
            if(area.Width<=0 || area.Height<=0 || !frame.Full.Contains(area))
                throw new ArgumentException("Tray area outside camera frame");
            int stride=checked(area.Width*4);
            var pixels=new byte[checked(stride*area.Height)];
            for(int i=0;i<area.Height;i++)
                Buffer.BlockCopy(frame.Data,4*((i+area.Y)*frame.W+area.X),pixels,i*stride,stride);
            return new Frame(area.Width,area.Height,pixels);
        }

        public TrayArea(Frame image) {
            sensor=image.Full.Size;
            Text="Choose the tray area";
            Font=new Font("Segoe UI",15,FontStyle.Regular,GraphicsUnit.Pixel);
            ForeColor=Color.White;BackColor=Color.FromArgb(16,22,30);
            AutoScaleMode=AutoScaleMode.None;
            FormBorderStyle=FormBorderStyle.FixedDialog;
            StartPosition=FormStartPosition.CenterParent;
            MaximizeBox=MinimizeBox=false;
            ClientSize=new Size(860,595);
            var explanation=new Label{Text="Drag around the tray. Leave room for the whole roll. Only this area will be read and saved.",
                Bounds=new Rectangle(18,13,830,29)};
            Controls.Add(explanation);
            view=new PictureBox{Bounds=new Rectangle(18,48,824,474),Cursor=Cursors.Cross,
                BackColor=Color.Black,SizeMode=PictureBoxSizeMode.Zoom,Image=image.Bitmap()};
            Controls.Add(view);
            info=new Label{Bounds=new Rectangle(18,542,543,39)};
            Controls.Add(info);
            var cancel=new Button{Text="Cancel",Bounds=new Rectangle(573,538,120,38),
                DialogResult=DialogResult.Cancel,FlatStyle=FlatStyle.Flat};
            apply=new Button{Text="Use area",Bounds=new Rectangle(705,538,137,38),
                DialogResult=DialogResult.OK,ForeColor=BackColor,FlatStyle=FlatStyle.Flat,BackColor=Color.FromArgb(107,232,191)};
            Controls.Add(cancel);Controls.Add(apply);CancelButton=cancel;AcceptButton=apply;
            view.MouseDown+=(s,e)=>{
                if(e.Button!=MouseButtons.Left)return;
                drawing=true;start=e.Location;SelectArea(start,start);
            };
            view.MouseMove+=(s,e)=>{if(drawing)SelectArea(start,e.Location);};
            view.MouseUp+=(s,e)=>{
                if(!drawing)return;
                drawing=false;SelectArea(start,e.Location);
            };
            view.Paint+=(s,e)=>{
                if(Selected.IsEmpty)return;
                float scale=Math.Min((float)view.Width/sensor.Width,(float)view.Height/sensor.Height);
                float x=(view.Width-sensor.Width*scale)/2+Selected.Left*scale;
                float y=(view.Height-sensor.Height*scale)/2+Selected.Top*scale;
                var box=new RectangleF(x,y,Selected.Width*scale,Selected.Height*scale);
                using(var shade=new SolidBrush(Color.FromArgb(161,0,0,0)))
                using(var pen=new Pen(apply.BackColor,2)) {
                    var state=e.Graphics.Save();
                    e.Graphics.ExcludeClip(Rectangle.Round(box));
                    e.Graphics.FillRectangle(shade,view.ClientRectangle);
                    e.Graphics.Restore(state);
                    e.Graphics.DrawRectangle(pen,x,y,box.Width,box.Height);
                }
            };
            SelectArea(Point.Empty,Point.Empty);
        }
        internal void SelectArea(Point first,Point last) {
            Point a=ReaderForm.ToSource(first,view.ClientSize,sensor);
            Point b=ReaderForm.ToSource(last,view.ClientSize,sensor);
            int w=Math.Abs(a.X-b.X),h=Math.Abs(a.Y-b.Y);
            Selected=w*h==0?Rectangle.Empty:new Rectangle(Math.Min(a.X,b.X),Math.Min(a.Y,b.Y),w,h);
            apply.Enabled=Math.Min(w,h)>=160 && Math.Max(w,h)<=4*Math.Min(w,h);
            info.Text=apply.Enabled?$"{w} x {h} pixels    /    Set empty tray after applying":
                "Choose at least 160 pixels per side and an aspect ratio up to 4:1.";
            view.Invalidate();
        }
        protected override void Dispose(bool disposing) {
            if(disposing)view?.Image?.Dispose();
            base.Dispose(disposing);
        }
    }

    sealed partial class ReaderForm {
        Rectangle trayArea;
        Size cameraSize;
        readonly Button chooseArea;
        void SetArea(Rectangle selection,Size original) {
            trayArea=selection;cameraSize=original;
            chooseArea.Text=selection.IsEmpty?"Tray area":"Full frame";
        }
        Frame CameraView(Frame raw) {
            if(raw.Full.Size!=cameraSize) {
                SetArea(Rectangle.Empty,raw.Full.Size);
                empty=null;burst.Reset();ClearResult("Frame changed. Set empty tray again.");
            }
            return TrayArea.Extract(raw,trayArea);
        }
        void ChooseArea() {
            if(camera==null || current==null || locked)return;
            timer.Stop();
            try {
                if(trayArea.IsEmpty) {
                    using(var picker=new TrayArea(current)) {
                        if(picker.ShowDialog(this)!=DialogResult.OK)return;
                        SetArea(picker.Selected,current.Full.Size);
                    }
                } else SetArea(Rectangle.Empty,cameraSize);
                empty=null;burst.Reset();paused=false;pause.Text="Freeze";
                ShowInput(null,"CAMERA");
                ClearResult("Set empty tray for this area");
            } finally {
                if(camera!=null && !paused && !locked) {
                    fresh=clock.ElapsedMilliseconds;timer.Start();
                }
            }
        }
    }
}
