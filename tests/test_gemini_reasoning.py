import json
import unittest
from functools import partial
from io import BytesIO
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from auction_scenario import initialize_auction
from gemini_reasoning import ENDPOINT, decide_with_gemini
from langgraph_auction import run_auction


def gemini_response(decision, *, finish_reason="STOP"):
    line = "I will take it." if decision["action"] == "BUY" else "I will pass."
    decision = {"dialogue": line, **decision}
    payload = {
        "candidates": [{
            "finishReason": finish_reason,
            "content": {"parts": [{"text": json.dumps(decision)}]},
        }],
    }
    return BytesIO(json.dumps(payload).encode())


class GeminiReasoningTests(unittest.TestCase):
    def setUp(self):
        self.offer = {
            "operator_id": 1, "product_id": 1, "product_type": "H", "price": 40, "round": 1,
            "starting_price": 40,
            "prices_if_unsold": [35, 30, 25, 20],
        }
        self.merchant = {
            "merchant_id": 1, "budget": 100, "preference": "H",
            "inventory": {"H": 0, "S": 0, "T": 0}, "personality": "cautious",
        }

    def test_sends_structured_request_and_parses_buy(self):
        with patch(
            "gemini_reasoning.urlopen",
            return_value=gemini_response({"action": "BUY", "reason": "Fills a missing type."}),
        ) as send:
            decision = decide_with_gemini(self.offer, self.merchant, api_key="test-key", timeout=3)

        request, = send.call_args.args
        body = json.loads(request.data)
        self.assertEqual(send.call_args.kwargs, {"timeout": 3})
        self.assertEqual(request.full_url, ENDPOINT)
        self.assertEqual(request.get_header("X-goog-api-key"), "test-key")
        self.assertNotIn("test-key", request.data.decode())
        instructions = body["systemInstruction"]["parts"][0]["text"]
        for word in ("prices_if_unsold", "cautious:", "greedy:", "preference-driven:"):
            self.assertIn(word, instructions)
        self.assertEqual(body["generationConfig"]["responseJsonSchema"]["required"], ["action", "reason", "dialogue"])
        self.assertEqual(
            json.loads(body["contents"][0]["parts"][0]["text"]),
            {"offer": self.offer, "merchant_state": {**self.merchant, "missing_types": ["H", "S", "T"]}},
        )
        self.assertEqual(decision["action"], "BUY")
        self.assertEqual(decision["status"], "llm")
        self.assertEqual(decision["reason"], "Fills a missing type.")
        self.assertEqual(len(decision["attempts"]), 1)

    def test_invalid_or_incomplete_decision_waits(self):
        responses = (
            gemini_response({"action": "BUY"}),
            gemini_response({"action": "SELL", "reason": "Invalid action."}),
            gemini_response({"action": "BUY", "reason": " "}),
            gemini_response({"action": "WAIT", "reason": "Example."}, finish_reason="MAX_TOKENS"),
            BytesIO(b"malformed JSON"),
        )
        for response in responses:
            with (
                self.subTest(response=response.getvalue()),
                patch("gemini_reasoning.urlopen", return_value=response),
                self.assertLogs("gemini_reasoning", level="WARNING"),
            ):
                decision = decide_with_gemini(self.offer, self.merchant, api_key="test-key")
                self.assertEqual((decision["action"], decision["status"]), ("WAIT", "invalid_response"))

    def test_request_failures_return_distinct_wait_statuses(self):
        for error, status in (
            (TimeoutError(), "provider_timeout"),
            (URLError(TimeoutError()), "provider_timeout"),
            (HTTPError(ENDPOINT, 429, "Rate limited", None, None), "provider_rate_limit"),
            (HTTPError(ENDPOINT, 500, "Server error", None, None), "provider_error"),
        ):
            with (
                self.subTest(status=status),
                patch("gemini_reasoning.urlopen", side_effect=error) as send,
                self.assertLogs("gemini_reasoning", level="WARNING"),
                patch("gemini_reasoning.sleep"),
            ):
                decision = decide_with_gemini(self.offer, self.merchant, api_key="test-key")
                self.assertEqual((decision["action"], decision["status"]), ("WAIT", status))
                self.assertEqual(send.call_count, 1 if status == "provider_error" else 2)

    def test_retry_resends_same_offer_then_recovers(self):
        failure = HTTPError(ENDPOINT, 503, "Unavailable", None, None)
        response = gemini_response({"action": "BUY", "reason": "Needed hake.", "dialogue": "I'll take it."})
        with (
            patch("gemini_reasoning.urlopen", side_effect=[failure, response]) as send,
            patch("gemini_reasoning.sleep"),
        ):
            decision = decide_with_gemini(self.offer, self.merchant, api_key="test-key")
        self.assertEqual(decision["status"], "llm")
        self.assertEqual(send.call_args_list[0].args[0].data, send.call_args_list[1].args[0].data)
        self.assertEqual(send.call_args_list[0].kwargs["timeout"], 4.5)
        self.assertEqual([attempt["status"] for attempt in decision["attempts"]], ["provider_error", "llm"])

    def test_exhausted_retries_are_not_merchant_waits_in_trace(self):
        initial = initialize_auction(seed=42, operator_count=1, merchant_count=1, fish_per_operator=1)
        initial["remaining_fish"][0]["prices"] = [20]
        with (
            patch("gemini_reasoning.urlopen", side_effect=TimeoutError()),
            patch("gemini_reasoning.sleep"),
            self.assertLogs("gemini_reasoning", level="WARNING"),
        ):
            final = run_auction(initial, tie_seed=7, reasoner=partial(decide_with_gemini, api_key="test-key"))
        decision, = final["decision_history"]
        self.assertEqual(decision["action"], "NO_DECISION")
        self.assertEqual(len(decision["attempts"]), 2)
        self.assertEqual(final["completed"][0]["outcome"], "DISCARDED")

    def test_merchant_receives_remaining_prices_without_changing_bid_identity(self):
        initial = initialize_auction(seed=42, operator_count=1, merchant_count=1, fish_per_operator=1)
        initial["remaining_fish"][0]["prices"] = [13, 10]
        responses = [
            gemini_response({"action": "WAIT", "reason": "Wait for the floor."}),
            gemini_response({"action": "BUY", "reason": "Take the last offer."}),
        ]
        with patch("gemini_reasoning.urlopen", side_effect=responses) as send:
            final = run_auction(initial, tie_seed=7, reasoner=partial(decide_with_gemini, api_key="test-key"))

        sent_offers = []
        for call in send.call_args_list:
            request, = call.args
            body = json.loads(request.data)
            sent_offers.append(json.loads(body["contents"][0]["parts"][0]["text"])["offer"])
        self.assertEqual(
            [(offer["starting_price"], offer["price"], offer["prices_if_unsold"]) for offer in sent_offers],
            [(13, 13, [10]), (13, 10, [])],
        )
        result, = final["completed"]
        self.assertEqual(result["sale_price"], 10)
        self.assertNotIn("starting_price", result["offer"])
        self.assertNotIn("prices_if_unsold", result["offer"])


    def test_auction_uses_gemini_decision_and_keeps_settlement_local(self):
        initial = initialize_auction(seed=42, operator_count=1, merchant_count=1, fish_per_operator=1)
        reasoner = partial(decide_with_gemini, api_key="test-key")
        with patch(
            "gemini_reasoning.urlopen",
            return_value=gemini_response({"action": "BUY", "reason": "I want this fish."}),
        ) as send:
            final = run_auction(initial, tie_seed=7, reasoner=reasoner)
        send.assert_called_once()
        result, = final["completed"]
        self.assertEqual(result["sale_price"], 40)
        self.assertEqual(result["decisions"][0]["status"], "llm")
        self.assertEqual(initial["merchants"][1]["budget"], 100)
        self.assertEqual(final["merchants"][1]["budget"], 60)


if __name__ == "__main__":
    unittest.main()
