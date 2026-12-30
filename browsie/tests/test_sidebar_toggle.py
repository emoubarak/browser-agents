"""#7: the desktop sidebar collapses to a rail and remembers the choice across reloads."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "browsie" / "static" / "ui.js"
CSS = ROOT / "browsie" / "static" / "ui.css"
PAGE = ROOT / "browsie" / "page.html"


def test_sidebar_toggle_markup_and_desktop_css():
    page = PAGE.read_text(encoding="utf-8")
    assert re.search(
        r'<button[^>]*id="btn-sidebar-toggle"[^>]*aria-label="[^"]+"[^>]*aria-expanded="true"[^>]*aria-controls="sidebar"',
        page,
    ), "sidebar toggle needs an accessible label, aria-expanded and aria-controls=sidebar"
    assert 'id="sidebar"' in page and 'id="btn-new-task"' in page
    css = CSS.read_text(encoding="utf-8")
    assert re.search(r"\.shell\.sidebar-collapsed\s*\{[^}]*grid-template-columns\s*:", css), \
        "collapsed shell needs its own narrow grid column"
    assert re.search(r"\.shell\.sidebar-collapsed\s+\.sb-new-label\s*\{[^}]*display\s*:\s*none", css)
    js = UI.read_text(encoding="utf-8")
    assert re.search(r'#btn-sidebar-toggle"?\)\.addEventListener\("click",\s*toggleSidebar\)', js)
    assert re.search(r"function\s+updateSidebarChrome\(\)[\s\S]{0,1200}applySidebarCollapsed\(\);", js)


def test_sidebar_collapsed_state_persists_and_updates_dom():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    script = r"""
    const fs = require('fs');
    const src = fs.readFileSync(process.argv[1], 'utf8');
    const cleanSrc = src
      .replace(/^export /gm, '')
      .replace(/\ninit\(\);\s*$/, '\n');
    function makeEl() {
      const classes = new Set();
      return {
        attrs: {}, title: '', innerHTML: '',
        classList: {
          toggle(c, on) { if (on) classes.add(c); else classes.delete(c); },
          contains(c) { return classes.has(c); },
        },
        setAttribute(k, v) { this.attrs[k] = String(v); },
        getAttribute(k) { return this.attrs[k] ?? null; },
      };
    }
    const boot = (store) => {
      const els = { '#shell': makeEl(), '#btn-sidebar-toggle': makeEl() };
      const fn = new Function(
        'window', 'document', 'localStorage', 'location', 'history', 'navigator', 'EventSource', 'fetch',
        cleanSrc + '\nreturn { initialSidebarCollapsed, saveSidebarCollapsed, applySidebarCollapsed, toggleSidebar, state };'
      );
      const noop = () => ({});
      const stubDoc = {
        querySelector: (s) => els[s] || null,
        querySelectorAll: () => [],
        documentElement: { dataset: {} },
        addEventListener: noop,
      };
      const h = fn(
        { addEventListener: noop, matchMedia: () => ({ matches: true }) },
        stubDoc,
        { getItem: (k) => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); } },
        { hash: '' }, {}, {}, function(){}, noop
      );
      return { ...h, els };
    };
    const assert = (c, m) => { if (!c) throw new Error(m); };
    const KEY = 'browsie_sidebar_collapsed';

    // Missing or invalid values start expanded.
    for (const raw of [undefined, '', '0', 'false', 'yes', 'not-a-value', '{}']) {
      const store = raw === undefined ? {} : { [KEY]: raw };
      const h = boot(store);
      assert(h.initialSidebarCollapsed() === false, 'fallback for ' + String(raw));
      assert(h.state.sidebarCollapsed === false, 'startup expanded for ' + String(raw));
    }
    for (const raw of ['1', 'true']) {
      const h = boot({ [KEY]: raw });
      assert(h.initialSidebarCollapsed() === true, 'restores collapsed for ' + raw);
      assert(h.state.sidebarCollapsed === true, 'startup collapsed for ' + raw);
    }

    // Applying the state marks the shell and describes the toggle for assistive tech.
    const h1 = boot({});
    h1.applySidebarCollapsed();
    assert(!h1.els['#shell'].classList.contains('sidebar-collapsed'), 'expanded by default');
    const btn1 = h1.els['#btn-sidebar-toggle'];
    assert(btn1.attrs['aria-expanded'] === 'true', 'expanded aria');
    assert(btn1.attrs['aria-label'] === 'Collapse sidebar', 'expanded label');
    h1.toggleSidebar();
    assert(h1.state.sidebarCollapsed === true, 'toggle collapses');
    assert(h1.els['#shell'].classList.contains('sidebar-collapsed'), 'shell gets collapsed class');
    assert(btn1.attrs['aria-expanded'] === 'false', 'collapsed aria');
    assert(btn1.attrs['aria-label'] === 'Expand sidebar', 'collapsed label');
    assert(btn1.innerHTML.includes('m9 18 6-6-6-6'), 'collapsed icon points right');

    // The saved state is read back on a fresh load and can be expanded again.
    const store = {};
    const h2 = boot(store);
    h2.toggleSidebar();
    assert(store[KEY] === '1', 'collapsed state persisted: ' + store[KEY]);
    const h3 = boot(store);
    assert(h3.state.sidebarCollapsed === true, 'reload restores collapsed');
    h3.applySidebarCollapsed();
    assert(h3.els['#shell'].classList.contains('sidebar-collapsed'), 'reload applies class');
    h3.toggleSidebar();
    assert(h3.state.sidebarCollapsed === false, 'toggle expands');
    assert(store[KEY] === '0', 'expanded state persisted: ' + store[KEY]);
    assert(h3.els['#btn-sidebar-toggle'].attrs['aria-expanded'] === 'true', 'expanded aria after toggle');
    assert(!h3.els['#shell'].classList.contains('sidebar-collapsed'), 'class removed after expand');
    console.log('SIDEBAR_TOGGLE_OK');
    """
    res = subprocess.run([node, "-e", script, str(UI)], capture_output=True, text=True)
    assert res.returncode == 0, f"node failed: {res.stderr}"
    assert "SIDEBAR_TOGGLE_OK" in res.stdout
