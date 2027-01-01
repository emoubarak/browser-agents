"""The words of the human's final click, and the one rule that reads them (rule 4 of the browsie skill: the final click
is the user's). Used by `admin click` and `admin upload --click` (media.py) and by `admin read --click` (cli.py, and
bin/browser-attach, which is the one that clicks): one list, one rule, so a word added here is refused everywhere.

Standard library only and nothing run at import: bin/browser-attach loads this file on its own (it never imports media.py,
which pulls in runtime.py and its environment)."""
import os
import re


def bypass() -> bool:
    """« Finish without asking »: the user chose to let the agent make the final clicks itself. The rule below then refuses
    nothing. The choice belongs to each task: runtime.finishes() reads it and says it here, in BYPASS_APPROVALS, for the
    process that drives the task. The same name in the instance's .env is what a new task starts with (Settings)."""
    return (os.environ.get("BYPASS_APPROVALS") or "").strip().lower() in ("1", "true", "on", "yes")


# Neither `admin click` nor `admin upload --click` nor `admin read --click` ever presses a control that says one of
# these (its own text and aria-label are read, not only the label asked for).
FINAL = re.compile(r"\b(re)?(post(er|ez)?|publish|publi(er|ez|e)|partag(er|ez|e)|share|send|envoy(er|ez|e)|submit|soumettre|valider|confirm\w*|"
                   r"buy|acheter|commander|(?<!\bre)(?<!\bre-)order|pay|payer|delete|supprimer|remove|retirer|sign ?up|s'inscrire|"
                   r"republier|repost\w*|reply|répondre|comment\w*|commenter|schedule|programm(er|ez)|planifi(er|ez)|like|j'aime|"
                   r"follow|suivre|s'abonner|subscribe|invite\w*|inviter|connect|se connecter|accept\w*|accepter|"
                   r"apply|postuler|tweet|create|créer|register|book|réserver|donate|faire un don|transfer|virer|"
                   r"authori[sz]e|autoriser|allow|unsubscribe|désabonner|place order|"
                   # a cart and an order (#60): the user's own click, like « Acheter ». Verbs only: « Paiement » or
                   # « Livraison et paiement » name a tab that a read opens, and must stay pressable there.
                   r"add to (cart|basket|bag|trolley)|ajouter au (panier|caddie)|mettre (dans|au) (le |mon )?panier|"
                   r"passer (la )?commande|checkout|"
                   r"mettre en (ligne|vente)|place (a |my |your )?bid|make (an )?offer|faire une offre|enchérir|déposer (mon |l['’])annonce|"
                   r"finaliser (la |ma |mon |l['’])?(commande|achat|réservation))\b", re.I)
# « order » is a purchase word (« Place order », « Order now »), but « Reorder portfolio » (Upwork) only opens the window that
# reorders the portfolio: `(?<!\bre)(?<!\bre-)` keeps « reorder » and « re-order » out, « pre-order » and « Order » stay final (#150).
# Controls that only add a step to a draft (X's « + », aria-label « Add post » / « Add another post », data-testid
# addButton): they publish nothing, so their words are blanked before FINAL looks (task 114, 2026-10-10). Same for Reddit's
# flair picker (`reddit-post-flair-…`, « Add flair and tags »): choosing a category sends nothing, and without it « Post »
# does nothing. Only that picker's identifiers are blanked (its confirm button is `post-flair-modal-apply`): any other
# final word on the control still refuses it. First in the list: « Add post-flair-… » must not be eaten as « add post ».
_DRAFT_STEP = re.compile(r"\b(add )?post[- ]flairs?([- ]modal[- ]apply)?\b|\badd (another )?post\b|\baddbutton\b|\bajouter (un autre )?post\b",
                         re.I)
# Only for a read (`admin read --click`): the plural nouns that name a section of the page, never the button that
# posts one (« Commentaires » is a tab to open: TikTok's comments, `browsie` skill). Blanked like _DRAFT_STEP, and
# only there: `admin click` keeps refusing them, and « Comment », « Commenter », « Comments » as a verb still stay final.
_SECTION = re.compile(r"\b(comments|commentaires)\b", re.I)


def _read_by_final(words: str, reading: bool) -> str:
    words = _DRAFT_STEP.sub(" ", words)
    return _SECTION.sub(" ", words) if reading else words


def says_final(words: str, reading: bool = False) -> bool:
    """The words alone, whatever the bypass switch says (what the timeline records, media.click's X check)."""
    return bool(FINAL.search(_read_by_final(words, reading)))


def is_final(words: str, reading: bool = False) -> bool:
    """A click kept for the human: words of a final action, unless the user turned approvals off."""
    return not bypass() and says_final(words, reading)


def final_word(words: str, reading: bool = False) -> str | None:
    """The word that makes `words` a final click (for the message), or None (always None when approvals
    are bypassed)."""
    if bypass():
        return None
    m = FINAL.search(_read_by_final(words, reading))
    return m.group(0).lower() if m else None


# The words of a control and of the button or link around it (a click on an inner icon reaches it too). What a person
# reads (text, aria-label, title, value) comes first, each one ended by \u0002; then \u0001; then the technical attributes
# (id, name, data-testid) that a person never sees. Run with the control as `this` (CDP Runtime.callFunctionOn).
WORDS_JS = """function () { const els = [this, this.closest('button, [role=button], a, [role=link], input')].filter(Boolean);
  const seen = els.map((e) => [e.innerText, e.getAttribute('aria-label'), e.getAttribute('title'), e.value]
    .map((v) => (v || '') + '\\u0002').join(''));
  const tech = els.map((e) => [e.id, e.getAttribute('name'), e.getAttribute('data-testid')].join(' '));
  return seen.join('') + '\\u0001' + tech.join(' '); }"""

# An explicit save (#148, the user's GO 26/11/2026): a control whose visible text or aria-label is one of these, and nothing
# else, is a reversible save of a field (Malt's « Enregistrer » is `data-testid="profile-edition-section-confirm-button"`).
# Its technical attributes are then not read; its visible words still are (« Enregistrer et payer » stays final).
_SAVE = re.compile(r"(enregistrer( les modifications)?|save( changes)?|sauvegarder|mettre à jour|update)", re.I)


def _is_save(fragment: str) -> bool:
    return bool(_SAVE.fullmatch(re.sub(r"\s+", " ", fragment).strip(" .…:")))


def control_words(raw: str) -> str:
    """What WORDS_JS returned, ready for is_final: camelCase split (« tweetButton » says « tweet »). When the visible
    text or aria-label is an explicit save verb, the technical attributes (id, name, data-testid) are left out (#148).
    A plain string with no separator (a test, an older caller) is read whole, as before."""
    raw = raw or ""
    if "\u0001" in raw:
        seen, tech = raw.split("\u0001", 1)
        fragments = seen.split("\u0002")
        raw = " ".join(fragments) + ("" if any(_is_save(f) for f in fragments) else " " + tech)
    return re.sub(r"([a-z])([A-Z])", r"\1 \2", raw)


def label_refusal(label: str) -> str | None:
    """`admin read --click LABEL`, before any page: the refusal message when the label itself says a final click."""
    word = final_word(label, reading=True)
    if word:
        return (f"« {label} » est le clic final de l'utilisateur (« {word} ») : passe la tâche en a_valider ; "
                "`read --click` sert à ouvrir un onglet ou à déplier avant de lire, jamais à valider")
    return None


def control_refusal(label: str, words: str) -> str | None:
    """`admin read --click LABEL`, once the control is found: the refusal message when ITS words (text, aria-label,
    id, data-testid...) say a final click though the label did not (« Voir plus » on a `buy-now` button)."""
    words = control_words(words)
    word = final_word(words, reading=True)
    if word:
        return (f"« {label} » désigne « {' '.join(dict.fromkeys(words.split()))[:60]} » (« {word} »), un clic final de l'utilisateur : "
                "rien cliqué, passe la tâche en a_valider")
    return None


# ---- the clicks of the click model (`admin jev`, `admin run`) ------------------------------------------------------------
# It presses by itself whatever the goal leads to, so the rule cannot be the one of `admin click`, where an agent names one
# control: among 378 controls it really pressed (01/01/2027), FINAL would have refused article titles, « Valider » on a
# postcode and « Submit » on a search. Here the control's own words must START with the act, and the soft words below are
# judged on what surrounds the control.
_START = (r"^\W*(?:\d+\W+)?(?:(?:yes|oui|ok|save|enregistrer|sauvegarder|accept(?:er)?|agree|confirm(?:er)?|valider|continu(?:e|er))"
          r"\s*(?:,|&|\+|\band\b|\bet\b)\s*)*")   # « Yes, delete », « Save and publish »: the act comes second
_OWN = r"(?:(?:your|my|the|this|an?|la|le|les|ma|mon|mes|votre|vos|ta|ton|cette|cet|ce|une?) |l['’])?"
# the act itself: never pressed, whatever surrounds it
_ACT = re.compile(_START + r"(?:(re)?post(er|ez)?(?! (text|flair))|publish|publi(er|ez)|partag(er|ez)|share|send|envoy(er|ez)|tweet|republier|reply|répondre|"
                  r"comment(er|ez)?|schedule|programm(er|ez)|planifi(er|ez)|buy|acheter|commander|order(?! (by|date|history|status|details|number|summary))|"
                  r"pay(er|ez)?|place " + _OWN + r"(order|bid|offer)|make " + _OWN + r"(offer|payment|donation)|bid|enchérir|faire une offre|"
                  r"(passer|valider|finaliser|confirmer|confirm|complete|finish|finalise|finalize) (et payer|" + _OWN
                  + r"(commande|achat|réservation|paiement|order|purchase|booking|payment|reservation))|"
                  r"mettre en (ligne|vente)|go live|(déposer|mettre) " + _OWN + r"annonce|checkout|add to (cart|basket|bag|trolley)|ajouter au (panier|caddie)|"
                  r"mettre (dans|au) (le |mon )?panier|delete|supprimer|unsubscribe|désabonner|se désabonner|like(?! new)|j'aime|follow|suivre|s'abonner|"
                  r"subscribe|invite|invit(er|ez)|accept\w* (the |l['’]|this )?\s*invit\w*|book|réserver|donate|faire un don|transfer|virer|register|sign ?up|"
                  r"s'inscrire|connect|authori[sz]e|autoriser l)\b", re.I)
# « Post an ad », « Send a message »: opens the form. Pressed, unless it stands next to a text already written. Only these
# verbs, and only « a »: « Publish my ad », « Place your order », « Delete a card » are the act
_OPENS = re.compile(_START + r"(?:post(er)?|publish|publier|send|envoyer|share|partager|schedule|programmer|planifier|book|réserver|invit(e|er)|déposer) (an?|une?)\b", re.I)
# an answer to a form: never pressed, except in a search, a filter, a cookie banner, a delivery place, or on a plain link
_ANSWER = re.compile(_START + r"(?:submit|soumettre|confirm(er|ez)?|accept(er|ez)?|allow|autoriser|remove|retirer)\b", re.I)
# pressed (a postcode, a filter, a step), unless a message, a file, a password or someone's address is written next to it
_STEP = re.compile(_START + r"(?:valid(er|ez)|apply|appliquer|postuler|create|créer)\b", re.I)
_COOKIES = re.compile(r"cookies?|sans accepter|without accepting", re.I)
# a control with no word at all (an arrow, a paper plane): its technical name
_TECH = re.compile(r"\b(send|submit|publish|tweet|buy|pay|checkout|delete|post (button|btn|submit))\b", re.I)

# What surrounds the control, in the order step_word reads it: WORDS_JS, then four yes/no after a \u0003.
STEP_JS = "function () { const words = (" + WORDS_JS + """).call(this);
  const box = this.closest('button, [role=button], a, [role=link], input, [role=tab], [role=checkbox], [role=radio], [role=switch], label') || this;
  const link = this.closest('a[href]'), href = link && (link.getAttribute('href') || '').trim();
  const nav = !!link && link.getAttribute('role') !== 'button' && /^https?:/.test(link.href) && href !== '' && !href.startsWith('#');
  const tick = box.matches('input[type=checkbox], input[type=radio], [role=tab], [role=checkbox], [role=radio], [role=switch], label');
  const scope = this.closest('form, search, [role=search], dialog, [role=dialog], [role=alertdialog], [aria-modal=true]');
  const wrote = 'textarea, [contenteditable=""], [contenteditable=true], [role=textbox], input[type=password], input[type=file], input[type=email], input[type=tel], [autocomplete^=cc-]';
  const search = (e) => e.matches('search, [role=search]') || /search|recherch/i.test([e.getAttribute('action'), e.getAttribute('role')].join(' '));
  const full = (e) => e.getClientRects().length && (e.isContentEditable ? e.innerText : e.value || '').trim() && !(e.closest('form, search, [role=search]') && search(e.closest('form, search, [role=search]')));
  const written = scope ? !search(scope) && !!scope.querySelector(wrote) : [...document.querySelectorAll(wrote)].some(full);   // no form around it: what is written on the page
  let quiet = false;
  if (scope && !written) {
    const how = (scope.getAttribute('method') || '').toLowerCase();
    quiet = search(scope) || (scope.tagName === 'FORM' && (how === 'get' || (!how && scope.hasAttribute('action'))));
  }
  for (let e = this, n = 0; e && n < 6 && e !== document.body && !quiet && !written; e = e.parentElement, n++) {
    const at = [e.id, e.getAttribute('class'), e.getAttribute('aria-label'), e.getAttribute('name'), e.getAttribute('action')].join(' ').replace(/([a-z])([A-Z])/g, '$1 $2');
    if (/(^|[-_\\s])(book|order|checkout|pay|purchase|delete|apply|bid)(ing|ment)?s?([-_\\s]|$)/i.test(at) && !/filter|filtre|facet|cookie|consent/i.test(at)) break;
    quiet = /(^|[-_\\s])(filter|filtre|facet|search|recherch|cookie|consent|location|postal|zip)/i.test(at);
  }
  return words + '\\u0003' + [nav, tick, quiet, written].map((v) => v ? 1 : 0).join(''); }"""


def step_word(raw: str) -> str | None:
    """The words of the control the click model is about to press (what STEP_JS returned) when they are the user's final
    click, else None. Whatever « Finish without asking » says: the caller asks only when it is off."""
    words, _, around = (raw or "").partition("\u0003")
    nav, tick, quiet, written = (c == "1" for c in (around + "0000")[:4])
    if tick:   # a tab, a box to tick: it sends nothing
        return None
    seen, _, tech = words.partition("\u0001")
    said = [re.sub(r"\s+", " ", _DRAFT_STEP.sub(" ", s)).strip() for s in seen.split("\u0002")]
    said = [s for s in dict.fromkeys(said) if re.search(r"\w\w", s)]   # an « x » or an icon is no word
    for s in said:
        if _COOKIES.search(s):
            continue
        if _ACT.search(s):
            if nav and not re.search(r"cart|panier|basket|delete|supprimer|unsubscribe|désabonner", s[:40], re.I):
                continue   # a link to another page (« Sign up », a title that starts with « Buy »)
            if _OPENS.search(s) and not written:
                continue
            return s[:40]
        if (_ANSWER.search(s) and not nav and not quiet) or (_STEP.search(s) and not nav and written):
            return s[:40]
    if not said and not nav and not quiet:
        tech = re.sub(r"[-_\s]+", " ", control_words(tech))
        if _TECH.search(tech) and not _DRAFT_STEP.search(tech):
            return " ".join(dict.fromkeys(tech.split()))[:40]
    return None
