import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import BytesIO, StringIO
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from daily_plans import PLAN_INSTRUCTIONS, PLAN_SCHEMA, plan_with_fireworks
from economy import DAILY_NEED, food_supply
from fireworks_reasoning import FIREWORKS_ENDPOINT, FIREWORKS_MODEL
from pilot import collect, compare, cost, estimate, judge, load, main, scenarios, tokens

PLAN = {"urgent_limits": {"H": 40, "S": 40, "T": 40}, "limits": {"H": 20, "S": 20, "T": 20},
        "enough_food": 4, "reason": "Stay fed."}


def fireworks(answer, finish="stop"):
    return BytesIO(json.dumps({"choices": [{"finish_reason": finish, "message": {"content": json.dumps(answer)}}],
                               "usage": {"prompt_tokens": 600, "completion_tokens": 80, "total_tokens": 680}}).encode())


def gemini(answer):
    return BytesIO(json.dumps({"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": json.dumps(answer)}]}}],
                               "usageMetadata": {"promptTokenCount": 700, "candidatesTokenCount": 90,
                                                 "thoughtsTokenCount": 10}}).encode())


class PilotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = scenarios()

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        pause = patch("gemini_reasoning.sleep")
        pause.start()
        self.addCleanup(pause.stop)

    def test_scenarios_are_fixed_and_balanced(self):
        self.assertEqual(self.cases, scenarios())
        self.assertEqual(len(self.cases), 100)
        self.assertEqual(sum(food_supply(buyer) < DAILY_NEED for _, buyer in self.cases), 50)
        self.assertEqual(len({json.dumps(case) for case in self.cases}), 100)

    @patch("gemini_reasoning.urlopen")
    def test_fireworks_request(self, send):
        send.return_value = fireworks(PLAN)
        plan = plan_with_fireworks(*self.cases[0], api_key="offline-only")
        self.assertEqual(plan["status"], "llm")
        self.assertEqual(plan["limits"], PLAN["limits"])
        request = send.call_args.args[0]
        body = json.loads(request.data)
        self.assertEqual(request.full_url, FIREWORKS_ENDPOINT)
        self.assertEqual(request.get_header("Authorization"), "Bearer offline-only")
        self.assertNotIn("offline-only", request.data.decode())
        self.assertEqual((body["model"], body["reasoning_effort"]), (FIREWORKS_MODEL, "none"))
        self.assertEqual(body["messages"][0]["content"], PLAN_INSTRUCTIONS)
        self.assertFalse({"policy", "scarcity"} & json.loads(body["messages"][1]["content"])["consumer"].keys())
        self.assertEqual(body["response_format"]["json_schema"]["schema"], PLAN_SCHEMA)

    @patch("gemini_reasoning.urlopen")
    def test_fireworks_failures_are_not_decisions(self, send):
        for replies, status in (([fireworks(PLAN, "length")], "invalid_response"),
                                ([fireworks({**PLAN, "enough_food": -1})], "invalid_response"),
                                ([HTTPError("url", 401, "no", {}, None)], "provider_error"),
                                ([HTTPError("url", 429, "slow", {}, None) for _ in range(2)], "provider_rate_limit")):
            send.reset_mock()
            send.side_effect = replies
            plan = plan_with_fireworks(*self.cases[0], api_key="offline-only")
            self.assertEqual((plan["status"], send.call_count), (status, len(replies)))

    @patch("gemini_reasoning.urlopen")
    def test_simulated_pilot_on_both_providers(self, send):
        cases = self.cases[:10]
        send.side_effect = [gemini(PLAN) for _ in cases]
        first = collect("gemini", "offline-only", 20, self.folder / "g.jsonl", cases, pause=0)
        send.side_effect = [HTTPError("url", 503, "busy", {}, None)] + [fireworks(PLAN) for _ in cases]
        second = collect("fireworks", "offline-only", 20, self.folder / "f.jsonl", cases, pause=0)
        for path in (first, second):
            self.assertNotIn("offline-only", path.read_text())
        text = compare([load(first, cases), load(second, cases)], cases)
        self.assertIn("| gemini-3.5-flash-lite | 10 of 10 | 10 of 10 |", text)
        self.assertIn("| deepseek-v4p1-flash-1214 | 9 of 10 | 10 of 10 |", text)
        self.assertIn("| 7,000 | 1,000 | $0.005 |", text)
        self.assertIn("on the 10 scenarios", text)
        with self.assertRaises(SystemExit):
            load(first, self.cases)
        with self.assertRaises(FileExistsError):
            collect("gemini", "offline-only", 20, first, cases, pause=0)

    @patch("gemini_reasoning.urlopen")
    def test_request_limit_holds_when_everything_fails(self, send):
        send.side_effect = lambda *args, **kwargs: (_ for _ in ()).throw(HTTPError("url", 503, "busy", {}, None))
        with redirect_stdout(StringIO()) as output:
            path = collect("gemini", "offline-only", 5, self.folder / "x.jsonl", self.cases, pause=0)
        self.assertEqual(send.call_count, 4)
        self.assertIn("Stopped after 2 scenarios", output.getvalue())
        self.assertIn("| 0 of 2 | 0 of 2 |", compare([load(path, self.cases)], self.cases))

    def test_judge(self):
        view = {"floor": 15, "opening_prices": {"H": 40, "S": 40}}
        hungry = {"food": 1, "inventory": {"H": 0, "S": 0, "T": 0}, "preference": "H", "preferred_bonus": False, "budget": 60}
        self.assertIs(judge(view, hungry, PLAN)["starves"], False)
        self.assertTrue(judge(view, hungry, {**PLAN, "urgent_limits": {"H": 40, "S": 0, "T": 0}})["starves"])
        self.assertTrue(judge(view, hungry, {**PLAN, "enough_food": 1})["starves"])
        self.assertIsNone(judge(view, {**hungry, "budget": 14}, PLAN)["starves"])
        safe = judge(view, {**hungry, "food": 2}, PLAN)
        self.assertEqual((safe["starves"], safe["backwards"], safe["boldness"]), (None, False, 0.2))
        self.assertTrue(judge(view, hungry, {**PLAN, "limits": {"H": 41, "S": 0, "T": 0}})["backwards"])

    def test_tokens_and_cost(self):
        self.assertEqual(tokens(json.load(gemini(PLAN))), (700, 100))
        self.assertEqual(tokens(json.load(fireworks(PLAN))), (600, 80))
        self.assertEqual(tokens({}), (0, 0))
        self.assertAlmostEqual(cost("gemini", (1_000_000, 1_000_000)), 2.80)

    @patch("gemini_reasoning.urlopen")
    def test_nothing_is_sent_without_an_explicit_run(self, send):
        with patch("sys.argv", ["pilot.py", "--count", "4"]), redirect_stdout(StringIO()) as output:
            main()
        self.assertIn("No calls were made", output.getvalue())
        with patch("sys.argv", ["pilot.py", "--run", "gemini"]), patch("sys.stderr", StringIO()):
            self.assertRaises(SystemExit, main)
        with patch("sys.argv", ["pilot.py", "--run", "fireworks", "--max-requests", "4"]), \
                patch.dict("os.environ", {"FIREWORKS_API_KEY": ""}):
            self.assertRaises(SystemExit, main)
        send.assert_not_called()
        self.assertIn("| fireworks |", estimate(self.cases))


if __name__ == "__main__":
    unittest.main()
