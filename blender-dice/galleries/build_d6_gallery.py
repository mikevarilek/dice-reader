"""Build an offline browser for a labeled run. Only the standard library is needed."""
import argparse
import json
from pathlib import Path

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Numbered d6 · Render review</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#101418;color:#ecf3f8;font:15px 'Segoe UI',sans-serif}
main{max-width:1220px;padding:22px;margin:auto}h1{font-size:26px;font-weight:550;margin:0}
header,nav,.row,.filters{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
header,nav{justify-content:space-between}header{margin:0 0 20px}
small,#count{font-size:14px;color:#a0b2c1;font-variant-numeric:tabular-nums}
select,button{color:#ebf1f7;background:#232d35;border:1px solid #415260;border-radius:7px;padding:9px 14px;font:inherit;cursor:pointer}
button:hover,select:hover{border-color:#7ad4c7}button:disabled{opacity:.45}
label{display:flex;gap:6px;align-items:center}input{accent-color:#84e7cf;width:16px;height:16px}
article{display:grid;grid-template-columns:minmax(0,1fr) 243px;gap:24px;margin:22px 0}
#stage{display:grid;grid-template-columns:minmax(0,1fr);place-items:center;min-height:360px;background:#07090b;border-radius:10px}
#stack{display:grid;grid-template-columns:minmax(0,1fr);isolation:isolate;width:100%;max-width:960px}
#stack>*{grid-area:1/1;min-width:0;width:100%;display:block}#stack>[hidden]{display:none}
#mask{filter:brightness(255);mix-blend-mode:screen}#overlay{fill:none;stroke-width:1.6}
aside{padding-top:4px}aside label{margin:12px 0;cursor:pointer}
h2{font:600 12px 'Segoe UI',sans-serif;color:#91a1ae;letter-spacing:1.5px;text-transform:uppercase;margin:0 0 16px}
hr{border:none;border-top:1px solid #2c353d;margin:22px 0}
#facts{line-height:1.85}a{color:#9ae6da;text-decoration:none}a:hover{text-decoration:underline}
#answers div{display:flex;justify-content:space-between;margin:6px 0;text-transform:capitalize}
b{font-size:16px}#thumbs{display:flex;gap:8px;margin-top:20px;overflow:auto;padding-bottom:5px}
#thumbs button{padding:0;overflow:hidden;min-width:75px;flex:1}
#thumbs img{display:block;width:100%;height:76px;object-fit:cover}#thumbs .on{border:2px solid #84e7cf}
@media(max-width:760px){main{padding:12px}article{grid-template-columns:minmax(0,1fr)}#stage{min-height:0}aside label{display:inline-flex;margin:6px}aside hr{margin:10px 0}}
</style></head>
<body><main><header><h1>Numbered d6 <small> / Render review</small></h1><small id="summary"></small></header>
<div class="filters">
<select aria-label="Frame type" id="kind"><option value="tray">Tray scenes</option><option value="crop">Individual dice</option><option value="empty">Empty trays</option></select>
<select aria-label="Surface" id="rig"><option value="">All surfaces</option></select>
<select aria-label="Style" id="style"><option value="">All styles</option></select>
<select aria-label="Face" id="face"><option value="">All values</option></select>
<button id="reset">Reset</button></div>
<article><div id="stage"><div id="stack"><img id="photo" alt="Rendered dice"><img id="mask" alt="" hidden>
<svg id="overlay" aria-hidden="true"></svg></div><span hidden id="empty">No matching frames</span></div>
<aside><h2>Training labels</h2>
<label style="color:#76d2ff"><input id="box" type="checkbox">Die bounds</label>
<label style="color:#80edbf"><input id="top" type="checkbox">Top corners</label>
<label style="color:#ffc170"><input id="ink" type="checkbox">Numeral bounds</label>
<label><input id="show" type="checkbox">Highlight numeral mask</label>
<hr><h2>Expected values</h2><div id="answers"></div><hr><div id="facts"></div></aside></article>
<nav><div class="row"><button id="prev" aria-label="Previous frame">&larr;</button><span id="count"></span><button id="next" aria-label="Next frame">&rarr;</button></div>
<a id="link">Open original PNG &#8599;</a></nav><div id="thumbs"></div></main>
<script>
const all=__DATA__, get=id=>document.getElementById(id);
let frames=[], i=0;
const dice=r=>r.dice||[r];
const options=(id,items)=>items.forEach(x=>get(id).add(new Option(x,x)));
options("style",[...new Set(all.flatMap(r=>dice(r).map(d=>d.style)))].sort());
options("rig",[...new Set(all.map(r=>r.rig))]);
options("face",[1,2,3,4,5,6]);
get("summary").textContent=all.length+" frames   /   "+all.reduce((s,r)=>s+dice(r).length,0)+" dice";
function filter(){
 const kind=get("kind").value, empty=kind==="empty";
 get("style").disabled=get("face").disabled=empty;
 frames=all.filter(r=>(r.dice?(r.dice.length?"tray":"empty"):"crop")===kind &&
 (!get("rig").value||get("rig").value===r.rig) && (empty||dice(r).some(d=>
 (!get("style").value||get("style").value===d.style)&&(!get("face").value||+get("face").value===d.value))));
 i=0;render();
}
function render(){
 const r=frames[i];
 get("empty").hidden=!!r;
 get("stack").style.display=r?"grid":"none";
 get("link").hidden=!r;
 get("prev").disabled=get("next").disabled=frames.length<2;
 get("count").textContent=(r?i+1:0)+" / "+frames.length;
 for(const id of ["answers","facts","thumbs","overlay"])get(id).replaceChildren();
 if(!r)return;
 get("stack").style.maxWidth=r.dice?"960px":"520px";
 get("photo").src=get("link").href=r.file;
 get("mask").src=r.mask;get("mask").hidden=!get("show").checked;
 const svg=get("overlay");
 svg.setAttribute("viewBox",r.dice?"0 0 960 640":"0 0 320 320");
 function shape(tag,color,attrs){
  const el=document.createElementNS("http://www.w3.org/2000/svg",tag);
  el.setAttribute("stroke",color);
  for(const [k,v] of Object.entries(attrs))el.setAttribute(k,v);
  svg.append(el);
 }
 for(const d of dice(r)){
  for(const [key,rect,tint] of [["box",d.die_xywh,"#76d2ff"],["ink",d.mark_xywh,"#ffc170"]]){
    const [x,y,width,height]=rect;
    if(get(key).checked)shape("rect",tint,{x,y,width,height});
  }
  if(get("top").checked)shape("polygon","#80edbf",{points:d.top_corners.join(" ")});
  const line=document.createElement("div"), val=document.createElement("b");
  val.textContent=d.value;line.append(d.style,val);get("answers").append(line);
 }
 if(!dice(r).length)get("answers").textContent="Empty tray";
 get("facts").textContent=r.rig+" / "+r.lens.toFixed(1)+" mm / "+r.exposure.toFixed(2)+" EV";
 const start=Math.max(0,Math.min(i-4,frames.length-10));
 frames.slice(start,start+10).forEach((s,j)=>{
  const button=document.createElement("button"),img=document.createElement("img");
  img.src=s.file;img.alt=s.roll_id;button.append(img);button.title=s.roll_id;
  if(start+j===i)button.className="on";
  button.onclick=()=>{i=start+j;render()};get("thumbs").append(button);
 });
}
function move(n){if(frames.length){i=(i+n+frames.length)%frames.length;render()}}
get("prev").onclick=()=>move(-1);get("next").onclick=()=>move(1);
document.onkeydown=e=>{if(e.target.tagName!=="SELECT"&&["ArrowLeft","ArrowRight"].includes(e.key))move(e.key==="ArrowLeft"?-1:1)};
for(const id of ["kind","style","rig","face"])get(id).onchange=filter;
for(const id of ["top","box","ink","show"])get(id).onchange=render;
get("reset").onclick=()=>{for(const id of ["kind","style","rig","face"])get(id).selectedIndex=0;filter()};
if(!all.some(r=>r.dice))get("kind").value="crop";
filter();
</script></body></html>"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder
    rows = [json.loads(line) for name in ["scenes.jsonl", "labels.jsonl"]
            for line in (folder/name).read_text().splitlines()]
    rows.sort(key=lambda r: -len(r.get("dice", [])))
    data = json.dumps(rows, separators=(",",":")).replace("<","\\u003c")
    (folder/"index.html").write_text(PAGE.replace("__DATA__",data), encoding="utf-8")
