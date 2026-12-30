using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Web.Script.Serialization;

namespace Dice {
    // Never prefill the predicted face or count a proposal as a human label.
    sealed class LabelSession {
        internal readonly Frame Image;
        internal readonly string Folder;
        readonly string session,rollId,id;
        readonly bool synthetic;
        readonly List<Rectangle> pending;
        internal readonly List<Observation> Items=new List<Observation>();
        readonly Dictionary<Observation,Rectangle> origins=new Dictionary<Observation,Rectangle>();
        Rectangle proposal;
        internal Rectangle Body,Mark;
        internal bool Suggested,EditingMark,Empty;
        internal int Sides;
        internal string Score="",Set,Lighting;
        internal int Remaining => pending.Count;

        internal LabelSession(Frame image,string folder,string session,string roll,string id,bool synthetic,
            Rectangle[] proposals,string set,string lighting,int sides) {
            Image=image;Folder=folder;this.session=session;rollId=roll;this.id=id;this.synthetic=synthetic;
            Set=set;Lighting=lighting;Sides=sides;
            pending=proposals.Where(r=>image.Full.Contains(r) && Math.Min(r.Width,r.Height)>=4)
                .OrderBy(r=>r.Left).ThenBy(r=>r.Top).ToList();
            Next();
        }

        void Next() {
            Body=Mark=Rectangle.Empty;Score="";Suggested=EditingMark=false;
            if(pending.Count>0) {
                Body=proposal=pending[0];pending.RemoveAt(0);Suggested=true;
            }
        }
        internal void Skip() {Next();}
        internal void Choose(int sides) {Sides=sides;Score="";}
        internal void Digit(int digit) {
            if(Score=="?" || Score=="0" || Score.Length>=2)Score="";
            Score+=digit.ToString();
        }
        internal void NewBox() {
            if(Suggested)pending.Insert(0,proposal);
            int width=Math.Max(4,Math.Min(Image.W,Image.H)/6);
            SelectBody(new Rectangle((Image.W-width)/2,(Image.H-width)/2,width,width));
        }
        internal void SelectBody(Rectangle box) {
            if(!Image.Full.Contains(box) || Math.Min(box.Width,box.Height)<4)
                throw new ArgumentException("The die box must fit inside the photo.");
            Empty=false;Body=box;Mark=Rectangle.Empty;Score="";Suggested=EditingMark=false;
        }
        internal void ToggleMark() {
            if(Body.IsEmpty)throw new ArgumentException("Add a die box first.");
            EditingMark=!EditingMark;
            if(EditingMark && Mark.IsEmpty)
                Mark=Rectangle.Inflate(Body,-Body.Width/4,-Body.Height/4);
        }
        internal void Adjust(int dx,int dy,bool resize) {
            if(Body.IsEmpty)NewBox();
            var r=EditingMark?Mark:Body;
            var bounds=EditingMark?Body:Image.Full;
            int min=EditingMark?2:4;
            if(resize) {
                r.Width=Math.Max(min,Math.Min(bounds.Right-r.X,r.Width+dx));
                r.Height=Math.Max(min,Math.Min(bounds.Bottom-r.Y,r.Height+dy));
            } else {
                r.X=Math.Max(bounds.Left,Math.Min(bounds.Right-r.Width,r.X+dx));
                r.Y=Math.Max(bounds.Top,Math.Min(bounds.Bottom-r.Height,r.Y+dy));
            }
            if(EditingMark)Mark=r;
            else if(r!=Body) {Body=r;Mark=Rectangle.Empty;}
            // A nudged proposal is still assisted.
        }
        internal void Add() {
            if(Body.IsEmpty)throw new ArgumentException("Press A to add a die.");
            bool zero=Sides==10 && Score=="0";
            int? value=null;
            if(Score!="?") {
                if(!int.TryParse(Score,out int v) || (!zero && (v<1 || v>Sides)))
                    throw new ArgumentException("Enter a valid d"+Sides+" value or press U.");
                value=zero?10:v;
            }
            if(Items.Any(d=>Tray.IoU(Body,d.Box())>.5))throw new ArgumentException("This box overlaps a saved die.");
            var item=Observation.Create(Image.Full,Body,Mark,Sides,value,zero);
            item.suggested=Suggested;
            if(Suggested)origins[item]=proposal;
            Items.Add(item);Next();
        }
        internal void Undo() {
            if(Items.Count==0)return;
            if(Suggested)pending.Insert(0,proposal);
            var item=Items.Last();Items.RemoveAt(Items.Count-1);
            if(item.suggested)proposal=origins[item];
            Body=item.Box();Mark=Rectangle.Empty;
            var m=item.mark_xywh;
            if(m!=null)Mark=new Rectangle(m[0],m[1],m[2],m[3]);
            EditingMark=false;Suggested=item.suggested;
            Sides=int.Parse(item.dice_type.Substring(1));Score="";
        }
        internal void SetEmpty() {
            if(Items.Count>0 || !Body.IsEmpty)throw new ArgumentException("Remove or skip all boxes first.");
            Empty=!Empty;
        }
        internal void Save() {
            if(!Body.IsEmpty)throw new ArgumentException("Press Enter to add this die or Delete to skip the box.");
            if(Items.Count==0 && !Empty)throw new ArgumentException("Press A for a die or E for an empty tray.");
            var json=new JavaScriptSerializer().Serialize(new {session,roll_id=rollId,frame_id=id,
                set=Set.Trim(),lighting=Lighting.Trim(),synthetic,actual="",empty=Empty,dice=Items.ToArray(),schema=2,
                proposal_boxes=Items.Select(item=>{
                    if(!item.suggested)return null;
                    var p=origins[item];
                    return new[]{p.X,p.Y,p.Width,p.Height};
                }).ToArray()});
            string temp=Path.Combine(Folder,Guid.NewGuid().ToString("N")+".tmp");
            try {
                File.WriteAllText(temp,json);
                File.Move(temp,Path.Combine(Folder,"annotation.json"));
            } finally {if(File.Exists(temp))File.Delete(temp);}
        }
    }
}
