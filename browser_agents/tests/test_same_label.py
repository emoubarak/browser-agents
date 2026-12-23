"""Several controls with exactly the same label (issue #15: YouTube Studio's profile page has three « Modifier »).

`admin click` and `admin upload --click` refuse to choose when several candidates carry the label and no option aims
at one, and `--nth N` picks the Nth in page order. The page is a local DOM in headless Chrome; no external site is
touched, same real-CDP fixture as the other DOM tests in this package."""
import pytest

from browser_agents import media
from browser_agents.cdp import CDP
from test_select_dom import chrome  # noqa: F401  (the headless Chrome fixture)


@pytest.fixture
def same_label_page(chrome):
    port, target = chrome
    c = CDP(port, timeout=20, target=target)
    c.call("Page.enable")
    c.call("Runtime.evaluate", expression="""
      window.clicked = [];
      document.body.innerHTML = `
        <section><h2>Photo</h2><button id="photo">Modifier</button></section>
        <section><h2>Banner</h2><button id="banner">Modifier</button></section>
        <section><h2>Watermark</h2><button id="watermark">Modifier</button></section>`;
      document.querySelectorAll('button').forEach((b) => b.addEventListener('click', () => window.clicked.push(b.id)));
    """)
    yield port, target
    c.close()


def _clicked(port, target):
    c = CDP(port, timeout=20, target=target)
    try:
        return c.call("Runtime.evaluate", expression="window.clicked", returnByValue=True)["result"]["value"]
    finally:
        c.close()


def test_click_refuses_to_choose_between_same_labels(same_label_page, monkeypatch):
    port, target = same_label_page
    monkeypatch.setattr(media, "_pace", lambda *a, **k: 0)
    monkeypatch.setattr(media.time, "sleep", lambda s: None)
    with pytest.raises(media.MediaError, match="3 controls “Modifier”") as exc:
        media.click(port, target, "Modifier")
    assert "--near" in str(exc.value) and "--nth" in str(exc.value)
    assert _clicked(port, target) == []


def test_click_nth_picks_the_control_in_page_order(same_label_page, monkeypatch):
    port, target = same_label_page
    monkeypatch.setattr(media, "_pace", lambda *a, **k: 0)
    monkeypatch.setattr(media.time, "sleep", lambda s: None)
    media.click(port, target, "Modifier", nth=2)
    assert _clicked(port, target) == ["banner"]


def test_click_near_picks_the_control_in_the_section_holding_the_text(same_label_page, monkeypatch):
    port, target = same_label_page
    monkeypatch.setattr(media, "_pace", lambda *a, **k: 0)
    monkeypatch.setattr(media.time, "sleep", lambda s: None)
    media.click(port, target, "Modifier", near="Photo")
    assert _clicked(port, target) == ["photo"]


def test_upload_click_refuses_to_choose_between_same_labels(same_label_page, monkeypatch, tmp_path):
    port, target = same_label_page
    monkeypatch.setattr(media, "_pace", lambda *a, **k: 0)
    monkeypatch.setattr(media.time, "sleep", lambda s: None)
    with pytest.raises(media.MediaError, match="3 controls “Modifier”"):
        media.upload(port, target, [str(tmp_path / "avatar.png")], click="Modifier")
    assert _clicked(port, target) == []


def test_upload_click_nth_fills_the_chooser_of_the_nth_control(same_label_page, monkeypatch, tmp_path):
    port, target = same_label_page
    monkeypatch.setattr(media, "_pace", lambda *a, **k: 0)
    monkeypatch.setattr(media.time, "sleep", lambda s: None)
    # each « Modifier » opens a file chooser when pressed (the worker intercepts it: no dialog)
    c = CDP(port, timeout=20, target=target)
    try:
        c.call("Runtime.evaluate", expression="""
          document.querySelectorAll('button').forEach((b) => b.addEventListener('click', () => {
            const i = document.createElement('input'); i.type = 'file'; i.click();
          }));
        """)
    finally:
        c.close()
    avatar = tmp_path / "avatar.png"
    avatar.write_bytes(b"\x89PNG\r\n\x1a\n")
    out = media.upload(port, target, [str(avatar)], click="Modifier", nth=2)
    assert "number 2" in out["how"]
    assert _clicked(port, target) == ["banner"]