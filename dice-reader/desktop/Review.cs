using System;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Windows.Forms;
using System.Collections.Generic;
using System.Web.Script.Serialization;

namespace Dice {
    // Region annotations are supplied explicitly. Never turn a prediction into
    // a reference label merely because the operator saved the frame.
    sealed class Observation {
        public int[] die_xywh {get;set;}
        public int[] mark_xywh {get;set;}
        public string dice_type {get;set;}
        public int? value {get;set;}
        public string text {get;set;}
        public bool readable {get;set;}
        public bool suggested {get;set;}
        public string convention {get;set;}
        public Rectangle Box() => new Rectangle(die_xywh[0],die_xywh[1],die_xywh[2],die_xywh[3]);
        static int[] XYWH(Rectangle r)=>new[]{r.X,r.Y,r.Width,r.Height};
        public static Observation Create(Rectangle bounds,Rectangle die,Rectangle mark,int sides,int? actual,bool zero) {
            if(!Personal.Types.Contains(sides) || actual<1 || actual>sides ||
                (zero && (sides!=10 || actual!=10)))throw new ArgumentException("Check the die and value.");
            if(!bounds.Contains(die) || die.Width<4 || die.Height<4)
                throw new ArgumentException("Draw a box around the entire die.");
            if(!mark.IsEmpty && (!die.Contains(mark) || mark.Width<2 || mark.Height<2))
                throw new ArgumentException("Draw the scoring mark inside the die.");
            return new Observation{dice_type="d"+sides,value=actual,readable=actual.HasValue,
                text=actual.HasValue?(zero?"0":actual.Value.ToString()):null,
                convention=sides==4?"apex":sides==10 && zero?"zero-ten":"top",
                die_xywh=XYWH(die),mark_xywh=actual.HasValue && !mark.IsEmpty?XYWH(mark):null};
        }
    }

    sealed partial class ReaderForm {
        // Optional labels for saved frames. All edits happen on a separate
        // snapshot, so UI timer ticks cannot change what the user is labeling.
        void Review(Frame saved,string path,string savedRoll,string id,Rectangle[] suggested) {
            using(var dialog=new Form{Text="Frame saved locally   /   Optional labels",ClientSize=new Size(1080,650),
                BackColor=Ink,ForeColor=Color.White,Font=Face(14),StartPosition=FormStartPosition.CenterParent,
                FormBorderStyle=FormBorderStyle.FixedDialog,MinimizeBox=false,MaximizeBox=false})
            using(var snapshot=saved.Bitmap()) {
                var items=new List<Observation>();
                var view=Add(dialog,new PictureBox{BackColor=Color.Black,Image=snapshot,SizeMode=PictureBoxSizeMode.Zoom,
                    Cursor=Cursors.Cross},16,53,740,498);
                TextAt(dialog,"Label the actual roll",16,6,500,42,22,Color.White,true);
                var summary=TextAt(dialog,"",16,558,738,34,16,Teal,true);
                TextAt(dialog,"Keep one roll ID for repeated views. Use New roll before a different throw.",16,598,730,30,14,Gray);
                const int x=776;
                TextAt(dialog,"Set or die ID",x,12,120,28,14,Gray);
                var set=Add(dialog,new TextBox{Text=setName,Font=Face(15)},887,13,171,25);
                TextAt(dialog,"Lighting",x,49,110,28,14,Gray);
                var light=Add(dialog,new TextBox{Text=lighting,Font=Face(15)},887,50,171,25);
                var help=TextAt(dialog,"",x,90,286,67,15,Color.White);
                var shape=new ComboBox();
                SelectAt(dialog,shape,x,168,101,"d4","d6","d8","d10","d12","d20");
                shape.SelectedIndex=-1;
                TextAt(dialog,"Score",894,166,78,30,15,Gray);
                var face=Add(dialog,new TextBox{Font=Face(16),MaxLength=2},981,168,77,29);
                var unknown=Add(dialog,new CheckBox{Text="Unreadable",AutoSize=true},x,207,126,28);
                var printed=Add(dialog,new CheckBox{Text="Printed 0",AutoSize=true,Visible=false},932,207,115,28);
                var notes=TextAt(dialog,"",x,286,280,60,14,Amber);
                var clear=Add(dialog,new CheckBox{Text="Empty tray",AutoSize=true},x,349,190,25);
                TextAt(dialog,"Notes or unboxed results",x,386,280,24,14,Gray);
                var answer=Add(dialog,new TextBox{Font=Face(15),Multiline=true},x,414,282,58);
                Rectangle die=Rectangle.Empty,mark=Rectangle.Empty;
                bool drawing=false,usedSuggestion=false,synthetic=demo;
                Point first=Point.Empty,last=Point.Empty;
                Point SourcePoint(Point p)=>ToSource(p,view.ClientSize,saved.Full.Size);
                void Update() {
                    summary.Text=items.Count==0?"No boxes saved yet":string.Join("    ",items.Select(a=>a.dice_type+"  "+(a.text??"?")));
                    help.Text=die.IsEmpty?"Drag around one die, or click a gray box to use it. Add all dice, including misses.":
                        "Optional: drag around the scoring numeral or d4 apex group. Right-click to start over.";
                    notes.Text=die.IsEmpty?"":mark.IsEmpty?"Die selected. Choose a type and score.":"Scoring region selected.";
                    view.Invalidate();
                }
                void ResetBox() {die=mark=Rectangle.Empty;drawing=usedSuggestion=false;shape.SelectedIndex=-1;face.Clear();unknown.Checked=false;printed.Checked=false;Update();}
                view.Paint+=(o,e)=>{
                    float k=Math.Min((float)view.Width/saved.W,(float)view.Height/saved.H);
                    float dx=(view.Width-k*saved.W)/2,dy=(view.Height-k*saved.H)/2;
                    void Outline(Rectangle r,Color c,float w) {
                        if(r.IsEmpty)return;
                        using(var pen=new Pen(c,w))
                            e.Graphics.DrawRectangle(pen,dx+r.X*k,dy+r.Y*k,r.Width*k,r.Height*k);
                    }
                    foreach(var r in suggested) Outline(r,Gray,1);
                    foreach(var a in items)Outline(a.Box(),Teal,2);
                    Outline(die,Amber,2);Outline(mark,Color.DeepSkyBlue,2);
                    if(drawing)Outline(Corners(first,last),Color.White,1);
                };
                view.MouseDown+=(o,e)=>{
                    if(e.Button==MouseButtons.Right) {ResetBox();return;}
                    drawing=true;first=last=SourcePoint(e.Location);
                };
                view.MouseMove+=(o,e)=>{if(drawing) {last=SourcePoint(e.Location);view.Invalidate();}};
                view.MouseUp+=(o,e)=>{
                    if(!drawing)return;
                    drawing=false;
                    var rect=Corners(first,SourcePoint(e.Location));
                    bool click=rect.Width<4 || rect.Height<4;
                    if(die.IsEmpty) {
                        die=click?suggested.FirstOrDefault(r=>r.Contains(first)):rect;
                        usedSuggestion=click && !die.IsEmpty;
                        if(!die.IsEmpty)clear.Checked=false;
                    } else if(!click) mark=Rectangle.Intersect(die,rect);
                    Update();
                };
                unknown.CheckedChanged+=(o,e)=>{face.Enabled=!unknown.Checked;if(unknown.Checked)face.Clear();};
                void ToggleZero() {
                    printed.Visible=shape.SelectedIndex==3 && face.Text=="10";
                    if(!printed.Visible) printed.Checked=false;
                }
                shape.SelectedIndexChanged+=(o,e)=>ToggleZero();
                face.TextChanged+=(o,e)=>ToggleZero();
                ActionAt(dialog,"Add die",x,245,136,()=>{
                    if(shape.SelectedIndex<0) {notes.Text="Choose the die type.";return;}
                    if(items.Any(a=>Tray.IoU(a.Box(),die)>.5)) {notes.Text="Already labeled. Undo to replace it.";return;}
                    if(!int.TryParse(face.Text,out int score) && !unknown.Checked) {notes.Text="Enter a score or choose Unreadable.";return;}
                    try {
                        var a=Observation.Create(saved.Full,die,mark,Personal.Types[shape.SelectedIndex],
                            unknown.Checked?(int?)null:score,printed.Checked);
                        a.suggested=usedSuggestion;
                        items.Add(a);clear.Checked=false;ResetBox();
                    } catch(ArgumentException ex) {notes.Text=ex.Message;}
                },true);
                ActionAt(dialog,"Undo",923,245,135,()=>{
                    if(die.IsEmpty && items.Count>0)items.RemoveAt(items.Count-1);
                    ResetBox();
                });
                ActionAt(dialog,"Open folder",x,488,282,()=>System.Diagnostics.Process.Start("explorer.exe","\""+path+"\""));
                ActionAt(dialog,"Skip labels",x,535,282,dialog.Close);
                ActionAt(dialog,"Save labels",x,583,282,()=>{
                    if(!die.IsEmpty) {notes.Text="Click Add die, or right-click the image to discard the selection.";return;}
                    if(clear.Checked && items.Count>0) {notes.Text="Empty tray conflicts with labeled dice.";return;}
                    if(!clear.Checked && items.Count==0 && string.IsNullOrWhiteSpace(answer.Text)) {
                        notes.Text="Add a die, choose Empty tray, or enter notes. You can also skip labels.";return;
                    }
                    try {
                        File.WriteAllText(Path.Combine(path,"annotation.json"),new JavaScriptSerializer().Serialize(
                            new {session,roll_id=savedRoll,frame_id=id,set=set.Text,lighting=light.Text,synthetic,actual=answer.Text,
                                empty=clear.Checked,dice=items.ToArray(),schema=2}));
                    } catch(Exception ex) when (ex is IOException || ex is UnauthorizedAccessException || ex is InvalidOperationException) {
                        notes.Text="Labels not saved. "+ex.Message;
                        return;
                    }
                    setName=set.Text;lighting=light.Text;
                    dialog.Close();
                },true);
                Update();
                dialog.ShowDialog(this);
            }
        }
    }
}
