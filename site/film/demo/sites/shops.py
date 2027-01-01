"""Three places to sell the same thing, each with its own form: other words for the condition, the size, the price. Everything starts as a draft."""
import json
import re

from kit import I, OK, esc, doc, grid, top

FORM = """<style>.form{display:grid;grid-template-columns:1fr 1.08fr;gap:34px;margin-top:16px}.ph{display:grid;grid-template-columns:1fr 1fr;gap:10px;align-content:start}.ph .p{border-radius:12px;background:var(--well) center/cover;aspect-ratio:4/3}.ph .drop+.p{grid-column:1/3}
.drop{grid-column:1/3;aspect-ratio:4/2.9;border:2px dashed var(--line);border-radius:18px;background:var(--well);display:grid;place-content:center;justify-items:center;gap:8px;color:var(--c);font-weight:600;position:relative}.drop small{font-weight:400;color:var(--soft)}.drop input{position:absolute;inset:0;opacity:0}.ph.has .drop{display:none}
.f{display:block;font-size:15px;color:var(--soft);margin-bottom:12px}.f .t,.f textarea{margin-top:5px}.r{display:grid;grid-template-columns:1fr 1fr;gap:12px}</style>"""
# name, look, its own address for the form, fields: (name, label, kind or choices)
SHOPS = {"threadly.example": ("Threadly", "--c:#8a2f5d;--ink:#261a20;--soft:#6f5d66;--bg:#fffdfe;--well:#f8eff3;--line:#eddde5", "/sell",
                              [("title", "Title", ""), ("condition", "Condition", ["New with tags", "Like new", "Good", "Worn in"]), ("size", "Size", ["XS", "S", "M", "L", "XL"]), ("price", "Listing price, in dollars", ""), ("story", "Describe it", "long")]),
         "bidbarn.example": ("Bidbarn", "--c:#1d55a8;--ink:#161d29;--soft:#5a6576;--bg:#fcfdff;--well:#edf2f9;--line:#dfe6f0", "/list-an-item",
                             [("item", "Item title, 80 characters at most", ""), ("state", "Item condition", ["New", "Pre-owned, excellent", "Pre-owned, good", "For parts"]), ("fit", "US size", ["Small (36)", "Medium (40)", "Large (44)"]), ("fixed", "Buy it now price, in dollars", ""), ("details", "Item description", "long")]),
         "cornerlot.example": ("Cornerlot", "--c:#1f6b52;--ink:#1a2420;--soft:#5b6a63;--bg:#fcfefd;--well:#ecf4f0;--line:#dde9e3", "/post",
                               [("name", "What are you selling?", ""), ("worn", "How used is it?", ["Never used", "Hardly used", "Used, no flaws", "Used, with flaws"]), ("letter", "Size", ["Small", "Medium", "Large"]), ("ask", "Your price, in dollars", ""), ("words", "Anything else to know?", "long")])}
HOSTS = tuple(SHOPS)
SAVED = {}
NEAR = [("d03", 95, "Old teacher’s desk"), ("mushroom-lamp", 48, "Mushroom lamp"), ("lounge-chair", 140, "Lounge chair"), ("record-player", 110, "Record player")]
MONEY = lambda x: re.sub(r"[^\d.]", "", str(x or "")) or "?"


def head(h): return top(SHOPS[h][0], "Nora", [("My items", "/mine", 0), ("Sell", SHOPS[h][2], 1)])


def get(h, p, q):
    n, look, form, fields = SHOPS[h]
    if p in (form, "/sell", "/new"): return new(h)
    if p in ("/mine", "/draft") and h in SAVED: return mine(h)
    return doc(f"{n}, second-hand near you", look, head(h) + '<main><h1>New today</h1><p class="sub">Signed in as Nora</p>' + grid(("/", a, f"${b}", c, "Pick-up or delivery") for a, b, c in NEAR) + "</main>")


def new(h):
    n, look, form, fields = SHOPS[h]
    box = lambda k, t, v: (f'<label class="f">{t}<textarea name="{k}" rows="3"></textarea></label>' if v == "long" else f'<label class="f">{t}<select class="t" name="{k}"><option value="">Choose</option>' + "".join(f"<option>{x}</option>" for x in v) + "</select></label>"
                           if v else f'<label class="f">{t}<input class="t" name="{k}" autocomplete="off"></label>')
    a, b, c, d, e = (box(*f) for f in fields)
    up = I('<path d="M12 16V4m0 0 4.5 4.5M12 4 7.5 8.5M4 15v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/>', 34)
    return doc(f"Sell on {n}", look, FORM + head(h) + f'''<main><h1>Sell on {n}</h1><form class="form" id="f"><div class="ph" id="ph"><label class="drop">{up}Add photos<small>Up to eight pictures</small><input type="file" id="photos" accept="image/*" multiple aria-label="Add photos"></label></div>
<div>{a}<div class="r">{b}{c}</div>{d}{e}<button class="btn" type="submit">Save draft</button></div></form></main>
<script>let P=[];const ph=document.getElementById("ph");document.getElementById("photos").onchange=async e=>{{const fs=[...e.target.files];const all=await Promise.all(fs.map(f=>new Promise(k=>{{const r=new FileReader;r.onload=()=>k(r.result);r.readAsDataURL(f)}})));all.forEach((u,i)=>{{P.push(u);const d=document.createElement("div");d.className="p";d.setAttribute("role","img");d.setAttribute("aria-label",fs[i].name);d.style.backgroundImage=`url(${{u}})`;ph.append(d)}});ph.classList.add("has")}};
document.getElementById("f").onsubmit=async e=>{{e.preventDefault();const o=Object.fromEntries(new FormData(e.target));o.photos=P;const r=await fetch("/save",{{method:"POST",body:JSON.stringify(o)}});location.href=await r.text()}}</script>''', 1.15)


def mine(h, live=False):
    n, look, form, fields = SHOPS[h]
    x = SAVED[h]
    t, c, s, p, w = (x.get(f[0]) or "" for f in fields)
    ph = "".join(f'<div class="p" role="img" aria-label="Photo {i + 1}" style="background-image:url({u})"></div>' for i, u in enumerate(x.get("photos") or []))
    state = f'<div class="ok" style="margin:0 0 14px">{OK}Your listing is online</div>' if live else '<p class="sub" style="margin:0 0 10px;font-weight:600">Draft, only you can see it</p>'
    act = "" if live else '<form method="post" action="/publish"><button class="btn" type="submit">Publish listing</button></form>'
    return doc(f"{t}, {n}", look, FORM + head(h) + f'<main><div class="form" style="margin:0"><div class="ph has"><div class="drop"></div>{ph}</div><div>{state}<h1>{esc(t)}</h1><div class="cost">${MONEY(p)}</div><div class="meta" style="margin:0 0 12px"><span>{esc(c)}</span><span>{esc(s)}</span></div><p class="txt" style="font-size:17px">{esc(w)}</p>{act}</div></div></main>', 1.15)


def post(h, p, form):
    if p == "/save":
        SAVED[h] = form
        return "/draft"
    return mine(h, True) if h in SAVED else None


def reset(): SAVED.clear()
