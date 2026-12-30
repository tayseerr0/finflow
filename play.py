"""A market with a person in one consumer's place.

The person's answers are a string with one letter for each price they were asked about. Every call
replays the market from the first day with those answers and stops at the next question, so a game
needs no session and the same answers always give the same game.
"""
from collections import OrderedDict

from economy import DAILY_NEED, advise, food_supply, simulate
from shared_reasoning import decide

PLAYER = 1
BUY, WAIT, SKIP, DONE = "BWSD"
MAX_ANSWERS = 1500


class Finished:
    """Auctions of finished days, so that a slow engine only has to run the current day again."""

    def __init__(self, size=60):
        self.size = size
        self.days = OrderedDict()

    def find(self, key, answers):
        used, final = self.days.get(key, (None, None))
        return (used, final) if used is not None and answers.startswith(used) else None

    def keep(self, key, used, final):
        self.days[key] = used, final
        self.days.move_to_end(key)
        while len(self.days) > self.size:
            self.days.popitem(last=False)


class Player:
    """Answer offers from the recorded letters. After the last one, note the question and wait."""

    def __init__(self, answers):
        self.answers = answers
        self.used = 0
        self.question = None
        self.skipped = None
        self.done = False

    def __call__(self, offer, buyer):
        def answer(action, reason):
            return {"action": action, "reason": reason, "status": "mock"}

        if self.question:
            return answer("WAIT", "Not decided yet.")
        if self.done:
            return answer("WAIT", "You left the auction.")
        if offer["product_id"] == self.skipped:
            return answer("WAIT", "You skipped this fish.")
        if offer["price"] > buyer["budget"]:
            return answer("WAIT", "You can't afford this price.")
        if self.used == len(self.answers):
            supply = food_supply(buyer)
            self.question = {"product": offer["product_id"], "round": offer["round"],
                             "safe_tonight": supply >= DAILY_NEED, "stocked": supply >= 2 * DAILY_NEED}
            return answer("WAIT", "Not decided yet.")
        letter = self.answers[self.used]
        self.used += 1
        if letter == BUY:
            return answer("BUY", "You wanted it at this price.")
        if letter == SKIP:
            self.skipped = offer["product_id"]
        self.done = letter == DONE
        return answer("WAIT", "You waited for a lower price." if letter == WAIT else
                      "You skipped this fish." if letter == SKIP else "You left the auction.")


def until(day, question):
    """Cut a day off at the question, so that nothing the person can't know yet is sent."""
    lots = []
    for lot in day["lots"]:
        if lot["product"] == question["product"]:
            shown = question["round"]
            lots.append({**lot, "price": None, "winner": None, "open": True,
                         "prices": lot["prices"][:shown], "rounds": lot["rounds"][:shown - 1]})
            break
        lots.append(lot)
    return {**{key: day[key] for key in ("day", "opening", "catches", "morning", "fleet_start")},
            "lots": lots, "open": True}


def play(config, answers, auction, known=0, finished=None):
    """Return the days after the first `known` ones, and the next question or how the game ended."""
    if config.policy == "gemini":
        raise ValueError("A game uses local rules only")
    if (not isinstance(answers, str) or len(answers) > MAX_ANSWERS or set(answers) - set("BWSD")
            or type(known) is not int or known < 0):
        raise ValueError("Invalid answers")
    player = Player(answers)
    rule = decide if config.policy == "baseline" else advise

    def reasoner(offer, buyer):
        return (player if buyer["merchant_id"] == PLAYER else rule)(offer, buyer)

    def agents(market):
        player.done = False
        return reasoner

    def replay(initial, *, tie_seed, reasoner):
        start = player.used
        key = config, tie_seed, answers[:start]
        hit = finished and finished.find(key, answers[start:])
        if hit:
            player.used += len(hit[0])
            return hit[1]
        final = auction(initial, tie_seed=tie_seed, reasoner=reasoner)
        if finished and not player.question:
            finished.keep(key, answers[start:player.used], final)
        return final

    days = []
    for day in simulate(config, auction=replay, agents=agents):
        if player.question:
            days.append(until(day, player.question))
            break
        days.append(day)
    if player.used < len(answers):
        raise ValueError("The game ended before the last answer")
    result = {"days": days[known:], "question": player.question}
    if not player.question:
        # The same market with a computer in the person's place. The catches are the same.
        *_, last = simulate(config, auction=auction)
        result["computer"] = last["people"][PLAYER - 1]
    return result
