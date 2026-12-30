"""The words of the human's final click, and the one rule that reads them (rule 4 of the browsie skill: the final click
is the user's). Used by `admin click` and `admin upload --click` (media.py) and by `admin read --click` (cli.py, and
bin/browser-attach, which is the one that clicks): one list, one rule, so a word added here is refused everywhere.

Standard library only and nothing run at import: bin/browser-attach loads this file on its own (it never imports media.py,
which pulls in runtime.py and its environment)."""
import os
import re


def bypass() -> bool:
    """« Bypass all approvals » (BYPASS_APPROVALS=1 in Settings, off by default): the user chose to let the agent make
    the final clicks itself, on every site. The rule below then refuses nothing. runtime.bypass_enabled() is the same
    switch with the instance's .env loaded first."""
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
                   r"passer (la )?commande|checkout)\b", re.I)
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
