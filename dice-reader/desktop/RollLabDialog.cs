using System;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace Dice {
    sealed partial class ReaderForm {
        void OpenRollLab() {
            if(mixed==null)throw new InvalidOperationException("Roll lab needs the mixed dice models.");
            using(var dialog=new LabDialog(Path.Combine(Root,"RollLab"),mixed))PresentRollLab(dialog);
        }
        void PresentRollLab(LabDialog dialog) {
            bool streaming=timer.Enabled;
            timer.Stop();
            try {
                dialog.ShowDialog(this);
            } finally {
                // The demo uses the same CPU reader but its own frames.
                // Do not carry stale camera votes across the modal window.
                if(streaming && camera!=null && !paused && !locked && !IsDisposed) {
                    burst.Interrupt();
                    ShowInput(null,"CAMERA");
                    ClearResult(empty==null?"Set the empty tray again":
                                burst.Armed?"Waiting for a new roll":"Waiting for a still roll");
                    fresh=clock.ElapsedMilliseconds;
                    timer.Start();
                }
            }
        }

        internal sealed partial class LabDialog : Form {
            static readonly Color Muted=Color.FromArgb(45,59,75),
                Faint=Color.FromArgb(35,46,60),Coral=Color.FromArgb(255,145,137);
            const int SideWidth=328, Gap=16, MarginSize=20;
            enum Request { New, Retry, Camera, SetFace, Batch }

            readonly Random rng=new Random(Guid.NewGuid().GetHashCode());
            readonly RollLab lab;
            readonly PolyReader reader;
            readonly ToolTip hints=new ToolTip();
            readonly Panel[] tiles=new Panel[6];
            readonly Label[] amounts=new Label[6];
            readonly Button[] minus=new Button[6],plus=new Button[6];
            readonly int[] counts={1,1,1,1,1,1};
            readonly ComboBox finish=new ComboBox(),preset=new ComboBox();
            readonly Label cameraLabel;
            readonly Button each,random,clear,roll,retry,done,setFace;
            readonly ContextMenuStrip faceMenu=new ContextMenuStrip{ShowImageMargin=false,ShowCheckMargin=true};
            readonly Panel side=new Panel(),list=new Panel(),inspect=new Panel();
            readonly PictureBox board=new PictureBox(),detail=new PictureBox();
            readonly CheckBox half,guides,boxes;
            readonly Label subtitle,footnote,dimensions,actualTotal,readerTotal,
                summary,selectedDie,selectionStatus,selectionNote;
            int[] lastCounts;
            LabScene scene;
            LabReport report;
            int selected=-1,lastFinish=-1;
            bool working,closing;
            string error;

            static Button Command(Control parent,string text,Action click,bool primary=false) {
                var b=Add(parent,new Button{Text=text,FlatStyle=FlatStyle.Flat,ForeColor=primary?Ink:Color.White,
                    Font=text.Length==0?parent.Font:Face(14,true),BackColor=primary?Teal:Muted,Cursor=Cursors.Hand},0,0,90,36);
                b.FlatAppearance.BorderSize=0;
                b.Click+=(o,e)=>click();
                return b;
            }
            static CheckBox Toggle(Control parent,string text,bool active) {
                return Add(parent,new CheckBox{Checked=active,Text=text,ForeColor=Color.White,
                    Font=Face(14),Cursor=Cursors.Hand},0,0,130,28);
            }
            internal LabDialog(string folder,PolyReader model) {
                reader=model;
                lab=new RollLab(folder);
                SuspendLayout();
                AutoScaleMode=AutoScaleMode.None;
                ClientSize=new Size(1184,788);
                MinimumSize=new Size(992,714);
                StartPosition=FormStartPosition.CenterParent;
                ShowInTaskbar=false;
                Text="Roll lab    /    Dice Reader";
                BackColor=Ink;
                ForeColor=Color.White;
                Font=Face(14);
                TextAt(this,"Roll lab",MarginSize,7,115,46,26,Color.White,true);
                subtitle=TextAt(this,"Synthetic tray    /    Up to 12 dice",142,10,390,42,15,Teal,true);
                cameraLabel=TextAt(this,"Camera",0,0,65,28,14,Gray,true);
                SelectAt(this,preset,0,0,116,"Clean","Soft focus","Light shift");
                preset.AccessibleName="Simulated camera";
                half=Toggle(this,"Half size",false);
                boxes=Toggle(this,"Show boxes",true);
                done=Command(this,"Back to reader",Close);
                CancelButton=done;
                hints.SetToolTip(half,"Read this same tray and empty reference at half the width and height.");
                hints.SetToolTip(preset,"Compare this roll without moving the dice. Soft focus adds blur, noise and JPEG. Light shift adds warmer light after the empty frame.");
                hints.SetToolTip(boxes,"Show the reader's boxes. A dashed box marks a missed die.");
                for(int i=0;i<6;i++)Counter(i);
                each=Command(this,"One each",()=>{SetCounts(Enumerable.Repeat(1,6).ToArray());});
                random=Command(this,"Random mix",RandomMix);
                clear=Command(this,"Clear",()=>SetCounts(new int[6]));
                hints.SetToolTip(each,"Select one of each type.");
                hints.SetToolTip(random,"Choose a new mix and roll immediately.");
                SelectAt(this,finish,0,0,140,new[]{"Mixed colors"}.Concat(lab.Names).ToArray());
                finish.AccessibleName="Dice finish";
                finish.SelectedIndexChanged+=(o,e)=>RefreshSelection();
                roll=Command(this,"Roll 6 dice",()=>Process(Request.New),true);
                retry=Command(this,"Retry values",()=>Process(Request.Retry));
                hints.SetToolTip(retry,"Keep the same numbers and roll them into new positions. You can also change the color.");
                AcceptButton=roll;

                Add(this,board,0,0,1,1);
                board.SizeMode=PictureBoxSizeMode.Zoom;
                board.BackColor=Color.FromArgb(10,15,21);
                board.AccessibleName="Synthetic tray with selectable dice";
                board.Paint+=DrawTray;
                board.MouseClick+=(o,e)=>Pick(e.Location);
                board.MouseMove+=(o,e)=>board.Cursor=Hit(e.Location)>=0?Cursors.Hand:Cursors.Default;
                footnote=TextAt(this,"",0,0,550,29,14,Gray);
                dimensions=TextAt(this,"",0,0,230,29,14,Gray);
                dimensions.TextAlign=ContentAlignment.MiddleRight;

                Add(this,side,0,0,SideWidth,1);
                side.BackColor=PanelColor;
                TextAt(side,"ROLLED",16,9,134,22,13,Gray,true);
                TextAt(side,"READER",170,9,142,22,13,Gray,true);
                actualTotal=TextAt(side,"–",14,29,134,45,34,Color.White,true);
                readerTotal=TextAt(side,"–",168,29,152,45,34,Teal,true);
                summary=TextAt(side,"",16,75,SideWidth-28,30,15,Gray,true);
                var headings=Add(side,new Panel{BackColor=Faint},0,112,SideWidth,30);
                foreach(var pair in new[]{(12,"#"),(50,"Rolled"),(139,"Reader"),(227,"Result")})
                    TextAt(headings,pair.Item2,pair.Item1,0,pair.Item1==12?30:80,30,13,Gray,true);
                Add(side,list,0,142,SideWidth,1);
                list.AutoScroll=true;
                Add(side,inspect,0,0,SideWidth,1);
                inspect.BackColor=Faint;
                selectedDie=TextAt(inspect,"Select a die",13,6,96,29,14,Color.White,true);
                setFace=Command(inspect,"Set face",ShowFaces);
                setFace.SetBounds(109,6,83,28);
                hints.SetToolTip(setFace,"Test a chosen result on this die. All other dice stay put.");
                guides=Toggle(inspect,"Show marks",false);
                guides.SetBounds(SideWidth-125,7,118,26);
                hints.SetToolTip(guides,"Outline the known scoring marks in this close-up.");
                Add(inspect,detail,13,42,144,144);
                detail.BackColor=Ink;
                detail.SizeMode=PictureBoxSizeMode.Zoom;
                detail.Paint+=DrawGuide;
                selectionStatus=TextAt(inspect,"",165,41,151,30,16,Teal,true);
                selectionNote=TextAt(inspect,"",165,74,151,115,14,Color.White);
                selectionNote.TextAlign=ContentAlignment.TopLeft;
                guides.CheckedChanged+=(o,e)=>detail.Invalidate();
                boxes.CheckedChanged+=(o,e)=>board.Invalidate();
                void ChangeCamera(object sender,EventArgs e) {
                    if(scene!=null && !working)Process(Request.Camera);
                }
                half.CheckedChanged+=ChangeCamera;
                preset.SelectedIndexChanged+=ChangeCamera;
                SetUpBatch();
                Shown+=(o,e)=>Process(Request.New);
                FormClosing+=(o,e)=>{if(working) {e.Cancel=true;closing=true;}};
                SizeChanged+=(o,e)=>ArrangeControls();
                ArrangeControls();
                RefreshSelection();
                ResumeLayout(false);
            }

            protected override void Dispose(bool disposing) {
                if(disposing) {
                    hints.Dispose();
                    faceMenu.Dispose();
                    trials.Clear();
                    Replace(board,null);
                    Replace(detail,null);
                }
                base.Dispose(disposing);
            }
            static void Replace(PictureBox target,Image next) {
                var previous=target.Image;target.Image=next;previous?.Dispose();
            }

            void Counter(int i) {
                string type="d"+Personal.Types[i];
                tiles[i]=Add(this,new Panel{BackColor=PanelColor},0,0,1,1);
                var tile=tiles[i];
                tile.Paint+=(o,e)=>DrawType(e.Graphics,tile.ClientSize,i);
                minus[i]=Command(tile,"−",()=>Adjust(i,-1));
                plus[i]=Command(tile,"+",()=>Adjust(i,1));
                minus[i].AccessibleName="Remove one "+type;
                plus[i].AccessibleName="Add one "+type;
                amounts[i]=TextAt(tile,"1",0,0,42,28,18,Color.White,true);
                amounts[i].TextAlign=ContentAlignment.MiddleCenter;
                amounts[i].AccessibleName=type+" count";
            }

            void ArrangeControls() {
                int w=ClientSize.Width,h=ClientSize.Height;
                int right=w-MarginSize-SideWidth-Gap;
                int span=right-MarginSize;
                done.SetBounds(w-159,13,139,35);
                boxes.SetBounds(w-281,17,115,28);
                half.SetBounds(w-379,17,94,28);
                preset.SetBounds(w-506,17,116,28);
                cameraLabel.SetBounds(w-570,17,64,28);
                PlaceBatch(span,h);
                for(int i=0;i<6;i++) {
                    int l=i*(span+8)/6,r=(i+1)*(span+8)/6-8,d=r-l;
                    tiles[i].SetBounds(MarginSize+l,64,d,75);
                    int button=d<103?23:28;
                    minus[i].SetBounds(4,37,button,30);
                    plus[i].SetBounds(d-button-4,37,button,30);
                    amounts[i].SetBounds(button+4,36,d-2*(button+4),32);
                    tiles[i].Invalidate();
                }
                bool narrow=span<680;
                random.Text=narrow?"Random":"Random mix";
                int gap=narrow?5:8;
                each.SetBounds(MarginSize,150,narrow?81:92,36);
                random.SetBounds(each.Right+gap,150,narrow?101:113,36);
                clear.SetBounds(random.Right+gap,150,narrow?55:67,36);
                roll.SetBounds(right-(narrow?110:147),150,narrow?110:147,36);
                retry.SetBounds(roll.Left-gap-(narrow?105:124),150,narrow?105:124,36);
                finish.SetBounds(clear.Right+gap,154,Math.Min(177,retry.Left-clear.Right-2*gap),28);
                board.SetBounds(MarginSize,200,span,Math.Max(1,h-246));
                footnote.SetBounds(MarginSize,h-43,span-193,33);
                dimensions.SetBounds(right-190,h-43,190,33);
                side.SetBounds(right+Gap,64,SideWidth,h-84);
                ArrangeRows();
                board.Invalidate();
            }

            void ArrangeRows() {
                int available=side.Height-list.Top;
                int count=Math.Max(1,list.Controls.Count);
                int zoomHeight=Math.Min(395,Math.Max(154,available-count*(count<=7?32:26)));
                int listHeight=available-zoomHeight;
                list.Height=listHeight;
                int rowHeight=Math.Max(20,Math.Min(35,listHeight/count));
                int width=SideWidth-(rowHeight*list.Controls.Count>listHeight?SystemInformation.VerticalScrollBarWidth:0);
                for(int i=0;i<list.Controls.Count;i++)
                    list.Controls[i].SetBounds(0,i*rowHeight+list.AutoScrollPosition.Y,width,rowHeight);
                inspect.SetBounds(0,side.Height-zoomHeight,SideWidth,zoomHeight);
                if(zoomHeight>=255) {
                    int size=Math.Min(SideWidth-28,zoomHeight-93);
                    detail.SetBounds((SideWidth-size)/2,37,size,size);
                    selectionStatus.SetBounds(13,zoomHeight-52,113,44);
                    selectionNote.SetBounds(131,zoomHeight-49,SideWidth-141,46);
                    selectionNote.TextAlign=ContentAlignment.MiddleLeft;
                } else {
                    int size=Math.Min(150,zoomHeight-50);
                    detail.SetBounds(12,40,size,size);
                    selectionStatus.SetBounds(23+size,36,SideWidth-size-31,28);
                    selectionNote.SetBounds(23+size,69,SideWidth-size-31,zoomHeight-72);
                    selectionNote.TextAlign=ContentAlignment.TopLeft;
                }
            }

            void SetCounts(int[] next) {
                Array.Copy(next,counts,6);
                RefreshSelection();
            }
            void Adjust(int index,int delta) {
                if(working || counts[index]+delta<0 || counts.Sum()+delta>RollLab.Limit)return;
                counts[index]+=delta;
                RefreshSelection();
            }
            void RandomMix() {
                var next=new int[6];
                int n=rng.Next(2,RollLab.Limit+1);
                int first=rng.Next(6);
                next[first]++;
                next[(first+rng.Next(1,6))%6]++;
                for(int i=2;i<n;i++)next[rng.Next(6)]++;
                SetCounts(next);
                Process(Request.New);
            }

            void RefreshSelection() {
                int n=counts.Sum();
                bool same=lastCounts!=null && lastCounts.SequenceEqual(counts);
                bool editable=!working && !Reviewing;
                subtitle.Text=$"Synthetic   /   {n} of {RollLab.Limit}";
                finish.Enabled=each.Enabled=random.Enabled=clear.Enabled=half.Enabled=preset.Enabled=editable;
                roll.Enabled=!working && n>0;
                retry.Enabled=editable && same;
                setFace.Enabled=editable && same && lastFinish==finish.SelectedIndex-1 &&
                    selected>=0 && selected<report.Count;
                roll.Text=working?"Reading…":Reviewing?"New roll":n==0?"Roll":n==1?"Roll 1 die":"Roll "+n+" dice";
                for(int i=0;i<6;i++) {
                    amounts[i].Text=counts[i].ToString();
                    amounts[i].ForeColor=counts[i]==0?Gray:Color.White;
                    minus[i].Enabled=editable && counts[i]>0;
                    plus[i].Enabled=editable && n<RollLab.Limit;
                    tiles[i].Invalidate();
                }
                footnote.ForeColor=error!=null?Coral:!same && !working?Amber:Gray;
                footnote.Text=error??(working?"Finding and reading each die…":
                    n==0?"Add at least one die to roll.":
                    !same?"Roll to apply the new dice selection.":
                    finish.SelectedIndex-1!=lastFinish?"Roll or retry to apply the new color.":
                    "Select a die or row to inspect it. Retry keeps the same values.");
                RefreshBatch();
            }

            void PopulateFaces() {
                while(faceMenu.Items.Count>0) {
                    var old=faceMenu.Items[0];
                    faceMenu.Items.RemoveAt(0);
                    old.Dispose();
                }
                var face=scene.Dice[selected].Face;
                for(int i=1;i<=face.sides;i++) {
                    int value=i;
                    string text=face.sides==10 && value==10?"0  (scores 10)":value.ToString();
                    var item=new ToolStripMenuItem(text){Checked=face.value==value,Tag=value};
                    item.Click+=(o,e)=>{if(value!=face.value)Process(Request.SetFace,value);};
                    faceMenu.Items.Add(item);
                }
            }
            void ShowFaces() {
                PopulateFaces();
                faceMenu.Show(setFace,new Point(0,setFace.Height));
            }

            void Process(Request request,int value=0) {
                if(working)return;
                if(Reviewing) {
                    if(request!=Request.New)return;
                    ToggleBatch();
                }
                int target=selected;
                int style=finish.SelectedIndex-1;
                int[] selection=(int[])counts.Clone();
                bool reduced=half.Checked;
                var camera=(LabCamera)preset.SelectedIndex;
                working=true;
                error=null;
                RefreshSelection();
                var next=scene;
                void Publish(LabReport result,Exception failure) {
                    bool another=false;
                    try {
                        if(closing || IsDisposed)return;
                        if(failure!=null) {
                            if(testing)ReviewTrials();
                            if(report!=null) {
                                half.Checked=report.Image.W!=RollLab.Width;
                                preset.SelectedIndex=(int)report.Camera;
                            }
                            error="Roll failed. Try again.";
                            MessageBox.Show(this,failure.Message,"Roll lab",MessageBoxButtons.OK,MessageBoxIcon.Warning);
                            return;
                        }
                        if(request==Request.Batch) {
                            trials.Add((next,result));
                            lastCounts=selection;lastFinish=style;
                            another=!cancel && trials.Count<Trials;
                            if(!another)ReviewTrials();
                            return;
                        }
                        scene=next;
                        if(request==Request.New || request==Request.Retry) {lastCounts=selection;lastFinish=style;}
                        ShowReport(result,request==Request.SetFace?target:request==Request.Camera?selected:-1);
                    } finally {
                        working=false;
                        if(!IsDisposed) {
                            if(closing)Close();
                            else if(another)Process(Request.Batch);
                            else RefreshSelection();
                        }
                    }
                }
                // A programmatic click can arrive without a WinForms
                // synchronization context. Always return through the owner
                // window before touching controls or releasing the reader.
                Task.Run(()=>{
                    LabReport result=null;
                    Exception failure=null;
                    try {
                        if(request==Request.SetFace) {
                            next=lab.SetFace(scene,target,value);
                        } else if(request!=Request.Camera) {
                            LabFace[] prior=request==Request.Retry?scene.Dice.Select(p=>p.Face).ToArray():null;
                            var picks=prior!=null && style==lastFinish?prior:lab.Choose(rng,selection,style,prior);
                            next=lab.Compose(rng,picks);
                        }
                        result=next.Read(reader,reduced,camera);
                    } catch(Exception ex) {failure=ex;}
                    try {BeginInvoke(new Action(()=>Publish(result,failure)));}
                    catch(InvalidOperationException) when(IsDisposed || !IsHandleCreated) {}
                });
            }

            static Color VerdictColor(LabVerdict state) {
                return state==LabVerdict.Match?Teal:state==LabVerdict.Check || state==LabVerdict.Missed?Amber:Coral;
            }
            static string Reading(LabRow row) => row.Seen==null?"–":!row.Seen.Accepted?"?":row.Seen.Text;

            void ShowReport(LabReport result,int previous) {
                report=result;
                Replace(board,result.Image.Bitmap());
                dimensions.Text=$"{result.Image.W} × {result.Image.H}    /    {result.Milliseconds} ms";
                actualTotal.Text=result.TrueTotal.ToString();
                readerTotal.Text=result.Reader.Total?.ToString()??"–";
                bool mismatch=result.Rows.Any(r=>r.Verdict==LabVerdict.Wrong || r.Verdict==LabVerdict.Extra);
                summary.ForeColor=readerTotal.ForeColor=result.Exact?Teal:mismatch?Coral:Amber;
                bool sameTotal=result.Reader.Total==result.TrueTotal;
                summary.Text=result.Exact?(result.Count==1?"1 die matched":$"All {result.Count} matched"):
                    $"{result.Correct} of {result.Count} matched   /   "+
                    (result.Reader.Total==null?"No total":sameTotal?"Same sum":"Wrong total");
                hints.SetToolTip(summary,!result.Exact && sameTotal?
                    "The sum matches but at least one die is wrong. Check the individual results.":result.Reader.Status);
                list.SuspendLayout();
                list.AutoScrollPosition=Point.Empty;
                while(list.Controls.Count>0)list.Controls[0].Dispose();
                for(int i=0;i<result.Rows.Count;i++) {
                    var row=result.Rows[i];
                    int index=i;
                    var button=Command(list,"",()=>SelectRow(index));
                    button.Paint+=(o,e)=>DrawRow(e.Graphics,button.ClientRectangle,index,row);
                    button.AccessibleName=$"Die {i+1}, rolled {row.Actual?.Face.Text??"none"}, reader {Reading(row)}, {row.Verdict}";
                }
                ArrangeRows();
                list.ResumeLayout(true);
                int focus=previous>=0 && previous<result.Rows.Count?previous:
                    Math.Max(0,result.Rows.FindIndex(r=>r.Verdict!=LabVerdict.Match));
                SelectRow(focus);
            }

            void SelectRow(int index) {
                if(report==null || index<0 || index>=report.Rows.Count)return;
                selected=index;
                for(int i=0;i<list.Controls.Count;i++)
                    list.Controls[i].BackColor=i==selected?Color.FromArgb(47,66,81):i%2==0?PanelColor:Faint;
                list.ScrollControlIntoView(list.Controls[index]);
                var row=report.Rows[index];
                var die=row.Actual?.Face;
                selectedDie.Text=die==null?"Extra box":$"{index+1}  /  {lab.Names[die.Finish]}";
                selectionStatus.ForeColor=VerdictColor(row.Verdict);
                selectionStatus.Text=row.Verdict==LabVerdict.Missed?"Missed die":
                    row.Verdict==LabVerdict.Extra?"Extra box":row.Verdict==LabVerdict.Check?"No decision":
                    row.Verdict==LabVerdict.Wrong?(row.Seen.Sides!=die.sides?"Wrong type":"Wrong value"):"Match";
                selectionNote.Text=die==null?"No simulated die at this box.":
                    row.Seen==null?$"Rolled {die.Text}. No matching box found.":
                    !row.Seen.Accepted?$"Rolled {die.Text}.\r\n{row.Seen.Reason}.":
                    row.Verdict==LabVerdict.Wrong?$"Rolled {die.Text}.\r\nRead {row.Seen.Text}.":
                    die.sides==4?$"d4   {die.value}\r\nThree marks at the tip.":
                    die.sides==10 && die.value==10?"d10   10\r\nPrinted 0 scores 10.":
                    $"{die.Text}\r\nRead the top face.";
                guides.Enabled=die!=null;
                var box=ZoomBox(row);
                Replace(detail,report.Image.Sample(box,box.Width,box.Height).Bitmap());
                RefreshSelection();
                board.Invalidate();
            }

            static Rectangle ZoomBox(LabRow row) => Frame.Square(row.Actual?.Box??row.Box,1.18);
        }
    }
}
