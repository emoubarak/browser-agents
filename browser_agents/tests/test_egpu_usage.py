"""« Modèle local » et l'arbitre egpu de la RTX (browser-agents#48) : le run tient le verrou partagé, et il est refusé
pendant une réservation de la RTX."""
import json, os, tempfile, unittest
from pathlib import Path

from browser_agents import launcher

EGPU = Path.home() / "repos" / "emoubarak-lab" / "bin" / "egpu"


@unittest.skipUnless(EGPU.exists(), "egpu absent de cette machine")
class EgpuUsage(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        os.environ["EGPU_RUN"] = self.d
        self.local = launcher.LOCAL
        self.assertTrue((launcher.engine_entry(self.local) or {}).get("local"))

    def tearDown(self):
        os.environ.pop("EGPU_RUN", None)

    def test_verrou_tenu_pendant_le_run(self):
        with launcher.egpu_usage(self.local):
            m = launcher._egpu()
            self.assertEqual(m.usages(), [os.getpid()])
        self.assertEqual(launcher._egpu().usages(), [])

    def test_refuse_pendant_une_reservation(self):
        m = launcher._egpu()
        id_, fd, b = m.ouvrir_bail("gpu", "face swap", 60, None, True)
        try:
            with self.assertRaises(RuntimeError) as c:
                with launcher.egpu_usage(self.local):
                    pass
            self.assertIn("face swap", str(c.exception))
        finally:
            os.close(fd)

    def test_moteur_claude_sans_egpu(self):
        autre = launcher.DEFAULT_ENGINE
        with launcher.egpu_usage(autre):
            self.assertEqual(launcher._egpu().usages(), [])


if __name__ == "__main__":
    unittest.main()
