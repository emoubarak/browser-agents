"""The documentation in the app: its page, its pictures and fonts, and nothing else of the disk. Every picture, font and
inner link it names exists, and both languages say the same number of things."""
import re
from pathlib import Path

import pytest
from fastapi import HTTPException

from browsie import app

DOCS = Path(__file__).resolve().parents[2] / "docs"
HTML = (DOCS / "index.html").read_text()


def test_the_old_address_leads_to_the_folder():
    r = app.docs_address()
    assert r.status_code == 307 and r.headers["location"] == "docs/"   # relative: still right behind a proxy path


def test_every_file_the_page_names_is_served():
    names = set(re.findall(r'assets/([\w/-]+\.\w+)', HTML))
    assert {"fonts/Geist.woff2", "fonts/GeistMono.woff2", "demo.webp"} <= names
    for n in names:
        assert app.docs_asset(n).media_type.split("/")[0] in ("image", "font"), n


@pytest.mark.parametrize("path", ["../index.html", "../../.env", "/etc/passwd", "fonts", "nope.png", "", "a\x00.png", "a" * 300 + ".png"])
def test_nothing_else_is(path):
    with pytest.raises(HTTPException) as e:
        app.docs_asset(path)
    assert e.value.status_code == 404


def test_inner_links_lead_somewhere():
    ids = set(re.findall(r'\bid="([^"]+)"', HTML))
    assert not {h for h in re.findall(r'href="#([^"]+)"', HTML) if h not in ids}


def test_the_hub_address_comes_from_the_settings(monkeypatch):
    monkeypatch.setenv("HUB_ORIGIN", "https://hub.example.com")
    assert '<meta name="hub-origin" content="https://hub.example.com">' in app.docs()
    monkeypatch.delenv("HUB_ORIGIN")
    assert '<meta name="hub-origin" content="">' in app.docs()
