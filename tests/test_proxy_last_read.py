"""A proxied worker's relay counter is read one last time before the worker goes (#40): a task shorter than the
reconciler's timer is billed too, nothing is billed twice, and a silent relay never holds a removal.

Standard library only: CI runs this folder with unittest discover as well as pytest.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]


class LastProxyRead(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.patch(mock.patch.dict(os.environ, {"BROWSIE_DB": str(Path(tmp.name) / "state.db"),
                                                "BROWSIE_SHARED_DB": str(Path(tmp.name) / "shared.db"),
                                                "BROWSIE_CONFIG": str(Path(tmp.name) / "config.toml")}))
        if str(ROOT / "browsie") not in sys.path:
            sys.path.insert(0, str(ROOT / "browsie"))
        from browsie import db, reconciler, runtime
        self.db, self.reconciler, self.runtime = db, reconciler, runtime
        for module in (runtime, reconciler):
            self.patch(mock.patch.object(module, "engine", lambda: "podman"))
        self.patch(mock.patch.object(runtime, "MAIN", True))
        self.patch(mock.patch.object(reconciler, "PROXY_USE_MIN", 0))
        self.patch(mock.patch.object(reconciler, "_use_seen", 0.0))
        self.patch(mock.patch.object(subprocess, "run", self.fake_engine))
        con = db.connect()
        con.execute("insert into identities (name, cdp_port, novnc_port, proxy, created_at) "
                    "values ('pro-t1', 9399, 7399, 'residential', 0)")
        con.commit()
        con.close()
        self.used, self.since, self.silent = 6000, 1.5, False   # the fake relay
        self.done, self.waits = [], []                          # what the engine was asked, the reads' time limits

    def patch(self, patcher):
        patcher.start()
        self.addCleanup(patcher.stop)

    def fake_engine(self, argv, **kw):
        verb, out = argv[1], ""
        if verb == "ps":
            if "--format" in argv:
                out = "browsie_worker-pro-t1_1\n"
            elif "label=com.docker.compose.service=worker-pro-t1" in argv:
                out = "w1\n"
        elif verb == "exec":
            self.done.append("read")
            self.waits.append(kw.get("timeout"))
            if self.silent:
                raise subprocess.TimeoutExpired(argv, kw.get("timeout"))
            out = json.dumps({"up": 1000, "down": self.used - 1000, "since": self.since})
        else:
            self.done.append(verb)
        return subprocess.CompletedProcess(argv, 0, out, "")

    def billed(self):
        sh = self.db.shared()
        try:
            return {r["worker"]: r["bytes"] for r in sh.execute("select worker, bytes from proxy_usage_day")}
        finally:
            sh.close()

    def test_a_worker_gone_before_the_timer_is_counted(self):
        self.runtime.ComposeDriver().remove("pro-t1", purge=False)
        self.assertEqual(self.billed(), {"pro-t1": 6000})
        self.assertEqual(self.done, ["read", "rm"])

    def test_a_stop_reads_the_relay_first(self):
        self.runtime.ComposeDriver().stop("pro-t1")
        self.assertEqual(self.billed(), {"pro-t1": 6000})
        self.assertEqual(self.done, ["read", "stop"])

    def test_the_timer_and_the_removal_count_each_byte_once(self):
        self.reconciler.proxy_usage_once()
        self.used = 9000
        self.runtime.ComposeDriver().remove("pro-t1", purge=False)
        self.assertEqual(self.billed(), {"pro-t1": 9000})

    def test_an_older_reading_arriving_late_adds_nothing(self):
        for self.used in (9000, 6000, 9500):
            self.runtime.count_proxy_use("podman", "w1", "pro-t1")
        self.assertEqual(self.billed(), {"pro-t1": 9500})

    def test_a_restarted_relay_counts_from_zero_even_past_the_old_figure(self):
        self.runtime.ComposeDriver().stop("pro-t1")
        self.used, self.since = 7000, 2.5
        self.runtime.ComposeDriver().remove("pro-t1", purge=False)
        self.assertEqual(self.billed(), {"pro-t1": 13000})

    def test_two_instances_with_a_worker_of_the_same_name_do_not_recount_each_other(self):
        for self.runtime.MAIN, self.since in ((True, 1.5), (False, 2.5), (True, 1.5), (False, 2.5)):
            self.runtime.count_proxy_use("podman", "w1", "pro-t1")
        self.assertEqual(self.billed(), {"pro-t1": 12000})

    def test_a_silent_relay_does_not_block_the_removal(self):
        self.silent = True
        self.runtime.ComposeDriver().remove("pro-t1", purge=False)
        self.assertEqual(self.done, ["read", "rm"])
        self.assertTrue(self.waits[0] and self.waits[0] <= 5)
        self.assertEqual(self.billed(), {})


if __name__ == "__main__":
    unittest.main()
