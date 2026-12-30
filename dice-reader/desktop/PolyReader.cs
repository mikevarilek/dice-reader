using System;
using System.Drawing;
using System.IO;

namespace Dice {
    sealed class PolyEvidence {
        public FaceVote Face, Apex, Alternate, Arms, Upright;
        public int GuardType;
        public double GuardScore;
        public int InnerType;
        public double InnerScore;
        public bool? Confirmed;
        public bool FacetsAgree;
        public int Sides, Token, LocalType, WideToken=-1, PrimaryToken;
        public double LocalScore, BackgroundScore, WideScore, PrimaryScore;
        public double TypeScore, TokenScore, X, Y, Span;
        public int Value => Decode(Sides,Token);
        public static int Decode(int sides,int token) {
            // Apex-reading d4s and zero-based d10s have distinct printed symbols.
            if(sides==4) return token>=22 && token<=25 ? token-21 : 0;
            if(sides==10 && token==0) return 10;
            if(sides==10 && token==10) return 0;
            return token>0 && token<=sides && token<=20 ? token : 0;
        }
    }

    // Independently classify body and print. Don't force a glyph into the
    // predicted die's legal range, which can silently change both the die and score.
    sealed partial class PolyReader : IDisposable {
        const int Angles=16, Views=32;
        public int Passes=1;
        bool useLocalAgreement;
        public bool Search=false,CompactSearch=false,Colors=false,Context=false,Consensus=false;
        public double MinType=.80, MinToken=.80;
        // The matched-object guard can split its vote between a keycap and
        // a cube. Withhold even if the cube has a narrow majority.
        const double GuardLimit=1.0/3;
        static readonly int[] Types={0,4,6,8,10,12,20};
        readonly Network shape,token,refine,guard,wide;
        readonly float[] body=new float[Angles*2*48*48], mark=new float[Views*32*32];
        readonly float[] scratch=new float[3*32*32];

        public PolyReader(string folder) : this(Path.Combine(folder,"shape.onnx"),Path.Combine(folder,"token.onnx"),Path.Combine(folder,"refine.onnx"),Path.Combine(folder,"guard.onnx")) {
            try {
                string Model(string name) => Path.Combine(folder,name+".onnx");
                LoadReaders(Model("face"),Model("apex"),Model("alternate"),Model("arms"),
                            Model("interior"),Model("small"),Model("oriented"));
                ConfigureProduction();
                Consensus=true;
            } catch {Dispose();throw;}
        }
        public static readonly string[] RequiredFiles={
            "shape.onnx","token.onnx","refine.onnx","guard.onnx","face.onnx","apex.onnx",
            "alternate.onnx","arms.onnx","interior.onnx","small.onnx","oriented.onnx"
        };
        public void ConfigureProduction() {
            if(guard==null || refine==null || wide!=null)
                throw new InvalidOperationException("The mixed reader requires shape, refine, guard and token models.");
            Colors=true;CompactSearch=true;Search=false;Passes=1;
            useLocalAgreement=true;MinType=MinToken=.80;
        }
        internal static string Rejection(PolyEvidence e,double minType,double minToken,bool useLocalAgreement) {
            // A second view contains the surrounding facets and the scoring face.
            // Relax the vote minimum only when that view confirms the body type.
            if(useLocalAgreement && e.Sides==e.LocalType && e.LocalScore>=.60) {
                minType=.72;minToken=.66;
            }
            return e.BackgroundScore>=(e.Confirmed.HasValue?GuardLimit:.48)?"Possible non-die":
                e.Sides==0 || (e.TypeScore<minType && !e.FacetsAgree) ? "Uncertain shape" :
                e.Span<9 ? "Move the camera closer" :
                e.Token==21 || !(e.Confirmed??e.TokenScore>=minToken) ? "Unclear numeral" :
                e.Value==0 ? "Check shape and value" : "";
        }
        public PolyReader(string shapePath,string tokenPath,string refinePath=null,string guardPath=null,string widePath=null) {
            shape=new Network(shapePath,Angles,2,48,"images","outputs");
            try {
                token=new Network(tokenPath,Views,1,32,"images","outputs");
                if(refinePath!=null) refine=new Network(refinePath,Angles,2,48,"images","outputs");
                if(guardPath!=null) guard=new Network(guardPath,Angles,2,48,"images","outputs");
                if(widePath!=null) wide=new Network(widePath,Views,1,32,"images","outputs");
            } catch {Dispose();throw;}
        }
        public void Dispose() { DisposeReaders();wide?.Dispose();guard?.Dispose();refine?.Dispose();token?.Dispose();shape.Dispose(); }

        static double Normalize(float[] a,int start,int n,double floor) {
            double sum=0,squares=0;
            for(int i=start;i<start+n;i++) {double v=a[i];sum+=v;squares+=v*v;}
            double mean=sum/n,sd=Math.Sqrt(Math.Max(0,squares/n-mean*mean));
            double scale=1/Math.Max(floor,sd);
            for(int i=start;i<start+n;i++) a[i]=(float)Math.Max(-3,Math.Min(3,(a[i]-mean)*scale));
            return sd;
        }

        // Pixel centers are at i + 0.5 in the coordinate system of the boxes.
        // Keep in sync with learning/poly_data.py.
        void Patch(Frame f,double x,double y,double width,double angle,bool isBody,int view,bool upright=false) {
            int side=isBody?48:32,n=side*side,off=view*n*(isBody || upright?2:1);
            var dest=upright?armInput:body;
            double c=Math.Cos(angle)*width/side,s=Math.Sin(angle)*width/side;
            byte[] pixels=f.Data;
            int stride=4*f.W;
            for(int i=0,k=0;i<side;i++) {
                double v=i+.5-side*.5;
                if(upright)v=v*.69+.274*side;
                for(int j=0;j<side;j++,k++) {
                    double u=j+.5-side*.5;
                    if(upright)u*=1.16;
                    double px=Math.Min(f.W-1.001,Math.Max(0,x+c*u-s*v-.5));
                    double py=Math.Min(f.H-1.001,Math.Max(0,y+s*u+c*v-.5));
                    int xx=(int)px, yy=(int)py, p=yy*stride+xx*4;
                    double a=px-xx,b=py-yy;
                    double lt=(1-a)*(1-b),rt=a*(1-b),lb=(1-a)*b,rb=a*b;
                    double blue=pixels[p]*lt+pixels[p+4]*rt+pixels[p+stride]*lb+pixels[p+stride+4]*rb;
                    p++;
                    double green=pixels[p]*lt+pixels[p+4]*rt+pixels[p+stride]*lb+pixels[p+stride+4]*rb;
                    p++;
                    double red=pixels[p]*lt+pixels[p+4]*rt+pixels[p+stride]*lb+pixels[p+stride+4]*rb;
                    if(isBody || upright) {
                        dest[off+k]=(float)((red+2*green+blue)*.25);
                        dest[off+n+k]=(float)(Math.Max(red,Math.Max(green,blue))-Math.Min(red,Math.Min(green,blue)));
                    } else {
                        scratch[k]=(float)red;scratch[k+n]=(float)green;scratch[k+n*2]=(float)blue;
                    }
                }
            }
            if(isBody || upright) {
                Normalize(dest,off,n,9);Normalize(dest,off+n,n,12);
            } else {
                int best=0,second=0; double high=-1,runner=-1;
                for(int j=0;j<3;j++) {
                    double sd=Normalize(scratch,j*n,n,7);
                    if(sd>high) {runner=high;second=best;high=sd;best=j;}
                    else if(sd>runner) {runner=sd;second=j;}
                }
                if(Colors && (view%3)==1 && runner>.60*high && runner>7)best=second;
                Array.Copy(scratch,best*n,mark,off,n);
            }
        }

        static int Vote(float[] y,int views,int classes,int stride,out double score,int offset=0,int column=0,double[] totals=null) {
            var prob=totals??new double[classes];
            for(int j=0;j<views;j++) {
                int pos=(j+offset)*stride+column;
                double hi=y[pos],sum=0;
                for(int i=1;i<classes;i++) hi=Math.Max(hi,y[pos+i]);
                for(int i=0;i<classes;i++) sum+=Math.Exp(y[pos+i]-hi);
                for(int i=0;i<classes;i++) prob[i]+=Math.Exp(y[pos+i]-hi)/sum;
            }
            int best=0;
            for(int i=1;i<classes;i++) if(prob[i]>prob[best])best=i;
            score=prob[best]/views;
            return best;
        }

        public PolyEvidence Locate(Frame f,Rectangle box) {
            double cx=box.X+box.Width*.5,cy=box.Y+box.Height*.5;
            double size=Math.Max(box.Width,box.Height)*1.22;
            var e=new PolyEvidence{X=cx,Y=cy};
            Adjust(f,e,size,shape,true);
            if(interior!=null && e.Sides!=0 && e.TypeScore<.80) {
                for(int i=0;i<Angles;i++)
                    Patch(f,cx,cy,size*(.90/1.22),i*2*Math.PI/Angles,true,i);
                e.InnerType=Types[Vote(interior.Run(body),Angles,7,10,out e.InnerScore)];
            }
            if(refine!=null && e.Sides!=0) {
                for(int i=0;i<Passes;i++) Adjust(f,e,e.Span*2.45,refine,false);
            }
            return e;
        }
        void Adjust(Frame f,PolyEvidence e,double size,Network model,bool first) {
            for(int i=0;i<Angles;i++) Patch(f,e.X,e.Y,size,i*2*Math.PI/Angles,true,i);
            var y=model.Run(body);
            if(first) {
                e.Sides=Types[Vote(y,Angles,7,10,out e.TypeScore)];
                if(guard!=null) {
                    var total=new double[7];
                    e.GuardType=Types[Vote(guard.Run(body),Angles,7,10,out e.GuardScore,totals:total)];
                    if(Consensus || e.GuardType==0)e.BackgroundScore=total[0]/Angles;
                }
            }
            else e.LocalType=Types[Vote(y,Angles,7,10,out e.LocalScore)];
            double dx=0,dy=0,scale=0;
            for(int i=0;i<Angles;i++) {
                double angle=i*2*Math.PI/Angles,c=Math.Cos(angle),s=Math.Sin(angle);
                dx+=y[10*i+7]*c-y[10*i+8]*s;
                dy+=y[10*i+7]*s+y[10*i+8]*c;
                scale+=y[10*i+9];
            }
            e.X+=dx*size/(9*Angles);e.Y+=dy*size/(9*Angles);
            e.Span=(first?.24:1/2.45)*size*Math.Exp(Math.Max(-1.5,Math.Min(1,scale/(2.5*Angles))));
        }
        public void Recognize(Frame f,PolyEvidence e) {
            for(int i=0;i<Views;i++)
                Patch(f,e.X,e.Y,e.Span*(1.60+.11*Math.Cos(i*2.4)),i*2*Math.PI/Views,false,i);
            e.Token=Vote(token.Run(mark),Views,26,26,out e.TokenScore);
        }
        // A small positioning error can crop off a second digit. Use eight
        // nearby centers to propose one correction, then verify with all views.
        void Recenter(Frame f,PolyEvidence e) {
            if(e.Token!=21 && e.TokenScore>=.90)return;
            double delta=e.Span*(e.Token==21?.225:.135);
            for(int k=0;k<8;k++) {
                double cx=e.X+delta*Math.Cos(k*Math.PI/4);
                double cy=e.Y+delta*Math.Sin(k*Math.PI/4);
                for(int i=0;i<4;i++)
                    Patch(f,cx,cy,e.Span*(i%2==0?1.58:1.78),i*Math.PI*.5+k*.31,false,k*4+i);
            }
            var logits=token.Run(mark);
            double high=.50;
            int best=-1,proposal=-1;
            for(int k=0;k<8;k++) {
                int t=Vote(logits,4,26,26,out double score,k*4);
                if(t==21 || score<=high)continue;
                best=k;proposal=t;high=score;
            }
            if(best<0)return;
            var alt=new PolyEvidence{Sides=e.Sides,X=e.X+delta*Math.Cos(best*Math.PI/4),
                Y=e.Y+delta*Math.Sin(best*Math.PI/4),Span=e.Span*1.04};
            Recognize(f,alt);
            if(alt.Token!=proposal || alt.TokenScore<.58)return;
            if(e.Token!=21 && alt.TokenScore<=e.TokenScore)return;
            if(alt.Token!=e.Token && e.Token!=21 && e.TokenScore>.45) {
                // Two plausible competing marks cannot safely establish a result.
                e.TokenScore=Math.Min(.4,e.TokenScore);
                return;
            }
            e.Token=alt.Token;e.TokenScore=alt.TokenScore;
            e.X=alt.X;e.Y=alt.Y;e.Span=alt.Span;
        }
        void CheckContext(Frame f,PolyEvidence e,double x,double y,double size) {
            // The wider view is taken before the search. Moving the window to
            // one end of a two-digit mark could otherwise fool both readers.
            for(int i=0;i<Views;i++)
                Patch(f,x,y,size*((Context?1.92:2.27)+.15*Math.Cos(i*2.4)),i*2*Math.PI/Views,false,i);
            e.WideToken=Vote(wide.Run(mark),Views,26,26,out e.WideScore);
            if(e.WideToken==e.Token) {
                if(e.WideScore>=.55 && e.TokenScore>=.55)e.TokenScore=Math.Max(e.TokenScore,e.WideScore);
                return;
            }
            if(e.WideToken==21)return;
            if(e.WideScore>=.91 && (e.Token==21 || e.TokenScore<.40)) {
                e.Token=e.WideToken;e.TokenScore=e.WideScore;e.X=x;e.Y=y;e.Span=size;
            } else if(e.WideScore>=.53) {
                e.TokenScore=Math.Min(.4,e.TokenScore);
            }
        }
        public Read Predict(Frame f,Rectangle box) {
            if(f.W<2 || f.H<2 || box.Width<2 || box.Height<2)
                return new Read{Box=box,Reason="Image too small"};
            var e=Locate(f,box);
            double x=e.X,y=e.Y,span=e.Span;
            Recognize(f,e);
            if((Search && e.Sides!=0) || (CompactSearch && (e.Sides==4 || e.Sides==20)))Recenter(f,e);
            e.PrimaryToken=e.Token;e.PrimaryScore=e.TokenScore;
            if(wide!=null && e.Sides!=0)CheckContext(f,e,x,y,span);
            if(e.Sides!=0) {
                CompareReaders(f,e,x,y,span);
                if(Consensus) {
                    Reconcile(e);
                    VerifyFacets(e,Math.Max(box.Width,box.Height));
                }
            }
            string reason=Rejection(e,MinType,MinToken,useLocalAgreement);
            return new Read{Box=box,Center=new Point((int)Math.Round(e.X),(int)Math.Round(e.Y)),
                Sides=e.Sides,Guess=e.Value,Accepted=reason=="",Reason=reason,
                Score=Math.Min(e.TypeScore,e.TokenScore),Evidence=e};
        }
    }
}
