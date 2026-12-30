"""browsie#17: the History tabs (All, Needs you, Running, Failed, Done, Cancelled) only change the list.

The task list lives in `.feed-scroll`. When a tab has enough rows to scroll, a classic scrollbar takes width from that
box and shrinks it, so the search field, agent selector, tab bar and "Include quiet tests" button move or resize.
A reserved scrollbar gutter keeps the box the same width whether the list overflows or is empty.
"""
import re
from pathlib import Path

CSS = (Path(__file__).resolve().parents[1] / "browsie/browsie/static/ui.css").read_text()


def rules(text):
    out = []
    for sel_part, body in re.findall(r"([^{}]*)\{([^{}]*)\}", text):
        decls = {}
        for decl in body.split(";"):
            if ":" in decl:
                prop, val = decl.split(":", 1)
                decls[prop.strip().lower()] = val.strip()
        for sel in sel_part.split(","):
            out.append((sel.strip(), decls))
    return out


def test_feed_scroll_reserves_the_scrollbar_gutter():
    scroll_rules = [(s, d) for s, d in rules(CSS) if s == ".feed-scroll" and "overflow-y" in d]
    assert scroll_rules, ".feed-scroll rule not found"
    for sel, decls in scroll_rules:
        assert decls.get("overflow-y") == "auto", f"{sel} scrolls vertically"
        assert decls.get("scrollbar-gutter") == "stable", (
            f"{sel} must reserve its scrollbar gutter so tabs with short or empty lists keep the same layout"
        )
