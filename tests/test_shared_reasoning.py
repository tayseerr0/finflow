import copy
import json
import unittest

from shared_reasoning import decide


class DecideTests(unittest.TestCase):
    def setUp(self):
        self.offer = {
            "operator_id": "O1",
            "product_id": "P1",
            "product_type": "H",
            "price": 40,
            "round": 1,
        }
        self.merchant = {
            "merchant_id": "M1",
            "budget": 100,
            "preference": "T",
            "inventory": {"H": 0, "S": 0, "T": 0},
            "personality": "patient",
        }

    def test_buys_missing_type_with_sparse_inventory(self):
        self.merchant["inventory"] = {}
        self.assertEqual(decide(self.offer, self.merchant)["action"], "BUY")

    def test_waits_for_nonpreferred_duplicate(self):
        self.merchant["inventory"]["H"] = 1
        self.assertEqual(decide(self.offer, self.merchant)["action"], "WAIT")

    def test_buys_preferred_duplicate(self):
        self.offer["product_type"] = "T"
        self.merchant["inventory"]["T"] = 1
        self.assertEqual(decide(self.offer, self.merchant)["action"], "BUY")

    def test_waits_to_preserve_reserve_for_missing_types(self):
        self.merchant["budget"] = 75
        self.assertEqual(decide(self.offer, self.merchant)["action"], "WAIT")
        self.offer["price"] = 35
        self.assertEqual(decide(self.offer, self.merchant)["action"], "BUY")

    def test_insufficient_budget_and_exact_balance(self):
        self.merchant["inventory"] = {"H": 0, "S": 1, "T": 1}
        self.merchant["budget"] = 39
        self.assertEqual(
            decide(self.offer, self.merchant),
            {"action": "WAIT", "reason": "Price exceeds remaining budget.", "status": "mock"},
        )
        self.merchant["budget"] = 40
        self.assertEqual(decide(self.offer, self.merchant)["action"], "BUY")

    def test_invalid_offer_and_merchant_fields_return_wait(self):
        for field in self.offer:
            with self.subTest(missing_offer_field=field):
                offer = self.offer.copy()
                del offer[field]
                self.assert_invalid(offer, self.merchant)
        for field in self.merchant:
            with self.subTest(missing_merchant_field=field):
                merchant = self.merchant.copy()
                del merchant[field]
                self.assert_invalid(self.offer, merchant)

        for field, value in {
            "product_type": [], "price": True, "round": -1, "operator_id": " ",
        }.items():
            with self.subTest(offer_field=field):
                self.assert_invalid({**self.offer, field: value}, self.merchant)
        for field, value in {
            "budget": -1, "preference": "X", "inventory": {"H": -1}, "personality": "",
        }.items():
            with self.subTest(merchant_field=field):
                self.assert_invalid(self.offer, {**self.merchant, field: value})
        self.assert_invalid(None, self.merchant)
        self.assert_invalid(self.offer, [])

    def assert_invalid(self, offer, merchant):
        decision = decide(offer, merchant)
        self.assertEqual((decision["action"], decision["status"]), ("WAIT", "invalid_input"))
        self.assertTrue(decision["reason"])

    def test_repeatable_serializable_response_and_immutable_inputs(self):
        original_offer = copy.deepcopy(self.offer)
        original_merchant = copy.deepcopy(self.merchant)
        first = decide(self.offer, self.merchant)
        second = decide(self.offer, self.merchant)
        self.assertEqual(first, second)
        self.assertIsNot(first, second)
        self.assertEqual(set(first), {"action", "reason", "status"})
        self.assertEqual(first["status"], "mock")
        self.assertTrue(first["reason"])
        self.assertEqual(json.loads(json.dumps(first)), first)
        self.assertEqual(self.offer, original_offer)
        self.assertEqual(self.merchant, original_merchant)


if __name__ == "__main__":
    unittest.main()
