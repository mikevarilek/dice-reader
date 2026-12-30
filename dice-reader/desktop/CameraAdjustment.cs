using System;
using System.Collections.Generic;
using System.Threading.Tasks;
using Windows.Media.Devices;

namespace Dice {
    // Each descriptor represents a control actually reported by the active driver.
    // Null Automatic means that there is no switch between auto and manual.
    sealed class CameraAdjustment {
        public string Name;
        public double Min, Max, Step, Value;
        public bool? Automatic;
        public bool LogScale;
        public Func<double,bool,Task> Write;

        public double Snap(double x) {
            double step=Step>0 ? Step : (Max-Min)/500;
            return Math.Max(Min,Math.Min(Max,Min+Math.Round((x-Min)/step)*step));
        }
        public double FromSlider(int position) {
            double pct=position/1000.0;
            return Snap(LogScale && Min>0 ? Min*Math.Pow(Max/Min,pct) : Min+pct*(Max-Min));
        }
        public int ToSlider(double x) {
            x=Math.Max(Min,Math.Min(Max,x));
            double pct=LogScale && Min>0 ? Math.Log(x/Min)/Math.Log(Max/Min) : (x-Min)/(Max-Min);
            return (int)Math.Round(pct*1000);
        }

        public static List<CameraAdjustment> Discover(VideoDeviceController driver) {
            var result=new List<CameraAdjustment>();
            // A driver can throw on one optional property while others work.
            bool Probe(Func<CameraAdjustment> read) {
                try {
                    var a=read();
                    if(a==null || !(a.Max>a.Min) || double.IsNaN(a.Value) || double.IsInfinity(a.Value)) return false;
                    result.Add(a);
                    return true;
                } catch(Exception) { return false; }
            }
            void Legacy(string name,Func<MediaDeviceControl> query) {
                Probe(()=>{
                    var c=query();
                    var caps=c.Capabilities;
                    if(!caps.Supported || !c.TryGetValue(out double value)) return null;
                    bool? auto=null;
                    if(caps.AutoModeSupported && c.TryGetAuto(out bool state)) auto=state;
                    return new CameraAdjustment {
                        Name=name,Min=caps.Min,Max=caps.Max,Step=caps.Step,Value=value,Automatic=auto,
                        Write=(v,on)=>{
                            if(on) {
                                if(!c.TrySetAuto(true)) throw new InvalidOperationException("Could not enable automatic mode.");
                            } else {
                                if(auto==true && !c.TrySetAuto(false)) throw new InvalidOperationException("Manual mode unavailable.");
                                if(!c.TrySetValue(v)) {
                                    if(auto==true) c.TrySetAuto(true);
                                    throw new InvalidOperationException("Value refused by camera.");
                                }
                            }
                            return Task.CompletedTask;
                        }
                    };
                });
            }
            bool timed=Probe(()=>{
                var e=driver.ExposureControl;
                if(!e.Supported) return null;
                return new CameraAdjustment {
                    Name="Exposure (ms)",LogScale=true,Min=e.Min.TotalMilliseconds,Max=e.Max.TotalMilliseconds,
                    Step=e.Step.TotalMilliseconds,Value=e.Value.TotalMilliseconds,Automatic=e.Auto,
                    Write=async (ms,on)=>{
                        bool wasAuto=e.Auto;
                        if(wasAuto!=on) await e.SetAutoAsync(on);
                        if(on) return;
                        try {await e.SetValueAsync(TimeSpan.FromTicks((long)Math.Round(ms*TimeSpan.TicksPerMillisecond)));}
                        catch {if(wasAuto) await e.SetAutoAsync(true);throw;}
                    }
                };
            });
            if(!timed) Legacy("Exposure",()=>driver.Exposure);
            Probe(()=>{
                var ev=driver.ExposureCompensationControl;
                if(!ev.Supported) return null;
                return new CameraAdjustment {
                    Name="Exposure bias",Min=ev.Min,Max=ev.Max,Step=ev.Step,Value=ev.Value,
                    Write=async (v,on)=>await ev.SetValueAsync((float)v)
                };
            });
            Legacy("Focus",()=>driver.Focus);
            Legacy("White balance",()=>driver.WhiteBalance);
            Legacy("Brightness",()=>driver.Brightness);
            Legacy("Contrast",()=>driver.Contrast);
            Legacy("Zoom",()=>driver.Zoom);
            Legacy("Backlight",()=>driver.BacklightCompensation);
            Legacy("Hue",()=>driver.Hue);
            Legacy("Pan",()=>driver.Pan);
            Legacy("Tilt",()=>driver.Tilt);
            Legacy("Roll",()=>driver.Roll);
            return result;
        }
    }
}
