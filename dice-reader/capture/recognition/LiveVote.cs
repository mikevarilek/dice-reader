using System;
using System.Collections.Generic;
using System.Linq;

namespace Dice {
    // Compare complete exposures. Keep one actual photo with the result,
    // never build a total by combining the best individual dice over time.
    sealed class LiveVote {
        readonly List<(Roll Roll, Frame Image)> observations=new List<(Roll, Frame)>();
        internal Roll Decision { get; private set; }
        internal Frame Image { get; private set; }
        internal int SelectedAttempt { get; private set; }
        internal bool Reading => Decision==null && observations.Count!=0;
        internal int Count => observations.Count;

        internal void Reset() {
            observations.Clear();
            Decision=null;
            Image=null;
        }

        static bool Match(Read a, Read b) => Tray.IoU(a.Box,b.Box)>.60 &&
            a.Accepted==b.Accepted && (!a.Accepted || a.Guess==b.Guess && a.Sides==b.Sides);
        static bool Same(Roll a,Roll b) => a.Problem==b.Problem && a.Dice.Count==b.Dice.Count &&
            a.Dice.All(x=>b.Dice.Count(y=>Match(x,y))==1) &&
            b.Dice.All(y=>a.Dice.Count(x=>Match(x,y))==1);
        static double Quality(Roll roll) => roll.Dice.Count==0?0:
            roll.Dice.Average(d=>d.Accepted?1+d.Score:0);

        internal void Confirm(Roll roll,Frame image) {
            observations.Add((roll,image));
            if(Count<2)return;
            var best=observations.Select(o=>new {
                o.Roll,o.Image,Votes=observations.Count(p=>Same(o.Roll,p.Roll))
            }).OrderByDescending(o=>o.Votes).ThenByDescending(o=>Quality(o.Roll)).First();
            // Stop early on two strong, identical complete layouts. Give an
            // uncertain or conflicting first read another independent look.
            if(Count==2 && (best.Votes!=2 || !best.Roll.Total.HasValue ||
                observations.Any(o=>o.Roll.Dice.Any(d=>d.Score<.65))))return;
            Image=best.Image;
            SelectedAttempt=observations.FindIndex(o=>ReferenceEquals(o.Roll,best.Roll))+1;
            Decision=best.Roll;
            if(best.Votes*2<=Count) {
                // Preserve only supported readings on this exact photo.
                // An inconsistent layout must never show a total.
                Decision=new Roll{Problem="Check dice"};
                foreach(var d in best.Roll.Dice) {
                    int votes=observations.Count(o=>o.Roll.Dice.Count(t=>Match(d,t))==1);
                    Decision.Dice.Add(votes>=2?d:new Read{Box=d.Box,Center=d.Center,
                        Reason="Unstable reading",Evidence=d.Evidence});
                }
            }
            observations.Clear();
        }
    }
}
