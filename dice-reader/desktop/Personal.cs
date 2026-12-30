using System;
using System.Drawing;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Web.Script.Serialization;

namespace Dice {
    // Personal calibration recognizes an entire physical face and its neighbors.
    // No OCR assumptions about d4 reading convention, pips or a printed d10 zero.
    public sealed class Example {
        public int Sides {get;set;}
        public int Value {get;set;}
        public string Mark {get;set;}
        public float[] Signature {get;set;}
    }

    sealed class Personal {
        public static readonly int[] Types={4,6,8,10,12,20};
        const int Angles=60, Bands=16, MaxProfileLength=16000000;
        readonly List<Example> examples;
        public Personal(IEnumerable<Example> samples) {
            if(samples==null)throw new InvalidDataException("Invalid dice profile");
            examples=samples.ToList();
            if(examples.Any(e=>e==null || !Types.Contains(e.Sides) || e.Value<1 || e.Value>e.Sides ||
                e.Signature==null || e.Signature.Length!=Angles*Bands || e.Signature.Any(v=>float.IsNaN(v)||Math.Abs(v)>1)))
                throw new InvalidDataException("Invalid dice profile");
        }
        public int Count => examples.Count;
        public int Missing(int sides) {
            return Enumerable.Range(1,sides).FirstOrDefault(v=>!examples.Any(e=>e.Sides==sides && e.Value==v));
        }
        public string Remaining => string.Join(", ",examples.Select(e=>e.Sides).Distinct()
            .Where(s=>Missing(s)!=0).Select(s=>"d"+s+" face "+Missing(s)));
        public static Personal Load(string path) {
            if(!File.Exists(path))return new Personal(new Example[0]);
            if(new FileInfo(path).Length>4L*MaxProfileLength+4)throw new InvalidDataException("Dice profile too large");
            return new Personal(new JavaScriptSerializer{MaxJsonLength=MaxProfileLength}
                .Deserialize<Example[]>(File.ReadAllText(path)));
        }
        public static Personal Recover(string path,out string notice) {
            notice="";
            if(!File.Exists(path) && !File.Exists(path+".bak"))return new Personal(new Example[0]);
            try {if(File.Exists(path))return Load(path);}
            catch(Exception) { /* A damaged optional profile must not block the camera. */ }
            if(File.Exists(path+".bak")) {
                try {
                    var copy=Load(path+".bak");
                    notice="Using backup. Check set.json before teaching.";
                    return copy;
                } catch(Exception) { /* Both files are retained for recovery. */ }
            }
            notice="Cannot load set.json. Check the file before teaching.";
            return new Personal(new Example[0]);
        }
        public void Save(string path) {
            string tmp=path+"."+Guid.NewGuid().ToString("N")+".new";
            File.WriteAllText(tmp,new JavaScriptSerializer{MaxJsonLength=MaxProfileLength}.Serialize(examples));
            if(File.Exists(path)) {
                string backup=path+".bak";
                try {Load(path);}
                catch(Exception) {backup=path+"."+Guid.NewGuid().ToString("N")+".invalid";}
                File.Replace(tmp,path,backup);
            }
            else File.Move(tmp,path);
        }
        public Personal Add(Frame frame,Rectangle box,int sides,int value,bool zero) {
            if(!Types.Contains(sides) || value<1 || value>sides || (zero && (sides!=10 || value!=10)))
                throw new ArgumentException("Choose a valid roll value");
            if(Math.Min(box.Width,box.Height)<64) throw new ArgumentException("Move closer before teaching.");
            var sample=new Example{Sides=sides,Value=value,Mark=zero?"0":value.ToString(),Signature=Describe(frame,box)};
            if(sample.Signature.All(x=>x==0)) throw new ArgumentException("Insufficient contrast");
            return new Personal(examples.Concat(new[]{sample}));
        }
        public Personal Undo() {return new Personal(examples.Take(Math.Max(0,Count-1)));}

        static float[] Describe(Frame f,Rectangle box) {
            return Describe(f.Sample(Frame.Square(box,1.4),104,104),0,0,1);
        }
        static float[] Describe(Frame im,int dx,int dy,double scale) {
            var v=new float[Bands*Angles];
            // Suppress large uniform color offsets and emphasize central markings.
            for(int a=0;a<Angles;a++) {
                double phi=2*Math.PI*a/Angles;
                for(int r=0;r<Bands;r++) {
                    double radius=(2+2.25*r)*scale;
                    int x=(int)(52+dx+radius*Math.Cos(phi)),y=(int)(52+dy+radius*Math.Sin(phi));
                    int sum=0;
                    for(int j=-1;j<=1;j++) for(int i=-1;i<=1;i++) {
                        int t=4*((y+j)*104+x+i);
                        sum+=im.Data[t]+2*im.Data[t+1]+im.Data[t+2];
                    }
                    v[a*Bands+r]=sum/36f;
                }
            }
            double mean=v.Average(),norm=0;
            for(int i=0;i<v.Length;i++) {
                v[i]=(float)((v[i]-mean)*(i%Bands<10?1:.6));
                norm+=v[i]*v[i];
            }
            if(norm<v.Length*16) return new float[v.Length];
            for(int i=0;i<v.Length;i++) v[i]/=(float)Math.Sqrt(norm);
            return v;
        }
        static double Compare(float[] a,float[] b) {
            double best=-1;
            for(int offset=0;offset<a.Length;offset+=Bands) {
                double dot=0;
                int i=0;
                for(;i<a.Length-offset;i++) dot+=a[i]*b[i+offset];
                for(;i<a.Length;i++) dot+=a[i]*b[i+offset-a.Length];
                best=Math.Max(dot,best);
            }
            return best;
        }
        public Read Predict(Frame f,Rectangle box) {
            var r=new Read{Box=box,Reason="Teach a complete die first"};
            if(Count==0 || Remaining!="") return r;
            // A rotating die changes the width of its axis-aligned box and can
            // reveal one side. Search small offsets and zooms to tolerate both.
            var im=f.Sample(Frame.Square(box,1.4),104,104);
            var candidates=(from zoom in new[]{.86,1,1.15}
                from dx in new[]{-4,0,4} from dy in new[]{-4,0,4}
                select Describe(im,dx,dy,zoom)).ToList();
            double MaxMatch(Example example) {
                double best=-1;
                foreach(var candidate in candidates) {
                    double match=Compare(candidate,example.Signature);
                    if(match>best) best=match;
                }
                return best;
            }
            var ranked=examples.GroupBy(e=>new {e.Sides,e.Value})
                .Select(g=>new {g.Key,Score=g.Max(MaxMatch)}).OrderByDescending(x=>x.Score).ToList();
            var first=ranked[0];
            r.Score=first.Score;
            r.Sides=first.Key.Sides;r.Guess=first.Key.Value;
            r.Accepted=r.Score>=.72 && r.Score-ranked[1].Score>=.11;
            r.Reason=r.Accepted?"":"Unfamiliar or ambiguous face";
            return r;
        }
    }
}
