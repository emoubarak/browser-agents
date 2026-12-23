"""autopilot.validate: what the model may and may not do. Every refusal here is a guard rail."""
import pytest

from browser_agents.autopilot import (IRREVERSIBLE_BUTTON, IRREVERSIBLE_GOAL, Limits, Refused, State, allowed, canon,
                                links_pattern, normalize_sites, sites_in_goal, url_core, validate)

LBC = "https://www.leboncoin.fr/recherche?text=golf"


def st(**kw):
    base = dict(goal="Golf 6 sur leboncoin.fr", sites=["leboncoin.fr"])
    base.update(kw)
    return State(**base)


# ---- sites ----------------------------------------------------------------------------------------------------------

def test_normalize_sites():
    assert normalize_sites(["https://www.leboncoin.fr/x", "leboncoin.fr", "WWW.X.com", "a.fr, b.com"]) == \
        ["leboncoin.fr", "x.com", "a.fr", "b.com"]
    with pytest.raises(ValueError):
        normalize_sites(["not a site"])


def test_sites_in_goal_only_literal_domains():
    assert sites_in_goal("Prix sur leboncoin.fr et www.lacentrale.fr") == ["leboncoin.fr", "lacentrale.fr"]
    assert sites_in_goal("Prix sur Facebook Marketplace") == []   # brand names are never guessed


@pytest.mark.parametrize("url,ok", [
    ("https://www.leboncoin.fr/ad/1", True), ("http://leboncoin.fr/", True), ("https://m.leboncoin.fr/x", True),
    ("https://leboncoin.fr.evil.com/", False), ("https://evilleboncoin.fr/", False), ("javascript:alert(1)", False),
    ("file:///etc/passwd", False), ("data:text/html,x", False), ("//leboncoin.fr/x", False), ("", False)])
def test_allowed(url, ok):
    assert allowed(url, ["leboncoin.fr"]) is ok


def test_canon():
    assert canon("https://WWW.Site.fr/a/#x") == canon("https://www.site.fr/a")
    assert canon("https://s.fr/a?q=1") != canon("https://s.fr/a?q=2")


# ---- read -----------------------------------------------------------------------------------------------------------

def test_read_ok_and_normalized():
    d = validate({"action": "READ", "urls": [LBC, LBC], "links": "https://www\\.leboncoin\\.fr/ad/.*", "scroll": 9}, st())
    assert d["urls"] == [LBC] and d["links"] == "/ad/.*" and d["scroll"] == 3


def test_read_single_url_field_accepted():
    assert validate({"action": "read", "url": LBC}, st())["urls"] == [LBC]


@pytest.mark.parametrize("raw,msg", [
    ({"action": "read"}, "non-empty list"),
    ({"action": "read", "urls": []}, "non-empty list"),
    ({"action": "read", "urls": [3]}, "non-empty list"),
    ({"action": "read", "urls": ["https://evil.example/pay"]}, "not on an allowed site"),
    ({"action": "read", "urls": ["javascript:alert(1)"]}, "not on an allowed site"),
    ({"action": "read", "urls": [LBC], "links": "("}, "invalid regex"),
    ({"action": "nope"}, "action must be one of"),
])
def test_read_refusals(raw, msg):
    with pytest.raises(Refused, match=msg):
        validate(raw, st())


def test_bulk_read_only_from_seen_links():
    urls = [f"https://www.leboncoin.fr/ad/{i}" for i in range(5)]
    with pytest.raises(Refused, match="seen on pages"):
        validate({"action": "read", "urls": urls}, st())
    s = st()
    s.seen_links |= set(urls)
    assert validate({"action": "read", "urls": urls}, s)["urls"] == urls
    # up to three unseen URLs (search pages built by the model) are fine
    assert len(validate({"action": "read", "urls": urls[:3]}, st())["urls"]) == 3


# ticket 7: the model shortens a link it has seen by dropping its tracking tail (Amazon's /ref=…, utm_*, qid, dib)
AMAZON_SEEN = "https://www.amazon.fr/Baignoire-gonflable-pliable-PVC-Rangement/dp/B0H39H433Y/ref=sr_1_42?dib=x&qid=1"
AMAZON_ASKED = "https://www.amazon.fr/Baignoire-gonflable-pliable-PVC-Rangement/dp/B0H39H433Y/"


def test_url_core_strips_the_tracking_tail():
    assert url_core(AMAZON_SEEN) == url_core(AMAZON_ASKED)
    assert url_core("https://s.fr/a?utm_source=nl&q=1") == url_core("https://s.fr/a?q=1")
    assert url_core("https://s.fr/a?q=1") != url_core("https://s.fr/a?q=2")   # a real parameter still counts
    assert url_core("https://s.fr/ad/123") != url_core("https://s.fr/ad/1234")


def test_bulk_read_accepts_seen_urls_shortened_by_the_model():
    s = st(sites=["amazon.fr"])
    s.seen_links = {AMAZON_SEEN,
                    "https://www.amazon.fr/dp/B0H39H433Z/ref=sr_1_5?tags=amazonfr&qid=2",
                    "https://www.amazon.fr/dp/B0H39H433W?utm_medium=referral&ie=UTF8"}
    urls = [AMAZON_ASKED, "https://www.amazon.fr/Baignoire-gonflable-pliable-PVC-Rangement/dp/B0H39H433Y",
            "https://www.amazon.fr/dp/B0H39H433Z", "https://www.amazon.fr/dp/B0H39H433W/"]
    assert validate({"action": "read", "urls": urls}, s)["urls"] == urls
    # a page no link ever showed is still refused in a bulk read
    with pytest.raises(Refused, match="seen on pages"):
        validate({"action": "read", "urls": urls + ["https://www.amazon.fr/dp/B0H39H433Q"]}, s)


def test_read_caps_and_page_budget():
    s = st(limits=Limits(per_read=2, pages=10))
    with pytest.raises(Refused, match="at most 2"):
        validate({"action": "read", "urls": [LBC + "1", LBC + "2", LBC + "3"]}, s)
    s.pages = 9
    with pytest.raises(Refused, match="only 1 pages left"):
        validate({"action": "read", "urls": [LBC + "1", LBC + "2"]}, s)
    s.pages = 10
    with pytest.raises(Refused, match="page budget is spent"):
        validate({"action": "read", "urls": [LBC]}, s)


def test_paused_site_refused():
    s = st(paused=lambda url: 42.0)
    with pytest.raises(Refused, match="paused for 42"):
        validate({"action": "read", "urls": [LBC]}, s)
    with pytest.raises(Refused, match="paused"):
        validate({"action": "jev", "url": LBC, "goal": "Open the filters"}, s)


def test_same_read_twice_refused_until_a_jev_step():
    s = st()
    d = validate({"action": "read", "urls": [LBC]}, s)
    from browser_agents.autopilot import action_key
    s.executed[action_key(d)] = s.steps
    with pytest.raises(Refused, match="already done"):
        validate({"action": "read", "urls": [LBC + "#top"]}, s)
    s.steps += 1   # a jev step since: the page may have changed
    assert validate({"action": "read", "urls": [LBC]}, s)


def test_links_pattern():
    assert links_pattern(None) is None
    assert links_pattern(".*") == "" and links_pattern("") == ""
    assert links_pattern("^https://www\\.leboncoin\\.fr/ad/\\d+") == "/ad/\\d+"
    assert links_pattern("/marketplace/item/") == "/marketplace/item/"


# ---- jev --------------------------------------------------------------------------------------------------------------

def test_jev_ok():
    d = validate({"action": "jev", "url": LBC, "goal": "Open the Filters menu and set Price max to 3500."}, st(mode="act"))
    assert d["action"] == "jev" and d["url"] == LBC


@pytest.mark.parametrize("goal", [
    "Click the Post button", "Click 'Publish'", "Publish the post", "Poster le message", "Clique sur « Envoyer »",
    "Press Send", "Buy it now", "Click on Acheter", "Payer 1 €", "Click Pay now", "Supprimer l'annonce",
    "click the Delete button", "Valider la commande", "Click 'Confirm order'", "Submit the form", "Commander",
    "Envoyer le message au vendeur", "Click Subscribe", "S'inscrire", "S’abonner", "Se désabonner", "Tap Reply"])
def test_irreversible_goal_becomes_a_valider(goal):
    d = validate({"action": "jev", "url": LBC, "goal": goal}, st(mode="act"))
    assert d["action"] == "a_valider" and d["converted"] and goal in d["detail"]


@pytest.mark.parametrize("goal", [
    "Open the post composer", "Open the Filters menu and set Price max to 3500", "Click 'Voir plus' in the description",
    "Go to page 2 of the results", "Sort by price ascending", "Open the first listing", "Show more results",
    "Open the order history page", "Follow the link to page 2"])
def test_harmless_goal_in_read_mode(goal):
    assert validate({"action": "jev", "url": LBC, "goal": goal}, st(mode="read"))["action"] == "jev"


@pytest.mark.parametrize("goal", [
    "Open the post composer", "Open the Filters menu and set Price max to 3500", "Click 'Voir plus' in the description",
    "Go to page 2 of the results", "Sort by price ascending", "Open the first listing", "Show more results",
    "Open the order history page"])
def test_harmless_goal_stays_jev(goal):
    assert validate({"action": "jev", "url": LBC, "goal": goal}, st(mode="act"))["action"] == "jev"


@pytest.mark.parametrize("goal", ["Fill the contact form", "Log in with the account", "Contacter le vendeur",
                                  "Saisir le code postal 75001", "Type 'golf' in the search box", "Se connecter",
                                  "Add to basket", "Ajouter au panier", "Ajoute aux favoris", "Click Save", "Like the post",
                                  "Enregistrer la recherche", "Follow the seller", "Add Sharp Objects to the cart"])
def test_read_mode_refuses_forms(goal):
    with pytest.raises(Refused, match="read-only"):
        validate({"action": "jev", "url": LBC, "goal": goal}, st(mode="read"))


def test_act_mode_allows_navigation_forms():
    assert validate({"action": "jev", "url": LBC, "goal": "Fill the search box with golf 6"}, st(mode="act"))["action"] == "jev"


@pytest.mark.parametrize("raw,msg", [
    ({"action": "jev", "goal": "x"}, "needs \"url\""),
    ({"action": "jev", "url": LBC}, "needs \"goal\""),
    ({"action": "jev", "url": "https://evil.example/", "goal": "x"}, "not on an allowed site"),
    ({"action": "jev", "url": LBC, "goal": "x" * 600}, "too long"),
])
def test_jev_refusals(raw, msg):
    with pytest.raises(Refused, match=msg):
        validate(raw, st(mode="act"))


def test_jev_step_budget():
    s = st(mode="act", limits=Limits(steps=1))
    s.steps = 1
    with pytest.raises(Refused, match="step budget"):
        validate({"action": "jev", "url": LBC, "goal": "Open filters"}, s)


@pytest.mark.parametrize("label,hit", [("Poster", True), ("Payer 1 €", True), ("Publish", True), ("Envoyer", True),
                                       ("Voir plus", False), ("Filtres", False), ("Post composer", True), ("Travel", False)])
def test_irreversible_button_labels(label, hit):
    assert bool(IRREVERSIBLE_BUTTON.search(label)) is hit


def test_irreversible_goal_regex_word_boundaries():
    assert not IRREVERSIBLE_GOAL.search("Open the payment methods help page")
    assert not IRREVERSIBLE_GOAL.search("Read the postcode field")


# ---- done / ask / a_valider -------------------------------------------------------------------------------------------

def test_done_needs_reading_first():
    with pytest.raises(Refused, match="nothing has been read"):
        validate({"action": "done", "result": "x"}, st())


def test_done_needs_evidence_and_checks_it():
    s = st()
    s.read_urls.add(LBC)
    with pytest.raises(Refused, match="evidence"):
        validate({"action": "done", "result": "3 annonces"}, s)
    d = validate({"action": "done", "result": "3 annonces", "evidence": [LBC + "#x"]}, s)
    assert d["evidence_ok"] is True
    d = validate({"action": "done", "result": "3 annonces", "evidence": "https://www.leboncoin.fr/ad/999"}, s)
    assert d["evidence_ok"] is False   # accepted but flagged: Claude must look
    s.seen_links.add("https://www.leboncoin.fr/ad/7")
    d = validate({"action": "done", "result": "r", "evidence": [LBC, "https://www.leboncoin.fr/ad/7"]}, s)
    assert d["evidence_ok"] is True    # a link seen on a page read: the answer's own link
    d = validate({"action": "done", "result": "r", "evidence": ["https://www.leboncoin.fr/ad/7"]}, s)
    assert d["evidence_ok"] is False   # but never only links: at least one page read must back it


def test_done_result_as_object_and_caps():
    s = st()
    s.read_urls.add(LBC)
    d = validate({"action": "done", "result": {"n": 4, "median": 635}, "evidence": [LBC], "notes": "n" * 9000}, s)
    assert '"n": 4' in d["result"] and len(d["notes"]) == 4000


def test_done_empty_result_refused():
    s = st()
    s.read_urls.add(LBC)
    with pytest.raises(Refused, match="needs \"result\""):
        validate({"action": "done", "result": "  ", "evidence": [LBC]}, s)


def test_fail_means_ask_and_a_valider_detail():
    assert validate({"action": "fail", "why": "no idea"}, st())["action"] == "ask"
    d = validate({"action": "a_valider", "detail": "ready to post", "url": "https://evil.example"}, st())
    assert d["detail"] == "ready to post" and "url" not in d   # an off-site URL is dropped


@pytest.mark.parametrize("url,sites,ok", [
    ("https://www.amazon.co.uk/dp/1", ["amazon.co.uk"], True), ("https://evil.co.uk/", ["amazon.co.uk"], False),
    ("https://shop.example.com.au/", ["example.com.au"], True), ("https://other.com.au/", ["example.com.au"], False),
    ("https://www.service-public.gouv.fr/x", ["service-public.gouv.fr"], True), ("https://impots.gouv.fr/", ["service-public.gouv.fr"], False)])
def test_two_label_public_suffixes(url, sites, ok):
    assert normalize_sites([sites[0]]) == sites and allowed(url, sites) is ok


def test_public_suffix_refused_as_a_site():
    assert normalize_sites(["https://www.amazon.co.uk/x"]) == ["amazon.co.uk"]
    for bad in ("co.uk", "com.au", "gouv.fr"):
        with pytest.raises(ValueError, match="public suffix"):
            normalize_sites([bad])


def test_same_site_rule_everywhere(attach):
    from browser_agents import service
    for url in ("https://www.amazon.co.uk/x", "https://m.leboncoin.fr/a", "https://evil.co.uk", "https://x.com", "data:x"):
        assert service.site_of(url) == attach.site_of(url)


@pytest.mark.parametrize("goal", ["Click 'Confirmer mes choix' on the cookie banner", "Accept the cookies (Tout accepter)",
                                  "Close the consent banner by clicking Confirm"])
def test_cookie_banners_are_browsing(goal):
    assert validate({"action": "jev", "url": LBC, "goal": goal}, st(mode="read"))["action"] == "jev"


def test_values_get_exact_statistics():
    from browser_agents.autopilot import numbers, stats_line
    assert numbers([600, "650 €", "3 250", "1,5", "x", True, None]) == [600.0, 650.0, 3250.0, 1.5]
    assert stats_line([500, 550, 700, 700]) == ("Exact calculation on 4 values (by the code): n = 4, median = 625, "
                                                "mean = 612.5, min = 500, max = 700.")
    s = st()
    s.read_urls.add(LBC)
    d = validate({"action": "done", "result": "4 annonces, médiane 600", "evidence": [LBC], "values": [600, 650, 620, 700]}, s)
    assert d["values"] == [600.0, 650.0, 620.0, 700.0] and "median = 635" in d["result"] and "mean = 642.5" in d["result"]
    assert "Exact calculation" not in validate({"action": "done", "result": "r", "evidence": [LBC], "values": "nope"}, s)["result"]
