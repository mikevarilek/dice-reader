using System;
using System.Collections.Generic;
using System.Drawing;
using System.Linq;
using System.Windows.Forms;

namespace Dice {
    sealed partial class ReaderForm {
        // Put labels beside clustered dice. The box still touches its own
        // label so the user can tell which numeral goes with which die.
        internal static RectangleF PlaceLabel(Size canvasSize, RectangleF box, SizeF size,
                                              List<RectangleF> occupied) {
            float w=size.Width, h=size.Height;
            var options=new[] {
                new PointF(box.Left,box.Top-h), new PointF(box.Right-w,box.Top-h),
                new PointF(box.Left,box.Bottom), new PointF(box.Right-w,box.Bottom),
                new PointF(box.Right,box.Top), new PointF(box.Left-w,box.Top),
                new PointF(box.Right,box.Bottom-h), new PointF(box.Left-w,box.Bottom-h)
            };
            RectangleF best=RectangleF.Empty;
            float minimum=float.MaxValue;
            foreach(var point in options) {
                var rect=new RectangleF(Math.Max(0,Math.Min(canvasSize.Width-w,point.X)),
                    Math.Max(0,Math.Min(canvasSize.Height-h,point.Y)),w,h);
                float cost=0;
                foreach(var other in occupied) {
                    var overlap=RectangleF.Intersect(rect,other);
                    cost+=overlap.Width*overlap.Height;
                }
                if(cost<minimum) { minimum=cost;best=rect; }
                if(cost==0)break;
            }
            return best;
        }

        void PaintCapture(object sender,PaintEventArgs e) {
            if(!compact) {PaintResults(sender,e);return;}
            if(shown==null || current==null || shown.Dice.Count==0)return;
            float scale=Math.Min((float)canvas.Width/current.W,(float)canvas.Height/current.H);
            float ox=(canvas.Width-current.W*scale)/2,oy=(canvas.Height-current.H*scale)/2;
            var occupied=shown.Dice.Select(d=>new RectangleF(ox+d.Box.X*scale,oy+d.Box.Y*scale,
                d.Box.Width*scale,d.Box.Height*scale)).ToList();
            for(int i=0;i<shown.Dice.Count;i++) {
                var r=occupied[i];
                using(var pen=new Pen(shown.Dice[i].Accepted?Teal:Amber,2))
                    e.Graphics.DrawRectangle(pen,r.X+1,r.Y+1,Math.Max(1,r.Width-2),Math.Max(1,r.Height-2));
            }
            using(var font=Face(17,true))
            using(var dark=new SolidBrush(Ink))
            for(int i=0;i<shown.Dice.Count;i++) {
                var d=shown.Dice[i];
                var size=new SizeF(e.Graphics.MeasureString(d.Text,font).Width+12,26);
                var tag=PlaceLabel(canvas.ClientSize,occupied[i],size,occupied);
                occupied.Add(tag);
                using(var fill=new SolidBrush(d.Accepted?Teal:Amber))
                    e.Graphics.FillRectangle(fill,tag);
                e.Graphics.DrawString(d.Text,font,dark,tag.X+6,tag.Y+1);
            }
        }
    }
}
