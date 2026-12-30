"""browsie#21: a task read from plain words with no profile asks which agent should do it.

The card offers the agents and « New agent », keeps « Create task » off until one is picked, and the chosen agent is
validated again by orchestrator.create. Standard library only: CI runs this folder with unittest discover as well as
pytest.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "browsie" / "browsie" / "static" / "ui.js"


def _item(**extra):
    out = {"identity": "", "goal": "read the prices", "sites": [], "launch": "", "launch_label": "",
           "decision": "", "egress": "", "depth": "normal", "quiet": False, "shared": False,
           "cron": "", "run_at": None, "when": "now", "notes": [], "missing": ["profile"]}
    out.update(extra)
    return out


class AskMissingAgent(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = {k: os.environ.get(k) for k in
                    ("BROWSIE_DB", "BROWSIE_SHARED_DB", "BROWSIE_HOME", "BROWSIE_CONFIG", "BROWSIE_INSTANCE")}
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
        self.con = db.connect()
        self.con.execute("insert into identities (name, cdp_port, novnc_port, created_at) values ('pro', 9301, 6081, 0)")
        self.con.commit()

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()
        for k, v in self.env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def ask(self, *items):
        now = time.time()
        cur = self.con.execute(
            "insert into asks (text, source, status, plan, created_at, updated_at) values (?,?,?,?,?,?)",
            ("do it", "the back-office", "prete", json.dumps({"items": list(items), "note": ""}), now, now))
        self.con.commit()
        return cur.lastrowid

    def test_the_chosen_agent_is_checked_and_turns_the_missing_profile_into_a_task(self):
        aid = self.ask(_item(missing=["profile"]))
        created = self.orchestrator.create(self.con, aid, "the back-office", identities=["pro"])
        self.assertEqual(created, [{"kind": "task", "id": 1}])
        row = self.con.execute("select identity, goal from tasks where id=1").fetchone()
        self.assertEqual((row["identity"], row["goal"]), ("pro", "read the prices"))

    def test_an_unknown_chosen_agent_is_refused_before_anything_is_created(self):
        aid = self.ask(_item(missing=["profile"]))
        with self.assertRaises(self.service.Refused):
            self.orchestrator.create(self.con, aid, "the back-office", identities=["nobody"])
        ask = self.orchestrator.get(self.con, aid)
        self.assertEqual(ask["status"], "prete")
        self.assertFalse(self.con.execute("select 1 from tasks").fetchone())

    def test_missing_profile_is_never_said_as_to_fill_in(self):
        aid = self.ask(_item(missing=["profile"]))
        with self.assertRaises(self.service.Refused) as caught:
            self.orchestrator.create(self.con, aid, "the back-office")
        message = str(caught.exception)
        self.assertIn("profile", message)
        self.assertNotIn("to fill in", message)
        self.assertFalse(self.con.execute("select 1 from tasks").fetchone())

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_the_card_asks_which_agent_and_keeps_create_off_until_one_is_picked(self):
        script = r"""
const fs = require('fs');
const src = fs.readFileSync(process.argv[1], 'utf8')
  .replace(/^export /gm, '')
  .replace(/\ninit\(\);\s*$/, '\n');
const fn = new Function('window', 'document', 'localStorage', 'location', 'history', 'navigator',
  'EventSource', 'fetch', src + '\nreturn { state, renderAskCard };');
const noop = () => ({});
const el = () => ({ dataset: {}, classList: { contains: () => false, toggle: noop }, addEventListener: noop,
  setAttribute: noop, getAttribute: () => null, querySelectorAll: () => [] });
const doc = { querySelector: () => el(), querySelectorAll: () => [], documentElement: { dataset: {} }, addEventListener: noop };
const h = fn({ addEventListener: noop, matchMedia: () => ({ matches: false }) }, doc,
  { getItem: () => null, setItem: noop }, { hash: '' }, {}, {}, function () {}, function () {});

h.state.profiles = [{ name: 'pro' }, { name: 'perso' }];
const item = { identity: '', goal: 'read the prices', missing: ['profile'], notes: [], cron: '', sites: [],
  launch: '', decision: '', egress: '', depth: 'normal', quiet: false, shared: false };
h.state.activeAsk = { id: 7, status: 'prete', text: 'read the prices', plan: { items: [item], note: '' } };

const waiting = h.renderAskCard();
for (const needle of ['Which agent should do this?', 'New agent', 'data-ask-agent="pro"', 'data-ask-agent="perso"'])
  if (!waiting.includes(needle)) throw new Error('missing from the card: ' + needle + '\n' + waiting);
const confirm = waiting.split('id="btn-ask-confirm"')[1].split('>')[0];
if (!/\bdisabled\b/.test(confirm)) throw new Error('Create task is still on with a missing profile:\n' + waiting);

item.identity = 'pro';
item.missing = [];
const ready = h.renderAskCard();
if (ready.includes('Which agent should do this?')) throw new Error('the card still asks for an agent:\n' + ready);
const live = ready.split('id="btn-ask-confirm"')[1].split('>')[0];
if (/\bdisabled\b/.test(live)) throw new Error('Create task stayed off after an agent was picked:\n' + ready);
console.log('ASK_CARD_OK');
"""
        done = subprocess.run(["node", "-e", script, str(UI)], capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("ASK_CARD_OK", done.stdout)


if __name__ == "__main__":
    unittest.main()
