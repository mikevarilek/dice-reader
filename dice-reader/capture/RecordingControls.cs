using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Windows.Forms;

namespace Dice {
    sealed partial class ReaderForm {
        Button recordButton;
        VideoRecording recording;
        RecordingFeed feed;
        bool finishing;
        readonly Timer recordingTimer=new Timer {Interval=250};
        string Recordings => Path.Combine(captureRoot==null?Local:Path.GetDirectoryName(captureRoot),"recordings");

        void OpenRecordings() {
            Directory.CreateDirectory(Recordings);
            Process.Start(new ProcessStartInfo(Recordings){UseShellExecute=true});
        }

        void ToggleRecording() {
            if(recording!=null) {StopRecording();return;}
            if(!compact || camera==null || cameraSize.IsEmpty || !automatic.Fresh(CaptureTime)) {
                caption.Text="Start the camera and wait for video before recording.";
                return;
            }
            recording=new VideoRecording(Recordings,cameraSize.Width,cameraSize.Height,camera.Active?.Fps??0,new {
                session,started_utc=DateTime.UtcNow.ToString("O"),reader_sha256=readerHash,model_sha256=modelHashes,
                camera_fps=camera.Active?.Fps,settings=CameraSettings(camera),
                tray_xywh=trayArea.IsEmpty?null:ReaderLog.Box(trayArea),reference_at_start=empty!=null
            });
            try {feed=camera.StartFeed(recording);}
            catch {
                recording.Stop();
                recording=null;
                throw;
            }
            diagnostics?.Event("recording_started",rollId,new {clip=recording.Name,fps=recording.Fps});
            recordButton.BackColor=Color.FromArgb(163,45,51);
            caption.Text=$"Recording full view at up to {recording.Fps} fps without sound. F9 stops.";
            recordingTimer.Start();
            UpdateRecording();
        }

        void RecordFrame(Frame raw,Frame view) {
            if(recording==null || finishing)return;
            recording.Observe(raw,view,rollId);
            if(automatic.Decision!=null && !ReferenceEquals(automatic.Decision,recordedDecision)) {
                recordedDecision=automatic.Decision;
                recording.Mark("decision",rollId,automatic.Selected,result:recordedDecision);
            }
        }
        Roll recordedDecision;

        void StopRecording() {
            if(recording==null || finishing)return;
            finishing=true;
            try {feed.Dispose();}
            catch(Exception ex) {diagnostics?.Error("recording_detach",ex,rollId);}
            recording.Stop();
            recordButton.Enabled=false;
            recordButton.Text="Saving...";
        }

        void UpdateRecording(bool closing=false) {
            if(recording==null)return;
            var clip=recording;
            if(clip.LowSpace || clip.Ended || feed.Failure!=null)StopRecording();
            if(!closing && !clip.Ended) {
                if(!finishing) {
                    long seconds=clip.Elapsed/1000;
                    recordButton.Text=$"Stop  {seconds/60:00}:{seconds%60:00}";
                    if(seconds>0)Text=$"Dice Reader   |   Recording   {clip.Rate:0.0} fps   |   Skipped {clip.Dropped}";
                }
                return;
            }
            recordingTimer.Stop();
            try {
                clip.Completion.GetAwaiter().GetResult();
                if(feed.Failure!=null) {
                    diagnostics?.Error("recording_source",feed.Failure,rollId);
                    caption.Text=clip.Written>0?"Camera interrupted. Partial clip saved in Recordings.":"Camera interrupted. No video saved.";
                    return;
                }
                diagnostics?.Event("recording_stopped",rollId,new {clip=clip.Name,frames=clip.Written,dropped=clip.Dropped,fps=clip.Rate});
                caption.Text=clip.Written==0?"No camera frames arrived. No video saved.":
                    (clip.LowSpace?"Video saved. Disk space is low.":$"Video saved in Recordings at {clip.Rate:0.0} fps.")+(clip.Dropped>0?$" Skipped {clip.Dropped} frames.":"");
            } catch(Exception ex) {
                diagnostics?.Error("recording",ex,rollId);
                caption.Text="Video could not be saved. Check disk space and camera format.";
                if(!closing)MessageBox.Show(this,caption.Text+Environment.NewLine+ex.Message,"Recording");
            } finally {
                if(Text.StartsWith("Dice Reader   |   Recording"))Text="Dice Reader";
                recording=null;
                feed=null;
                recordedDecision=null;
                finishing=false;
                recordButton.Enabled=true;
                recordButton.Text="Record   F9";
                recordButton.BackColor=Color.FromArgb(45,59,75);
            }
        }
    }
}
