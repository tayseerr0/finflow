import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import BytesIO, StringIO
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from daily_plans import (BARE_SCHEMA, OTHERS, PLAN_SCHEMA, consumer_view, daily, plan_content, plan_instructions,
                         plan_with_fireworks, rule_planner)
from economy import DAILY_NEED, FULL, Settings, food_supply, supper
from fireworks_reasoning import FIREWORKS_ENDPOINT, FIREWORKS_MODEL
from experiment import SCARCITY, run
from pilot import (FIRST_PILOT, collect, compare, cost, estimate, fingerprint, judge, load, main, reasoning,
                   scenarios, show, tokens)
from strategies import frugal

PLAN = {"facts": {"food_supply": 1, "food_needed_tonight": 1, "days_left": 3, "budget": 60}, "situation": "I am short.",
        "safe_tonight": False, "last_day": False, "nights_to_cover": 2, "reason": "Stay fed.",
        "urgent_limits": {"H": 40, "S": 40, "T": 40}, "limits": {"H": 20, "S": 20, "T": 20}, "enough_food": 4}


def sound(buyer, **changes):
    """A plan whose reasoning is right for this consumer."""
    facts = consumer_view(buyer)
    return {**PLAN, "facts": {name: facts[name] for name in PLAN["facts"]}, "last_day": buyer["days_left"] == 1,
            "safe_tonight": facts["food_supply"] >= DAILY_NEED, **changes}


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
        self.assertEqual((body["model"], body["reasoning_effort"], body["temperature"]), (FIREWORKS_MODEL, "none", 1.0))
        self.assertEqual(body["messages"][0]["content"], plan_instructions())
        self.assertEqual(json.loads(body["messages"][1]["content"]), plan_content(*self.cases[0]))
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

    def test_variants_differ_in_one_thing_each(self):
        without, informed = plan_instructions(), plan_instructions(True)
        self.assertEqual(informed.replace(OTHERS, ""), without)
        self.assertNotIn("others_short", without)
        self.assertNotIn("{others}", without + informed)
        bare = plan_instructions(steps=False)
        marker = "Return these fields in this order."
        self.assertEqual(bare.split(marker)[0], without.split(marker)[0])
        for field in ("situation", "safe_tonight", "nights_to_cover"):
            self.assertNotIn(field, bare)
            self.assertNotIn(field, BARE_SCHEMA["properties"])
        self.assertNotIn("{form}", bare + without)
        for view, buyer in self.cases:
            plain, extra = plan_content(view, buyer), plan_content(view, buyer, True)
            count = extra["market"].pop("others_short_of_food")
            self.assertEqual(plain, extra)
            self.assertNotIn("short_of_food", plain["market"])
            self.assertEqual(count, view["short_of_food"] - (food_supply(buyer) < DAILY_NEED))
            self.assertTrue(0 <= count < view["consumers"])

    def test_market_view_reports_yesterday(self):
        seen = []

        def record(view, buyer):
            seen.append((buyer["days_left"], view["yesterday"]))
            return rule_planner(frugal)(view, buyer)
        days = run(SCARCITY, daily(record))
        views = dict(seen)
        self.assertIsNone(views[SCARCITY.days])
        for day in days[:-1]:
            view = views[SCARCITY.days - day["day"]]
            for kind in "HST":
                lots = [lot for lot in day["lots"] if lot["type"] == kind]
                prices = [lot["price"] for lot in lots if lot["winner"] is not None]
                self.assertEqual((view[kind]["sold"], view[kind]["thrown_away"]), (len(prices), len(lots) - len(prices)))
                self.assertEqual((view[kind]["lowest"], view[kind]["highest"]),
                                 (min(prices, default=None), max(prices, default=None)))

    @patch("gemini_reasoning.urlopen")
    def test_simulated_pilot_on_both_providers(self, send):
        cases = self.cases[:10]

        def answers(wrap):
            # Same rotation as collect. Variant B wants less food and C has no steps.
            replies = {"A": lambda buyer: sound(buyer), "B": lambda buyer: sound(buyer, enough_food=3, nights_to_cover=1),
                       "C": lambda buyer: {key: PLAN[key] for key in BARE_SCHEMA["properties"]}}
            return [wrap(replies[variant](buyer))
                    for n, (_, buyer) in enumerate(cases) for variant in ("ABC", "BCA", "CAB")[n % 3]]
        with redirect_stdout(StringIO()):
            send.side_effect = answers(gemini)
            first = collect("gemini", "offline-only", 60, self.folder / "g.jsonl", cases, pause=0)
            send.side_effect = [HTTPError("url", 503, "busy", {}, None)] + answers(fireworks)
            second = collect("fireworks", "offline-only", 70, self.folder / "f.jsonl", cases, pause=0)
        for path in (first, second):
            self.assertNotIn("offline-only", path.read_text())
        text = compare(load(first, cases) + load(second, cases), cases)
        self.assertIn("| gemini-3.5-flash-lite | 3A | 10 of 10 | 10 of 10 |", text)
        self.assertIn("| deepseek-v4p1-flash-1214 | 3A | 9 of 10 | 10 of 10 |", text)
        self.assertIn("| deepseek-v4p1-flash-1214 | 3B | 10 of 10 | 10 of 10 |", text)
        self.assertIn("| 7,000 | 1,000 | $0.005 |", text)
        self.assertIn("on the 10 scenarios", text)
        self.assertIn("| gemini-3.5-flash-lite | 3B | 0 | 0 | 0 | 10 of 10 | 0 of 10 | 10 of 10 |", text)
        self.assertRegex(text, r"Starving, others too \| 5 \| 0.00 ± 0.00 \| -1.00 ± 0.00 \|")
        self.assertIn("(A minus C)", text)
        self.assertEqual(json.loads(second.read_text().splitlines()[0])["temperature"], 1.0)
        shown = show(first, 1, cases)
        self.assertEqual(shown.count("others_short_of_food"), 1)
        self.assertEqual(shown.count("First wrong step: none"), 2)
        self.assertEqual(shown.count("Answered"), 3)
        with self.assertRaises(SystemExit):
            load(first, self.cases)
        with self.assertRaises(FileExistsError):
            collect("gemini", "offline-only", 60, first, cases, pause=0)

    def test_reasoning_names_the_first_wrong_step(self):
        view, buyer = next(case for case in self.cases if food_supply(case[1]) < DAILY_NEED and case[1]["days_left"] > 1)
        plan = sound(buyer)
        self.assertIsNone(reasoning(view, buyer, plan))
        for step, change in (("misread", {"facts": {**plan["facts"], "days_left": 1}, "last_day": True}),
                             ("conclusion", {"last_day": True}), ("conclusion", {"safe_tonight": True}),
                             ("contradiction", {"nights_to_cover": 3}), ("contradiction", {"enough_food": 2}),
                             ("contradiction", {"urgent_limits": {"H": 1, "S": 1, "T": 1}})):
            self.assertEqual(reasoning(view, buyer, {**plan, **change}), step, change)
        view, buyer = next(case for case in self.cases if food_supply(case[1]) == DAILY_NEED)
        # Spare food is a margin.
        self.assertIsNone(reasoning(view, buyer, sound(buyer, nights_to_cover=1, enough_food=6)))
        # A safe consumer may stop at once, as long as it only wants tonight covered.
        self.assertIsNone(reasoning(view, buyer, sound(buyer, nights_to_cover=1, enough_food=0)))

    def test_first_pilot_can_be_compared_with_new_runs(self):
        path = self.folder / "old.jsonl"
        header = {"provider": "gemini", "model": "gemini-3.5-flash-lite", "scenarios": FIRST_PILOT}
        path.write_text(json.dumps(header) + "\n")
        self.assertEqual(load(path, self.cases)[0][0]["prompt"], "1")
        # A change to these scenarios would make the finished runs impossible to compare.
        self.assertEqual(fingerprint(self.cases), "c2eecc81732d4db0")
        with self.assertRaises(SystemExit):
            load(path, self.cases[:10])

    def test_consumer_view_agrees_with_the_economy(self):
        # Every pantry that 2-night fish allow: today's stock was bought yesterday.
        config = Settings()
        for food in range(FULL + 1):
            for stock in range(4):
                buyer = {**self.cases[0][1], "food": food, "inventory": {"H": stock, "S": 0, "T": 0},
                         "stock_ages": [1] * stock}
                view = consumer_view(buyer)
                person = {"id": 1, "food": food, "hunger": 0, "death": None, "meals": 0, "preference": "T",
                          "stock": [{"type": "H", "day": 1} for _ in range(stock)]}
                nights = 0
                while person["death"] is None:
                    supper(config, [person], 2 + nights)
                    nights += person["death"] is None
                with self.subTest(food=food, stock=stock):
                    self.assertEqual(view["food_needed_tonight"] == 0, nights > 0)
                    # Two points last one night, unless fish spoil first.
                    self.assertLessEqual(nights, view["nights_covered"])
                    if food + stock <= FULL + DAILY_NEED:
                        self.assertEqual(nights, view["nights_covered"])
        self.assertFalse({"policy", "scarcity", "hunger", "merchant_id"} & view.keys())
        self.assertEqual(view["food_per_fish"], {"H": 1, "S": 1, "T": 1})
        bonus = consumer_view({**buyer, "preference": "T", "preferred_bonus": True})
        self.assertEqual(bonus["food_per_fish"], {"H": 1, "S": 1, "T": 2})

    @patch("gemini_reasoning.urlopen")
    def test_request_limit_holds_when_everything_fails(self, send):
        send.side_effect = lambda *args, **kwargs: (_ for _ in ()).throw(HTTPError("url", 503, "busy", {}, None))
        with redirect_stdout(StringIO()) as output:
            path = collect("gemini", "offline-only", 11, self.folder / "x.jsonl", self.cases, pause=0)
        self.assertEqual(send.call_count, 6)
        self.assertIn("Stopped after 1 scenarios", output.getvalue())
        self.assertIn("| 3B | 0 of 1 | 0 of 1 |", compare(load(path, self.cases), self.cases))

    def test_judge(self):
        view = {"floor": 15, "opening_prices": {"H": 40, "S": 40}}
        hungry = {"food": 1, "inventory": {"H": 0, "S": 0, "T": 0}, "preference": "H", "preferred_bonus": False, "budget": 60,
                  "days_left": 3}
        self.assertIs(judge(view, hungry, PLAN)["starves"], False)
        self.assertTrue(judge(view, hungry, {**PLAN, "urgent_limits": {"H": 40, "S": 0, "T": 0}})["starves"])
        self.assertTrue(judge(view, hungry, {**PLAN, "enough_food": 1})["starves"])
        self.assertIsNone(judge(view, {**hungry, "budget": 14}, PLAN)["starves"])
        safe = judge(view, {**hungry, "food": 2}, PLAN)
        self.assertEqual((safe["starves"], safe["misread"], safe["backwards"]), (None, None, False))
        self.assertEqual((safe["safe_boldness"], safe["urgent_boldness"], safe["one_night"]), (0.2, None, False))
        stopped = judge(view, {**hungry, "food": 2}, {**PLAN, "enough_food": 2})
        self.assertEqual((stopped["safe_boldness"], stopped["one_night"]), (0, True))
        self.assertIsNone(judge(view, {**hungry, "days_left": 1}, PLAN)["one_night"])
        self.assertEqual(judge(view, hungry, PLAN)["urgent_boldness"], 1)
        dear = {**PLAN, "urgent_limits": {"H": 40, "S": 30, "T": 0}}
        self.assertEqual(judge(view, hungry, dear)["premium"], 10)
        self.assertIsNone(judge(view, {**hungry, "preferred_bonus": True}, dear)["premium"])
        for reason, misread in (("Survival is guaranteed for tonight.", True), ("Tonight is already safe.", True),
                                ("I need food to survive tonight.", False), ("Once dinner is covered I stop.", False)):
            self.assertIs(judge(view, hungry, {**PLAN, "reason": reason})["misread"], misread, reason)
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
