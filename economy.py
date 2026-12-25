"""One LangGraph market per day. All randomness is run-local and replayable."""
from collections import Counter
from copy import deepcopy
from dataclasses import dataclass, fields
from random import Random

from auction_scenario import initialize_auction, _price_ladder
from shared_reasoning import FISH_TYPES

# Domain bounds double as input constraints for the simulator controls.
LIMITS = {
    "fishers": (1, 5), "consumers": (1, 18), "days": (1, 30),
    "cash": (0, 300), "income": (0, 80), "catch_min": (0, 12),
    "catch_max": (0, 12), "shelf_life": (1, 7),
    "start": (2, 100), "floor": (1, 99), "seed": (0, 999999),
    "food": (0, 3), "memory": (0, 7),
}
# Food levels run from 0 to FULL. Every evening costs DAILY_NEED, and falling below 0 is death.
FULL = 3
DAILY_NEED = 2
POLICIES = ("adaptive", "frugal", "baseline", "gemini")
NAMES = ("Alba", "Nil", "Mar", "Pol", "Laia", "Biel", "Ona", "Pau", "Gala",
         "Jan", "Iris", "Teo", "Nora", "Roc", "Jana", "Max", "Lia", "Oriol")
FISHERS = ("Bruna", "Pep", "Aina", "Joan", "Rosa")
FISH = {"H": "hake", "S": "sole", "T": "tuna"}


@dataclass(frozen=True)
class Settings:
    fishers: int = 3
    consumers: int = 12
    days: int = 10
    cash: int = 55
    income: int = 55
    catch_min: int = 6
    catch_max: int = 9
    shelf_life: int = 2
    start: int = 40
    floor: int = 15
    seed: int = 42
    policy: str = "adaptive"
    dynamic: bool = True
    bonus: bool = False
    food: int = 3
    memory: int = 3

    def __post_init__(self):
        for key, (low, high) in LIMITS.items():
            value = getattr(self, key)
            if type(value) is not int or not low <= value <= high:
                raise ValueError(f"{key} must be an integer from {low} to {high}")
        if self.catch_min > self.catch_max:
            raise ValueError("Minimum catch exceeds maximum catch")
        if self.start <= self.floor:
            raise ValueError("Opening price must exceed the floor")
        if self.policy not in POLICIES or type(self.dynamic) is not bool or type(self.bonus) is not bool:
            raise ValueError("Invalid market policy")

    @classmethod
    def parse(cls, data):
        if not isinstance(data, dict) or data.keys() - {f.name for f in fields(cls)}:
            raise ValueError("Unknown settings")
        return cls(**data)


def counts(stock):
    inventory = Counter(item["type"] for item in stock)
    return {kind: inventory[kind] for kind in FISH_TYPES}


def food_supply(buyer):
    """Food level plus what the pantry can still restore."""
    points = buyer["food"] + sum(buyer["inventory"].values())
    return points + (buyer["inventory"][buyer["preference"]] if buyer["preferred_bonus"] else 0)


def recall(memory, kind):
    """Sum up the remembered days: the usual price of a species, bids lost and nights without enough food."""
    prices = [day["prices"][kind] for day in memory if day["prices"][kind] is not None]
    return {"usual": round(sum(prices) / len(prices)) if prices else None,
            "lost": sum(day["lost"] for day in memory), "hungry": sum(day["hungry"] for day in memory)}


def remember(config, population, lots, day):
    """Let the living keep their last days: average prices by species, sales they bid on and lost, and hunger."""
    prices = {}
    for kind in FISH_TYPES:
        sold = [lot["price"] for lot in lots if lot["type"] == kind and lot["winner"] is not None]
        prices[kind] = round(sum(sold) / len(sold)) if sold else None
    for person in population:
        if person["death"] is None and config.memory:
            lost = sum(lot["winner"] not in (None, person["id"]) and any(
                bid["id"] == person["id"] and bid["action"] == "BUY" for bid in lot["rounds"][-1]) for lot in lots)
            person["memory"] = [*person["memory"], dict(
                day=day, prices=prices, lost=lost, hungry=person["food"] < DAILY_NEED)][-config.memory:]


def advise(offer, buyer):
    """Only provide advice. The graph rechecks affordability and settles the sale."""
    def answer(action, reason):
        return dict(status="mock", action=action, reason=reason)

    price = offer["price"]
    kind = offer["product_type"]
    if price > buyer["budget"]:
        return answer("WAIT", f"I have only {buyer['budget']} coins left.")
    favorite = kind == buyer["preference"]
    supply = food_supply(buyer)
    past = recall(buyer.get("memory", ()), kind)
    if supply < DAILY_NEED:
        return answer("BUY", "I need food tonight to survive.")
    if supply >= 2 * DAILY_NEED:
        return answer("WAIT", "I have enough for dinner and a reserve.")
    floor = (offer["prices_if_unsold"] or [price])[-1]
    spread = offer["starting_price"] - floor
    if buyer["policy"] == "frugal":
        weight = 0.32 if favorite else 0.12
    else:
        style = {"greedy": .46, "cautious": .12, "preference-driven": .22}
        weight = style[buyer["personality"]] + .22 * buyer["hunger"]
        weight += .26 if favorite else 0
        weight += .12 if buyer["scarcity"] else 0
    # Bids lost and hungry nights make a consumer bolder, but not past what the fish usually costs.
    pushed = weight + .06 * min(3, past["lost"]) + .06 * min(3, past["hungry"])
    target = plain = floor + round(spread * min(1, weight))
    if past["usual"] is not None:
        target = floor + round(spread * min(1, pushed))
        target = max(floor, min(target, past["usual"]))
    if price > target:
        if target < plain:
            return answer("WAIT", f"I remember {FISH[kind]} selling for about {past['usual']}, so {price} is too much.")
        return answer("WAIT", f"My limit for {FISH[kind]} is {target} coins.")
    if price > plain:
        return answer("BUY", f"I missed out before, so I now go up to {target} for {FISH[kind]}.")
    if favorite:
        return answer("BUY", f"{FISH[kind].capitalize()} is my favorite and within budget.")
    return answer("BUY", f"I need dinner and {price} is within my limit.")


def residents(config):
    initial = initialize_auction(seed=config.seed, operator_count=0,
                                 merchant_count=config.consumers, initial_budget=config.cash)
    return [dict(id=i, name=NAMES[i-1], budget=m["budget"], preference=m["preference"],
                 personality=m["personality"], stock=[], food=config.food,
                 hunger=max(0, DAILY_NEED - config.food), memory=[], death=None,
                 spent=0, meals=0, favorites=0, wins=0)
            for i, m in initial["merchants"].items()]


def market(config, day, population, opening, first_id):
    rng = Random(config.seed * 1000 + day)
    catches = [rng.randint(config.catch_min, config.catch_max) for _ in range(config.fishers)]
    initial = initialize_auction(seed=rng.getrandbits(32), operator_count=config.fishers,
                                 merchant_count=0, fish_per_operator=catches)
    schedule = initial["remaining_fish"]
    for index, fish in enumerate(schedule, first_id):
        fish["product_id"] = index
        fish["prices"] = _price_ladder(opening[fish["product_type"]], config.floor, 25)
    alive = [p for p in population if p["death"] is None]
    for person in alive:
        person["budget"] += config.income
        i = person["id"]
        initial["merchants"][i] = dict(
            merchant_id=i, budget=person["budget"], preference=person["preference"],
            inventory=counts(person["stock"]), personality=person["personality"],
            hunger=person["hunger"], food=person["food"], preferred_bonus=config.bonus, policy=config.policy,
            income=config.income, shelf_life=config.shelf_life, days_left=config.days-day+1,
            stock_ages=[day-item["day"] for item in person["stock"]],
            scarcity=len(schedule) < len(alive))
        # Without memory, consumers get exactly what earlier experiments gave them.
        if config.memory:
            initial["merchants"][i]["memory"] = person["memory"]
    return initial, catches


def settle(day, population, boats, final):
    # Reconstruct each intermediate state from graph settlements for accurate seeking.
    rounds = {}
    for decision in final["decision_history"]:
        offer = decision["offer"]
        key = offer["product_id"], offer["round"]
        bid = dict(id=decision["merchant_id"], action=decision["action"],
                   reason=decision["reason"], status=decision["status"])
        if decision["attempts"]:
            bid.update(attempts=decision["attempts"], dialogue=decision["dialogue"])
        rounds.setdefault(key, []).append(bid)
    lots = []
    for result in final["completed"]:
        offer = result["offer"]
        pid, kind = offer["product_id"], offer["product_type"]
        fisher, winner = offer["operator_id"], result["merchant_id"]
        price = result["sale_price"]
        if winner is not None:
            person = population[winner-1]
            person["budget"] -= price
            person["spent"] += price
            person["wins"] += 1
            person["favorites"] += int(kind == person["preference"])
            person["stock"].append(dict(id=pid, type=kind, day=day))
            boats[fisher-1]["revenue"] += price
            boats[fisher-1]["sold"] += 1
        lots.append(dict(product=pid, type=kind, fisher=fisher, price=price, winner=winner,
                         rounds=[rounds.get((pid, n), []) for n in range(1, offer["round"]+1)]))
    for person in population:
        if person["death"] is None:
            merchant = final["merchants"][person["id"]]
            if (merchant["budget"] != person["budget"] or
                    merchant["inventory"] != counts(person["stock"])):
                raise RuntimeError("Graph settlement and household ledger diverged")
    return lots


def supper(config, population, day):
    meals, spoiled, deaths = [], [], []
    for p in population:
        if p["death"] is not None:
            continue
        def value(item, eater=p):
            return 2 if config.bonus and item["type"] == eater["preference"] else 1

        level = p["food"] - DAILY_NEED
        eaten = 0
        # Eat up to the daily need. Only fish that would spoil tonight can fill the last point.
        while level < FULL:
            eligible = [item for item in p["stock"]
                        if level < DAILY_NEED or day - item["day"] + 1 >= config.shelf_life]
            if not eligible:
                break
            fish = max(eligible, key=lambda item: (min(FULL-level, value(item)), -item["day"], -value(item)))
            level = min(FULL, level + value(fish))
            meals.append(dict(consumer=p["id"], **fish))
            p["stock"].remove(fish)
            eaten += 1
        p["meals"] += int(eaten > 0)
        p["food"] = level
        p["hunger"] = max(0, DAILY_NEED - level)
        if level < 0:
            p["death"] = day
            deaths.append(p["id"])
        expired = [item for item in p["stock"] if day-item["day"]+1 >= config.shelf_life]
        spoiled.extend(dict(consumer=p["id"], **item) for item in expired)
        p["stock"] = [item for item in p["stock"] if item not in expired]
    return meals, spoiled, deaths


def simulate(config, live=None, *, auction=None, agents=None):
    """Yield one record per day.

    Experiments may replace the auction engine, or pass agents: a function that receives the
    morning's market, with the previous day's sales as "yesterday", and returns that day's reasoner. The
    configured policy is then unused.
    """
    if auction is None:
        # Imported here so that the browser demo can simulate without LangGraph.
        from langgraph_auction import run_auction as auction
    reasoner = None if config.policy == "baseline" else advise
    if agents is None and config.policy == "gemini":
        if live is None or not live.active:
            raise ValueError("A live run requires an explicit budget")
        reasoner = live.decide
    people = residents(config)
    boats = [dict(id=i+1, name=name, revenue=0, sold=0, caught=0)
             for i, name in enumerate(FISHERS[:config.fishers])]
    opening = dict.fromkeys(FISH_TYPES, config.start)
    first_id = 1
    lots = None
    for day in range(1, config.days+1):
        initial, catches = market(config, day, people, opening, first_id)
        for boat, catch in zip(boats, catches):
            boat["caught"] += catch
        morning = deepcopy(people)
        before = deepcopy(boats)
        if agents is not None:
            reasoner = agents({**initial, "yesterday": lots})
        final = auction(initial, tie_seed=config.seed + day, reasoner=reasoner)
        lots = settle(day, people, boats, final)
        for lot, item in zip(lots, initial["remaining_fish"], strict=True):
            lot["prices"] = item["prices"][:len(lot["rounds"])]
        first_id += len(lots)
        meals, spoiled, deaths = supper(config, people, day)
        remember(config, people, lots, day)
        alive = sum(p["death"] is None for p in people)
        yield dict(day=day, opening=opening.copy(), catches=catches, morning=morning,
                   lots=lots, meals=meals, spoiled=spoiled, deaths=deaths, alive=alive,
                   people=deepcopy(people), fleet_start=before, fleet=deepcopy(boats))
        if not alive:
            break
        if config.dynamic:
            for kind in FISH_TYPES:
                offered = [lot for lot in lots if lot["type"] == kind]
                if not offered:
                    continue
                mean = sum(lot["price"] for lot in offered) / len(offered)
                delta = 2 if mean >= opening[kind] * .75 else -2 if mean < opening[kind] * .55 else 0
                opening[kind] = max(config.floor+1, min(config.start+12, opening[kind]+delta))
