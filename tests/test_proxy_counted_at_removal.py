"""Issue #40: a worker that lives less than the reconciler's 10 minutes was billed by the proxy and never counted.
The driver reads the relay's counter one last time before it stops or removes a worker.

The container engine and the relay are fakes. Standard library only, like the rest of this folder.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class Relay:
    """The container engine with one proxied worker, pro-t1, and the counter of its relay."""

    def __init__(self):
        self.running, self.answers, self.reads = True, True, []
        self.stats = {"up": 1000, "down": 4000, "since": 100.5}

    def run(self, cmd, **kw):
        out = ""
        if "ps" in cmd:
            if "--format" in cmd:   # the timer: names of the running containers
                out = "browsie_worker-pro-t1_1\n" if self.running else ""
            elif "label=com.docker.compose.service=worker-pro-t1" in cmd and (self.running or "-aq" in cmd):
                out = "abc123\n"
        elif "exec" in cmd:
            self.reads.append((cmd, kw, self.running))
            if not self.answers:
                raise subprocess.TimeoutExpired(cmd, kw["timeout"])
            out = json.dumps(self.stats)
        elif "stop" in cmd or "rm" in cmd:
            self.running = False
        return subprocess.CompletedProcess(cmd, 0, out, "")


class ProxyCountedAtRemoval(unittest.TestCase):
    def setUp(self):
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        tmp = Path(tmpdir.name)
        env = patch.dict(os.environ, {"BROWSIE_DB": str(tmp / "state.db"), "BROWSIE_SHARED_DB": str(tmp / "shared.db"),
                                      "BROWSIE_HOME": str(tmp), "BROWSIE_INSTANCE": "browsie"})
        env.start()
        self.addCleanup(env.stop)
        if str(ROOT / "browsie") not in sys.path:
            sys.path.insert(0, str(ROOT / "browsie"))
        from browsie import db, egress, reconciler, runtime
        self.db, self.egress, self.reconciler = db, egress, reconciler
        self.driver = runtime.ComposeDriver()
        self.relay = Relay()
        for target, name, value in ((subprocess, "run", self.relay.run), (runtime, "DATA", tmp / "data"),
                                    (runtime, "engine", lambda: "podman"), (reconciler, "engine", lambda: "podman"),
                                    (reconciler, "_use_seen", float("-inf"))):
            p = patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)
        con = db.connect()
        con.execute("insert into identities (name, cdp_port, novnc_port, proxy, created_at) "
                    "values ('pro-t1', 9399, 7399, 'residential', 0)")
        con.commit()
        con.close()

    def rows(self):
        sh = self.db.shared()
        try:
            return [tuple(r) for r in sh.execute("select worker, bytes from proxy_usage_day")]
        finally:
            sh.close()

    def test_a_worker_the_timer_never_saw_has_its_row(self):
        for how, end in (("stop", lambda: self.driver.stop("pro-t1")),
                         ("remove", lambda: self.driver.remove("pro-t1", purge=False))):
            with self.subTest(how=how):
                self.relay.running = True
                self.relay.stats["since"] += 1   # a new relay each time
                before = self.egress.proxy_bytes(31)
                end()
                self.assertFalse(self.relay.running)
                self.assertTrue(self.relay.reads[-1][2], "the counter is read while the worker is still up")
                self.assertEqual(self.egress.proxy_bytes(31) - before, 5000)
        self.assertEqual(self.rows(), [("pro-t1", 10000)])

    def test_read_by_the_timer_and_at_removal_is_counted_once(self):
        self.reconciler.proxy_usage_once()
        self.relay.stats.update(up=1500, down=6000)
        self.driver.stop("pro-t1")
        self.driver.remove("pro-t1", purge=False)
        self.assertEqual(self.rows(), [("pro-t1", 7500)])

    def test_a_relay_that_does_not_answer_never_blocks_the_removal(self):
        self.relay.answers = False
        self.driver.remove("pro-t1", purge=False)
        self.assertFalse(self.relay.running)
        self.assertEqual(len(self.relay.reads), 1)
        cmd, kw, _ = self.relay.reads[0]
        self.assertIn("--max-time", cmd)
        self.assertLessEqual(kw["timeout"], 5)
        self.assertEqual(self.rows(), [])


if __name__ == "__main__":
    unittest.main()
