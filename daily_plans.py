"""One bidding plan per consumer per day, instead of one reply for every price.

In a Dutch auction the real choice is the price at which to stop waiting. A plan states that
price for each species in advance, and code applies it to every offer. The market still checks
and settles each bid.
"""
from functools import partial

from auction_scenario import _price_ladder
from gemini_reasoning import DEFAULT_REQUEST_TIMEOUT, request_gemini
from shared_reasoning import FISH_TYPES

# Kept to types that structured-output providers share. valid_plan checks the ranges.
LIMITS_SCHEMA = {
    "type": "object",
    "properties": {kind: {"type": "integer"} for kind in FISH_TYPES},
    "required": list(FISH_TYPES),
    "additionalProperties": False,
}
PLAN_SCHEMA = {
    "type": "object",
    "properties": {"limits": LIMITS_SCHEMA, "spare_limits": LIMITS_SCHEMA,
                   "max_stock": {"type": "integer"}, "reason": {"type": "string"}},
    "required": ["limits", "spare_limits", "max_stock", "reason"],
    "additionalProperties": False,
}
PLAN_INSTRUCTIONS = """You are a consumer on an island where all food comes from a daily Dutch fish auction. Plan your bids for today before the market opens.

Fish are sold one at a time. Each starts at its opening price and falls in steps to the floor. The first price that any consumer accepts ends the sale, and a random draw decides between consumers who accept the same price. A fish that nobody accepts at the floor is thrown away. The market state lists today's fish by species in fish_today, how many consumers are bidding, the opening prices and the floor. You do not know the order of sale or what others will pay.

Each night you eat one fish, oldest first. A meal resets hunger to zero. Missing a meal raises hunger by one, and reaching hunger_limit kills you permanently. You receive income every morning, already included in today's budget. Fish spoil after shelf_life nights, counting the night of purchase. There are days_left days including today. If preferred_bonus is true, eating your preferred species also covers the next night. If meal_credit is true, tonight is already covered. Your personality is a tendency, not a rule.

Return four fields:
- limits: for H (hake), S (sole) and T (tuna), the highest price you accept while you own no fish. Use 0 to refuse a species.
- spare_limits: the same, used while you already own at least one fish.
- max_stock: stop bidding once you own this many fish.
- reason: one short sentence explaining the main trade-off."""


def valid_plan(answer):
    """Return the plan with a trimmed reason, or None if it breaks the contract."""
    def whole(value):
        return type(value) is int and value >= 0

    if not isinstance(answer, dict) or set(answer) != set(PLAN_SCHEMA["required"]):
        return None
    for limits in (answer["limits"], answer["spare_limits"]):
        if not isinstance(limits, dict) or set(limits) != set(FISH_TYPES) or not all(map(whole, limits.values())):
            return None
    if not whole(answer["max_stock"]) or not isinstance(answer["reason"], str) or not answer["reason"].strip():
        return None
    return {**answer, "reason": answer["reason"].strip()}


def apply_plan(plan, offer, buyer):
    """Answer one offer from a plan. A failed plan gives no decision all day."""
    if plan["status"] not in ("mock", "llm"):
        return {"action": "WAIT", "reason": plan["reason"], "status": plan["status"]}
    stock = sum(buyer["inventory"].values())
    limit = 0
    if stock < plan["max_stock"]:
        limit = plan["spare_limits" if stock else "limits"][offer["product_type"]]
    buy = offer["price"] <= min(limit, buyer["budget"])
    return {"action": "BUY" if buy else "WAIT", "reason": plan["reason"], "status": plan["status"]}


def market_view(market):
    """Collect what every consumer can see before the first sale."""
    fish = market["remaining_fish"]
    return {
        "fish_today": {kind: sum(item["product_type"] == kind for item in fish) for kind in FISH_TYPES},
        "consumers": len(market["merchants"]),
        "opening_prices": {item["product_type"]: item["prices"][0] for item in fish},
        "floor": min((item["prices"][-1] for item in fish), default=None),
    }


def daily(planner, plans=None):
    """Return agents for simulate that ask planner(view, buyer) once per consumer each morning.

    Pass a list as plans to keep every plan for later analysis.
    """
    def agents(market):
        view = market_view(market)
        today = {}
        if market["remaining_fish"]:
            today = {i: planner(view, buyer) for i, buyer in market["merchants"].items()}
        if plans is not None:
            plans.extend({"merchant_id": i, "days_left": market["merchants"][i]["days_left"], **plan}
                         for i, plan in today.items())
        return lambda offer, buyer: apply_plan(today[buyer["merchant_id"]], offer, buyer)
    return agents


def plan_from_rule(rule, view, buyer):
    """Read a rule's limits off the price ladder. Exact for rules with one limit per species and stock level."""
    def limit(kind, stock):
        if kind not in view["opening_prices"]:
            return 0
        prices = _price_ladder(view["opening_prices"][kind], view["floor"], 25)
        for number, price in enumerate(prices, 1):
            offer = {"operator_id": 1, "product_id": 1, "product_type": kind, "price": price, "round": number,
                     "starting_price": prices[0], "prices_if_unsold": prices[number:]}
            # A rich buyer reveals the limit. apply_plan checks the real budget.
            state = {**buyer, "budget": 10**9, "inventory": {**dict.fromkeys(FISH_TYPES, 0), kind: stock}}
            if rule(offer, state)["action"] == "BUY":
                return price
        return 0

    return {"limits": {kind: limit(kind, 0) for kind in FISH_TYPES},
            "spare_limits": {kind: limit(kind, 1) for kind in FISH_TYPES},
            "max_stock": buyer["capacity"], "reason": "Limits taken from a fixed rule.", "status": "mock"}


def plan_with_gemini(view, buyer, *, api_key, timeout=DEFAULT_REQUEST_TIMEOUT, pace=None):
    """Ask Gemini for one plan. Nothing in the app or the experiment command calls this yet."""
    return request_gemini({"market": view, "consumer": dict(buyer)}, valid_plan,
                          instructions=PLAN_INSTRUCTIONS, schema=PLAN_SCHEMA,
                          api_key=api_key, timeout=timeout, max_output_tokens=1024, pace=pace)


def rule_planner(rule):
    return partial(plan_from_rule, rule)
