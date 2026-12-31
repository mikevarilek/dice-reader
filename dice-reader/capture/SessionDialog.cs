using System;
using System.Drawing;
using System.Windows.Forms;

namespace Dice {
    sealed partial class ReaderForm {
        CaptureCollection collection;
        Label sessionInfo;
        bool NewSession() {
            using(var dialog=new Form {
                Text="New session", ClientSize=new Size(480,358), StartPosition=FormStartPosition.CenterParent,
                FormBorderStyle=FormBorderStyle.FixedDialog, MaximizeBox=false, MinimizeBox=false,
                BackColor=Ink, ForeColor=Color.White, Font=Face(14), ShowInTaskbar=false
            }) {
                TextAt(dialog,"How will you use these rolls?",20,12,440,35,20,Color.White,true);
                var choice=new ComboBox();
                SelectAt(dialog,choice,20,55,440,CaptureCollection.Titles);
                var guide=TextAt(dialog,"",20,90,440,55,14,Teal);
                void Explain() {
                    guide.Text=new[]{
                        "Review these photos and approve examples to improve the reader.",
                        "Use separate sets to compare readers. Label the first photo of every roll.",
                        "Use fresh sets. Keep these photos out of training and comparisons until the final test."
                    }[choice.SelectedIndex];
                }
                Explain();
                choice.SelectedIndexChanged+=(s,e)=>Explain();
                TextAt(dialog,"Set or tray IDs",20,153,440,24,15,Color.White,true);
                var ids=Add(dialog,new TextBox {Font=Face(16),MaxLength=512},20,184,440,28);
                TextAt(dialog,"Separate IDs with commas, for example jade, red-2. The first is the default. Use Ctrl+D to identify each die.",20,216,440,53,14,Gray);
                var startSession=ActionAt(dialog,"Start session",302,302,158,()=>{
                    var next=new CaptureCollection(CaptureRoot,choice.SelectedIndex,ids.Text);
                    next.Register(start:true);
                    collection=next;
                    session=next.Session;
                    setName=next.Sets[0];
                    lighting="";
                    sessionInfo.Text=choice.Text+"  /  "+string.Join(", ",next.Sets);
                    Text="Dice Reader    /    "+sessionInfo.Text;
                    dialog.DialogResult=DialogResult.OK;
                },true);
                var cancel=ActionAt(dialog,"Cancel",174,302,118,()=>dialog.DialogResult=DialogResult.Cancel);
                dialog.AcceptButton=startSession;
                dialog.CancelButton=cancel;
                var previous=collection;
                if(dialog.ShowDialog(this)!=DialogResult.OK)return false;
                // Keep the current locked frame when first choosing a group.
                // A switch after capture must discard old votes and references.
                if(previous!=null && camera!=null) {
                    empty=null;
                    ResetCaptureRoll();
                    if(compact)BeginAutomatic();
                    else {paused=false;pause.Text="Freeze";ReadAgain();}
                }
                return true;
            }
        }
    }
}
