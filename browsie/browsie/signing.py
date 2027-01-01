"""« Approve »: the human's final click, given from a list or a phone without opening the page.

When a task stops on `a_valider` with a named button, the host reads its kept page and stores what the human is about to
approve (`tasks.seal`: the button's own words, every text, list and box, the attached pictures, a picture of the page) with a
fingerprint of it. The back-office and Telegram show that and record a tap (`tasks.signing='sign'` and a row in
`signatures`): they press nothing. The host then reads the page again and presses the button once, only if the fingerprint
is the one that was shown. Anything else, a changed text, two buttons of that name, a closed page: nothing is pressed.

No `admin` command does this, on purpose: a signature comes from the signed-in app or the user's own Telegram chat, never
from the agent that prepared the page.

`tasks.signing`: '' | sign | retype (the human corrected the text) | pressing | unsure (pressed, and the page does not say
whether it went through: never pressed again by Browsie). A column of its own, not a `wish`: an older host reads any wish it
does not know as a deletion.

`python -m browsie.signing N` handles one task, in its own process: its pace and its live feed are read from the environment."""
import base64
import hashlib
import json
import re
import subprocess
import sys
import time
from urllib.parse import urlparse

from . import db
from .service import Refused, source_label
from .who import WHO_JS

PENDING = ("sign", "retype")
STALE_S = 240          # a `pressing` older than this has lost its process (the machine restarted under it)
LOCK_WAIT_S = 20
TURN_S = 60            # a tap waits this long for the run that prepared the page to end its turn
SHOT_S = 4
AFTER_S = 12           # how long the page gets to show that the click went through
TEXT_MAX = 6000        # of one field, in the preview
FIELDS_MAX, BOXES_MAX, AROUND_MAX = 30, 30, 3000
PROSE_MAX = 110        # a longer line is a description: folded on the card, unless it tells one of these
STAY_S = 5             # and stays so this long at the end of it; 1.2 s is enough when the page says it went through
EDIT_MAX = 20000

# a tap on these also asks « are you sure », and they never go in « Approve all »
_TELLS = re.compile(r"\d|@|\b(?:renew|subscri|recurring|automatic|every (?:day|week|month|year)|monthly|yearly|charge|bill|pay|refund|(?:to|cc|bcc|for|à|pour)\s*:|"
                    r"renouvel|abonne|mensuel|annuel|chaque (?:mois|année)|factur|prélev|rembours|destinataire)", re.I)
CAREFUL = re.compile(r"\b(buy|pay|payer|paiement|payment|purchase|order|checkout|book|reserve|donate|transfer|withdraw|acheter|commander|"
                     r"commande|réserver|virer|virement|subscribe|s'abonner|delete|supprimer|confirm|confirmer|valider|remove|retirer|cancel|résilier|close account|"
                     r"finish|terminer|unsubscribe)\b", re.I)
_AMOUNT = re.compile(r"\b(amount|montant|price|prix|total|iban|card number|carte|beneficiary|bénéficiaire|payee)\b", re.I)
_NUMBER = re.compile(r"\W*\d[\d\s.,']*\W*")
_CUR = (r"(?:[$£¥€\u20a0-\u20cf]|\b(?:AED|ARS|AUD|BGN|BHD|BRL|CAD|CHF|CLP|CNY|COP|CZK|DKK|DZD|EGP|EUR|GBP|HKD|HUF|IDR|ILS|INR|JOD|JPY|KES|KRW|KWD|MAD|MXN|"
        r"MYR|NGN|NOK|NZD|OMR|PEN|PHP|PKR|PLN|QAR|RON|RSD|RUB|SAR|SEK|SGD|THB|TND|TRY|TWD|UAH|USD|USDT|USDC|BTC|ETH|VND|XAF|XOF|ZAR)\b|"
        r"\b(?i:dhs?|euros?|eur|usd|gbp|chf|dollars?|pounds?|dirhams?|dinars?|francs?|fcfa|zł|kr|credits?|crédits?)\b|د\.م)")
MONEY = re.compile(rf"{_CUR}\s?\d|\d\s?(?:[kKmM]\s?)?(?:(?<=\d)|(?<=\s)|(?<=[kKmM])){_CUR}|\d(?i:eur|usd|gbp|chf|mad|dhs?)\b")
_AGO = re.compile(r"\b(?:just now|\d+\s*\w{1,8}\s+ago|il y a\s+\d+\s*\w{1,8})\b|à l['’]instant", re.I)
# said in plain text, on a page that also holds other people's words: only what a site says of a refused sending, never « I will try again »
_REFUSED = re.compile(r"went wrong|\b(?:not|n['’]t) (?:be |been )?(?:sent|posted|published|saved|submitted|processed|completed)\b|"
                      r"^(?:please )?try again|please try again|try again (?:later|in)\b|\b(?:declined|refusée?|session (?:has )?expired|session expirée)\b|"
                      r"\b(?:failed|unable) to\b|\b(?:sending|payment|submission|upload) failed\b|erreur est survenue|n['’]a pas (?:pu|été)|"
                      r"échec|échoué|réessayez|veuillez corriger", re.I)
_SOMEONE = re.compile(r"\b(?:I|I['’]\w+|my|me|je|mon|ma|moi)\b|\bj['’]", re.I)
_SURE = re.compile(r"\bare you sure\b|\bêtes-vous sûr|\bdo you really want to\b|\bvoulez-vous vraiment\b", re.I)
_ASKS = re.compile(r"\bdo you want to\b|\bvoulez-vous\b|\bconfirm (?:your|this|that|the)\b", re.I)
_YES = re.compile(r"^(?:yes|oui|confirm\w*|continue|continuer|proceed|valider)\b|\b(?:anyway|quand même)$", re.I)
_NO = re.compile(r"^(?:no|non|cancel|annuler|back|go back|retour|not now|pas maintenant)\b", re.I)
_DONE = (r"(?:sent|posted|published|submitted|scheduled|live|received|confirmed|placed|completed?|successful(?:ly)?|envoyée?|publiée?|programmée?|"
         r"reçue?|confirmée?|terminée?|enregistrée?)")
_SAID = re.compile(rf"\b(?:your|votre|ton|ta)\b.{{0,60}}\b{_DONE}\b|^\W*(?:thank you|thanks for|merci)\b|^\W*(?:[\w']+ ){{0,3}}{_DONE}\W*$|"
                   r"\bsuccess(?:fully|ful)?\b|\bavec succès\b", re.I)
_NOT_YET = re.compile(r"\?\s*$|\b(?:will|to|not|cannot|can['’]t|be|before|if|when|once|never|sera|seront|avant|si|quand|pas)\b", re.I)
_BUSY = re.compile(r"^(?:\w+ing\b|envoi|publication|chargement|traitement|patientez|please wait|veuillez patienter)[^.!?]{0,40}(?:…|\.\.\.)$|"
                   r"^(?:loading|sending|posting|publishing|uploading|processing|please wait|envoi en cours|chargement)$", re.I)
_ERROR = re.compile(r"\b(errors?|failed|fail|wrong|try again|invalid|required|couldn['’]t|unable|limit|declined|erreur|échec|échoué|réessaye\w*|"
                    r"invalide|obligatoire|impossible|refusée?)\b", re.I)

_CONTROL = re.compile(r"\s*(?:\x01[^\x01]*\x01\s*)+")   # a line made only of links and buttons (_look_js)
# buttons and links that say nothing of what is about to leave. Never an audience, a recipient or an item: those stay
_CHROME = re.compile(r"(?:open |close |main |ouvrir le |fermer le )?menu|cancel|annuler|(?:go )?back|retour|close|fermer|save(?: as)? draft|drafts?|brouillons?|"
                     r"enregistrer (?:le|comme) brouillon|discard|continue shopping|(?:continuer|poursuivre) (?:mes|vos|les) achats|edit|modifier|"
                     r"(?:log|sign) ?out|logout|(?:se )?déconne\w+|help|aide|search|rechercher|more(?: options)?|show more|see more|voir plus|"
                     r"settings|paramètres|preview|aperçu|undo|redo|previous|next|précédent|suivant|skip to (?:the |main )*content|"
                     r"(?:add )?(?:emoji|gif|bold|italic|underline|strikethrough)", re.I)

# The one visible button that carries the label, in the open dialog first: its own words equal the label, else hold it. Two of
# them: a number, never a guess. Shadow roots included, a link only when no button matches.
_BUTTON = r"""((label) => { const flat = (v) => (v || '').replace(/\s+/g, ' ').trim().toLowerCase(); label = flat(label);
  const up = (e) => e.parentElement || (e.getRootNode && e.getRootNode().host) || null;
  const within = (d, e) => { for (let x = e; x; x = up(x)) if (x === d) return true; return false; };
  const shown = (e) => { const r = e.getBoundingClientRect(); return r.width > 1 && r.height > 1 && getComputedStyle(e).visibility !== 'hidden'; };
  const off = (e) => e.disabled || e.getAttribute('aria-disabled') === 'true';
  const names = (e) => [e.innerText, e.getAttribute('aria-label'), e.getAttribute('title'), e.tagName === 'INPUT' ? e.value : ''].map(flat);
  const all = [], dialogs = []; const walk = (root) => root.querySelectorAll('*').forEach((e) => {
    if (e.matches('button, [role=button], input[type=submit], input[type=button], a') && shown(e)) all.push(e);
    if (e.matches('[role=dialog], dialog[open], [aria-modal=true]') && shown(e)) dialogs.push(e);
    if (e.shadowRoot) walk(e.shadowRoot); }); walk(document);
  const pick = (pool) => { for (const test of [(n) => n === label, (n) => n.length < 80 && n.includes(label)]) {
    let m = pool.filter((e) => names(e).some(test)); const real = m.filter((e) => e.tagName !== 'A' || e.getAttribute('role') === 'button');
    if (real.length) m = real; m = m.filter((e) => !m.some((o) => o !== e && within(e, o)));
    const on = m.filter((e) => !off(e)); if (on.length === 1) return on[0]; if (on.length) return 'several:' + on.length;
    if (m.length) return 'disabled'; } return null; };
  const mine = all.filter((e) => dialogs.some((d) => within(d, e)));
  return (mine.length && pick(mine)) || pick(all) || 'none'; })"""


def _look_js() -> str:
    from .media import _LIST
    return "function () { " + _LIST + r"""
  const flat = (v) => (v || '').replace(/\s+/g, ' ').trim(); const btn = this;
  const before = (e) => { const p = e.previousElementSibling; return p && !p.matches('input, textarea, select, button, script, style') &&
    !p.querySelector('input, textarea, select, button') && flat(p.innerText).length < 60 ? p.innerText : ''; };
  const cap = (e) => flat(e.getAttribute('aria-label') || [...(e.labels || [])].map((l) => isSel(e) && l.contains(e) ? l.innerText.replace(e.innerText, '') : l.innerText)[0] || e.placeholder ||
    e.getAttribute('data-placeholder') || e.getAttribute('aria-placeholder') || e.title || before(e) || e.name || '').slice(0, 60);
  const secret = (e) => e.type === 'password' || /^cc-|one-time-code/.test(e.autocomplete || '');
  const value = (e) => { const v = isSel(e) ? selLabel(e) : e.isContentEditable ? e.innerText : e.value;
    return secret(e) ? '\u2022'.repeat(Math.min((v || '').length, 12)) : (v || '').replace(/\u00a0/g, ' ').trim(); };
  const fields = every.map((e, i) => ({n: i + 1, name: cap(e), value: value(e), list: isSel(e), secret: secret(e),
    long: e.isContentEditable || e.tagName === 'TEXTAREA'})).filter((f) => f.value);
  const full = all.filter((e) => value(e));
  const D = '[role=dialog], dialog[open], [aria-modal=true]'; const boxes = [], dialogs = [], media = [];
  let dialog = null, near = null;
  for (let e = up(btn); e; e = up(e)) { if (!near && full.some((f) => within(e, f))) near = e; if (!dialog && e.matches && e.matches(D)) dialog = e; }
  const lists = every.filter(isSel).flatMap((e) => optionsOf(e).map(text));
  // The words of a part, field by field and button by button on their own lines: neither what the fields hold, nor the site's own
  // menus. Outside the form, other people's posts and messages are left out too: they move by themselves.
  const base = dialog || (near && near !== document.documentElement ? near : null), field = new Set(every), out = new Set(), line = new Set(), split = new Set();
  const MENU = 'nav, footer, aside, [role=navigation], [role=contentinfo], [role=complementary], script, style, noscript, template';
  const FEED = 'article, [role=article], [role=feed], [role=log]';
  const links = new Set();   // their words stand between two \u0001: a line made only of links and buttons is known as such
  const mark = (e) => { for (let x = up(e); x && !split.has(x); x = up(x)) split.add(x); };
  const sort = (r) => r.querySelectorAll('*').forEach((e) => {
    if (field.has(e)) out.add(e);
    else if (e.matches(base ? MENU + ', ' + FEED : MENU) && !(base && within(base, e)) && !within(e, base || btn)) out.add(e);
    else if (e.matches('button, [role=button], label')) { line.add(e); if (!e.matches('label')) links.add(e); }
    else if (e.matches('a')) links.add(e);
    else if (!e.shadowRoot && e.tagName !== 'SLOT') return;
    mark(e); if (e.shadowRoot) { split.add(e); sort(e.shadowRoot); } }); sort(document);
  const words = (e) => { if (e.nodeType === 3) return e.parentElement && getComputedStyle(e.parentElement).visibility === 'hidden' ? '' : e.nodeValue.replace(/\s+/g, ' '); if (e.nodeType !== 1 || out.has(e)) return '';
    const css = getComputedStyle(e); if (css.display === 'none') return '';
    let t = split.has(e) || e.tagName === 'SLOT' ? [...(e.shadowRoot || e).childNodes].concat(e.tagName === 'SLOT' ? e.assignedNodes() : []).map(words).join('') : e.innerText || '';
    if (links.has(e)) t = t.replace(/\u0001/g, '').split('\n').map((x) => x.trim() ? '\u0001' + x + '\u0001' : x).join('\n');
    return line.has(e) || !/^(inline|contents)/.test(css.display) ? '\n' + t + '\n' : t; };
  let root = base || document.querySelector('main, [role=main]') || document.body, said = words(root);
  const whole = dialog && full.some((f) => within(dialog, f));   // a window with its own fields says it all
  if (!whole) for (let e = up(root); e && e !== document.documentElement; e = up(e)) { if (e.childElementCount === 1 && !e.shadowRoot) { root = e; continue; }
    const more = words(e); if (more.length - said.length > 1500) break; root = e; said = more; }
  const beyond = !whole && root !== document.body && root !== document.documentElement, heads = [];
  const outside = (e) => !within(root, e) && ![...out].some((o) => within(o, e));
  if (beyond) { const find = (r) => r.querySelectorAll('*').forEach((e) => { if (e.shadowRoot) find(e.shadowRoot);
    if (heads.length < 12 && e.matches('h1, h2, h3, [role=heading], header') && outside(e)) { const t = flat((e.innerText || '').split('\n').find((x) => x.trim())).slice(0, 120);
      if (t && !heads.includes(t)) heads.push(t); } }); find(document); }
  const seen = (r) => r.querySelectorAll('*').forEach((e) => { const b = e.getBoundingClientRect(), vis = b.width > 0 && b.height > 0;
    if (e.matches(D) && vis) dialogs.push(flat(e.innerText).slice(0, 300));
    if (e.matches('input[type=checkbox], input[type=radio], [role=checkbox], [role=radio], [role=switch]') && (within(root, e) || (beyond && (e.checked || e.getAttribute('aria-checked') === 'true') && outside(e))))
      boxes.push([cap(e) || flat(e.closest('label') && e.closest('label').innerText).slice(0, 60), !!(e.checked || e.getAttribute('aria-checked') === 'true')]);
    if (within(root, e) && vis && b.width >= 40 && ((e.tagName === 'IMG' && (/^(blob|data):/.test(e.currentSrc || e.src) || (b.width >= 72 && (dialog || near)))) || e.tagName === 'VIDEO'))
      media.push([e.tagName.toLowerCase(), (e.currentSrc || e.src || '').slice(0, 200)]);
    if (e.shadowRoot) seen(e.shadowRoot); }); seen(document);
  return {button: flat(btn.innerText || btn.getAttribute('aria-label') || btn.value || btn.title).slice(0, 300), url: location.href,
    title: document.title, fields, boxes, media, dialogs, lists, beyond, who: """ + WHO_JS + r"""(base), marked: (heads.join('\n') + '\n' + said).slice(0, 21000),
    text: (heads.join('\n') + '\n' + said).replace(/\u0001/g, '').slice(0, 20000)}; }"""


# The page as a whole, before the click and while its outcome is awaited: how many controls carry the label (greyed ones apart), its
# lines, its buttons, what its fields hold. Shadow roots included.
_STATE = r"""((label) => { const flat = (v) => (v || '').replace(/\s+/g, ' ').trim(); label = flat(label).toLowerCase();
  const vis = (e) => { const r = e.getBoundingClientRect(); return r.width > 1 && r.height > 1 && getComputedStyle(e).visibility !== 'hidden'; };
  const out = {url: location.href, ready: document.readyState, same: 0, greyed: 0, secrets: 0, buttons: [], dialogs: [], alerts: [], fields: [], lines: []};
  const walk = (root) => root.querySelectorAll('*').forEach((e) => { if (e.shadowRoot) { out.lines.push(...[...e.shadowRoot.children].map((k) =>
    k.innerText || '').join('\n').split('\n')); walk(e.shadowRoot); }
    if (e.matches('input[type=password]') && vis(e)) out.secrets++;
    else if ((e.matches('textarea, input') || (e.isContentEditable && !(e.parentElement && e.parentElement.isContentEditable))) && vis(e)) out.fields.push(flat(e.isContentEditable ? e.innerText : e.value));
    if (!e.matches('button, [role=button], input[type=submit], input[type=button], a, [role=dialog], dialog[open], [aria-modal=true], [role=alert], [aria-live=assertive]') || !vis(e)) return;
    if (e.matches('[role=dialog], dialog[open], [aria-modal=true]')) out.dialogs.push({text: flat(e.innerText).slice(0, 300), buttons: e.querySelectorAll('button, [role=button]').length});
    else if (e.matches('[role=alert], [aria-live=assertive]')) { if (flat(e.innerText)) out.alerts.push(flat(e.innerText).slice(0, 200)); }
    else { const names = [e.innerText, e.getAttribute('aria-label'), e.getAttribute('title'), e.tagName === 'INPUT' ? e.value : ''].map(flat).filter(Boolean);
      if (names.some((n) => n.toLowerCase() === label)) { if (e.disabled || e.getAttribute('aria-disabled') === 'true') out.greyed++; else out.same++; }
      if (names[0] && names[0].length < 80 && out.buttons.length < 400) out.buttons.push(names[0]); } });
  walk(document); out.lines = [...(document.body ? document.body.innerText : '').split('\n'), ...out.lines].map(flat).filter(Boolean).slice(0, 1500); return out; })"""


class NoSign(Exception):
    """This page cannot be approved from a list: the human opens it, as before. The message says why."""


def _value(res: dict):
    return (res.get("result") or {}).get("value")


def look(c, label: str) -> tuple[str, dict]:
    """(the button's objectId, what the page holds) through the page connection `c`. Reads only."""
    res = (c.call("Runtime.evaluate", expression=f"{_BUTTON}({json.dumps(label)})").get("result") or {})
    oid, word = res.get("objectId"), str(res.get("value") or "none")
    if not oid:
        raise NoSign({"none": f"no button “{label}” on the page", "disabled": f"the button “{label}” is greyed out"}.get(
            word, f"{word.partition(':')[2]} buttons say “{label}”"))
    seen = _value(c.call("Runtime.callFunctionOn", objectId=oid, functionDeclaration=_look_js(), returnByValue=True))
    if not isinstance(seen, dict) or not seen.get("button"):
        raise NoSign("the page could not be read")
    return oid, seen


def _page_words(seen: dict) -> str:
    """The words around the button, relative times left out (« 2 min ago » moves by itself)."""
    return " ".join(_AGO.sub(" ", " ".join((seen.get("text") or "").split())).split())


def digest(seen: dict) -> str:
    """The fingerprint of what is approved: the button, the address, every field, list and box, the pictures, the words around, the account."""
    what = [seen["button"], seen["url"].split("#")[0], [[f["name"], f["value"]] for f in seen["fields"]], seen["boxes"], seen["media"],
            _page_words(seen)] + ([seen["who"]] if seen.get("who") else [])
    return hashlib.sha256(json.dumps(what, ensure_ascii=False).encode()).hexdigest()


def _around(seen: dict) -> tuple[str, str]:
    """The words next to the button that the fields do not already say: (who it goes to, who will see it, the items, the total ; the long
    descriptions, folded on the card). Nothing is cut and nothing guessed: only buttons that say no more than « Cancel » or « Open menu » go."""
    known = {" ".join(x.split()) for f in seen["fields"] for x in (f["name"], f["value"], *f["value"].splitlines())}
    known |= {" ".join(x.split()) for x in seen.get("lists", [])} | {name for name, _on in seen["boxes"]} | {seen["button"], ""}
    out: list[str] = []
    prose: list[str] = []
    count = False   # the last line is a lone number the page wrote, not a button's (the count on a basket)
    for raw in (seen.get("marked") or seen.get("text") or "").splitlines():
        parts = [" ".join(x.split()) for x in raw.split("\x01") if x.strip()]
        line = " ".join(" ".join(raw.replace("\x01", " ").split()).split())
        control = bool(_CONTROL.fullmatch(raw))
        if line in known or not re.search(r"\w", line) or control and all(_CHROME.fullmatch(x) for x in parts):
            continue
        if count and not line.isdigit():   # a quantity goes with what it counts
            line = f"{out.pop()} · {line}"
        elif out and re.fullmatch(r".{1,40}:", out[-1]) and not line.endswith(":"):   # « Payment Information: », then its value
            line = f"{out.pop()} {line}"
        count = line.isdigit() and not control
        (prose if len(line) > PROSE_MAX and not _TELLS.search(line) else out).append(line)
    return "\n".join(out), "\n".join(prose)


def preview(seen: dict, typed: str = "", again: bool = False) -> dict:
    """What the human reads before signing, stored as JSON in `tasks.seal`. `cut`: some of the page is not in it, said on the card.
    `beyond`: the page goes on around the form, only its headings are told. `again`: the button was already pressed once without a proof that it went through."""
    from .media import same_text
    fields, (around, prose) = seen["fields"], _around(seen)
    texts = [{"name": f["name"], "text": f["value"][:TEXT_MAX], "long": f["long"]} for f in fields[:FIELDS_MAX]]
    own = [f for f in fields if not f["list"] and not f["secret"] and typed and same_text(typed, f["value"]) and same_text(f["value"], typed)]
    kinds = [k for k, _src in seen["media"]]
    text = seen.get("text") or ""
    money = MONEY.search(text) or re.search(_AMOUNT.pattern + r"\W{0,4}\d", text, re.I) or any(
        MONEY.search(f["value"]) or (_AMOUNT.search(f["name"]) and re.search(r"\d", f["value"]))
        or (_NUMBER.fullmatch(f["value"]) and _AMOUNT.search(text)) for f in fields)
    return {"digest": digest(seen), "button": seen["button"], "url": seen["url"], "site": urlparse(seen["url"]).hostname or "", "who": seen.get("who", ""),
            "texts": texts, "around": around[:AROUND_MAX], "prose": prose[:AROUND_MAX], "boxes": [[name or "(no name)", on] for name, on in seen["boxes"][:BOXES_MAX]],
            "cut": len(fields) > FIELDS_MAX or len(around) > AROUND_MAX or len(prose) > AROUND_MAX or len(seen["boxes"]) > BOXES_MAX
            or len(text) >= 20000 or any(len(f["value"]) > TEXT_MAX for f in fields),
            "images": kinds.count("img"), "videos": kinds.count("video"), "again": again, "beyond": bool(seen.get("beyond")),
            "careful": bool(CAREFUL.search(seen["button"]) or money), "edit": own[0]["n"] if len(own) == 1 else 0, "at": time.time()}


def _tab(con, t) -> tuple[int, str, str]:
    """(port, tab, browser's name) of the page the task keeps. Never starts a browser: a page that went is gone."""
    from . import media, service
    name = t["identity"] if t["shared"] else (t["worker"] or t["identity"])
    ident = con.execute("select * from identities where name=? and desired!='deleted'", (name,)).fetchone()
    if not ident or not ident["cdp_port"]:
        raise NoSign("its browser is off")
    try:
        owned = json.loads((service.TABS_DIR / f"{ident['name']}.json").read_text())
        target = media.task_tab(ident["cdp_port"], owned if isinstance(owned, dict) else {}, t["id"])
    except (OSError, ValueError):
        target = None
    if not target:
        raise NoSign("the prepared page is no longer open")
    return ident["cdp_port"], target, ident["name"]


def _shoot(c, tid: int) -> str:
    """A picture of the page, '' when Chrome gives none: it never answers for a tab behind another one."""
    try:
        if _value(c.call("Runtime.evaluate", expression="document.hidden", returnByValue=True)):
            return ""
        c.sock.settimeout(SHOT_S)
        data = base64.b64decode(c.call("Page.captureScreenshot", format="jpeg", quality=70)["data"])
    except OSError:
        return ""
    finally:
        c.sock.settimeout(c._timeout)
    shot = db.db_path().parent / "shots" / str(tid) / f"{int(time.time() * 1000)}.jpg"
    shot.parent.mkdir(parents=True, exist_ok=True)
    shot.write_bytes(data)
    return shot.name


def _seal(con, t, c) -> dict:
    _oid, seen = look(c, t["final_click"])
    from . import logins, service
    site = service.site_of(seen["url"])
    due = logins.wrong_account(con, t["identity"], site, seen.get("who") or "")
    if due:   # never signed from the list as somebody else
        raise NoSign(f"{site} is signed in as {seen['who']}, not {due}")
    again = con.execute("select 1 from signatures where task_id=? and outcome='unsure'", (t["id"],)).fetchone()
    p = {**preview(seen, t["typed"], bool(again)), "shot": _shoot(c, t["id"])}
    con.execute("update tasks set seal=? where id=?", (json.dumps(p, ensure_ascii=False), t["id"]))
    return p


def prepare(con, tid: int) -> str:
    """A task stops on `a_valider`: store what « Approve » would approve. Returns why it cannot be approved from the list ('' when
    it can); never raises, a task must reach its status whatever its page does."""
    from .cdp import CDP
    try:
        if not con.execute("update tasks set seal='', signing='' where id=? and signing!='pressing'", (tid,)).rowcount:
            return "its button is being pressed"   # never a second signature on a click still going
        con.commit()   # the page is read next: seconds, never with the database held
        t = con.execute("select * from tasks where id=?", (tid,)).fetchone()
        if not t or not (t["final_click"] or "").strip():
            return "the task named no button (--click)"
        port, target, _name = _tab(con, t)
        c = CDP(port, timeout=10, target=target)
        try:
            if not t["shared"]:   # its own browser: nothing else is in front. A shared one may be in use by another task
                c.call("Page.bringToFront")
            _seal(con, t, c)
        finally:
            c.close()
        return ""
    except NoSign as exc:
        return str(exc)
    except Exception as exc:
        return f"the page could not be read ({type(exc).__name__})"


def sealed(t) -> dict | None:
    """What the page and Telegram show of a task ready to approve, None when it has to be opened."""
    try:
        if t["status"] != "a_valider" or not t["seal"] or t["signing"] == "unsure":
            return None
        p = json.loads(t["seal"])
        return p if p.get("digest") and p.get("button") else None
    except (KeyError, IndexError, ValueError, TypeError, AttributeError):
        return None


# ---- what the back-office and Telegram may do: record the tap ----------------------------------------------------------

def busy(t) -> bool:
    """The human signed and the host has not finished: no other request may touch the task meanwhile."""
    return t["status"] == "a_valider" and t["signing"] in (*PENDING, "pressing")


LABEL_MAX = 30       # characters of a site's button quoted on ours
# the site's own word when it reads well after « Approve and », else the button is quoted as it is
VERBS = {"post", "send", "publish", "reply", "comment", "submit", "share", "save", "delete", "buy", "pay", "order", "confirm", "schedule",
         "tweet", "apply", "subscribe", "book", "update", "remove", "create", "upload", "accept", "invite", "connect", "follow"}


def approve_label(button: str) -> str:
    """The words on the button that approves (back-office, Telegram): « Approve and post », « Approve and press “Publier” »."""
    word = button.strip().lower()
    if word in VERBS:
        return f"Approve and {word}"
    return f"Approve and press “{button}”" if len(button) <= LABEL_MAX else "Approve"


def shown(t) -> dict | None:
    """What a page shows of it (app._enrich_tasks, Telegram): the preview, a short fingerprint to send back with the tap."""
    p = sealed(t)
    if not p or t["signing"]:
        return None
    return {**{k: p.get(k) for k in ("button", "site", "who", "texts", "around", "prose", "boxes", "cut", "images", "videos", "careful", "again", "beyond")},
            "seen": p["digest"][:16], "approve": approve_label(p["button"]), "edit": bool(p.get("edit")), "text": t["typed"] if p.get("edit") else "", "shot": p.get("shot", "")}


_YES = re.compile(r"""(?:(?:yes|yep|yeah|yup|ok|okay|oui|ouais|perfect|parfait|great|super|nickel|looks?\s+good|that'?s\s+good|c'?est\s+bon|all\s+good|lgtm|go(?:\s+ahead)?|vas[\s-]y|allez|c'?est\s+parti
 |approved?|approuve[rz]?|i\s+approve|j'?approuve|(?:you\s+can\s+)?(?:please\s+)?(?:post|send|publish|submit|share)(?:\s+(?:it|this|that))?(?:\s+now)?
 |(?:tu\s+peux\s+)?(?:publie[rz]?|poste[rz]?|envoie|envoyer|envoyez|partage[rz]?)(?:[\s-]+(?:le|la|les|[çc]a))?|do\s+it|please|thanks?(?:\s+you)?|merci|stp|svp)[\s,.!:;-]*)+""", re.I | re.X)


# what makes it an order and no mere politeness: « c'est bon merci » is often a no, « yeah great » can be irony
_ORDER = re.compile(r"\b(?:post|send|publish|submit|share)\s+(?:it|this|that|now)\b|\b(?:publie|poste|envoie|partage)[rz]?\b|\benvoye[rz]\b|\bapprov\w+|\bapprouve\w*|\bgo\s+ahead\b|\bvas[\s-]y\b|\bdo\s+it\b|\bc'?est\s+parti\b", re.I)
_BARE = re.compile(r"(?:(?:yes|yep|yeah|yup|ok|okay|oui|ouais|go|lgtm)[\s,.!]*){1,2}(?:(?:please|post|send|publish|submit)[\s.!]*)?|(?:please[\s,]+)?(?:post|send|publish|submit)[\s.!]*", re.I)
_POLITE = re.compile(r"(?:(?:please|thanks?(?:\s+you)?|merci|stp|svp)[\s,.!:;-]*)+", re.I)


def said_yes(text: str) -> str:
    """« yes » for a plain « yes, post it » with nothing else in it, « maybe » for a praise or a thank you (« perfect », « ok thanks »): asked once more.
    "" for the rest, an instruction: « yes but shorter », « post it tomorrow », a question."""
    text = re.sub(r"[’‘]", "'", (text or "").strip())
    if not text or len(text) > 60 or not _YES.fullmatch(text) or _POLITE.fullmatch(text):
        return ""
    return "yes" if _ORDER.search(text) or _BARE.fullmatch(text) else "maybe"


def plain(p: dict) -> bool:
    """Read whole, no money, nothing erased, never pressed yet: a « yes » is enough. Otherwise it is asked once more."""
    return not (p.get("careful") or p.get("cut") or p.get("again"))


def clear(con, tid: int) -> None:
    """The task left `a_valider` another way (stopped, taken back by its agent): a signature still waiting is void."""
    if con.execute("select 1 from tasks where id=? and signing='pressing'", (tid,)).fetchone():
        return   # its click is going: run() says what came of it
    con.execute("update tasks set signing='', seal='', retype='' where id=? and (signing!='' or seal!='')", (tid,))
    _close(con, tid, "dropped")


def _ready(con, tid: int, seen: str) -> tuple:
    t = con.execute("select * from tasks where id=?", (tid,)).fetchone()
    if not t:
        raise Refused(f"task #{tid} not found")
    if t["status"] != "a_valider" or t["wish"]:
        raise Refused(f"task #{tid} is not waiting for your approval any more")
    if busy(t):
        raise Refused(f"task #{tid} is already approved")
    if t["launch"] == "demandee":   # `en_cours`: its run is ending its turn, tick() waits for it
        raise Refused(f"task #{tid}: its AI is starting again, try again in a moment")
    p = sealed(t)
    if not p:
        raise Refused(f"task #{tid} cannot be approved from here: tap “Take over” to see its page")
    if len(seen or "") < 12 or not p["digest"].startswith(seen):
        raise Refused(f"task #{tid} changed since you read it: check it again")
    return t, p


def request(con, tid: int, seen: str, source: str, device: str = "") -> str:
    """The tap on « Approve »: `seen` is the fingerprint of what was on the screen (its first 12 characters at least)."""
    _t, p = _ready(con, tid, seen)
    now = time.time()
    if con.execute("update tasks set signing='sign', updated_at=? where id=? and signing='' and status='a_valider' and wish='' and seal!=''",
                   (now, tid)).rowcount != 1:
        con.rollback()
        raise Refused(f"task #{tid} is already approved")
    con.execute("insert into signatures (task_id, digest, button, preview, source, device, asked_at) values (?,?,?,?,?,?,?)",
                (tid, p["digest"], p["button"], json.dumps(p, ensure_ascii=False), source, device[:80], now))
    db.add_event(con, tid, "note", f"Approved by you from {source_label(source)}: “{p['button']}”")
    con.commit()
    return f"Approved. Pressing “{p['button']}”..."


def request_edit(con, tid: int, seen: str, text: str, source: str) -> str:
    """The human corrected the text: the host types it in place of the other and shows the page again, unsigned."""
    t, p = _ready(con, tid, seen)
    text = (text or "").replace("\r\n", "\n").strip()
    if not p.get("edit"):
        raise Refused("this text cannot be edited from here: tap “Take over”")
    if not text or len(text) > EDIT_MAX:
        raise Refused("write the text first" if not text else f"this text is too long ({EDIT_MAX} characters at most)")
    if con.execute("update tasks set signing='retype', retype=?, updated_at=? where id=? and signing='' and status='a_valider' and wish=''",
                   (text, time.time(), tid)).rowcount != 1:
        con.rollback()
        raise Refused(f"task #{tid} is already approved")
    db.add_event(con, tid, "note", f"Text corrected by you from {source_label(source)}")
    con.commit()
    return "Saving your text on the page..."


# ---- the host ----------------------------------------------------------------------------------------------------------

_proc: "subprocess.Popen | None" = None


def tick(con) -> list[int]:
    """The reconciler's pass: one signature at a time, each in its own process (a page takes seconds, the pass never waits)."""
    global _proc
    if _proc is not None and _proc.poll() is None:
        return []
    _proc = None
    for r in con.execute("select id from tasks where signing='pressing' and updated_at<?", (time.time() - STALE_S,)).fetchall():
        _unsure(con, r["id"], "Browsie stopped while it was pressing the button")
    for r in con.execute("select id from tasks where signing in ('sign','retype') and launch='en_cours' and updated_at<?", (time.time() - TURN_S,)).fetchall():
        _back(con, r["id"], "busy", "Nothing was sent: its AI is still working. Try again once it has finished.", keep=True)
    row = con.execute("select id from tasks where signing in ('sign','retype') and status='a_valider' and launch!='en_cours' order by updated_at, id limit 1").fetchone()
    if not row:
        return []
    from . import human
    human._give_back(row["id"])   # a take-over left open on that page: its phone size goes first
    _proc = subprocess.Popen([sys.executable, "-m", "browsie.signing", str(row["id"])], stdin=subprocess.DEVNULL)
    return [row["id"]]


def _close(con, tid: int, outcome: str, url: str = "") -> None:
    con.execute("update signatures set outcome=?, url=?, done_at=? where id=(select max(id) from signatures where task_id=? and outcome='')",
                (outcome, url, time.time(), tid))


def _back(con, tid: int, outcome: str, why: str, keep: bool = False) -> None:
    """Nothing was pressed: the task waits again, with why. `keep`: what was shown still stands, it can be signed again."""
    from .cli import _notify_status
    _close(con, tid, outcome)
    waits = con.execute("update tasks set signing='', retype='', detail=?, seal=iif(?, seal, ''), updated_at=? where id=? and status='a_valider' and wish=''",
                        (why, keep, time.time(), tid)).rowcount
    if not waits:
        con.execute("update tasks set signing='', retype='' where id=?", (tid,))   # a stop asked during it goes on now
    db.add_event(con, tid, "note", why)
    con.commit()
    if not waits:   # stopped or taken back meanwhile: nobody has to do anything
        return
    _notify_status(con, tid, "a_valider", why)


def _unsure(con, tid: int, why: str, url: str = "") -> None:
    from .cli import _notify_status
    _close(con, tid, "unsure", url)
    said = f"The button was pressed, but the site did not confirm it: {why}. Take over to look, then tap “Done” if it went through."
    waits = con.execute("update tasks set signing='unsure', seal='', detail=?, updated_at=? where id=? and status='a_valider'", (said, time.time(), tid)).rowcount
    if not waits:
        con.execute("update tasks set signing='' where id=?", (tid,))
    db.add_event(con, tid, "note", said)
    con.commit()
    if not waits:
        return
    _notify_status(con, tid, "a_valider", said)


def _hold(name: str):
    """The browser's lock: no step, read or other signature drives it meanwhile. None when it stays taken."""
    import fcntl
    from .runtime import DATA
    (DATA / "locks").mkdir(parents=True, exist_ok=True)
    f, end = open(DATA / "locks" / f"{name}.lock", "w"), time.monotonic() + LOCK_WAIT_S
    while True:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return f
        except OSError:
            if time.monotonic() > end:
                f.close()
                return None
            time.sleep(0.5)


def _outcome(c, label: str, before: dict, start: dict) -> tuple[str, dict]:
    """('' when the page shows the click went through, else what is wrong; the page's last state). Proof: the site says so, or the text
    left the composer, or one button of that name less than before (a greyed one is still there). A site that says nothing is watched to
    the end: a refusal may take seconds. Never with a refusal, another question, a log-in or a « Posting... » on the page."""
    end, state, since, known = time.monotonic() + AFTER_S, {}, 0.0, set(start.get("lines", []))
    texts = [x for x in (" ".join(f["value"].split()) for f in before["fields"] if f["long"]) if x]
    holds = lambda st: any(x in " ".join(v.split()) for x in texts for v in st.get("fields", []))
    count = lambda st: st.get("same", 0) + st.get("greyed", 0)
    typed, old, asks, busy_with = holds(start), {d["text"] for d in start.get("dialogs", [])}, "", ""
    while time.monotonic() < end or (since and time.monotonic() - since < STAY_S):
        time.sleep(0.4)
        try:
            state = _state(c, label) or state
        except TimeoutError:
            return "the page stopped answering", state
        except OSError:   # another page is replacing this one
            since = 0.0
            continue
        fresh = [x for x in state["lines"] if x not in known and len(x) < 240 and not any(x in t for t in texts)]
        wrong = next((a for a in state["alerts"] if _ERROR.search(a) and a not in start.get("alerts", [])), "") or \
            next((x for x in fresh if _REFUSED.search(x) and not _SOMEONE.search(x)), "")
        if wrong:
            return f"the site says “{wrong[:120]}”", state
        said = any(len(x) < 120 and _SAID.search(x) and not _NOT_YET.search(x) and not _SOMEONE.search(x) for x in fresh)
        new = [x for x in state["buttons"] if x not in start.get("buttons", [])]
        asks = next((x for x in fresh if _SURE.search(x)), "")
        if not asks and not said:   # « Thank you », with « Continue shopping » below: no question
            asks = ("log in" if state["secrets"] > start.get("secrets", 0) else "") or \
                next((d["text"] for d in state["dialogs"] if d["buttons"] and d["text"] and d["text"] not in old), "") or \
                next((x for x in fresh if _ASKS.search(x)), "") or next((x for x in new if _YES.search(x)), "")
            if not asks and any(_NO.search(x) for x in new):
                asks = next((x for x in fresh if x.endswith("?")), "") or next((x for x in new if x.lower().startswith(label.lower())), "")
        busy_with = next((x for x in fresh if _BUSY.search(x)), "")
        if asks or busy_with or holds(state) or not (said or typed or count(state) < count(start)) or state["ready"] != "complete":
            since = 0.0
            continue
        since = since or time.monotonic()
        if said and time.monotonic() - since > 1.2:   # it stays so: not a page between two others
            return "", state
    if since:
        return "", state
    if not state:   # its tab closed itself, or went away
        return "the page closed right after the click", state
    if asks:
        return f"the site asks something else (“{asks[:100]}”)", state
    if busy_with:
        return f"the site still says “{busy_with}”", state
    return f"“{before['button']}” is still on the page", state


def _state(c, label: str) -> dict:
    return _value(c.call("Runtime.evaluate", expression=f"{_STATE}({json.dumps(label)})", returnByValue=True)) or {}


def run(tid: int) -> str:
    """One pending signature or correction, on the host. Returns the line said in the service's log."""
    import os
    from . import cli, media
    from .cdp import CDP
    con = db.connect()
    t = con.execute("select * from tasks where id=?", (tid,)).fetchone()
    if not t or t["signing"] not in PENDING or t["status"] != "a_valider":
        return f"task {tid}: nothing to sign"
    started, sign = time.monotonic(), t["signing"] == "sign"
    lock = c = None
    try:
        try:
            port, target, name = _tab(con, t)
            lock = _hold(name)
            if not lock:
                _back(con, tid, "busy", "Nothing was sent: its browser is busy with something else. Try again in a moment.", keep=True)
                return f"task {tid}: browser busy"
            os.environ["BROWSIE_IDENTITY"], os.environ["BROWSIE_EGRESS"] = t["identity"], t["egress_used"] or ""
            cli.note_gestures(tid, t["egress_used"] == "proxy")
            c = CDP(port, timeout=20, target=target)
            c.call("Page.bringToFront")   # the lock is ours: as a person would, look at the page before pressing
            if sign:
                media._pace(c)   # before the page is read: nothing waits between the check and the click
            oid, seen = look(c, t["final_click"])
        except (NoSign, OSError) as exc:
            why = str(exc) if isinstance(exc, NoSign) else "its page does not answer"
            _back(con, tid, "gone", f"Nothing was sent: {why}. Tap “Take over”, or write below what to do.")
            return f"task {tid}: not signed ({why})"
        wanted = con.execute("select digest from signatures where task_id=? and outcome='' order by id desc limit 1", (tid,)).fetchone() if sign else None
        shown = wanted["digest"] if wanted else (json.loads(t["seal"] or "{}").get("digest") or "")
        if digest(seen) != shown:
            old = [x["text"] for x in json.loads(t["seal"] or "{}").get("texts", []) if x.get("long") and x["text"].strip()]
            if old and not any(f["value"].strip() for f in seen["fields"] if f["long"]):   # sent by hand on the page itself, or lost: never an empty post
                _back(con, tid, "emptied", "Nothing was sent: your text is no longer on the page, it may already be sent. Take over to look, then tap “Done” if it went through.")
                return f"task {tid}: the text is gone, not signed"
            try:   # what it says now is there with the message, not after it
                _seal(con, t, c)
                again = True
            except (NoSign, OSError):
                again = False
            _back(con, tid, "changed", "Nothing was sent: the page changed after you read it. Check it again.", keep=again)
            return f"task {tid}: the page changed, not signed"
        if not sign:
            return _retype(con, t, port, target, c)
        refusal = media.x_edit_refusal(_value(c.call("Runtime.evaluate", expression=media._X_STATE, returnByValue=True)))
        if refusal:
            _back(con, tid, "refused", "Nothing was sent: X replaced the edited post with a new one. Tap “Take over”.")
            return f"task {tid}: {refusal}"
        start = _state(c, seen["button"])
        if con.execute("update tasks set signing='pressing', updated_at=? where id=? and signing='sign' and status='a_valider' and wish=''",
                       (time.time(), tid)).rowcount != 1:   # stopped, or taken back, in the meantime
            con.rollback()
            return f"task {tid}: no longer to sign"
        con.commit()
        try:
            media._mouse_click(c, oid, f"“{seen['button']}”")
        except media.MediaError as exc:   # said before any click
            _back(con, tid, "covered", f"Nothing was sent: “{seen['button']}” is covered by something on the page. Tap “Take over”.")
            return f"task {tid}: {exc}"
        except OSError:   # the answer was lost, maybe after the click: the page itself tells
            pass
        wrong, state = _outcome(c, seen["button"], seen, start)
        shot = _shoot(c, tid)
        url, ms = state.get("url") or "", round((time.monotonic() - started) * 1000)
        db.add_event(con, tid, "jev", json.dumps({"goal": f"Press “{seen['button']}”, approved by you", "start": seen["url"], "url": url,
                                                 "status": "unsure" if wrong else "done", "actions": [f"pressed “{seen['button']}”"],
                                                 "calls": 0, "needs": None, "ms": ms, "shot": shot}, ensure_ascii=False))
        if wrong:
            _unsure(con, tid, wrong, url)
            return f"task {tid}: pressed, not confirmed ({wrong}), {ms} ms"
        _close(con, tid, "done", url)
        site = urlparse(seen["url"]).hostname or "the site"
        from . import memory
        memory.sent(con, t, seen["button"], site, seen.get("who") or "", next((f["value"] for f in seen["fields"] if f["long"] and f["value"].strip()), ""))
        from .human import after_the_click
        written = con.execute("select result from tasks where id=?", (tid,)).fetchone()[0]
        if written:
            con.execute("update tasks set result=? where id=?", (after_the_click(written, seen["button"]), tid))
        con.execute("update tasks set signing='', seal='', result=iif(result='', ?, result) where id=?",
                    (f"“{seen['button']}” pressed on {site}, approved by you.", tid))
        con.commit()
        if con.execute("select status from tasks where id=?", (tid,)).fetchone()[0] != "a_valider":   # its agent moved it on meanwhile
            return f"task {tid}: signed and pressed in {ms} ms, the task had left its status"
        c.close()
        lock.close()   # the end of the task lets its browser go
        cli.set_status(con, tid, "termine", f"“{seen['button']}” approved by you and pressed")
        return f"task {tid}: signed and pressed in {ms} ms"
    finally:
        for x in (c, lock):
            if x:
                x.close()


def _retype(con, t, port: int, target: str, c) -> str:
    from . import media
    tid, n, text = t["id"], json.loads(t["seal"])["edit"], t["retype"]
    try:
        media.type_text(port, target, text, f"#{n}", replace=True)
        con.execute("update tasks set typed=? where id=?", (text, tid))
        con.commit()
        p = _seal(con, con.execute("select * from tasks where id=?", (tid,)).fetchone(), c)
        if not p["edit"]:   # the page does not hold exactly this text: it is shown as it is
            raise NoSign("the page did not take the text exactly as written, check it")
    except (media.MediaError, NoSign, OSError) as exc:
        said = f"Nothing was sent. Your text was not saved as written: {exc}" if not isinstance(exc, media.MediaError) else \
            "Nothing was sent. The page refused your text: tap “Take over” to change it there."
        why = prepare(con, tid)
        con.execute("update tasks set signing='', retype='', detail=? where id=?", (said, tid))
        db.add_event(con, tid, "note", f"{said} ({exc}){f'; {why}' if why else ''}"[:400])
        con.commit()
        return f"task {tid}: text not saved ({exc})"
    con.execute("update tasks set signing='', retype='', detail='your text is on the page', updated_at=? where id=?", (time.time(), tid))
    con.commit()
    return f"task {tid}: text corrected"


if __name__ == "__main__":
    from .runtime import load_env
    load_env()
    task_id = int(sys.argv[1])
    try:
        print(run(task_id), flush=True)
    except Exception as exc:   # never left « signing » for ever: before the click it can be signed again, after it nobody knows
        db_con = db.connect()
        now = db_con.execute("select signing from tasks where id=?", (task_id,)).fetchone()
        if now and now["signing"] == "pressing":
            _unsure(db_con, task_id, "Browsie met an error right after pressing it")
        elif now and now["signing"] in PENDING:
            _back(db_con, task_id, "error", "Nothing was sent: Browsie met an error. Tap “Take over”.")
        print(f"task {task_id}: signing failed: {type(exc).__name__}: {exc}", flush=True)
        sys.exit(1)
