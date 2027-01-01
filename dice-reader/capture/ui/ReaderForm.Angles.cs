using System;
using System.Drawing;
using System.Globalization;
using System.Windows.Forms;

namespace Dice {
    sealed partial class ReaderForm {
        AngleGuide guide;
        bool anglesVisible;
        WeakReference guideSource;
        enum GuideMethod { Camera, Measure, Known }
        GuideMethod guideChoice;
        bool guideAcross;
        string guideNumber="", guideHeight="";

        // Never reuse a manual calibration for a different camera mode or photo.
        object GuideSource => camera==null ? (object)current : camera.Active;
        Point GuideOffset => camera==null ? Point.Empty : trayArea.Location;
        Size GuideSensor => camera==null ? current?.Full.Size??Size.Empty : cameraSize;
        bool SameView => guide!=null && guide.Sensor==GuideSensor && GuideSource!=null &&
            ReferenceEquals(guideSource.Target,GuideSource);
        internal AngleGuide ActiveGuide {
            get {
                if(!anglesVisible || !SameView)return null;
                // A frame can provide a more precise optical center after the shortcut.
                if(guideChoice==GuideMethod.Camera && camera?.FrameLens?.Sensor==guide.Sensor)
                    return camera.FrameLens;
                return guide;
            }
        }

        void SetGuide(AngleGuide value,GuideMethod choice,string number="",string height="",bool across=false) {
            if(value==null || value.Sensor!=GuideSensor)return;
            guide=value;guideSource=new WeakReference(GuideSource);
            guideChoice=choice;guideNumber=number;guideHeight=height;guideAcross=across;
            anglesVisible=true;
            canvas.Invalidate();
        }

        void ToggleAngles() {
            if(!SameView) {ConfigureAngles(null,true);return;}
            anglesVisible=!anglesVisible;
            canvas.Invalidate();
        }

        void ConfigureAngles() => ConfigureAngles(null);

        internal void ConfigureAngles(Action<Form> inspect,bool shortcut=false,Func<AngleGuide> testLens=null) {
            var sensor=GuideSensor;
            var sourceAtOpen=GuideSource;
            if(sensor.IsEmpty || current==null) {
                MessageBox.Show(this,"Start the camera or open a photo first.","Angle guides");
                return;
            }
            bool estimated=false;
            var driver=testLens!=null?testLens():camera?.FindLens(out estimated);
            if(driver?.Sensor!=sensor)driver=null;
            if(shortcut && driver!=null) {
                SetGuide(driver,GuideMethod.Camera);
                return;
            }
            bool restore=SameView && guideChoice!=GuideMethod.Camera;
            var method=restore?guideChoice:driver!=null?GuideMethod.Camera:GuideMethod.Measure;
            using(var dialog=new Form {
                Text="Angle guides", ClientSize=new Size(522,448), StartPosition=FormStartPosition.CenterParent,
                FormBorderStyle=FormBorderStyle.FixedDialog, MaximizeBox=false, MinimizeBox=false,
                BackColor=Ink, ForeColor=Color.White, Font=Face(14), ShowInTaskbar=false
            })
            using(var retry=new Timer {Interval=250}) {
                var title=TextAt(dialog,"",22,10,478,34,20,Color.White,true);
                var subtitle=TextAt(dialog,"",22,46,478,51,15,Gray);
                var help=TextAt(dialog,"",22,103,478,60,15,Color.White);
                var width=Add(dialog,new TextBox{Font=Face(17),MaxLength=12},22,197,226,32);
                var height=Add(dialog,new TextBox{Font=Face(17),MaxLength=12},272,197,226,32);
                var first=TextAt(dialog,"Width visible on the mat",22,168,226,26,14,Color.White,true);
                var second=TextAt(dialog,"Height of lens above mat",272,168,226,26,14,Color.White,true);
                var angle=Add(dialog,new TextBox{Font=Face(17),MaxLength=12},22,197,156,32);
                var label=TextAt(dialog,"Angle in degrees",22,168,156,26,14,Color.White,true);
                var direction=new ComboBox();
                SelectAt(dialog,direction,195,197,303,"Corner to corner (diagonal)","Left to right (horizontal)");
                var summary=TextAt(dialog,"",22,169,478,56,17,Teal,true);
                var feedback=TextAt(dialog,"",22,229,478,40,14,Teal,true);
                bool edited=false,changing=false;
                Action<GuideMethod> choose=null;
                var measure=ActionAt(dialog,"Measure instead",22,280,224,()=>choose(GuideMethod.Measure));
                var automatic=ActionAt(dialog,"Use camera",22,280,224,()=>choose(GuideMethod.Camera));
                var known=ActionAt(dialog,"Enter a known angle",260,280,240,()=>choose(GuideMethod.Known));
                TextAt(dialog,"Aim straight down. Press G to hide or show the rings. Check again if you change the zoom.",22,325,478,52,14,Gray);
                var show=ActionAt(dialog,"Show guides",338,391,162,()=>dialog.DialogResult=DialogResult.OK,true);
                var hide=ActionAt(dialog,"Hide guides",22,391,138,()=>dialog.DialogResult=DialogResult.No);
                hide.Visible=ActiveGuide!=null;
                var cancel=ActionAt(dialog,"Cancel",189,391,121,()=>dialog.DialogResult=DialogResult.Cancel);
                dialog.AcceptButton=show;
                dialog.CancelButton=cancel;
                AngleGuide candidate=null;
                double Number(string text) {
                    double.TryParse(text,NumberStyles.AllowDecimalPoint,CultureInfo.CurrentCulture,out double value);
                    return value;
                }
                void UpdateGuide() {
                    candidate=method==GuideMethod.Camera?driver:method==GuideMethod.Measure?
                        AngleGuide.Measured(sensor,Number(width.Text),Number(height.Text)):
                        AngleGuide.FromField(sensor,Number(angle.Text),direction.SelectedIndex==0);
                    show.Enabled=candidate!=null;
                    feedback.ForeColor=show.Enabled ? Teal : Gray;
                    feedback.Text=method==GuideMethod.Camera?$"Full image    {sensor.Width} × {sensor.Height} pixels":
                        show.Enabled?$"The camera sees {candidate.Horizontal:0.#}° from left to right.":
                        method==GuideMethod.Measure?"Use the same units for both, such as inches or centimeters.":
                        "Enter an angle between 2° and 165°.";
                }
                void Prefill() {
                    if(driver==null || edited)return;
                    changing=true;
                    angle.Text=(direction.SelectedIndex==0?driver.Diagonal:driver.Horizontal).ToString("0.##");
                    changing=false;
                }
                choose=next=>{
                    method=next;
                    bool auto=method==GuideMethod.Camera, measuring=method==GuideMethod.Measure;
                    first.Visible=width.Visible=second.Visible=height.Visible=measuring;
                    label.Visible=angle.Visible=direction.Visible=method==GuideMethod.Known;
                    automatic.Visible=driver!=null && !auto;
                    measure.Visible=!measuring;
                    measure.Left=driver!=null && !auto?260:22;
                    measure.Width=measure.Left==260?240:224;
                    known.Visible=method!=GuideMethod.Known;
                    known.Left=driver==null && measuring?22:260;
                    summary.Visible=auto;
                    if(auto) {
                        title.Text=estimated?"Your camera supplied an estimate":"Your camera supplied the settings";
                        subtitle.Text="You can show the guides now. No measurements needed.";
                        help.Text="The rings mark 10°, 20° and 35° from straight down. Dice near the center are seen more directly from above.";
                        summary.Text=$"{driver.Horizontal:0.#}° left to right     /     {driver.Diagonal:0.#}° corner to corner";
                        if(estimated)subtitle.Text="You can use this estimate now. If the camera crops the image, measure the view for a closer match.";
                    } else if(measuring) {
                        title.Text="Measure two distances";
                        subtitle.Text=driver!=null?"Use your own measurements to replace the camera estimate.":
                            camera==null && testLens==null?"For a photo, use the measurements from when it was taken.":
                            "The camera didn’t report its viewing angle. You can find it with a ruler or tape measure.";
                        help.Text="1. Measure the full width you see on the mat, from the left edge of the camera image to the right. Include any area outside the tray.\n2. Measure straight down from the lens to the mat.";
                    } else {
                        title.Text="Use an angle from the camera specs";
                        subtitle.Text="Look for the field of view for your current zoom and picture shape.";
                        help.Text="Choose diagonal if the specs say dFOV, or horizontal for hFOV. If you’re unsure, use the two measurements instead.";
                    }
                    Prefill();
                    UpdateGuide();
                };
                if(restore && method==GuideMethod.Measure) {width.Text=guideNumber;height.Text=guideHeight;}
                if(restore && method==GuideMethod.Known) {
                    direction.SelectedIndex=guideAcross?1:0;
                    angle.Text=guideNumber;edited=true;
                }
                width.TextChanged+=(s,e)=>UpdateGuide();
                height.TextChanged+=(s,e)=>UpdateGuide();
                angle.TextChanged+=(s,e)=>{if(!changing)edited=true;UpdateGuide();};
                direction.SelectedIndexChanged+=(s,e)=>{edited=false;Prefill();UpdateGuide();};
                choose(method);
                // A late frame may supply better data. Never overwrite a user's input.
                if((camera!=null || testLens!=null) && (driver==null || estimated)) {
                    int remaining=20;
                    retry.Tick+=(s,e)=>{
                        if(--remaining==0)retry.Stop();
                        if(!ReferenceEquals(sourceAtOpen,GuideSource)) {retry.Stop();return;}
                        var late=testLens!=null?testLens():camera?.FrameLens;
                        if(late?.Sensor!=sensor)return;
                        retry.Stop();
                        driver=late;estimated=false;
                        bool untouched=!restore && !edited && width.Text=="" && height.Text=="";
                        choose(untouched?GuideMethod.Camera:method);
                    };
                    retry.Start();
                }
                dialog.Shown+=(s,e)=>{if(width.Visible)width.Focus();else if(angle.Visible)angle.Focus();else show.Focus();};
                if(inspect!=null) {
                    dialog.StartPosition=FormStartPosition.Manual;
                    dialog.Location=new Point(-10000,-10000);
                    inspect(dialog);
                }
                var result=dialog.ShowDialog(this);
                if(result==DialogResult.No) {anglesVisible=false;canvas.Invalidate();}
                if(result==DialogResult.OK && ReferenceEquals(sourceAtOpen,GuideSource))
                    SetGuide(candidate,method,method==GuideMethod.Measure?width.Text:angle.Text,height.Text,direction.SelectedIndex==1);
            }
        }
    }
}
