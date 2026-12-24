"""Rules that experiments compare, and a way to mix them in one population."""
from random import Random

from economy import DAILY_NEED, advise, food_supply
from shared_reasoning import decide


def _answer(buy, reason):
    return {"status": "mock", "action": "BUY" if buy else "WAIT", "reason": reason}


def adaptive(offer, buyer):
    return advise(offer, {**buyer, "policy": "adaptive"})


def frugal(offer, buyer):
    return advise(offer, {**buyer, "policy": "frugal"})


def grabber(offer, buyer):
    """Buy at any affordable price until dinner and a full reserve are covered."""
    buy = food_supply(buyer) < 2 * DAILY_NEED and offer["price"] <= buyer["budget"]
    return _answer(buy, "I take any fish I can afford until I have a reserve.")


def random_bidder(seed):
    """Bid at random until dinner and a full reserve are covered. Each choice depends only on the seed and the offer."""
    def choose(offer, buyer):
        draw = Random(f"{seed}/{offer['product_id']}/{offer['round']}/{buyer['merchant_id']}").random()
        return _answer(draw < 0.3 and grabber(offer, buyer)["action"] == "BUY", "I bid at random.")
    return choose


def rules(seed):
    """Every reference rule by name. The seed only affects the random bidder."""
    return {"adaptive": adaptive, "frugal": frugal, "collection": decide,
            "grabber": grabber, "random": random_bidder(seed)}


def population(default, exceptions=None):
    """Return agents for simulate: one rule for everyone, except the listed consumer IDs."""
    exceptions = exceptions or {}

    def reasoner(offer, buyer):
        return exceptions.get(buyer["merchant_id"], default)(offer, buyer)
    return lambda market: reasoner
