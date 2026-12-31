using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;

namespace Dice {
    // The first frame, including a cancelled label review, must already belong
    // to its group. Check the policy again before publishing later snapshots.
    sealed class CaptureCollection {
        internal static readonly string[] Groups={"training","comparison","reserved"};
        internal static readonly string[] Titles={"Training","Comparison","Final test"};
        internal readonly string Session=Guid.NewGuid().ToString("N");
        internal readonly string Group;
        internal readonly string[] Sets;
        readonly string root;
        internal static bool ValidName(string id) =>
            Regex.IsMatch(id,@"\A[a-z0-9][a-z0-9_-]{0,47}\z") &&
            !Regex.IsMatch(id,@"\A(all|con|prn|aux|nul|com[0-9]|lpt[0-9])\z");

        internal CaptureCollection(string captures,int choice,string ids) {
            Group=Groups[choice];
            Sets=ids.Split(',').Select(s=>s.Trim().ToLowerInvariant()).Distinct().ToArray();
            if(Sets.Any(id=>!ValidName(id)))
                throw new ArgumentException("Use short IDs like jade or red-2. Avoid spaces, all and reserved file names.");
            root=Path.GetDirectoryName(captures);
        }

        internal void CheckSet(string id) {
            if(!Sets.Contains(id))
                throw new ArgumentException("Choose a set from this session. Use New session to add sets.");
        }

        static Dictionary<string,object> Read(string path) {
            var data=new JavaScriptSerializer().DeserializeObject(File.ReadAllText(path)) as Dictionary<string,object>;
            if(data==null)throw new InvalidDataException("Check "+path+" before continuing.");
            return data;
        }

        static string[] Names(Dictionary<string,object> policy,string key) {
            if(!policy.TryGetValue(key,out var raw) && !key.StartsWith("reserved_"))return Array.Empty<string>();
            if(!(raw is object[] values) || values.Any(v=>!(v is string s) || string.IsNullOrWhiteSpace(s)))
                throw new InvalidDataException("Restore "+key+" in splits.json before continuing.");
            return values.Cast<string>().ToArray();
        }

        // Before declaring new holdouts, check IDs used before the session
        // picker existed and IDs assigned later in Review Dice.
        void CheckHistory(HashSet<string> newSets,HashSet<string> sameGroup) {
            if(newSets.Count==0)return;
            void Inspect(Dictionary<string,object> labels) {
                void Check(Dictionary<string,object> entry) {
                    if(entry.TryGetValue("set",out var id) && id!=null && newSets.Contains(((string)id).Trim()))
                        throw new InvalidOperationException(id+" has earlier captures. Choose a fresh set.");
                }
                Check(labels);
                if(labels.TryGetValue("dice",out var dice) && dice!=null)
                    foreach(var die in (object[])dice)Check((Dictionary<string,object>)die);
            }
            var captures=Path.Combine(root,"captures");
            if(Directory.Exists(captures))foreach(var folder in Directory.EnumerateDirectories(captures)) {
                if(sameGroup.Contains(Path.GetFileName(folder)))continue;
                foreach(var frame in Directory.EnumerateDirectories(folder)) {
                    var prediction=Path.Combine(frame,"prediction.json");
                    if(File.Exists(prediction)) {
                        var data=Read(prediction);
                        if(data.TryGetValue("synthetic",out var synthetic) && true.Equals(synthetic))continue;
                        string prior=data.TryGetValue("collection",out var group)?group as string:null;
                        if(prior==Group || Group=="training" && prior==null)continue;
                        Inspect(data);
                        if(data.TryGetValue("session_sets",out var ids) && ids!=null &&
                           ((object[])ids).Cast<string>().Any(newSets.Contains))
                            throw new InvalidOperationException("A set belongs to another capture group.");
                    }
                    var label=Path.Combine(frame,"annotation.json");
                    if(File.Exists(label))Inspect(Read(label));
                }
            }
            if(Group=="training")return;
            var review=Path.Combine(root,"review");
            if(Directory.Exists(review))foreach(var folder in Directory.EnumerateDirectories(review)) {
                var file=Path.Combine(folder,"approved.json");
                if(File.Exists(file))Inspect((Dictionary<string,object>)Read(file)["labels"]);
            }
        }

        internal void Register(bool start=false) {
            Directory.CreateDirectory(root);
            var path=Path.Combine(root,"splits.json");
            using(var gate=new FileStream(path+".lock",FileMode.OpenOrCreate,FileAccess.ReadWrite,FileShare.None,
                                          1,FileOptions.DeleteOnClose)) {
                bool exists=File.Exists(path);
                if(!exists && (!start || Directory.Exists(Path.Combine(root,"review"))))
                    throw new InvalidOperationException("Restore splits.json before saving more photos.");
                var data=exists?Read(path):new Dictionary<string,object>{
                    {"reserved_sessions",new string[0]},{"reserved_sets",new string[0]}};
                var comparer=StringComparer.OrdinalIgnoreCase;
                foreach(var group in Groups) {
                    var sessions=Names(data,group+"_sessions");
                    var sets=Names(data,group+"_sets");
                    var knownSessions=new HashSet<string>(sessions.Select(s=>s.Trim()),comparer);
                    var knownSets=new HashSet<string>(sets.Select(s=>s.Trim()),comparer);
                    if(group!=Group) {
                        if(knownSessions.Contains(Session) || knownSets.Overlaps(Sets))
                            throw new InvalidOperationException("A set or session already belongs to "+
                                Titles[Array.IndexOf(Groups,group)]+". Keep the groups separate.");
                    } else {
                        var added=new HashSet<string>(Sets.Except(knownSets),comparer);
                        if(!start && (!knownSessions.Contains(Session) || added.Count!=0))
                            throw new InvalidOperationException("Session assignments changed. Check splits.json.");
                        if(start) {
                            CheckHistory(added,knownSessions);
                            data[group+"_sessions"]=sessions.Concat(new[]{Session}).ToArray();
                            data[group+"_sets"]=sets.Concat(added).ToArray();
                        }
                    }
                    if(!data.ContainsKey(group+"_sessions"))data[group+"_sessions"]=sessions;
                    if(!data.ContainsKey(group+"_sets"))data[group+"_sets"]=sets;
                }
                if(!start)return;
                Directory.CreateDirectory(Path.Combine(root,"captures",Session));
                string temp=path+"."+Session+".tmp";
                try {
                    File.WriteAllText(temp,new JavaScriptSerializer().Serialize(data));
                    if(exists)File.Replace(temp,path,null);
                    else File.Move(temp,path);
                } finally {if(File.Exists(temp))File.Delete(temp);}
            }
        }
    }
}
