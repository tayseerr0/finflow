"""Run the offline experiments over many seeds and print the tables as Markdown. No model calls."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from functools import partial
from math import sqrt
from pathlib import Path
from random import Random
from statistics import fmean, stdev

from daily_plans import daily, rule_planner
from decision_checks import CHECKS, ask_rule, score
from economy import DAILY_NEED, FISH_TYPES, Settings, market, simulate
from local_auction import run_local_auction
from strategies import population, rules

# The published tables compare rules without memory. Keep it off so that they stay reproducible.
DEFAULT = Settings(memory=0)
SCARCITY = replace(DEFAULT, catch_min=6, catch_max=8)
RULES = {"adaptive": "Adaptive survival", "frugal": "Frugal bidding", "collection": "Original collection",
         "grabber": "Grabber", "random": "Random bidding"}
SUPPLIES = ((5, 7), (6, 8), (6, 9), (7, 9), (8, 10))


def seeds(count):
    # Tie streams use seed + day, so nearby seeds would share them. Runs last at most 30 days.
    return [100 * number for number in range(1, count + 1)]


def run(config, agents):
    """Return the days of one local run."""
    return list(simulate(config, auction=run_local_auction, agents=agents))


def gini(values):
    """Inequality from 0, when everyone has the same, towards 1, when one has everything."""
    ordered, total = sorted(values), sum(values)
    if not total:
        return 0.0
    count = len(ordered)
    return sum((2 * rank - count - 1) * value for rank, value in enumerate(ordered, 1)) / (count * total)


def outcome(days, members=()):
    """Summarise the final day for the sellers, the group and the listed consumers."""
    people = days[-1]["people"]
    alive = {person["id"] for person in people if person["death"] is None}
    chosen = [person for person in people if person["id"] in members]
    revenue = sum(person["spent"] for person in people)
    return {"alive": len(alive), "members": len(alive & set(members)),
            "revenue": revenue, "price": revenue / max(1, sum(person["wins"] for person in people)),
            "meals": sum(person["meals"] for person in people),
            "favorites": sum(person["favorites"] for person in people),
            "coins": fmean([p["budget"] for p in people if p["id"] in alive]) if alive else 0.0,
            "inequality": gini([person["meals"] for person in people]),
            "own": {key: sum(person[key] for person in chosen) for key in ("meals", "favorites", "spent", "budget")}}


def mixed(task):
    """Run one market where chosen consumers follow another rule. The seed picks who they are."""
    config, default, other, count = task
    available = rules(config.seed)
    ids = Random(f"members/{config.seed}").sample(range(1, config.consumers + 1), count)
    agents = population(available[default], dict.fromkeys(ids, available[other]))
    return outcome(run(config, agents), ids)


def shared_catch(config):
    """Count survivors if each night's catch were shared out, ignoring money and storage.

    Fish first go where they save the most lives, then to the hungriest.
    """
    levels = [config.food] * config.consumers
    for day in range(1, config.days + 1):
        _, catches = market(config, day, [], dict.fromkeys(FISH_TYPES, config.start), 1)
        fish = sum(catches)
        fed = []
        for level in sorted((level - DAILY_NEED for level in levels), reverse=True):
            needed = max(0, -level)
            if needed <= fish:
                fish -= needed
                fed.append(level + needed)
        while fish and fed and min(fed) < DAILY_NEED:
            fed[fed.index(min(fed))] += 1
            fish -= 1
        levels = fed
    return len(levels)


def decisions(days):
    """Count replies for one answer per price, and for one plan per consumer per day."""
    return (sum(len(bids) for day in days for lot in day["lots"] for bids in lot["rounds"]),
            sum(person["death"] is None for day in days if day["lots"] for person in day["morning"]))


def compare_plan(task):
    """Check that daily plans give the same run as the rule they came from."""
    config, name = task
    rule = rules(config.seed)[name]
    direct, planned = run(config, population(rule)), run(config, daily(rule_planner(rule)))
    sales = [[(lot["product"], lot["winner"], lot["price"]) for day in days for lot in day["lots"]]
             for days in (direct, planned)]
    same = sales[0] == sales[1] and direct[-1]["people"] == planned[-1]["people"]
    return same, *decisions(direct)


def same_as_langgraph(number):
    """Run one varied configuration on both engines and compare every recorded detail."""
    config = varied(number)
    name = list(RULES)[number % len(RULES)]
    agents = population(rules(config.seed)[name])
    return run(config, agents) == list(simulate(config, agents=agents))


def varied(number):
    """Return a varied configuration for equivalence checks."""
    rng = Random(f"varied/{number}")
    low = rng.randint(0, 6)
    return Settings(fishers=rng.randint(1, 4), consumers=rng.randint(1, 14), days=rng.randint(3, 10),
                    cash=rng.randint(0, 120), income=rng.randint(5, 80), catch_min=low,
                    catch_max=low + rng.randint(0, 4), shelf_life=rng.randint(1, 4),
                    seed=rng.randint(0, 999999),
                    dynamic=rng.random() < 0.7, bonus=rng.random() < 0.5)


def interval(values):
    """Mean and the half-width of its normal 95% interval."""
    return fmean(values), 1.96 * stdev(values) / sqrt(len(values)) if len(values) > 1 else 0.0


def wilson(successes, count):
    """95% interval for a proportion. It stays within 0 and 1 near the edges."""
    z, share = 1.96, successes / count
    centre = (share + z * z / (2 * count)) / (1 + z * z / count)
    half = z * sqrt(share * (1 - share) / count + z * z / (4 * count * count)) / (1 + z * z / count)
    return max(0.0, centre - half), min(1.0, centre + half)


def table(headers, rows):
    lines = [headers, ["---"] * len(headers), *rows]
    return "\n".join("| " + " | ".join(map(str, line)) + " |" for line in lines) + "\n"


def mean_text(values, digits=1):
    mean, half = interval(values)
    return f"{mean:.{digits}f} ± {half:.{digits}f}"


def share_text(successes, count):
    low, high = wilson(successes, count)
    return f"{successes / count:.0%} ({low:.0%} to {high:.0%})"


def report(count, workers):
    """Return every table as Markdown. The same count always gives the same text."""
    sample = seeds(count)
    with ProcessPoolExecutor(workers) as pool:
        each = partial(pool.map, chunksize=10)

        def spread(config, default, other, members):
            return list(each(mixed, [(replace(config, seed=s), default, other, members) for s in sample]))

        parts = ["# Experiment tables\n", f"Generated by `python experiment.py --seeds {count}`. "
                 f"{count} seeds per row, 12 consumers, 3 fishermen and 10 days. No model calls. "
                 "Ranges are 95% intervals.\n"]
        everyone = {}
        for title, config in (("Default supply (6 to 9 fish per fisherman)", DEFAULT),
                              ("Scarcity (6 to 8 fish per fisherman)", SCARCITY)):
            rows = []
            for name, label in RULES.items():
                runs = everyone[config, name] = spread(config, name, name, 0)
                gaps = [a["alive"] - b["alive"] for a, b in zip(runs, everyone[config, "adaptive"])]
                rows.append([label, mean_text([r["alive"] for r in runs]),
                             "" if name == "adaptive" else mean_text(gaps),
                             mean_text([r["revenue"] for r in runs], 0), mean_text([r["price"] for r in runs]),
                             mean_text([r["meals"] for r in runs]), mean_text([r["favorites"] for r in runs]),
                             mean_text([r["coins"] for r in runs], 0),
                             mean_text([r["inequality"] for r in runs], 2)])
            parts += [f"## Everyone follows one rule: {title}\n",
                      table(["Rule", "Survivors of 12", "Same-seed difference from adaptive",
                             "Seller revenue", "Mean price", "Meals", "Preferred fish bought",
                             "Coins left per survivor", "Meal inequality"], rows)]
        parts.append("Seller revenue is every coin the consumers spent. Meal inequality is a Gini index over all 12 "
                     "consumers, including those who died: 0 means equal meals and higher means less equal.\n")
        best = list(each(shared_catch, [replace(SCARCITY, seed=s) for s in sample]))
        parts.append(f"Sharing out each night's catch would keep {mean_text(best)} alive under Scarcity. "
                     "This reference ignores money and storage, and is not a proven maximum.\n")

        for group in ("adaptive", "frugal"):
            rows = []
            for name, label in RULES.items():
                runs = spread(SCARCITY, group, name, 1)
                own = [mean_text([r["own"][key] for r in runs], digits)
                       for key, digits in (("meals", 1), ("favorites", 1), ("spent", 0), ("budget", 0))]
                rows.append([label, share_text(sum(r["members"] for r in runs), count), *own])
            parts += [f"## One consumer among 11 {group} ones, Scarcity\n",
                      table(["Its rule", "Its survival", "Its meals", "Its preferred fish", "Coins it spent",
                             "Coins it kept"], rows)]

        rows = []
        for members in range(DEFAULT.consumers + 1):
            runs = spread(SCARCITY, "frugal", "adaptive", members)
            adaptive = sum(r["members"] for r in runs)
            others = sum(r["alive"] for r in runs) - adaptive
            rows.append([members, mean_text([r["alive"] for r in runs]), mean_text([r["price"] for r in runs]),
                         f"{adaptive / (members * count):.0%}" if members else "",
                         f"{others / ((12 - members) * count):.0%}" if members < 12 else ""])
        parts += ["## More adaptive consumers among frugal ones, Scarcity\n",
                  table(["Adaptive", "Survivors of 12", "Mean price", "Adaptive alive", "Frugal alive"], rows)]

        rows = []
        for low, high in SUPPLIES:
            config = replace(DEFAULT, catch_min=low, catch_max=high)
            adaptive, frugal = (spread(config, name, name, 0) for name in ("adaptive", "frugal"))
            bold, patient = (spread(config, *pair, 1) for pair in (("frugal", "adaptive"), ("adaptive", "frugal")))
            rows.append([f"{low} to {high}", mean_text([r["alive"] for r in adaptive]),
                         mean_text([r["alive"] for r in frugal]),
                         share_text(sum(r["members"] for r in bold), count),
                         f"{sum(r['alive'] for r in frugal) / (12 * count):.0%}",
                         share_text(sum(r["members"] for r in patient), count),
                         f"{sum(r['alive'] for r in adaptive) / (12 * count):.0%}"])
        parts += ["## Does the conflict depend on supply?\n",
                  table(["Catch per fisherman", "Survivors, all adaptive", "Survivors, all frugal",
                         "Lone adaptive among frugal", "Frugal among frugal", "Lone frugal among adaptive",
                         "Adaptive among adaptive"], rows)]

        rows = []
        for name in ("adaptive", "frugal"):
            checked = list(each(compare_plan, [(varied(n), name) for n in range(count)]))
            _, prices, plans = compare_plan((DEFAULT, name))
            rows.append([RULES[name], f"{sum(c[0] for c in checked)} of {count}", f"{prices:,}", plans])
        matches = sum(each(same_as_langgraph, range(count)))
    parts += ["## Engine check\n", f"The plain loop used here and the app's LangGraph engine gave identical "
              f"records in {matches} of {count} varied runs.\n"]
    parts += ["## One daily plan instead of one reply per price\n",
              table(["Rule", "Identical runs, varied settings", "Replies in the default run", "Plans instead"], rows)]
    rows = [[RULES[name], *(f"{result['passed']} of {sum(result.values())}"
                            for result in score(ask_rule(rule)).values())] for name, rule in rules(1).items() if name != "random"]
    parts += ["## Decision checks\n", table(["Rule", *(text for text, _ in CHECKS.values())], rows)]
    return "\n".join(parts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, default=300, help="Runs per table row")
    parser.add_argument("--workers", type=int, help="Processes, one per CPU by default")
    parser.add_argument("--output", type=Path, help="Write the tables to this file instead of the terminal")
    args = parser.parse_args()
    if not 1 <= args.seeds <= 9999:
        parser.error("--seeds must be from 1 to 9999")
    text = report(args.seeds, args.workers)
    if args.output:
        args.output.write_text(text, encoding="utf-8", newline="\n")
    else:
        print(text)


if __name__ == "__main__":
    main()
