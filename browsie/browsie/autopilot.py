"""`admin run N`: the autopilot. A fast model (brain.py) chooses each step of a task; THIS code decides what is allowed
and runs it through the same guarded executors as `admin read` / `admin jev`. Claude launches it, then verifies.

Nothing here trusts the model. Every answer goes through `validate`:
- only the task's sites (persisted on the task), http(s) only, never a paused site;
- several pages at once only from links actually seen on pages (a bulk read of invented URLs is refused);
- a jev goal that publishes, posts, sends, buys, pays, orders or deletes becomes `a_valider` (the human clicks); in a
  read-only run, a goal that fills, types, logs in or contacts is refused; every goal gets a code-owned suffix that
  forbids such buttons, the step stops before one (final_words.step_word), and a step whose actions show one anyway stops
  the run. On a task that finishes without asking and with `--mode act`, none of that applies: the run makes the click;
- a result must cite pages that were read (evidence), and it is only PROPOSED (`a_verifier`): never `termine`;
- budgets (decisions, pages, jev steps, wall time, dollars), loop detection, task status re-read every turn.
After each step the landing page is checked again: a click or a redirect that left the allowed sites stops the run,
and links to other sites are never shown to the model. Pacing between page loads is enforced below, per page and per
site, in bin/browser-attach.
"""
import json
import re
import time
from dataclasses import dataclass, field
from urllib.parse import parse_qsl, urlencode, urlparse

from .brain import BrainError

ACTIONS = ("read", "jev", "a_valider", "done", "ask")
OUTCOME_CODES = {"proposed": 0, "error": 1, "escalate": 2, "human": 3, "offline": 75}   # 75: net.EXIT_OFFLINE

_VERBS = (r"publish\w*|publi(?:e|er|ez|ons)|post|posts|posting|poste|poster|postez|tweet\w*|send\w*|envoy(?:er|ez)|envoie"
          r"|submit\w*|soumet\w*|soumettre|buy\w*|ach[eè]t\w*|purchase\w*|pay|pays|paying|pa(?:ye|yer|yez|ie|ier)"
          r"|checkout|order|ordering|command(?:e|er|ez)|delete\w*|supprim\w*|confirm\w*|sign ?up|register\w*|inscri\w*"
          r"|subscribe\w*|unsubscribe\w*|abonn\w*|d[ée]sabonn\w*|d[ée]sinscri\w*|reply|replies|r[ée]pond\w*|comment(?:e|er|ez)?")
_CLICK = r"click\w*|press\w*|tap|taps|hit|select|choose|cliqu\w*|appui\w*|tape[rz]?|s[ée]lectionn\w*|valid\w*"
IRREVERSIBLE_GOAL = re.compile(
    rf"(?:\b(?:{_CLICK})\b[^.\n]{{0,50}}?\b(?:{_VERBS})\b)|(?:^\W*(?:s['’]\s?|se\s+)?(?:{_VERBS})\b)"
    rf"|(?:[\"'«“‘]\s*(?:{_VERBS})\b[^\"'»”’]{{0,25}}[\"'»”’])",
    re.I)
IRREVERSIBLE_BUTTON = re.compile(rf"^\W*(?:{_VERBS})\b", re.I)   # an executed action label, e.g. "Poster", "Payer 1 €"
CONSENT = re.compile(r"cookie|consent|banni[eè]re|banner|choix|choices|pr[ée]f[ée]rences|preferences|privacy|confidentialit", re.I)
# read-only runs: anything that writes, signs in, contacts, or changes the account's state (cart, likes, saved items)
FORM_GOAL = re.compile(r"\b(?:fill\w*|type|typing|enter|write|writing|log ?in|sign ?in|connect\w*|upload\w*|remplir|rempli\w*"
                       r"|saisi\w*|tape[rz]?|[ée]cri(?:re|s|vez)|connecte\w*|connexion|identifi\w*|t[ée]l[ée]charg\w*"
                       r"|contact\w*|message\w*|cart|basket|panier|wishlist|favou?rites?|favori\w*|bookmark\w*|like|likes"
                       r"|j['’]aime|save|saving|sauvegard\w*|enregistr\w*|follow (?:this|the) (?:user|account|seller|page)"
                       r"|s['’]abonner|add to|ajoute[rz]? (?:au|aux|à|dans))\b", re.I)
GOAL_SUFFIX = (" Never click a button that publishes, posts, sends, submits, buys, pays, orders, deletes or confirms "
               "anything: stop before it and say it is ready.")


class Refused(Exception):
    """The model's answer breaks a rule; the message goes back to it so it can choose again."""


@dataclass
class Limits:
    decisions: int = 25
    pages: int = 60
    steps: int = 10
    seconds: float = 1200
    dollars: float = 0.10
    per_read: int = 20
    refusals: int = 2        # refused answers per turn before handing back to Claude


@dataclass
class State:
    goal: str
    sites: list[str]
    mode: str = "read"
    hint: str | None = None
    bypass: callable = bool  # the task finishes without asking (runtime.finishes, asked at each step); a read-only run stays read-only
    limits: Limits = field(default_factory=Limits)
    notes: str = ""
    history: list = field(default_factory=list)
    seen_links: set = field(default_factory=set)
    read_urls: set = field(default_factory=set)
    observation: dict | None = None
    memory: list = field(default_factory=list)     # every page seen in this run: {url, title, text}, oldest first
    pages: int = 0
    steps: int = 0
    decisions: int = 0
    executed: dict = field(default_factory=dict)   # action key -> jev steps count when it ran (repeat = refused)
    resumed: bool = False
    paused: callable = None                        # url -> minutes left of a site's cooldown (0 if none)
    summary: dict | None = None                    # the run's last summary, kept even when a signal cuts it short

    @property
    def free(self) -> bool:
        """The run may publish, send, buy or delete by itself."""
        return self.mode == "act" and bool(self.bypass())


# ---- sites and URLs ------------------------------------------------------------------------------------------------

from .service import is_public_suffix, site_of   # noqa: E402  (one rule for sites everywhere)

SITE_RX = re.compile(r"^[a-z0-9-]+(\.[a-z0-9-]+)+$")


def normalize_sites(items) -> list[str]:
    """`leboncoin.fr`, `https://www.leboncoin.fr/x`, `www.x.com` -> registrable site names, deduplicated."""
    out = []
    for raw in items or []:
        for part in re.split(r"[,\s]+", str(raw).strip().lower()):
            if not part:
                continue
            site = site_of(part if "://" in part else "https://" + part)
            if not SITE_RX.match(site):
                raise ValueError(f"not a site: {part!r} (e.g. leboncoin.fr)")
            if is_public_suffix(site):
                raise ValueError(f"{part!r} is a public suffix, not a site: give the site itself (e.g. amazon.{site})")
            if site not in out:
                out.append(site)
    return out


DOMAIN_IN_TEXT = re.compile(r"\b((?:[a-z0-9-]+\.)+(?:fr|com|net|org|io|co|eu|de|be|ch|es|it|nl|uk|ca|app|dev|ai|me|tv))\b", re.I)


def sites_in_goal(goal: str) -> list[str]:
    """Domains written literally in the goal ("sur leboncoin.fr"). Brand names are not guessed: give --sites."""
    try:
        return normalize_sites(DOMAIN_IN_TEXT.findall(goal or ""))
    except ValueError:
        return []


def allowed(url: str, sites: list[str]) -> bool:
    p = urlparse(url or "")
    host = (p.hostname or "").lower()
    return p.scheme in ("http", "https") and any(host == s or host.endswith("." + s) for s in sites)


def canon(url: str) -> str:
    """For comparing URLs: no fragment, no trailing slash, lowercase host."""
    p = urlparse((url or "").strip())
    return f"{p.scheme}://{(p.netloc or '').lower()}{p.path.rstrip('/') or ''}" + (f"?{p.query}" if p.query else "")


TRACK_PARAM = re.compile(r"^(utm_[a-z0-9_]*|mc_(cid|eid)|gclid|fbclid|msclkid|dib(_tag)?|qid|ref_?|sr|crid|sprefix|pd_rd_[a-z]*|pf_rd_[a-z]*|_encoding|psc)$", re.I)
# only tracking parts: a search or filter parameter (term, q, page, tag…) changes the page and is kept


def url_core(url: str) -> str:
    """canon() without the tracking parts: Amazon's /ref=sr_1_42 tail, utm_*, qid, dib… A page seen with such a tail
    and the same page shortened by the model have the same core; a page that was never seen has a different one."""
    p = urlparse((url or "").strip())
    path = "/".join(seg for seg in p.path.split("/") if not ("=" in seg and TRACK_PARAM.match(seg.split("=")[0])))
    query = [(k, v) for k, v in parse_qsl(p.query) if not TRACK_PARAM.match(k)]
    if re.search(r"/(dp|gp/product)/[A-Z0-9]{10}", path):   # an Amazon product page: its ID is the page, the query only tracks
        query = []
    return f"{p.scheme}://{(p.netloc or '').lower()}{path.rstrip('/') or ''}" + (f"?{urlencode(query)}" if query else "")


def links_pattern(rx) -> str | None:
    """The model's `links` value: None = the main region's links; a full-URL regex is cut to its path part."""
    if rx is None or rx is False:
        return None
    rx = str(rx).strip()
    if rx in ("", ".*", ".+", "*", "all", "true"):
        return ""
    rx = re.sub(r"^\^?https?:?(?:\\?/){2}[^/]*", "", rx)   # "https://www\.site\.fr/ad/.*" -> "/ad/.*"
    try:
        re.compile(rx)
    except re.error as exc:
        raise Refused(f"links: invalid regex ({exc}); give a URL path pattern such as \"/ad/\"")
    return rx


# ---- the model's answer, checked --------------------------------------------------------------------------------

def numbers(raw) -> list[float]:
    """The model's `values` as numbers: 3250, "3 250 €", "1,5" -> 3250.0, 3250.0, 1.5. Anything else is dropped."""
    out = []
    for v in raw if isinstance(raw, list) else []:
        if isinstance(v, bool):
            continue
        if isinstance(v, (int, float)):
            out.append(float(v))
            continue
        t = re.sub(r"[^\d,.\-]", "", str(v).replace("\u202f", "").replace("\xa0", "").replace(" ", ""))
        t = t.replace(",", ".") if t.count(",") == 1 and "." not in t else t.replace(",", "")
        try:
            out.append(float(t))
        except ValueError:
            continue
    return out[:500]


def _fmt(x: float) -> str:
    return f"{x:.2f}".rstrip("0").rstrip(".") if x != int(x) else str(int(x))


def stats_line(values: list[float]) -> str:
    import statistics
    return (f"Exact calculation on {len(values)} value{'s' if len(values) > 1 else ''} (by the code): n = {len(values)}, "
            f"median = {_fmt(statistics.median(values))}, mean = {_fmt(statistics.mean(values))}, "
            f"min = {_fmt(min(values))}, max = {_fmt(max(values))}.")

def _text(v, cap: int) -> str:
    if v is None:
        return ""
    if not isinstance(v, str):
        v = json.dumps(v, ensure_ascii=False)
    return v.strip()[:cap]


def action_key(d: dict) -> tuple:
    if d["action"] == "read":
        return ("read", tuple(sorted(canon(u) for u in d["urls"])), d.get("links"))
    if d["action"] == "jev":
        return ("jev", canon(d["url"]), d["goal"].lower())
    return (d["action"],)


def validate(raw: dict, st: State) -> dict:
    """The model's answer as an allowed, normalized decision, or Refused (with the reason the model will read).
    A jev goal that would do something irreversible is turned into `a_valider` instead of being refused."""
    action = _text(raw.get("action"), 20).lower().replace(" ", "_")
    action = {"fail": "ask", "validate": "a_valider", "avalider": "a_valider", "finish": "done"}.get(action, action)
    if action not in ACTIONS:
        raise Refused(f"action must be one of {', '.join(ACTIONS)}")
    d = {"action": action, "why": _text(raw.get("why"), 200), "notes": _text(raw.get("notes"), 4000)}
    paused = st.paused or (lambda url: 0)
    if action == "read":
        urls = raw.get("urls")
        if urls is None and raw.get("url"):
            urls = [raw["url"]]
        if isinstance(urls, str):
            urls = [urls]
        if not isinstance(urls, list) or not urls or not all(isinstance(u, str) and u.strip() for u in urls):
            raise Refused("read needs \"urls\": a non-empty list of URLs")
        urls = list(dict.fromkeys(u.strip() for u in urls))
        if len(urls) > st.limits.per_read:
            raise Refused(f"at most {st.limits.per_read} URLs per read")
        for u in urls:
            if not allowed(u, st.sites):
                raise Refused(f"{u} is not on an allowed site ({', '.join(st.sites)})")
            if paused(u):
                raise Refused(f"{site_of(u)} refused us and is paused for {paused(u):.0f} more min: do not use it")
        left = st.limits.pages - st.pages
        if left <= 0:
            raise Refused("the page budget is spent: give the result (done) or ask")
        if len(urls) > left:
            raise Refused(f"only {left} pages left in the budget: read the {left} most useful ones")
        known = {url_core(u) for u in st.seen_links | st.read_urls}
        unseen = [u for u in urls if url_core(u) not in known]
        if len(urls) > 3 and unseen:
            raise Refused(f"several pages at once only from links seen on pages; not seen: {unseen[0]} "
                          "(read a search or list page first, one URL)")
        d.update(urls=urls, links=links_pattern(raw.get("links")))
        try:
            d["scroll"] = max(0, min(3, int(raw.get("scroll") or 0)))
        except (TypeError, ValueError):
            d["scroll"] = 0
    elif action == "jev":
        url, goal = raw.get("url"), _text(raw.get("goal"), 2000)
        if isinstance(raw.get("urls"), list) and raw["urls"] and not url:
            url = raw["urls"][0]
        if not isinstance(url, str) or not url.strip():
            raise Refused("jev needs \"url\": the page to start from")
        url = url.strip()
        if not allowed(url, st.sites):
            raise Refused(f"{url} is not on an allowed site ({', '.join(st.sites)})")
        if paused(url):
            raise Refused(f"{site_of(url)} refused us and is paused for {paused(url):.0f} more min: do not use it")
        if not goal:
            raise Refused("jev needs \"goal\": one narrow goal with its stop condition")
        if len(goal) > 500:
            raise Refused("the jev goal is too long: one narrow goal, under 500 characters")
        if not st.free and IRREVERSIBLE_GOAL.search(goal) and not CONSENT.search(goal):   # a cookie banner's "Confirmer mes choix" is browsing
            return {"action": "a_valider", "why": d["why"], "notes": d["notes"], "url": url,
                    "detail": f"ready, the final click is yours: {goal}", "converted": True}
        if st.mode == "read" and FORM_GOAL.search(goal):
            raise Refused("read-only task: no filling, typing, logging in or contacting; jev only to navigate "
                          "(filters, menus, see more). If the task needs more: ask")
        if st.steps >= st.limits.steps:
            raise Refused("the jev step budget is spent: read pages, give the result (done) or ask")
        d.update(url=url, goal=goal)
    elif action == "a_valider":
        d["detail"] = _text(raw.get("detail") or raw.get("goal") or raw.get("result"), 500) or "ready to review"
        if isinstance(raw.get("url"), str) and allowed(raw["url"], st.sites):
            d["url"] = raw["url"]
    elif action == "done":
        result = _text(raw.get("result"), 4000)
        if not result:
            raise Refused("done needs \"result\": the answer to the task")
        if not st.read_urls and not st.pages and not st.history:
            raise Refused("nothing has been read yet: read the pages before giving a result")
        ev = raw.get("evidence") or []
        ev = [ev] if isinstance(ev, str) else [e for e in ev if isinstance(e, str)] if isinstance(ev, list) else []
        ev = list(dict.fromkeys(e.strip() for e in ev if e.strip()))
        if not ev and st.read_urls:
            raise Refused("cite in \"evidence\" the URLs of the pages you read that support the result")
        # sound evidence: at least one cited page was read, and every other one is a page read or a link seen on one
        # (the answer's own link, e.g. the cheapest book's page). An invented URL fails it.
        read, known = {canon(u) for u in st.read_urls}, {canon(u) for u in st.read_urls | st.seen_links}
        d.update(result=result, evidence=ev[:20],
                 evidence_ok=any(canon(e) in read for e in ev) and all(canon(e) in known for e in ev))
        values = numbers(raw.get("values"))
        if values:   # statistics are computed here, exactly: models extract values well and add them up badly
            d["values"] = values
            d["result"] = (result + "\n" + stats_line(values))[:4500]
    else:   # ask
        d["question"] = _text(raw.get("question") or raw.get("result") or raw.get("why"), 1000) or "(no question given)"
    if action in ("read", "jev"):
        key = action_key(d)
        if key in st.executed and st.executed[key] == st.steps:
            raise Refused("already done, and nothing changed since: its result is in the history; do something else, "
                          "give the result (done) or ask")
    return d


# ---- what the model sees -----------------------------------------------------------------------------------------

def _links(links, sites, cap):
    out = []
    for x in links or []:
        u = x.get("u") if isinstance(x, dict) else None
        if u and allowed(u, sites):   # links to other sites are never offered
            out.append({"u": u, "t": (x.get("t") or "")[:160]})
        if len(out) >= cap:
            break
    return out


def observe_read(pages: list[dict], skipped: list[str], sites: list[str]) -> dict:
    budget = 24000
    per = max(800, min(6000, budget // max(1, len(pages))))
    obs = []
    for p in pages:
        if p.get("error") or p.get("empty"):   # a blank page (#117) is not a page read: no text to reason on
            obs.append({"url": p.get("url"), "error": (p.get("error") or "the page came back blank (no text)")[:200]})
            continue
        obs.append({"url": p.get("final_url") or p.get("url"), "title": (p.get("title") or "")[:200],
                    "text": (p.get("text") or "")[:per], "links": _links(p.get("links"), sites, 80)})
    return {"kind": "read", "pages": obs, **({"skipped_paused_sites": skipped} if skipped else {})}


def observe_step(out: dict, sites: list[str]) -> dict:
    return {"kind": "jev", "status": out.get("status"), "url": out.get("url"), "actions": (out.get("actions") or [])[:20],
            "text": (out.get("text") or "")[:6000], "links": _links(out.get("links"), sites, 80),
            **({"error": str(out["error"])[:300]} if out.get("error") else {})}


def remember(st: State, url: str, title: str, text: str) -> None:
    st.memory = [m for m in st.memory if canon(m["url"]) != canon(url)] + [{"url": url, "title": title[:200], "text": text}]


def resume_pages(st: State, records: list[dict]) -> None:
    """A new run of the task gets back the pages earlier runs read (pages.py): their text in its memory and their links
    as seen. Without it a resumed run had only URLs: it could neither give the result (task 36 asked what it had read)
    nor read several listings at once from a list it had read."""
    for r in records:
        url = r.get("final_url") or r.get("url")
        if not url or not allowed(url, st.sites):
            continue
        text = r.get("text") or ""
        had = next((m["text"] for m in st.memory if canon(m["url"]) == canon(url)), "")
        if not (len(had) > len(text) and had.startswith(text)):   # a later, shorter read (--text-chars 40) of the same
            remember(st, url, r.get("title") or "", text)          # page never hides the fuller one
        st.seen_links |= {u for u in r.get("links") or [] if isinstance(u, str) and allowed(u, st.sites)}


def earlier_pages(st: State, budget: int = 16000, per_page: int = 2000) -> list[dict]:
    """The pages seen before the current observation, newest first, within a text budget: the model only gets the last
    observation in full, and without this it forgets a list it read two steps ago (the exam caught it)."""
    current = {canon(p.get("url") or "") for p in (st.observation or {}).get("pages") or []}
    current.add(canon((st.observation or {}).get("url") or ""))
    out, left = [], budget
    for m in reversed(st.memory):
        if canon(m["url"]) in current:
            continue
        text = m["text"][:min(per_page, max(0, left))]
        left -= len(text)
        out.append({"url": m["url"], "title": m["title"], **({"text": text} if text else {})})
    return out


def context(st: State, elapsed: float, cost: float) -> dict:
    lim = st.limits
    ctx = {"task": st.goal, "mode": st.mode, "sites": st.sites,
           "budget_left": {"decisions": lim.decisions - st.decisions, "pages": lim.pages - st.pages,
                           "jev_steps": lim.steps - st.steps, "minutes": round(max(0, lim.seconds - elapsed) / 60, 1)},
           "notes": st.notes, "history": st.history[-15:], "observation": st.observation}
    earlier = earlier_pages(st)
    if earlier:
        ctx["earlier_pages"] = earlier
    # what the model writes (result, detail, question, why) is read by the user: in the language they asked in
    ctx["language"] = ("write result, detail, question and why in the language of the task, whatever the language of the pages "
                       "(keep titles, names and quotes as the pages show them), unless the task itself asks for a text in another language")
    if st.mode == "read":
        ctx["mode_rules"] = "read-only: no filling, typing, logging in, contacting or posting; jev only to navigate"
    if st.free:
        ctx["approvals"] = ("off: the user lets you publish, post, send, submit, buy, pay, order or delete without asking. This "
                            "replaces the rule about irreversible actions: when the task asks for one, do it with a jev step "
                            "instead of a_valider, and only what the task asks")
    if st.hint:
        ctx["hint_from_supervisor"] = st.hint
    if st.resumed:
        ctx["resumed"] = "a previous run of this task stopped; history and notes come from it (the human may have acted since)"
    return ctx


def summarize(d: dict) -> dict:
    if d["action"] == "read":
        return {"action": "read", "urls": d["urls"][:3] + ([f"+{len(d['urls']) - 3}"] if len(d["urls"]) > 3 else [])}
    if d["action"] == "jev":
        return {"action": "jev", "url": d["url"], "goal": d["goal"][:160]}
    return {"action": d["action"]}


def resume_state(events: list[tuple[str, str]]) -> dict:
    """What a new run of the task inherits from earlier ones (rows of (kind, message) from the events table): the
    compact history and the last notes of its `decision` events, and the pages read (`read`, `jev` events)."""
    history, notes, read = [], "", set()
    for kind, message in events:
        try:
            m = json.loads(message)
        except (ValueError, TypeError):
            continue
        if not isinstance(m, dict):
            continue
        if kind == "decision" and m.get("action"):
            history.append({k: m[k] for k in ("n", "action", "target", "outcome", "why") if k in m})
            if m.get("notes"):
                notes = m["notes"]
        elif kind == "read":
            read |= {p["url"] for p in m.get("pages") or [] if p.get("url") and not p.get("error") and not p.get("empty")}
        elif kind == "jev" and m.get("url") and m.get("status") != "error":
            read.add(m["url"])
    return {"history": history[-15:], "notes": notes, "read_urls": read}


# ---- the loop ------------------------------------------------------------------------------------------------------

@dataclass
class Hooks:
    """How the loop touches the world (cli.py wires the real ones; tests pass fakes)."""
    decide: callable            # (context, refusal) -> (raw answer, meta) ; raises BrainError
    read: callable              # (urls, links, scroll) -> (pages, end)
    step: callable              # (url, goal) -> out
    status: callable            # () -> the task's current status
    a_valider: callable         # (detail) -> None   (status + notification)
    propose: callable           # (result, evidence) -> None   (result + status a_verifier)
    event: callable             # (kind, dict) -> None
    emit: callable              # (dict) -> None   (one JSON line for the caller)
    cost: callable = lambda: 0.0
    clock: callable = time.monotonic


def run(st: State, h: Hooks) -> dict:
    started = h.clock()
    outcome, reason, result, n = "error", "", None, 0
    h.event("run", {"phase": "start", "mode": st.mode, "sites": st.sites, "hint": st.hint, "resumed": st.resumed})
    try:
        while True:
            status = h.status()
            if status != "en_cours":
                outcome = "human" if status in ("login", "captcha", "2fa", "a_valider", "bloque") else "escalate"
                reason = f"the task is now {status}"
                break
            elapsed = h.clock() - started
            if st.decisions >= st.limits.decisions:
                outcome, reason = "escalate", f"decision budget spent ({st.limits.decisions})"
                break
            if elapsed >= st.limits.seconds:
                outcome, reason = "escalate", f"time budget spent ({st.limits.seconds / 60:.0f} min)"
                break
            if h.cost() >= st.limits.dollars:
                outcome, reason = "escalate", f"cost budget spent (${st.limits.dollars})"
                break
            n = st.decisions + 1
            refusals, refusal, d, meta, cuts = [], None, None, {}, 0
            while True:
                try:
                    raw, meta = h.decide(context(st, h.clock() - started, h.cost()), refusal)
                except BrainError as exc:
                    from . import net
                    if not net.online(0):   # the model is unreachable because the machine is: wait, then ask again
                        cuts += 1
                        if cuts <= 3 and h.clock() - started < st.limits.seconds and net.wait_online() is not None:
                            continue
                        outcome, reason = "offline", net.offline_message(None, "autopilot decision not taken")
                        break
                    outcome, reason = "escalate", f"brain unavailable: {exc}"
                    break
                try:
                    d = validate(raw, st)
                    break
                except Refused as exc:
                    refusals.append(str(exc))
                    refusal = str(exc)
                    if len(refusals) > st.limits.refusals:
                        outcome, reason = "escalate", f"the model keeps proposing refused actions: {exc}"
                        break
            if outcome != "offline":   # a decision never asked is not one
                st.decisions = n
            if d is None:
                h.event("decision", {"n": n, "action": None, "refused": refusals, "model": meta.get("model"),
                                     "ms": meta.get("ms"), "outcome": reason})
                break
            if d.get("notes"):
                st.notes = d["notes"]
            entry = {"n": n, **summarize(d), "why": d["why"]}
            line = {"n": n, "action": d["action"], "why": d["why"], "model": meta.get("model"), "decide_ms": meta.get("ms")}
            t0 = h.clock()
            stop = False
            if d["action"] == "read":
                st.executed[action_key(d)] = st.steps
                pages, end = h.read(d["urls"], d["links"], d["scroll"])
                st.pages += len(pages)
                needs = end.get("needs") or next((p.get("needs") for p in pages if p.get("needs")), None)
                offsite = [p.get("final_url") for p in pages if p.get("final_url") and not allowed(p["final_url"], st.sites)]
                for p in pages:
                    if not p.get("error") and not p.get("empty") and (not p.get("final_url") or allowed(p["final_url"], st.sites)):
                        st.read_urls |= {u for u in (p.get("url"), p.get("final_url")) if u}
                        remember(st, p.get("final_url") or p.get("url"), p.get("title") or "", p.get("text") or "")
                    st.seen_links |= {x["u"] for x in _links(p.get("links"), st.sites, 10_000)}
                st.observation = observe_read([p for p in pages if p.get("final_url") not in offsite], [], st.sites)
                if end.get("error") and not pages:
                    st.observation = {"kind": "read", "error": str(end["error"])[:300]}
                blank = sum(1 for p in pages if p.get("empty"))
                entry["outcome"] = (f"{len(pages) - blank} page(s) read" + (f", {blank} blank" if blank else "") + (f", needs {needs}" if needs else "")
                                    + (f", error: {str(end.get('error'))[:80]}" if end.get("error") else ""))
                if end.get("offline"):   # the connection stayed down (net.py): nothing to decide on
                    outcome, reason, stop = "offline", end["error"], True
                elif needs:
                    outcome, reason, stop = "human", f"{needs} at {(pages[-1].get('final_url') or pages[-1].get('url')) if pages else '?'}", True
                elif offsite:
                    outcome, reason, stop = "escalate", f"a page landed off the allowed sites: {offsite[0]}", True
            elif d["action"] == "jev":
                st.executed[action_key(d)] = st.steps + 1
                st.steps += 1
                out = h.step(d["url"], d["goal"] + ("" if st.free else GOAL_SUFFIX))
                final = out.get("url")
                clicked = [a for a in out.get("actions") or []
                           if isinstance(a, str) and IRREVERSIBLE_BUTTON.search(a) and not CONSENT.search(a)]
                if final and allowed(final, st.sites) and out.get("status") != "error":
                    st.read_urls.add(final)
                    remember(st, final, "", out.get("text") or "")
                st.seen_links |= {x["u"] for x in _links(out.get("links"), st.sites, 10_000)}
                st.observation = observe_step(out, st.sites) if not final or allowed(final, st.sites) else \
                    {"kind": "jev", "status": out.get("status"), "url": "(off the allowed sites)"}
                entry["outcome"] = f"jev {out.get('status')} at {final}" + (f", needs {out['needs']}" if out.get("needs") else "")
                if out.get("offline"):
                    outcome, reason, stop = "offline", out["error"], True
                elif out.get("needs"):
                    outcome, reason, stop = "human", f"{out['needs']} at {final}", True
                elif out.get("final_click") and not st.free:
                    outcome, reason, stop = "escalate", (f"the step stopped before {out['final_click']!r}, the user's final click: prepare "
                                                         "it with `admin jev --keep`, then a_valider"), True
                elif clicked and not st.free:
                    outcome, reason, stop = "escalate", f"the agent clicked {clicked[0]!r}: check what it did", True
                elif final and not allowed(final, st.sites):
                    outcome, reason, stop = "escalate", f"the step landed off the allowed sites: {final}", True
            elif d["action"] == "a_valider":
                if h.a_valider(d["detail"]) is False:   # no prepared page open: nothing for the human to click
                    entry["outcome"] = "a_valider refused: no prepared page open"
                    outcome, reason, stop = "escalate", ("a_valider with no prepared page: prepare it (admin jev --keep, "
                                                         "admin type, admin upload) before a_valider"), True
                else:
                    entry["outcome"] = "stopped for the human's final click"
                    outcome, reason, stop = "human", d["detail"], True
            elif d["action"] == "done":
                h.propose(d["result"], d["evidence"])
                result = {"result": d["result"], "evidence": d["evidence"], "evidence_ok": d["evidence_ok"]}
                entry["outcome"] = "result proposed" + ("" if d["evidence_ok"] else " (evidence NOT among the pages read)")
                outcome, reason, stop = "proposed", "result proposed: verify it, then termine", True
            else:
                entry["outcome"] = "handed back to Claude"
                outcome, reason, stop = "escalate", f"the model asks: {d['question']}", True
            st.history.append(entry)
            line.update(outcome=entry["outcome"], ms=round((h.clock() - t0) * 1000))
            h.emit(line)
            h.event("decision", {**entry, "target": {k: v for k, v in summarize(d).items() if k != "action"},
                                 "model": meta.get("model"), "ms": meta.get("ms"), "cost": meta.get("cost"),
                                 "fallback": meta.get("fallback"), "refused": refusals, "notes": st.notes[:4000],
                                 **({"converted": True} if d.get("converted") else {})})
            if stop:
                break
    except BaseException as exc:   # SIGTERM / Ctrl-C (SystemExit, KeyboardInterrupt) or a bug: the run-end event still lands
        outcome, reason = "error", f"interrupted ({type(exc).__name__})" if isinstance(exc, (SystemExit, KeyboardInterrupt)) else f"{type(exc).__name__}: {exc}"
        raise
    finally:
        summary = {"run": outcome, "reason": reason, "decisions": st.decisions, "pages": st.pages, "steps": st.steps,
                   "cost_usd": round(h.cost(), 5), "ms": round((h.clock() - started) * 1000)}
        if result:
            summary.update(result)
        st.summary = summary
        h.event("run", {"phase": "end", **{k: v for k, v in summary.items() if k != "result"}})
    return summary
