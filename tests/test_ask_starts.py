"""A request needs no agent: it runs on the one that is always there, and a plain one starts by itself.

What stays a question is a card (« Is this right? »): a schedule, several tasks, an agent the words do not name, a
doubt of the reader. Standard library only: CI runs this folder with unittest discover as well as pytest.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "browsie" / "browsie" / "static" / "ui.js"


class AskStarts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = {k: os.environ.get(k) for k in
                    ("BROWSIE_DB", "BROWSIE_SHARED_DB", "BROWSIE_HOME", "BROWSIE_CONFIG", "BROWSIE_INSTANCE", "ORCHESTRATOR_HARNESS",
                     "ORCHESTRATOR_MODEL", "LAUNCH_ENGINES", "LOCAL_ONLY", "OPENROUTER_API_KEY",
                     *(k for k in os.environ if k.startswith("PROXY_")))}   # this machine's own proxy, once its .env was read
        for k in list(self.env)[5:]:
            os.environ[k] = ""
        tmp = Path(self.tmp.name)
        os.environ["BROWSIE_DB"] = str(tmp / "state.db")
        os.environ["BROWSIE_SHARED_DB"] = str(tmp / "shared.db")
        os.environ["BROWSIE_HOME"] = str(tmp)
        os.environ["BROWSIE_CONFIG"] = str(tmp / "config.toml")
        os.environ["BROWSIE_INSTANCE"] = "browsie"
        if str(ROOT / "browsie") not in sys.path:
            sys.path.insert(0, str(ROOT / "browsie"))
        from browsie import db, orchestrator, service
        self.db, self.orchestrator, self.service = db, orchestrator, service
        self.config, orchestrator.config = orchestrator.config, lambda: ("test", "test")
        self.con = db.connect()
        self.con.execute("insert into identities (name, cdp_port, novnc_port, created_at) values ('pro', 9301, 6081, 0)")
        self.con.commit()

    def tearDown(self):
        self.orchestrator.config = self.config
        self.con.close()
        self.tmp.cleanup()
        for k, v in self.env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def send(self, text, *tasks, go=True, note="", launch="haiku"):
        """The page's request, read by a made-up model that answers `tasks`; no task: nothing can read it."""
        aid = self.orchestrator.add(self.con, text, "the back-office", {"launch": launch, "go": go})
        self.con.execute("update asks set status='en_cours' where id=?", (aid,))
        self.con.commit()
        if tasks:
            self.orchestrator.process(aid, completer=lambda *a: (json.dumps({"tasks": list(tasks), "note": note}), {}))
        else:
            def nobody():
                raise self.service.Refused("no reader")
            self.orchestrator.config = nobody
            self.orchestrator.process(aid)
        return self.orchestrator.get(self.con, aid)

    def tasks(self):
        return [tuple(r) for r in self.con.execute("select identity, goal, launch, created_by from tasks order by id")]

    def test_every_logo_the_page_asks_for_is_in_the_file(self):
        import re
        asked = re.search(r'const LOGOS = new Set\("([^"]+)"', UI.read_text())[1].split()
        drawn = re.findall(r'<symbol id="logo-([^"]+)"', (UI.parent / "logos.svg").read_text())
        self.assertEqual(sorted(asked), sorted(drawn))

    def test_a_plain_request_starts_on_the_agent_that_is_always_there(self):
        a = self.send("find a bike", {"goal": "find a bike"})
        self.assertEqual((a["status"], [c["kind"] for c in a["created"]]), ("creee", ["task"]))
        self.assertEqual(self.tasks(), [("browsie", "find a bike", "demandee", "backoffice")])
        row = self.con.execute("select desired, observed from identities where name='browsie'").fetchone()
        self.assertEqual(tuple(row), ("sleeping", "sleeping"))   # no browser of its own is started for it

    def test_an_agent_the_words_name_starts_too_but_a_guessed_one_is_asked(self):
        self.assertEqual(self.send("on pro, read my mail", {"goal": "read my mail", "profile": "pro"})["status"], "creee")
        a = self.send("read my work mail", {"goal": "read my work mail", "profile": "pro"})
        self.assertEqual((a["status"], a["plan"]["go"]), ("prete", False))
        self.assertEqual([t[0] for t in self.tasks()], ["pro"])

    def test_what_costs_more_than_a_tap_waits_for_it(self):
        for task, note in (({"goal": "g", "when": {"kind": "cron", "cron": "0 9 * * 1"}}, ""),   # repeated
                           ({"goal": "g"}, "Which site?"),                                      # the reader has a doubt
                           ({"goal": "g", "profile": "nobody"}, ""),                              # an agent that does not exist
                           ({"goal": "g", "egress": "proxy"}, "")):                              # no proxy is set
            self.assertEqual(self.send("g", task, note=note)["status"], "prete", task)
        self.assertEqual(self.send("g and h", {"goal": "g"}, {"goal": "h"})["status"], "prete")
        self.assertEqual(self.send("g", {"goal": "g"}, go=False)["status"], "prete")   # Telegram and the terminal keep their tap
        self.assertEqual(self.tasks(), [])

    def test_an_agent_called_like_a_common_word_is_named_only_when_pointed_at(self):
        for text, name, want in (("Find work in Paris for a cook", "work", False), ("Compare MacBook Pro prices", "pro", False),
                                 ("what is on pro basketball tonight", "pro", False), ("read my mail on pro", "pro", True),
                                 ("sur pro, lis mes mails", "pro", True), ("pro: read my mail", "pro", True),
                                 ("ask the agent work for my hours", "work", True), ("use my-shop-2", "my-shop", False)):
            self.assertEqual(self.orchestrator.names_agent(text, name), want, text)

    def test_no_reader_means_a_card_with_the_words_and_no_start_by_itself(self):
        for text in ("post my bike ad", "lundi matin, find a bike", "in two hours, find a bike"):
            a = self.send(text)
            self.assertEqual((a["status"], a["plan"]["go"], a["plan"]["items"][0]["goal"]), ("prete", False, text))
            self.assertIn("is not planned", a["plan"]["note"])
        self.assertEqual(self.tasks(), [])
        self.orchestrator.create(self.con, a["id"], "the back-office")
        self.assertEqual(self.tasks()[0][:2], ("browsie", text))

    def test_looking_something_up_needs_no_reader(self):
        a = self.send("find a bike")   # nothing to send, no date, one thing: it starts even when nothing can read it
        self.assertEqual((a["status"], self.tasks()[0][:2]), ("creee", ("browsie", "find a bike")))
        self.assertEqual(self.send("read my work mail")["status"], "prete")   # « pro » may hold it: never guessed

    def test_start_it_as_i_wrote_it_starts_once(self):
        def broken(*a):
            raise RuntimeError("usage limit reached")
        aid = self.orchestrator.add(self.con, "post my bike ad", "the back-office", {"go": True}, status="en_cours")
        self.orchestrator.process(aid, completer=broken)
        a = self.orchestrator.get(self.con, aid)
        self.assertEqual((a["status"], self.tasks()), ("erreur", []))
        self.assertIn("reached its limit", a["message"])
        self.orchestrator.start_as_written(self.con, aid, "the back-office")
        self.assertEqual(len(self.tasks()), 1)
        self.assertEqual(self.orchestrator.cancel(self.con, aid)["status"], "creee")   # too late: the page opens its task
        with self.assertRaises(self.service.Refused):   # a double click starts nothing more
            self.orchestrator.start_as_written(self.con, a["id"], "the back-office")

    def test_a_request_cancelled_while_it_is_read_never_starts(self):
        def slow(*a):
            self.orchestrator.cancel(self.con, 1)
            return json.dumps({"tasks": [{"goal": "g"}]}), {}
        aid = self.orchestrator.add(self.con, "g", "the back-office", {"go": True}, status="en_cours")
        self.orchestrator.process(aid, completer=slow)
        self.assertEqual((self.orchestrator.get(self.con, aid)["status"], self.tasks()), ("annulee", []))

    def test_the_agent_that_is_always_there_stays(self):
        self.service.ensure_default(self.con)
        self.service.ensure_default(self.con)
        self.assertEqual(self.con.execute("select count(*) from identities where name='browsie'").fetchone()[0], 1)
        self.assertIn("browsie", [p["name"] for p in self.service.list_profiles(self.con)])
        for act in (lambda: self.service.delete_profile(self.con, "browsie"), lambda: self.service.rename_profile(self.con, "browsie", "x")):
            with self.assertRaises(self.service.Refused):
                act()

    def test_an_agent_someone_had_called_browsie_stays_theirs(self):
        self.con.execute("insert into identities (name, cdp_port, novnc_port, created_at, notes) values ('browsie', 9302, 6082, 0, 'mine')")
        self.con.commit()
        self.service.ensure_default(self.con)
        self.assertFalse([p for p in self.service.list_profiles(self.con) if p["name"] == "browsie"][0]["builtin"])
        self.service.delete_profile(self.con, "browsie")
        self.con.execute("delete from identities where name='browsie'")   # the host's part
        self.service.ensure_default(self.con)
        self.assertTrue([p for p in self.service.list_profiles(self.con) if p["name"] == "browsie"][0]["builtin"])

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_the_card_says_what_and_when_and_never_asks_for_an_agent(self):
        script = r"""
const fs = require('fs');
const src = fs.readFileSync(process.argv[1], 'utf8')
  .replace(/^export /gm, '')
  .replace(/\ninit\(\);\s*$/, '\n');
const fn = new Function('window', 'document', 'localStorage', 'location', 'history', 'navigator',
  'EventSource', 'fetch', src + '\nreturn { state, renderAskCard, renderNewThreadScreen, renderRoomScreen, renderAnswer, renderOutput, sayAccount, siteLogo, LOGOS, ACCOUNT_SORTS };');
const noop = () => ({});
const el = () => ({ dataset: {}, classList: { contains: () => false, toggle: noop }, addEventListener: noop,
  setAttribute: noop, getAttribute: () => null, querySelectorAll: () => [] });
const doc = { querySelector: () => el(), querySelectorAll: () => [], documentElement: { dataset: {} }, addEventListener: noop };
const h = fn({ addEventListener: noop, matchMedia: () => ({ matches: false }) }, doc,
  { getItem: () => null, setItem: noop }, { hash: '' }, {}, {}, function () {}, function () {});
const must = (html, yes, no = []) => { for (const w of yes) if (!html.includes(w)) throw new Error('missing: ' + w + '\n' + html);
  for (const w of no) if (html.includes(w)) throw new Error('unexpected: ' + w + '\n' + html); };
h.state.loaded = true;
h.state.profiles = [{ name: 'browsie' }];

// nothing done yet: the box, the examples, no agent to choose or to create
must(h.renderNewThreadScreen(), ['What should Browsie do?', 'comp-input', 'data-example=', 'data-sample'], ['data-pick-target=', 'picker-at', 'data-starter', 'New agent', 'Create an agent']);
h.state.profiles.push({ name: 'pro', client: 'pro' });
must(h.renderNewThreadScreen(), ['data-plus-go="account"', 'data-pick-target="pro"'], ['data-pick-target="browsie"', 'comp-chips']);
// one line per account, never per browser: two accounts of one site are two lines, with their site
h.state.profiles.push({ name: 'browsie-2', client: '' });
h.state.accounts = [{ identity: 'browsie', site: 'clip.test', handle: '@lea', client: '' }, { identity: 'browsie', site: 'mail.test', handle: '', client: '' },
  { identity: 'browsie-2', site: 'clip.test', handle: '@lea_two', client: '' }];
must(h.renderNewThreadScreen(), ['@lea</span><span class="picker-hint">clip.test</span>', '@lea_two</span><span class="picker-hint">clip.test</span>', 'data-pick-account="mail.test"'], ['+1', '@lea, mail.test']);
must(h.renderRoomScreen(), ['@lea_two', 'title="This account"'], ['Its browser']);
// the list sorts three ways, and an account to sign in again never sorts last by its site's name
{ const names = (k) => [{ site: 'a.test', handle: '@zoe', state: 'ok' }, { site: 'b.test', handle: '@bob', state: 'lost' }, { site: 'c.test', handle: 'u/al', state: 'new' }].sort(h.ACCOUNT_SORTS[k][1]).map((a) => a.site[0]).join('');
  const got = ['site', 'name', 'signin'].map(names).join(' ');
  if (got !== 'abc cba bca') throw new Error('sorted ' + got); }
{ const html = h.renderRoomScreen(); if (html.indexOf('@lea_two') > html.indexOf('mail.test')) throw new Error('the accounts of one site are not together'); }
for (const [site, want] of [['x.com', '#logo-x.com'], ['www.tiktok.com', '#logo-tiktok.com'], ['twitter.com', '#logo-x.com'], ['studio.youtube.com', '#logo-youtube.com'], ['amazon.fr', '#logo-amazon.com'], ['leboncoin.fr', '>L<'], ['netflix.test', '#logo-netflix.com'], ['box.com', '>B<']])
  if (!h.siteLogo(site).includes(want)) throw new Error('logo of ' + site + ': ' + h.siteLogo(site));
// the account picked is said in the request: its browser may hold others
if (h.sayAccount('post hello', h.state.accounts[2]) !== 'As @lea_two on clip.test: post hello') throw new Error('the account picked is not said');
if (h.sayAccount('read', h.state.accounts[1]) !== 'With my mail.test account: read') throw new Error('an account with no name is not said');
h.state.composer.target = 'browsie-2'; h.state.composer.account = 'clip.test';
must(h.renderNewThreadScreen(), ['What should Browsie do?', 'comp-chips', 'data-clear-opt="account"', '<span>@lea_two</span>'], ['Ask Browsie']);
h.state.composer.target = 'auto'; h.state.composer.account = '';
h.state.profiles.pop(); h.state.accounts = [];

const item = { identity: 'browsie', goal: 'read the prices', missing: [], notes: [], cron: '0 9 * * 1', when: 'every Monday at 09:00' };
h.state.activeAsk = { id: 7, status: 'prete', text: 'read the prices', plan: { items: [item], note: '' } };
must(h.renderNewThreadScreen(), ['Is this right?', 'every Monday at 09:00', '>Plan it<', 'Browsie'], ['0 9 * * 1', 'Which agent', 'disabled', 'comp-input']);
h.state.activeAsk.plan.items = [{ ...item, cron: '', when: 'now', missing: ['goal'] }];
must(h.renderAskCard(), ['Still missing: goal', 'disabled']);
h.state.activeAsk = { id: 7, status: 'prete', text: 'read the prices', plan: { go: true, items: [item], note: '' } };
must(h.renderNewThreadScreen(), ['Reading your request', 'read the prices'], ['Is this right?']);   // it starts by itself: no card in between
h.state.activeAsk = { id: 7, status: 'erreur', text: 'read the prices', message: '<b>no</b>' };
must(h.renderNewThreadScreen(), ['Start it as I wrote it', 'Edit it', '&lt;b&gt;no'], ['<b>no</b>']);
h.state.activeAsk = null;
// the answer once, its detail folded; the data says only what the words do not
const long = 'Oui, on y va à pied, et la route est plate.\n\n- U Express : 1,3 km\n\n## Détail\n' + 'mot '.repeat(60);
must(h.renderAnswer(long, 'k'), ['class="answer lead"', 'U Express', '<details class="more"']);
must(h.renderAnswer(long, 'k', true), ['Détail'], ['<details']);
must(h.renderAnswer('Oui, on y va à pied, et la route est plate.\n\n## Détail\ncourt', 'k'), ['court'], ['<details']);
for (const head of ['Voici.', 'You pressed “Publish”. What Browsie wrote just before:']) must(h.renderAnswer(head + '\n\n## Réponse\n' + 'mot '.repeat(60), 'k'), ['Réponse'], ['<details']);
const verdict = { kind: 'verdict', answer: 'Oui', reasons: ['à pied'], missing: 'horaires', sources: ['https://www.x.com/a', 'https://x.com/b', 'javascript:alert(1)'] };
must(h.renderOutput(1, verdict, 'Oui, à pied.'), ['Missing: horaires', '#logo-x.com', 'href="https://www.x.com/a"'], ['out-answer', 'x.com/b', 'javascript:']);
must(h.renderOutput(1, { ...verdict, answer: 'Trop cher' }, 'Oui, à pied.'), ['Trop cher']);
must(h.renderOutput(1, verdict), ['out-answer', 'à pied']);
must(h.renderOutput(1, { kind: 'record', fields: { price: '12 €' } }, 'À 12 €.'), [], ['out-kv']);
must(h.renderOutput(1, { kind: 'record', fields: { day: '12 mars', room: '2', color: 'Bleue' } }, 'Le 12 mars.'), ['Bleue']);
must(h.renderOutput(1, { kind: 'action', done: 'Réservé pour 2 à 20h' }, 'Fait.'), ['Réservé pour 2']);
must(h.renderOutput(1, { kind: 'value', value: 5, label: 'Prix TTC', url: 'https://x.com/p' }, 'Il coûte 5 €.'), ['Prix TTC', 'https://x.com/p']);
console.log('ASK_OK');
"""
        done = subprocess.run(["node", "-e", script, str(UI)], capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("ASK_OK", done.stdout)


if __name__ == "__main__":
    unittest.main()
