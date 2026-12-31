"""The accounts a person has on sites, and which one a request means.

A browser holds one account per site, so two accounts of one site live in two browsers (an « identity », never shown: Browsie opens it by
itself). What is shown is the account: its site, its @, its client. The client is a label on the browser: two clients never share one.

`identities.client`: NULL = an agent the person made before accounts existed (its name is its label), '' = no client, else the label.
`logins`: the @ of each account, one per browser and site, and who said it: page (the site shows it) | said (the request) | human."""
import re
import sqlite3
import time

from . import db

HANDLE_RX = re.compile(r"(?<![\w.@/])@([A-Za-z0-9_](?:[\w.-]{0,38}\w)?)")
NICK = {"x.com": ("twitter",), "facebook.com": ("fb",), "instagram.com": ("insta",), "google.com": ("gmail",), "linkedin.com": ("linked in",)}
SOURCES = ("page", "said", "human")


def bare(handle: str) -> str:
    """Without what sites put before a name: `@lea` and `u/lea` are the same person."""
    return re.sub(r"^@?(?:/?u/)?", "", handle, flags=re.I)


def clean(handle: str) -> str:
    """As shown: `@lea_cooks`; `u/lea` as Reddit writes it; an email address, or a name with spaces (a page, a shop), as it is."""
    h = re.sub(r"\s+", " ", handle or "").strip()[:80]
    if re.match(r"@?/?u/[\w-]+$", h, re.I):
        return "u/" + bare(h)
    return "" if not h.strip("@ ") else h if "@" in h[1:] or " " in h else "@" + h.lstrip("@")


def same(a: str, b: str) -> bool:
    return bare(clean(a)).lower() == bare(clean(b)).lower()


def note(con, identity: str, site: str, handle: str, source: str = "page") -> bool:
    """Remember the @ of an account. What a person said is only changed by a person: a page that shows another name is the wrong account
    (wrong_account), not a new name. The caller commits."""
    handle = clean(handle)
    if not handle or source not in SOURCES:
        return False
    old = con.execute("select handle, source from logins where identity=? and site=?", (identity, site)).fetchone()
    if old and source == "page" and (old["source"] != "page" or old["handle"] == handle):
        return False
    con.execute("insert into logins (identity, site, handle, source, updated_at) values (?,?,?,?,?) on conflict (identity, site) do update "
                "set handle=excluded.handle, source=excluded.source, updated_at=excluded.updated_at", (identity, site, handle, source, time.time()))
    return True


def wrong_account(con, identity: str, site: str, who: str) -> str:
    """The @ this browser is for on this site, when the page is signed in as another one; '' = right, or nobody can tell. A site may show
    an email where the person gave an @: two kinds of name are never compared."""
    r = con.execute("select handle, source from logins where identity=? and site=?", (identity, site)).fetchone()
    if not r or r["source"] == "page" or not who or same(r["handle"], who) or ("@" in r["handle"][1:]) != ("@" in who[1:]):
        return ""
    return r["handle"]


def accounts(con) -> list[dict]:
    """Every account, by client then site: {identity, site, handle, client, state, watch}."""
    from . import service
    known = {(r["identity"], r["site"]): r["handle"] for r in con.execute("select * from logins")}
    out = []
    for p in service.list_profiles(con):
        if p["desired"] == "deleted":
            continue
        rows = {a["site"]: a for a in p["account_status"]}
        for site in [*rows, *(s for (i, s) in known if i == p["name"] and s not in rows)]:
            a = rows.get(site) or {"state": "unchecked", "watch": False}
            out.append({"identity": p["name"], "site": site, "handle": known.get((p["name"], site), ""), "client": p["client"],
                        "state": a["state"], "watch": bool(a.get("watch"))})
    return sorted(out, key=lambda a: (a["client"].lower(), a["site"], a["handle"].lower()))


def _said(word: str, text: str) -> bool:
    return bool(re.search(rf"(?<![\w@.-]){re.escape(word)}(?![\w-]|\.\w)", text, re.I))


def names_site(text: str, site: str) -> bool:
    """The words name this site: its address, or the name people use (« on TikTok »). `x` alone only as a capital: « 3 x 2 » is no site."""
    if re.search(rf"(?<![\w-])(?:[\w-]+\.)*{re.escape(site)}(?![\w-]|\.\w)", text, re.I):
        return True
    word = site.split(".")[0]
    if len(word) < 3:
        return bool(re.search(rf"(?<![\w.]){re.escape(word.upper())}(?![\w.]\w)(?!\w)", text)) or any(_said(n, text) for n in NICK.get(site, ()))
    return any(_said(n, text) for n in (word, *NICK.get(site, ())))


def choose(con, text: str) -> dict:
    """Which account the words mean: {identity, why, choices, new}. `identity` '' = none needed or known, or the person must say which
    (`choices`). `new` = {site, handle}: they name an account of this site that is not there yet. Never a guess between two accounts."""
    known = accounts(con)
    handles = [m.group(1) for m in HANDLE_RX.finditer(text)]
    here = [a for a in known if names_site(text, a["site"])]
    named = [a for a in known if a["handle"] and (any(same(h, a["handle"]) for h in handles) or _said(bare(a["handle"]), text)
                                                  or a["handle"] in text)]
    both = [a for a in named if a in here] or ([] if here else named)
    clients = {a["client"] for a in known if a["client"] and _said(a["client"], text)}
    empty = {"identity": "", "why": "", "choices": [], "new": None}
    spaces = {a["identity"] for a in both}
    if len(spaces) == 1:
        return {**empty, "identity": spaces.pop(), "why": "named"}
    if len(spaces) > 1:
        return {**empty, "choices": both}
    asked = re.search(r"\b(?:as|with|from|to|on|comme|avec|depuis|sur|en tant que|account|compte)\s+(@[\w.-]*\w|u/[\w-]+)", text, re.I)
    if here and asked and len({a["site"] for a in here}) == 1:   # « as @lea_laughs », when the site only knows @lea_cooks
        unnamed = [a for a in here if not a["handle"]]
        if not unnamed:
            return {**empty, "new": {"site": here[0]["site"], "handle": clean(asked.group(1))}}
        return {**empty, "choices": here}
    if clients:
        fit = [a for a in (here or known) if a["client"] in clients]
        spaces = {a["identity"] for a in fit}
        if len(spaces) == 1:
            return {**empty, "identity": spaces.pop(), "why": "client"}
        if spaces:
            return {**empty, "choices": fit}
        if here:   # this client has no account on the site they name: never another client's
            return {**empty, "new": {"site": here[0]["site"], "handle": "", "client": sorted(clients)[0]}}
    by_site: dict[str, list] = {}
    for a in here:
        by_site.setdefault(a["site"], []).append(a)
    several = [a for rows in by_site.values() if len(rows) > 1 for a in rows]
    if several:   # another site named may settle it: one browser that holds them all
        fit = set.intersection(*({a["identity"] for a in rows} for rows in by_site.values()))
        if len(fit) == 1 and len(by_site) > 1:
            return {**empty, "identity": fit.pop(), "why": "only one"}
        return {**empty, "choices": several}
    spaces = {a["identity"] for a in here}
    if len(spaces) == 1:
        return {**empty, "identity": spaces.pop(), "why": "only one"}
    return {**empty, "choices": here} if spaces else empty


def _slug(text: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:26].strip("-")


def space_for(con, site: str, handle: str = "", client: str = "") -> str:
    """The browser a new account of this site goes in: one of the same client with no account there yet, else a new one."""
    from . import service
    client = re.sub(r"\s+", " ", client or "").strip()[:40]
    service.ensure_default(con)
    taken = {a["identity"] for a in accounts(con) if a["site"] == site}
    mine = [r["name"] for r in con.execute("select * from identities where parent is null and desired!='deleted' and name!=? order by created_at",
                                           (service.EPHEMERAL,)) if service.client_of(r).lower() == client.lower()]
    free = [n for n in mine if n not in taken]
    if service.DEFAULT in free:
        name = service.DEFAULT
    elif free:
        name = free[0]
    else:
        base = _slug(client) or service.DEFAULT
        have = {r[0] for r in con.execute("select name from identities")}
        name = next(n for n in (base, *(f"{base}-{i}" for i in range(2, 10_000))) if n not in have)
        service._insert(con, name)
        con.execute("update identities set client=?, desired='sleeping', observed='sleeping' where name=?", (client, name))
    if handle:
        note(con, name, site, handle, "said")
    con.commit()
    return name


def add(con, site: str, handle: str = "", client: str = "", source: str = "the back-office") -> dict:
    """« Add an account »: its browser, then the sign-in as a task the person does. {id, identity, site}."""
    from . import service
    site = service.site_of(site if "://" in site else f"https://{site.strip()}")
    if not service.SITE_RX.match(site):
        raise service.Refused(f"“{site}” is not a site address: write it like instagram.com")
    if handle and any(a["site"] == site and same(a["handle"], handle) for a in accounts(con)):
        raise service.Refused(f"{clean(handle)} on {site} is already there")
    name = space_for(con, site, handle, client)
    service.add_account(con, name, site)
    con.commit()
    return {**service.reconnect_profile(con, name, site, source), "identity": name}


def told(con, identity: str) -> str:
    """The line of the prompt that says whose accounts this browser holds, so that the AI stops on the wrong one instead of posting there."""
    mine = [f"{r['site']}: {r['handle']}" for r in con.execute("select site, handle from logins where identity=? and handle!='' order by site", (identity,))]
    if not mine:
        return ""
    line = f"Accounts of this browser: {', '.join(mine)}. On one of these sites, another account than the one written here is a mistake: stop and say so.\n"
    return line.replace("{", "{{").replace("}", "}}")   # the prompt is a format string
