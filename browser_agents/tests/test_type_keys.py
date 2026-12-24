"""`admin type --keys`: every character as a real key press, whatever the humanize setting (the hour and minute boxes of
Meta Business Suite's scheduler ignore Input.insertText: « 21 » inserted left « 05:26 », 24/12/2026)."""
import types

import pytest

from browser_agents import cdp, media
from test_type_multiline_chat import ChatPage


@pytest.fixture
def quiet(monkeypatch):
    monkeypatch.setattr(media, "_pace", lambda c, identity=None: 0.0)
    monkeypatch.setattr(media.time, "sleep", lambda s: None)


def hand(enabled):
    pressed = []
    h = types.SimpleNamespace(enabled=lambda: enabled, TYPE_CHARS_MAX=300,
                              keystrokes=lambda t: ((ch, 0) for ch in t),
                              key=lambda cdp_call, session, ch: pressed.append(ch))
    return h, pressed


def test_keys_presses_each_character_even_with_the_hand_off(monkeypatch, quiet):
    page = ChatPage(tag="INPUT")
    h, pressed = hand(False)
    monkeypatch.setattr(cdp, "CDP", lambda *a, **k: page)
    monkeypatch.setattr(media, "humanize", lambda: h)
    media.type_text(1, "t", "21", "heures", keys=True)
    assert pressed == ["2", "1"] and page.inserted == []


def test_without_keys_the_hand_off_inserts(monkeypatch, quiet):
    page = ChatPage(tag="INPUT")
    h, pressed = hand(False)
    monkeypatch.setattr(cdp, "CDP", lambda *a, **k: page)
    monkeypatch.setattr(media, "humanize", lambda: h)
    media.type_text(1, "t", "21", "heures")
    assert pressed == [] and page.inserted == ["21"]


def test_keys_without_the_helper_is_an_error(monkeypatch, quiet):
    page = ChatPage(tag="INPUT")
    monkeypatch.setattr(cdp, "CDP", lambda *a, **k: page)
    monkeypatch.setattr(media, "humanize", lambda: None)
    with pytest.raises(media.MediaError):
        media.type_text(1, "t", "21", "heures", keys=True)
