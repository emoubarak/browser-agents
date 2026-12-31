"""A password written in a request (#30). The AI may need it to sign in, so it stays while the task goes; once the task has ended,
the browser is signed in and the password is of no use any more: it is taken out of everything the task left here (its request, its
messages, the schedule that repeats it, its files). Until then, no screen and no notification shows it."""

import json
import re
import time

HIDDEN = "••••••"
RETRY_S = 86400   # a task that failed or was stopped keeps it that long
_WORD = r"(?:pass(?:word|wd|code|phrase)|pwd|mots?\s+de\s+passe|mdp|contrase[ñn]a|passwort|kennwort|senha)"
_IS = r"(?:[:=]|\b(?:is|are|est|sont|c['’]est|es|ist|é)\b)"
_OPEN = r"[\"'«“`(]*\s?"
# « password X », « password is X », « password: X », « password "X" »
_NEXT = re.compile(rf"(?i)\b{_WORD}(?P<many>s?)\b\s*(?P<is>{_IS})?\s*(?P<open>{_OPEN})(?P<x>[^\s\"»”`]+)")
# « password for both accounts: X », « password of the site is X »: further on in the same sentence, only what looks like one
_FAR = re.compile(rf"(?i)\b{_WORD}s?\b[^.,;:=!?\n]{{1,70}}?\s*{_IS}\s*{_OPEN}(?P<x>[^\s\"»”`]+)")
# « login gertrude / X », « user: gertrude, pass: X »
_PAIR = re.compile(r"(?i)\b(?:log\s?in|user(?:name)?|identifiants?|credentials?|account|compte|e-?mail)\s*:?\s+[^\s/]+(?:\s+/\s+|[\s,;/]+pass\s*[:=]\s*)(?P<x>\S+)")
_NOT_ONE = re.compile(r"(?i)(?:the|an?|my|your|in|on|at|to|for|from|and|or|not|it|is|le|la|les|un|une|mon|sur|dans|pour|et|ou|pas|very|too|here|there|below|above|same|also|"
                      r"wrong|right|correct|incorrect|invalid|valid|required|needed|expired|forgotten|lost|saved|stored|empty|missing|changed|reset|unknown|known|asked|optional|"
                      r"different|weak|strong|safe|secret|protected|hidden|requise?|n[ée]cessaire|expir[ée]e?|oubli[ée]e?|perdue?|enregistr[ée]e?|vide|faux|bon|mauvais|demand[ée]e?|chang[ée]e?)")
_STOPS = re.compile(r"\s*(?:$|[.,;!?)\"'»”`\n]|(?:and|then|et|puis|to|pour)\b)", re.I)   # what follows a plain word that is one


def _bare(w: str) -> str:
    return re.sub(r"(?:[.,;:)\]\"'»”`]+|(?<=\w)['’]s)$", "", w)


def _strong(w: str) -> bool:
    """Nobody writes this word for another reason: it can be taken out wherever it is. A year, a name, a common word cannot."""
    if "://" in w or HIDDEN[0] in w or len(w) < 4 or w.startswith("@") or re.fullmatch(r"[\w.+-]+@[\w.-]+|[A-Za-z][\w-]*(\.[A-Za-z][\w-]+)+(/\S*)?", w):
        return False   # an address, a mail, somebody's @
    return bool(re.search(r"[^\W\d]", w) and re.search(r"\d", w) or re.search(r"[#$%&*+=^~|@!?]", w[1:]) or re.fullmatch(r"\d{6,}", w))


def _spans(text: str) -> list[tuple[int, int]]:
    """Where the passwords are in these words. Better one missed than a request spoiled: it is what a repeat runs on."""
    out = set()
    for m in _NEXT.finditer(text):
        at, w = m.start("x"), _bare(m["x"])
        end = at + len(w)
        quoted = any(q in m["open"] for q in "\"'«“`")
        plain = len(w) >= 4 and "://" not in w and HIDDEN[0] not in w and not _NOT_ONE.fullmatch(w)
        if _strong(w) or plain and (quoted or (m["is"] or w.isdigit()) and _STOPS.match(text, end)):
            out.add((at, end))
            while m["many"] and (more := re.compile(r"(?:\s*,\s*|\s+(?:and|et|or|ou|then|puis)\s+|\s*/\s*|\s+)(\S+)").match(text, end)) and _strong(w := _bare(more[1])):
                at, end = more.start(1), more.start(1) + len(w)   # « passwords: X and Y »
                out.add((at, end))
    for rx in (_FAR, _PAIR):
        out |= {(m.start("x"), m.start("x") + len(w)) for m in rx.finditer(text) if _strong(w := _bare(m["x"]))}
    return sorted(out)


def find(text: str) -> list[str]:
    """The passwords a person wrote in these words, longest first."""
    return sorted({text[a:b] for a, b in _spans(text or "")}, key=lambda w: (-len(w), w))


def without(text: str, secrets: list[str]) -> str:
    for s in secrets:
        for form in {s, json.dumps(s)[1:-1], json.dumps(s, ensure_ascii=False)[1:-1]}:
            text = re.sub(rf"(?<!\w){re.escape(form)}(?!\w)", HIDDEN, text)
    return text


def hide(text: str, said: str = "") -> str:
    """The same words, a password dotted out: what a screen or a notification shows. `said`: the request it answers; a password
    written there is dotted here too."""
    for a, b in reversed(_spans(text or "")):
        text = text[:a] + HIDDEN + text[b:]
    return without(text, [s for s in find(said) if _strong(s)]) if text and said else text


def _hide_in(value, secrets: list[str]):
    """A stored JSON value, each of its texts taken alone."""
    if isinstance(value, str):
        return without(hide(value), secrets)
    if isinstance(value, list):
        return [_hide_in(x, secrets) for x in value]
    return {k: _hide_in(x, secrets) for k, x in value.items()} if isinstance(value, dict) else value


def _hide_json(raw: str, secrets: list[str]) -> str:
    try:
        old = json.loads(raw)
    except ValueError:
        return without(hide(raw), secrets)
    new = _hide_in(old, secrets)
    return raw if new == old else json.dumps(new, ensure_ascii=False)


def _words(con, tid: int) -> list[str]:
    """What the person wrote for this task: its request, what they added, the plain words it came from."""
    t = con.execute("select goal, followup from tasks where id=?", (tid,)).fetchone()
    return [t["goal"], t["followup"], *(r[0] for r in con.execute("select message from events where task_id=? and kind='consigne'", (tid,)))]


def _asks_of(con, kind: str, tid: int) -> list:
    """The plain-word requests that made it, with the ones they corrected."""
    out, more = [], [r["id"] for r in con.execute("select id, created from asks where created like ?", (f'%"id": {tid}%',))
                     if any(c.get("kind") == kind and c.get("id") == tid for c in json.loads(r["created"] or "[]"))]
    while more:
        r = con.execute("select id, text, plan, parent, created from asks where id=?", (more.pop(),)).fetchone()
        if r and r["id"] not in [x["id"] for x in out]:
            out.append(r)
            more += [r["parent"]] if r["parent"] else []
    return out


def forget(con, tid: int, files=()) -> int:
    """Take the passwords of an ended task out of what is kept here. Returns how many there were."""
    t = con.execute("select * from tasks where id=?", (tid,)).fetchone()
    asks = _asks_of(con, "task", tid) + (_asks_of(con, "schedule", t["schedule"]) if t["schedule"] else [])
    found = {s for text in [*_words(con, tid), *(a["text"] for a in asks)] for s in find(text)}
    if not found:
        return 0
    every = sorted(found, key=len, reverse=True)
    secrets = [x for x in every if _strong(x)]   # a common word goes only where it is said to be the password (and from the run's log)
    for col in ("goal", "detail", "result", "output", "followup"):
        con.execute(f"update tasks set {col}=? where id=?", (_hide_json(t[col], secrets) if col == "output" else without(hide(t[col] or ""), secrets), tid))
    for e in con.execute("select id, message from events where task_id=?", (tid,)).fetchall():
        if (clean := _hide_json(e["message"], secrets) if e["message"][:1] in "{[" else without(hide(e["message"]), secrets)) != e["message"]:
            con.execute("update events set message=? where id=?", (clean, e["id"]))
    for a in asks:
        con.execute("update asks set text=?, plan=? where id=?", (without(hide(a["text"]), secrets), _hide_json(a["plan"], secrets) if a["plan"] else a["plan"], a["id"]))
    if t["status"] == "termine":   # it went well once: its browser is signed in for the next times
        repeats = {t["schedule"], *(c.get("id") for a in asks for c in json.loads(a["created"] or "[]") if c.get("kind") == "schedule")}
        for s in con.execute("select id, goal, identity from schedules").fetchall():
            if s["id"] in repeats and s["identity"] == t["identity"]:
                con.execute("update schedules set goal=? where id=?", (without(hide(s["goal"]), secrets), s["id"]))
    con.commit()
    for f in files:
        try:
            old = f.read_text(errors="surrogateescape")
            if (new := without(old, every)) != old:
                f.write_text(new, errors="surrogateescape")
        except OSError:
            pass   # no such file, or gone meanwhile
    return len(every)


def tick(con) -> list[int]:
    """The tasks that ended since the last pass, once their run is over (it still writes its last words after the end)."""
    from . import db
    from .launcher import LOGS
    from .runtime import DATA
    mark = (db.get_meta(con).get("passwords") or {}).get("value")
    if not mark:   # an instance from before: its past tasks stay as they are
        db.set_meta(con, "passwords", {"upto": time.time(), "later": []})
        return []
    ended = f"status in ({','.join('?' * len(db.DONE))})"
    rows = con.execute(f"select id, status, updated_at, launch, followup, wish from tasks where {ended} and (updated_at > ? "
                       f"or id in ({','.join(str(int(i)) for i in mark['later'])}))", (*db.DONE, mark["upto"])).fetchall()
    done, later = [], []
    for r in rows:
        if r["launch"] in ("demandee", "en_cours") or r["followup"] or r["wish"]:
            later.append(r["id"])   # not over yet
        elif r["status"] != "termine" and time.time() - r["updated_at"] < RETRY_S and any(find(w) for w in _words(con, r["id"])):
            later.append(r["id"])   # it did not work: « Try again » may still need it
        elif forget(con, r["id"], (LOGS / f"{r['id']}.log", DATA / "live" / f"{r['id']}.jsonl")):
            done.append(r["id"])
    now = {"upto": max([mark["upto"], *(r["updated_at"] for r in rows)]), "later": sorted(later)}
    if now != mark:
        db.set_meta(con, "passwords", now)
    return done
