"""The model picker's search field (`.picker-search`) must match the other form inputs and stay easy to tap on phones."""
import re
from pathlib import Path

CSS = (Path(__file__).resolve().parents[1] / "browsie/browsie/static/ui.css").read_text()


def rules(text):
    out = []
    for sel_part, body in re.findall(r"([^{}]+)\{([^{}]*)\}", text):
        decls = {}
        for decl in body.split(";"):
            if ":" in decl:
                prop, val = decl.split(":", 1)
                decls[prop.strip().lower()] = val.strip()
        for sel in sel_part.split(","):
            out.append((sel.strip(), decls))
    return out


def px(decls, prop):
    m = re.search(r"(\d+(?:\.\d+)?)px", decls.get(prop, ""))
    return float(m.group(1)) if m else None


def coarse_block(css):
    i = css.find("@media (pointer:")
    assert i >= 0, "ui.css has no coarse-pointer block"
    start = css.index("{", i)
    depth = 0
    for j in range(start, len(css)):
        if css[j] == "{":
            depth += 1
        elif css[j] == "}":
            depth -= 1
            if depth == 0:
                return css[start + 1:j]
    raise AssertionError("unclosed @media block")


def test_picker_search_matches_form_input_height_and_text():
    found = [(s, d) for s, d in rules(CSS) if s == ".picker-search" and "height" in d]
    assert found, ".picker-search rule not found"
    height = px(found[0][1], "height")
    size = px(found[0][1], "font-size")
    assert height is not None and height >= 36, f".picker-search is only {height}px tall"
    assert size is not None and size >= 13, f".picker-search text is only {size}px"


def test_picker_search_is_a_44px_target_on_touch_screens():
    hits = [d for s, d in rules(coarse_block(CSS)) if s == ".picker-search" and "min-height" in d]
    assert hits, ".picker-search has no 44px min-height in @media (pointer: coarse)"
    assert px(hits[0], "min-height") >= 44
