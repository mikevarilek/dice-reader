using System.IO;

namespace Dice {
    sealed partial class ReaderForm {
        // Tests and copies launched outside a checkout retain their isolated or
        // per-user storage. The working directory of a Windows shortcut can vary.
        string captureRoot;
        string DataRoot => captureRoot==null ? Local : Path.GetDirectoryName(captureRoot);
        internal string CaptureRoot => captureRoot ?? Path.Combine(Local,"captures");

        internal static string CheckoutCaptures(string applicationFolder) {
            var root = new DirectoryInfo(applicationFolder);
            for(; root!=null; root=root.Parent) {
                if(File.Exists(Path.Combine(root.FullName,"dice-reader","learning","capture_loop.py")) &&
                   File.Exists(Path.Combine(root.FullName,"dice-reader","release","build_capture.py")))
                    return Path.Combine(root.FullName,"local-data","incoming");
            }
            return null;
        }

        // A reviewer can run while the editor is open. Pin the folder until Save or Cancel.
        bool editingSnapshot;
        FileStream editLease;
        void PublishPrediction(string path,string json) {
            if(editingSnapshot)
                editLease=new FileStream(Path.Combine(Path.GetDirectoryName(path),"editing"),
                    FileMode.CreateNew,FileAccess.Write,FileShare.None,1,FileOptions.DeleteOnClose);
            string tmp=path+".tmp";
            File.WriteAllText(tmp,json);
            File.Move(tmp,path);
        }

        internal void ConfigureStorage() { captureRoot=CheckoutCaptures(Root); }
    }
}
