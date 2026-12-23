"""captcha.py: the homemade first rung — detect what is on the page a `admin jev --keep` step left open, and drag a
slider. A non-slider captcha is reported, never guessed."""
import io
import json
import types
from types import SimpleNamespace

import pytest

from browser_agents import captcha, cli, media, service


class Answer(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _kept_tab(tmpdb, tmp_path, monkeypatch):
    """A --shared task whose `admin jev --keep` step left tab T7 open in the profile's own browser."""
    monkeypatch.setattr(service, "_slot_free", lambda port: True)
    service._insert(tmpdb, "pro")
    tmpdb.execute("update identities set desired='running', observed='running' where name='pro'")
    tmpdb.commit()
    tid = service.add_task(tmpdb, "pro", "poster", ["linkedin.com"], shared=True)
    monkeypatch.setattr(service, "TABS_DIR", tmp_path / "tabs")
    (tmp_path / "tabs").mkdir()
    (tmp_path / "tabs" / "pro.json").write_text(json.dumps({"T7": tid}))
    monkeypatch.setattr(media.urllib.request, "urlopen",
                        lambda url, timeout=0: Answer(json.dumps([{"id": "T7", "type": "page"}]).encode()))
    return tid


class FakeCDP:
    def __init__(self, *a, **k):
        pass

    def call(self, method, **p):
        return {}

    def close(self):
        pass


def _stub_frames(monkeypatch, worlds={1: "f1"}):
    monkeypatch.setattr("browser_agents.cdp.CDP", FakeCDP)
    monkeypatch.setattr(captcha, "_worlds", lambda c, limit=30: worlds)


def test_detect_reports_no_captcha_when_nothing_is_there(monkeypatch):
    _stub_frames(monkeypatch)
    monkeypatch.setattr(captcha, "_eval", lambda c, ctx, expr: {"kind": "none"})
    assert captcha.detect(1, "T7") == {"kind": "none", "frame": None}


def test_detect_reports_the_kind_and_its_frame(monkeypatch):
    _stub_frames(monkeypatch)
    monkeypatch.setattr(captcha, "_eval", lambda c, ctx, expr: {"kind": "image"})
    assert captcha.detect(1, "T7") == {"kind": "image", "frame": "f1"}


def test_solve_drags_a_slider_and_reports_solved(monkeypatch):
    _stub_frames(monkeypatch)
    drags = []
    state = {"moved": False}

    def fake_eval(c, ctx, expr):
        if "getBoundingClientRect" in expr:
            return None if state["moved"] else {"x": 100, "y": 200, "w": 300, "h": 40, "hx": 110, "hy": 220, "hw": 20}
        return {"kind": "none"} if state["moved"] else {"kind": "slider"}

    def fake_drag(c, x1, y, x2, steps=14):
        state["moved"] = True
        drags.append((x1, y, x2))

    monkeypatch.setattr(captcha, "_eval", fake_eval)
    monkeypatch.setattr(captcha, "_drag", fake_drag)
    monkeypatch.setattr(captcha, "time", types.SimpleNamespace(sleep=lambda s: None))
    out = captcha.solve(1, "T7")
    assert out == {"solved": True, "how": "slider"}
    assert len(drags) == 1
    assert drags[0][2] > drags[0][0]   # dragged rightward, towards the track's end


def test_solve_refuses_when_the_slider_is_still_there_after_two_drags(monkeypatch):
    _stub_frames(monkeypatch)
    drags = []
    monkeypatch.setattr(captcha, "_drag", lambda c, x1, y, x2, steps=14: drags.append((x1, y, x2)))
    monkeypatch.setattr(captcha, "time", types.SimpleNamespace(sleep=lambda s: None))
    monkeypatch.setattr(captcha, "_eval",
                        lambda c, ctx, expr: {"x": 100, "y": 200, "w": 300, "h": 40, "hx": 110, "hy": 220, "hw": 20}
                        if "getBoundingClientRect" in expr else {"kind": "slider"})
    with pytest.raises(captcha.MediaError, match="still on screen"):
        captcha.solve(1, "T7")
    assert len(drags) == 2


def test_solve_refuses_a_captcha_that_is_not_a_slider(monkeypatch):
    _stub_frames(monkeypatch)
    monkeypatch.setattr(captcha, "_eval",
                        lambda c, ctx, expr: None if "getBoundingClientRect" in expr else {"kind": "image"})
    with pytest.raises(captcha.MediaError, match="no slider captcha"):
        captcha.solve(1, "T7")


def test_captcha_command_reports_and_exits_1_for_a_non_slider_captcha(tmpdb, tmp_path, monkeypatch, capsys):
    tid = _kept_tab(tmpdb, tmp_path, monkeypatch)
    monkeypatch.setattr(captcha, "detect", lambda p, target: {"kind": "image", "frame": "f1"})
    with pytest.raises(SystemExit) as exc:
        cli.cmd_captcha(SimpleNamespace(id=tid))
    assert exc.value.code == 1
    out = json.loads(capsys.readouterr().out)
    assert out["kind"] == "image" and out["solved"] is False


def test_captcha_command_reports_none(tmpdb, tmp_path, monkeypatch, capsys):
    tid = _kept_tab(tmpdb, tmp_path, monkeypatch)
    monkeypatch.setattr(captcha, "detect", lambda p, target: {"kind": "none", "frame": None})
    cli.cmd_captcha(SimpleNamespace(id=tid))
    out = json.loads(capsys.readouterr().out)
    assert out == {"kind": "none", "solved": False}


def test_captcha_command_drags_a_slider(tmpdb, tmp_path, monkeypatch, capsys):
    tid = _kept_tab(tmpdb, tmp_path, monkeypatch)
    monkeypatch.setattr(captcha, "detect", lambda p, target: {"kind": "slider", "frame": "f1"})
    monkeypatch.setattr(captcha, "solve", lambda p, target: {"solved": True, "how": "slider"})
    cli.cmd_captcha(SimpleNamespace(id=tid))
    out = json.loads(capsys.readouterr().out)
    assert out["solved"] is True and out["how"] == "slider" and "ms" in out
