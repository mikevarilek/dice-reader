using System;

namespace Dice {
    sealed class FaceVote {
        public int Token, Sides;
        public double Score, TypeScore, X, Y, Span;
    }

    sealed partial class PolyReader {
        Network face,apex,alternate,arms,interior,small,oriented;
        float[] armInput;

        internal void LoadReaders(string facePath,string apexPath,string alternatePath,string armsPath=null,
                                  string interiorPath=null,string smallPath=null,string orientedPath=null) {
            if(face!=null || apex!=null || alternate!=null || arms!=null || interior!=null || small!=null || oriented!=null)
                throw new InvalidOperationException("Models already loaded");
            if(facePath!=null)face=new Network(facePath,Angles,2,48,"images","outputs");
            if(apexPath!=null)apex=new Network(apexPath,Angles,2,48,"images","outputs");
            if(alternatePath!=null)alternate=new Network(alternatePath,Views,1,32,"images","outputs");
            if(interiorPath!=null)interior=new Network(interiorPath,Angles,2,48,"images","outputs");
            if(smallPath!=null)small=new Network(smallPath,24,2,32,"images","outputs");
            if(orientedPath!=null)oriented=new Network(orientedPath,Angles,2,48,"images","outputs");
            if(armsPath!=null) {
                arms=new Network(armsPath,24,2,32,"images","outputs");
                armInput=new float[24*2*32*32];
            }
        }

        void DisposeReaders() {
            oriented?.Dispose();small?.Dispose();interior?.Dispose();arms?.Dispose();alternate?.Dispose();apex?.Dispose();face?.Dispose();
        }

        FaceVote ReadFace(Frame f,Network model,double x,double y,double span,bool tip) {
            // The crop includes the facet around the mark. A second channel
            // preserves colored ink at nearly the same brightness as the body.
            double zoom=tip?1.66:1.84;
            for(int i=0;i<Angles;i++)
                Patch(f,x,y,span*(zoom+.12*Math.Cos(i*2.4)),i*2*Math.PI/Angles,true,i);
            var yhat=model.Run(body);
            var vote=new FaceVote();
            int stride=tip?8:36;
            int best=Vote(yhat,Angles,tip?5:26,stride,out vote.Score);
            vote.Token=tip?(best==4?21:best+22):best;
            if(!tip)vote.Sides=Types[Vote(yhat,Angles,7,stride,out vote.TypeScore,0,26)];
            double dx=0,dy=0,scale=0;
            for(int i=0;i<Angles;i++) {
                int k=(i+1)*stride-3;
                double angle=i*2*Math.PI/Angles,c=Math.Cos(angle),s=Math.Sin(angle);
                double width=span*(zoom+.12*Math.Cos(i*2.4));
                dx+=(yhat[k]*c-yhat[k+1]*s)*width;
                dy+=(yhat[k]*s+yhat[k+1]*c)*width;
                scale+=yhat[k+2]/2.5+Math.Log(width/zoom);
            }
            vote.X=x+dx/(9*Angles);vote.Y=y+dy/(9*Angles);
            vote.Span=Math.Exp(scale/Angles);
            return vote;
        }

        // A d4 has three oblique copies of its result. Sweep the tip in
        // 15-degree increments, expanding the foreshortened vertical axis.
        // Views where the text appears upright get the most weight.
        FaceVote ReadArms(Frame f,double x,double y,double span) {
            for(int j=0;j<24;j++)
                Patch(f,x,y,span,j*Math.PI/12,false,j,true);
            var logits=(span<27 && small!=null?small:arms).Run(armInput);
            double norm=0;
            var scores=new double[4];
            for(int j=0;j<24;j++) {
                int k=j*5;
                double weight=Math.Exp(2*Math.Min(2,Math.Max(-2,logits[k+4])));
                norm+=weight;
                double hi=logits[k],sum=0;
                for(int i=1;i<4;i++)hi=Math.Max(hi,logits[k+i]);
                for(int i=0;i<4;i++)sum+=Math.Exp(logits[k+i]-hi);
                for(int i=0;i<4;i++)scores[i]+=weight*Math.Exp(logits[k+i]-hi)/sum;
            }
            int best=0;
            for(int i=1;i<4;i++)if(scores[i]>scores[best])best=i;
            return new FaceVote{X=x,Y=y,Span=span,Token=best+22,Score=scores[best]/norm};
        }

        // Give extra weight to views in which the network sees an upright
        // number. The direction is predicted from the image alone.
        FaceVote ReadUpright(Frame f,double x,double y,double span) {
            for(int i=0;i<Angles;i++)
                Patch(f,x,y,span*(1.87+.15*Math.Cos(i*2.4)),(i+.25)*2*Math.PI/Angles,true,i);
            var logits=oriented.Run(body);
            var scores=new double[26];
            double sum=0;
            for(int i=0;i<Angles;i++) {
                int start=i*36;
                double w=Math.Exp(3*Math.Min(1,Math.Max(-1,logits[start+33])));
                sum+=w;
                double high=logits[start],total=0;
                for(int j=1;j<26;j++)high=Math.Max(high,logits[start+j]);
                for(int j=0;j<26;j++)total+=Math.Exp(logits[start+j]-high);
                for(int j=0;j<26;j++)scores[j]+=w*Math.Exp(logits[start+j]-high)/total;
            }
            int best=0;
            for(int j=1;j<26;j++)if(scores[j]>scores[best])best=j;
            return new FaceVote{X=x,Y=y,Span=span,Token=best,Score=scores[best]/sum};
        }

        void CompareReaders(Frame f,PolyEvidence e,double x,double y,double span) {
            if(face!=null)e.Face=ReadFace(f,face,x,y,span,false);
            if(apex!=null && e.Sides==4)e.Apex=ReadFace(f,apex,x,y,span,true);
            if(alternate!=null || (arms!=null && e.Sides==4)) {
                var a=e.Apex??e.Face;
                double cx=x,cy=y,size=span;
                if(a!=null && a.Span>.58*span && a.Span<1.7*span &&
                    Math.Abs(a.X-x)<.36*span && Math.Abs(a.Y-y)<.36*span) {
                    cx=.25*x+.75*a.X;cy=.25*y+.75*a.Y;size=.35*span+.65*a.Span;
                }
                if(arms!=null && e.Sides==4)e.Arms=ReadArms(f,cx,cy,size);
                if(alternate==null)return;
                for(int i=0;i<Views;i++)
                    Patch(f,cx,cy,size*(1.61+.14*Math.Cos(i*2.4)),(i+.5)*2*Math.PI/Views,false,i);
                var alt=new FaceVote{X=cx,Y=cy,Span=size};
                alt.Token=Vote(alternate.Run(mark),Views,26,26,out alt.Score);
                e.Alternate=alt;
                if(oriented!=null && e.Sides!=4 && NeedsReview(e)) e.Upright=ReadUpright(f,cx,cy,size);
            }
        }

        static bool NeedsReview(PolyEvidence e) {
            if(e.Face==null || e.BackgroundScore>=GuardLimit)return false;
            return e.PrimaryToken!=e.Face.Token || e.Face.Token!=e.Alternate.Token ||
                   Math.Min(e.PrimaryScore,Math.Min(e.Face.Score,e.Alternate.Score))<.80;
        }

        // These are correlated views of one camera exposure. Agreement can
        // rescue a faint symbol, but a plausible rival should block a total.
        static void CombinePrint(PolyEvidence e) {
            var a=e.Alternate;
            var b=e.Face;
            var winner=0;
            double lead=-1;
            for(int i=0;i<3;i++) {
                int t=i==0?e.PrimaryToken:i==1?a.Token:b.Token;
                if(t==21)continue;
                double support=(e.PrimaryToken==t?e.PrimaryScore:0)+(a.Token==t?a.Score:0)+(b.Token==t?b.Score:0);
                if(support>lead) {lead=support;winner=t;}
            }
            if(lead<0) {e.Token=21;e.TokenScore=0;e.Confirmed=false;return;}
            double rival=0,high=0;
            int count=0;
            void Add(int t,double score) {
                if(t==winner) {high=Math.Max(high,score);count++;}
                else if(t!=21)rival=Math.Max(rival,score);
            }
            Add(e.PrimaryToken,e.PrimaryScore);Add(a.Token,a.Score);Add(b.Token,b.Score);
            e.Token=winner;
            // One confident view alone cannot establish a reading.
            bool cue=(winner==6 || winner==9) && e.Sides>=9;
            bool conflict=rival>=.72 || (rival>=.53 && lead<1.52);
            bool agreed=count>=2 && lead/count>=.60 && high>=.65;
            if(cue && (count<3 || lead<2.35))agreed=false;
            var orient=e.Upright;
            if(orient!=null && orient.Token==winner && e.BackgroundScore<.20) {
                // On weak print, require all four readings or three with
                // a very clear upright view. A rotated 6 vs 9 can remain
                // plausible even to the upright model if the cue is clipped.
                if(!cue && count==3 && lead>=1.50 && orient.Score>=.58 && lead+orient.Score>=2.17)
                    agreed=true;
                if(!cue && count==2 && lead>=1.08 && high>=.60 && orient.Score>=.80 && rival<.50)
                    agreed=true;
                if(!cue && count==2 && lead>=1.35 && high>=.75 && orient.Score>=.88 && rival<.62) {
                    agreed=true;
                    conflict=false;
                }
                if(cue && count==3 && lead>=2.04 && orient.Score>=.90 && lead+orient.Score>=3.05)
                    agreed=true;
            }
            // Two independent crop readers can disagree about a rotated
            // numeral. Require two actual six predictions, plus evidence of
            // the same body from both scales. Never turn a nine into a six.
            if(e.Sides==6 && e.LocalType==6 && e.TypeScore>=.95 && e.LocalScore>=.90 &&
               e.GuardType==6 && e.GuardScore>=.80 && orient!=null &&
               orient.Token==6 && orient.Score>=.54 && b.Token==6 && b.Score>=.55 &&
               (a.Token==6 || a.Token==9) && (e.PrimaryToken==6 || e.PrimaryToken==9 ||
               e.PrimaryScore<.35) && orient.Score+b.Score>=1.18 &&
               (a.Token!=9 || a.Score<.70) && (e.PrimaryToken!=9 || e.PrimaryScore<.70)) {
                e.Confirmed=true;e.Token=6;e.TokenScore=(orient.Score+b.Score)*.5;
                e.X=orient.X;e.Y=orient.Y;
                return;
            }
            e.Confirmed=agreed && !conflict;
            e.TokenScore=lead/count;
            if(winner!=e.PrimaryToken) {
                var chosen=a.Token==winner?a:b;
                e.X=chosen.X;e.Y=chosen.Y;
            }
        }

        static void CombineTip(PolyEvidence e) {
            var arm=e.Arms;
            var tip=e.Apex;
            int t=arm.Token;
            double span=arm.Span;
            bool large=span>=27;
            bool tipConfirms=tip.Token==t && tip.Score>=.44;
            bool other=(t==e.Alternate.Token && e.Alternate.Score>=.52) ||
                       (t==e.Face.Token && e.Face.Score>=.52) ||
                       (t==e.PrimaryToken && e.PrimaryScore>=.52);
            bool strongRival=tip.Token!=21 && tip.Token!=t && tip.Score>=.80;
            e.Token=t;
            e.TokenScore=arm.Score;
            e.Confirmed=false;
            // At small scales there may be only three or four pixels along
            // a printed stroke. Require a view of the complete cluster too.
            if(large && arm.Score>=.66 && !strongRival ||
               large && arm.Score>=.48 && tipConfirms && tip.Score>=.85 && other ||
               arm.Score>=.52 && tipConfirms && (large || other) ||
               arm.Score>=.64 && other && !strongRival) {
                e.Confirmed=true;
                e.X=arm.X;e.Y=arm.Y;
            } else if(tip.Token!=21 && tip.Score>=.72 && tip.Token==e.Face.Token &&
                      e.Face.Score>=.58 && tip.Token==e.Alternate.Token && e.Alternate.Score>=.55 &&
                      (!large && arm.Score<.57 || tipConfirms)) {
                e.Confirmed=true;e.Token=tip.Token;e.TokenScore=tip.Score;
                e.X=tip.X;e.Y=tip.Y;
            }
        }

        // A d8 and d20 can both present a hexagonal outline. Consider a
        // correction only for an uncertain silhouette. The two inner views
        // must agree. A single digit on a d20 typically spans 17-23% of the
        // body in training, versus 25-38% on a d8. Use both size estimates.
        internal static void VerifyFacets(PolyEvidence e,double diameter) {
            if(e.TypeScore>=.80 || e.LocalType==0 || e.LocalType!=e.InnerType ||
               e.LocalScore<.60 || e.Confirmed!=true || e.BackgroundScore>=.30)return;
            if(e.Sides==e.InnerType && e.TypeScore>=.55 && e.InnerScore>=.75 && e.LocalScore>=.75) {
                e.FacetsAgree=true;
                return;
            }
            if(e.Sides==e.InnerType && e.Sides==e.GuardType && e.TypeScore>=.65 &&
               e.GuardScore>=.50 && e.InnerScore>=.50 && e.TokenScore>=.70) {
                e.FacetsAgree=true;
                return;
            }
            if(e.Sides!=20 || e.InnerType!=8 || e.InnerScore<.40 || e.Token<1 || e.Token>8 ||
               e.TokenScore<.75 || e.Span<.28*diameter || e.Face.Span<.28*diameter)return;
            e.FacetsAgree=true;
            e.Sides=8;
            e.TypeScore=Math.Min(e.InnerScore,e.LocalScore);
        }

        internal static void Reconcile(PolyEvidence e) {
            if(e.Sides==4)CombineTip(e);
            else CombinePrint(e);
        }
    }
}
