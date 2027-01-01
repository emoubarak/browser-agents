"""#60: `admin read --click` shares the final-click rule of `admin click` (final_words.py: one list, one rule), instead of
pressing any button whose text matches. Offline: the page-side half (which element is pressed) is in test_attach.py,
and was replayed on a real browser with a local page (see the ticket)."""
from types import SimpleNamespace

import pytest

from browsie import cli, final_words, media

# what `admin click` refuses (test_media.py), plus the carts and orders the ticket names
LABELS = ["Post", "Publier", "Envoyer", "Send now", "Acheter", "Acheter maintenant", "Buy now", "Commander", "Payer",
          "Supprimer", "Submit", "Confirmer", "Partager", "Repost", "Reply", "Répondre", "Comment", "Commenter",
          "Schedule", "Programmer", "Like", "J'aime", "Follow", "Suivre", "S'abonner", "Invite", "Postuler", "Accepter",
          "Ajouter au panier", "Add to cart", "Add to basket", "Add to bag", "Mettre dans le panier", "Ajouter au caddie",
          "Passer commande", "Passer la commande", "Checkout", "Place your order"]


@pytest.mark.parametrize("label", LABELS)
def test_read_click_refuses_every_label_that_admin_click_refuses(label):
    assert media.is_final(label)   # admin click
    assert final_words.label_refusal(label)   # admin read --click
    with pytest.raises(media.MediaError, match="clic final"):
        media.click(1, "t", label)


def test_there_is_one_list_and_one_rule():
    assert media.FINAL is final_words.FINAL and media.is_final is final_words.is_final
    assert media._WORDS == final_words.WORDS_JS   # the words of a control are read by the same script


def test_the_message_says_what_to_do_and_which_word():
    why = final_words.label_refusal("Acheter maintenant")
    assert "clic final" in why and "a_valider" in why and "« acheter »" in why


@pytest.mark.parametrize("label", ["Voir plus", "Fiche technique", "Caractéristiques", "Avis", "Lire la suite", "Afficher plus",
                                   "Livraison et paiement", "Paiement", "Ajouter", "Add post"])
def test_what_a_read_opens_stays_pressable(label):
    assert final_words.label_refusal(label) is None


def test_a_comments_tab_is_read_not_sent():
    """The browsie skill reads TikTok's comments with `read --click "Commentaires"`: the plural noun names a tab. Only
    for a read; `admin click` keeps refusing it, and the singular and the verbs stay final everywhere."""
    for ok in ("Commentaires", "Comments", "Voir les commentaires", "Commentaires 12"):
        assert final_words.label_refusal(ok) is None, ok
    for no in ("Commentaire", "Comment", "Commenter", "Post comments", "Publier un commentaire", "Répondre aux commentaires"):
        assert final_words.label_refusal(no), no
    assert media.is_final("Commentaires")


@pytest.mark.parametrize("label, words", [
    ("Voir plus", "Voir plus buy-now"),                    # data-testid says it
    ("Détails", "Détails Ajouter au panier"),               # aria-label says it
    ("Suite", "Suite  submit-order"),                        # id says it
    ("Voir plus", "Voir plus Supprimer le compte"),
])
def test_a_control_whose_own_words_say_a_final_click_is_refused(label, words):
    why = final_words.control_refusal(label, words)
    assert why and "rien cliqué" in why and "a_valider" in why


def test_the_control_words_are_split_like_admin_click_does():
    assert final_words.control_refusal("Suite", "Suite tweetButton")   # « tweetButton » says « tweet »
    assert final_words.control_refusal("Commentaires", "Commentaires tab-comments tabComments") is None
    assert final_words.control_refusal("Fiche technique", "Fiche technique") is None


def test_read_refuses_before_the_worker_starts(monkeypatch):
    """`admin read N URL --click Acheter` stops at the command line: no worker is prepared, no page loaded."""
    def never(*a, **k):
        raise AssertionError("the worker was prepared for a refused click")
    monkeypatch.setattr(cli, "_prepare", never)
    monkeypatch.setattr(cli.db, "connect", lambda: None)
    monkeypatch.setattr(cli.runtime, "finishes", lambda con, tid: False)   # the task's own choice: it asks first
    monkeypatch.setattr(cli, "get_task", never)
    a = SimpleNamespace(id=1, urls=["data:text/html,x"], click=["Voir plus", "Acheter"], links=None, pause="6-11", out=None,
                        scroll=0, text_chars=3000, link_cards=False, images=False, page_data=False, cached=0)
    with pytest.raises(SystemExit) as stop:
        cli.cmd_read(a)
    assert "« Acheter » est le clic final de l'utilisateur" in str(stop.value) and "a_valider" in str(stop.value)


# ---- #148: an explicit save is not made final by its technical attributes (the user's GO, 26/11/2026) -----------------------

def _raw(visible, tech=""):
    """What WORDS_JS returns: the visible fragments each ended by \\u0002, then \\u0001, then id / name / data-testid."""
    return "".join(f"{v}\u0002" for v in visible) + "\u0001" + tech


@pytest.mark.parametrize("visible", [["Enregistrer"], ["Save"], ["Sauvegarder"], ["Mettre à jour"], ["Update"],
                                     ["Save changes"], ["Enregistrer les modifications"], ["", "Enregistrer", "", ""],
                                     ["", "Save", "", ""]])
def test_a_save_verb_is_not_made_final_by_its_data_testid(visible):
    """Malt's « Enregistrer » carries data-testid profile-edition-section-confirm-button (task 1263)."""
    raw = _raw(visible + visible, "profile-edition-section-confirm-button submit-form")
    assert final_words.control_refusal("Enregistrer", raw) is None
    assert not media.is_final(final_words.control_words(raw))


def test_the_malt_case_is_allowed_and_a_neutral_label_on_a_buy_button_is_not():
    malt = _raw(["Enregistrer", "", "", "", "Enregistrer", "", "", ""],
                "profile-edition-section-confirm-button profile-edition-section-confirm-button")
    assert final_words.control_refusal("Enregistrer", malt) is None
    neutral = _raw(["Voir plus", "", "", ""], "buy-now")
    assert final_words.control_refusal("Voir plus", neutral)
    assert final_words.control_refusal("Voir plus", _raw([], "buy-now"))   # no visible text at all: as before


@pytest.mark.parametrize("visible", [["Publier"], ["Payer"], ["Envoyer"], ["Supprimer"], ["Enregistrer et payer"],
                                     ["Enregistrer et publier"], ["Save and send"], ["Enregistrer", "Supprimer le profil"]])
def test_a_visible_final_word_stays_final_even_next_to_a_save(visible):
    assert final_words.control_refusal("x", _raw(visible, "profile-edition-section-confirm-button"))


def test_only_a_save_that_is_the_whole_label_counts():
    """« Save 20% » on a checkout button is a promotion, not a save: its data-testid is still read."""
    assert final_words.control_refusal("Save 20%", _raw(["Save 20%"], "checkout-button"))
    assert final_words.control_refusal("Enregistrer", _raw(["Enregistrer"], "confirm")) is None


def test_a_plain_string_without_separators_is_read_whole_as_before():
    assert final_words.control_refusal("Enregistrer", "Enregistrer profile-edition-section-confirm-button")


def test_words_js_builds_the_separated_string():
    """The real script, run in node on a stub of the two elements (control and its button)."""
    import shutil, subprocess
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    js = ("const mk = (t, aria, id, testid) => ({innerText: t, value: undefined, id, "
          "getAttribute: (k) => ({'aria-label': aria, title: null, name: null, 'data-testid': testid})[k] ?? null});"
          "const btn = mk('Enregistrer', null, '', 'profile-edition-section-confirm-button');"
          "const inner = Object.assign(mk('Enregistrer', null, '', null), {closest: () => btn});"
          f"console.log(JSON.stringify(({final_words.WORDS_JS}).call(inner)));")
    out = subprocess.run([node, "-e", js], capture_output=True, text=True, check=True).stdout
    raw = __import__("json").loads(out)
    assert "\u0001" in raw and raw.index("Enregistrer") < raw.index("\u0001") < raw.index("confirm")
    assert final_words.control_refusal("Enregistrer", raw) is None


@pytest.mark.parametrize("label", ["Reorder portfolio", "Reorder", "reorder", "Re-order portfolio", "Reorder items"])
def test_reorder_is_not_a_final_click(label):
    """#150: Upwork's « Reorder portfolio » opens the reorder window, nothing is published."""
    assert not final_words.is_final(label)
    assert final_words.final_word(label) is None
    assert final_words.control_refusal(label, label) is None
    assert final_words.control_refusal(label, _raw([label, "", "", ""], "reorder-button")) is None


@pytest.mark.parametrize("label", ["Place order", "Order now", "Commander", "Order", "Pre-order", "Passer commande",
                                   "Reorder and pay", "Reorder and publish"])
def test_a_purchase_order_stays_final(label):
    assert final_words.is_final(label)
