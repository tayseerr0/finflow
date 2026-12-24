"""One merchant's reply and the checks both auction engines share. Must not import LangGraph."""
from collections.abc import Callable, Mapping
from typing import TypedDict

from auction_scenario import AuctionState, MerchantState, Offer
from shared_reasoning import Decision

Reasoner = Callable[[Mapping[str, object], Mapping[str, object]], Decision]
SUCCESS_STATUSES = ("mock", "llm")
FAILURE_STATUSES = (
    "invalid_input", "invalid_response", "provider_timeout", "provider_rate_limit", "provider_error",
)


class MerchantInput(TypedDict):
    offer: Offer
    merchant_data: MerchantState
    starting_price: int
    prices_if_unsold: list[int]


def merchant(state: MerchantInput, reasoner: Reasoner) -> dict:
    offer = state["offer"]
    merchant_data = state["merchant_data"]
    merchant_id = merchant_data["merchant_id"]
    reasoning_offer = {
        **offer,
        "starting_price": state["starting_price"],
        "prices_if_unsold": state["prices_if_unsold"],
    }
    response = reasoner(reasoning_offer, merchant_data)
    if (
        not isinstance(response, dict)
        or response.get("action") not in ("BUY", "WAIT")
        or not isinstance(response.get("reason"), str)
        or not response["reason"].strip()
        or response.get("status") not in SUCCESS_STATUSES + FAILURE_STATUSES
        or (response["status"] in FAILURE_STATUSES and response["action"] != "WAIT")
    ):
        response = {
            "action": "WAIT",
            "reason": "The reasoning function returned an invalid response.",
            "status": "invalid_response",
        }
    return {"decisions": [{
        "merchant_id": merchant_id,
        "offer": offer,
        "action": response["action"] if response["status"] in SUCCESS_STATUSES else "NO_DECISION",
        "reason": response["reason"],
        "status": response["status"],
        "dialogue": response.get("dialogue", ""),
        "attempts": response.get("attempts", []),
    }]}


def validate_schedule(initial_state: AuctionState) -> None:
    """Reject repeated products and price ladders that do not fall."""
    seen = set()
    for fish in initial_state["remaining_fish"]:
        product = fish["product_id"]
        prices = fish["prices"]
        if type(product) is not int or product < 1 or product in seen:
            raise ValueError("Each fish needs a unique positive product ID")
        seen.add(product)
        if (not prices or any(type(p) is not int or p <= 0 for p in prices)
                or any(a <= b for a, b in zip(prices, prices[1:]))):
            raise ValueError("Prices must be positive integers in descending order")
