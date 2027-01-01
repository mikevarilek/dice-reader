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
            if(!simpleView) {PaintResults(sender,e);return;}
            if(current==null)return;
            float scale=Math.Min((float)canvas.Width/current.W,(float)canvas.Height/current.H);
            float ox=(canvas.Width-current.W*scale)/2,oy=(canvas.Height-current.H*scale)/2;
            var lens=ActiveGuide;
            var offset=GuideOffset;
            var view=new RectangleF(ox,oy,current.W*scale,current.H*scale);
            if(shown==null || shown.Dice.Count==0) {
                lens?.Paint(e.Graphics,offset,view,scale,null);
                return;
            }
            var occupied=shown.Dice.Select(d=>new RectangleF(ox+d.Box.X*scale,oy+d.Box.Y*scale,
                d.Box.Width*scale,d.Box.Height*scale)).ToList();
            string Label(Read d) => lens==null ? d.Text :
                d.Text+"   ~"+lens.Angle(d.Box,offset).ToString("0")+"°";
            using(var font=Face(17,true))
            using(var dark=new SolidBrush(Ink)) {
                var labels=shown.Dice.Select(Label).ToArray();
                for(int i=0;i<labels.Length;i++) {
                    var size=new SizeF(e.Graphics.MeasureString(labels[i],font).Width+12,26);
                    occupied.Add(PlaceLabel(canvas.ClientSize,occupied[i],size,occupied));
                }
                lens?.Paint(e.Graphics,offset,view,scale,occupied);
                for(int i=0;i<labels.Length;i++) {
                    var r=occupied[i];
                    using(var pen=new Pen(shown.Dice[i].Accepted?Teal:Amber,2))
                        e.Graphics.DrawRectangle(pen,r.X+1,r.Y+1,Math.Max(1,r.Width-2),Math.Max(1,r.Height-2));
                }
                for(int i=0;i<labels.Length;i++) {
                    var tag=occupied[labels.Length+i];
                    using(var fill=new SolidBrush(shown.Dice[i].Accepted?Teal:Amber))
                        e.Graphics.FillRectangle(fill,tag);
                    e.Graphics.DrawString(labels[i],font,dark,tag.X+6,tag.Y+1);
                }
            }
        }
    }
}
