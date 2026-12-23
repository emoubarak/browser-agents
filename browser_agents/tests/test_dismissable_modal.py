"""#181: a dismissable invitation left over a kept composer is closed before the hand-back."""
import time

import pytest

from browser_agents.cdp import CDP
from test_select_dom import chrome  # noqa: F401  (the local headless Chrome fixture)


@pytest.fixture
def modal_page(attach, chrome, tmp_path, monkeypatch):
    """A local composer, an X-like invitation and a second dialog that must stay open."""
    port, target = chrome
    page = tmp_path / "x-2fa-modal.html"
    page.write_text("""<!doctype html><meta charset="utf-8">
      <div id="composer" role="dialog" aria-modal="true">
        <div id="field" contenteditable="true" aria-label="Post text">draft</div>
      </div>
      <div id="required" role="dialog" aria-modal="true">
        <input aria-label="Name"><button aria-label="Close">×</button>
      </div>
      <div id="invitation" role="dialog" aria-modal="true">
        <h2>Boost your account security</h2>
        <p>Protect your account with two-factor authentication.</p>
        <button id="close-invitation" aria-label="Close">×</button>
        <button>Get started</button>
      </div>
      <script>
        document.getElementById('close-invitation').addEventListener('click', () => {
          document.getElementById('invitation').remove();
        });
      </script>""", encoding="utf-8")
    c = CDP(port, timeout=20, target=target)
    c.call("Page.enable")
    c.call("Page.navigate", url=page.as_uri())
    time.sleep(0.8)

    def js(expr):
        r = c.call("Runtime.evaluate", expression=expr, returnByValue=True)
        assert not r.get("exceptionDetails"), r
        return r["result"].get("value")

    def send(method, session, **params):
        params.pop("session_id", None)
        params.pop("_response_timeout", None)
        return c.call(method, **params)

    monkeypatch.setattr(attach, "cdp_send", send)
    monkeypatch.setattr(attach, "page_url", lambda session: "")
    monkeypatch.setattr(attach.humanize, "pace_action", lambda *a, **k: 0.0)
    yield attach, js
    c.close()


def test_keep_closes_only_the_dismissable_modal_over_the_composer(modal_page):
    attach, js = modal_page
    assert attach.dismiss_modal("tab") is True
    assert js("document.getElementById('invitation') === null")
    assert js("document.getElementById('required') !== null")
    assert js("document.getElementById('field').innerText") == "draft"
