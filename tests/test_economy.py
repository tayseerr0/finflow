import json
import unittest
from io import BytesIO
from unittest.mock import patch

from economy import Settings, simulate
from live_market import LiveMarket


class EconomyTests(unittest.TestCase):
    def test_seeded_replay_and_accounting(self):
        config = Settings(days=4, consumers=4, fishers=2, catch_min=2, catch_max=4)
        days = list(simulate(config))
        self.assertEqual(days, list(simulate(config)))
        money = config.cash * config.consumers
        remaining = set()
        seen = set()
        for day in days:
            money += sum(p["death"] is None for p in day["morning"]) * config.income
            self.assertEqual(money, sum(p["budget"] for p in day["people"]) +
                             sum(b["revenue"] for b in day["fleet"]))
            self.assertEqual(len(day["lots"]), sum(day["catches"]))
            for lot in day["lots"]:
                self.assertNotIn(lot["product"], seen)
                seen.add(lot["product"])
                if lot["winner"]:
                    remaining.add(lot["product"])
                    self.assertEqual(lot["price"], lot["prices"][-1])
                    self.assertIn(lot["winner"], [b["id"] for b in lot["rounds"][-1]
                                                  if b["action"] == "BUY"])
                else:
                    self.assertEqual(lot["prices"][-1], config.floor)
                    self.assertEqual(lot["price"], 0)
            for item in day["meals"] + day["spoiled"]:
                remaining.remove(item["id"])
            self.assertEqual(remaining, {i["id"] for p in day["people"] for i in p["stock"]})
            self.assertTrue(all(p["budget"] >= 0 for p in day["people"]))

    def test_no_catch_stops_at_extinction(self):
        days = list(simulate(Settings(days=6, catch_min=0, catch_max=0, hunger_limit=2)))
        self.assertEqual([d["alive"] for d in days], [12, 0])
        self.assertEqual(len(days[-1]["deaths"]), 12)

    def test_dead_merchants_leave_market(self):
        days = list(simulate(Settings(days=3, fishers=1, consumers=3, catch_min=1,
                                      catch_max=1, hunger_limit=1)))
        survivor = days[0]["lots"][0]["winner"]
        self.assertEqual(days[0]["alive"], 1)
        for day in days[1:]:
            self.assertEqual([b["id"] for b in day["lots"][0]["rounds"][0]], [survivor])

    def test_spoilage_and_floor(self):
        day, = simulate(Settings(days=1, consumers=1, fishers=1, cash=300, shelf_life=1,
                                 catch_min=8, catch_max=8, policy="baseline"))
        self.assertGreater(len(day["spoiled"]), 0)
        self.assertFalse(day["people"][0]["stock"])
        self.assertEqual(len(day["meals"]), 1)

    @patch.dict("os.environ", {"GEMINI_API_KEY": "offline-only"})
    @patch("gemini_reasoning.urlopen")
    def test_explicit_live_allowance_and_offline_reply(self, transport):
        live = LiveMarket(10)
        with self.assertRaises(ValueError):
            live.begin(Settings(policy="gemini"))
        with self.assertRaises(ValueError):
            list(simulate(Settings(policy="gemini")))
        config = Settings(days=1, consumers=1, fishers=1, catch_min=1, catch_max=1,
                          policy="gemini")
        decision = json.dumps(dict(action="BUY", reason="Dinner", dialogue="Mine"))
        transport.return_value = BytesIO(json.dumps({"candidates": [{
            "finishReason": "STOP", "content": {"parts": [{"text": decision}]}
        }]}).encode())
        live.begin(config)
        with self.assertRaises(ValueError):
            live.begin(config)
        day, = simulate(config, live)
        live.finish()
        transport.assert_called_once()
        self.assertIn("hunger_limit", json.loads(transport.call_args.args[0].data)
                      ["systemInstruction"]["parts"][0]["text"])
        self.assertEqual(live.remaining, 9)
        self.assertEqual(day["lots"][0]["winner"], 1)
        self.assertEqual(day["lots"][0]["rounds"][0][0]["status"], "llm")
        with self.assertRaises(ValueError):
            live.begin(config)

    def test_settings_validate_ranges(self):
        for bad in ({"days": True}, {"floor": 40}, {"catch_min": 7}, {"policy": "live"},
                    {"operators": 1}, {"consumers": 0}):
            with self.assertRaises(ValueError):
                Settings.parse(bad)
