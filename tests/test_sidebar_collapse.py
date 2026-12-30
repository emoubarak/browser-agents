"""#7: the desktop sidebar collapses to a slim rail, remembers the choice, and leaves phones unchanged."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "browsie" / "browsie" / "page.html").read_text(encoding="utf-8")
CSS = (ROOT / "browsie" / "browsie" / "static" / "ui.css").read_text(encoding="utf-8")
UI_JS = ROOT / "browsie" / "browsie" / "static" / "ui.js"


def css_block(css, media, marker):
    """The first @media block for media whose body contains marker."""
    pos = 0
    while True:
        i = css.find(media, pos)
        if i < 0:
            raise AssertionError(f"no {media} block contains {marker}")
        start = css.index("{", i)
        depth = 0
        for j in range(start, len(css)):
            if css[j] == "{":
                depth += 1
            elif css[j] == "}":
                depth -= 1
                if depth == 0:
                    block = css[i:j + 1]
                    if marker in block:
                        return block
                    break
        pos = i + len(media)


def test_the_sidebar_toggle_is_accessible_and_new_task_has_a_label():
    button = re.search(r'<button\b[^>]*\bid="btn-sidebar-toggle"[^>]*>', PAGE)
    assert button, "page.html has no sidebar toggle"
    tag = button.group(0)
    assert 'aria-label="Collapse sidebar"' in tag
    assert 'aria-expanded="true"' in tag
    assert 'aria-controls="sidebar"' in tag
    assert re.search(r'<button\b[^>]*\bid="btn-new-task"[^>]*\baria-label="New task"', PAGE), \
        "New task needs a name once its text is hidden in the rail"
    js = UI_JS.read_text(encoding="utf-8")
    assert '$("#btn-sidebar-toggle").addEventListener("click", toggleSidebarCollapsed)' in js


def test_collapsed_rail_keeps_controls_reachable_and_touch_sizes():
    desktop = css_block(CSS, "@media (min-width: 821px)", ".shell.sidebar-collapsed")
    assert ".shell.sidebar-collapsed" in desktop
    assert re.search(r"\.shell\.sidebar-collapsed\s*\{[^}]*grid-template-columns:\s*64px", desktop)
    assert re.search(r"\.shell\.sidebar-collapsed \.sb-new-btn\s*\{[^}]*\bwidth:\s*44px", desktop)
    assert re.search(r"\.shell\.sidebar-collapsed \.sb-primary \.nav-row\s*\{[^}]*\bwidth:\s*44px", desktop)
    assert ".shell.sidebar-collapsed .sb-toggle" not in desktop, "the rail must keep its reopen handle"
    assert ".shell.sidebar-collapsed .sidebar" not in desktop, "the rail must stay visible"
    coarse = css_block(CSS, "@media (pointer: coarse)", "min-width: 44px")
    assert re.search(r"\.sb-new-btn,\s*\.nav-row\s*\{\s*min-width:\s*44px", coarse), \
        "touch screens must keep the narrow-rail buttons at least 44 px wide"

    mobile = css_block(CSS, "@media (max-width: 820px)", ".shell.mob-show-sidebar")
    assert ".shell.mob-show-sidebar .sidebar { display: flex; }" in mobile
    assert ".shell.mob-show-sidebar .stage { display: none; }" in mobile
    assert ".sb-toggle { display: none; }" in mobile


def test_sidebar_toggle_persists_and_updates_aria():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    script = r"""
    const fs = require('fs');
    const src = fs.readFileSync(process.argv[1], 'utf8');
    const cleanSrc = src
      .replace(/^export /gm, '')
      .replace(/\ninit\(\);\s*$/, '\n');

    const assert = (c, m) => { if (!c) throw new Error(m); };
    const KEY = 'browsie_sidebar_collapsed';

    const boot = (store) => {
      const els = new Map();
      const el = (name) => {
        if (!els.has(name)) {
          const classes = new Set();
          const attrs = {};
          els.set(name, {
            classes, attrs,
            textContent: '', innerHTML: '', title: '', className: '', scrollTop: 0,
            classList: {
              toggle(c, on) { if (on === undefined) on = !classes.has(c); if (on) classes.add(c); else classes.delete(c); return on; },
              add(c) { classes.add(c); }, remove(c) { classes.delete(c); }, contains(c) { return classes.has(c); },
            },
            setAttribute(k, v) { attrs[k] = String(v); },
            getAttribute(k) { return attrs[k]; },
            addEventListener() {}, querySelectorAll() { return []; }, querySelector() { return null; },
          });
        }
        return els.get(name);
      };
      const listClass = el('__list').classList;
      const doc = {
        querySelector(sel) {
          if (sel === 'meta[name="app-title"]') return { content: 'Browsie' };
          if (sel === 'meta[name="hub-origin"]') return { content: '' };
          return el(sel);
        },
        querySelectorAll() { return []; },
        addEventListener() {},
        documentElement: { dataset: {}, classList: listClass },
        body: { classList: listClass },
      };
      const noop = () => {};
      const fn = new Function(
        'window', 'document', 'localStorage', 'location', 'history', 'navigator', 'EventSource', 'fetch',
        cleanSrc + '\nreturn { initialSidebarCollapsed, saveSidebarCollapsed, toggleSidebarCollapsed, updateSidebarChrome, state };'
      );
      const api = fn(
        { addEventListener: noop, matchMedia: () => ({ matches: false }) },
        doc,
        { getItem: (k) => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); } },
        { hash: '' }, {}, {}, function(){}, noop
      );
      return { api, el };
    };

    // Missing or invalid stored values start expanded.
    for (const raw of [undefined, '', 'nope', '2', '{}', '0', 'false']) {
      const store = raw === undefined ? {} : { [KEY]: raw };
      const h = boot(store);
      assert(h.api.state.sidebarCollapsed === false, 'startup fallback for ' + String(raw));
      assert(h.api.initialSidebarCollapsed() === false, 'helper fallback for ' + String(raw));
    }

    // A saved collapsed state is restored.
    const store = { [KEY]: '1' };
    const h = boot(store);
    assert(h.api.state.sidebarCollapsed === true, 'restores collapsed');
    h.api.updateSidebarChrome();
    const shell = h.el('#shell');
    const toggle = h.el('#btn-sidebar-toggle');
    assert(shell.classes.has('sidebar-collapsed'), 'desktop shell gets collapsed class');
    assert(toggle.attrs['aria-expanded'] === 'false', 'aria-expanded false when collapsed');
    assert(toggle.attrs['aria-label'] === 'Expand sidebar', 'label says expand when collapsed');

    // Clicking toggles, persists, and restores the expanded state.
    h.api.toggleSidebarCollapsed();
    assert(h.api.state.sidebarCollapsed === false, 'toggle expands');
    assert(store[KEY] === '0', 'expanded persisted: ' + store[KEY]);
    assert(!shell.classes.has('sidebar-collapsed'), 'collapsed class removed');
    assert(toggle.attrs['aria-expanded'] === 'true', 'aria-expanded true when expanded');
    assert(toggle.attrs['aria-label'] === 'Collapse sidebar', 'label says collapse when expanded');

    h.api.toggleSidebarCollapsed();
    assert(h.api.state.sidebarCollapsed === true, 'toggle collapses');
    assert(store[KEY] === '1', 'collapsed persisted: ' + store[KEY]);
    assert(shell.classes.has('sidebar-collapsed'), 'collapsed class back');
    assert(toggle.attrs['aria-expanded'] === 'false', 'aria-expanded false again');

    // The next page load reads the saved choice back.
    const h2 = boot(store);
    assert(h2.api.state.sidebarCollapsed === true, 'reload restores collapsed');
    h2.api.updateSidebarChrome();
    assert(h2.el('#shell').classes.has('sidebar-collapsed'), 'reload applies collapsed class');
    console.log('SIDEBAR_COLLAPSE_OK');
    """
    res = subprocess.run([node, "-e", script, str(UI_JS)], capture_output=True, text=True)
    assert res.returncode == 0, f"node failed: {res.stderr}"
    assert "SIDEBAR_COLLAPSE_OK" in res.stdout
