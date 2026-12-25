import json
import subprocess
import sys
import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path

from economy import Settings, simulate
from local_auction import run_local_auction
from tools.build_demo import PRESETS, build

# Fails on any import of LangGraph, which Pyodide cannot load.
RUN = """
import sys
sys.modules["langgraph"] = sys.modules["langsmith"] = None
sys.path.insert(0, sys.argv[1])
import bridge
bridge.run(sys.argv[2], print)
"""


class DemoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.site = Path(folder.name) / "site"
        build(cls.site)

    def test_packed_engine_matches_langgraph_without_importing_it(self):
        for config in (Settings(days=3), Settings(days=4, catch_min=6, catch_max=8, policy="baseline", bonus=True)):
            with self.subTest(config=config):
                # -I keeps the repository itself off the import path.
                result = subprocess.run(
                    [sys.executable, "-I", "-c", RUN, str(self.site / "engine.zip"), json.dumps(asdict(config))],
                    capture_output=True, text=True, check=True)
                *days, last = [json.loads(line) for line in result.stdout.splitlines()]
                self.assertEqual([record["day"] for record in days], json.loads(json.dumps(list(simulate(config)))))
                self.assertIn("seconds", last)

    def test_both_backends_offer_the_same_exports(self):
        def exports(path):
            return sorted(line.split("=")[0].split("(")[0] for line in path.read_text(encoding="utf-8").splitlines()
                          if line.startswith("export"))
        root = Path(__file__).resolve().parents[1]
        self.assertEqual(exports(root / "web/backend.js"), exports(root / "demo/backend.js"))

    def test_presets_keep_their_promises(self):
        def survivors(name):
            *_, last = simulate(PRESETS[name], auction=run_local_auction)
            return last["alive"]
        self.assertEqual({name: survivors(name) for name in PRESETS}, {
            "Learn": 4, "Easy": 9, "Medium": 7, "Hard": 5})

    def test_opening_run_is_complete(self):
        run = json.loads((self.site / "opening.json").read_text())
        self.assertEqual(run["engine"], "LangGraph")
        self.assertEqual(len(run["days"]), run["config"]["days"])

    def test_build_refuses_to_replace_another_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            keep = Path(folder) / "keep.txt"
            keep.write_text("mine")
            with self.assertRaises(SystemExit):
                build(Path(folder))
            self.assertTrue(keep.exists())


if __name__ == "__main__":
    unittest.main()
