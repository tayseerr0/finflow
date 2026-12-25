"""One bidding plan per consumer per day, instead of one reply for every price.

In a Dutch auction the real choice is the price at which to stop waiting. A plan states that
price for each species in advance, and code applies it to every offer. The market still checks
and settles each bid.
"""
from functools import partial

from auction_scenario import _price_ladder
from economy import DAILY_NEED, food_supply
from fireworks_reasoning import request_fireworks
from gemini_reasoning import DEFAULT_REQUEST_TIMEOUT, request_gemini
from shared_reasoning import FISH_TYPES

# What a model repeats back before it bids, so that code can tell a misread fact from a bad decision.
RECITED = ("food_supply", "food_needed_tonight", "days_left", "budget")
# Kept to types that structured-output providers share. valid_plan checks the ranges.
LIMITS_SCHEMA = {
    "type": "object",
    "properties": {kind: {"type": "integer"} for kind in FISH_TYPES},
    "required": list(FISH_TYPES),
    "additionalProperties": False,
}
PLAN_SCHEMA = {
    "type": "object",
    # Models write fields in this order, so the reasoning comes before the bids.
    "properties": {
        "facts": {"type": "object", "properties": {name: {"type": "integer"} for name in RECITED},
                  "required": list(RECITED), "additionalProperties": False},
        "situation": {"type": "string"},
        "safe_tonight": {"type": "boolean"},
        "last_day": {"type": "boolean"},
        "nights_to_cover": {"type": "integer"},
        "reason": {"type": "string"},
        "urgent_limits": LIMITS_SCHEMA,
        "limits": LIMITS_SCHEMA,
        "enough_food": {"type": "integer"},
    },
    "required": ["facts", "situation", "safe_tonight", "last_day", "nights_to_cover", "reason",
                 "urgent_limits", "limits", "enough_food"],
    "additionalProperties": False,
}
# The same decision without the steps, to measure whether the steps themselves change the bids.
BARE_FIELDS = ("urgent_limits", "limits", "enough_food", "reason")
BARE_SCHEMA = {**PLAN_SCHEMA, "properties": {name: PLAN_SCHEMA["properties"][name] for name in BARE_FIELDS},
               "required": list(BARE_FIELDS)}
PLAN_OUTPUT_TOKENS = 1024
# State the goal and the facts, never a strategy. Otherwise a run measures this text, not the model.
# Raise the version with every change here or in consumer_view, so that results stay apart.
PROMPT_VERSION = 3
_INSTRUCTIONS = """You are a consumer on an island where all food comes from a daily Dutch fish auction. Plan your bids for today before the market opens.

Your goal is to survive every evening until the market closes for good. Coins only buy fish, and coins left after that are worth nothing. days_left counts the days that remain, including today, so the market closes after today only if days_left is 1.

Fish are sold one at a time. Each starts at its opening price and falls in steps to the floor. The first price that any consumer accepts ends the sale, and a random draw decides between consumers who accept the same price. A fish that nobody accepts at the floor is thrown away. The market lists today's fish by species in fish_today (H is hake, S is sole, T is tuna), how many consumers are bidding, the opening prices and the floor. yesterday gives, for each species, how many fish were sold, the lowest, average and highest sale price, and how many were thrown away. It is null on the first day. You do not know the order of sale or what others will pay today.{others}

Your food_level runs from 0 to 3. Each evening it falls by 2, then you eat fish until it is back to 2. Fish that would spoil tonight can raise it to 3. A level below 0 after eating kills you permanently. Fish spoil after shelf_life nights, counting the night of purchase.

These numbers about you are already worked out:
- food_per_fish: the food one fish of each species restores to you.
- food_supply: your food_level plus everything your stock can restore.
- food_needed_tonight: how much more food you must buy today to survive tonight.
- nights_covered: how many nights you survive without buying anything, counting tonight. Every 2 points of food_supply cover one night, unless fish spoil first.

You have budget coins today. Your daily income is already included and arrives again every morning.

Your personality is a tendency, not a rule. A cautious consumer dislikes paying high prices. A greedy one wants to secure food early, even at a higher price. A preference-driven one cares about eating its preferred_species. For everyone, preferred_species is a matter of taste, and any extra food from it is already in food_per_fish.

{form}"""
_STEPS_FORM = """Return these fields in this order. Work through the first six before you choose any price.
- facts: copy food_supply, food_needed_tonight, days_left and budget exactly as given.
- situation: one or two short sentences on what those facts mean for you today.
- safe_tonight: true if you survive tonight without buying anything.
- last_day: true if the market closes for good after today.
- nights_to_cover: how many nights you want your food to cover by the end of today's sales, counting tonight.
- reason: one short sentence explaining the main trade-off in your bids.
- urgent_limits: for H, S and T, the highest price you accept while your food_supply is below 2. A limit below the floor refuses that species.
- limits: the same, used once your food_supply is 2 or more.
- enough_food: stop bidding once your food_supply reaches this number.

Answer only with JSON in this form: {"facts": {"food_supply": integer, "food_needed_tonight": integer, "days_left": integer, "budget": integer}, "situation": string, "safe_tonight": boolean, "last_day": boolean, "nights_to_cover": integer, "reason": string, "urgent_limits": {"H": integer, "S": integer, "T": integer}, "limits": {"H": integer, "S": integer, "T": integer}, "enough_food": integer}"""
_BARE_FORM = """Return these fields in this order.
- urgent_limits: for H, S and T, the highest price you accept while your food_supply is below 2. A limit below the floor refuses that species.
- limits: the same, used once your food_supply is 2 or more.
- enough_food: stop bidding once your food_supply reaches this number.
- reason: one short sentence explaining the main trade-off.

Answer only with JSON in this form: {"urgent_limits": {"H": integer, "S": integer, "T": integer}, "limits": {"H": integer, "S": integer, "T": integer}, "enough_food": integer, "reason": string}"""
OTHERS = " others_short_of_food is how many of the other consumers have a food_supply below 2 this morning."


def plan_instructions(show_others=False, steps=True):
    """Return the prompt. Variants differ only in the sentence about other consumers and in the answer's form."""
    text = _INSTRUCTIONS.replace("{others}", OTHERS if show_others else "")
    return text.replace("{form}", _STEPS_FORM if steps else _BARE_FORM)


def valid_plan(answer, steps=True):
    """Return the plan with trimmed text, or None if it breaks the contract. Wrong facts are kept for scoring."""
    def whole(value):
        return type(value) is int and value >= 0

    if not isinstance(answer, dict) or set(answer) != set((PLAN_SCHEMA if steps else BARE_SCHEMA)["required"]):
        return None
    for limits in (answer["urgent_limits"], answer["limits"]):
        if not isinstance(limits, dict) or set(limits) != set(FISH_TYPES) or not all(map(whole, limits.values())):
            return None
    if not whole(answer["enough_food"]) or not isinstance(answer["reason"], str) or not answer["reason"].strip():
        return None
    answer = {**answer, "reason": answer["reason"].strip()}
    if not steps:
        return answer
    facts = answer["facts"]
    if not isinstance(facts, dict) or set(facts) != set(RECITED) or any(type(value) is not int for value in facts.values()):
        return None
    if not whole(answer["nights_to_cover"]):
        return None
    if type(answer["safe_tonight"]) is not bool or type(answer["last_day"]) is not bool:
        return None
    if not isinstance(answer["situation"], str) or not answer["situation"].strip():
        return None
    return {**answer, "situation": answer["situation"].strip()}


def apply_plan(plan, offer, buyer):
    """Answer one offer from a plan. A failed plan gives no decision all day."""
    if plan["status"] not in ("mock", "llm"):
        return {"action": "WAIT", "reason": plan["reason"], "status": plan["status"]}
    supply = food_supply(buyer)
    limit = 0
    if supply < plan["enough_food"]:
        limit = plan["urgent_limits" if supply < DAILY_NEED else "limits"][offer["product_type"]]
    buy = offer["price"] <= min(limit, buyer["budget"])
    return {"action": "BUY" if buy else "WAIT", "reason": plan["reason"], "status": plan["status"]}


def _sales(lots):
    """Summarise one day's sales by species."""
    summary = {}
    for kind in FISH_TYPES:
        offered = [lot for lot in lots if lot["type"] == kind]
        prices = [lot["price"] for lot in offered if lot["winner"] is not None]
        summary[kind] = {"sold": len(prices), "lowest": min(prices, default=None),
                         "average": round(sum(prices) / len(prices)) if prices else None,
                         "highest": max(prices, default=None), "thrown_away": len(offered) - len(prices)}
    return summary


def market_view(market):
    """Collect the market's state before the first sale. plan_with decides how much of it a model sees."""
    yesterday = market.get("yesterday")
    fish = market["remaining_fish"]
    return {
        "fish_today": {kind: sum(item["product_type"] == kind for item in fish) for kind in FISH_TYPES},
        "consumers": len(market["merchants"]),
        "opening_prices": {item["product_type"]: item["prices"][0] for item in fish},
        "floor": min((item["prices"][-1] for item in fish), default=None),
        "yesterday": _sales(yesterday) if yesterday is not None else None,
        "short_of_food": sum(food_supply(buyer) < DAILY_NEED for buyer in market["merchants"].values()),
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
    """Read a rule's limits off the price ladder. Exact for rules with one limit per species, before and after dinner is covered."""
    def limit(kind, food):
        if kind not in view["opening_prices"]:
            return 0
        prices = _price_ladder(view["opening_prices"][kind], view["floor"], 25)
        for number, price in enumerate(prices, 1):
            offer = {"operator_id": 1, "product_id": 1, "product_type": kind, "price": price, "round": number,
                     "starting_price": prices[0], "prices_if_unsold": prices[number:]}
            # A rich buyer reveals the limit. apply_plan checks the real budget.
            state = {**buyer, "budget": 10**9, "food": food, "inventory": dict.fromkeys(FISH_TYPES, 0)}
            if rule(offer, state)["action"] == "BUY":
                return price
        return 0

    return {"urgent_limits": {kind: limit(kind, 0) for kind in FISH_TYPES},
            "limits": {kind: limit(kind, DAILY_NEED) for kind in FISH_TYPES},
            "enough_food": 2 * DAILY_NEED, "reason": "Limits taken from a fixed rule.", "status": "mock"}


def consumer_view(buyer):
    """Describe one consumer to a model. Sums are done here, because models get them wrong."""
    supply = food_supply(buyer)
    favorite = buyer["preference"]
    return {
        **{key: buyer[key] for key in ("budget", "income", "days_left", "personality", "shelf_life")},
        "preferred_species": favorite,
        "food_per_fish": {kind: 2 if buyer["preferred_bonus"] and kind == favorite else 1 for kind in FISH_TYPES},
        "food_level": buyer["food"],
        "stock": buyer["inventory"],
        "stock_ages": buyer["stock_ages"],
        "food_supply": supply,
        "food_needed_tonight": max(0, DAILY_NEED - supply),
        "nights_covered": supply // DAILY_NEED,
    }


def plan_content(view, buyer, show_others=False):
    """Return everything a model sees besides the prompt. How many others lack food is only shown on request."""
    market = {key: value for key, value in view.items() if key != "short_of_food"}
    if show_others:
        market["others_short_of_food"] = view["short_of_food"] - (food_supply(buyer) < DAILY_NEED)
    return {"market": market, "consumer": consumer_view(buyer)}


def plan_with(send, view, buyer, *, api_key, show_others=False, steps=True, timeout=DEFAULT_REQUEST_TIMEOUT,
              pace=None, on_reply=None):
    """Ask one provider for a plan. Every provider gets the same prompt and schema."""
    return send(plan_content(view, buyer, show_others), partial(valid_plan, steps=steps),
                instructions=plan_instructions(show_others, steps), schema=PLAN_SCHEMA if steps else BARE_SCHEMA, api_key=api_key, timeout=timeout,
                max_output_tokens=PLAN_OUTPUT_TOKENS, pace=pace, on_reply=on_reply)


# Only the pilot and tests use these. The app does not.
plan_with_gemini = partial(plan_with, request_gemini)
plan_with_fireworks = partial(plan_with, request_fireworks)


def rule_planner(rule):
    return partial(plan_from_rule, rule)
