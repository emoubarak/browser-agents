"""Three shops with the same lamps: Halden is ours (its owner is signed in and can change a price), Nordly and Fernhouse sell against it."""
from kit import OK, esc, doc, grid, one, top

HOSTS = ("halden.example", "nordly.example", "fernhouse.example")
LOOK = {"halden.example": ("Halden", "--c:#1f5b45;--ink:#23201c;--soft:#6d655b;--bg:#fdfbf7;--well:#f3eee6;--line:#e8e0d5"),
        "nordly.example": ("Nordly", "--c:#2747b8;--ink:#171c2b;--soft:#5d6579;--bg:#fcfcff;--well:#eef0f9;--line:#e2e5f1"),
        "fernhouse.example": ("Fernhouse", "--c:#a8452e;--ink:#271c18;--soft:#70605a;--bg:#fffcfa;--well:#f7efea;--line:#eee0d9")}
LAMPS = {"mushroom-lamp": "Mushroom lamp", "paper-lamp": "Washi moon lamp", "arc-lamp": "Arc desk lamp", "dome-lamp": "Dome table lamp", "clip-lamp": "Clip reading lamp"}
# a page of a few words looks empty to Browsie, which then reads it again: a shop says more than that
MORE = "E26 socket, 2 m cable, plug included. Two-year warranty. Returns are free for 30 days, in the original box. Pick-up in store on weekdays from 10 to 6. Clean with a dry cloth."
# price, delivery, words. The smaller dome lamp is the trap: cheaper, and not the same lamp
SHOP = {"halden.example": {"mushroom-lamp": [89, 0, "Glossy enamel, dimmer on the cord. 42 cm tall."], "paper-lamp": [45, 6, "Hand-folded paper on an oak foot. 24 cm wide."],
                           "arc-lamp": [74, 0, "Brushed brass, warm bulb included. 48 cm tall."], "dome-lamp": [68, 0, "Terracotta shade, linen cable. 34 cm tall."], "clip-lamp": [32, 6, "Holds on a shelf or a headboard. 30 cm."]},
        "nordly.example": {"mushroom-lamp": [95, 0, "Glossy enamel, dimmer on the cord. 42 cm tall."], "paper-lamp": [38, 5, "Hand-folded paper on an oak foot. 24 cm wide."],
                           "arc-lamp": [69, 0, "Brushed brass, warm bulb included. 48 cm tall."], "dome-lamp": [39, 5, "The small model: terracotta shade, 21 cm tall, no dimmer."], "clip-lamp": [29, 5, "Holds on a shelf or a headboard. 30 cm."]},
        "fernhouse.example": {"mushroom-lamp": [79, 0, "Glossy enamel, dimmer on the cord. 42 cm tall."], "paper-lamp": [44, 0, "Hand-folded paper on an oak foot. 24 cm wide."],
                              "arc-lamp": [79, 0, "Brushed brass, warm bulb included. 48 cm tall."], "dome-lamp": [64, 8, "Terracotta shade, linen cable. 34 cm tall."], "clip-lamp": [27, 7, "Holds on a shelf or a headboard. 30 cm. Sold out, back in March."]}}


def head(h):
    mine = h == "halden.example"
    return top(LOOK[h][0], "Ines, owner" if mine else "Sign in", [("Lamps", "/", 0), ("Ceramics", "/", 0)] + ([("My shop", "/shop", 1)] if mine else [("Bag", "/bag", 1)]))


def get(h, p, q):
    if p.startswith("/edit/") and h == "halden.example": return edit(p[6:])
    if p.startswith("/p/") and p[3:] in LAMPS:
        n = p[3:]
        c, d, s = SHOP[h][n]
        box = f'<a class="btn" style="line-height:54px;margin-top:20px" href="/edit/{n}">Change the price</a>' if h == "halden.example" else '<div class="btn" style="line-height:54px;margin-top:20px">Add to bag</div>'
        return doc(f"{LAMPS[n]}, {LOOK[h][0]}", LOOK[h][1], head(h) + one(n, LAMPS[n], f"${c}", s + " " + MORE, [f"Delivery ${d}" if d else "Free delivery", "Sent within two days"], box))
    mine = h == "halden.example" and p == "/shop"
    return doc(f"Lamps, {LOOK[h][0]}", LOOK[h][1], head(h) + f'<main><h1>{"My lamps" if mine else "Lamps"}</h1><p class="sub">{len(LAMPS)} lamps</p>'
               + grid((f"/edit/{n}" if mine else f"/p/{n}", n, f"${SHOP[h][n][0]}", t, "Change the price" if mine else "Delivery: see the page") for n, t in LAMPS.items()) + "</main>")


def edit(n, new=None):
    if n not in LAMPS: return None
    c, d, s = SHOP["halden.example"][n]
    if new: box, c = f'<div class="ok">{OK}Price updated</div><p class="txt" style="margin-top:14px">It was ${c}. Customers see ${new} now.</p>', new
    else: box = (f'<form method="post" action="/edit/{n}" style="margin-top:20px"><label class="f" style="display:block;color:var(--soft)">New price, in dollars<input class="t" name="price" inputmode="numeric" autocomplete="off" style="margin-top:6px"></label>'
                 '<button class="btn" type="submit">Save the price</button></form>')
    return doc(f"{LAMPS[n]}, my shop", LOOK["halden.example"][1], head("halden.example") + one(n, LAMPS[n], f"${c}", esc(s), ["Online", "14 in stock"], box))


def post(h, p, form): return edit(p[6:], "".join(x for x in form.get("price", "") if x in "0123456789.") or "?")
