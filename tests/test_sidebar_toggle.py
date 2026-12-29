"""Desktop sidebar collapses to a slim rail, remembers the choice, and keeps mobile unchanged."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "browsie" / "browsie" / "page.html"
CSS = ROOT / "browsie" / "browsie" / "static" / "ui.css"
UI = ROOT / "browsie" / "browsie" / "static" / "ui.js"


def media_blocks(css: str, query: str) -> list[str]:
    out = []
    pos = 0
    while True:
        try:
            i = css.index(query, pos)
        except ValueError:
            break
        start = css.index("{", i)
        depth = 0
        for j in range(start, len(css)):
            if css[j] == "{":
                depth += 1
            elif css[j] == "}":
                depth -= 1
                if depth == 0:
                    out.append(css[i:j + 1])
                    pos = j + 1
                    break
        else:
            raise AssertionError(f"unclosed media rule: {query}")
    assert out, f"no media rule: {query}"
    return out


def test_desktop_toggle_markup_and_mobile_scope():
    page = PAGE.read_text(encoding="utf-8")
    toggle = re.search(r"<button\b[^>]*\bid=\"btn-sidebar-toggle\"[^>]*>", page)
    assert toggle, "the page has no desktop sidebar toggle"
    tag = toggle.group(0)
    assert 'type="button"' in tag
    assert 'aria-controls="sidebar"' in tag
    assert 'aria-expanded="' in tag
    assert 'aria-label="' in tag

    new_task = re.search(r"<button\b[^>]*\bid=\"btn-new-task\"[^>]*>[\s\S]*?</button>", page)
    assert new_task and "New task" in new_task.group(0), "the New task button stays in the sidebar rail"

    css = CSS.read_text(encoding="utf-8")
    desktop = "\n".join(b for b in media_blocks(css, "@media (min-width: 821px)") if ".sidebar-collapsed" in b)
    assert ".shell.sidebar-collapsed" in desktop
    assert ".shell.sidebar-collapsed .sb-list" in desktop
    mobile = "\n".join(media_blocks(css, "@media (max-width: 820px)"))
    assert ".shell.mob-show-sidebar .sidebar { display: flex; }" in mobile
    assert ".shell.mob-show-sidebar .stage { display: none; }" in mobile
    assert ".sb-collapse-btn { display: none; }" in mobile


def test_sidebar_toggle_state_persists_and_updates_aria():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    script = r"""
    const fs = require('fs');
    const src = fs.readFileSync(process.argv[1], 'utf8');
    const cleanSrc = src
      .replace(/^export /gm, '')
      .replace(/\ninit\(\);\s*$/, '\n');
    const fn = new Function(
      'window', 'document', 'localStorage', 'location', 'history', 'navigator', 'EventSource', 'fetch',
      cleanSrc + '\nreturn { initialSidebarCollapsed, saveSidebarCollapsed, applySidebarCollapsed, toggleSidebarCollapsed, state };'
    );
    const noop = () => {};
    const makeEl = () => {
      const classes = new Set();
      return {
        classList: {
          toggle(c, on) { if (on) classes.add(c); else classes.delete(c); },
          contains: (c) => classes.has(c),
        },
        attrs: {},
        innerHTML: '',
        setAttribute(k, v) { this.attrs[k] = String(v); },
        getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; },
      };
    };
    const boot = (store) => {
      const shell = makeEl();
      const toggle = makeEl();
      const doc = {
        querySelector(sel) {
          if (sel === '#shell') return shell;
          if (sel === '#btn-sidebar-toggle') return toggle;
          return null;
        },
        querySelectorAll() { return []; },
        documentElement: { dataset: {} },
        addEventListener: noop,
      };
      const ls = {
        getItem: (k) => (Object.prototype.hasOwnProperty.call(store, k) ? store[k] : null),
        setItem: (k, v) => { store[k] = String(v); },
      };
      const h = fn(
        { addEventListener: noop, matchMedia: () => ({ matches: true }) },
        doc, ls, { hash: '' }, {}, {}, function(){}, noop
      );
      return { h, shell, toggle };
    };
    const assert = (c, m) => { if (!c) throw new Error(m); };
    const KEY = 'browsie_sidebar_collapsed';

    // Missing or invalid stored values fall back to expanded.
    for (const raw of [undefined, '', '0', 'false', 'not json', '{"a":1}', '42']) {
      const store = raw === undefined ? {} : { [KEY]: raw };
      const { h } = boot(store);
      assert(h.initialSidebarCollapsed() === false, 'fallback for ' + String(raw));
      assert(h.state.sidebarCollapsed === false, 'startup fallback for ' + String(raw));
    }

    // Valid true values restore the collapsed state.
    for (const raw of ['1', 'true']) {
      const { h } = boot({ [KEY]: raw });
      assert(h.initialSidebarCollapsed() === true, 'restores ' + raw);
      assert(h.state.sidebarCollapsed === true, 'startup restores ' + raw);
    }

    // Toggle updates the rail class, ARIA state, and localStorage; a reload reads it back.
    const store = {};
    const first = boot(store);
    first.h.applySidebarCollapsed();
    assert(!first.shell.classList.contains('sidebar-collapsed'), 'starts expanded');
    assert(first.toggle.getAttribute('aria-expanded') === 'true', 'expanded aria');
    assert(first.toggle.getAttribute('aria-label') === 'Collapse sidebar', 'collapse label');
    first.h.toggleSidebarCollapsed();
    assert(first.h.state.sidebarCollapsed === true, 'collapsed in state');
    assert(first.shell.classList.contains('sidebar-collapsed'), 'collapsed shell class');
    assert(first.toggle.getAttribute('aria-expanded') === 'false', 'collapsed aria');
    assert(first.toggle.getAttribute('aria-label') === 'Expand sidebar', 'expand label');
    assert(store[KEY] === '1', 'persisted collapsed: ' + store[KEY]);

    const second = boot(store);
    assert(second.h.state.sidebarCollapsed === true, 'reload restores collapsed');
    second.h.applySidebarCollapsed();
    assert(second.shell.classList.contains('sidebar-collapsed'), 'reload applies rail');
    assert(second.toggle.getAttribute('aria-expanded') === 'false', 'reload aria');
    second.h.toggleSidebarCollapsed();
    assert(second.h.state.sidebarCollapsed === false, 'toggle expands');
    assert(!second.shell.classList.contains('sidebar-collapsed'), 'expanded shell class');
    assert(second.toggle.getAttribute('aria-expanded') === 'true', 'expanded aria again');
    assert(store[KEY] === '0', 'persisted expanded: ' + store[KEY]);

    const third = boot(store);
    assert(third.h.state.sidebarCollapsed === false, 'reload restores expanded');
    console.log('SIDEBAR_TOGGLE_OK');
    """
    res = subprocess.run([node, "-e", script, str(UI)], capture_output=True, text=True)
    assert res.returncode == 0, f"node failed: {res.stderr}"
    assert "SIDEBAR_TOGGLE_OK" in res.stdout
