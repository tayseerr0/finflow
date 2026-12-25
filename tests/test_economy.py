import json
import unittest
from io import BytesIO
from unittest.mock import patch

from economy import FISH_TYPES, Settings, advise, food_supply, residents, simulate, supper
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

    def test_starting_food(self):
        self.assertEqual([(p["food"], p["hunger"]) for p in residents(Settings(food=1, consumers=2))], [(1, 1)] * 2)
        for food, alive in ((2, 12), (1, 0)):
            day, *_ = simulate(Settings(days=1, food=food, catch_min=0, catch_max=0))
            self.assertEqual(day["alive"], alive)

    def test_memory_matches_the_recorded_days(self):
        days = list(simulate(Settings(catch_min=6, catch_max=8, memory=2)))
        for day in days:
            for person in day["people"]:
                if person["death"] is not None:
                    continue
                self.assertEqual([m["day"] for m in person["memory"]], list(range(1, day["day"] + 1))[-2:])
                last = person["memory"][-1]
                lost = [lot for lot in day["lots"] if lot["winner"] not in (None, person["id"]) and
                        {"id": person["id"], "action": "BUY"}.items() <= next(
                            b for b in lot["rounds"][-1] if b["id"] == person["id"]).items()]
                self.assertEqual((last["lost"], last["hungry"]), (len(lost), person["food"] < 2))
                for kind in FISH_TYPES:
                    prices = [lot["price"] for lot in day["lots"] if lot["type"] == kind and lot["winner"]]
                    self.assertEqual(last["prices"][kind], round(sum(prices) / len(prices)) if prices else None)
        self.assertFalse(any(p["memory"] for day in simulate(Settings(days=3, memory=0)) for p in day["people"]))

    def test_memory_changes_the_limit(self):
        def limit(memory, food=2):
            buyer = {"budget": 99, "preference": "T", "personality": "cautious", "hunger": 0, "food": food,
                     "inventory": dict.fromkeys(FISH_TYPES, 0), "preferred_bonus": False, "policy": "adaptive",
                     "scarcity": False, "memory": memory}
            return max((price for price in range(15, 41) if advise(
                {"product_type": "H", "price": price, "starting_price": 40, "prices_if_unsold": [15]},
                buyer)["action"] == "BUY"), default=0)

        def day(price, lost=0, hungry=False):
            return {"day": 1, "prices": {"H": price, "S": None, "T": None}, "lost": lost, "hungry": hungry}
        plain = limit([])
        self.assertGreater(limit([day(40, lost=3)]), plain)
        self.assertGreater(limit([day(40, hungry=True)]), plain)
        self.assertEqual(limit([day(plain - 2, lost=3)]), plain - 2)
        self.assertEqual(limit([day(None, lost=3)]), plain)
        self.assertEqual(limit([day(15, lost=3)], food=1), 40)

    def test_no_catch_stops_at_extinction(self):
        days = list(simulate(Settings(days=6, catch_min=0, catch_max=0)))
        self.assertEqual([d["alive"] for d in days], [12, 0])
        self.assertEqual(len(days[-1]["deaths"]), 12)

    def test_dead_merchants_leave_market(self):
        days = list(simulate(Settings(days=3, fishers=1, consumers=3, catch_min=1,
                                      catch_max=1)))
        self.assertEqual([day["alive"] for day in days], [3, 2, 0])
        for day in days:
            living = [p["id"] for p in day["morning"] if p["death"] is None]
            self.assertCountEqual([b["id"] for b in day["lots"][0]["rounds"][0]], living)

    def test_spoilage_and_floor(self):
        day, = simulate(Settings(days=1, consumers=1, fishers=1, cash=300, shelf_life=1,
                                 catch_min=8, catch_max=8, policy="baseline"))
        self.assertGreater(len(day["spoiled"]), 0)
        self.assertFalse(day["people"][0]["stock"])
        self.assertEqual(len(day["meals"]), 2)
        self.assertEqual(day["people"][0]["meals"], 1)

    def dinner(self, food, stock, *, bonus=False, shelf_life=2, day=2):
        config = Settings(consumers=1, bonus=bonus, shelf_life=shelf_life)
        person, = residents(config)
        kinds = {"favorite": person["preference"],
                 "other": next(k for k in FISH_TYPES if k != person["preference"])}
        person.update(food=food, stock=[{"id": n, "type": kinds[kind], "day": bought}
                                        for n, (kind, bought) in enumerate(stock)])
        meals, spoiled, _ = supper(config, [person], day)
        return person, [m["id"] for m in meals], [s["id"] for s in spoiled]

    def test_food_level_after_dinner(self):
        for food, stock, options, level in (
                (3, [], {}, 1),
                (2, [], {}, 0),
                (1, [("other", 2)], {}, 0),
                (0, [("other", 2), ("other", 2)], {}, 0),
                (2, [("other", 2)] * 3, {}, 2),
                (0, [("favorite", 2)], {"bonus": True}, 0),
                (0, [("favorite", 2)], {}, -1),
                (3, [("other", 2)] * 3, {"shelf_life": 1}, 3)):
            with self.subTest(food=food, stock=stock, **options):
                person = self.dinner(food, stock, **options)[0]
                self.assertEqual(person["food"], level)
                self.assertEqual(person["death"], None if level >= 0 else 2)

    def test_dinner_eats_older_fish_and_keeps_the_reserve(self):
        person, eaten, spoiled = self.dinner(3, [("other", 2), ("other", 1), ("other", 2)])
        self.assertEqual((eaten, spoiled, [s["id"] for s in person["stock"]]), ([1], [], [0, 2]))
        # Without the bonus a preferred fish has no extra value, so the oldest still goes first.
        self.assertEqual(self.dinner(3, [("favorite", 2), ("other", 1)])[1], [1])
        self.assertEqual(self.dinner(2, [("other", 1), ("favorite", 2)], bonus=True)[1], [1, 0])

    def test_built_in_rules_follow_the_food_supply(self):
        offer = {"product_type": "H", "price": 40, "starting_price": 40, "prices_if_unsold": [33, 26, 19, 15]}
        for food, fish, bonus, action in ((1, 0, False, "BUY"), (0, 1, False, "BUY"), (0, 1, True, "WAIT"),
                                          (3, 1, False, "WAIT")):
            buyer = {"budget": 60, "preference": "T", "personality": "cautious", "hunger": 0, "food": food,
                     "inventory": {"H": 0, "S": 0, "T": fish}, "preferred_bonus": bonus, "policy": "frugal",
                     "scarcity": False}
            with self.subTest(food=food, fish=fish, bonus=bonus):
                self.assertEqual(advise(offer, buyer)["action"], action)
        self.assertEqual(food_supply({**buyer, "food": 1, "preferred_bonus": True}), 3)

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
        self.assertIn("preferred_bonus", json.loads(transport.call_args.args[0].data)
                      ["systemInstruction"]["parts"][0]["text"])
        self.assertEqual(live.remaining, 9)
        self.assertEqual(day["lots"][0]["winner"], 1)
        self.assertEqual(day["lots"][0]["rounds"][0][0]["status"], "llm")
        with self.assertRaises(ValueError):
            live.begin(config)

    def test_settings_validate_ranges(self):
        for bad in ({"days": True}, {"floor": 40}, {"catch_min": 10}, {"hunger_limit": 3}, {"policy": "live"},
                    {"operators": 1}, {"consumers": 0}):
            with self.assertRaises(ValueError):
                Settings.parse(bad)
