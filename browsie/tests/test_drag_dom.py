"""`admin drag` (drag.py) on a real DOM (headless Chrome, the real CDP path): pages/sortable.html holds a list that follows the
pointer, as LinkedIn's skills (#183), and a board in native HTML5 drag and drop."""
import time
from pathlib import Path

import pytest

from browsie import drag as D
from browsie.cdp import CDP
from browsie.media import MediaError
from test_select_dom import chrome  # noqa: F401  (the headless Chrome fixture)

PAGE = (Path(__file__).parent / "pages" / "sortable.html").as_uri()


@pytest.fixture
def page(chrome):  # noqa: F811
    port, target = chrome
    c = CDP(port, timeout=20, target=target)
    c.call("Page.enable")
    c.call("Emulation.setDeviceMetricsOverride", width=900, height=600, deviceScaleFactor=1, mobile=False)
    c.call("Page.navigate", url=PAGE)
    time.sleep(0.6)

    def js(expr):
        r = c.call("Runtime.evaluate", expression=expr, returnByValue=True)
        assert not r.get("exceptionDetails"), r
        return r["result"].get("value")

    js("document.title")
    yield lambda item, to, **k: D.drag(port, target, item, to, **k), js
    c.close()


def rows(js, sel):
    return js(f"[...document.querySelectorAll('{sel}')].map((e) => e.innerText.split('\\n')[0].replace('::', '').trim())")


def moved(i, k, n=40):
    names = [f"Skill {x + 1}" for x in range(n)]
    names.insert(k, names.pop(i))
    return names


@pytest.mark.parametrize("item,to,after,i,k", [
    ("Skill 35", "#1", False, 34, 0),            # LinkedIn's case: from far below the fold to the top
    ("Skill 2", "Skill 30", False, 1, 28),       # down: just before the target
    ("Skill 2", "Skill 30", True, 1, 29),
    ("Skill 20", "Skill 10", True, 19, 10),      # up, just after
    ("Skill 4", "Skill 3", False, 3, 2),         # its neighbour
    ("Skill 1", "#40", False, 0, 39),
])
def test_a_long_list_in_a_dialog(page, item, to, after, i, k):
    drag, js = page
    js("openDialog()")
    out = drag(item, to, after=after)
    assert (out["from"], out["to"], out["of"], out["how"]) == (i + 1, k + 1, 40, "mouse")
    assert rows(js, "#skills li") == moved(i, k) and js("drops.length") == 1


def test_the_hand_off_still_drags(page, monkeypatch):
    monkeypatch.setenv("HUMAN_INPUT", "0")
    drag, js = page
    js("openDialog()")
    drag("Skill 12", "#2")
    assert rows(js, "#skills li") == moved(11, 1)


def test_already_there_and_dry_run_change_nothing(page):
    drag, js = page
    js("openDialog()")
    assert drag("Skill 5", "#5")["already"]
    assert drag("Skill 5", "Skill 6")["already"]
    out = drag("Skill 30", "#2", dry_run=True)
    assert out["would_go_to"] == 2 and out["gap_seen"] and not out["dropped"] and out["now"] == 30
    assert rows(js, "#skills li") == moved(0, 0) and js("drops.length") == 0
    assert drag("Skill 30", "#2")["to"] == 2   # the page is not left with a button held


def test_native_drag_in_a_column_to_another_and_onto_a_zone(page):
    drag, js = page
    out = drag("Gamma", "Alpha")
    assert out["how"] == "native" and rows(js, "#todo .card") == ["Gamma", "Alpha", "Beta"]
    drag("Gamma", "Beta", after=True)
    assert rows(js, "#todo .card") == ["Alpha", "Beta", "Gamma"]
    drag("Alpha", "Omega")
    assert rows(js, "#done .card") == ["Delta", "Alpha", "Omega"]
    drag("Beta", "Omega", after=True)
    assert rows(js, "#done .card") == ["Delta", "Alpha", "Omega", "Beta"]
    assert drag("Delta", "Archive box")["onto"] == "Archive box" and rows(js, "#empty .card") == ["Delta"]
    assert js("ends") == 5 and js("drops.length") == 5   # each drag ended for the page too
    drag("Alpha", "Beta", dry_run=True)
    assert js("drops.length") == 5


def test_css(page):
    drag, js = page
    drag("#todo .card:nth-child(3)", "#1", css=True)
    assert rows(js, "#todo .card") == ["Gamma", "Alpha", "Beta"]


def test_a_list_that_puts_the_old_order_back_is_a_failure(page):
    drag, js = page
    with pytest.raises(D.DragFailed) as e:
        drag("Blue one", "#1")
    assert e.value.info["to"] == 3 and e.value.info["order"][0] == "Red one"


def test_a_wrong_place_is_never_dropped(page):
    drag, js = page
    with pytest.raises(D.DragFailed, match="not dropped"):
        drag("North", "#2")
    assert js("drops.length") == 0 and rows(js, "#skew li") == ["North", "East", "South", "West", "Centre"]


@pytest.mark.parametrize("item,to,says", [
    ("Nobody", "#1", "no item"), ("Alpha", "Nowhere", "no target"), ("Alpha", "#9", "no place"), ("Alpha", "Alpha", "same"),
    ("one", "#1", "items match"), ("Alpha", "Delete", "clic final"),
])
def test_refusals_touch_nothing(page, item, to, says):
    drag, js = page
    with pytest.raises(MediaError, match=says):
        drag(item, to)
    assert js("drops.length") == 0


def test_a_row_named_with_a_final_word_is_a_place_not_a_click(page):
    drag, js = page
    js("document.querySelectorAll('#todo .card')[0].textContent = 'Delete'")
    drag("Gamma", "Delete")
    assert rows(js, "#todo .card") == ["Gamma", "Delete", "Beta"]


def test_with_approvals_bypassed_a_final_zone_takes_the_drop(page, monkeypatch):
    monkeypatch.setenv("BYPASS_APPROVALS", "1")
    drag, js = page
    drag("Alpha", "Delete")
    assert js("drops.length") == 1
