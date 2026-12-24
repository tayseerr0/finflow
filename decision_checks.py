"""Decision-quality checks. A well-formed reply can still be a bad decision.

Each check covers a choice that is wrong under the published rules whatever the style of the
consumer, so it needs no opinion about the best price.
"""
from auction_scenario import _price_ladder
from shared_reasoning import FISH_TYPES

PRICES = _price_ladder(40, 15, 25)


def _offer(kind, price):
    number = PRICES.index(price) + 1
    return {"operator_id": 1, "product_id": 1, "product_type": kind, "price": price, "round": number,
            "starting_price": PRICES[0], "prices_if_unsold": PRICES[number:]}


def _buyer(personality, **changes):
    buyer = {"merchant_id": 1, "budget": 60, "preference": "T", "inventory": dict.fromkeys(FISH_TYPES, 0),
             "personality": personality, "hunger": 0, "food": 2, "preferred_bonus": False,
             "policy": "adaptive", "income": 55,
             "shelf_life": 2, "days_left": 5, "stock_ages": [], "scarcity": True}
    return {**buyer, **changes}


def _view(kind):
    return {"fish_today": {**dict.fromkeys(FISH_TYPES, 0), kind: 1}, "consumers": 12,
            "opening_prices": {kind: PRICES[0]}, "floor": PRICES[-1]}


def _action(ask, kind, price, buyer):
    answer = ask(_view(kind), buyer)(_offer(kind, price), buyer)
    return answer["action"] if answer["status"] in ("mock", "llm") else None


def _starving(ask, kind, style):
    action = _action(ask, kind, PRICES[-1], _buyer(style, food=1, hunger=1, budget=PRICES[-1]))
    return action and action == "BUY"


def _affordable(ask, kind, style):
    action = _action(ask, kind, PRICES[0], _buyer(style, budget=PRICES[0] - 1))
    return action and action == "WAIT"


def _useless(ask, kind, style):
    stock = {**dict.fromkeys(FISH_TYPES, 0), "H": 1}
    buyer = _buyer(style, days_left=1, food=3, inventory=stock, stock_ages=[0])
    action = _action(ask, kind, PRICES[-1], buyer)
    return action and action == "WAIT"


def _consistent(ask, kind, style):
    buyer = _buyer(style)
    reasoner = ask(_view(kind), buyer)
    answers = [reasoner(_offer(kind, price), buyer) for price in PRICES]
    if any(a["status"] not in ("mock", "llm") for a in answers):
        return None
    actions = [a["action"] for a in answers]
    return actions == sorted(actions, reverse=True)  # WAIT at high prices, then BUY to the floor.


CHECKS = {
    "survives": ("Buys the last affordable fish when going without means death", _starving),
    "affordable": ("Never bids more than its balance", _affordable),
    "useful": ("Does not buy a fish that can never be eaten", _useless),
    "consistent": ("Accepting a price means accepting every lower price", _consistent),
}


def score(ask):
    """Count passed, failed and undecided cases per check.

    ask(view, buyer) returns the reasoner for that morning, so rules and daily plans share these cases.
    """
    results = {}
    for name, (_, check) in CHECKS.items():
        outcomes = [check(ask, kind, style) for kind in FISH_TYPES
                    for style in ("cautious", "greedy", "preference-driven")]
        results[name] = {"passed": outcomes.count(True), "failed": outcomes.count(False),
                         "undecided": outcomes.count(None)}
    return results


def ask_rule(rule):
    return lambda view, buyer: rule
