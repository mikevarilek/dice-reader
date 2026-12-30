using System;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Web.Script.Serialization;

namespace Dice {
    static partial class Check {
        public class ReplayFrame {
            public int ms {get;set;}
            public string file {get;set;}
            public string phase {get;set;}
        }

        public class SequenceRow : PolyRow {
            public string roll_id {get;set;}
            public string successor {get;set;}
            public ReplayFrame[] frames {get;set;}
        }

        // Score the whole spatial layout. Matching is independent of the
        // predicted type and value. A correct sum alone is never sufficient.
        sealed class SequenceScore {
            public int Found,Matched,Type,Joint,Accepted,Bad;
            public string Outcome="none", Status="", Guesses="";
            public SequenceScore(SequenceRow row,Roll roll,bool bump=false) {
                if(roll==null)return;
                Found=roll.Dice.Count;
                Status=roll.Status;
                Guesses=string.Join(" ",roll.Dice.Select(d=>
                    $"d{d.Sides}={d.Guess}{(d.Accepted?"+":"?")}@{d.Box.X}.{d.Box.Y}.{d.Box.Width}.{d.Box.Height}"));
                // All candidate pairs in descending IoU, one use per box.
                var pairs=from d in roll.Dice
                          from truth in row.dice
                          let box=truth.Box
                          let shifted=new System.Drawing.Rectangle(box.X-(bump?1:0),box.Y+(bump?1:0),box.Width,box.Height)
                          let overlap=Tray.IoU(d.Box,shifted)
                          where overlap>=.5
                          orderby overlap descending
                          select new {d,truth};
                var seen=new System.Collections.Generic.HashSet<Read>();
                var used=new System.Collections.Generic.HashSet<PolyRow>();
                Accepted=Bad=roll.Dice.Count(d=>d.Accepted);
                foreach(var pair in pairs) {
                    if(seen.Contains(pair.d) || used.Contains(pair.truth))continue;
                    seen.Add(pair.d);
                    used.Add(pair.truth);
                    Matched++;
                    if(pair.d.Sides!=pair.truth.Sides)continue;
                    Type++;
                    if(pair.d.Guess!=pair.truth.value)continue;
                    Joint++;
                    if(pair.d.Accepted)Bad--;
                }
                bool exact=row.dice.Length>0 && Found==row.dice.Length && Accepted==Found && Joint==Found;
                Outcome=!roll.Total.HasValue?"withheld":exact?"exact":"wrong";
            }
        }

        sealed class SequenceStats {
            public int FirstTick=-1,DecisionTick=-1,Analyses,AfterLock,Polls,LostPolls,Release=-1;
            public bool InPlace,AnyDetected,FalseTotal;
            public SequenceScore First,Live;
        }

        static void SequenceLine(StreamWriter output,params object[] fields) {
            output.WriteLine(string.Join(",",fields.Select(x=>"\""+
                Convert.ToString(x,CultureInfo.InvariantCulture).Replace("\"","\"\"").Replace("\r"," ").Replace("\n"," ")+"\"")));
        }

        static SequenceStats ReplaySequence(string folder,SequenceRow row,PolyReader reader,
                                             StreamWriter summary,StreamWriter details) {
            var result=new SequenceStats();
            var burst=new Burst();
            var empty=Frame.Load(Path.Combine(folder,row.empty_file));
            int expected=Math.Max(1,row.dice.Length);
            Roll initial=null;
            Frame previous=null;
            if(row.frames.Length!=26)throw new InvalidDataException(row.roll_id);
            for(int t=0;t<row.frames.Length;t++) {
                var entry=row.frames[t];
                bool change=entry.phase=="change";
                if(entry.ms!=t*110 || change!=(t>=22))throw new InvalidDataException(entry.file);
                var frame=Frame.Load(Path.Combine(folder,entry.file));
                if(previous!=null && previous.Data.SequenceEqual(frame.Data))
                    throw new InvalidDataException("Duplicate decoded frame "+entry.file);
                previous=frame;
                // Until first commit this is the common path for both modes.
                // Automatic mode continues polling beyond the default lock.
                bool after=initial!=null;
                if(!change && after)result.Polls++;
                var watch=Stopwatch.StartNew();
                bool ready=burst.Ready(frame,entry.ms);
                Roll raw=null;
                if(!change && ready && burst.Decision==null) {
                    raw=Tray.Analyze(frame,empty,expected,reader.Predict);
                    burst.Confirm(raw,frame);
                }
                watch.Stop();
                var score=new SequenceScore(row,raw,entry.phase=="bump");
                if(raw!=null) {
                    result.Analyses++;
                    if(after)result.AfterLock++;
                    if(result.First==null) {
                        result.First=score;
                        result.FirstTick=t;
                    }
                    if(raw.Dice.Count>0)result.AnyDetected=true;
                    if(raw.Total.HasValue)result.FalseTotal|=row.dice.Length==0;
                }
                if(!change) {
                    if(!after && burst.Decision!=null) {
                        initial=burst.Decision;
                        result.Live=new SequenceScore(row,initial,entry.phase=="bump");
                        result.DecisionTick=t;
                    }
                    if(after && !ReferenceEquals(initial,burst.Decision))result.LostPolls++;
                    if(t==21)result.InPlace=burst.Decision!=null;
                } else if(result.InPlace && result.Release<0 && burst.Decision==null) {
                    result.Release=t-21;
                }
                SequenceLine(details,row.roll_id,t,entry.ms,entry.phase,entry.file,ready,burst.Moved,raw!=null,
                             score.Outcome,score.Status,score.Guesses,burst.Decision!=null,
                             initial!=null && ReferenceEquals(initial,burst.Decision),burst.Decision?.Status,
                             watch.Elapsed.TotalMilliseconds.ToString("0.000",CultureInfo.InvariantCulture));
            }
            var single=result.First=result.First??new SequenceScore(row,null);
            var live=result.Live=result.Live??new SequenceScore(row,null);
            SequenceLine(summary,row.roll_id,row.rig,row.dice.Length,expected,
                string.Join(" ",row.dice.Select(d=>$"d{d.Sides}={d.value}@{d.Box.X}.{d.Box.Y}.{d.Box.Width}.{d.Box.Height}")),
                result.FirstTick,single.Outcome,single.Found,single.Matched,single.Type,single.Joint,
                single.Accepted,single.Bad,single.Status,single.Guesses,
                result.DecisionTick,live.Outcome,live.Found,live.Matched,live.Type,live.Joint,
                live.Accepted,live.Bad,live.Status,live.Guesses,
                result.Analyses-result.AfterLock,result.Polls,result.AfterLock,result.LostPolls,
                result.InPlace,row.successor,result.Release,result.AnyDetected,result.FalseTotal);
            return result;
        }

        static void SequenceReplay() {
            const string folder="../render-review/poly-sequence";
            var json=new JavaScriptSerializer();
            var rows=File.ReadLines(folder+"/sequences.jsonl").Select(line=>json.Deserialize<SequenceRow>(line)).ToArray();
            if(rows.Length!=75 || rows.Any(r=>r.split!="dev") || rows.Select(r=>r.roll_id).Distinct().Count()!=75
               || rows.Count(r=>r.dice.Length==0)!=3 || rows.Sum(r=>r.dice.Length)!=252)
                throw new InvalidDataException("Expected the poly-dev replay");
            SequenceStats[] results;
            using(var reader=new PolyReader("out/DiceReader"))
            using(var summary=new StreamWriter("out/evaluations/desktop/sequence.csv"))
            using(var details=new StreamWriter("out/evaluations/desktop/sequence-frames.csv")) {
                summary.WriteLine("roll_id,rig,n,expected,truth,first_tick,first,first_found,first_matched,first_type,first_joint,first_accepted,first_bad,first_status,first_guesses,decision_tick,live,live_found,live_matched,live_type,live_joint,live_accepted,live_bad,live_status,live_guesses,analyses_to_lock,polls_after_lock,reanalyses,lost_polls,decision_at_end,successor,release_probe,any_detection,empty_false_total");
                details.WriteLine("roll_id,tick,ms,phase,file,ready,moved,analyzed,raw,status,guesses,has_decision,first_decision_held,decision_status,processing_ms");
                results=rows.Select(r=>ReplaySequence(folder,r,reader,summary,details)).ToArray();
            }
            var rolls=results.Where((r,i)=>rows[i].dice.Length>0).ToArray();
            var controls=results.Where((r,i)=>rows[i].dice.Length==0).ToArray();
            foreach(bool live in new[]{false,true}) {
                var scores=rolls.Select(r=>live?r.Live:r.First).ToArray();
                Console.WriteLine("{0} / {1} rolls: exact {2}, wrong {3}, withheld {4}, none {5}",
                    live?"First commitment":"First eligible",rolls.Length,scores.Count(s=>s.Outcome=="exact"),
                    scores.Count(s=>s.Outcome=="wrong"),scores.Count(s=>s.Outcome=="withheld"),scores.Count(s=>s.Outcome=="none"));
                Console.WriteLine("252 dice: matched {0}, extra {1}, type {2}, joint {3}, accepted {4}, bad {5}",
                    scores.Sum(s=>s.Matched),scores.Sum(s=>s.Found-s.Matched),scores.Sum(s=>s.Type),
                    scores.Sum(s=>s.Joint),scores.Sum(s=>s.Accepted),scores.Sum(s=>s.Bad));
            }
            var held=rolls.Where(r=>r.Polls>0).ToArray();
            Console.WriteLine("Automatic mode held first decision {0}/{1} rolls, {2} polls, {3} reanalyses, {4} still polling without decision at end",
                held.Count(r=>r.LostPolls==0),held.Length,held.Sum(r=>r.Polls),held.Sum(r=>r.AfterLock),rolls.Count(r=>!r.InPlace));
            Console.WriteLine("Release on change for all controls and rolls: first {0}, by fourth {1} / {2}",
                results.Count(r=>r.Release==1),results.Count(r=>r.Release>0),results.Count(r=>r.InPlace));
            Console.WriteLine("Empty controls / {0}: any detections {1}, any raw false total {2}, committed false totals {3}",
                controls.Length,controls.Count(r=>r.AnyDetected),controls.Count(r=>r.FalseTotal),controls.Count(r=>r.Live.Outcome=="wrong"));
        }
    }
}
