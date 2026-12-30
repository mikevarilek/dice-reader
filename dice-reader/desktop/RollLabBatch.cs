using System;
using System.Collections.Generic;
using System.Drawing;
using System.Linq;
using System.Windows.Forms;

namespace Dice {
    sealed partial class ReaderForm {
        internal sealed partial class LabDialog {
            const int Trials=20;
            readonly List<(LabScene Scene,LabReport Report)> trials=new List<(LabScene,LabReport)>();
            readonly Panel navigation=new Panel();
            readonly ComboBox picker=new ComboBox();
            Button test,before,after,issue;
            Label exact,wrong,withheld;
            bool testing,cancel;
            bool Reviewing => !testing && trials.Count>0;

            void SetUpBatch() {
                test=Command(this,"Test 20",ToggleBatch);
                Add(this,navigation,0,0,1,1);
                exact=TextAt(navigation,"",0,0,73,35,14,Teal,true);
                wrong=TextAt(navigation,"",74,0,77,35,14,Coral,true);
                withheld=TextAt(navigation,"",153,0,96,35,14,Amber,true);
                before=Command(navigation,"‹",()=>Step(-1));
                SelectAt(navigation,picker,0,0,156);
                picker.AccessibleName="Review a test roll";
                picker.SelectedIndexChanged+=(o,e)=>{
                    if(!Reviewing || picker.SelectedIndex<0)return;
                    var trial=trials[picker.SelectedIndex];
                    scene=trial.Scene;
                    ShowReport(trial.Report,-1);
                    issue.Enabled=trials.Where((t,i)=>i!=picker.SelectedIndex).Any(t=>!t.Report.Exact);
                };
                after=Command(navigation,"›",()=>Step(1));
                issue=Command(navigation,"Next issue",()=>Step(1,true));
                before.AccessibleName="Previous test roll";
                after.AccessibleName="Next test roll";
                hints.SetToolTip(issue,"Jump to the next wrong or withheld result.");
            }

            void PlaceBatch(int span,int height) {
                test.SetBounds(cameraLabel.Left-110,13,96,35);
                subtitle.Width=Math.Max(10,test.Left-subtitle.Left-5);
                navigation.SetBounds(MarginSize,height-41,span,36);
                issue.SetBounds(span-98,2,98,31);
                after.SetBounds(issue.Left-42,2,34,31);
                picker.SetBounds(after.Left-161,4,156,27);
                before.SetBounds(picker.Left-39,2,34,31);
            }

            void ToggleBatch() {
                if(testing) {
                    cancel=true;RefreshSelection();
                } else if(Reviewing) {
                    trials.Clear();
                    picker.Items.Clear();
                    RefreshSelection();
                } else if(!working) {
                    testing=true;
                    cancel=false;
                    Process(Request.Batch);
                }
            }

            void Step(int direction,bool problems=false) {
                for(int step=1;step<=trials.Count;step++) {
                    int index=(picker.SelectedIndex+trials.Count+direction*step)%trials.Count;
                    if(!problems || !trials[index].Report.Exact) {
                        picker.SelectedIndex=index;
                        return;
                    }
                }
            }

            static string Outcome(LabReport report) =>
                report.Exact?"Exact":report.Reader.Total.HasValue?"Wrong":"Withheld";

            void ReviewTrials() {
                testing=false;
                if(trials.Count==0)return;
                for(int i=0;i<trials.Count;i++)
                    picker.Items.Add($"#{i+1}   /   {Outcome(trials[i].Report)}");
                int first=trials.FindIndex(t=>!t.Report.Exact && t.Report.Reader.Total.HasValue);
                if(first<0)first=trials.FindIndex(t=>!t.Report.Exact);
                before.Enabled=after.Enabled=trials.Count>1;
                picker.SelectedIndex=Math.Max(0,first);
            }

            void RefreshBatch() {
                test.Text=testing?(cancel?"Stopping…":"Cancel"):Reviewing?"End test":"Test 20";
                test.Enabled=testing?!cancel:!working && counts.Sum()>0;
                hints.SetToolTip(test,testing?"Stop after the current roll and keep the completed results.":
                    Reviewing?"Keep the displayed roll and clear the other results.":
                    "Read 20 synthetic rolls with the selected dice, color, camera preset and resolution.");
                navigation.Visible=Reviewing;
                dimensions.Visible=footnote.Visible=!Reviewing;
                side.Enabled=boxes.Enabled=!testing;
                if(!testing && !Reviewing)return;
                int hits=trials.Count(t=>t.Report.Exact);
                int errors=trials.Count(t=>!t.Report.Exact && t.Report.Reader.Total.HasValue);
                int checks=trials.Count-hits-errors;
                exact.Text=hits+" exact";wrong.Text=errors+" wrong";withheld.Text=checks+" withheld";
                if(testing) {
                    subtitle.Text="Test   /   "+counts.Sum()+" per roll";
                    footnote.Text=$"{exact.Text}      {wrong.Text}      {withheld.Text}";
                    dimensions.Text=$"{trials.Count} of {Trials} complete";
                    board.Invalidate();
                } else {
                    string label=trials.Count==Trials?"Review":"Stopped";
                    subtitle.Text=$"{label}   /   {trials.Count} "+(trials.Count==1?"roll":"rolls");
                }
            }

            void ProgressOverlay(Graphics g) {
                var area=board.ClientRectangle;
                int x=area.Width/2-160,y=area.Height/2;
                using(var shade=new SolidBrush(Color.FromArgb(180,Ink)))
                using(var track=new SolidBrush(Muted))
                using(var active=new SolidBrush(Teal))
                using(var label=Face(22,true))
                using(var note=Face(14)) {
                    g.FillRectangle(shade,area);
                    g.FillRectangle(track,x,y,320,6);
                    g.FillRectangle(active,x,y,320*trials.Count/Trials,6);
                    var center=TextFormatFlags.HorizontalCenter|TextFormatFlags.VerticalCenter;
                    TextRenderer.DrawText(g,cancel?"Finishing this roll…":$"Testing roll {trials.Count+1} of {Trials}",
                        label,new Rectangle(x-40,y-60,400,50),Color.White,center);
                    TextRenderer.DrawText(g,"Cancel keeps the completed rolls.",note,
                        new Rectangle(x-40,y+13,400,35),Gray,center);
                }
            }
        }
    }
}
