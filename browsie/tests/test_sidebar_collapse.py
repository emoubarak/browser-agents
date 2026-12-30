"""The desktop sidebar collapses to a rail, comes back, and remembers its state across reloads."""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def test_sidebar_toggle_persists_and_updates_accessibility():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    ui_path = ROOT / "browsie" / "browsie" / "static" / "ui.js"
    script = r"""
    const fs = require('fs');
    const src = fs.readFileSync(process.argv[1], 'utf8');
    const cleanSrc = src
      .replace(/^export /gm, '')
      .replace(/\ninit\(\);\s*$/, '\n');
    const fn = new Function(
      'window', 'document', 'localStorage', 'location', 'history', 'navigator', 'EventSource', 'fetch',
      cleanSrc + '\nreturn { initialSidebarCollapsed, saveSidebarCollapsed, toggleSidebarCollapsed, updateSidebarChrome, state };'
    );
    const noop = () => ({});
    const assert = (c, m) => { if (!c) throw new Error(m); };
    const KEY = 'browsie_sidebar_collapsed';

    const makeEl = (id) => {
      const attrs = {};
      const classes = new Set();
      return {
        id, textContent: '', title: '', innerHTML: '', scrollTop: 0, dataset: {},
        classList: {
          toggle(c, on) {
            if (on === undefined) on = !classes.has(c);
            if (on) classes.add(c); else classes.delete(c);
            return on;
          },
          contains(c) { return classes.has(c); },
        },
        setAttribute(k, v) { attrs[k] = String(v); },
        getAttribute(k) { return k in attrs ? attrs[k] : null; },
        querySelectorAll() { return []; },
        addEventListener() {},
      };
    };

    const boot = (store) => {
      const els = new Map();
      const byId = (sel) => {
        if (!sel.startsWith('#')) return null;
        const id = sel.slice(1);
        if (!els.has(id)) els.set(id, makeEl(id));
        return els.get(id);
      };
      const stubDoc = {
        querySelector: byId,
        querySelectorAll: () => [],
        documentElement: { dataset: {} },
        addEventListener: noop,
      };
      const localStorage = {
        getItem: (k) => (k in store ? store[k] : null),
        setItem: (k, v) => { store[k] = String(v); },
      };
      const h = fn(
        { addEventListener: noop, matchMedia: () => ({ matches: true }) },
        stubDoc, localStorage, { hash: '' }, {}, {}, function () {}, noop
      );
      h.els = els;
      return h;
    };

    // Missing and invalid values start expanded; only the explicit "1" is collapsed.
    for (const raw of [undefined, '', '0', 'true', 'yes', '2', 'not json']) {
      const store = raw === undefined ? {} : { [KEY]: raw };
      const h = boot(store);
      assert(h.initialSidebarCollapsed() === false, 'fallback for ' + String(raw));
      assert(h.state.sidebarCollapsed === false, 'startup fallback for ' + String(raw));
    }
    const collapsedBoot = boot({ [KEY]: '1' });
    assert(collapsedBoot.initialSidebarCollapsed() === true, 'restores collapsed startup state');
    assert(collapsedBoot.state.sidebarCollapsed === true, 'state seeded collapsed');

    // Toggle collapses the shell, saves the choice, and labels the accessible control.
    const store = {};
    const h = boot(store);
    h.toggleSidebarCollapsed();
    assert(h.state.sidebarCollapsed === true, 'toggle collapses');
    assert(store[KEY] === '1', 'collapsed persisted: ' + store[KEY]);
    assert(h.els.get('shell').classList.contains('sidebar-collapsed'), 'shell class toggled');
    const btn = h.els.get('btn-sidebar-toggle');
    assert(btn.getAttribute('aria-expanded') === 'false', 'aria-expanded false when collapsed');
    assert(btn.getAttribute('aria-label') === 'Expand sidebar', 'aria-label offers expand');
    assert(btn.title === 'Expand sidebar', 'title offers expand');

    // A fresh page load reads the choice back and paints the collapsed rail.
    const h2 = boot(store);
    assert(h2.state.sidebarCollapsed === true, 'reload restores collapsed state');
    h2.updateSidebarChrome();
    assert(h2.els.get('shell').classList.contains('sidebar-collapsed'), 'reload paints collapsed shell');
    assert(h2.els.get('btn-sidebar-toggle').getAttribute('aria-expanded') === 'false', 'reload paints aria');

    // Toggling back expands and persists "0"; another reload starts expanded.
    h2.toggleSidebarCollapsed();
    assert(h2.state.sidebarCollapsed === false, 'toggle expands');
    assert(store[KEY] === '0', 'expanded persisted: ' + store[KEY]);
    assert(!h2.els.get('shell').classList.contains('sidebar-collapsed'), 'shell class removed');
    assert(h2.els.get('btn-sidebar-toggle').getAttribute('aria-expanded') === 'true', 'aria-expanded true when open');
    assert(h2.els.get('btn-sidebar-toggle').getAttribute('aria-label') === 'Collapse sidebar', 'aria-label offers collapse');
    const h3 = boot(store);
    assert(h3.state.sidebarCollapsed === false, 'reload keeps expanded state');
    console.log('SIDEBAR_COLLAPSE_OK');
    """
    res = subprocess.run([node, "-e", script, str(ui_path)], capture_output=True, text=True)
    assert res.returncode == 0, f"node failed: {res.stderr}"
    assert "SIDEBAR_COLLAPSE_OK" in res.stdout


def test_sidebar_toggle_markup_css_and_docs():
    page = (ROOT / "browsie" / "browsie" / "page.html").read_text(encoding="utf-8")
    css = (ROOT / "browsie" / "browsie" / "static" / "ui.css").read_text(encoding="utf-8")
    docs = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")

    toggle = page.split('id="btn-sidebar-toggle"')[0].rsplit("<button", 1)[-1] + page.split('id="btn-sidebar-toggle"')[1].split(">", 1)[0]
    assert 'aria-controls="sidebar"' in toggle, "toggle controls the sidebar"
    assert 'aria-expanded="true"' in toggle, "toggle exposes aria-expanded"
    assert "aria-label=" in toggle, "toggle has an accessible label"

    # Nav buttons keep their visible text and counts in their accessible name.
    for ident in ("nav-inbox", "nav-runs", "nav-room", "nav-settings"):
        opening = page.split(f'id="{ident}"')[0].rsplit("<button", 1)[-1]
        assert "aria-label=" not in opening, f"{ident} must not override its text with aria-label"

    # The rail lives on desktop; the phone layout and its touch rules stay intact.
    assert ".shell.sidebar-collapsed" in css
    desktop = css.split("@media (min-width: 821px)", 1)[1].split("/* Hubdeck iframe mode */", 1)[0]
    assert ".shell.sidebar-collapsed" in desktop, "collapsed rules are desktop-only"
    mobile = css.split("@media (max-width: 820px)", 1)[1]
    assert ".shell.mob-show-sidebar .sidebar" in mobile
    assert ".sb-toggle { display: none; }" in mobile

    assert "collapses the sidebar" in docs and "replie la barre latérale" in docs
