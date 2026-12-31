using System;
using System.Drawing;
using System.Windows.Forms;

namespace Dice {
    // Support guidance never rejects a format or changes a model decision.
    static class CameraSupport {
        internal const int MinimumFps=15, TargetPixels=100;

        static bool Fits(int w,int h,int longest,int shortest) =>
            Math.Max(w,h)>=longest && Math.Min(w,h)>=shortest;

        // Respect an explicit saved choice first. Among qualifying modes,
        // prefer 4K, then 1440p, then 1080p.
        internal static int Rank(VideoMode mode) {
            int w=mode.Width,h=mode.Height;
            if(mode.Fps<MinimumFps || !Fits(w,h,1920,1080))return 0;
            if(Fits(w,h,3840,2160))return 3;
            return Fits(w,h,2560,1440)?2:1;
        }

        internal static string FormatNotice(Size sensor,double fps) {
            if(!Fits(sensor.Width,sensor.Height,1920,1080))
                return "Unsupported resolution. Choose at least 1080p and 15 fps.";
            if(fps<=0)return "Frame rate unknown. Choose 15 fps or higher.";
            if(fps<MinimumFps)return "Unsupported frame rate. Select 15 fps or higher.";
            return "";
        }

        internal static string Receiving(Size sensor,double fps) {
            string name=$"Receiving   {sensor.Width} x {sensor.Height}";
            if(FormatNotice(sensor,fps)=="")return name;
            return name+(fps<=0 && Fits(sensor.Width,sensor.Height,1920,1080)?"   /   Rate unknown":"   /   Below minimum");
        }

        internal static string Advice(Size sensor,double fps,Roll result) {
            var message=FormatNotice(sensor,fps);
            int smallest=int.MaxValue;
            if(result!=null)
                foreach(var die in result.Dice)
                    if(die.Box.Width>0 && die.Box.Height>0)
                        smallest=Math.Min(smallest,Math.Min(die.Box.Width,die.Box.Height));
            if(smallest<TargetPixels) {
                if(message.Length>0)message+="  ";
                message+=$"Smallest box {smallest} px. Move closer for {TargetPixels} px.";
            }
            return message;
        }
    }

    sealed partial class ReaderForm {
        void EnableCameraAdvice(Func<VideoMode> activeMode) {
            // Use a separate strip so the warning never hides a die, changes
            // the saved pixels or displaces controls in the status panel.
            var hint=TextAt(this,"",canvas.Left,footer.Top-44,canvas.Width,40,14,Amber,true);
            hint.Anchor=AnchorStyles.Left|AnchorStyles.Right|AnchorStyles.Bottom;
            hint.Visible=false;
            canvas.Invalidated+=(s,e)=>{
                if(Editor!=null)return;
                var mode=activeMode();
                string text=mode==null || current==null ? "" : CameraSupport.Advice(cameraSize,mode.Fps,shown);
                if(hint.Text==text)return;
                hint.Text=text;
                hint.Visible=text.Length>0;
                canvas.Height=footer.Top-canvas.Top-10-(text.Length>0?40:0);
            };
        }
    }
}
