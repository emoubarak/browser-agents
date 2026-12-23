"""`admin click --near` must not choose a control when the neighbouring text is outside every row.

The page is a local DOM in headless Chrome; no external site is touched. The fixture is the same real-CDP
fixture used by the other DOM tests in this package."""
import pytest

from browser_agents import media
from browser_agents.cdp import CDP
from test_select_dom import chrome  # noqa: F401  (the headless Chrome fixture)


@pytest.fixture
def near_page(chrome):
    port, target = chrome
    c = CDP(port, timeout=20, target=target)
    c.call("Page.enable")
    c.call("Runtime.evaluate", expression="""
      window.clicked = [];
      document.body.innerHTML = `
        <div id="portfolio">
          <article><h2>Central Garage</h2><button id="central">More options</button></article>
          <article><h2>Prestige Auto</h2><button id="prestige">More options</button></article>
          <article><h2>ID Advise</h2><button id="advice">More options</button></article>
        </div>
        <section><h2>Other experiences</h2><p>Mon Jouet Montessori</p></section>`;
      document.querySelectorAll('button').forEach((b) => b.addEventListener('click', () => window.clicked.push(b.id)));
    """)
    yield port, target
    c.close()


@pytest.mark.parametrize("css", [False, True])
def test_near_refuses_a_control_when_the_text_is_only_outside_the_list(near_page, css, monkeypatch):
    port, target = near_page
    monkeypatch.setattr(media, "_pace", lambda *a, **k: 0)
    monkeypatch.setattr(media.time, "sleep", lambda s: None)
    with pytest.raises(media.MediaError, match="no visible"):
        media.click(port, target, "button" if css else "More options", css=css, near="Mon Jouet Montessori")
    c = CDP(port, timeout=20, target=target)
    try:
        clicked = c.call("Runtime.evaluate", expression="window.clicked", returnByValue=True)["result"]["value"]
    finally:
        c.close()
    assert clicked == []


@pytest.mark.parametrize("css", [False, True])
def test_near_still_clicks_the_row_holding_the_text(near_page, css, monkeypatch):
    port, target = near_page
    c = CDP(port, timeout=20, target=target)
    try:
        c.call("Runtime.evaluate", expression="document.querySelector('#advice').parentElement.insertAdjacentHTML('beforeend', '<p>Mon Jouet Montessori</p>')")
    finally:
        c.close()
    monkeypatch.setattr(media, "_pace", lambda *a, **k: 0)
    monkeypatch.setattr(media.time, "sleep", lambda s: None)
    out = media.click(port, target, "button" if css else "More options", css=css, near="Mon Jouet Montessori")
    assert out["clicked"] == ("button" if css else "More options")
    c = CDP(port, timeout=20, target=target)
    try:
        clicked = c.call("Runtime.evaluate", expression="window.clicked", returnByValue=True)["result"]["value"]
    finally:
        c.close()
    assert clicked == ["advice"]
