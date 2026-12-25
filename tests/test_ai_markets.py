import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import BytesIO, StringIO
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError

import ai_markets
from ai_markets import SEEDS, collect, main, play, read, replay, report
from daily_plans import rule_planner
from economy import DAILY_NEED
from strategies import frugal


def model(request, **_):
    """Stand in for a provider: reason correctly and bid by the frugal rule."""
    sent = json.loads(json.loads(request.data)["messages"][1]["content"])
    view, me = sent["market"], sent["consumer"]
    buyer = {"merchant_id": 1, "budget": me["budget"], "preference": me["preferred_species"], "inventory": me["stock"],
             "personality": me["personality"], "hunger": DAILY_NEED - min(DAILY_NEED, me["food_level"]),
             "food": me["food_level"], "preferred_bonus": False, "policy": "frugal", "scarcity": False}
    plan = rule_planner(frugal)(view, buyer)
    answer = {"facts": {name: me[name] for name in ("food_supply", "food_needed_tonight", "days_left", "budget")},
              "situation": "Simulated.", "safe_tonight": me["food_supply"] >= DAILY_NEED, "last_day": me["days_left"] == 1,
              "nights_to_cover": 2, "reason": "Simulated.",
              **{key: plan[key] for key in ("urgent_limits", "limits", "enough_food")}}
    return BytesIO(json.dumps({"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(answer)}}],
                               "usage": {"prompt_tokens": 1000, "completion_tokens": 100}}).encode())


class AiMarketTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "market.jsonl"
        for target, value in (("gemini_reasoning.sleep", None), ("ai_markets.SEEDS", SEEDS[:2])):
            patcher = patch(target) if value is None else patch(target, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def collect(self, limit):
        with redirect_stdout(StringIO()) as output:
            done = collect("fireworks", "offline-only", limit, self.path, pause=0)
        return done, output.getvalue()

    @patch("gemini_reasoning.urlopen", side_effect=model)
    def test_interrupted_run_continues_to_the_same_result(self, send):
        # The stand-in bids by the frugal rule, so its markets must match that rule's exactly.
        expected = {seed: play(seed, lambda day, view, buyer: rule_planner(frugal)(view, buyer)) for seed in SEEDS[:2]}
        done, output = self.collect(150)
        self.assertFalse(done)
        self.assertIn("147 plans are saved", output)
        self.assertEqual(send.call_count, 147)
        plans = read(self.path)[1]
        self.assertIsNotNone(replay(SEEDS[0], plans))
        self.assertIsNone(replay(SEEDS[1], plans))
        self.assertIn("1 of 2", report([self.path]))
        # A killed run can leave half a line behind.
        with self.path.open("a") as file:
            file.write('{"seed": 200, "da')
        self.assertEqual(read(self.path)[1], plans)
        self.assertTrue(self.collect(200)[0])
        _, plans, replies = read(self.path)
        self.assertEqual(send.call_count, len(plans))
        self.assertEqual(len(replies), len(plans))
        for seed, days in expected.items():
            self.assertEqual([day["people"] for day in replay(seed, plans)], [day["people"] for day in days])
        # A finished run asks for nothing more.
        calls = send.call_count
        self.assertTrue(self.collect(200)[0])
        self.assertEqual(send.call_count, calls)
        text = report([self.path])
        model_row, rule_row = (next(line for line in text.splitlines() if line.startswith(f"| {name}"))
                               for name in ("deepseek", "Frugal rule"))
        self.assertEqual(model_row.split("|")[2:], rule_row.split("|")[2:])
        self.assertIn(f"| 2 of 2 | {len(plans)} of {len(plans)} | 0 of {len(plans)} | 0 of {len(plans)} |", text)
        self.assertNotIn("offline-only", self.path.read_text())

    @patch("gemini_reasoning.urlopen")
    def test_provider_problems_pause_the_run_and_are_not_saved(self, send):
        for error, calls in ((429, 4), (503, 4), (401, 2), (None, 2)):
            def fail(*args, error=error, **kwargs):
                raise HTTPError("url", error, "no", {}, None) if error else URLError("offline")
            send.reset_mock()
            send.side_effect = fail
            done, output = self.collect(50)
            self.assertFalse(done)
            self.assertIn(f"HTTP {error}" if error else "network", output)
            self.assertEqual(send.call_count, calls)
            self.assertEqual(read(self.path)[1], {})

    @patch("gemini_reasoning.urlopen")
    def test_broken_answers_count_as_no_plan_within_the_limit(self, send):
        send.side_effect = lambda *args, **kwargs: BytesIO(b'{"choices": []}')
        self.assertFalse(self.collect(9)[0])
        self.assertEqual(send.call_count, 6)
        plans = read(self.path)[1]
        self.assertEqual([plan["status"] for plan in plans.values()], ["invalid_response"] * 3)
        self.assertEqual(report([self.path]), "No market is finished yet.")

    def test_other_rules_are_refused(self):
        with patch("gemini_reasoning.urlopen", side_effect=model):
            self.collect(8)
        with patch("ai_markets.plan_instructions", return_value="Another prompt."), self.assertRaises(SystemExit):
            read(self.path)
        # A change to the rules counts too, even with the same settings.
        with patch("economy.DAILY_NEED", 1), self.assertRaises(SystemExit):
            read(self.path)
        with self.assertRaises(SystemExit):
            collect("gemini", "offline-only", 8, self.path, pause=0)

    @patch("gemini_reasoning.urlopen")
    def test_nothing_is_sent_without_an_explicit_run(self, send):
        with patch("sys.argv", ["ai_markets.py"]), redirect_stdout(StringIO()) as output:
            main()
        self.assertIn("No calls were made", output.getvalue())
        with patch("sys.argv", ["ai_markets.py", "--run", "gemini"]), patch("sys.stderr", StringIO()):
            self.assertRaises(SystemExit, main)
        with patch("sys.argv", ["ai_markets.py", "--run", "gemini", "--max-requests", "9"]), \
                patch.dict("os.environ", {"GEMINI_API_KEY": ""}):
            self.assertRaises(SystemExit, main)
        send.assert_not_called()
        self.assertEqual(ai_markets.PLANS, 120)


if __name__ == "__main__":
    unittest.main()
