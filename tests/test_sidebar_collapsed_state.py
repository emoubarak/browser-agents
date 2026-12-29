"""The agents sidebar keeps collapsed groups across a reload."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest


def test_collapsed_groups_persist_in_local_storage():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    ui_path = Path(__file__).resolve().parents[1] / "browsie" / "browsie" / "static" / "ui.js"
    script = r"""
    const fs = require('fs');
    const src = fs.readFileSync(process.argv[1], 'utf8');
    const cleanSrc = src
      .replace(/^export /gm, '')
      .replace(/\ninit\(\);\s*$/, '\n');
    const fn = new Function(
      'window', 'document', 'localStorage', 'location', 'history', 'navigator', 'EventSource', 'fetch',
      cleanSrc + '\nreturn { initialCollapsedGroups, saveCollapsedGroups, state };'
    );
    const noop = () => ({});
    const stubDoc = { querySelector: () => null, querySelectorAll: () => [], documentElement: { dataset: {} }, addEventListener: noop };
    const boot = (store) => fn(
      { addEventListener: noop, matchMedia: () => ({ matches: true }) },
      stubDoc,
      { getItem: (k) => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); } },
      { hash: '' }, {}, {}, function(){}, noop
    );
    const assert = (c, m) => { if (!c) throw new Error(m); };
    const KEY = 'browsie_collapsed_groups';

    // Missing or invalid stored values fall back to all expanded.
    for (const raw of [undefined, '', 'not json', '{"a":1}', '42']) {
      const store = raw === undefined ? {} : { [KEY]: raw };
      const h = boot(store);
      assert(h.initialCollapsedGroups().size === 0, 'fallback for ' + String(raw));
      assert(h.state.collapsedGroups.size === 0, 'startup fallback for ' + String(raw));
    }

    // Saved groups are restored, and a tag absent from the saved list stays expanded.
    const store = { [KEY]: JSON.stringify(['Work', 'Shopping', 7, null]) };
    const h1 = boot(store);
    assert(h1.state.collapsedGroups.has('Work'), 'restores Work');
    assert(h1.state.collapsedGroups.has('Shopping'), 'restores Shopping');
    assert(!h1.state.collapsedGroups.has('7'), 'ignores non-string entries');
    assert(!h1.state.collapsedGroups.has('NewTag'), 'new group defaults to expanded');

    // Toggling a group writes the state, and a fresh page load reads it back.
    h1.state.collapsedGroups.delete('Work');
    h1.state.collapsedGroups.add('NewTag');
    h1.saveCollapsedGroups();
    const stored = JSON.parse(store[KEY]);
    assert(stored.includes('Shopping') && stored.includes('NewTag') && !stored.includes('Work'), 'persisted toggle: ' + store[KEY]);
    const h2 = boot(store);
    assert(h2.state.collapsedGroups.has('Shopping') && h2.state.collapsedGroups.has('NewTag'), 'reload restores state');
    assert(!h2.state.collapsedGroups.has('Work'), 'reload keeps expanded group expanded');
    console.log('COLLAPSED_GROUPS_OK');
    """
    res = subprocess.run([node, "-e", script, str(ui_path)], capture_output=True, text=True)
    assert res.returncode == 0, f"node failed: {res.stderr}"
    assert "COLLAPSED_GROUPS_OK" in res.stdout

    source = ui_path.read_text(encoding="utf-8")
    assert re.search(
        r"collapsedGroups\.(?:add|delete)\(g\);[\s\S]{0,120}saveCollapsedGroups\(\);",
        source,
    ), "toggle handler must save the collapsed state"
