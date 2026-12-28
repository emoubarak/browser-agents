"""jev's observation after an action waits while the page offers nothing to use (#58), offline: `bin/upstream_check.py`'s
top level is stdlib only, so the decision and the wait loop run here without the jev-ultrafast package."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("upstream_check_pure", ROOT / "bin" / "upstream_check.py")
upstream = importlib.util.module_from_spec(spec)
spec.loader.exec_module(upstream)


def page(*labels, kinds=None, covered=0):
    actions = [{"id": f"e{i}", "kind": (kinds or {}).get(label, "click"), "label": label} for i, label in enumerate(labels)]
    actions += [{"id": "scroll_down", "kind": "scroll", "label": "Scroll down"}, {"id": "wait", "kind": "wait", "label": "Wait"}]
    return {"actions": actions, "covered_actions": covered}


def test_a_window_with_only_its_close_is_in_the_way():
    """amazon.fr's address window, the moment after it opens: its title and « Close », the fields not there yet."""
    assert upstream.in_the_way(page("Close"))
    assert upstream.in_the_way(page("Fermer", "×"))
    assert upstream.in_the_way(page("Close‌"))
    # the mask of a window that was just closed is still over the page: everything under it is skipped
    assert upstream.in_the_way(page(covered=14))


def test_a_page_with_something_to_use_is_never_waited_for():
    assert not upstream.in_the_way(page("Close", "ou entrez un code postal"))
    assert not upstream.in_the_way(page("Votre adresse de livraison", covered=3))
    assert not upstream.in_the_way(page("Zip", kinds={"Zip": "fill"}))
    assert not upstream.in_the_way(page("Country", kinds={"Country": "select"}))
    # a plain page with nothing to click is not blocked by anything: no wait, whatever the step before
    assert not upstream.in_the_way(page())


class Clock:
    def __init__(self):
        self.now, self.slept = 0.0, []

    def sleep(self, s):
        self.slept.append(s)
        self.now += s

    def __call__(self):
        return self.now


def test_the_wait_ends_as_soon_as_the_page_has_something_to_use():
    clock, looks = Clock(), []
    arrivals = [page("Close"), page("Close", "Actualiser")]

    def look():
        looks.append(clock.now)
        return arrivals.pop(0)
    got = upstream.wait_for_controls(page("Close"), look, sleep=clock.sleep, clock=clock)
    assert [a["label"] for a in got["actions"][:2]] == ["Close", "Actualiser"]
    assert looks == [0.25, 0.5]


def test_the_wait_never_goes_past_its_limit_and_gives_the_last_page():
    clock = Clock()
    got = upstream.wait_for_controls(page("Close"), lambda: page("Close"), sleep=clock.sleep, clock=clock, limit=1.0)
    assert clock.now == 1.0 and upstream.in_the_way(got)


def test_a_page_with_nothing_in_the_way_costs_no_look():
    clock, looks = Clock(), []
    got = upstream.wait_for_controls(page("Acheter"), lambda: looks.append(1), sleep=clock.sleep, clock=clock)
    assert looks == [] and clock.slept == [] and got["actions"][0]["label"] == "Acheter"


def test_a_failed_look_ends_the_wait_with_the_page_already_held():
    clock = Clock()

    def look():
        raise RuntimeError("page changed under the look")
    first = page("Close")
    assert upstream.wait_for_controls(first, look, sleep=clock.sleep, clock=clock) is first


def test_the_page_handed_back_after_a_wait_is_the_one_with_its_screenshot():
    clock = Clock()
    arrivals = [page("Close", "Actualiser")]
    shot = {**page("Close", "Actualiser"), "screenshot": "jpeg"}
    got = upstream.wait_for_controls(page("Close"), lambda: arrivals.pop(0), lambda: shot, sleep=clock.sleep, clock=clock)
    assert got is shot
    waited_for_nothing = upstream.wait_for_controls(page("Close", "Actualiser"), lambda: None, lambda: shot, sleep=clock.sleep, clock=clock)
    assert waited_for_nothing is not shot   # no look was needed: the first observation stands


# ---- a page the observer sees empty, because its content is aria-hidden behind a window that has just closed (#58) ------

def hidden_page(**kw):
    """What the model was offered on amazon.fr after « Actualiser »: no text, no control but « Scroll down » and « Wait »,
    while text was on screen under an aria-hidden mark."""
    return {**page(), "text": "", "hidden_text": 200, **kw}


def test_a_page_hidden_from_the_observer_is_in_the_way():
    assert upstream.hides_page(hidden_page()) and upstream.in_the_way(hidden_page())
    assert not upstream.hides_page({**hidden_page(), "text": "Livraison à 19,51 €"})        # something is shown: not empty
    assert not upstream.hides_page({**hidden_page(), "hidden_text": 0})                    # nothing hidden: a plain empty page
    assert not upstream.hides_page({**hidden_page(), "actions": page("Acheter")["actions"]})  # a control to use
    assert not upstream.in_the_way(page())                                                 # a blank page without hidden text


def test_a_hidden_page_is_waited_for_longer_than_a_window_that_fills():
    clock, looks = Clock(), []
    arrivals = [hidden_page()] * 9 + [page("Acheter")]   # back after 2.5 s

    def look():
        looks.append(clock.now)
        return arrivals.pop(0)
    got = upstream.wait_for_controls(hidden_page(), look, sleep=clock.sleep, clock=clock)
    assert got["actions"][0]["label"] == "Acheter" and clock.now == 2.5                    # past the 2 s of a covered page
    clock = Clock()
    stuck = upstream.wait_for_controls(hidden_page(), lambda: hidden_page(), sleep=clock.sleep, clock=clock)
    assert clock.now == upstream.HIDDEN_SETTLE_S and upstream.hides_page(stuck)              # and never forever
    clock = Clock()
    upstream.wait_for_controls(page("Close"), lambda: page("Close"), sleep=clock.sleep, clock=clock)
    assert clock.now == upstream.SETTLE_S                                                   # a covered page keeps its 2 s


def marker(text="", controls="window", url="u"):
    """browser_snapshot.js's marker: [timeOrigin, href, scrollX, scrollY, innerWidth, innerHeight, title, TEXT, controls, page_key]."""
    return [1, url, 0, 0, 1120, 780, "t", text, controls, "k"]


def test_an_action_that_changed_nothing_when_looked_at_but_did_later_is_corrected():
    """« Actualiser » is recorded with page_changed False (the window closes a moment after the look), and the model, told its
    last action did nothing, waited, retried and reopened the window it had used."""
    history = [{"action": "Actualiser", "kind": "click", "page_changed": False, "_pre": marker(controls="window open")}]
    assert upstream.refresh_changed(history, {"marker": marker(controls="page back")}) is True
    assert history[0]["page_changed"] is True
    again = [{"action": "Close", "kind": "click", "page_changed": False, "_pre": marker()}]
    assert upstream.refresh_changed(again, {"marker": marker()}) is False and again[0]["page_changed"] is False   # still the same page
    assert upstream.refresh_changed([{"kind": "wait", "page_changed": False, "_pre": marker()}], {"marker": marker(controls="x")}) is False
    assert upstream.refresh_changed([{"kind": "click", "page_changed": False}], {"marker": marker(controls="x")}) is False   # page unknown
    assert upstream.refresh_changed([{"kind": "click", "page_changed": False, "_pre": marker()}], {}) is False
    assert upstream.refresh_changed([], {"marker": marker()}) is False


def test_a_ticking_clock_does_not_turn_dead_clicks_into_progress():
    """A page whose free text changes on its own: three dead clicks on it still end upstream's stop, because the correction
    ignores the text like `settled` does (the review of d9f2297)."""
    history = [{"action": "Go", "kind": "click", "page_changed": False, "_pre": marker(text="12:00:01")}]
    assert upstream.refresh_changed(history, {"marker": marker(text="12:00:07")}) is False and history[0]["page_changed"] is False


# ---- a click whose page has not answered yet: YouTube's account menu fetches its items first (#131) -----------------------

def test_a_click_not_answered_yet_is_looked_at_again_until_the_page_changes():
    """jev looked 50 ms after the click on « Menu du compte »: no menu yet, the model clicked again and closed it (4 times)."""
    clock, looks = Clock(), []
    arrivals = [{"marker": marker(controls="avatar")}, {"marker": marker(controls="avatar + menu")}]

    def look():
        looks.append(clock.now)
        return arrivals.pop(0)
    got = upstream.wait_for_change({"marker": marker(controls="avatar")}, marker(controls="avatar"), look,
                                   sleep=clock.sleep, clock=clock)
    assert got["marker"][8] == "avatar + menu" and looks == [0.25, 0.5]


def test_a_click_that_does_nothing_costs_the_limit_and_no_more():
    clock = Clock()
    got = upstream.wait_for_change({"marker": marker()}, marker(), lambda: {"marker": marker()}, sleep=clock.sleep, clock=clock)
    assert clock.now == upstream.CLICK_SETTLE_S and got["marker"] == marker()


def test_a_page_that_already_answered_or_is_unknown_costs_no_look():
    clock, looks = Clock(), []
    changed = {"marker": marker(controls="menu")}
    assert upstream.wait_for_change(changed, marker(), lambda: looks.append(1), sleep=clock.sleep, clock=clock) is changed
    assert upstream.wait_for_change({}, marker(), lambda: looks.append(1), sleep=clock.sleep, clock=clock) == {}
    assert looks == [] and clock.slept == []


def test_a_click_that_only_writes_a_message_has_answered():
    """Any change ends the wait, the text included: a click whose answer is a message costs no extra look, and a page whose
    clock ticks is not waited for (as before the wait existed)."""
    clock, looks = Clock(), []
    got = upstream.wait_for_change({"marker": marker(text="Enregistré")}, marker(), lambda: looks.append(1),
                                   sleep=clock.sleep, clock=clock)
    assert got["marker"][7] == "Enregistré" and looks == [] and clock.slept == []


def test_a_failed_look_ends_the_click_wait_and_the_screenshot_look_comes_last():
    clock = Clock()
    first = {"marker": marker()}

    def look():
        raise RuntimeError("Document is navigating")
    assert upstream.wait_for_change(first, marker(), look, sleep=clock.sleep, clock=clock) is first
    shot = {"marker": marker(controls="menu"), "screenshot": "jpeg"}
    got = upstream.wait_for_change(first, marker(), lambda: {"marker": marker(controls="menu")}, lambda: shot,
                                   sleep=clock.sleep, clock=clock)
    assert got is shot
