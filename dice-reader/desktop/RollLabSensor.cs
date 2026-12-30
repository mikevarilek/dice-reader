using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;
using System.Runtime.CompilerServices;

namespace Dice {
    enum LabCamera { Clean, SoftFocus, LightShift }

    // A deterministic approximation for comparing the same stationary roll.
    // No knowledge of which pixels are background, numbers or dice is used.
    static class LabSensor {
        static readonly ImageCodecInfo Jpeg=ImageCodecInfo.GetImageEncoders().First(c=>c.FormatID==ImageFormat.Jpeg.Guid);

        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        static byte Clamp(int channel) => (byte)Math.Min(255,Math.Max(0,channel));

        // Separable binomial blur. Replicating the edge keeps the image aligned
        // with the empty tray and avoids dark seams at the frame boundary.
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        static int Blur(byte[] src,int a,int b,int c,int d,int e,int offset,bool soft) {
            int near=src[b+offset]+src[d+offset],center=src[c+offset];
            if(!soft)return (near+2*center+2)>>2;
            int far=src[a+offset]+src[e+offset];
            return (far+4*near+6*center+8)>>4;
        }

        public static Frame Capture(Frame source,LabCamera preset,int seed,bool empty) {
            if(preset==LabCamera.Clean)return source;
            bool soft=preset==LabCamera.SoftFocus;
            int w=source.W,h=source.H,stride=w*4;
            var rows=new byte[source.Data.Length];
            var pixels=new byte[source.Data.Length];
            for(int y=0;y<h;y++)for(int x=0;x<w;x++) {
                int center=y*stride+x*4;
                int left=x>0?center-4:center,right=x<w-1?center+4:center;
                int a=x>1?left-4:left,e=x<w-2?right+4:right;
                for(int k=0;k<3;k++)rows[center+k]=(byte)Blur(source.Data,a,left,center,right,e,k,soft);
            }

            // Independent noise and slight exposure jitter on each capture.
            // The light-shift preset also adds a warm edge light after calibration.
            uint state=unchecked((uint)seed*2654435761u+(empty?0x72e8a619u:0xd8643f21u))|1u;
            int exposure=256+(int)(state>>29)-4;
            var gain=new int[w];
            bool warm=preset==LabCamera.LightShift && !empty;
            for(int x=0;x<w;x++)gain[x]=exposure+(warm?4+44*x/w:0);

            for(int y=0;y<h;y++) {
                int row=y*stride,top=y>0?row-stride:row,bottom=y<h-1?row+stride:row;
                int a=y>1?top-stride:top,e=y<h-2?bottom+stride:bottom;
                for(int x=0;x<w;x++) {
                    state^=state<<13;state^=state>>17;state^=state<<5;
                    int grain=((byte)state+(byte)(state>>8)+(byte)(state>>16)-382+16)>>5;
                    int p=x*4,g=gain[x],shift=warm?19:0;
                    int blue=Blur(rows,a,top,row,bottom,e,p,soft);
                    int green=Blur(rows,a,top,row,bottom,e,p+1,soft);
                    int red=Blur(rows,a,top,row,bottom,e,p+2,soft);
                    pixels[row+p]=Clamp(((blue*(g-shift)+128)>>8)+grain);
                    pixels[row+p+1]=Clamp(((green*g+128)>>8)+grain);
                    pixels[row+p+2]=Clamp(((red*(g+shift)+128)>>8)+grain);
                    pixels[row+p+3]=255;
                }
            }
            // In-memory JPEG approximates one compressed webcam frame.
            using(var bitmap=new Frame(w,h,pixels).Bitmap())
            using(var stream=new MemoryStream())
            using(var options=new EncoderParameters(1)) {
                options.Param[0]=new EncoderParameter(Encoder.Quality,85L);
                bitmap.Save(stream,Jpeg,options);
                stream.Position=0;
                using(var decoded=new Bitmap(stream))return Frame.FromBitmap(decoded);
            }
        }
    }
}
