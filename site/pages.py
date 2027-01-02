#!/usr/bin/env python3
"""The pages by job are listed here once: this writes them in the menu and the foot of every page, in sitemap.xml and in _headers.
The other links of the menu are in LINKS.

    python3 site/pages.py           # after adding a page to USES, or changing a link of the menu
    python3 site/pages.py --check   # says what is not up to date, writes nothing (exit 1)
"""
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
LINKS = [("#how", "How it works"), ("pricing", "Pricing"), ("#setup", "For organizations"), ("https://usebrowsie.pages.dev/", "Docs"),
         ("https://github.com/mahdidaemon/browsie", "GitHub")]
MENU_ICON = '<symbol id="i-menu" viewBox="0 0 24 24"><path d="M4.5 8.5h15M4.5 15.5h15"/></symbol>'


def icon(name, cls=""):
    return f'<svg class="i{cls}" aria-hidden="true"><use href="#i-{name}"/></svg>'


def header(old, slug):
    brand = re.search(r'<a class="brand" href="([^"]+)">.*?</a>', old, re.S)
    home = brand[1]                                   # "#top" on the first page, "/" where the address can be any depth, else "./"
    root = "/" if home == "/" else ""
    first = "" if home == "#top" else home
    def link(to, name):
        here = ' aria-current="page"' if to == slug else ""
        return f'<a href="{first if to[0] == "#" else "" if ":" in to else root}{to}"{here}>{name}</a>'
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
<a class="btn main" href="{first}#download">Download</a>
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
    return re.sub(r'<nav aria-label="(?:What for|Use cases)"><h3>.*?</nav>', lambda _: foot, text, flags=re.S)


def quote(text):
    """The « Ask for a quote » form of the first page, in every page by job. Only the example in the box differs."""
    form = re.compile(r'<form class="form" id="ask".*?</form>', re.S)
    example = re.compile(r'(<textarea[^>]*placeholder=")[^"]*')
    own = form.search(text)
    if not own:
        return text
    model = form.search((PUBLIC / "index.html").read_text())[0]
    return text.replace(own[0], example.sub(lambda _: example.search(own[0])[0], model))


def sitemap(text):
    for s, *_ in USES:
        day = re.search(r'"dateModified":"([\d-]+)"', (PUBLIC / f"{s}.html").read_text())[1]
        line = f"<url><loc>https://browsie.dev/{s}</loc><lastmod>{day}</lastmod></url>"
        text, n = re.subn(rf"<url><loc>https://browsie\.dev/{s}</loc>.*?</url>", line, text)
        if not n:
            text = text.replace("</urlset>", line + "\n</urlset>")
    return text


def headers(text):
    for s, *_ in USES:
        if f"\n/{s}\n" not in text:
            text = text.rstrip("\n") + f"\n/{s}\n  Cache-Control: public, max-age=0, must-revalidate, no-transform\n"
    return text


def main(check=False):
    late = []
    for f in [*sorted(PUBLIC.glob("*.html")), PUBLIC / "sitemap.xml", PUBLIC / "_headers"]:
        old = f.read_text()
        new = quote(page(old, f.stem)) if f.suffix == ".html" else sitemap(old) if f.name == "sitemap.xml" else headers(old)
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
