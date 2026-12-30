using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Web.Script.Serialization;

namespace Dice {
    // A rendered face, before a position is chosen. No reference to these
    // labels, source slots or boxes crosses the call into the reader.
    sealed class LabFace {
        public int sides {get;set;}
        public int value {get;set;}
        public float[] outline {get;set;}
        public float[][] marks {get;set;}
        public int Finish, Slot;
        public double Radius,MaxRadius;
        public string Text => $"d{sides}   {value}";
    }

    sealed class LabPose {
        public readonly LabFace Face;
        public readonly double X,Y,Angle,Scale;
        public readonly Rectangle Box;
        public readonly PointF[][] Marks;
        public double Reach => 125*Scale;
        public double Radius => (Face.Radius+2)*Scale;
        double Capacity => (Face.MaxRadius+2)*Scale;
        public LabPose(LabFace face,double x,double y,double angle,double scale) {
            Face=face;X=x;Y=y;Angle=angle;Scale=scale;
            double c=Math.Cos(angle)*scale,s=Math.Sin(angle)*scale;
            PointF[] Transform(float[] points) {
                var p=new PointF[points.Length/2];
                for(int i=0;i<p.Length;i++) {
                    double a=points[2*i],b=points[2*i+1];
                    p[i]=new PointF((float)(x+c*a-s*b),(float)(y+s*a+c*b));
                }
                return p;
            }
            var hull=Transform(face.outline);
            Box=Rectangle.FromLTRB((int)Math.Floor(hull.Min(p=>p.X)),(int)Math.Floor(hull.Min(p=>p.Y)),
                (int)Math.Ceiling(hull.Max(p=>p.X)),(int)Math.Ceiling(hull.Max(p=>p.Y)));
            Marks=face.marks.Select(Transform).ToArray();
        }

        public bool Separate(LabPose other) {
            // Reserve room for the largest face of this type. Set face can
            // replace one die without moving its neighbors or casting a
            // shadow over them, even if the new face occupies a wider box.
            double gap=Math.Max(Reach+other.Capacity,other.Reach+Capacity)+5;
            double dx=X-other.X,dy=Y-other.Y;
            return dx*dx+dy*dy>gap*gap && Math.Max(Math.Abs(dx),Math.Abs(dy))>Capacity+other.Capacity+10;
        }
    }

    sealed class RollLab {
        public const int Width=1200,Height=800,Limit=12;
        const int Cell=256, Columns=10;
        public sealed class Finish {
            public string name {get;set;}
            public LabFace[] items {get;set;}
        }
        public sealed class Manifest {
            public int schema {get;set;}
            public int cell {get;set;}
            public string source {get;set;}
            public Finish[] styles {get;set;}
        }
        readonly Frame[] sheets;
        readonly Dictionary<int,LabFace[]>[] lookup;
        // Never advance the dice RNG when simulating sensor effects.
        readonly Random captures=new Random(281447);
        public readonly string[] Names;
        public readonly Frame Empty;

        static void Validate(bool valid) {
            if(!valid)throw new InvalidDataException("Invalid Roll lab assets. Extract the complete package again.");
        }

        public RollLab(string folder) {
            string Asset(string name) {
                string path=Path.Combine(folder,name);
                if(!File.Exists(path))throw new FileNotFoundException(
                    "Missing RollLab/"+name+". Extract the complete package with its RollLab folder.");
                return path;
            }
            var data=new JavaScriptSerializer().Deserialize<Manifest>(File.ReadAllText(Asset("rolllab.json")));
            Validate(data?.schema==1 && data.cell==Cell && data.source=="synthetic-demo" &&
                     data.styles!=null && data.styles.Length>=1 && data.styles.Length<=6);
            Empty=Frame.Load(Asset("tray.png"));
            Validate(Empty.W==Width && Empty.H==Height);
            Names=new string[data.styles.Length];
            sheets=new Frame[data.styles.Length];
            lookup=new Dictionary<int,LabFace[]>[data.styles.Length];
            for(int j=0;j<data.styles.Length;j++) {
                var set=data.styles[j];
                Validate(!string.IsNullOrWhiteSpace(set?.name) && set.items?.Length==60);
                Names[j]=set.name;
                lookup[j]=new Dictionary<int,LabFace[]>();
                int slot=0;
                foreach(int n in Personal.Types) {
                    var faces=new LabFace[n];
                    for(int v=1;v<=n;v++) {
                        var face=set.items[slot];
                        Validate(face?.sides==n && face.value==v && face.outline!=null &&
                                 face.outline.Length>=6 && face.outline.Length%2==0 &&
                                 face.marks?.Length==(n==4?3:1) &&
                                 face.marks.All(q=>q?.Length==8 && q.All(p=>Math.Abs(p)<=105)));
                        face.Finish=j;face.Slot=slot++;
                        for(int i=0;i<face.outline.Length;i+=2) {
                            double x=face.outline[i],y=face.outline[i+1];
                            face.Radius=Math.Max(face.Radius,Math.Sqrt(x*x+y*y));
                        }
                        Validate(face.Radius>35 && face.Radius<=105);
                        faces[v-1]=face;
                    }
                    double largest=faces.Max(face=>face.Radius);
                    foreach(var face in faces)face.MaxRadius=largest;
                    lookup[j].Add(n,faces);
                }
                var sheet=Frame.Load(Asset("set"+j+".png"));
                Validate(sheet.W==Cell*Columns && sheet.H==Cell*6);
                // Premultiply before interpolation to keep clear edges free
                // from dark fringes when rotating on the CPU.
                byte[] a=sheet.Data;
                for(int p=0;p<a.Length;p+=4) {
                    int alpha=a[p+3];
                    if(alpha==255)continue;
                    for(int k=0;k<3;k++)a[p+k]=(byte)((a[p+k]*alpha+127)/255);
                }
                sheets[j]=sheet;
            }
        }

        public LabFace Face(int finish,int sides,int value) => lookup[finish][sides][value-1];

        public LabFace[] Choose(Random rng,int[] counts,int finish,LabFace[] retry=null) {
            if(counts.Length!=Personal.Types.Length || counts.Any(n=>n<0 || n>Limit) ||
               counts.Sum()<1 || counts.Sum()>Limit || finish< -1 || finish>=Names.Length)
                throw new ArgumentException("Choose between 1 and 12 dice.");
            var result=new List<LabFace>();
            var colors=new Queue<int>();
            for(int i=0;i<counts.Length;i++)for(int j=0;j<counts[i];j++) {
                int n=Personal.Types[i];
                int index=result.Count;
                if(retry!=null && (retry.Length!=counts.Sum() || retry[index].sides!=n))
                    throw new ArgumentException("Roll the new selection first.");
                if(colors.Count==0) {
                    foreach(int k in Enumerable.Range(0,Names.Length).OrderBy(x=>rng.Next()))colors.Enqueue(k);
                }
                int selected=finish<0?colors.Dequeue():finish;
                int value=retry==null?rng.Next(1,n+1):retry[index].value;
                result.Add(Face(selected,n,value));
            }
            return result.ToArray();
        }

        public static LabPose[] Arrange(Random rng,LabFace[] faces) {
            int count=faces.Length;
            if(count<1 || count>Limit)throw new ArgumentOutOfRangeException(nameof(faces));
            var placed=new List<LabPose>();
            double Between(double lo,double hi) => lo+rng.NextDouble()*(hi-lo);
            double Angle() => Between(-.65,.65);
            // Random continuous positions first. If an unusually dense roll
            // jams, bounded retries are followed by a guaranteed 4x3 packing.
            for(int pass=0;pass<6;pass++) {
                placed.Clear();
                double scale=(count<=3?1.10:count<=7?1:.91)-.015*pass;
                foreach(var face in faces) {
                    int before=placed.Count;
                    double s=scale*Between(.975,1.025),margin=Math.Ceiling(125*s)+2;
                    double left=count==1?Width*.30:margin,top=count==1?Height*.30:margin;
                    for(int attempt=0;attempt<90;attempt++) {
                        double x=Between(left,Width-left),y=Between(top,Height-top);
                        var next=new LabPose(face,x,y,Angle(),s);
                        if(!placed.All(next.Separate))continue;
                        placed.Add(next);
                        break;
                    }
                    if(placed.Count==before)break;
                }
                if(placed.Count==count)return placed.ToArray();
            }
            int[] cells=Enumerable.Range(0,Limit).OrderBy(k=>rng.Next()).ToArray();
            placed.Clear();
            for(int i=0;i<count;i++) {
                double x=(cells[i]%4+.5)*Width/4+Between(-25,25);
                double y=(cells[i]/4+.5)*Height/3+Between(-15,15);
                var pose=new LabPose(faces[i],x,y,Angle(),.89);
                placed.Add(pose);
            }
            return placed.ToArray();
        }

        static int Blend(byte[] a,int p,int stride,int left,int top) {
            int u=a[p]*left+a[p+4]*(256-left);
            int v=a[p+stride]*left+a[p+stride+4]*(256-left);
            return (top*u+(256-top)*v+32768)>>16;
        }

        void Draw(byte[] image,LabPose pose) {
            var page=sheets[pose.Face.Finish];
            var ink=page.Data;
            int slot=pose.Face.Slot,stride=page.W*4;
            int origin=(slot%Columns*Cell+slot/Columns*Cell*page.W)*4;
            double u=Math.Cos(pose.Angle)/pose.Scale,v=Math.Sin(pose.Angle)/pose.Scale;
            int left=(int)(pose.X-pose.Reach),top=(int)(pose.Y-pose.Reach);
            int right=(int)Math.Ceiling(pose.X+pose.Reach),bottom=(int)Math.Ceiling(pose.Y+pose.Reach);
            for(int y=top;y<bottom;y++) {
                double dx=left+.5-pose.X,dy=y+.5-pose.Y;
                double sx=(Cell-1)*.5+u*dx+v*dy,sy=(Cell-1)*.5-v*dx+u*dy;
                for(int x=left;x<right;x++,sx+=u,sy-=v) {
                    if(sx<0 || sy<0 || sx>=Cell-1 || sy>=Cell-1)continue;
                    int i=(int)sx,j=(int)sy,p=origin+4*i+j*stride;
                    if((ink[p+3]|ink[p+7]|ink[p+3+stride]|ink[p+7+stride])==0)continue;
                    int a=256-(int)((sx-i)*256),b=256-(int)((sy-j)*256);
                    int transmission=255-Blend(ink,p+3,stride,a,b);
                    int dest=4*(x+y*Width);
                    for(int k=0;k<3;k++) {
                        int light=Blend(ink,p+k,stride,a,b);
                        int behind=(image[dest+k]*transmission+127)/255;
                        image[dest+k]=(byte)Math.Min(255,light+behind);
                    }
                }
            }
        }

        public LabScene Compose(Random rng,LabFace[] faces) => Paint(Arrange(rng,faces),captures.Next());

        public LabScene SetFace(LabScene scene,int index,int value) {
            if(index<0 || index>=scene.Dice.Length)throw new ArgumentOutOfRangeException(nameof(index));
            var poses=(LabPose[])scene.Dice.Clone();
            var old=poses[index];
            if(value<1 || value>old.Face.sides)throw new ArgumentOutOfRangeException(nameof(value));
            var face=Face(old.Face.Finish,old.Face.sides,value);
            poses[index]=new LabPose(face,old.X,old.Y,old.Angle,old.Scale);
            return Paint(poses,scene.CaptureSeed);
        }

        LabScene Paint(LabPose[] poses,int seed) {
            var data=(byte[])Empty.Data.Clone();
            foreach(var pose in poses)Draw(data,pose);
            return new LabScene(new Frame(Width,Height,data),Empty,poses,seed);
        }
    }

    sealed class LabScene {
        public readonly Frame Image,Empty;
        public readonly LabPose[] Dice;
        public readonly int CaptureSeed;
        public LabScene(Frame image,Frame empty,LabPose[] dice,int seed) {
            Image=image;Empty=empty;Dice=dice;CaptureSeed=seed;
        }

        internal (Frame Image,Frame Empty,LabPose[] Dice) Inputs(bool half,LabCamera camera) {
            Frame image=Image,empty=Empty;
            var dice=Dice;
            if(half) {
                image=Image.Sample(Image.Full,Image.W/2,Image.H/2);
                empty=Empty.Sample(Empty.Full,Empty.W/2,Empty.H/2);
                dice=Dice.Select(p=>new LabPose(p.Face,p.X/2,p.Y/2,p.Angle,p.Scale/2)).ToArray();
            }
            if(camera!=LabCamera.Clean) {
                image=LabSensor.Capture(image,camera,CaptureSeed,false);
                empty=LabSensor.Capture(empty,camera,CaptureSeed,true);
            }
            return (image,empty,dice);
        }

        public LabReport Read(PolyReader reader,bool half=false,LabCamera camera=LabCamera.Clean) {
            var (image,empty,dice)=Inputs(half,camera);
            // The mixed reader only receives pixels, an empty reference and
            // an expected count. Compare with the labels after inference.
            var clock=Stopwatch.StartNew();
            var roll=Tray.Analyze(image,empty,dice.Length,reader.Predict);
            clock.Stop();
            return new LabReport(image,dice,roll,clock.ElapsedMilliseconds,camera);
        }
    }

    enum LabVerdict { Match, Check, Wrong, Missed, Extra }

    sealed class LabRow {
        public LabPose Actual;
        public Read Seen;
        public Rectangle Box => Seen?.Box??Actual.Box;
        public LabVerdict Verdict => Actual==null?LabVerdict.Extra:Seen==null?LabVerdict.Missed:
            !Seen.Accepted?LabVerdict.Check:
            Actual.Face.sides==Seen.Sides && Actual.Face.value==Seen.Guess?LabVerdict.Match:LabVerdict.Wrong;
    }

    sealed class LabReport {
        public readonly Frame Image;
        public readonly int TrueTotal,Count,Correct;
        public readonly Roll Reader;
        public readonly List<LabRow> Rows=new List<LabRow>();
        public readonly long Milliseconds;
        public readonly LabCamera Camera;
        public bool Exact => Reader.Total==TrueTotal && Correct==Count && Rows.Count==Count;
        public LabReport(Frame image,LabPose[] dice,Roll roll,long ms,LabCamera camera=LabCamera.Clean) {
            Image=image;Reader=roll;Milliseconds=ms;Camera=camera;
            Count=dice.Length;
            TrueTotal=dice.Sum(d=>d.Face.value);
            var remaining=new List<Read>(roll.Dice);
            // Generated truth boxes are disjoint. Pair by location only.
            foreach(var d in dice) {
                var found=remaining.OrderByDescending(r=>Tray.IoU(r.Box,d.Box)).FirstOrDefault();
                if(found!=null && Tray.IoU(found.Box,d.Box)<.5)found=null;
                if(found!=null)remaining.Remove(found);
                Rows.Add(new LabRow{Actual=d,Seen=found});
            }
            foreach(var extra in remaining)Rows.Add(new LabRow{Seen=extra});
            Correct=Rows.Count(r=>r.Verdict==LabVerdict.Match);
        }
    }
}
