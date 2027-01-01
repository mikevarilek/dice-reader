using System;
using System.Drawing;
using System.Linq;
using System.Windows.Forms;

namespace Dice {
    // Occupies the same client area as the live reader. No second window or
    // nested message loop can advance the camera while the user is reviewing.
    sealed class LabelEditor : UserControl {
        readonly LabelSession data;
        readonly Action<bool> complete;
        readonly Color ink = Color.FromArgb(16,22,30), card = Color.FromArgb(28,37,49),
            accent = Color.FromArgb(107,232,191), gold = Color.FromArgb(255,190,108),
            muted = Color.FromArgb(174,192,208);
        readonly PictureBox photo = new PictureBox(), zoom = new PictureBox();
        readonly TextBox dieSet = new TextBox(), dieId = new TextBox(), set = new TextBox(), lighting = new TextBox();
        readonly Label heading, progress, hint, summary, message, type, number;
        readonly Button primary, noDie, add, details;
        readonly Panel fields;
        Point? drag;
        bool dirty, discard;
        internal LabelSession Session => data;
        internal bool ActiveControlIsTextBox => set.Focused || lighting.Focused || dieSet.Focused || dieId.Focused;

        internal LabelEditor(LabelSession session, Size viewport, Action<bool> finish) {
            data = session;
            complete = finish;
            AutoScaleMode = AutoScaleMode.None;
            Size = viewport;
            BackColor = ink; ForeColor = Color.White;
            Font = new Font("Segoe UI", 14, GraphicsUnit.Pixel);
            const AnchorStyles right = AnchorStyles.Right | AnchorStyles.Top;
            const AnchorStyles wide = AnchorStyles.Left | AnchorStyles.Right;
            int imageWidth = Width-366;
            Label TextAt(Control parent, string text, int x, int y, int w, int h, int px, Color color, bool bold=false) {
                var label = new Label {
                    Text=text, Bounds=new Rectangle(x,y,w,h), ForeColor=color,
                    Font=new Font("Segoe UI",px,bold?FontStyle.Bold:FontStyle.Regular,GraphicsUnit.Pixel),
                    AutoEllipsis=true, TextAlign=ContentAlignment.MiddleLeft
                };
                parent.Controls.Add(label);
                return label;
            }
            Button ButtonAt(Control p, string text, int x, int y, int w, Action action, bool main=false) {
                var button = new Button {
                    Text=text, Bounds=new Rectangle(x,y,w,main?46:35), Cursor=Cursors.Hand,
                    FlatStyle=FlatStyle.Flat, BackColor=main?accent:Color.FromArgb(45,59,75),
                    ForeColor=main?ink:Color.White, TabStop=false,
                    Font=new Font("Segoe UI",14,FontStyle.Bold,GraphicsUnit.Pixel)
                };
                button.FlatAppearance.BorderSize=0;
                button.Click+=(s,e)=>action();
                p.Controls.Add(button);
                return button;
            }

            TextAt(this,"Label dice",22,8,164,48,26,Color.White,true);
            progress = TextAt(this,"",196,10,imageWidth-180,44,15,accent,true);
            progress.Anchor=wide|AnchorStyles.Top;
            ButtonAt(this,"Discard   Esc",Width-147,15,125,Cancel).Anchor=right;
            photo.SetBounds(22,65,imageWidth,Height-212);
            photo.Anchor=wide|AnchorStyles.Top|AnchorStyles.Bottom;
            photo.Image=data.Image.Bitmap();
            photo.SizeMode=PictureBoxSizeMode.Zoom;
            photo.Cursor=Cursors.Cross;
            Controls.Add(photo);
            var footer = new Panel {Bounds=new Rectangle(22,Height-137,imageWidth,118),
                                    BackColor=card,Anchor=wide|AnchorStyles.Bottom};
            Controls.Add(footer);
            heading = TextAt(footer,"",16,6,imageWidth-32,36,20,Color.White,true);
            summary = TextAt(footer,"",16,42,imageWidth-32,39,15,accent);
            message = TextAt(footer,"",16,81,imageWidth-32,30,14,gold);
            foreach (var label in new[]{heading,summary,message}) label.Anchor=wide|AnchorStyles.Top;
            var panel = new Panel {Bounds=new Rectangle(Width-327,65,306,Height-84),
                                   BackColor=card,Anchor=right|AnchorStyles.Bottom};
            Controls.Add(panel);
            zoom.SetBounds(16,16,128,128);zoom.BackColor=ink;zoom.SizeMode=PictureBoxSizeMode.Zoom;
            panel.Controls.Add(zoom);
            TextAt(panel,"DIE",162,19,120,20,12,muted,true);
            type=TextAt(panel,"",160,36,135,41,27,Color.White,true);
            TextAt(panel,"PRINT",162,81,120,20,12,muted,true);
            number=TextAt(panel,"",160,99,130,41,25,gold,true);
            hint=TextAt(panel,"",16,150,274,66,15,Color.White);
            primary=ButtonAt(panel,"",16,222,274,Advance,true);
            noDie=ButtonAt(panel,"No die    N",180,222,110,()=>Edit(data.NoDie));
            noDie.Height=primary.Height;
            add=ButtonAt(panel,"Add a box     A",16,278,133,()=>Edit(data.NewBox));
            ButtonAt(panel,"Undo    Ctrl+Z",157,278,133,()=>Edit(data.Undo));
            TextAt(panel,"Tab    Change type       U    Unreadable\nDelete    Skip box          M    Mark area\nArrows    Move       Shift + arrows    Size\nHold Ctrl for one-pixel adjustments",16,322,279,104,14,muted);
            details=ButtonAt(panel,"Set, die ID and lighting    Ctrl+D",16,419,274,ToggleDetails);
            fields=new Panel {Bounds=new Rectangle(16,457,274,134),Visible=false};
            panel.Controls.Add(fields);
            TextAt(fields,"Default set",0,0,85,34,14,muted);
            TextAt(fields,"Die set",0,32,85,34,14,muted);
            TextAt(fields,"Die ID",0,64,85,34,14,muted);
            TextAt(fields,"Lighting",0,96,85,34,14,muted);
            set.SetBounds(86,5,186,26);dieSet.SetBounds(86,37,186,26);
            dieId.SetBounds(86,69,186,26);lighting.SetBounds(86,101,186,26);
            fields.Controls.AddRange(new Control[]{set,dieSet,dieId,lighting});
            set.Text=data.Set;lighting.Text=data.Lighting;
            dieSet.TextChanged+=(s,e)=>{if(dieSet.Text!=data.DieSet){dirty=true;data.DieSet=dieSet.Text;}};
            dieId.TextChanged+=(s,e)=>{if(dieId.Text!=data.DieId){dirty=true;data.DieId=dieId.Text;}};
            set.TextChanged+=(s,e)=>dirty=true;
            lighting.TextChanged+=(s,e)=>dirty=true;
            photo.Paint+=PaintBoxes;
            photo.MouseDown+=(s,e)=>{if(e.Button==MouseButtons.Left)drag=PointAt(e.Location);};
            photo.MouseMove+=(s,e)=>{if(drag.HasValue)photo.Invalidate();};
            photo.MouseUp+=(s,e)=>{
                if(!drag.HasValue)return;
                Rectangle r=Between(drag.Value,PointAt(e.Location));drag=null;
                Edit(()=>{
                    if(!data.EditingMark)data.SelectBody(r);
                    else if(data.Body.Contains(r) && Math.Min(r.Width,r.Height)>=2)data.Mark=r;
                    else throw new ArgumentException("Keep the mark inside the die.");
                });
            };
            RefreshLabels();
        }

        void ToggleDetails() {
            fields.Visible=!fields.Visible;
            if(fields.Visible) {set.Focus();set.SelectAll();}
            else primary.Focus();
        }

        void Cancel() {
            if (dirty && !discard) {
                discard=true;
                message.Text="Press Esc again to discard this review. Nothing will be saved.";
                return;
            }
            complete(false);
        }
        internal bool AllowClose() {
            if(!dirty || discard)return true;
            Cancel();
            return false;
        }
        void Edit(Action action) {
            discard=false;
            try {
                action();
                dirty=true;
                RefreshLabels();
            } catch(Exception ex) {message.Text=ex.Message;}
        }
        void Advance() {
            if(!data.Body.IsEmpty) {Edit(data.Add);return;}
            try {
                data.Set=set.Text;data.Lighting=lighting.Text;
                data.Save();
            } catch(Exception ex) {data.Log?.Error("labels",ex);message.Text=ex.Message;return;}
            complete(true);
        }
        void RefreshLabels() {
            bool chosen=!data.Body.IsEmpty;
            dieSet.Enabled=dieId.Enabled=chosen;
            dieSet.Text=data.DieSet;
            dieId.Text=data.DieId;
            int rejected=data.NoDieBoxes.Count(),skipped=data.SkippedBoxes.Count();
            progress.Text=chosen?"Box "+(data.Items.Count+rejected+skipped+1)+" of "+data.Total:"Review";
            heading.Text=chosen?(data.EditingMark?"Adjust the scoring mark":
                data.Revisited?"Your last label":data.Proposed?"Check this suggestion":
                data.Suggested?"Check this die":"Label this die"):"Check the photo before saving";
            summary.Text=data.Items.Count==0?(rejected==0?"No labels confirmed yet":""):
                string.Join("      ",data.Items.Select(d=>d.dice_type+" · "+(d.text??"?")));
            if(rejected>0)summary.Text=rejected+" marked No die      "+summary.Text;
            if(skipped>0)summary.Text=skipped+" skipped      "+summary.Text;
            message.Text=chosen?"Type to replace the number. Shift + Tab cycles backward.":
                "Missing a die? Press A or draw a box.";
            type.Text=chosen?"d"+data.Sides:"—";
            number.Text=!chosen || data.Score==""?"—":data.Score=="0" && data.Sides==10?"0 = 10":data.Score;
            hint.Text=chosen?(data.Proposed?"If the type and number match, press Enter. Otherwise correct them first.":"Type the printed number. Use Tab to change the die type."):
                skipped>0?"Skipped boxes need review. Use Ctrl+Z to go back or save a draft.":
                data.Items.Count==0?"No dice selected. Save only if the photo shows no dice.":
                "All boxes reviewed. Press Enter to save and return.";
            noDie.Visible=chosen;
            primary.Width=chosen?156:274;
            primary.Text=chosen?"Confirm    Enter":
                skipped>0?"Save draft      Enter":
                data.Items.Count==0?"Save no dice      Enter":"Save labels      Enter";
            var old=zoom.Image;
            zoom.Image=chosen?data.Image.Sample(Frame.Square(data.Body,1.25),200,200).Bitmap():null;
            old?.Dispose();
            photo.Invalidate();
        }

        internal bool HandleKey(Keys key) {
            if(key==(Keys.Control|Keys.D)) {ToggleDetails();return true;}
            if(ActiveControlIsTextBox) {
                if(key==Keys.Escape || key==Keys.Enter || key==Keys.Tab) {
                    if(set.Focused && dieSet.Enabled && key!=Keys.Escape)dieSet.Focus();
                    else if(dieSet.Focused && key!=Keys.Escape)dieId.Focus();
                    else if((set.Focused || dieId.Focused) && key!=Keys.Escape)lighting.Focus();
                    else ToggleDetails();
                    return true;
                }
                return false;
            }
            if(key==Keys.Escape) {Cancel();return true;}
            discard=false;
            Keys code=key&Keys.KeyCode;
            int step=(key&Keys.Control)!=0?1:Math.Max(1,Math.Min(data.Image.W,data.Image.H)/100);
            if(code>=Keys.Left && code<=Keys.Down)
                Edit(()=>data.Adjust(code==Keys.Left?-step:code==Keys.Right?step:0,
                    code==Keys.Up?-step:code==Keys.Down?step:0,(key&Keys.Shift)!=0));
            else if(key==Keys.Tab || key==(Keys.Shift|Keys.Tab))Edit(()=>data.Cycle(key==Keys.Tab?1:-1));
            else if(key>=Keys.D0 && key<=Keys.D9)Edit(()=>data.Digit(key-Keys.D0));
            else if(key>=Keys.NumPad0 && key<=Keys.NumPad9)Edit(()=>data.Digit(key-Keys.NumPad0));
            else if(key==Keys.Back)Edit(()=>{data.Score=data.Proposed || data.Score.Length==0?"":data.Score.Substring(0,data.Score.Length-1);data.Proposed=false;});
            else if(key==Keys.A)Edit(data.NewBox);
            else if(key==Keys.M)Edit(data.ToggleMark);
            else if(key==Keys.N && !data.Body.IsEmpty)Edit(data.NoDie);
            else if(key==Keys.Delete)Edit(data.Skip);
            else if(key==Keys.U)Edit(()=>{if(data.Body.IsEmpty)data.NewBox();data.Score="?";data.Proposed=false;});
            else if(key==Keys.Enter)Advance();
            else if(key==(Keys.Control|Keys.S)) {
                if(data.Body.IsEmpty)Advance();
                else message.Text="Confirm or skip every box before saving.";
            }
            else if(key==(Keys.Control|Keys.Z))Edit(data.Undo);
            else if(key!=Keys.Space)return false;
            return true;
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
            foreach(var box in data.Upcoming)Outline(box,Color.FromArgb(160,174,192,208),1);
            foreach(var box in data.SkippedBoxes)Outline(box,Color.OrangeRed,2);
            foreach(var box in data.NoDieBoxes) {
                Outline(box,Color.LightCoral,2);
                float x=(photo.Width-data.Image.W*k)/2+box.X*k, y=(photo.Height-data.Image.H*k)/2+box.Y*k;
                using(var pen=new Pen(Color.LightCoral,2)) {
                    e.Graphics.DrawLine(pen,x,y,x+box.Width*k,y+box.Height*k);
                    e.Graphics.DrawLine(pen,x+box.Width*k,y,x,y+box.Height*k);
                }
            }
            foreach(var item in data.Items)Outline(item.Box(),accent,2);
            Outline(data.Body,gold,3);Outline(data.Mark,Color.DeepSkyBlue,2);
            if(drag.HasValue)Outline(Between(drag.Value,PointAt(photo.PointToClient(Cursor.Position))),Color.White,2);
        }
        protected override void Dispose(bool disposing) {
            if(disposing){photo.Image?.Dispose();zoom.Image?.Dispose();}
            base.Dispose(disposing);
        }
    }
}
