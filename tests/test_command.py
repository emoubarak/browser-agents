"""The command as a user gets it: bin/admin and the common verbs, in a throwaway HOME (needs uv). The engine's own tests
are in browser_agents/tests."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ADMIN = Path(__file__).resolve().parents[1] / "bin" / "admin"


class Command(unittest.TestCase):
    def test_config_and_status(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            # fake systemctl and container engines: a test never reaches the live services or storage
            for name in ("systemctl", "podman", "docker", "podman-compose"):
                fake = home / "fake" / name
                fake.parent.mkdir(exist_ok=True)
                fake.write_text("#!/bin/sh\nexit 0\n")
                fake.chmod(0o755)
            env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "BROWSER_AGENTS_"))}
            env.update(HOME=str(home), BROWSER_AGENTS_HOME=str(home / "instance"), PATH=f"{home / 'fake'}:{env['PATH']}")

            def run(*args):
                return subprocess.run([str(ADMIN), *args], capture_output=True, text=True, env=env, timeout=300)

            self.assertEqual(run("config", "--path").stdout.strip(), str(home / "instance" / "config.toml"))
            status = json.loads(run("status", "--json").stdout)
            self.assertEqual({"tool", "config", "units"}, set(status))


if __name__ == "__main__":
    unittest.main()
