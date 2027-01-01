using System;
using System.Collections.Generic;
using System.Drawing;
using System.Diagnostics;
using System.Linq;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;

namespace Dice {
    // Suggestions remain separate from reviewed entries until the user confirms each die.
    sealed class LabelSession {
        internal readonly PendingSnapshot Snapshot;
        internal Frame Image => Snapshot.Image;
        internal string Folder => Snapshot.Folder;
        // Retain the original machine output separately from any corrections
        // when reopening the same held photograph.
        internal Roll Prediction;
        internal ReaderLog Log;
        internal void LogCancelled() => Log?.Event("discarded",rollId,new {frame_id=id});
        internal bool Confirmed;
        readonly string session,rollId,id;
        readonly bool synthetic;
        readonly LensSnapshot optics;
        static bool ValidName(string id) =>
            Regex.IsMatch(id,@"\A[a-z0-9][a-z0-9_-]{0,47}\z") &&
            !Regex.IsMatch(id,@"\A(all|con|prn|aux|nul|com[0-9]|lpt[0-9])\z");
        sealed class Candidate {
            public Rectangle Box, Origin, Mark;
            public int Type;
            public string Text = "", Group="", Identity="";
            public bool Reviewed, NoDie, Skipped;
            public Candidate Revisit(Read[] predictions) {
                if (Origin.IsEmpty) return (Candidate)MemberwiseClone();
                var matches=predictions.Where(r=>Tray.IoU(Origin,r.Box)>.6).ToArray();
                if (matches.Length!=1) return null;
                var copy=(Candidate)MemberwiseClone();
                copy.Origin=matches[0].Box;
                return copy;
            }
        }
        readonly List<Candidate> pending = new List<Candidate>();
        internal bool Revisited, Proposed;
        internal bool SameRoll(string roll) => rollId == roll;
        internal int Total => reviewed.Count + Remaining + (Body.IsEmpty ? 0 : 1);
        internal readonly List<Observation> Items=new List<Observation>();
        readonly List<Candidate> reviewed = new List<Candidate>();
        internal IEnumerable<Rectangle> NoDieBoxes => reviewed.Where(c=>c.NoDie).Select(c=>c.Box);
        internal IEnumerable<Rectangle> SkippedBoxes => reviewed.Where(c=>c.Skipped).Select(c=>c.Box);
        internal bool Complete => !SkippedBoxes.Any();
        Rectangle proposal;
        internal Rectangle Body,Mark;
        internal bool Suggested,EditingMark,Empty;
        internal int Sides;
        internal string Score="",Set,Lighting,DieSet="",DieId="";
        internal int Remaining => pending.Count;
        internal IEnumerable<Rectangle> Upcoming => pending.Select(p => p.Box);

        internal LabelSession(PendingSnapshot snapshot,string session,string roll,bool synthetic,
            Read[] predictions, string set, string lighting, int sides, LabelSession previous = null) {
            Snapshot=snapshot;
            var image=snapshot.Image;
            optics=snapshot.Lens;
            this.session = session; rollId = roll; id = snapshot.Id; this.synthetic = synthetic;
            Set = set; Lighting = lighting; Sides = sides;
            if (previous != null && previous.SameRoll(roll) && previous.Image.Full == image.Full) {
                // A fresh prediction can jitter by a few pixels. Preserve the
                // edited box but link it to the matching proposal on this photo.
                var carried = previous.reviewed.Select(c=>c.Revisit(predictions)).ToArray();
                if (carried.All(c=>c!=null) &&
                    carried.Where(c=>!c.Origin.IsEmpty).GroupBy(c=>c.Origin).All(g=>g.Count()==1)) {
                    reviewed.AddRange(carried.Where(c=>c.NoDie));
                    pending.AddRange(carried.Where(c=>!c.NoDie));
                    Empty = previous.Empty;
                }
            }
            if (pending.Count == 0 && !Empty) {
                foreach (var read in predictions.OrderBy(r => r.Box.Left).ThenBy(r => r.Box.Top)) {
                    if (!image.Full.Contains(read.Box) || Math.Min(read.Box.Width, read.Box.Height) < 4) continue;
                    var candidate = new Candidate { Box = read.Box, Origin = read.Box };
                    if (read.Accepted) {
                        candidate.Type = read.Sides;
                        candidate.Text = read.Sides == 10 && read.Guess == 10 ? "0" : read.Guess.ToString();
                    }
                    pending.Add(candidate);
                }
            }
            Next();
        }

        Candidate current;
        void Next() {
            Body = Mark = Rectangle.Empty;
            Score = DieSet = DieId = "";
            Suggested = EditingMark = Revisited = Proposed = false;
            current = null;
            if (pending.Count == 0) return;
            current = pending[0];
            pending.RemoveAt(0);
            Body = current.Box; Mark = current.Mark;
            proposal = current.Origin;
            Suggested = !proposal.IsEmpty;
            if (current.Type != 0) Sides = current.Type;
            Score = current.Text; DieSet=current.Group; DieId=current.Identity;
            Proposed = Score.Length > 0;
            Revisited = current.Reviewed;
        }

        internal void Skip() {
            if(!Body.IsEmpty)Confirm(null,true);
        }
        internal void Cycle(int step) {
            if (Body.IsEmpty) NewBox();
            var types = Personal.Types;
            Sides = types[(Array.IndexOf(types, Sides) + types.Length + step) % types.Length];
            if (Proposed && Score == "?" ) { Score = ""; Proposed = false; }
        }
        internal void Digit(int digit) {
            if (Body.IsEmpty) NewBox();
            if (Proposed || Score == "?" || Score == "0" || Score.Length >= 2) Score = "";
            Proposed = false;
            Score += digit.ToString();
        }
        internal void NewBox() {
            if (current != null) pending.Insert(0, current);
            int width = Math.Max(4, Math.Min(Image.W, Image.H)/6);
            SelectBody(new Rectangle((Image.W-width)/2, (Image.H-width)/2, width, width));
        }
        internal void SelectBody(Rectangle box) {
            if(!Image.Full.Contains(box) || Math.Min(box.Width,box.Height)<4)
                throw new ArgumentException("The die box must fit inside the photo.");
            current = null; Proposed = Revisited = false;
            Empty=false;DieSet=DieId="";Body=box;Mark=Rectangle.Empty;Score="";Suggested=EditingMark=false;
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
            var item=Observation.Create(Image.Full,Body,Mark,Sides,value,zero);
            item.suggested=Suggested;
            Confirm(item);
        }
        internal void NoDie() {
            if(Body.IsEmpty)throw new ArgumentException("Draw a box first.");
            Confirm(null);
        }
        void Confirm(Observation item,bool skip=false) {
            if(!skip && reviewed.Any(c=>!c.Skipped && Tray.IoU(Body,c.Box)>.5))
                throw new ArgumentException("This overlaps a box already labeled.");
            string identity=DieId.Trim().ToLowerInvariant(),group=DieSet.Trim().ToLowerInvariant();
            if(item!=null) {
                if(group!="" && !ValidName(group))
                    throw new ArgumentException("Use a short set ID like jade or blue-2.");
                if(identity!="" && !ValidName(identity))
                    throw new ArgumentException("Use a short die ID like blue-1. Avoid spaces and reserved names.");
            }
            // Preserve the previous input for undo, but never export a rejected number.
            reviewed.Add(new Candidate {
                Box=Body, Group=group, Identity=identity, Origin=Suggested?proposal:Rectangle.Empty, Type=Sides,
                Mark=item!=null && !item.readable?Rectangle.Empty:Mark,
                Text=item==null?Score:item.text??"?", Reviewed=item!=null, NoDie=item==null && !skip,Skipped=skip
            });
            if(item!=null)Items.Add(item);
            Next();
        }
        internal void Undo() {
            if(reviewed.Count==0)return;
            if(current!=null)pending.Insert(0,current);
            var last=reviewed.Last();
            reviewed.RemoveAt(reviewed.Count-1);
            if(last.Reviewed)Items.RemoveAt(Items.Count-1);
            pending.Insert(0,last);
            Next();
        }
        static int[] BoxArray(Rectangle box) => box.IsEmpty?null:new[]{box.X,box.Y,box.Width,box.Height};
        bool quick;
        // A person can confirm the count even when the detector withholds a total.
        internal static bool ValuesShown(Roll roll) =>
            roll!=null && roll.Dice.All(d=>d.Accepted && d.Guess>=1 && d.Guess<=d.Sides);

        internal void ConfirmShown() {
            if(!ValuesShown(Prediction))
                throw new InvalidOperationException("Review uncertain results with Space.");
            while(!Body.IsEmpty)Add();
            if(Items.Count!=Prediction.Dice.Count)throw new InvalidOperationException("Check the boxes with Space.");
            quick=true;
            Save();
        }

        internal void Save() {
            if (!Body.IsEmpty) throw new ArgumentException("Confirm with Enter, mark No die with N or skip with Delete.");
            Empty = Complete && Items.Count == 0;
            Set=Set.Trim().ToLowerInvariant();
            if(Set!="" && !ValidName(Set))throw new ArgumentException("Use a short set ID like jade or blue-2.");
            var accepted=reviewed.Where(c=>c.Reviewed).ToArray();
            if(accepted.Where(c=>c.Identity!="").GroupBy(c=>new {set=c.Group==""?Set:c.Group,c.Identity}).Any(g=>g.Count()>1))
                throw new ArgumentException("Duplicate die ID in one set. Use Ctrl+Z and Ctrl+D to correct it.");
            var dice=Items.Select((d,i)=>new {
                d.die_xywh,d.mark_xywh,d.dice_type,d.value,d.text,d.readable,d.suggested,d.convention,
                view_angle_deg=optics.Angle(d.Box()), set=accepted[i].Group,die_id=accepted[i].Identity
            }).ToArray();
            var json=new JavaScriptSerializer().Serialize(new {session,roll_id=rollId,frame_id=id,
                set=Set.Trim(),lighting=Lighting.Trim(),synthetic,actual="",empty=Empty,dice,schema=2,
                confirmed_as_shown=quick,complete=Complete,skipped_boxes=SkippedBoxes.Select(BoxArray).ToArray(),
                proposal_boxes=accepted.Select(c=>BoxArray(c.Origin)).ToArray(),
                no_die_boxes=reviewed.Where(c=>c.NoDie).Select(c=>new {
                    box_xywh=BoxArray(c.Box), suggested=!c.Origin.IsEmpty, proposal_xywh=BoxArray(c.Origin)
                }).ToArray()});
            var timer=Stopwatch.StartNew();
            Snapshot.Publish(json);
            Log?.Event("snapshot",rollId,new {frame_id=id,synthetic,camera=Snapshot.Camera,
                confirmed=Confirmed,reference=Snapshot.Reference!=null,save_ms=timer.ElapsedMilliseconds,
                result=ReaderLog.Reading(Prediction)});
            Log?.Event("labels",rollId,new {frame_id=id,quick,complete=Complete,empty=Empty,
                skipped=SkippedBoxes.Count(),no_die=NoDieBoxes.Count(),
                dice=Items.Select(d=>new {sides=d.dice_type,d.value,d.readable,box=d.die_xywh}).ToArray()});
        }
    }
}
