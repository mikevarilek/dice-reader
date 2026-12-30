using System;
using System.Drawing;
using System.Linq;
using System.Windows.Forms;

namespace Dice {
    sealed partial class ReaderForm {
        readonly Panel inspector=new Panel(),teaching=new Panel();
        readonly PictureBox zoom=new PictureBox();
        Label inspectionTitle,inspectionHint,inspectionNotes;
        Read inspected;
        void SetUpInspector() {
            var controls=sidebar.Controls.Cast<Control>().Where(c=>c.Top>=320 && c.Top<589).ToArray();
            Add(sidebar,teaching,0,316,306,273);
            foreach(var control in controls) {
                control.Top-=teaching.Top;
                teaching.Controls.Add(control);
            }
            Add(sidebar,inspector,5,316,296,273);
            inspector.BackColor=PanelColor;
            inspector.BringToFront();
            TextAt(inspector,"CHECK A DIE",11,8,252,24,13,Gray,true);
            Add(inspector,zoom,11,42,136,136);
            zoom.BackColor=Ink;zoom.SizeMode=PictureBoxSizeMode.Zoom;
            inspectionTitle=TextAt(inspector,"",157,38,130,38,20,Teal,true);
            inspectionHint=TextAt(inspector,"",158,72,131,108,14,Color.White);
            inspectionNotes=TextAt(inspector,"",11,184,275,76,14,Gray);
            canvas.MouseClick+=(o,e)=>{
                if(e.Button!=MouseButtons.Left || current==null || shown==null || !inspector.Visible)return;
                if(camera!=null && !paused && !locked && burst.Decision==null)return;
                var point=ImagePoint(e.Location);
                var selected=shown.Dice.FirstOrDefault(d=>d.Box.Contains(point));
                if(selected!=null)Inspect(selected);
            };
            ShowInspector();
        }
        void ShowInspector() {
            inspector.Visible=mode.SelectedIndex!=2;
            teaching.Visible=mode.SelectedIndex==2;
            teach.Enabled=mode.SelectedIndex==2 && !demo && !cropped && empty!=null && (camera==null || paused || locked);
            Inspect(null);
        }
        void DisposeCloseup() {
            var old=zoom.Image;
            zoom.Image=null;
            old?.Dispose();
        }
        void Inspect(Read d) {
            DisposeCloseup();
            inspected=d;
            if(d==null || current==null) {
                inspectionTitle.Text="No result";
                inspectionTitle.ForeColor=Gray;
                inspectionHint.Text="Wait for a still roll or open a saved image.";
                inspectionNotes.Text=mode.SelectedIndex==0
                    ? "Numbered d4, d6, d8, d10, d12 and d20. Use a contrasting tray and keep dice apart."
                    : "Use this mode for numbered cubes. For personal calibration choose My dice.";
                return;
            }
            var e=d.Evidence;
            var bounds=Frame.Square(d.Box,1.15);
            var bmp=(confirmed??current).Sample(bounds,272,272).Bitmap();
            if(e!=null) {
                float size=(float)(e.Span*1.13*272/bounds.Width);
                float x=(float)((e.X-bounds.Left)*272/bounds.Width-size*.5);
                float y=(float)((e.Y-bounds.Top)*272/bounds.Height-size*.5);
                using(var g=Graphics.FromImage(bmp))
                using(var pen=new Pen(d.Accepted?Teal:Amber,3))
                    g.DrawRectangle(pen,x,y,size,size);
            }
            zoom.Image=bmp;
            inspectionTitle.ForeColor=d.Accepted?Teal:Amber;
            inspectionTitle.Text=d.Accepted?"d"+d.Sides+"   "+d.Guess:"Check die";
            inspectionHint.Text=!d.Accepted?d.Reason:
                e==null?"Numbered cube":
                d.Sides==4?"Repeated marks at the apex":
                d.Sides==10 && e.Token==0?"Printed 0 scores 10":
                "Top face"+Environment.NewLine+"Mark   "+Math.Round(e.Span)+" px";
            inspectionNotes.Text=!d.Accepted?RetryHint(d):
                e!=null?"Click any box to inspect the scoring region. Verify the value before using the total.":
                "Click a box for a closer look. Verify each die before using the total.";
        }
        static string RetryHint(Read d) {
            if(d.Reason=="Possible non-die" || d.Reason=="Uncertain shape")
                return "Separate touching dice. Clear other objects and choose a tray that contrasts with the die.";
            if(d.Reason=="Move the camera closer" || d.Reason=="Die too small")
                return "Try a higher camera resolution or bring the lens closer. Check that the print is sharp.";
            if(d.Sides==4)
                return "Check the three numbers nearest the tip. Base-reading d4s need personal calibration.";
            return "Reduce reflections, improve focus or change the lighting. Check the image before retrying.";
        }
    }
}
