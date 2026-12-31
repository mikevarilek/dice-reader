using System;
using System.Drawing;

namespace Dice {
    sealed partial class PolyReader {
        // Subtract two channels to separate colored paint from the plastic
        // when a bright reflection washes out luminance. Choose one projection
        // from the image alone, before asking any reader for a prediction.
        internal static bool SeparateInk(Frame crop) {
            if (crop.W!=128 || crop.H!=128) throw new ArgumentException("Expected a 128 px print crop.");
            var data=crop.Data;
            int a=0,b=0,range=0,cut=0;
            for(int i=2;i>0;i--)for(int j=0;j<i;j++) {
                var levels=new int[511];
                int n=0;
                for(int y=32;y<96;y++)for(int x=32;x<96;x++) {
                    int p=4*(y*crop.W+x);
                    levels[255+data[p+i]-data[p+j]]++;
                    n++;
                }
                int Percentile(int percent) {
                    int target=n*percent/100;
                    for(int k=0;k<levels.Length;k++)if((target-=levels[k])<0)return k-255;
                    return 255;
                }
                int lo=Percentile(5),hi=Percentile(95);
                if(hi-lo<=range)continue;
                // Ignore neutral highlights. The less common saturated side
                // of the distribution is the print on a two-color face.
                int ink=Percentile(50)>(hi+lo)/2?lo:hi;
                if(Math.Abs(ink)<40)continue;
                range=hi-lo;a=i;b=j;cut=ink*3/10;
            }
            if(range<70)return false;
            for(int p=0;p<data.Length;p+=4) {
                int v=128+5*(data[p+a]-data[p+b]-cut);
                data[p]=data[p+1]=data[p+2]=(byte)Math.Max(0,Math.Min(255,v));
            }
            return true;
        }

        internal Read PredictCapture(Frame image, Rectangle box) {
            var read=Predict(image,box);
            var body=read.Evidence;
            if((read.Reason!="Unclear numeral" && !(read.Accepted && read.Score<.60)) || body.Sides==4 || body.TypeScore<.9 ||
               body.Sides!=body.LocalType || body.LocalScore<.75 || body.Sides!=body.GuardType ||
               body.Span<24 || body.Span>Math.Max(box.Width,box.Height))return read;

            const int n=128;
            int side=(int)(body.Span*n/42);
            var region=new Rectangle((int)body.X-side/2,(int)body.Y-side/2,side,side);
            var crop=image.Sample(region,n,n);
            if(!SeparateInk(crop))return read;

            // Allow room for a dot or underline. Keep the original shape and
            // background votes and require the usual agreement on 6 versus 9.
            var e=new PolyEvidence{Sides=body.Sides,X=n/2,Y=n/2,Span=45,
                TypeScore=body.TypeScore,LocalType=body.LocalType,LocalScore=body.LocalScore,
                GuardType=body.GuardType,GuardScore=body.GuardScore,BackgroundScore=body.BackgroundScore};
            Recognize(crop,e);
            if ((e.Token==6 || e.Token==9) && body.Sides>=9) {
                e.Span=54;
                Recognize(crop,e);
            }
            e.PrimaryToken=e.Token;e.PrimaryScore=e.TokenScore;
            CompareReaders(crop,e,e.X,e.Y,e.Span);
            Reconcile(e);
            bool conflict=read.Accepted && read.Guess!=e.Value && e.TokenScore>=.60;
            if(conflict) {
                // Weak luminance decisions contradicted by the color readers
                // must not leak into a total even if both readings abstain.
                read.Accepted=false;
                read.Reason="Conflicting print";
            }
            if(Rejection(e,MinType,MinToken,useLocalAgreement)!="" || e.TokenScore<.75 ||
                e.Token!=body.Token && body.Token!=21 && body.TokenScore>=.7)return read;

            if(conflict && (e.PrimaryToken!=e.Token ||
               e.Face.Token!=e.Token || e.Alternate.Token!=e.Token))return read;
            double scale=(double)side/n;
            foreach(var v in new[]{e.Face,e.Alternate,e.Upright})if(v!=null) {
                v.X=region.Left+scale*v.X;v.Y=region.Top+scale*v.Y;v.Span*=scale;
            }
            e.X=region.Left+scale*e.X;e.Y=region.Top+scale*e.Y;e.Span*=scale;
            return new Read{Box=box,Center=new Point((int)Math.Round(e.X),(int)Math.Round(e.Y)),
                Sides=e.Sides,Guess=e.Value,Accepted=true,Reason="",
                Score=Math.Min(e.TypeScore,e.TokenScore),Evidence=e};
        }
    }
}
