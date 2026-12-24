"""Scenario initialization and state records for the sequential Dutch auction."""

from collections import deque
from collections.abc import Mapping, Sequence
from operator import add
from random import Random
from typing import Annotated, Literal, TypedDict

from shared_reasoning import FISH_TYPES

PERSONALITIES = ("cautious", "greedy", "preference-driven")


class MerchantState(TypedDict):
    merchant_id: int
    budget: int
    preference: str
    inventory: dict[str, int]
    personality: str


class ScheduledFish(TypedDict):
    operator_id: int
    product_id: int
    product_type: str
    prices: list[int]


class Offer(TypedDict):
    operator_id: int
    product_id: int
    product_type: str
    price: int
    round: int


class MerchantDecision(TypedDict):
    merchant_id: int
    offer: Offer
    action: Literal["BUY", "WAIT", "NO_DECISION"]
    reason: str
    status: str
    dialogue: str
    attempts: list[dict]


class AuctionResult(TypedDict):
    outcome: Literal["SOLD", "DISCARDED"]
    offer: Offer
    decisions: list[MerchantDecision]
    merchant_id: int | None
    sale_price: int
    purchase_id: int | None


class AuctionState(TypedDict):
    merchants: dict[int, MerchantState]
    remaining_fish: list[ScheduledFish]
    active_fish: ScheduledFish | None
    offer: Offer | None
    decisions: Annotated[list[MerchantDecision], add]
    decision_history: Annotated[list[MerchantDecision], add]
    winner_id: int | None
    completed: list[AuctionResult]


def initialize_auction(
    *,
    seed: int,
    operator_count: int = 2,
    merchant_count: int = 3,
    fish_per_operator: int | Sequence[int] = 3,
    initial_budget: int = 100,
    price_bounds: Mapping[str, tuple[int, int]] | None = None,
    decrement_percent: int = 25,
) -> AuctionState:
    """Create fresh state and a complete schedule before any auction runs."""
    for name, value in (
        ("operator_count", operator_count),
        ("merchant_count", merchant_count),
        ("initial_budget", initial_budget),
    ):
        if type(value) is not int or value < 0:
            raise ValueError(f"{name} must be a nonnegative integer")
    if type(seed) is not int:
        raise ValueError("seed must be an integer")
    if type(decrement_percent) is not int or not 1 <= decrement_percent <= 100:
        raise ValueError("decrement_percent must be an integer from 1 to 100")

    if type(fish_per_operator) is int:
        _validate_fish_count(fish_per_operator)
        fish_counts = [fish_per_operator] * operator_count
    elif isinstance(fish_per_operator, Sequence) and not isinstance(fish_per_operator, (str, bytes)):
        fish_counts = list(fish_per_operator)
        if len(fish_counts) != operator_count:
            raise ValueError("Provide one fish count per operator")
        for count in fish_counts:
            _validate_fish_count(count)
    else:
        raise ValueError("fish_per_operator must be an integer or a sequence of counts")

    bounds = dict.fromkeys(FISH_TYPES, (40, 20))
    if price_bounds is not None:
        if price_bounds.keys() - bounds.keys():
            raise ValueError("Price bounds may only be set for H, S, or T")
        bounds.update(price_bounds)
    prices_by_type = {
        fish_type: _price_ladder(start, floor, decrement_percent)
        for fish_type, (start, floor) in bounds.items()
    }

    rng = Random(seed)
    merchants: dict[int, MerchantState] = {}
    for merchant_id in range(1, merchant_count + 1):
        merchants[merchant_id] = {
            "merchant_id": merchant_id,
            "budget": initial_budget,
            "preference": rng.choice(FISH_TYPES),
            "inventory": {fish_type: rng.randint(0, 1) for fish_type in FISH_TYPES},
            "personality": rng.choice(PERSONALITIES),
        }

    operator_queues: deque[deque[ScheduledFish]] = deque()
    next_product_id = 1
    for operator_id, count in enumerate(fish_counts, start=1):
        fish: list[ScheduledFish] = []
        for _ in range(count):
            fish_type = rng.choice(FISH_TYPES)
            fish.append({
                "operator_id": operator_id,
                "product_id": next_product_id,
                "product_type": fish_type,
                "prices": prices_by_type[fish_type].copy(),
            })
            next_product_id += 1
        rng.shuffle(fish)
        if fish:
            operator_queues.append(deque(fish))

    remaining_fish: list[ScheduledFish] = []
    while operator_queues:
        queue = operator_queues.popleft()
        remaining_fish.append(queue.popleft())
        if queue:
            operator_queues.append(queue)

    return {
        "merchants": merchants,
        "remaining_fish": remaining_fish,
        "active_fish": None,
        "offer": None,
        "decisions": [],
        "decision_history": [],
        "winner_id": None,
        "completed": [],
    }


def _validate_fish_count(count: int) -> None:
    if type(count) is not int or count < 0:
        raise ValueError("Fish counts must be nonnegative integers")


def _price_ladder(start: int, floor: int, decrement_percent: int) -> list[int]:
    if type(start) is not int or type(floor) is not int or not 0 < floor <= start:
        raise ValueError("Each price interval must have integer bounds with 0 < floor <= start")
    spread = start - floor
    step = max(1, (spread * decrement_percent + 99) // 100)
    return [*range(start, floor, -step), floor]
