"""Plain-loop auction for offline experiments and the browser demo. It must match the LangGraph engine exactly."""
from random import Random

from auction_merchant import merchant, validate_schedule
from auction_resolver import resolver
from shared_reasoning import decide


def run_local_auction(initial_state, *, tie_seed, reasoner=None):
    """Run the same auction as run_auction, without a graph. Decisions stay sequential."""
    validate_schedule(initial_state)
    reasoner = reasoner or decide
    rng = Random(tie_seed)
    merchants = {i: {**m, "inventory": m["inventory"].copy()} for i, m in initial_state["merchants"].items()}
    history, completed = [], []
    for fish in initial_state["remaining_fish"]:
        prices, kind = fish["prices"], fish["product_type"]
        for number, price in enumerate(prices, 1):
            offer = {"operator_id": fish["operator_id"], "product_id": fish["product_id"],
                     "product_type": kind, "price": price, "round": number}
            decisions = []
            for _, state in sorted(merchants.items()):
                decisions += merchant({
                    "offer": offer, "starting_price": prices[0], "prices_if_unsold": prices[number:],
                    "merchant_data": {**state, "inventory": state["inventory"].copy()},
                }, reasoner)["decisions"]
            history += decisions
            winner_id = resolver(offer, merchants, decisions, rng)
            if winner_id is not None:
                break
        sold = winner_id is not None
        if sold:
            winner = merchants[winner_id]
            winner["budget"] -= price
            winner["inventory"][kind] = winner["inventory"].get(kind, 0) + 1
        completed.append({
            "outcome": "SOLD" if sold else "DISCARDED", "offer": offer, "decisions": decisions,
            "merchant_id": winner_id, "sale_price": price if sold else 0,
            "purchase_id": len(completed) + 1 if sold else None,
        })
    return {**initial_state, "merchants": merchants, "remaining_fish": [], "active_fish": None,
            "offer": None, "decisions": [], "decision_history": history, "winner_id": None,
            "completed": completed}
