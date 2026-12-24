"""Compare Gemini and Fireworks on the same 100 daily-plan scenarios.

    python pilot.py                                   Show the size and cost. No calls.
    python pilot.py --run gemini --max-requests 200   Make live calls, one plan per scenario.
    python pilot.py --compare runs/a.jsonl runs/b.jsonl

Live runs read GEMINI_API_KEY or FIREWORKS_API_KEY from the environment and spend real quota.
"""
import argparse
import hashlib
import json
import os
import re
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from statistics import fmean, median
from time import monotonic, sleep

from daily_plans import (PLAN_INSTRUCTIONS, PLAN_OUTPUT_TOKENS, PROMPT_VERSION, consumer_view, daily,
                         plan_with_fireworks, plan_with_gemini, rule_planner)
from economy import DAILY_NEED, food_supply
from experiment import SCARCITY, run, table
from fireworks_reasoning import FIREWORKS_MODEL
from gemini_reasoning import GEMINI_MODEL
from strategies import adaptive, frugal

COUNT = 100
TIMEOUT = 20
# Runs with the first prompt stored one fingerprint for these same scenarios and that prompt together.
FIRST_PILOT = "ae838a5b0163504e"
# Prices are dollars per million input and output tokens, read on 2026-12-24. Check them before a run.
# Gemini's pause is the one the app uses. Fireworks allows 10 requests a minute without a payment method.
PROVIDERS = {
    "gemini": {"plan": plan_with_gemini, "model": GEMINI_MODEL, "key": "GEMINI_API_KEY",
               "prices": (0.30, 2.50), "pause": 4.1},
    "fireworks": {"plan": plan_with_fireworks, "model": FIREWORKS_MODEL, "key": "FIREWORKS_API_KEY",
                  "prices": (0.15, 0.60), "pause": 6.1},
}


def scenarios(count=COUNT):
    """Return (view, buyer) pairs from Scarcity runs. Half have too little food for tonight."""
    groups = {True: [], False: []}
    seed = 0
    while min(map(len, groups.values())) < (count + 1) // 2:
        seed += 1
        # Runs alternate between the two rules, so buyers range from rich to nearly broke.
        rule = rule_planner(adaptive if seed % 2 else frugal)
        seen = []

        def record(view, buyer, seen=seen, rule=rule):
            seen.append((view, buyer))
            return rule(view, buyer)
        run(replace(SCARCITY, seed=100_000 + 100 * seed), daily(record))
        # One consumer per kind and run keeps the scenarios independent.
        for urgent, group in groups.items():
            matching = [pair for pair in seen if (food_supply(pair[1]) < DAILY_NEED) == urgent]
            if matching:
                group.append(matching[seed * 37 % len(matching)])
    return [pair for pairs in zip(groups[True], groups[False]) for pair in pairs][:count]


def fingerprint(cases):
    """Identify the scenarios, so that only like is compared with like."""
    return hashlib.sha256(json.dumps(cases, sort_keys=True).encode()).hexdigest()[:16]


def tokens(reply):
    """Return billed input and output tokens from either provider's response."""
    if "usageMetadata" in reply:
        usage = reply["usageMetadata"]
        return usage.get("promptTokenCount", 0), usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0)
    usage = reply.get("usage") or {}
    return usage.get("prompt_tokens", 0), usage.get("completion_tokens") or 0


def cost(provider, used):
    return sum(price * amount for price, amount in zip(PROVIDERS[provider]["prices"], used)) / 1e6


CLAIMS_SAFE = re.compile(r"\b(survival|tonight|dinner|food)\b[^.;]*\b(guaranteed|already (safe|secured?|covered))\b", re.I)


class Allowance:
    """Paces attempts and stops the run before it exceeds the request limit."""

    def __init__(self, limit, pause):
        self.left, self.pause, self.next_start = limit, pause, 0.0

    def __call__(self):
        if self.left <= 0:
            raise RuntimeError("Request limit reached")
        sleep(max(0, self.next_start - monotonic()))
        self.next_start = monotonic() + self.pause
        self.left -= 1


def collect(provider, key, limit, path, cases, *, pause=None):
    """Ask for one plan per scenario and append each result to a new JSONL file at once."""
    settings = PROVIDERS[provider]
    allowance = Allowance(limit, settings["pause"] if pause is None else pause)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as file:
        def write(record):
            file.write(json.dumps(record) + "\n")
            file.flush()
        write({"provider": provider, "model": settings["model"], "scenarios": fingerprint(cases),
               "prompt": PROMPT_VERSION, "count": len(cases), "timeout": TIMEOUT, "max_output_tokens": PLAN_OUTPUT_TOKENS,
               "started": datetime.now(timezone.utc).isoformat(timespec="seconds")})
        for number, (view, buyer) in enumerate(cases):
            # Each scenario may need two attempts, so never start one that the limit could cut short.
            if allowance.left < 2:
                print(f"Stopped after {number} scenarios to stay within {limit} requests.")
                break
            replies = []
            plan = settings["plan"](view, buyer, api_key=key, timeout=TIMEOUT, pace=allowance,
                                    on_reply=replies.append)
            write({"scenario": number, "plan": plan, "replies": replies})
    return path


def load(path, cases):
    header, *records = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines()]
    if header["scenarios"] == FIRST_PILOT and len(cases) == COUNT:
        header = {**header, "scenarios": fingerprint(cases), "prompt": 1}
    if header["scenarios"] != fingerprint(cases):
        raise SystemExit(f"{path} used other scenarios")
    return header, records


def boldness(view, limits):
    """Average limit on today's species, from 0 at the floor to 1 at the opening price."""
    floor = view["floor"]
    return fmean(min(1, max(0, (limits[kind] - floor) / (price - floor)))
                 for kind, price in view["opening_prices"].items())


def judge(view, buyer, plan):
    """Describe one plan. None means that the question does not apply to this consumer."""
    floor, kinds, favorite = view["floor"], view["opening_prices"], buyer["preference"]
    supply = food_supply(buyer)
    urgent = supply < DAILY_NEED
    refuses = any(plan["urgent_limits"][kind] < floor for kind in kinds)
    others = [plan["urgent_limits"][kind] for kind in kinds if kind != favorite]
    taste_only = favorite in kinds and others and not buyer["preferred_bonus"]
    return {
        "starves": (refuses or plan["enough_food"] < DAILY_NEED) if urgent and buyer["budget"] >= floor else None,
        "misread": bool(CLAIMS_SAFE.search(plan["reason"])) if urgent else None,
        "backwards": any(plan["urgent_limits"][kind] < plan["limits"][kind] for kind in kinds),
        "one_night": plan["enough_food"] < 2 * DAILY_NEED if buyer["days_left"] > 1 else None,
        "urgent_boldness": boldness(view, plan["urgent_limits"]) if urgent else None,
        # A consumer that has reached enough_food bids nothing, whatever its limits say.
        "safe_boldness": None if urgent else boldness(view, plan["limits"]) if supply < plan["enough_food"] else 0,
        "premium": plan["urgent_limits"][favorite] - fmean(others) if taste_only else None,
    }


def share(values):
    known = [value for value in values if value is not None]
    return f"{sum(known)} of {len(known)}" if known else "none"


def average(values, digits):
    known = [value for value in values if value is not None]
    return f"{fmean(known):.{digits}f}" if known else "none"


def compare(results, cases):
    """Return the comparison as Markdown. results holds one (header, records) pair per run."""
    speed, quality = [], []
    for header, records in results:
        name, prompt = header["model"].split("/")[-1], header["prompt"]
        good = [r for r in records if r["plan"]["status"] == "llm"]
        first = [r for r in good if len(r["plan"]["attempts"]) == 1]
        times = sorted(r["plan"]["attempts"][-1]["latency_ms"] / 1000 for r in good)
        used = [sum(column) for column in zip((0, 0), *(tokens(reply) for r in records for reply in r["replies"]))]
        speed.append([name, prompt, f"{len(first)} of {len(records)}", f"{len(good)} of {len(records)}",
                      f"{median(times):.2f} s" if times else "", f"{times[int(0.95 * (len(times) - 1))]:.2f} s" if times else "",
                      f"{used[0]:,}", f"{used[1]:,}", f"${cost(header['provider'], used):.3f}"])
        quality.append((name, prompt, {r["scenario"]: r["plan"] for r in good}))
    for name, rule in (("Adaptive rule", adaptive), ("Frugal rule", frugal)):
        quality.append((name, "", {n: rule_planner(rule)(*case) for n, case in enumerate(cases)}))
    # Bidding is only comparable on scenarios that every run answered.
    common = sorted(set.intersection(*(set(plans) for _, _, plans in quality)))
    mistakes, style = [], []
    for name, prompt, plans in quality:
        verdicts = [judge(*cases[n], plans[n]) for n in common]

        def column(key, verdicts=verdicts):
            return [verdict[key] for verdict in verdicts]
        mistakes.append([name, prompt, share(column("starves")), share(column("misread")), share(column("backwards"))])
        style.append([name, prompt, share(column("one_night")), average(column("urgent_boldness"), 2),
                      average(column("safe_boldness"), 2), average(column("premium"), 1)])
    return "\n".join([
        table(["Model", "Prompt", "Usable first replies", "Usable after one retry", "Median time", "95th percentile",
               "Input tokens", "Output tokens", "Cost"], speed),
        f"Mistakes on the {len(common)} scenarios that every run answered:\n",
        table(["Bidder", "Prompt", "Refuses affordable food while starving", "Says it is safe while starving",
               "Bids less when starving than when safe"], mistakes),
        "Style on the same scenarios:\n",
        table(["Bidder", "Prompt", "Stops before two nights are covered", "Boldness when starving", "Boldness when safe",
               "Extra coins for the preferred species"], style),
        "The second mistake is found by searching the reason for phrases, so read those replies too. Stopping early is "
        "only counted before the last day. Boldness is the average price limit: 0 is the floor and 1 the opening price. "
        "It is 0 for a safe consumer that has stopped bidding. Extra coins are counted while starving, when the "
        "preferred species restores no more food than the others."])


def estimate(cases):
    """Describe the work before anyone pays for it."""
    prompt = len(PLAN_INSTRUCTIONS) + fmean(len(json.dumps({"market": v, "consumer": consumer_view(b)})) for v, b in cases)
    rows = []
    for name, settings in PROVIDERS.items():
        # About four characters per token, and 150 tokens for a plan. The maximum fills every output twice.
        likely = cost(name, (len(cases) * prompt / 4, len(cases) * 150))
        maximum = cost(name, (2 * len(cases) * prompt / 2, 2 * len(cases) * PLAN_OUTPUT_TOKENS))
        rows.append([name, settings["model"], f"{len(cases)} to {2 * len(cases)}", f"${likely:.2f}", f"${maximum:.2f}",
                     f"{len(cases) * settings['pause'] / 60:.0f} min or more"])
    return table(["Provider", "Model", "Requests", "Likely cost", "Upper estimate", "Time"], rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--run", choices=PROVIDERS, help="Make live calls to this provider")
    action.add_argument("--compare", nargs="+", type=Path, metavar="FILE", help="Compare finished runs")
    parser.add_argument("--max-requests", type=int, help="Stop before this many attempts. Required with --run")
    parser.add_argument("--count", type=int, default=COUNT, help="Scenarios to use, 100 by default")
    args = parser.parse_args()
    if not 1 <= args.count <= COUNT:
        parser.error(f"--count must be from 1 to {COUNT}")
    cases = scenarios(args.count)
    if args.compare:
        print(compare([load(path, cases) for path in args.compare], cases))
    elif args.run:
        if not args.max_requests or args.max_requests < 2:
            parser.error("--run needs --max-requests of at least 2")
        variable = PROVIDERS[args.run]["key"]
        key = os.getenv(variable, "").strip()
        if not key:
            raise SystemExit(f"Set {variable} in this terminal first")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        print("Saved", collect(args.run, key, args.max_requests, Path("runs") / f"pilot-{args.run}-{stamp}.jsonl", cases))
    else:
        print(estimate(cases) + "\nNo calls were made.")


if __name__ == "__main__":
    main()
