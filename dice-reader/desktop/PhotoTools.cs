using System;
using System.Drawing;
using System.Linq;
using System.Collections.Generic;
using System.Windows.Forms;

namespace Dice {
    sealed partial class ReaderForm {
        readonly List<Rectangle> selections=new List<Rectangle>();
        Point startBox,endBox;
        bool dragging;

        Read Predict(Frame f,Rectangle box) {
            if(mode.SelectedIndex==0)return mixed.Predict(f,box);
            if(mode.SelectedIndex==1)return marks.Predict(f,box);
            return profile.Predict(f,box);
        }
        static Rectangle Corners(Point a,Point b) {
            return Rectangle.FromLTRB(Math.Min(a.X,b.X),Math.Min(a.Y,b.Y),
                                      Math.Max(a.X,b.X),Math.Max(a.Y,b.Y));
        }
        // Match PictureBox.Zoom letterboxing. Use source pixels for storage
        // so resizing the window never changes a prediction.
        internal static Point ToSource(Point p,Size area,Size image) {
            if(area.Width<=0 || area.Height<=0) return Point.Empty;
            double scale=Math.Min((double)area.Width/image.Width,(double)area.Height/image.Height);
            int x=(int)Math.Round((p.X-area.Width*.5)/scale+image.Width*.5);
            int y=(int)Math.Round((p.Y-area.Height*.5)/scale+image.Height*.5);
            return new Point(Math.Max(0,Math.Min(image.Width,x)),Math.Max(0,Math.Min(image.Height,y)));
        }
        Point ImagePoint(Point p) => ToSource(p,canvas.ClientSize,current.Full.Size);
        void ClearSelections() {
            dragging=false;selections.Clear();
        }

        void AttachPhotoTools() {
            canvas.MouseDown+=(s,e)=>{
                if(!cropped || current==null)return;
                if(e.Button==MouseButtons.Right) {
                    var p=ImagePoint(e.Location);
                    var index=selections.FindLastIndex(b=>b.Contains(p));
                    if(index>=0){selections.RemoveAt(index);RefreshRead();}
                } else if(e.Button==MouseButtons.Left) {
                    startBox=endBox=e.Location;dragging=true;
                }
            };
            canvas.MouseMove+=(s,e)=>{
                if(!dragging)return;
                endBox=e.Location;canvas.Invalidate();
            };
            canvas.MouseUp+=(s,e)=>{
                if(!dragging)return;
                dragging=false;canvas.Invalidate();
                if(!cropped || current==null)return;
                var box=Corners(ImagePoint(startBox),ImagePoint(e.Location));
                if(Math.Min(box.Width,box.Height)<20)return;
                if(selections.Count>=12 || selections.Any(b=>Tray.IoU(b,box)>.25 || b.Contains(box) || box.Contains(b))) {
                    caption.Text="Right-click a box to remove it before drawing a replacement.";
                    return;
                }
                selections.Add(box);
                RefreshRead();
            };
            canvas.Paint+=(s,e)=>{
                if(dragging)using(var pen=new Pen(Teal,2)) {
                    pen.DashStyle=System.Drawing.Drawing2D.DashStyle.Dash;
                    e.Graphics.DrawRectangle(pen,Corners(startBox,endBox));
                }
            };
        }

        Roll PhotoRoll() {
            var r=new Roll();
            if(selections.Count==0 && mode.SelectedIndex==1 && count.Value==1) {
                var die=marks.Predict(current);
                r.Dice.Add(die);r.Problem=die.Reason;return r;
            }
            foreach(var b in selections.OrderBy(b=>b.Left)) {
                var d=Predict(current,b);
                if(Math.Min(b.Width,b.Height)<46) {
                    d.Accepted=false;d.Reason="Die too small";
                }
                r.Dice.Add(d);
            }
            if(selections.Count==0)r.Problem="Drag a tight box around each die";
            else if(selections.Count!=count.Value)r.Problem=$"Selected {selections.Count} of {count.Value} expected";
            else r.Problem=r.Dice.FirstOrDefault(d=>!d.Accepted)?.Reason??"";
            return r;
        }
        void PhotoHint() {
            if(selections.Count==0 && mode.SelectedIndex==1 && count.Value==1)return;
            if(selections.Count==0)
                detail.Text="Set the expected count. Include the entire die inside each box.";
            caption.Text=selections.Count==0?"Photo    /    "+current.W+" x "+current.H:
                "Photo    /    Right-click a box to remove it. Verify each result.";
        }
    }
}
