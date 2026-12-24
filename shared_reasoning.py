"""Provider-independent merchant advice for one offer and one state snapshot."""

from collections.abc import Mapping
from typing import Literal, TypedDict


class DecisionDetails(TypedDict, total=False):
    dialogue: str
    attempts: list[dict]


class Decision(DecisionDetails):
    action: Literal["BUY", "WAIT"]
    reason: str
    status: Literal[
        "mock", "llm", "invalid_input", "invalid_response",
        "provider_timeout", "provider_rate_limit", "provider_error",
    ]


FISH_TYPES = ("H", "S", "T")
DIVERSITY_RESERVE_PER_FISH = 20  # Baseline minimum price, used only by the mock.


def _is_id(value: object) -> bool:
    return type(value) is int or (isinstance(value, str) and bool(value.strip()))


def _is_nonnegative_int(value: object) -> bool:
    return type(value) is int and value >= 0


def decide(offer: Mapping[str, object], merchant_state: Mapping[str, object]) -> Decision:
    """Return BUY or WAIT without changing the offer or merchant state."""
    if not isinstance(offer, Mapping) or not isinstance(merchant_state, Mapping):
        return {"action": "WAIT", "reason": "Expected offer and merchant mappings.", "status": "invalid_input"}

    product_type = offer.get("product_type")
    price = offer.get("price")
    if (
        not _is_id(offer.get("operator_id"))
        or not _is_id(offer.get("product_id"))
        or product_type not in FISH_TYPES
        or type(price) is not int
        or price <= 0
        or not _is_nonnegative_int(offer.get("round"))
    ):
        return {"action": "WAIT", "reason": "Invalid offer fields.", "status": "invalid_input"}

    budget = merchant_state.get("budget")
    preference = merchant_state.get("preference")
    inventory = merchant_state.get("inventory")
    personality = merchant_state.get("personality")
    if (
        not _is_id(merchant_state.get("merchant_id"))
        or type(budget) is not int
        or budget < 0
        or preference not in FISH_TYPES
        or not isinstance(inventory, Mapping)
        or any(kind not in FISH_TYPES or not _is_nonnegative_int(count) for kind, count in inventory.items())
        or not isinstance(personality, str)
        or not personality.strip()
    ):
        return {"action": "WAIT", "reason": "Invalid merchant state fields.", "status": "invalid_input"}

    if price > budget:
        return {"action": "WAIT", "reason": "Price exceeds remaining budget.", "status": "mock"}

    needs_type = inventory.get(product_type, 0) == 0
    if not needs_type and product_type != preference:
        return {"action": "WAIT", "reason": "Already owns this nonpreferred fish.", "status": "mock"}

    missing_other_types = sum(
        inventory.get(kind, 0) == 0 for kind in FISH_TYPES if kind != product_type
    )
    reserve = missing_other_types * DIVERSITY_RESERVE_PER_FISH
    if budget - price < reserve:
        return {"action": "WAIT", "reason": "Keeping budget for other missing fish types.", "status": "mock"}

    if needs_type:
        return {"action": "BUY", "reason": "Fills a missing fish type.", "status": "mock"}
    return {"action": "BUY", "reason": "Can afford another preferred fish.", "status": "mock"}
