"""Run whole Scarcity markets in which one language model plans for all 12 consumers.

    python ai_markets.py                                    Show the size and cost. No calls.
    python ai_markets.py --run gemini --max-requests 480    Make live calls. Continues an unfinished run.
    python ai_markets.py --report runs/market-*.jsonl       Compare finished markets with the fixed rules.

A market needs up to 120 plans, one per living consumer and day. Every plan is saved as soon as it arrives.
The simulation is deterministic, so running the same command again replays the saved plans and carries on
from there. Live runs read GEMINI_API_KEY or FIREWORKS_API_KEY from the environment and spend real quota.
"""
import argparse
import hashlib
import json
import os
import subprocess
from dataclasses import asdict, replace
from datetime import datetime, timezone
from pathlib import Path
from statistics import fmean

from daily_plans import (PLAN_OUTPUT_TOKENS, PLAN_SCHEMA, PROMPT_VERSION, daily, plan_content, plan_instructions,
                         rule_planner)
from experiment import SCARCITY, mean_text, outcome, run, seeds, table
from pilot import PROVIDERS, TIMEOUT, Allowance, cost, reasoning, scenarios, tokens
from strategies import adaptive, frugal

# Chosen before the first run: the first seeds that the offline experiments use.
SEEDS = seeds(4)
PLANS = SCARCITY.consumers * SCARCITY.days
ATTEMPTS = 4  # At most two requests for a plan, each with one retry.


class Stopped(Exception):
    """The run has to pause. Everything so far is saved."""


class Missing(Exception):
    """A saved market has no plan for this consumer and day."""


def setup():
    """Identify the rules and the prompt, so that a run only continues under the same ones.

    Two sample markets stand for the rules, so any change that alters their sales or deaths is noticed.
    """
    samples = []
    for rule in (adaptive, frugal):
        planner = rule_planner(rule)
        days = play(SEEDS[0], lambda day, view, buyer, planner=planner: planner(view, buyer))
        samples.append([[day["deaths"], [[lot["price"], lot["winner"]] for lot in day["lots"]]] for day in days])
    text = json.dumps([asdict(SCARCITY), samples, plan_instructions(), PLAN_SCHEMA], sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def commit():
    """Return the Git commit, to find the code behind an old run, or None outside a repository."""
    try:
        done = subprocess.run(["git", "rev-parse", "HEAD"], cwd=Path(__file__).parent, capture_output=True, text=True)
    except OSError:
        return None
    return done.stdout.strip() or None


def read(path):
    """Return the header, the plans by seed, day and consumer, and every raw reply."""
    # A run that was killed may leave half a line, which does not count.
    lines = Path(path).read_text(encoding="utf-8").split("\n")[:-1]
    header, *records = [json.loads(line) for line in lines]
    if header["setup"] != setup():
        raise SystemExit(f"{path} used other rules or another prompt. Its code is at commit {header['commit']}")
    plans = {(r["seed"], r["day"], r["consumer"]): r["plan"] for r in records}
    return header, plans, [reply for r in records for reply in r["replies"]]


def play(seed, planner):
    """Run one market. planner gets the day besides the view and the consumer."""
    def ask(view, buyer):
        return planner(SCARCITY.days - buyer["days_left"] + 1, view, buyer)
    return run(replace(SCARCITY, seed=seed), daily(ask))


def replay(seed, plans, seen=None):
    """Rebuild a saved market, or return None if it is unfinished. seen collects each situation and plan."""
    def saved(day, view, buyer):
        plan = plans.get((seed, day, buyer["merchant_id"]))
        if plan is None:
            raise Missing
        if seen is not None:
            seen.append((view, buyer, plan))
        return plan
    try:
        return play(seed, saved)
    except Missing:
        return None


def collect(provider, key, limit, path, *, pause=None):
    """Run or continue the markets. Return True once all of them are finished."""
    settings = PROVIDERS[provider]
    allowance = Allowance(limit, settings["pause"] if pause is None else pause)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        header, plans, _ = read(path)
        if header["provider"] != provider or header["model"] != settings["model"]:
            raise SystemExit(f"{path} belongs to another model")
        text = path.read_text(encoding="utf-8")
        path.write_text(text[:text.rfind("\n") + 1], encoding="utf-8")
    else:
        plans = {}
        header = {"provider": provider, "model": settings["model"], "prompt": f"{PROMPT_VERSION}A", "setup": setup(),
                  "commit": commit(), "seeds": SEEDS, "timeout": TIMEOUT, "max_output_tokens": PLAN_OUTPUT_TOKENS,
                  "temperature": settings["temperature"],
                  "started": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        path.write_text(json.dumps(header) + "\n", encoding="utf-8")

    with path.open("a", encoding="utf-8") as file:
        def ask(seed, day, view, buyer):
            where = seed, day, buyer["merchant_id"]
            if where in plans:
                return plans[where]
            if allowance.left < ATTEMPTS:
                raise Stopped(f"Stopped to stay within {limit} requests")
            replies = []
            for _ in range(2):
                plan = settings["plan"](view, buyer, api_key=key, timeout=TIMEOUT, pace=allowance,
                                        on_reply=replies.append)
                if plan["status"] == "llm":
                    break
            # Only the model's own broken answers count against it. Saving a lost connection, an outage or a
            # used-up quota would let a consumer starve for it.
            if plan["status"] not in ("llm", "invalid_response"):
                raise Stopped(f"Stopped because of a provider problem: {plan['reason'].rstrip('.')}")
            plans[where] = plan
            file.write(json.dumps({"seed": seed, "day": day, "consumer": buyer["merchant_id"], "plan": plan,
                                   "replies": replies}) + "\n")
            file.flush()
            return plan
        try:
            for seed in SEEDS:
                days = play(seed, lambda day, view, buyer, seed=seed: ask(seed, day, view, buyer))
                print(f"Market {seed}: {days[-1]['alive']} of {SCARCITY.consumers} alive after day {days[-1]['day']}",
                      flush=True)
        except Stopped as reason:
            print(f"{reason}. {len(plans)} plans are saved. Run the same command again to continue.")
            return False
    return True


def by_day(days):
    """Return the mean sale price of each day, ignoring fish that nobody bought."""
    means = []
    for day in days:
        prices = [lot["price"] for lot in day["lots"] if lot["winner"] is not None]
        means.append(fmean(prices) if prices else None)
    return means


def report(paths):
    """Compare every finished market with the fixed rules on the same seeds."""
    markets, planning, finished = [], [], []
    for path in paths:
        header, plans, replies = read(path)
        name = header["model"].split("/")[-1]
        seen, played = [], {}
        for seed in header["seeds"]:
            days = replay(seed, plans, seen)
            if days is not None:
                played[seed] = days
        usable = [case for case in seen if case[2]["status"] == "llm"]
        broken = sum(reasoning(*case) == "contradiction" for case in usable)
        wrong = sum(reasoning(*case) in ("misread", "conclusion") for case in usable)
        used = [sum(column) for column in zip((0, 0), *map(tokens, replies))]
        planning.append([name, f"{len(played)} of {len(header['seeds'])}", f"{len(usable)} of {len(seen)}",
                         f"{wrong} of {len(usable)}", f"{broken} of {len(usable)}", f"${cost(header['provider'], used):.3f}"])
        finished.append((name, played))
    everyone = sorted(set().union(*(played for _, played in finished)))
    for name, rule in (("Adaptive rule", adaptive), ("Frugal rule", frugal)):
        planner = rule_planner(rule)
        finished.append((name, {seed: play(seed, lambda day, view, buyer, planner=planner: planner(view, buyer))
                                for seed in everyone}))
    prices = []
    for name, played in finished:
        results = [outcome(days) for days in played.values()]
        if not results:
            continue
        alive = [str(outcome(played[seed])["alive"]) if seed in played else "" for seed in everyone]
        markets.append([name, *alive, mean_text([r["alive"] for r in results]), mean_text([r["price"] for r in results]),
                        f"{fmean(r['revenue'] for r in results):,.0f}", f"{fmean(r['coins'] for r in results):.0f}"])
        daily_means = [by_day(days) for days in played.values()]
        row = []
        for number in range(SCARCITY.days):
            known = [means[number] for means in daily_means if number < len(means) and means[number] is not None]
            row.append(f"{fmean(known):.0f}" if known else "")
        prices.append([name, *row])
    if not everyone:
        return "No market is finished yet."
    return "\n".join([
        f"Survivors of {SCARCITY.consumers} when every consumer bids the same way:\n",
        table(["Bidder", *(f"Seed {seed}" for seed in everyone), "Mean survivors", "Mean price", "Revenue", "Coins left"],
              markets),
        "Mean sale price by day. A rising line is a price race:\n",
        table(["Bidder", *(str(number) for number in range(1, SCARCITY.days + 1))], prices),
        "How the models planned:\n",
        table(["Model", "Markets finished", "Usable plans", "Misread or misjudged a fact", "Bids contradict its own plan",
               "Cost"], planning),
        "A consumer without a usable plan does not bid that day. The intervals cover only a few markets, so they are rough."])


def estimate():
    """Describe the work before anyone pays for it."""
    cases = scenarios(20)
    prompt = len(plan_instructions()) + fmean(len(json.dumps(plan_content(view, buyer))) for view, buyer in cases)
    plans = len(SEEDS) * PLANS
    rows = []
    for name, settings in PROVIDERS.items():
        # About four characters per token, and 200 tokens for a plan with its reasoning.
        likely = cost(name, (plans * prompt / 4, plans * 200))
        rows.append([name, settings["model"], f"up to {plans}", f"${likely:.2f}", f"{plans * settings['pause'] / 60:.0f} min"])
    return table(["Provider", "Model", "Plans", "Likely cost", "Time"], rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--run", choices=PROVIDERS, help="Make live calls to this provider")
    action.add_argument("--report", nargs="+", type=Path, metavar="FILE", help="Compare finished markets")
    parser.add_argument("--max-requests", type=int, help="Stop before this many attempts. Required with --run")
    args = parser.parse_args()
    if args.report:
        print(report(args.report))
    elif args.run:
        if not args.max_requests or args.max_requests < ATTEMPTS:
            parser.error(f"--run needs --max-requests of at least {ATTEMPTS}")
        variable = PROVIDERS[args.run]["key"]
        key = os.getenv(variable, "").strip()
        if not key:
            raise SystemExit(f"Set {variable} in this terminal first")
        path = Path("runs") / f"market-{args.run}.jsonl"
        if collect(args.run, key, args.max_requests, path):
            print("All markets are finished. Saved", path)
    else:
        print(estimate() + "\nNo calls were made.")


if __name__ == "__main__":
    main()
