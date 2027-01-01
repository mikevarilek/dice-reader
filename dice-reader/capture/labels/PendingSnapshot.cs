using System;
using System.Drawing.Imaging;
using System.IO;

namespace Dice {
    // Keep the selected exposure and its prediction together until the user saves.
    sealed class PendingSnapshot {
        internal readonly Frame Image, Reference;
        internal readonly string Folder, Id, PredictionJson;
        internal readonly LensSnapshot Lens;
        internal readonly bool Camera;

        internal PendingSnapshot(Frame image,string folder,string id,string predictionJson,
            Frame reference=null,LensSnapshot lens=default,bool camera=false) {
            Image=image; Folder=folder; Id=id; PredictionJson=predictionJson;
            Reference=reference; Lens=lens; Camera=camera;
        }

        internal void Publish(string annotation) {
            var session=Directory.CreateDirectory(Path.GetDirectoryName(Folder));
            // Only complete folders should be visible to capture processing.
            var staging=Path.Combine(session.Parent.FullName,".saving-"+Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(staging);
            try {
                using(var image=Image.Bitmap())image.Save(Path.Combine(staging,"frame.png"),ImageFormat.Png);
                if(Reference!=null)
                    using(var background=Reference.Bitmap())background.Save(Path.Combine(staging,"empty.png"),ImageFormat.Png);
                File.WriteAllText(Path.Combine(staging,"prediction.json"),PredictionJson);
                if(annotation!=null)File.WriteAllText(Path.Combine(staging,"annotation.json"),annotation);
                Directory.Move(staging,Folder);
            } catch {
                foreach(var name in new[]{"frame.png","empty.png","prediction.json","annotation.json"})
                    File.Delete(Path.Combine(staging,name));
                Directory.Delete(staging);
                throw;
            }
        }
    }
}
