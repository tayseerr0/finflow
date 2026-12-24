"""Run sequential Dutch auctions in LangGraph with mock or Gemini reasoning."""

import argparse
import csv
import json
import os
from collections.abc import Callable, Mapping
from datetime import datetime
from functools import partial
from math import isfinite
from pathlib import Path
from random import Random
from tempfile import mkdtemp
from threading import Lock
from time import perf_counter, sleep
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Overwrite, Send
from langsmith import tracing_context

from auction_resolver import resolver
from auction_scenario import (
    AuctionResult,
    AuctionState,
    MerchantState,
    Offer,
    initialize_auction,
)
from gemini_reasoning import DEFAULT_REQUEST_TIMEOUT, GEMINI_MODEL, decide_with_gemini
from shared_reasoning import Decision, decide

Reasoner = Callable[[Mapping[str, object], Mapping[str, object]], Decision]
SUCCESS_STATUSES = ("mock", "llm")
FAILURE_STATUSES = (
    "invalid_input", "invalid_response", "provider_timeout", "provider_rate_limit", "provider_error",
)
DIFFERENTIATED_PRICES = {"H": (30, 10), "S": (40, 20), "T": (50, 30)}


class MerchantInput(TypedDict):
    offer: Offer
    merchant_data: MerchantState
    starting_price: int
    prices_if_unsold: list[int]


def evaluate(state: AuctionState) -> Literal["announce", "__end__"]:
    return "announce" if state["remaining_fish"] else END


def announce(state: AuctionState) -> dict:
    fish, *remaining = state["remaining_fish"]
    return {
        "remaining_fish": remaining,
        "active_fish": fish,
        "offer": {
            "operator_id": fish["operator_id"],
            "product_id": fish["product_id"],
            "product_type": fish["product_type"],
            "price": fish["prices"][0],
            "round": 1,
        },
    }


def prepare_round(state: AuctionState) -> dict:
    return {"decisions": Overwrite([]), "winner_id": None}


def dispatch_merchants(state: AuctionState) -> list[Send] | Literal["resolve"]:
    offer = state["offer"]
    if not state["merchants"]:
        return "resolve"
    return [
        Send("merchant", {
            "offer": offer.copy(),
            "starting_price": state["active_fish"]["prices"][0],
            "prices_if_unsold": state["active_fish"]["prices"][offer["round"]:],
            "merchant_data": {**merchant, "inventory": merchant["inventory"].copy()},
        })
        for merchant in state["merchants"].values()
    ]


def merchant(state: MerchantInput, reasoner: Reasoner) -> dict:
    offer = state["offer"]
    merchant_data = state["merchant_data"]
    merchant_id = merchant_data["merchant_id"]
    reasoning_offer = {
        **offer,
        "starting_price": state["starting_price"],
        "prices_if_unsold": state["prices_if_unsold"],
    }
    response = reasoner(reasoning_offer, merchant_data)
    if (
        not isinstance(response, dict)
        or response.get("action") not in ("BUY", "WAIT")
        or not isinstance(response.get("reason"), str)
        or not response["reason"].strip()
        or response.get("status") not in SUCCESS_STATUSES + FAILURE_STATUSES
        or (response["status"] in FAILURE_STATUSES and response["action"] != "WAIT")
    ):
        response = {
            "action": "WAIT",
            "reason": "The reasoning function returned an invalid response.",
            "status": "invalid_response",
        }
    return {"decisions": [{
        "merchant_id": merchant_id,
        "offer": offer,
        "action": response["action"] if response["status"] in SUCCESS_STATUSES else "NO_DECISION",
        "reason": response["reason"],
        "status": response["status"],
        "dialogue": response.get("dialogue", ""),
        "attempts": response.get("attempts", []),
    }]}


def after_resolution(state: AuctionState) -> Literal["finish_auction", "lower_price"]:
    if state["winner_id"] is not None or state["offer"]["round"] == len(state["active_fish"]["prices"]):
        return "finish_auction"
    return "lower_price"


def lower_price(state: AuctionState) -> dict:
    offer = state["offer"]
    next_round = offer["round"] + 1
    return {"offer": {
        **offer,
        "round": next_round,
        "price": state["active_fish"]["prices"][next_round - 1],
    }}


def finish_auction(state: AuctionState) -> dict:
    offer = state["offer"]
    winner_id = state["winner_id"]
    result: AuctionResult = {
        "outcome": "DISCARDED",
        "offer": offer,
        "decisions": sorted(state["decisions"], key=lambda decision: decision["merchant_id"]),
        "merchant_id": winner_id,
        "sale_price": 0,
        "purchase_id": None,
    }
    update = {
        "active_fish": None,
        "offer": None,
        "winner_id": None,
        "decisions": Overwrite([]),
        "completed": [*state["completed"], result],
    }
    if winner_id is not None:
        winner = state["merchants"][winner_id]
        inventory = winner["inventory"].copy()
        fish_type = offer["product_type"]
        inventory[fish_type] = inventory.get(fish_type, 0) + 1
        update["merchants"] = {
            **state["merchants"],
            winner_id: {**winner, "budget": winner["budget"] - offer["price"], "inventory": inventory},
        }
        result.update(
            outcome="SOLD",
            sale_price=offer["price"],
            purchase_id=len(state["completed"]) + 1,
        )
    return update


def validate_schedule(initial_state: AuctionState) -> None:
    """Reject repeated products and price ladders that do not fall."""
    seen = set()
    for fish in initial_state["remaining_fish"]:
        product = fish["product_id"]
        prices = fish["prices"]
        if type(product) is not int or product < 1 or product in seen:
            raise ValueError("Each fish needs a unique positive product ID")
        seen.add(product)
        if (not prices or any(type(p) is not int or p <= 0 for p in prices)
                or any(a <= b for a, b in zip(prices, prices[1:]))):
            raise ValueError("Prices must be positive integers in descending order")


def run_auction(
    initial_state: AuctionState, *, tie_seed: int, reasoner: Reasoner | None = None,
) -> AuctionState:
    """Run a fresh auction with an independent, reproducible tie stream."""
    validate_schedule(initial_state)
    rng = Random(tie_seed)
    if reasoner is None:
        reasoner = decide

    def decide_for_merchant(state: MerchantInput) -> dict:
        return merchant(state, reasoner)

    def resolve(state: AuctionState) -> dict:
        decisions = state["decisions"]
        return {
            "winner_id": resolver(state["offer"], state["merchants"], decisions, rng),
            "decision_history": sorted(decisions, key=lambda decision: decision["merchant_id"]),
        }

    workflow = StateGraph(AuctionState)
    workflow.add_node("announce", announce)
    workflow.add_node("prepare_round", prepare_round)
    workflow.add_node("merchant", decide_for_merchant)
    workflow.add_node("resolve", resolve)
    workflow.add_node("lower_price", lower_price)
    workflow.add_node("finish_auction", finish_auction)

    # Evaluator routes from startup and after each completed fish.
    def evaluator(state: AuctionState) -> dict:
        return {}

    workflow.add_node("evaluator", evaluator)
    workflow.add_edge(START, "evaluator")
    workflow.add_conditional_edges("evaluator", evaluate)
    workflow.add_edge("announce", "prepare_round")
    workflow.add_conditional_edges("prepare_round", dispatch_merchants, ["merchant", "resolve"])
    workflow.add_edge("merchant", "resolve")
    workflow.add_conditional_edges("resolve", after_resolution)
    workflow.add_edge("lower_price", "prepare_round")
    workflow.add_edge("finish_auction", "evaluator")

    # At most four graph steps per price, plus announcement/evaluation per fish.
    schedule = initial_state["remaining_fish"]
    steps = 3 + 2 * len(schedule) + 4 * sum(len(fish["prices"]) for fish in schedule)
    with tracing_context(enabled=False):
        return workflow.compile().invoke(initial_state, {"recursion_limit": steps})


def write_csvs(initial: AuctionState, final: AuctionState, output_root: Path) -> Path:
    """Write the auction CSVs and decision trace in a unique run directory."""
    output_root.mkdir(parents=True, exist_ok=True)
    date = datetime.now().strftime("%Y-%m-%d")
    run_dir = Path(mkdtemp(prefix=f"{date}-", dir=output_root))

    with (run_dir / f"setup {date}.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["Merchant", "Preference", "Budget"])
        for merchant_id, merchant_state in sorted(initial["merchants"].items()):
            writer.writerow([merchant_id, merchant_state["preference"], merchant_state["budget"]])

    with (run_dir / f"log {date}.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["Product", "Type", "Sale Price", "Merchant", "Purchase ID"])
        for result in final["completed"]:
            offer = result["offer"]
            writer.writerow([
                offer["product_id"], offer["product_type"], result["sale_price"],
                result["merchant_id"], result["purchase_id"],
            ])

    with (run_dir / f"decisions {date}.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["Operator", "Product", "Type", "Round", "Price", "Merchant", "Action", "Status", "Reason", "Dialogue", "Attempts"])
        for decision in final["decision_history"]:
            offer = decision["offer"]
            writer.writerow([
                offer["operator_id"], offer["product_id"], offer["product_type"],
                offer["round"], offer["price"], decision["merchant_id"],
                decision["action"], decision["status"], decision["reason"],
                decision["dialogue"], json.dumps(decision["attempts"]),
            ])
    return run_dir


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42, help="Scenario seed")
    parser.add_argument("--tie-seed", type=int, help="Tie-break seed (defaults to --seed)")
    parser.add_argument("--operators", type=int, default=2)
    parser.add_argument("--merchants", type=int, default=3)
    parser.add_argument("--fish-per-operator", type=int, default=3)
    parser.add_argument("--budget", type=int, default=100)
    parser.add_argument("--decrement-percent", type=int, default=25)
    parser.add_argument("--pricing", choices=("baseline", "differentiated"), default="baseline")
    parser.add_argument("--output-dir", type=Path, default=Path("runs"))
    parser.add_argument("--reasoning", choices=("mock", "gemini"), default="mock")
    parser.add_argument("--request-timeout", type=float, default=DEFAULT_REQUEST_TIMEOUT)
    parser.add_argument("--request-interval", type=float, default=4.1)
    args = parser.parse_args()
    reasoner = None
    if args.reasoning == "gemini":
        api_key = os.environ.get("GEMINI_API_KEY", "").strip()
        if not api_key:
            parser.error("--reasoning gemini requires GEMINI_API_KEY in the environment")
        if not isfinite(args.request_timeout) or args.request_timeout <= 0:
            parser.error("--request-timeout must be a positive finite number")
        if not isfinite(args.request_interval) or args.request_interval < 0:
            parser.error("--request-interval must be a nonnegative finite number")
        lock = Lock()
        next_start = 0.0

        def pace():
            nonlocal next_start
            with lock:
                delay = next_start - perf_counter()
                if delay > 0:
                    sleep(delay)
                next_start = perf_counter() + args.request_interval

        reasoner = partial(decide_with_gemini, api_key=api_key, timeout=args.request_timeout, pace=pace)
    try:
        initial = initialize_auction(
            seed=args.seed,
            operator_count=args.operators,
            merchant_count=args.merchants,
            fish_per_operator=args.fish_per_operator,
            initial_budget=args.budget,
            price_bounds=DIFFERENTIATED_PRICES if args.pricing == "differentiated" else None,
            decrement_percent=args.decrement_percent,
        )
    except ValueError as exc:
        parser.error(str(exc))
    tie_seed = args.seed if args.tie_seed is None else args.tie_seed
    final = run_auction(initial, tie_seed=tie_seed, reasoner=reasoner)
    run_dir = write_csvs(initial, final, args.output_dir)
    sold = sum(result["outcome"] == "SOLD" for result in final["completed"])
    backend = GEMINI_MODEL if args.reasoning == "gemini" else "mock"
    print(f"Auction complete ({backend}). Sold {sold}, discarded {len(final['completed']) - sold}.")
    if args.reasoning == "gemini":
        decisions = final["decision_history"]
        valid = sum(decision["status"] == "llm" for decision in decisions)
        print(f"Gemini returned {valid} valid decisions out of {len(decisions)} merchant decisions.")
    print(f"Scenario seed {args.seed}, tie seed {tie_seed}. CSVs in {run_dir.resolve()}")


if __name__ == "__main__":
    main()
