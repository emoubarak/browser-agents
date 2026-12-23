"""#40: on a phone, every button of the documentation (/docs) must be a target of at least 44 px. The doc has its
own stylesheet (docs/index.html is self-contained), so the touch block of static/ui.css does not reach it. A mouse
must change nothing: the 44 px rules live only inside @media (pointer:coarse)."""
import re
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOC = (ROOT / "docs" / "index.html").read_text()
MIN = 44
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}


def coarse_span(css):
    """(start, end) of the @media (pointer:coarse) rule, braces matched; None if the doc has no such rule."""
    i = css.find("@media (pointer:coarse)")
    if i < 0:
        return None
    start = css.index("{", i)
    depth = 0
    for j in range(start, len(css)):
        if css[j] == "{":
            depth += 1
        elif css[j] == "}":
            depth -= 1
            if depth == 0:
                return i, j + 1
    return None


def coarse_block(css):
    span = coarse_span(css)
    return css[span[0]:span[1]] if span else None


def rules(block):
    """[(selector, {property: value})] of a CSS block, comments dropped."""
    out = []
    for sel_part, body in re.findall(r"([^{}]+)\{([^{}]*)\}", block):
        sel_part = re.sub(r"/\*.*?\*/", " ", sel_part, flags=re.S)
        body = re.sub(r"/\*.*?\*/", " ", body, flags=re.S)
        decls = {}
        for decl in body.split(";"):
            if ":" in decl:
                prop, val = decl.split(":", 1)
                decls[prop.strip().lower()] = val.strip()
        for sel in sel_part.split(","):
            sel = sel.strip()
            if sel:
                out.append((sel, decls))
    return out


class Targets(HTMLParser):
    """Every <button> of the page, with the classes and tags of its ancestors. The step dots are made by the
    script (createElement("button") appended in a .anim-dots span): they are added as buttons too."""

    def __init__(self):
        super().__init__()
        self.stack = []
        self.buttons = []

    def _push(self, tag, attrs):
        if tag not in VOID:
            self.stack.append((tag, set((attrs.get("class") or "").split())))

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if tag == "button":
            self._push(tag, d)
            self.buttons.append({"label": d.get("aria-label") or d.get("class") or tag, "tag": tag,
                                 "classes": set((d.get("class") or "").split()),
                                 "anc_classes": {c for _, cs in self.stack[:-1] for c in cs},
                                 "anc_tags": {t for t, _ in self.stack[:-1]}})
        elif tag == "span" and "anim-dots" in (d.get("class") or "").split():
            self._push(tag, d)
            self.buttons.append({"label": "a step dot", "tag": "button", "classes": set(),
                                 "anc_classes": {c for _, cs in self.stack for c in cs},
                                 "anc_tags": {t for t, _ in self.stack}})
            self.stack.pop()
        else:
            self._push(tag, d)

    def handle_endtag(self, tag):
        if self.stack and self.stack[-1][0] == tag:
            self.stack.pop()


def matches(selector, target):
    """A plain descendant selector (.anim-ctl .anim-dots button) against one button and its ancestors."""
    for part in selector.replace(">", " ").split():
        for token in re.findall(r"[.#][\w-]+|\w+", part):
            if token.startswith("."):
                if token[1:] not in target["classes"] | target["anc_classes"]:
                    return False
            elif token != target["tag"] and token not in target["anc_tags"]:
                return False
    return True


def size_of(target, block_rules):
    """The height and width the touch block gives this button (min-height/height, min-width/width)."""
    h = w = 0
    for sel, decls in block_rules:
        if not matches(sel, target):
            continue
        for prop, out in (("min-height", "h"), ("height", "h"), ("min-width", "w"), ("width", "w")):
            m = re.search(r"\d+", decls.get(prop, ""))
            if m:
                if out == "h":
                    h = max(h, int(m.group()))
                else:
                    w = max(w, int(m.group()))
    return h, w


def test_the_documentation_has_a_touch_block():
    assert coarse_block(DOC) is not None, \
        "docs/index.html has no @media (pointer:coarse) rule: nothing makes its buttons 44 px at the finger"


def test_every_button_of_the_doc_is_44_px_at_the_finger():
    targets = Targets()
    targets.feed(DOC)
    assert targets.buttons, "no button found in docs/index.html: the test itself is broken"
    block_rules = rules(coarse_block(DOC))
    too_small = [(t["label"],) + size_of(t, block_rules) for t in targets.buttons]
    too_small = [b for b in too_small if b[1] < MIN or b[2] < MIN]
    assert not too_small, f"buttons of the doc smaller than {MIN} px at the finger: {too_small}"


def test_the_44_px_rules_apply_only_at_the_finger():
    """A mouse renders the doc as before: every 44 px rule sits inside the touch block, none around it."""
    span = coarse_span(DOC)
    for m in re.finditer(r"min-(height|width)\s*:\s*44px", DOC):
        assert span and span[0] <= m.start() < span[1], \
            f"a 44 px rule outside @media (pointer:coarse) ({DOC[m.start():m.end()]}): the mouse render would change"
