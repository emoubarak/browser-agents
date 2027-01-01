"""Issue #45: a page whose content sits in folded sections was read as its titles alone, and nothing said so.

The real PAGE_READ of `admin read` runs in node on a stand-in DOM: `data-closed` is what the page's CSS hides, and a
closed <details> hides all but its summary. Standard library only, like the rest of this folder; the same read in a real
browser is browsie/tests/test_folded_sections_dom.py.
"""
import importlib.machinery
import importlib.util
import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

PAGE = r"""
class El {
  constructor(tag, attrs, kids) {
    this.nodeType = 1; this.tagName = tag.toUpperCase(); this.attrs = attrs; this.parent = null;
    this.childNodes = kids.map(k => typeof k === 'string' ? {nodeType: 3, textContent: k} : k);
    for (const k of this.childNodes) k.parent = this;
  }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  matches(list) {
    const one = s => {
      for (const [, not] of s.matchAll(/:not\(([^)]*)\)/g)) if (one(not)) return false;
      s = s.replace(/:not\([^)]*\)/g, '');
      for (const [, k, v] of s.matchAll(/\[([\w-]+)(?:=([\w-]+))?\]/g))
        if (!(k in this.attrs) || (v !== undefined && this.attrs[k] !== v)) return false;
      const tag = s.replace(/\[[^\]]*\]/g, '');
      return !tag || tag.toUpperCase() === this.tagName;
    };
    return list.split(',').some(s => one(s.trim()));
  }
  all() { return this.childNodes.filter(n => n.nodeType === 1).flatMap(n => [n, ...n.all()]); }
  querySelectorAll(s) { return this.all().filter(e => e.matches(s)); }
  querySelector(s) {
    if (s.startsWith(':scope > ')) return this.childNodes.find(n => n.nodeType === 1 && n.matches(s.slice(9))) || null;
    return this.querySelectorAll(s)[0] || null;
  }
  closest(s) { for (let e = this; e; e = e.parent) if (e.matches(s)) return e; return null; }
  contains(o) { for (let e = o; e; e = e.parent) if (e === this) return true; return false; }
  checkVisibility() {
    for (let e = this; e; e = e.parent) {
      const p = e.parent;
      if ('data-closed' in e.attrs || (p && p.tagName === 'DETAILS' && !('open' in p.attrs) && e.tagName !== 'SUMMARY')) return false;
    }
    return true;
  }
  get innerText() {
    return this.childNodes.map(n => n.nodeType === 3 ? n.textContent : n.checkVisibility() ? n.innerText : '').join('\n');
  }
}
const h = (tag, attrs, ...kids) => new El(tag, attrs, kids);
const toggle = (id, title, open = 'false') => h('h3', {}, h('button', {'aria-expanded': open, 'aria-controls': id}, title));
const body = h('body', {}, h('main', {},
  h('nav', {}, toggle('menu', 'Menu'), h('div', {id: 'menu', 'data-closed': ''}, 'Every menu entry')),
  h('p', {}, 'Renewing a passport: what it costs depends on your age. '.repeat(5)),
  toggle('adult', 'Adult'),
  h('div', {id: 'adult', 'data-closed': ''}, h('p', {}, 'The stamp costs 86 euros'), h('ul', {}, h('li', {}, 'An identity photo'))),
  h('details', {}, h('summary', {}, 'Child'), h('p', {}, 'The stamp costs 17 euros')),
  toggle('later', 'Lost passport'),
  h('div', {id: 'later', 'data-closed': ''}),
  toggle('open', 'Delays', 'true'),
  h('div', {id: 'open'}, 'Allow six weeks')));
globalThis.document = {body, title: 'Renew a passport', querySelectorAll: s => [body, ...body.all()].filter(e => e.matches(s)),
  getElementById: id => body.all().find(e => e.attrs.id === id) || null};
globalThis.location = {href: 'https://example.com/passport'};
globalThis.getComputedStyle = e => ({display: e.tagName === 'BUTTON' ? 'inline-block' : 'block'});
console.log(JSON.stringify((0, eval)(process.argv[1])(null, false, false, false)));
"""


def page_read():
    loader = importlib.machinery.SourceFileLoader("browser_attach_folded", str(ROOT / "bin" / "browser-attach"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod.PAGE_READ


class FoldedSections(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_a_read_gives_the_text_of_folded_sections_or_names_them(self):
        done = subprocess.run(["node", "-e", PAGE, page_read()], capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        text = json.loads(done.stdout)["text"]
        for words in ("The stamp costs 86 euros", "An identity photo", "The stamp costs 17 euros", "Allow six weeks"):
            self.assertEqual(text.count(words), 1, (words, text))
        self.assertNotIn("Every menu entry", text)   # a closed menu is no section
        self.assertIn('not read (open one with --click "<title>"): Lost passport]', text)   # nothing to read yet: said


if __name__ == "__main__":
    unittest.main()
