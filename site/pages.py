#!/usr/bin/env python3
"""The pages by job are listed here once: this writes them in the menu and the foot of every page, in sitemap.xml and in _headers.
The other links of the menu are in LINKS. It also signs site.css and site.js in every page (site.css?v=…): a browser keeps them four hours, and a new page
with an old style is a broken page.

    python3 site/pages.py           # after adding a page to USES, changing a link of the menu, site.css or site.js
    python3 site/pages.py --check   # says what is not up to date, writes nothing (exit 1)
"""
import hashlib
import re
import sys
from pathlib import Path

PUBLIC = Path(__file__).resolve().parent / "public"
# address, name in the menu, one line, picture (assets/menu-<picture>.webp, 480x300: a moment of its film)
USES = [
    ("facebook-marketplace-search", "Facebook Marketplace", "Describe it, get the short list.", "marketplace"),
    ("ai-for-real-estate-agents", "Real estate agents", "Photos in, listing filled in.", "agents"),
    ("fsbo-leads", "FSBO leads", "Owners first, dealers out.", "fsbo"),
    ("competitor-price-monitoring", "Competitor prices", "Every rival next to you.", "prices"),
    ("ai-apartment-finder", "Apartment hunting", "The real rent, fees included.", "homes"),
    ("crosslisting-app", "Crosslisting", "One item, a draft on each site.", "sell"),
    ("automate-data-entry", "Data entry", "PDFs in, forms filled in.", "bills"),
    ("find-off-market-properties", "Off-market homes", "Public records, read for you.", "county"),
]
# The menu opens pages only, never a part of the first page: one rule, so nobody wonders where a click leads.
LINKS = [("pricing", "Pricing"), ("organizations", "Organizations"), ("https://usebrowsie.pages.dev/", "Docs"), ("https://github.com/mahdidaemon/browsie", "GitHub")]
PAGES = ["pricing", "download", "organizations"]   # with USES, the pages for _headers and the foot
MENU_ICON = '<symbol id="i-menu" viewBox="0 0 24 24"><path d="M4.5 8.5h15M4.5 15.5h15"/></symbol>'


def icon(name, cls=""):
    return f'<svg class="i{cls}" aria-hidden="true"><use href="#i-{name}"/></svg>'


def header(old, slug):
    brand = re.search(r'<a class="brand" href="([^"]+)">.*?</a>', old, re.S)
    root = "/" if brand[1] == "/" else ""             # "/" where the address can be any depth (404)
    def link(to, name):
        here = ' aria-current="page"' if to == slug else ""
        return f'<a href="{"" if ":" in to else root}{to}"{here}>{name}</a>'
    uses = "\n".join(
        f'<li><a href="{root}{s}"{" aria-current=" + chr(34) + "page" + chr(34) if s == slug else ""}>'
        f'<img src="{root}assets/menu-{pic}.webp" width="480" height="300" alt="" loading="lazy"><b>{name}</b><span>{line}</span></a></li>'
        for s, name, line, pic in USES)
    return f'''<header class="top"><div class="wrap">
{brand[0]}
<nav aria-label="Main">
<details class="menu"><summary><span class="word">Use cases</span>{icon("down", " word")}<span class="thin sr">Menu</span>{icon("menu", " thin")}</summary>
<div class="panel"><ul class="uses">
{uses}
</ul><ul class="also">{"".join(f"<li>{link(*x)}</li>" for x in LINKS)}</ul></div></details>
{chr(10).join(link(*x) for x in LINKS)}
<button type="button" data-do="theme" aria-label="Light or dark">{icon("theme")}</button>
<a class="btn main" href="{root}download"{" aria-current=" + chr(34) + "page" + chr(34) if slug == "download" else ""}>Download</a>
</nav></div></header>'''


def page(text, slug):
    old = re.search(r'<header class="top">.*?</header>', text, re.S)
    if not old:
        return text
    root = "/" if '<a class="brand" href="/">' in old[0] else ""
    text = text.replace(old[0], header(old[0], slug))
    if 'id="i-menu"' not in text:
        text = text.replace('<symbol id="i-down"', MENU_ICON + '\n<symbol id="i-down"', 1)
    foot = ('<nav aria-label="Use cases"><h3>Use cases</h3><ul>'
            + "".join(f'<li><a href="{root}{s}">{name}</a></li>' for s, name, _, _ in USES) + "</ul></nav>")
    text = re.sub(r'<nav aria-label="(?:What for|Use cases)"><h3>.*?</nav>', lambda _: foot, text, flags=re.S)
    use = ('<nav aria-label="Use it"><h3>Use it</h3><ul>' + "".join(f'<li><a href="{"" if ":" in to else root}{to}">{name}</a></li>' for to, name in
           [("download", "Download"), *LINKS[:2], (LINKS[2][0], "Documentation")]) + "</ul></nav>")
    return re.sub(r'<nav aria-label="Use it"><h3>.*?</nav>', lambda _: use, text, flags=re.S)


def quote(text):
    """The « Ask for a quote » form of the first page and its three steps, in every page that has them. Only the example in the box differs."""
    steps = re.compile(r'<ol class="then">.*?</ol><p class="small">.*?</p>', re.S)
    if steps.search(text):
        text = steps.sub(lambda _: steps.search((PUBLIC / "index.html").read_text())[0], text)
    form = re.compile(r'<form class="form" id="ask".*?</form>', re.S)
    example = re.compile(r'(<textarea[^>]*placeholder=")[^"]*')
    own = form.search(text)
    if not own:
        return text
    model = form.search((PUBLIC / "index.html").read_text())[0]
    return text.replace(own[0], example.sub(lambda _: example.search(own[0])[0], model))


def install(text):
    """The three installers of the first page, in download.html."""
    own = re.compile(r'(<div class="frame" id="get">).*?(</div><!-- get -->)', re.S)
    model = re.search(r'<div class="os">.*?(?=<div class="next">)', (PUBLIC / "index.html").read_text(), re.S)[0].rstrip()
    return own.sub(lambda m: m[1] + model + m[2], text)


def signed(text):
    """site.css and site.js with a few letters of what they hold: they change, their address changes."""
    for f in ("site.css", "site.js"):
        v = hashlib.sha256((PUBLIC / f).read_bytes()).hexdigest()[:8]
        text = re.sub(rf'((?:href|src)="/?{re.escape(f)})(?:\?v=\w+)?"', rf'\g<1>?v={v}"', text)
    return text


def sitemap(text):
    for s, *_ in USES:
        day = re.search(r'"dateModified":"([\d-]+)"', (PUBLIC / f"{s}.html").read_text())[1]
        line = f"<url><loc>https://browsie.dev/{s}</loc><lastmod>{day}</lastmod></url>"
        text, n = re.subn(rf"<url><loc>https://browsie\.dev/{s}</loc>.*?</url>", line, text)
        if not n:
            text = text.replace("</urlset>", line + "\n</urlset>")
    return text


def headers(text):
    for s in [*PAGES, *(u[0] for u in USES)]:
        if f"\n/{s}\n" not in text:
            text = text.rstrip("\n") + f"\n/{s}\n  Cache-Control: public, max-age=0, must-revalidate, no-transform\n"
    return text


def main(check=False):
    late = []
    for f in [*sorted(PUBLIC.glob("*.html")), PUBLIC / "sitemap.xml", PUBLIC / "_headers"]:
        old = f.read_text()
        new = signed(install(quote(page(old, f.stem)))) if f.suffix == ".html" else sitemap(old) if f.name == "sitemap.xml" else headers(old)
        if new != old:
            late.append(f.name)
            if not check:
                f.write_text(new)
    for *_, pic in USES:
        if not (PUBLIC / f"assets/menu-{pic}.webp").exists():
            sys.exit(f"missing picture: assets/menu-{pic}.webp")
    print(("not up to date: " if check else "written: ") + ", ".join(late) if late else "up to date")
    return bool(check and late)


if __name__ == "__main__":
    sys.exit(main("--check" in sys.argv[1:]))
