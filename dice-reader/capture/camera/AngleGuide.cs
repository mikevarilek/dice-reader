using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;

namespace Dice {
    // Rectilinear projection, in full-frame pixels. With the lens facing down,
    // the mat distance appears in both the projected radius and the scale.
    sealed class AngleGuide {
        internal readonly Size Sensor;
        internal readonly string Source;
        readonly double fx,fy,cx,cy;
        const double Deg=Math.PI/180;
        static readonly int[] Limits={10,20,35};
        static readonly Color[] Colors={Color.FromArgb(103,245,205),Color.FromArgb(255,207,99),Color.FromArgb(255,145,128)};

        AngleGuide(Size sensor,double x,double y,double centerX,double centerY,string source) {
            Source=source;Sensor=sensor;fx=x;fy=y;cx=centerX;cy=centerY;
        }

        internal static AngleGuide Calibrated(Size sensor,double fx,double fy,double cx,double cy,string source="driver_frame") {
            double span=Math.Max(sensor.Width,sensor.Height);
            if(!(sensor.Width>0 && sensor.Height>0 && fx>span*.06 && fy>span*.06 &&
                fx<span*60 && fy<span*60 && cx>0 && cy>0 && cx<sensor.Width && cy<sensor.Height))return null;
            return new AngleGuide(sensor,fx,fy,cx,cy,source);
        }

        internal static AngleGuide FromField(Size sensor,double degrees,bool diagonal,string source=null) {
            if(!(degrees>=2 && degrees<=165))return null;
            double w=sensor.Width,h=sensor.Height;
            double f=(diagonal?Math.Sqrt(w*w+h*h):w)/(2*Math.Tan(.5*degrees*Deg));
            return Calibrated(sensor,f,f,w/2,h/2,source??(diagonal?"manual_diagonal":"manual_horizontal"));
        }

        internal static AngleGuide Measured(Size sensor,double width,double height) {
            if(!(width>0 && height>0))return null;
            return FromField(sensor,2*Math.Atan(width/(2*height))/Deg,false,"measured");
        }

        internal double Horizontal => (Math.Atan(cx/fx)+Math.Atan((Sensor.Width-cx)/fx))/Deg;
        internal double Vertical => (Math.Atan(cy/fy)+Math.Atan((Sensor.Height-cy)/fy))/Deg;
        internal object Metadata => new {
            source=Source,
            focal_length_px=new[]{fx,fy}, principal_point_px=new[]{cx,cy},
            horizontal_fov_deg=Horizontal, vertical_fov_deg=Vertical, diagonal_fov_deg=Diagonal
        };

        // Angle between the rays to opposite corners, including an off-center lens.
        internal double Diagonal {
            get {
                double x=-cx/fx,y=-cy/fy,u=(Sensor.Width-cx)/fx,v=(Sensor.Height-cy)/fy;
                double cosine=(1+x*u+y*v)/Math.Sqrt((1+x*x+y*y)*(1+u*u+v*v));
                return Math.Acos(Math.Max(-1,Math.Min(1,cosine)))/Deg;
            }
        }
        internal double Angle(Rectangle box,Point offset) {
            double x=(offset.X+box.X+box.Width*.5-cx)/fx;
            double y=(offset.Y+box.Y+box.Height*.5-cy)/fy;
            return Math.Atan(Math.Sqrt(x*x+y*y))/Deg;
        }

        internal RectangleF Ring(int degrees,Point offset,RectangleF view,float scale) {
            double t=Math.Tan(degrees*Deg);
            return new RectangleF(view.X+(float)((cx-offset.X-fx*t)*scale),
                                  view.Y+(float)((cy-offset.Y-fy*t)*scale),
                                  (float)(2*fx*t*scale),(float)(2*fy*t*scale));
        }

        internal void Paint(Graphics g,Point offset,RectangleF view,float scale,List<RectangleF> occupied) {
            var state=g.Save();
            try {
                g.SetClip(view,CombineMode.Intersect);
                g.SmoothingMode=SmoothingMode.AntiAlias;
                using(var font=new Font("Segoe UI",14,FontStyle.Bold,GraphicsUnit.Pixel))
                using(var shade=new SolidBrush(Color.FromArgb(216,10,20,30)))
                using(var border=new Pen(Color.FromArgb(130,0,0,0),3.5f))
                for(int i=0;i<Limits.Length;i++) {
                    var ellipse=Ring(Limits[i],offset,view,scale);
                    using(var pen=new Pen(Colors[i],1.6f))
                    using(var ink=new SolidBrush(Colors[i])) {
                        pen.DashPattern=new[]{6f,4f};
                        g.DrawEllipse(border,ellipse);
                        g.DrawEllipse(pen,ellipse);
                        // Try alternate label positions when the tray clips a ring.
                        for(int step=0;step<36;step++) {
                            double a=(210+step*10)*Deg;
                            float x=ellipse.X+ellipse.Width*(float)(1+Math.Cos(a))*.5f;
                            float y=ellipse.Y+ellipse.Height*(float)(1+Math.Sin(a))*.5f;
                            var tag=new RectangleF(x-19,y-11,38,22);
                            if(!view.Contains(tag) || (occupied!=null && occupied.Exists(r=>r.IntersectsWith(tag))))continue;
                            g.FillRectangle(shade,tag);
                            g.DrawString(Limits[i]+"°",font,ink,tag.X+5,tag.Y+2);
                            break;
                        }
                    }
                }
            } finally {g.Restore(state);}
        }
    }
}
