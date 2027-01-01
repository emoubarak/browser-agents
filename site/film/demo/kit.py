"""What the made-up sites of the films share: their look, their pages, and the small voice that tells film.py what happens on them."""
import html
import json
import re
from datetime import date, timedelta
from urllib.parse import parse_qs, urlparse

T = date.today(); day = lambda n: (lambda d: f"{d:%b} {d.day}")(T - timedelta(n)); esc = html.escape
I = lambda p, s=20, w=1.8: f'<svg width="{s}" height="{s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round">{p}</svg>'
OK = I('<path d="m5 12.5 4.5 4.5L19 7.5"/>', 18, 2.6); PIN = I('<path d="M12 21s7-6.2 7-11.5A7 7 0 0 0 5 9.5C5 14.8 12 21 12 21Z"/><circle cx="12" cy="9.5" r="2.4"/>', 16)
BASE = """*{box-sizing:border-box;margin:0}html{-webkit-text-size-adjust:100%}body{font:17px/1.5 Geist,sans-serif;color:var(--ink);background:var(--bg)}a{color:inherit;text-decoration:none}img{display:block}
header{display:flex;align-items:center;gap:26px;padding:16px 40px;border-bottom:1px solid var(--line)}header>a b{font:700 27px Geist;color:var(--c);letter-spacing:-.04em}header nav{display:flex;align-items:center;gap:22px;margin-left:auto;font-size:16px;color:var(--soft)}
.me{display:flex;align-items:center;gap:10px;color:var(--ink)}.me i{width:34px;height:34px;border-radius:50%;background:var(--c);color:#fff;display:grid;place-items:center;font:600 15px Geist;font-style:normal}.pill{background:var(--c);color:#fff;border-radius:99px;padding:10px 20px;font-weight:600}
.find{flex:1;max-width:430px;display:flex;align-items:center;gap:10px;height:46px;border-radius:99px;background:var(--well);padding:0 18px;color:var(--soft)}.find input{border:0;background:none;outline:0;font:17px Geist;color:var(--ink);width:100%}
main{padding:18px 40px 56px}h1{font:650 34px/1.12 Geist;letter-spacing:-.04em}.sub{color:var(--soft);margin-top:4px}
.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:24px 18px;margin-top:20px}.it img{width:100%;aspect-ratio:4/3;object-fit:cover;border-radius:14px}.it b{display:block;font:650 20px/1.2 Geist;margin-top:10px;letter-spacing:-.02em}.it p{line-height:1.35;margin-top:3px}.it small{color:var(--soft);font-size:15px}
.one{display:grid;grid-template-columns:1.15fr 1fr;gap:38px}.one .big{width:100%;aspect-ratio:4/3;object-fit:cover;border-radius:18px}.one h1{font-size:33px}.cost{font:650 32px Geist;letter-spacing:-.03em;margin:8px 0 12px}.txt{font-size:19px;line-height:1.5;color:var(--ink)}.meta{display:flex;flex-wrap:wrap;gap:6px 18px;color:var(--soft);margin:12px 0 0;font-size:16px}.meta span{display:flex;gap:6px;align-items:center}
textarea,input.t,select.t{display:block;width:100%;border:1px solid var(--line);border-radius:14px;background:#fff;padding:12px 16px;font:17px/1.45 Geist;color:var(--ink);outline:0;resize:none}textarea:focus,input.t:focus{border-color:var(--c);box-shadow:0 0 0 4px color-mix(in srgb,var(--c) 16%,transparent)}
.btn{display:block;width:100%;height:54px;border:0;border-radius:14px;background:var(--c);color:#fff;font:600 18px Geist;margin-top:12px;text-align:center}.ok{display:inline-flex;gap:10px;align-items:center;background:#e0f3e8;color:#146c3b;border-radius:99px;padding:10px 18px;font-weight:600;margin:16px 0 0}
@media(max-width:700px){header{padding:12px 16px;gap:12px}header nav a:not(.me),.me span{display:none}main{padding:14px 16px 30px}.grid{grid-template-columns:1fr 1fr;gap:16px 12px}.one,.form{display:block!important}.one>div{margin-top:16px}h1,.one h1{font-size:26px}}"""
def doc(t, css, body, z=1.3): return f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(t)}</title><style>@font-face{{font-family:Geist;src:url(/geist.woff2);font-weight:100 900}}:root{{{css}}}{BASE}@media(min-width:900px){{html{{zoom:{z}}}}}</style>{body}{VOICE}'
LENS = I('<circle cx="11" cy="11" r="6.5"/><path d="m16 16 4.5 4.5"/>')
def top(name, who, links, q=None, ph=""):
    f = f'<form class="find" action="/search">{LENS}<input name="q" aria-label="Search {name}" placeholder="{ph}" value="{esc(q or "")}"></form>' if ph else ""
    return f'<header><a href="/"><b>{name}</b></a>{f}<nav>' + "".join(f'<a href="{u}"{" class=pill" if p else ""}>{t}</a>' for t, u, p in links) + f'<a class="me" href="/me" aria-label="Signed in as {who}"><i>{who.strip("@")[0].upper()}</i><span>{who}</span></a></nav></header>'


VOICE = """<script>(()=>{const say=k=>navigator.sendBeacon('/_ev',k),w={};
addEventListener('input',e=>{const n=e.target.name||e.target.id;if(!n)return;clearTimeout(w[n]);w[n]=setTimeout(()=>say((e.target.type==='file'?'photos ':'typed ')+n),450)},true)})()</script>"""


def grid(items):   # (address, picture, big line, words, small line)
    return '<div class="grid">' + "".join(f'<a class="it" href="{u}"><img src="/web/{p}.webp" alt=""><b>{b}</b><p>{esc(t)}</p><small>{s}</small></a>' for u, p, b, t, s in items) + "</div>"


def one(pic, title, cost, text, meta, box=""):   # a page with its photo on the left and its words on the right: the films know where both are
    m = "".join(f"<span>{x}</span>" for x in meta)
    return (f'<main><div class="one"><img class="big" src="/web/{pic}.webp" alt="{esc(title)}"><div><h1>{esc(title)}</h1><div class="cost">{cost}</div>'
            f'<p class="txt">{text}</p><div class="meta">{m}</div>{box}</div></div></main>')


def write(to, action, sent=None, done="Message sent", name="message", ph="", button="Send message"):
    if sent:
        return f'<div class="ok">{OK}{done}</div><p class="txt" style="margin-top:14px">{esc(sent)}</p>'
    return (f'<form method="post" action="{action}" style="margin-top:20px"><textarea name="{name}" rows="3" aria-label="Message to {esc(to)}" placeholder="{ph or "Write to " + esc(to)}"></textarea>'
            f'<button class="btn" type="submit">{button}</button></form>')
