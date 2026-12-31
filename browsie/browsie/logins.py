"""The accounts a person has on sites, and which one a request means.

A browser holds one account per site, so two accounts of one site live in two browsers (an « identity », never shown: Browsie opens it by
itself). What is shown is the account: its site, its @, its client. The client is a label on the browser: two clients never share one.

`identities.client`: NULL = an agent the person made before accounts existed (its name is its label), '' = no client, else the label.
`logins`: the @ of each account, one per browser and site, and who said it: page (the site shows it) | said (the request) | human."""
import re
import sqlite3
import time

from . import db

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


def told_apart(con, name: str) -> str:
    """What a button says for a browser. Browsie opens one more for each second account of a site: those are never « Browsie » again and
    again, but the accounts they are there for."""
    from . import service
    shown = service.shown_name(con, name)
    if name == service.DEFAULT or shown != "Browsie":
        return shown
    mine = [a for a in accounts(con) if a["identity"] == name]
    names = list(dict.fromkeys(a["handle"] or a["site"] for a in sorted(mine, key=lambda a: not a["handle"])))
    return ", ".join(names[:2]) + (f" +{len(names) - 2}" if len(names) > 2 else "") or shown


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


# « as @lea », « post with lea », « my account @lea »: the words act AS this account. Anywhere else an @ is whoever they talk about or to.
_ROLE = r"(?:\b(?:as|using|en tant que|with|avec|depuis)|\b(?:my|mon|the|le)\s+(?:account|compte))\s+(?:(?:my|the|mon|le)\s+)?(?:(?:account|compte)\s+)?"
_NEW_ROLE = r"(?:\b(?:as|using|en tant que)|\b(?:my|mon)\s+(?:account|compte))\s+"   # an @ nobody knows: only what cannot be read another way
_NOT_AS = re.compile(r"\b(?:same|such|just|exactly|soon|well|good|much|many)\b[^.!?\n]*$", re.I)   # « the same as @nasa »
_NOT_WITH = re.compile(r"\b(?:shar\w*|chat\w*|talk\w*|speak\w*|compar\w*|collab\w*|meet\w*|partag\w*|discut\w*|parl\w*|messages?|conversations?)\b[^.!?\n]*$", re.I)
_ENDS = r"(?=\s*(?:[,:;.!?\n]|$)|\s+(?:account|compte|agent|profile|profil|client)\b)"


def _role(pattern: str, text: str) -> bool:
    for m in re.finditer(pattern, text, re.I | re.M):
        before = text[:m.start()]
        if not (_NOT_AS.search(before) if m.group(0).lower().startswith("as") else
                _NOT_WITH.search(before) if m.group(0).lower().startswith(("with", "avec")) else None):
            return True
    return False


def _acts_as(handle: str, text: str) -> bool:
    """The words use this account, they do not only mention it. A handle that is a plain word (`pro`) needs its @ or the end of the phrase."""
    n = re.escape(bare(handle))
    tail = r"(?![\w-]|\.\w)"
    return (_role(rf"{_ROLE}(?:@|u/){n}{tail}", text) or _role(rf"{_ROLE}{n}{_ENDS if bare(handle).isalpha() else tail}", text)
            or bool(re.search(rf"\b(?:my|mon)\s+(?:@|u/)?{n}\s+(?:account|compte)\b", text, re.I)))


def _for_client(client: str, text: str, known_site: bool) -> bool:
    """The words are for this client. A label of one word may be a common one (« find work in Paris », « MacBook Pro »): it must be pointed at."""
    n = re.escape(client)
    if re.search(rf"^\s*{n}\s*[,:]|\b(?:agent|profile|profil|client)\s+{n}(?![\w-])|(?<![\w-]){n}\s+(?:agent|profile|account)\b", text, re.I | re.M):
        return True
    if " " in client:
        return _said(client, text)
    return (_role(rf"\b(?:as|using|on|with|sur|avec)\s+{n}{_ENDS}", text)
            or known_site and bool(re.search(rf"\b(?:for|pour)\s+{n}(?![\w-]|\.\w)", text, re.I)))


def choose(con, text: str) -> dict:
    """Which account the words mean: {identity, why, choices, new, said}. `identity` '' = none needed or known, or the person must say which
    (`choices`). `new` = {site, handle}: they use an account of this site that is not there yet. `said` = their own words settle it, no
    reader may say otherwise. Never a guess between two accounts, and an @ they only talk about or to never is the account to use."""
    known = [a for a in accounts(con) if a["state"] != "leaving"]
    here = [a for a in known if names_site(text, a["site"])]
    mention = [a for a in known if a["handle"] and (_said(bare(a["handle"]), text) or a["handle"] in text)]
    used = [a for a in mention if _acts_as(a["handle"], text)]
    clients = {a["client"] for a in known if a["client"] and _for_client(a["client"], text, any(h["client"] == a["client"] for h in here))}
    empty = {"identity": "", "why": "", "choices": [], "new": None, "said": False}

    def once(rows: list) -> list:   # a browser that holds two of the sites is one answer
        return list({a["identity"]: a for a in reversed(rows)}.values())[::-1]

    def one(rows: list, why: str, said: bool = True) -> dict:
        spaces = {a["identity"] for a in rows}
        return {**empty, "identity": spaces.pop(), "why": why, "said": said} if len(spaces) == 1 else {**empty, "choices": once(rows), "said": said}

    both = [a for a in used if a in here] if here else used
    if both:
        if clients and not any(a["client"] in clients for a in both):   # « for Paul, as @nora »: the words disagree
            return {**empty, "choices": once([*both, *(a for a in here or known if a["client"] in clients)]), "said": True}
        return one([a for a in both if a["client"] in clients] or both, "named")
    asked = re.search(rf"{_NEW_ROLE}((?:@|u/)[\w.-]*\w)|\b(?:my|mon)\s+((?:@|u/)[\w.-]*\w)\s+(?:account|compte)\b", text, re.I)
    if asked and not (asked.group(0).lower().startswith("as") and _NOT_AS.search(text[:asked.start()])) and len({a["site"] for a in here}) == 1:
        fit = [a for a in here if a["client"] in clients] if clients else here   # « as @lea_laughs », when the site only knows @lea_cooks
        if any(not a["handle"] for a in fit):
            return {**empty, "choices": once(fit), "said": True}
        new = {"site": here[0]["site"], "handle": clean(asked.group(1) or asked.group(2))}
        return {**empty, "new": {**new, "client": sorted(clients)[0]} if clients else new, "said": True}
    if clients:
        fit = [a for a in (here or known) if a["client"] in clients]
        if fit:
            return one(fit, "client")
        # this client has no account on the site they name: never another client's
        return {**empty, "new": {"site": here[0]["site"], "handle": "", "client": sorted(clients)[0]}, "said": True}
    if not here:   # an @ of theirs and no site: one of the accounts of that site
        here = [a for a in known if a["site"] in {m["site"] for m in mention}]
    by_site: dict[str, list] = {}
    for a in here:
        by_site.setdefault(a["site"], []).append(a)
    several = [a for rows in by_site.values() if len(rows) > 1 for a in rows]
    if several:   # another site named may settle it: one browser that holds them all
        fit = set.intersection(*({a["identity"] for a in rows} for rows in by_site.values()))
        if len(fit) == 1 and len(by_site) > 1:
            return {**empty, "identity": fit.pop(), "why": "only one"}
        return {**empty, "choices": once(several)}
    return one(here, "only one", False) if here else empty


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
