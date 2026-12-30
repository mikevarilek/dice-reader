using System;
using System.Drawing;
using System.Linq;
using System.Windows.Forms;

namespace Dice {
    sealed class LabelWindow : Form {
        readonly LabelSession data;
        readonly PictureBox photo=new PictureBox(),loupe=new PictureBox();
        readonly Label heading=new Label(),score=new Label(),summary=new Label(),message=new Label(),tips=new Label();
        readonly TextBox set=new TextBox(),light=new TextBox();
        readonly Color green=Color.FromArgb(107,232,191),gold=Color.FromArgb(255,190,108);
        readonly Panel panel=new Panel();
        Point? drag;
        bool dirty;

        public LabelWindow(LabelSession session) {
            data=session;
            Text="Label snapshot";
            AutoScaleMode=AutoScaleMode.None;
            ClientSize=new Size(1100,680);MinimumSize=new Size(880,665);
            StartPosition=FormStartPosition.CenterParent;
            BackColor=Color.FromArgb(16,22,30);ForeColor=Color.White;
            Font=new Font("Segoe UI",14,FontStyle.Regular,GraphicsUnit.Pixel);
            panel.BackColor=Color.FromArgb(28,37,49);panel.Dock=DockStyle.Right;panel.Width=330;
            photo.Image=data.Image.Bitmap();photo.SizeMode=PictureBoxSizeMode.Zoom;
            photo.Cursor=Cursors.Cross;
            photo.Anchor=AnchorStyles.Left|AnchorStyles.Top|AnchorStyles.Bottom|AnchorStyles.Right;
            photo.SetBounds(16,57,738,526);
            Controls.AddRange(new Control[]{panel,photo,summary,heading,message});
            heading.SetBounds(18,14,732,38);heading.Font=new Font(Font.FontFamily,21,FontStyle.Bold,GraphicsUnit.Pixel);
            summary.SetBounds(18,596,735,50);summary.ForeColor=green;
            message.SetBounds(18,648,736,30);message.ForeColor=gold;
            foreach(var l in new[]{summary,message,heading})
                l.Anchor=AnchorStyles.Left|AnchorStyles.Right|(l==heading?AnchorStyles.Top:AnchorStyles.Bottom);
            void Place(Control c,int x,int y,int w,int h) {c.SetBounds(x,y,w,h);panel.Controls.Add(c);}
            Place(loupe,16,18,134,134);loupe.SizeMode=PictureBoxSizeMode.Zoom;loupe.BackColor=BackColor;
            Place(score,166,18,155,134);score.ForeColor=gold;
            score.Font=new Font(Font.FontFamily,23,FontStyle.Bold,GraphicsUnit.Pixel);
            Place(tips,16,165,305,253);
            tips.Text="Tab    Change die type\nF1–F6    d4, d6, d8, d10, d12, d20\n0–9    Type printed number\nU    Unreadable       Enter    Add die\n\nA    New box       M    Scoring mark\nArrows    Move      Shift + arrows    Size\nCtrl    Fine adjustment     Del    Skip\nCtrl + Z    Undo        E    Empty tray\n\nF7    Edit set and lighting\nEsc    Leave without labels";
            Place(new Label{Text="Set ID"},16,430,80,26);Place(set,103,427,210,26);
            Place(new Label{Text="Lighting"},16,465,80,26);Place(light,103,462,210,26);
            set.Text=data.Set;light.Text=data.Lighting;set.TabIndex=0;light.TabIndex=1;
            set.TextChanged+=(s,e)=>dirty=true;
            light.TextChanged+=(s,e)=>dirty=true;
            Button ButtonAt(string text,int y,Action click) {
                var b=new Button{Text=text,FlatStyle=FlatStyle.Flat,BackColor=Color.FromArgb(45,59,75)};
                b.FlatAppearance.BorderSize=0;Place(b,16,y,297,38);b.Click+=(s,e)=>Apply(click);return b;
            }
            ButtonAt("Add die     Enter",508,data.Add);
            var save=ButtonAt("Save labels     Ctrl + S",554,Save);
            save.BackColor=green;save.ForeColor=BackColor;
            ButtonAt("Open snapshot folder",600,()=>System.Diagnostics.Process.Start("explorer.exe","\""+data.Folder+"\""));
            photo.Paint+=PaintBoxes;
            photo.MouseDown+=(s,e)=>{if(e.Button==MouseButtons.Left)drag=PointAt(e.Location);};
            photo.MouseMove+=(s,e)=>{if(drag.HasValue)photo.Invalidate();};
            photo.MouseUp+=(s,e)=>{
                if(!drag.HasValue)return;
                var r=Between(drag.Value,PointAt(e.Location));drag=null;
                Apply(()=>{
                    if(data.EditingMark && data.Body.Contains(r) && Math.Min(r.Width,r.Height)>=2)data.Mark=r;
                    else if(!data.EditingMark)data.SelectBody(r);
                    else throw new ArgumentException("Keep the mark inside the die.");
                });
            };
            FormClosing+=(s,e)=>{
                if(DialogResult!=DialogResult.OK && dirty &&
                   MessageBox.Show(this,"Discard your labels? The raw photo will stay saved.","Label snapshot",
                       MessageBoxButtons.YesNo,MessageBoxIcon.Question,MessageBoxDefaultButton.Button2)!=DialogResult.Yes)
                    e.Cancel=true;
            };
            Shown+=(s,e)=>{ActiveControl=save;};
            RefreshLabels();
        }

        void Save() {data.Set=set.Text;data.Lighting=light.Text;data.Save();DialogResult=DialogResult.OK;}
        void Apply(Action edit) {
            try {
                edit();dirty=true;message.Text="";RefreshLabels();
            } catch(Exception ex) {message.Text=ex.Message;}
        }
        void RefreshLabels() {
            bool selected=!data.Body.IsEmpty;
            heading.Text=data.Empty?"Empty tray":selected?
                "Die "+(data.Items.Count+1)+(data.Suggested?"    /    Suggested box":"    /    Drawn box")+
                (data.EditingMark?"    /    Adjust scoring mark":""):
                "A   Add a die     /     "+(data.Items.Count==0?"E   Empty tray":"Ctrl + S   Finish");
            score.Text=selected?"d"+data.Sides+"\n"+(data.Score==""?"–":data.Score=="0" && data.Sides==10?"0 = 10":data.Score):"";
            summary.Text="Added  "+data.Items.Count+"      "+string.Join("     ",data.Items.Select(d=>d.dice_type+" · "+(d.text??"?")));
            var old=loupe.Image;
            loupe.Image=selected?data.Image.Sample(Frame.Square(data.Body,1.25),200,200).Bitmap():null;
            old?.Dispose();photo.Invalidate();
        }
        internal bool HandleKey(Keys key) {
            if(key==(Keys.Control|Keys.S)) {Apply(Save);return true;}
            if(key==Keys.F7){set.Focus();set.SelectAll();return true;}
            if(set.Focused || light.Focused) {
                if(key==Keys.Enter || key==Keys.Escape) {
                    if(set.Focused && key==Keys.Enter)light.Focus();else ActiveControl=panel.Controls.OfType<Button>().First();
                    return true;
                }
                return false;
            }
            Keys code=key&Keys.KeyCode;
            int step=(key&Keys.Control)!=0?1:Math.Max(1,Math.Min(data.Image.W,data.Image.H)/100);
            if(code>=Keys.Left && code<=Keys.Down) {
                Apply(()=>data.Adjust(code==Keys.Left?-step:code==Keys.Right?step:0,
                    code==Keys.Up?-step:code==Keys.Down?step:0,(key&Keys.Shift)!=0));
            } else if(key>=Keys.F1 && key<=Keys.F6)Apply(()=>data.Choose(Personal.Types[key-Keys.F1]));
            else if(key==Keys.Tab || key==(Keys.Shift|Keys.Tab))Apply(()=>data.Choose(
                Personal.Types[(Array.IndexOf(Personal.Types,data.Sides)+(key==Keys.Tab?1:5))%6]));
            else if(key>=Keys.D0 && key<=Keys.D9)Apply(()=>data.Digit(key-Keys.D0));
            else if(key>=Keys.NumPad0 && key<=Keys.NumPad9)Apply(()=>data.Digit(key-Keys.NumPad0));
            else if(key==Keys.Back)Apply(()=>data.Score=data.Score.Length==0?"":data.Score.Substring(0,data.Score.Length-1));
            else if(key==Keys.A)Apply(data.NewBox);
            else if(key==Keys.M)Apply(data.ToggleMark);
            else if(key==Keys.Delete)Apply(data.Skip);
            else if(key==Keys.U)Apply(()=>data.Score="?");
            else if(key==Keys.Enter)Apply(data.Add);
            else if(key==Keys.E)Apply(data.SetEmpty);
            else if(key==(Keys.Control|Keys.Z))Apply(data.Undo);
            else if(key==Keys.Escape)Close();
            else return false;
            return true;
        }
        protected override bool ProcessCmdKey(ref Message msg,Keys key) {
            // A held capture shortcut must not save a label or switch the type.
            if((msg.LParam.ToInt64() & (1L<<30))!=0 && (key==Keys.Space || key==Keys.F2 || key==Keys.Enter))
                return true;
            return HandleKey(key) || base.ProcessCmdKey(ref msg,key);
        }
        Point PointAt(Point p)=>ReaderForm.ToSource(p,photo.ClientSize,data.Image.Full.Size);
        static Rectangle Between(Point a,Point b)=>Rectangle.FromLTRB(Math.Min(a.X,b.X),Math.Min(a.Y,b.Y),Math.Max(a.X,b.X),Math.Max(a.Y,b.Y));
        void PaintBoxes(object sender,PaintEventArgs e) {
            float k=Math.Min((float)photo.Width/data.Image.W,(float)photo.Height/data.Image.H);
            void Outline(Rectangle r,Color color,int width) {
                if(r.IsEmpty)return;
                using(var pen=new Pen(color,width))e.Graphics.DrawRectangle(pen,(photo.Width-data.Image.W*k)/2+r.X*k,
                    (photo.Height-data.Image.H*k)/2+r.Y*k,r.Width*k,r.Height*k);
            }
            foreach(var item in data.Items)Outline(item.Box(),green,2);
            Outline(data.Body,gold,3);Outline(data.Mark,Color.DeepSkyBlue,2);
            if(drag.HasValue)Outline(Between(drag.Value,PointAt(photo.PointToClient(Cursor.Position))),Color.White,2);
        }
        protected override void Dispose(bool disposing) {
            if(disposing){photo.Image?.Dispose();loupe.Image?.Dispose();}
            base.Dispose(disposing);
        }
    }
}
