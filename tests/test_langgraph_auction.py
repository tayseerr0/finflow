import csv
import unittest
from copy import deepcopy
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from unittest.mock import patch

from auction_resolver import resolver
from auction_scenario import initialize_auction
from langgraph_auction import run_auction, write_csvs


class LangGraphAuctionTests(unittest.TestCase):
    def make_single_fish_scenario(self, *, merchants=2, budget=100):
        state = initialize_auction(
            seed=42, operator_count=1, merchant_count=merchants,
            fish_per_operator=1, initial_budget=budget, price_bounds={"H": (31, 10)},
        )
        state["remaining_fish"][0].update(product_type="H", prices=[31, 25, 19, 13, 10])
        for merchant in state["merchants"].values():
            merchant["inventory"] = {"H": 0, "S": 0, "T": 0}
        return state

    def test_bad_custom_schedule_rejected_before_bidding(self):
        state = self.make_single_fish_scenario()
        fish = state["remaining_fish"][0]
        for schedule in ([fish, fish], [dict(fish, prices=[-5])], [dict(fish, prices=[1, 2])]):
            with self.assertRaises(ValueError):
                run_auction(dict(state, remaining_fish=schedule), tie_seed=42)

    def test_seeded_tie_resolves_once_and_settles_once(self):
        initial = self.make_single_fish_scenario()
        snapshot = deepcopy(initial)

        with patch("langgraph_auction.resolver", wraps=resolver) as resolve:
            final = run_auction(initial, tie_seed=7)

        self.assertEqual(resolve.call_count, 1)
        self.assertEqual(initial, snapshot)
        sale, = final["completed"]
        winner = Random(7).choice([1, 2])
        self.assertEqual(
            (sale["outcome"], sale["merchant_id"], sale["sale_price"], sale["purchase_id"]),
            ("SOLD", winner, 31, 1),
        )
        self.assertEqual([decision["action"] for decision in sale["decisions"]], ["BUY", "BUY"])
        self.assertEqual(final["merchants"][winner]["budget"], 69)
        self.assertEqual(final["merchants"][winner]["inventory"]["H"], 1)
        self.assertEqual(final["merchants"][3 - winner], initial["merchants"][3 - winner])
        self.assertEqual(final["decisions"], [])
        self.assertIsNone(final["offer"])

        reversed_merchants = {**initial, "merchants": dict(reversed(initial["merchants"].items()))}
        self.assertEqual(final, run_auction(reversed_merchants, tie_seed=7))

    def test_waits_until_floor_and_resets_decisions_each_round(self):
        initial = self.make_single_fish_scenario(merchants=1, budget=50)
        with patch("langgraph_auction.resolver", wraps=resolver) as resolve:
            final = run_auction(initial, tie_seed=1)

        rounds = [(call.args[0]["price"], call.args[2]) for call in resolve.call_args_list]
        self.assertEqual([price for price, _ in rounds], [31, 25, 19, 13, 10])
        self.assertEqual([len(decisions) for _, decisions in rounds], [1] * 5)
        self.assertEqual(
            [decisions[0]["action"] for _, decisions in rounds],
            ["WAIT", "WAIT", "WAIT", "WAIT", "BUY"],
        )
        sale, = final["completed"]
        self.assertEqual(sale["sale_price"], 10)
        self.assertEqual(final["merchants"][1]["budget"], 40)

    def test_discards_at_floor_without_changing_merchants(self):
        initial = self.make_single_fish_scenario(budget=0)
        final = run_auction(initial, tie_seed=4)
        result, = final["completed"]
        self.assertEqual((result["outcome"], result["offer"]["price"]), ("DISCARDED", 10))
        self.assertEqual((result["sale_price"], result["merchant_id"], result["purchase_id"]), (0, None, None))
        self.assertEqual(final["merchants"], initial["merchants"])

    def test_zero_fish_and_zero_merchants(self):
        initial = initialize_auction(seed=0, fish_per_operator=0)
        self.assertEqual(run_auction(initial, tie_seed=0), initial)
        no_buyers = self.make_single_fish_scenario(merchants=0)
        result, = run_auction(no_buyers, tie_seed=0)["completed"]
        self.assertEqual((result["outcome"], result["decisions"]), ("DISCARDED", []))

    def test_multiple_operators_replay_and_settle_each_product_once(self):
        initial = initialize_auction(
            seed=42, operator_count=3, fish_per_operator=(2, 0, 3), merchant_count=4,
        )
        final = run_auction(initial, tie_seed=7)
        self.assertEqual(final, run_auction(initial, tie_seed=7))
        results = final["completed"]
        products = [item["offer"]["product_id"] for item in results]
        self.assertEqual(products, [fish["product_id"] for fish in initial["remaining_fish"]])
        self.assertEqual(len(products), len(set(products)))
        sales = [item for item in results if item["outcome"] == "SOLD"]
        self.assertTrue(sales)
        self.assertEqual(len({sale["purchase_id"] for sale in sales}), len(sales))
        for merchant_id, merchant in final["merchants"].items():
            purchases = [sale for sale in sales if sale["merchant_id"] == merchant_id]
            start = initial["merchants"][merchant_id]
            self.assertEqual(merchant["budget"], start["budget"] - sum(sale["sale_price"] for sale in purchases))
            self.assertGreaterEqual(merchant["budget"], 0)
            for fish_type in ("H", "S", "T"):
                bought = sum(sale["offer"]["product_type"] == fish_type for sale in purchases)
                self.assertEqual(merchant["inventory"][fish_type], start["inventory"][fish_type] + bought)

    def test_resolver_rejects_stale_unknown_unaffordable_and_duplicate_bids(self):
        initial = self.make_single_fish_scenario(merchants=3, budget=31)
        initial["merchants"][3]["budget"] = 30
        offer = {"operator_id": 1, "product_id": 1, "product_type": "H", "price": 31, "round": 1}

        def bid(merchant_id, **offer_changes):
            return {"merchant_id": merchant_id, "offer": {**offer, **offer_changes}, "action": "BUY"}

        bids = [bid(1, round=0), bid(2, price=30), bid(3), bid(4)]
        self.assertIsNone(resolver(offer, initial["merchants"], bids, Random(0)))
        self.assertEqual(resolver(offer, initial["merchants"], [*bids, bid(2), bid(2)], Random(0)), 2)
        tied = [bid(1), bid(2), bid(2)]
        for seed in range(10):
            expected = Random(seed).choice([1, 2])
            self.assertEqual(resolver(offer, initial["merchants"], reversed(tied), Random(seed)), expected)

    def test_malformed_reasoning_response_waits(self):
        initial = self.make_single_fish_scenario(merchants=1)
        with patch("langgraph_auction.decide", return_value={"action": "BUY"}):
            result, = run_auction(initial, tie_seed=1)["completed"]
        self.assertEqual(result["outcome"], "DISCARDED")
        self.assertEqual(result["decisions"][0]["status"], "invalid_response")

    def test_writes_setup_and_purchase_csvs_in_separate_run_directories(self):
        initial = self.make_single_fish_scenario(merchants=1, budget=60)
        initial["remaining_fish"].append({**initial["remaining_fish"][0], "product_id": 2})
        final = run_auction(initial, tie_seed=1)
        with TemporaryDirectory() as output:
            first = write_csvs(initial, final, Path(output))
            second = write_csvs(initial, final, Path(output))
            self.assertNotEqual(first, second)
            setup, = first.glob("setup *.csv")
            log, = first.glob("log *.csv")
            trace, = first.glob("decisions *.csv")
            with setup.open(newline="", encoding="utf-8") as file:
                setup_rows = list(csv.reader(file))
            with log.open(newline="", encoding="utf-8") as file:
                log_rows = list(csv.reader(file))
            with trace.open(newline="", encoding="utf-8") as file:
                decisions = list(csv.DictReader(file))
        first_auction = [row for row in decisions if row["Product"] == "1"]
        self.assertEqual([row["Round"] for row in first_auction], ["1", "2", "3"])
        self.assertEqual([row["Action"] for row in first_auction], ["WAIT", "WAIT", "BUY"])
        self.assertEqual({row["Status"] for row in decisions}, {"mock"})
        self.assertTrue(all(row["Reason"] for row in decisions))
        self.assertEqual(setup_rows, [["Merchant", "Preference", "Budget"], ["1", initial["merchants"][1]["preference"], "60"]])
        self.assertEqual(log_rows, [
            ["Product", "Type", "Sale Price", "Merchant", "Purchase ID"],
            ["1", "H", "19", "1", "1"],
            ["2", "H", "0", "", ""],
        ])


if __name__ == "__main__":
    unittest.main()
