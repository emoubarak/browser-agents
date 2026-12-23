"""Test d'acceptation de #77 (écrit par Claude, protégé) : une adresse sans site ne réserve ni ne note aucun tour."""
import sqlite3
import pytest
from browser_agents.service import has_site

SANS_SITE = ["data:text/html,<h1>x</h1>", "about:blank", "file:///tmp/x.html", "blob:https://a.example/1234",
             "chrome://settings", "javascript:void(0)"]


def _lignes(db):
    if not db.exists():
        return []
    with sqlite3.connect(db) as c:
        try:
            return [r[0] for r in c.execute("select domain from site_visits")]
        except sqlite3.OperationalError:
            return []


@pytest.mark.parametrize("url", SANS_SITE)
def test_sans_site_rien_ecrit(attach, tmp_path, monkeypatch, url):
    db = tmp_path / "shared.db"
    monkeypatch.setattr(attach, "DB_PATH", db)
    attach.mark_visit(url)
    assert attach.pace(url, (5, 6)) == 0.0
    attach.mark_visit(url, egress="px:1")
    assert attach.pace(url, (5, 6), egress="px:1") == 0.0
    assert _lignes(db) == []


def test_un_vrai_site_est_encore_note(attach, tmp_path, monkeypatch):
    db = tmp_path / "shared.db"
    monkeypatch.setattr(attach, "DB_PATH", db)
    attach.pace("https://www.leboncoin.fr/a", (0, 0))
    attach.mark_visit("https://www.leboncoin.fr/a")
    assert _lignes(db), "un vrai site doit toujours réserver son tour"


@pytest.mark.parametrize("url", SANS_SITE + ["https://www.leboncoin.fr/a", "books.toscrape.com/x", "http://localhost:8090/"])
def test_meme_regle_que_service(attach, url):
    assert attach.has_site(url) == has_site(url)
