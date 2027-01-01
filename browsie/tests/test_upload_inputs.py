"""`admin upload` on a page with several file inputs (#53: Odoo's product picture and its « Attach files » panel, where
the photos landed and nothing said so): the answer names the input used and the others. The page's script runs on a local DOM in headless Chrome, no external
site (without a browser: tests/test_root_upload_inputs.py at the repository's root)."""
import pytest

from browsie import media
from browsie.cdp import CDP
from test_select_dom import chrome  # noqa: F401  (the headless Chrome fixture)


@pytest.fixture
def upload_into(chrome, monkeypatch, tmp_path):  # noqa: F811
    """upload_into(html): the page shows `html`, a photo is uploaded; (answer, ids of the inputs that got it)."""
    port, target = chrome
    monkeypatch.setattr(media, "_pace", lambda *a, **k: 0)
    monkeypatch.setattr(media.time, "sleep", lambda s: None)
    photo = tmp_path / "photo.webp"
    photo.write_bytes(b"RIFF\x04\x00\x00\x00WEBP")

    def run(html):
        c = CDP(port, timeout=20, target=target)
        try:
            c.call("Runtime.evaluate", expression=f"document.body.innerHTML = `{html}`")
            out = media.upload(port, target, [str(photo)])
            filled = c.call("Runtime.evaluate", returnByValue=True, expression="[...document.querySelectorAll("
                            "'input[type=file]')].filter((i) => i.files.length).map((i) => i.id)")["result"]["value"]
        finally:
            c.close()
        return out, filled

    return run


def test_picture_field_and_attachments_panel(upload_into):
    out, filled = upload_into("""
      <div><img alt=""><span><button aria-label="Edit"></button>
        <input id="picture" type="file" accept="image/*" style="display:none"></span></div>
      <aside><span><button>Attach files</button><input id="panel" type="file" style="display:none"></span></aside>""")
    assert filled == ["panel"]
    assert out["input"] == "Attach files" and out["other_inputs"] == ["Edit"]


def test_inputs_named_by_their_label_or_the_text_around_them(upload_into):
    out, filled = upload_into("""
      <div><label for="picture">Product picture</label><input id="picture" type="file" accept="image/*"></div>
      <div>Attachments <input id="panel" type="file" accept="image/*"></div>""")
    assert filled == ["panel"]
    assert out["input"] == "Attachments" and out["other_inputs"] == ["Product picture"]


def test_one_input_takes_the_files_nothing_is_added(upload_into):
    out, filled = upload_into("""
      <input id="picture" type="file" accept="image/*">
      <input id="sheet" type="file" accept=".pdf">""")
    assert filled == ["picture"]
    assert set(out) == {"files", "how", "url"}
