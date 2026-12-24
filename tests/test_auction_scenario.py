import unittest

from auction_scenario import initialize_auction
from shared_reasoning import decide


class AuctionScenarioTests(unittest.TestCase):
    def test_seed_repeats_scenario_with_fresh_records(self):
        first = initialize_auction(seed=42)
        second = initialize_auction(seed=42)
        self.assertEqual(first, second)
        first["merchants"][1]["inventory"]["H"] = 100
        first["remaining_fish"][0]["prices"].append(1)
        self.assertNotEqual(first, second)
        self.assertEqual(second, initialize_auction(seed=42))

    def test_different_seeds_change_generated_scenario(self):
        first = initialize_auction(seed=42)
        second = initialize_auction(seed=43)
        self.assertNotEqual(first["merchants"], second["merchants"])
        self.assertNotEqual(first["remaining_fish"], second["remaining_fish"])

    def test_counts_budgets_and_unique_ids(self):
        state = initialize_auction(
            seed=15, operator_count=4, merchant_count=5,
            fish_per_operator=3, initial_budget=75,
        )
        self.assertEqual(list(state["merchants"]), [1, 2, 3, 4, 5])
        for merchant_id, merchant in state["merchants"].items():
            self.assertEqual(merchant["merchant_id"], merchant_id)
            self.assertEqual(merchant["budget"], 75)
            self.assertIn(merchant["preference"], ("H", "S", "T"))
            self.assertTrue(merchant["personality"])
            self.assertEqual(set(merchant["inventory"]), {"H", "S", "T"})
            self.assertTrue(all(count in (0, 1) for count in merchant["inventory"].values()))
        schedule = state["remaining_fish"]
        self.assertEqual([fish["operator_id"] for fish in schedule], [1, 2, 3, 4] * 3)
        self.assertEqual(sorted(fish["product_id"] for fish in schedule), list(range(1, 13)))

    def test_round_robin_skips_empty_and_exhausted_operators(self):
        state = initialize_auction(seed=1, operator_count=4, fish_per_operator=(2, 0, 3, 1))
        self.assertEqual(
            [fish["operator_id"] for fish in state["remaining_fish"]],
            [1, 3, 4, 1, 3, 3],
        )

    def test_baseline_prices_and_mock_contract(self):
        state = initialize_auction(seed=10)
        fish = state["remaining_fish"][0]
        self.assertEqual(fish["prices"], [40, 35, 30, 25, 20])
        offer = {
            "operator_id": fish["operator_id"],
            "product_id": fish["product_id"],
            "product_type": fish["product_type"],
            "price": fish["prices"][0],
            "round": 1,
        }
        self.assertEqual(decide(offer, state["merchants"][1])["status"], "mock")

    def test_type_specific_bounds_round_step_up_and_clamp_floor(self):
        state = initialize_auction(
            seed=21, fish_per_operator=20,
            price_bounds={"H": (31, 10), "S": (20, 20), "T": (50, 30)},
        )
        prices = {
            "H": [31, 25, 19, 13, 10],
            "S": [20],
            "T": [50, 45, 40, 35, 30],
        }
        self.assertEqual(
            {fish["product_type"] for fish in state["remaining_fish"]},
            set(prices),
        )
        for fish in state["remaining_fish"]:
            self.assertEqual(fish["prices"], prices[fish["product_type"]])

    def test_configurable_decrement_and_partial_price_bounds(self):
        state = initialize_auction(
            seed=21, fish_per_operator=20,
            price_bounds={"H": (30, 10)}, decrement_percent=50,
        )
        for fish in state["remaining_fish"]:
            expected = [30, 20, 10] if fish["product_type"] == "H" else [40, 30, 20]
            self.assertEqual(fish["prices"], expected)

    def test_empty_auction_state(self):
        state = initialize_auction(seed=0, operator_count=0, merchant_count=0)
        self.assertEqual(state, {
            "merchants": {}, "remaining_fish": [],
            "active_fish": None, "offer": None, "decisions": [],
            "decision_history": [], "winner_id": None, "completed": [],
        })

    def test_rejects_invalid_configuration(self):
        for config in (
            {"operator_count": -1},
            {"merchant_count": True},
            {"operator_count": 0, "fish_per_operator": -1},
            {"operator_count": 2, "fish_per_operator": (1,)},
            {"fish_per_operator": (1, -1)},
            {"operator_count": 0, "fish_per_operator": ""},
            {"initial_budget": -1},
            {"decrement_percent": 0},
            {"price_bounds": {"X": (40, 20)}},
            {"price_bounds": {"H": (20, 40)}},
        ):
            with self.subTest(config=config), self.assertRaises(ValueError):
                initialize_auction(seed=0, **config)


if __name__ == "__main__":
    unittest.main()
