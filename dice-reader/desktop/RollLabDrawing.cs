using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Linq;
using System.Windows.Forms;

namespace Dice {
    sealed partial class ReaderForm {
        internal sealed partial class LabDialog {
            void DrawType(Graphics g,Size size,int index) {
                // Small faceted outlines keep the six count controls distinct.
                int x=(size.Width-55)/2;
                Color color=counts[index]==0?Gray:Teal;
                using(var font=Face(16,true))
                    TextRenderer.DrawText(g,"d"+Personal.Types[index],font,new Rectangle(x+25,3,45,30),
                        color,TextFormatFlags.Left|TextFormatFlags.VerticalCenter|TextFormatFlags.NoPadding);
                using(var pen=new Pen(color,1.3f)) {
                    g.SmoothingMode=SmoothingMode.AntiAlias;
                    g.TranslateTransform(x,7);
                    void Lines(params int[] xy) {
                        var points=new Point[xy.Length/2];
                        for(int i=0;i<points.Length;i++)points[i]=new Point(xy[2*i],xy[2*i+1]);
                        g.DrawLines(pen,points);
                    }
                    switch(index) {
                        case 0:
                            Lines(11,1,21,19,1,19,11,1,11,13,21,19);
                            Lines(11,13,1,19);break;
                        case 1:
                            Lines(11,1,20,6,20,16,11,21,2,16,2,6,11,1);
                            Lines(2,6,11,11,20,6);Lines(11,11,11,21);break;
                        case 2:
                            Lines(11,1,21,11,11,21,1,11,11,1,11,15,1,11);
                            Lines(11,15,21,11);Lines(11,15,11,21);break;
                        case 3:
                            Lines(11,1,21,10,17,16,11,21,5,16,1,10,11,1);
                            Lines(11,1,5,10,11,15,17,10,11,1);Lines(11,15,11,21);
                            Lines(1,10,5,10);Lines(17,10,21,10);break;
                        case 4:
                            Lines(11,1,17,3,21,8,21,14,17,19,11,21,5,19,1,14,1,8,5,3,11,1,11,5);
                            Lines(11,5,17,9,15,16,7,16,5,9,11,5);
                            Lines(1,8,5,9);Lines(17,9,21,8);
                            Lines(17,19,15,16);Lines(5,19,7,16);break;
                        case 5:
                            Lines(11,1,20,6,20,16,11,21,2,16,2,6,11,1);
                            Lines(11,5,17,15,5,15,11,5);
                            Lines(11,1,11,5,20,6,17,15,20,16);
                            Lines(17,15,11,21,5,15,2,16);Lines(5,15,2,6,11,5);break;
                    }
                }
            }

            static void DrawRow(Graphics g,Rectangle bounds,int index,LabRow row) {
                Color color=VerdictColor(row.Verdict);
                using(var font=Face(14))
                using(var bold=Face(14,true)) {
                    void Label(int x,int w,string text,Color ink,Font f) {
                        TextRenderer.DrawText(g,text,f,new Rectangle(x,0,w,bounds.Height),ink,
                            TextFormatFlags.Left|TextFormatFlags.VerticalCenter|TextFormatFlags.NoPadding);
                    }
                    Label(12,29,(index+1).ToString(),Gray,font);
                    Label(50,86,row.Actual?.Face.Text??"–",Color.White,font);
                    Label(139,84,Reading(row),Color.White,font);
                    Label(227,82,row.Verdict.ToString(),color,bold);
                }
            }

            RectangleF ScreenBox(Rectangle source) {
                var image=report.Image;
                float k=Math.Min((float)board.Width/image.W,(float)board.Height/image.H);
                return new RectangleF((board.Width-image.W*k)/2+source.Left*k,
                    (board.Height-image.H*k)/2+source.Top*k,source.Width*k,source.Height*k);
            }
            Rectangle Badge(RectangleF r) => new Rectangle(
                Math.Max(1,(int)r.Left-8),Math.Max(1,(int)r.Top-12),24,24);

            int Hit(Point point) {
                if(report==null || testing)return -1;
                for(int i=report.Rows.Count-1;i>=0;i--) {
                    var row=report.Rows[i];
                    var r=ScreenBox(row.Box);
                    if(r.Contains(point) || boxes.Checked && Badge(r).Contains(point) ||
                       row.Actual!=null && ScreenBox(row.Actual.Box).Contains(point))return i;
                }
                return -1;
            }
            void Pick(Point point) {
                int i=Hit(point);
                if(i>=0)SelectRow(i);
            }

            void DrawTray(object sender,PaintEventArgs e) {
                if(testing) {ProgressOverlay(e.Graphics);return;}
                if(report==null || !boxes.Checked)return;
                var g=e.Graphics;
                g.SmoothingMode=SmoothingMode.AntiAlias;
                using(var font=Face(14,true))
                using(var dark=new SolidBrush(Ink))
                for(int i=0;i<report.Rows.Count;i++) {
                    var row=report.Rows[i];
                    var box=ScreenBox(row.Box);
                    Color color=VerdictColor(row.Verdict);
                    using(var brush=new SolidBrush(color))
                    using(var pen=new Pen(color,i==selected?2.6f:1.25f)) {
                        if(row.Seen==null)pen.DashStyle=DashStyle.Dash;
                        g.DrawRectangle(pen,box.X,box.Y,box.Width,box.Height);
                        var badge=Badge(box);
                        g.FillEllipse(i==selected?brush:dark,badge);
                        g.DrawEllipse(pen,badge);
                        TextRenderer.DrawText(g,(i+1).ToString(),font,badge,i==selected?Ink:color,
                            TextFormatFlags.HorizontalCenter|TextFormatFlags.VerticalCenter|TextFormatFlags.NoPadding);
                    }
                }
            }

            void DrawGuide(object sender,PaintEventArgs e) {
                if(!guides.Checked || report==null || selected<0 || selected>=report.Rows.Count)return;
                var row=report.Rows[selected];
                if(row.Actual==null)return;
                var crop=ZoomBox(row);
                float ratio=(float)detail.Width/crop.Width;
                var g=e.Graphics;
                g.SmoothingMode=SmoothingMode.AntiAlias;
                using(var border=new Pen(Color.FromArgb(160,Ink),3))
                using(var guide=new Pen(Teal,1.5f)) {
                    foreach(var quad in row.Actual.Marks) {
                        float x=quad.Average(p=>p.X),y=quad.Average(p=>p.Y);
                        var path=quad.Select(p=>new PointF((p.X+.14f*(p.X-x)-crop.Left)*ratio,
                            (p.Y+.14f*(p.Y-y)-crop.Top)*ratio)).ToArray();
                        g.DrawPolygon(border,path);
                        g.DrawPolygon(guide,path);
                    }
                }
            }
        }
    }
}
