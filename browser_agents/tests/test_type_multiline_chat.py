"""`admin type` in a chat box where Enter sends (TikTok's DM « Envoyer un message… », Messenger, #26): a text of two
lines used to be sent without any click, because every line break was a plain Enter. The field is detected before
typing (a contenteditable whose placeholder says « message »…, or a role=textbox in a form with a send button) and its
line breaks go as Shift+Enter; elsewhere the plain Enter stays."""
import pytest

from browser_agents import cdp, media


class ChatPage:
    """A page that answers type_text's CDP calls and records the keys and the inserted text. `chat` is what the
    « does Enter send here? » probe answers."""

    def __init__(self, tag="DIV", chat=False):
        self.tag, self.chat = tag, chat
        self.keys, self.inserted = [], []

    def call(self, method, **p):
        if method == "Runtime.evaluate":
            return {"result": {"objectId": "oid1"}}
        if method == "DOM.focus":
            return {}
        if method == "Runtime.callFunctionOn":
            fd = p.get("functionDeclaration", "")
            if "return this.tagName" in fd:
                return {"result": {"value": self.tag}}
            if "document.activeElement" in fd:          # the focus check
                return {"result": {"value": {"ok": True}}}
            if "isContentEditable" in fd and "closest('form')" in fd:   # the « Enter sends » probe
                return {"result": {"value": self.chat}}
            return {"result": {"value": ""}}            # caret to the end, select all…
        if method == "Input.dispatchKeyEvent":
            self.keys.append(dict(p))
            return {}
        if method == "Input.insertText":
            self.inserted.append(p.get("text", ""))
            return {}
        return {}

    def close(self):
        pass


@pytest.fixture
def no_hand(monkeypatch):
    """No pacing, no hand: the test watches the keys, not the rhythm."""
    monkeypatch.setattr(media, "_pace", lambda c, identity=None: 0.0)
    monkeypatch.setattr(media, "humanize", lambda: None)
    monkeypatch.setattr(media.time, "sleep", lambda s: None)


def test_a_chat_box_gets_its_line_breaks_as_shift_enter(monkeypatch, no_hand):
    """TikTok's DM field: Enter sends. Two lines typed there must not send: the Enter between the lines carries Shift."""
    page = ChatPage(chat=True)
    monkeypatch.setattr(cdp, "CDP", lambda *a, **k: page)
    media.type_text(1, "t", "bonsoir\nmerci")
    assert page.inserted == ["bonsoir", "merci"]
    ent = [k for k in page.keys if k.get("code") == "Enter"]
    assert len(ent) == 2                                   # one keyDown, one keyUp, no send
    assert all(k.get("modifiers") == 8 for k in ent)       # 8 = Shift in CDP


def test_a_field_where_enter_does_not_send_keeps_the_plain_enter(monkeypatch, no_hand):
    """The probe says no (a comment box, a composer where Enter only adds a line): the Enter stays plain."""
    page = ChatPage(chat=False)
    monkeypatch.setattr(cdp, "CDP", lambda *a, **k: page)
    media.type_text(1, "t", "première ligne\nseconde ligne")
    assert page.inserted == ["première ligne", "seconde ligne"]
    ent = [k for k in page.keys if k.get("code") == "Enter"]
    assert len(ent) == 2
    assert all(k.get("modifiers", 0) != 8 for k in ent)


def test_one_line_in_a_chat_box_presses_no_enter(monkeypatch, no_hand):
    """A single line never breaks a line, so no Enter at all: nothing can send by itself."""
    page = ChatPage(chat=True)
    monkeypatch.setattr(cdp, "CDP", lambda *a, **k: page)
    media.type_text(1, "t", "une seule ligne")
    assert page.inserted == ["une seule ligne"]
    assert not [k for k in page.keys if k.get("code") == "Enter"]