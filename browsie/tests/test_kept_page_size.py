"""`admin click` reaches the button at the end of a row of a table that scrolls sideways, also when the table draws that
cell only once it is in view (#57; headless Chrome). The kept page's size after jev: tests/test_jev_kept_page.py, at the
root of the repository."""
import time

import pytest

from browsie import media
from browsie.cdp import CDP
from test_wide_table_dom import chrome   # noqa: F401  (the headless Chrome fixture)

# a grid that draws the last cell of a row only once the table has been scrolled to it
GRID = """<!doctype html><html><head><meta charset="utf-8"><title>rows</title><style>
body { margin: 0 } #box { width: 600px; overflow-x: auto } table { width: 1600px; border-collapse: collapse } td { height: 60px }
</style></head><body>
<header><button aria-label="More" onclick="document.title='header'">...</button></header>
<div id="box"><table><tr><td style="width: 1500px">Row X</td><td id="act" style="width: 100px"></td></tr></table></div>
<script>
  const box = document.getElementById('box'), act = document.getElementById('act');
  box.addEventListener('scroll', () => { if (box.scrollLeft + box.clientWidth > act.offsetLeft && !act.firstChild)
    act.innerHTML = '<button class="row" aria-label="More" onclick="document.title=\\'row\\'">...</button>'; });
</script></body></html>"""


@pytest.fixture
def grid(chrome, tmp_path):   # noqa: F811
    port, target = chrome
    (tmp_path / "grid.html").write_text(GRID)
    c = CDP(port, timeout=20, target=target)
    c.call("Page.enable")
    c.call("Page.bringToFront")
    c.call("Page.navigate", url=(tmp_path / "grid.html").as_uri())
    time.sleep(0.8)

    def js(expr):
        return c.call("Runtime.evaluate", expression=expr, returnByValue=True)["result"].get("value")

    yield port, target, js
    c.close()


@pytest.mark.parametrize("label, how", [("More", {"nth": 2}), ("button.row", {"css": True})], ids=["label", "css"])
def test_click_presses_the_button_at_the_end_of_a_sideways_row(grid, label, how):
    port, target, js = grid
    assert js("document.querySelector('button.row')") is None
    media.click(port, target, label, **how)
    assert js("document.title") == "row"


def test_a_label_nobody_carries_leaves_the_table_where_it_was(grid):
    port, target, js = grid
    js("document.getElementById('box').scrollLeft = 100")
    with pytest.raises(media.MediaError, match="no visible button"):
        media.click(port, target, "Nothing of the kind")
    assert js("document.getElementById('box').scrollLeft") == 100
