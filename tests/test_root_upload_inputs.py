"""`admin upload` on a page with a picture field and an attachments panel (#53): the answer names the input that got the
files and the others; with one input it is unchanged. No browser: a stand-in for the page's CDP connection (the page's
script itself runs on a real DOM in browsie/tests/test_upload_inputs.py)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "browsie"))

from browsie import media  # noqa: E402


class Page:
    """The page's answers to `upload`. `several` is what its script says when asked for the list of inputs (`true` as
    second argument): None when only one input takes the files."""
    target = "t"

    def __init__(self, several):
        self.several, self.filled = several, []

    def call(self, method, **p):
        if method == "DOM.setFileInputFiles":
            self.filled.append((p["objectId"], p["files"]))
        if method != "Runtime.evaluate":
            return {}
        if p["expression"] == "location.href":
            return {"result": {"value": "https://example.com/product"}}
        if p["expression"].endswith(", true)"):
            return {"result": {"value": self.several}}
        return {"result": {"objectId": "attachments-panel"}}

    def close(self):
        pass


@pytest.fixture
def upload_on(monkeypatch):
    monkeypatch.setattr(media, "_pace", lambda *a, **k: 0)
    monkeypatch.setattr(media.time, "sleep", lambda s: None)

    def run(page):
        monkeypatch.setattr("browsie.cdp.CDP", lambda *a, **k: page)
        return media.upload(1, "t", ["/files/photo.webp"])

    return run


def test_picture_field_and_attachments_panel_are_both_named(upload_on):
    page = Page({"used": "Attach files", "others": ["Product picture"]})
    out = upload_on(page)
    assert page.filled == [("attachments-panel", ["/files/photo.webp"])]
    assert out.get("input") == "Attach files"
    assert out.get("other_inputs") == ["Product picture"]
    assert "--click" in out["note"]


def test_one_input_the_answer_is_unchanged(upload_on):
    assert set(upload_on(Page(None))) == {"files", "how", "url"}
