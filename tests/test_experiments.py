import json
import unittest
from dataclasses import replace
from functools import partial
from io import BytesIO
from unittest.mock import patch
from urllib.error import HTTPError

from daily_plans import PLAN_SCHEMA, apply_plan, daily, plan_with_gemini, rule_planner, valid_plan
from decision_checks import ask_rule, score
from economy import Settings, simulate
from experiment import SCARCITY, compare_plan, gini, mixed, outcome, report, run, same_as_langgraph, shared_catch, varied, wilson
from langgraph_auction import run_auction
from local_auction import run_local_auction
from strategies import population, rules

PLAN = {"facts": {"food_supply": 3, "food_needed_tonight": 0, "days_left": 2, "budget": 100}, "situation": "Fed today.",
        "safe_tonight": True, "last_day": False, "nights_to_cover": 2, "reason": "Tuna first.",
        "urgent_limits": {"H": 30, "S": 0, "T": 40}, "limits": {"H": 0, "S": 0, "T": 15}, "enough_food": 4}


def reply(answer):
    return BytesIO(json.dumps({"candidates": [{
        "finishReason": "STOP", "content": {"parts": [{"text": json.dumps(answer)}]}}]}).encode())


class EngineTests(unittest.TestCase):
    def test_local_engine_matches_langgraph(self):
        for number in range(10):
            with self.subTest(number=number):
                self.assertTrue(same_as_langgraph(number))

    def test_local_engine_matches_the_full_graph_state(self):
        captured = []

        def both(initial, *, tie_seed, reasoner):
            graph = run_auction(initial, tie_seed=tie_seed, reasoner=reasoner)
            captured.append((graph, run_local_auction(initial, tie_seed=tie_seed, reasoner=reasoner)))
            return graph
        list(simulate(Settings(days=2), auction=both))
        for graph, local in captured:
            self.assertEqual(graph, local)

    def test_local_engine_rejects_a_repeated_product(self):
        def repeat(initial, **options):
            initial["remaining_fish"].append(initial["remaining_fish"][0])
            return run_local_auction(initial, **options)
        with self.assertRaises(ValueError):
            list(simulate(Settings(days=1), auction=repeat))


class ExperimentTests(unittest.TestCase):
    def test_policy_and_matching_rule_agree(self):
        for name, policy in (("adaptive", "adaptive"), ("frugal", "frugal"), ("collection", "baseline")):
            config = replace(SCARCITY, seed=7, policy=policy)
            self.assertEqual(run(config, None), run(config, population(rules(7)[name])))

    def test_only_chosen_consumers_follow_the_other_rule(self):
        def never(offer, buyer):
            return {"status": "mock", "action": "WAIT", "reason": "No."}
        days = run(SCARCITY, population(rules(1)["grabber"], {3: never}))
        bidders = {bid["id"] for day in days for lot in day["lots"] for bids in lot["rounds"]
                   for bid in bids if bid["action"] == "BUY"}
        self.assertEqual(set(range(1, 13)) - bidders, {3})
        self.assertEqual(days[-1]["people"][2]["death"], 2)

    def test_whole_population_can_be_replaced(self):
        everyone = mixed((SCARCITY, "adaptive", "grabber", 12))
        self.assertEqual(everyone["alive"], everyone["members"])
        self.assertEqual(everyone["alive"], mixed((SCARCITY, "grabber", "grabber", 0))["alive"])

    def test_gini(self):
        self.assertEqual(gini([3, 3, 3]), 0)
        self.assertEqual(gini([0, 0]), 0)
        self.assertAlmostEqual(gini([0, 0, 0, 8]), 0.75)
        self.assertAlmostEqual(gini([3, 1]), 0.25)

    def test_outcome_covers_sellers_group_and_individual(self):
        days = run(SCARCITY, population(rules(1)["adaptive"]))
        people = days[-1]["people"]
        result = outcome(days, [2])
        self.assertEqual(result["revenue"], sum(boat["revenue"] for boat in days[-1]["fleet"]))
        self.assertEqual(result["own"], {key: people[1][key] for key in ("meals", "favorites", "spent", "budget")})
        self.assertAlmostEqual(result["coins"] * result["alive"],
                               sum(p["budget"] for p in people if p["death"] is None))

    def test_shared_catch_reference(self):
        none = Settings(catch_min=0, catch_max=0)
        self.assertEqual(shared_catch(none), 0)
        # Two fish each per night keep everyone fed. One fewer in total still does for ten days.
        self.assertEqual(shared_catch(Settings(fishers=2, catch_min=12, catch_max=12)), 12)
        # Eleven a night can never feed more than five people for long.
        self.assertEqual(shared_catch(Settings(fishers=1, catch_min=11, catch_max=11, days=30)), 5)

    def test_wilson_interval_stays_in_range(self):
        self.assertEqual(wilson(10, 10)[1], 1)
        self.assertLess(wilson(10, 10)[0], 0.8)
        low, high = wilson(50, 100)
        self.assertAlmostEqual(low, 0.404, places=3)
        self.assertAlmostEqual(high, 0.596, places=3)

    def test_report_is_reproducible(self):
        self.assertEqual(report(3, 2), report(3, 1))


class DailyPlanTests(unittest.TestCase):
    def test_plans_reproduce_adaptive_and_frugal(self):
        for number in range(40):
            for name in ("adaptive", "frugal"):
                with self.subTest(number=number, rule=name):
                    self.assertTrue(compare_plan((varied(number), name))[0])

    def test_plan_reduces_replies(self):
        self.assertEqual(compare_plan((Settings(memory=0), "adaptive")), (True, 6180, 120))

    def test_plan_is_applied_by_stock_and_budget(self):
        def act(kind, price, food=1, stock=0, budget=100, **changes):
            return apply_plan({**PLAN, "status": "llm", **changes}, {"product_type": kind, "price": price},
                              {"inventory": {"H": stock, "S": 0, "T": 0}, "budget": budget, "food": food,
                               "preference": "T", "preferred_bonus": False})["action"]
        self.assertEqual(act("H", 30), "BUY")
        self.assertEqual(act("H", 31), "WAIT")
        self.assertEqual(act("S", 1), "WAIT")
        self.assertEqual(act("T", 40, budget=39), "WAIT")
        self.assertEqual(act("T", 16, stock=1), "WAIT")
        self.assertEqual(act("T", 15, stock=1), "BUY")
        self.assertEqual(act("T", 15, stock=3), "WAIT")
        self.assertEqual(act("T", 16, food=2), "WAIT")

    def test_contract_rejects_malformed_plans(self):
        self.assertEqual(valid_plan(PLAN), PLAN)
        for change in ({"enough_food": -1}, {"enough_food": True}, {"reason": " "}, {"urgent_limits": {"H": 1, "S": 1}},
                       {"limits": {"H": 1.5, "S": 1, "T": 1}}, {"limits": None}, {"extra": 1},
                       {"facts": None}, {"facts": {**PLAN["facts"], "budget": "100"}}, {"situation": ""},
                       {"safe_tonight": 1}, {"last_day": None}, {"nights_to_cover": -1}):
            self.assertIsNone(valid_plan({**PLAN, **change}), change)
        self.assertIsNone(valid_plan([]))
        bare = {key: PLAN[key] for key in ("urgent_limits", "limits", "enough_food", "reason")}
        self.assertEqual(valid_plan(bare, steps=False), bare)
        self.assertIsNone(valid_plan(bare))
        self.assertIsNone(valid_plan(PLAN, steps=False))
        # A wrong fact is a mistake to score, not a broken reply.
        self.assertIsNotNone(valid_plan({**PLAN, "facts": {**PLAN["facts"], "food_supply": 9}}))

    @patch("gemini_reasoning.sleep")
    @patch("gemini_reasoning.urlopen")
    def test_simulated_gemini_plans_run_a_market(self, transport, _):
        transport.side_effect = lambda *args, **kwargs: reply(PLAN)
        plans = []
        config = Settings(days=2, consumers=3, fishers=1, catch_min=2, catch_max=2)
        days = run(config, daily(partial(plan_with_gemini, api_key="offline-only"), plans))
        self.assertEqual(transport.call_count, 6)
        self.assertEqual(len(plans), 6)
        body = json.loads(transport.call_args.args[0].data)
        self.assertEqual(body["generationConfig"]["responseJsonSchema"], PLAN_SCHEMA)
        sent = json.loads(body["contents"][0]["parts"][0]["text"])
        self.assertEqual(sum(sent["market"]["fish_today"].values()), 2)
        self.assertEqual(sent["consumer"]["days_left"], 1)
        self.assertNotIn("offline-only", transport.call_args.args[0].data.decode())
        bids = [bid for day in days for lot in day["lots"] for bids in lot["rounds"] for bid in bids]
        self.assertEqual({bid["status"] for bid in bids}, {"llm"})

    @patch("gemini_reasoning.sleep")
    @patch("gemini_reasoning.urlopen")
    def test_failed_plan_is_not_counted_as_waiting(self, transport, _):
        def fail(*args, **kwargs):
            raise HTTPError("url", 503, "busy", {}, None)
        transport.side_effect = fail
        config = Settings(days=1, consumers=1, fishers=1, catch_min=1, catch_max=1)
        day, = run(config, daily(partial(plan_with_gemini, api_key="offline-only")))
        self.assertEqual(transport.call_count, 2)
        self.assertEqual({bid["action"] for bids in day["lots"][0]["rounds"] for bid in bids}, {"NO_DECISION"})

    def test_no_plans_are_requested_without_fish(self):
        plans = []
        run(Settings(days=2, catch_min=0, catch_max=0), daily(rule_planner(rules(1)["adaptive"]), plans))
        self.assertEqual(plans, [])


class DecisionCheckTests(unittest.TestCase):
    def test_sound_rules_pass_every_check(self):
        for name in ("adaptive", "frugal", "grabber"):
            for check, result in score(ask_rule(rules(1)[name])).items():
                self.assertEqual(result, {"passed": 9, "failed": 0, "undecided": 0}, (name, check))

    def test_bad_decisions_fail(self):
        def always(offer, buyer):
            return {"status": "mock", "action": "BUY", "reason": "Yes."}

        def only_expensive(offer, buyer):
            return {"status": "mock", "action": "BUY" if offer["price"] > 30 else "WAIT", "reason": "Odd."}
        results = score(ask_rule(always))
        self.assertEqual([results[c]["failed"] for c in ("survives", "affordable", "useful", "consistent")],
                         [0, 9, 9, 0])
        results = score(ask_rule(only_expensive))
        self.assertEqual([results[c]["failed"] for c in ("survives", "consistent")], [9, 9])

    def test_failed_replies_are_undecided(self):
        def broken(offer, buyer):
            return {"status": "provider_error", "action": "WAIT", "reason": "Busy."}
        for result in score(ask_rule(broken)).values():
            self.assertEqual(result, {"passed": 0, "failed": 0, "undecided": 9})

    def test_daily_plans_share_the_checks(self):
        def ask(view, buyer):
            return partial(apply_plan, rule_planner(rules(1)["adaptive"])(view, buyer))
        for result in score(ask).values():
            self.assertEqual(result["passed"], 9)


if __name__ == "__main__":
    unittest.main()
