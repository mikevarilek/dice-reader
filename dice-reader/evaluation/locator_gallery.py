"""Inspect paired, completed locator replays with the original Blender labels."""
import argparse
import json
from pathlib import Path

from evaluate_locator import score


def build(suite, automatic, calibrated, output):
    def selected(path):
        records={}
        for line in (path/"results.jsonl").read_text(encoding="utf8").splitlines():
            r=json.loads(line)
            if Path(r["frame"]).parent.parent == suite:
                records[Path(r["frame"]).name]=r
        return records
    a,b=selected(automatic),selected(calibrated)
    rows=[]
    for line in (suite/"scenes.jsonl").read_text().splitlines():
        truth=json.loads(line)
        path=suite/truth["file"]
        key=path.name
        if a[key]["empty"] or b[key]["empty"]!=str(suite/truth["empty_file"]):
            raise ValueError("Expected automatic and aligned results from the same scenes")
        def decision(r):
            counts,_=score(truth,r)
            status=("Wrong" if counts["wrong"] or counts["false_total"] or counts["unsafe_total"]
                    else "Exact" if counts["exact"] else "Withheld" if truth["dice"] else "No total")
            return dict(status=status,total=r["Total"],boxes=[dict(rect=d["box"],
                label=f"d{d['Sides']} · {d['Guess']}" if d["Accepted"] else "?") for d in r["predictions"]])
        rows.append(dict(name=key,uri=path.as_uri(),size=[truth["width"],truth["height"]],
                         truth=[dict(rect=d["die_xywh"],label=f"{d['dice_type']} · {d['value']}")
                                for d in truth["dice"]],a=decision(a[key]),b=decision(b[key])))
    if not rows:
        raise ValueError("Empty gallery")
    rows.sort(key=lambda r:("Wrong","Withheld","Exact","No total").index(r["a"]["status"]))
    with output.open("x",encoding="utf8") as f:
        f.write(PAGE.replace("DATA_ROWS",json.dumps(rows).replace("<","\\u003c")))


PAGE = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Dice reader | Detector comparison</title>
<style>
body{font:16px/1.5 Segoe UI,sans-serif;margin:0 auto;max-width:1280px;padding:28px;color:#19332f;background:#f3f4ee}
h1,h2,p{margin:0 0 12px}h2{font-size:19px}header{margin-bottom:22px}
small{font-size:13px;letter-spacing:1.7px;text-transform:uppercase;font-weight:bold;color:#48625f}
section{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,380px),1fr));gap:18px}
article{background:white;padding:14px;border-radius:10px}svg{display:block;width:100%;border-radius:5px}
select,button{font:inherit;color:inherit;background:white;padding:6px 14px;border:1px solid #aac3be;border-radius:6px;margin:4px 6px 4px 0}
button{cursor:pointer}strong{color:#12624f}.Wrong{color:#b73520}.Withheld{color:#955e12}a{color:inherit}
</style><header><small>Dice reader / Synthetic follow-up</small><h1>What did the detector miss?</h1>
<p>Compare the same roll with and without an empty photograph. Gold outlines show the Blender labels.
Teal outlines show what the reader found. Select an image to inspect the original frame.</p>
<p id="stats"></p><button id="prev">Previous</button><select aria-label="Scene" id="picker"></select>
<button id="next">Next</button><label><input id="truth" type="checkbox" checked> Show labels</label></header>
<section></section><p id="labels"></p>
<script>
const rows=DATA_ROWS;
const $=id=>document.getElementById(id), picker=$('picker');
const dice=rows.filter(r=>r.truth.length);
for(const [i,r] of rows.entries())picker.add(new Option(r.name,i));
$('stats').textContent=['a','b'].map((k,i)=> (i?'With reference':'Automatic')+' · '+
    ['Exact','Wrong','Withheld'].map(status=>dice.filter(r=>r[k].status===status).length+' '+status.toLowerCase()).join(', ')).join('   /   ');
function paint(){
 const r=rows[picker.selectedIndex];
 $('labels').textContent='Blender recorded '+(r.truth.map(t=>t.label).join('   /   ')||'an empty tray');
 document.querySelector('section').innerHTML=['a','b'].map(k=>{
 const v=r[k];
 const outlines=(boxes,color,dashed)=>boxes.map(t=>{
   const [x,y,w,h]=t.rect;
   return '<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" fill="none" stroke="'+color+
   '" stroke-width="4" '+(dashed?'stroke-dasharray="8 5"':'')+'/>';
 }).join('');
 return '<article><h2>'+(k==='a'?'Automatic':'With reference')+' · <strong class="'+v.status+'">'+v.status+
    (v.total===null?'':' · '+v.total)+'</strong></h2><a href="'+r.uri+'"><svg viewBox="0 0 '+r.size.join(' ')+
    '"><image href="'+r.uri+'" width="100%" height="100%"/>'+outlines(v.boxes,'#29e5c2',false)+
    ($('truth').checked?outlines(r.truth,'#ffd274',true):'')+'</svg></a><p>'+v.boxes.length+' found · '+
    v.boxes.map(b=>b.label).join(' / ')+'</p></article>';
 }).join('');
}
const move=n=>{picker.selectedIndex=(picker.selectedIndex+n+rows.length)%rows.length;paint()};
$('prev').onclick=()=>move(-1);$('next').onclick=()=>move(1);picker.onchange=$('truth').onchange=paint;paint();
</script></html>"""


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("suite",type=Path)
    cli.add_argument("automatic",type=Path)
    cli.add_argument("calibrated",type=Path)
    cli.add_argument("output",type=Path)
    args=cli.parse_args()
    build(args.suite.resolve(),args.automatic,args.calibrated,args.output)
