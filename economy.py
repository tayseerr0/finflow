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
    "catch_max": (0, 12), "shelf_life": (1, 7), "hunger_limit": (1, 7),
    "start": (2, 100), "floor": (1, 99), "seed": (0, 999999),
}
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
    income: int = 22
    catch_min: int = 2
    catch_max: int = 6
    shelf_life: int = 2
    hunger_limit: int = 3
    start: int = 40
    floor: int = 15
    seed: int = 42
    policy: str = "adaptive"
    dynamic: bool = True
    bonus: bool = False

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


def advise(offer, buyer):
    """Only provide advice. The graph rechecks affordability and settles the sale."""
    def answer(action, reason):
        return dict(status="mock", action=action, reason=reason)

    price = offer["price"]
    kind = offer["product_type"]
    stock = sum(buyer["inventory"].values())
    if price > buyer["budget"]:
        return answer("WAIT", f"I have only {buyer['budget']} coins left.")
    favorite = kind == buyer["preference"]
    if buyer.get("meal_credit"):
        return answer("WAIT", "Yesterday’s favorite covers tonight’s meal.")
    if stock and (not favorite or stock >= buyer["capacity"]):
        return answer("WAIT", "I have food and want to avoid waste.")
    floor = (offer["prices_if_unsold"] or [price])[-1]
    spread = offer["starting_price"] - floor
    if buyer["policy"] == "frugal":
        target = floor + round(spread * (0.32 if favorite else 0.12))
    else:
        style = {"greedy": .46, "cautious": .12, "preference-driven": .22}
        weight = style[buyer["personality"]] + .22 * buyer["hunger"]
        weight += .26 if favorite else 0
        weight += .12 if buyer["scarcity"] else 0
        target = floor + round(spread * min(1, weight))
    if stock:
        target = floor
    if not stock and buyer["hunger"] + 1 >= buyer["hunger_limit"]:
        return answer("BUY", "I need a meal tonight to survive.")
    if price > target:
        return answer("WAIT", f"My limit for {FISH[kind]} is {target} coins.")
    if favorite:
        return answer("BUY", f"{FISH[kind].capitalize()} is my favorite and within budget.")
    return answer("BUY", f"I need dinner and {price} is within my limit.")


def residents(config):
    initial = initialize_auction(seed=config.seed, operator_count=0,
                                 merchant_count=config.consumers, initial_budget=config.cash)
    return [dict(id=i, name=NAMES[i-1], budget=m["budget"], preference=m["preference"],
                 personality=m["personality"], stock=[], hunger=0, death=None,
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
            hunger=person["hunger"], hunger_limit=config.hunger_limit, policy=config.policy,
            income=config.income, shelf_life=config.shelf_life, days_left=config.days-day+1,
            stock_ages=[day-item["day"] for item in person["stock"]],
            scarcity=len(schedule) < len(alive), capacity=min(2, config.shelf_life, config.days-day+1))
        if config.bonus:
            initial["merchants"][i].update(preferred_bonus=True, meal_credit=person.get("credit", False))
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
        if p.get("credit"):
            p["credit"] = False
            p["meals"] += 1
            p["hunger"] = 0
        elif p["stock"]:
            oldest = min(p["stock"], key=lambda item: (item["day"], item["type"] != p["preference"]))
            meals.append(dict(consumer=p["id"], **oldest))
            if config.bonus and oldest["type"] == p["preference"]:
                p["credit"] = True
            p["stock"].remove(oldest)
            p["meals"] += 1
            p["hunger"] = 0
        else:
            p["hunger"] += 1
            if p["hunger"] >= config.hunger_limit:
                p["death"] = day
                deaths.append(p["id"])
        expired = [item for item in p["stock"] if day-item["day"]+1 >= config.shelf_life]
        spoiled.extend(dict(consumer=p["id"], **item) for item in expired)
        p["stock"] = [item for item in p["stock"] if item not in expired]
    return meals, spoiled, deaths


def simulate(config, live=None, *, auction=None, agents=None):
    """Yield one record per day.

    Experiments may replace the auction engine, or pass agents: a function that receives the
    morning's market and returns that day's reasoner. The configured policy is then unused.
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
    for day in range(1, config.days+1):
        initial, catches = market(config, day, people, opening, first_id)
        for boat, catch in zip(boats, catches):
            boat["caught"] += catch
        morning = deepcopy(people)
        before = deepcopy(boats)
        if agents is not None:
            reasoner = agents(initial)
        final = auction(initial, tie_seed=config.seed + day, reasoner=reasoner)
        lots = settle(day, people, boats, final)
        for lot, item in zip(lots, initial["remaining_fish"], strict=True):
            lot["prices"] = item["prices"][:len(lot["rounds"])]
        first_id += len(lots)
        meals, spoiled, deaths = supper(config, people, day)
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
