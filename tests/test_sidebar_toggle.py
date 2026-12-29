"""Desktop sidebar collapse (browsie#7): toggle, narrow rail, persisted choice.

Runs under the root unittest discovery and under pytest. Node is used for the
behavioural localStorage check when available; the source checks always run.
"""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "browsie" / "browsie" / "page.html"
CSS = ROOT / "browsie" / "browsie" / "static" / "ui.css"
UI = ROOT / "browsie" / "browsie" / "static" / "ui.js"


class SidebarToggle(unittest.TestCase):
    def test_markup_has_accessible_toggle(self):
        page = PAGE.read_text(encoding="utf-8")
        button = re.search(r"<button\b[^>]*\bid=\"btn-sidebar-toggle\"[^>]*>", page)
        self.assertIsNotNone(button, "desktop sidebar toggle button is missing")
        tag = button.group(0)
        self.assertIn('aria-controls="sidebar"', tag)
        self.assertIn('aria-expanded="true"', tag)
        self.assertIn("aria-label=", tag)

    def test_css_collapses_to_a_rail_without_changing_mobile(self):
        css = CSS.read_text(encoding="utf-8")
        self.assertRegex(
            css,
            r"@media \(min-width: 821px\)\s*\{[\s\S]*?\.shell\.sidebar-collapsed\s*\{[^}]*grid-template-columns",
            "desktop collapsed shell must switch to the narrow rail grid",
        )
        self.assertRegex(
            css,
            r"@media \(max-width: 820px\)\s*\{[\s\S]*?\.sb-collapse-btn\s*\{[^}]*display:\s*none",
            "the desktop toggle must stay hidden on phones",
        )
        self.assertIn(".shell.mob-show-sidebar .sidebar", css)
        self.assertIn(".shell.mob-show-sidebar .stage", css)

    def test_js_persists_and_restores_sidebar_state(self):
        src = UI.read_text(encoding="utf-8")
        self.assertIn("browsie_sidebar_collapsed", src)
        self.assertIn("initialSidebarCollapsed", src)
        self.assertIn("saveSidebarCollapsed", src)
        self.assertIn("applySidebarCollapsed", src)
        self.assertIn("toggleSidebarCollapsed", src)
        self.assertRegex(src, r"#btn-sidebar-toggle.*addEventListener\(\"click\",\s*toggleSidebarCollapsed\)")
        self.assertRegex(src, r"applySidebarCollapsed\(\);\s*\n.*#btn-sidebar-toggle", "restore at startup")

        node = shutil.which("node")
        if not node:
            return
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
        const noop = () => ({});
        const stubDoc = { querySelector: () => null, querySelectorAll: () => [], documentElement: { dataset: {} }, addEventListener: noop };
        const boot = (store) => fn(
          { addEventListener: noop, matchMedia: () => ({ matches: true }) },
          stubDoc,
          { getItem: (k) => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); } },
          { hash: '' }, {}, {}, function(){}, noop
        );
        const assert = (c, m) => { if (!c) throw new Error(m); };
        const KEY = 'browsie_sidebar_collapsed';

        for (const raw of [undefined, '', 'not-bool', 'false', '0']) {
          const store = raw === undefined ? {} : { [KEY]: raw };
          const h = boot(store);
          assert(h.initialSidebarCollapsed() === false, 'fallback for ' + String(raw));
          assert(h.state.sidebarCollapsed === false, 'startup fallback for ' + String(raw));
        }
        for (const raw of ['true', '1']) {
          const h = boot({ [KEY]: raw });
          assert(h.state.sidebarCollapsed === true, 'restores collapsed for ' + raw);
        }

        const store = {};
        const h1 = boot(store);
        h1.toggleSidebarCollapsed();
        assert(h1.state.sidebarCollapsed === true, 'toggle collapses');
        assert(store[KEY] === 'true', 'collapse persisted: ' + store[KEY]);
        const h2 = boot(store);
        assert(h2.state.sidebarCollapsed === true, 'reload restores collapsed');
        h1.toggleSidebarCollapsed();
        assert(h1.state.sidebarCollapsed === false, 'toggle expands');
        assert(store[KEY] === 'false', 'expand persisted: ' + store[KEY]);
        const h3 = boot(store);
        assert(h3.state.sidebarCollapsed === false, 'reload restores expanded');
        console.log('SIDEBAR_TOGGLE_OK');
        """
        res = subprocess.run([node, "-e", script, str(UI)], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, f"node failed: {res.stderr}")
        self.assertIn("SIDEBAR_TOGGLE_OK", res.stdout)


if __name__ == "__main__":
    unittest.main()
