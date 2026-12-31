"""Browse local die crops without publishing them or guessing physical identity."""
from html import escape
from pathlib import Path


def gallery(root, groups):
    page = ['''<!DOCTYPE html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Physical dice · Dice Reader</title>
<style>
*{box-sizing:border-box}body{margin:0 auto;padding:32px 4%;max-width:1440px;background:#f3f6f8;color:#172c38;font:16px/1.5 system-ui}
a{color:#006458;font-weight:650}h1,h2,h3{line-height:1.2}h1{font-size:clamp(30px,4vw,52px);letter-spacing:-.04em;margin:24px 0 8px}
p{max-width:74ch} h2{margin-top:1.5em}
article{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(270px,100%),1fr));gap:18px}
section{background:white;border:1px solid #d9e1e9;padding:0 18px 18px;border-radius:14px;min-width:0}
section:has(figure:nth-child(2)){grid-column:1/-1}small{display:block;margin-top:6px}
h3{overflow-wrap:anywhere}small{font-size:14px;color:#465d68;font-weight:500}
div{display:flex;flex-wrap:wrap;gap:14px}figure{margin:0;width:min(245px,100%);background:white;border-radius:12px;overflow:hidden}
img{width:100%;aspect-ratio:1;object-fit:contain;background:#101e29}figcaption{padding:8px 14px}
code{overflow-wrap:anywhere}summary{cursor:pointer;color:#065f57;margin-top:14px;font-weight:600}
</style><body><a href="../index.html">← Review rolls</a>
<h1>Physical dice</h1>
<p>Use the same set and die IDs across rolls to collect several faces of one die. Similar colors alone cannot identify two identical dice. Select a photo to inspect the original crop.</p>''']
    for state, title in [('approved','Approved for development'), ('pending','Waiting for review')]:
        page.append(f'<h2>{title}</h2>')
        if not any(k.startswith(state+'/') for k in groups):
            page.append('<p>No views yet.</p>')
        page.append('<article>')
        for key, views in sorted(groups.items()):
            category, owner, typ, name = key.split('/')
            if category != state:
                continue
            label = owner if category == 'approved' else 'Roll '+owner[:8]
            values = set(v['text'] for v in views if v['text'] is not None)
            prints = "1 print" if len(values) == 1 else f"{len(values)} prints"
            page.append(f'<section id="{escape(key)}"><h3>{escape(name)} \u00b7 {typ} <small>{label} \u00b7 {prints}</small></h3><div>')
            options = {}
            for view in views:
                path = escape(str(Path(view['image']).relative_to("dice").as_posix()))
                text = escape(view['text'] or 'Unreadable')
                page.append(f'<figure><a href="{path}"><img loading="lazy" src="{path}" alt="{typ} · {text}"></a><figcaption>{typ} · {text}</figcaption></figure>')
                if view['fit_args']:
                    options.setdefault(text, ' '.join(view['fit_args']))
            page.append('</div>')
            if options:
                page.append('<details><summary>Photo arguments for match-dice</summary><p>Check each crop and use two or three distinct prints when possible. The arguments use the first view of each print.</p><code>'+escape(' '.join(options.values()))+'</code></details>')
            elif category == 'approved' and typ == 'd4':
                page.append('<p>For font matching, box a single apex inscription in the crop. Keep the full apex group in the training label.</p>')
            page.append('</section>')
        page.append('</article>')
    (root/'dice/index.html').write_text(''.join(page)+'</body></html>', encoding='utf8')
