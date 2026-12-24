"""Run six live Gemini inventory readback checks without changing the auction."""

import argparse
import csv
from datetime import datetime, timezone
from random import Random
import json
import os
from pathlib import Path
from tempfile import mkdtemp
from time import perf_counter, sleep
from urllib.error import URLError
from urllib.request import Request, urlopen

from auction_scenario import PERSONALITIES
from gemini_reasoning import AUCTION_INSTRUCTIONS, AUCTION_SCHEMA, DECISION_SCHEMA, ENDPOINT, GEMINI_MODEL, INSTRUCTIONS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--length-suite', action='store_true')
    parser.add_argument('--style-suite', action='store_true')
    parser.add_argument('--dialogue-suite', action='store_true')
    parser.add_argument('--latency-benchmark', action='store_true')
    parser.add_argument('--retry-benchmark', action='store_true')
    args = parser.parse_args()
    retry_benchmark = args.retry_benchmark
    benchmark = args.latency_benchmark or retry_benchmark
    length_suite = args.length_suite
    style_suite = args.style_suite
    dialogue_suite = args.dialogue_suite
    if sum((length_suite, style_suite, dialogue_suite, args.latency_benchmark, retry_benchmark)) > 1:
        parser.error("Choose one suite.")
    dialogue_suite = dialogue_suite or benchmark
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise SystemExit("Set GEMINI_API_KEY in this terminal first.")
    schema = {
        **DECISION_SCHEMA,
        "properties": {
            **DECISION_SCHEMA["properties"],
            "inventory_sentence": {"type": "string"},
        },
        "required": [*DECISION_SCHEMA["required"], "inventory_sentence"],
    }
    original_wording = "Return BUY or WAIT and one short reason grounded in the offer, inventory, or budget trade-off."
    conversational_wording = (
        "Return BUY or WAIT and give one short, conversational sentence in the first person. "
        "Use the actual price, budget, or inventory to explain your choice. "
        "Any claim about what you own or still need must agree with the supplied inventory. "
        "A brief reaction like 'oh' or 'wow' is fine when it feels natural."
    )
    if original_wording not in INSTRUCTIONS:
        raise RuntimeError("The baseline wording changed. Update the comparison explicitly.")
    instructions = INSTRUCTIONS.replace(original_wording, conversational_wording) + (
        "\nIn one natural sentence, how many hake, sole, and tuna do you own before buying?"
    )
    offer = {
        "operator_id": 1, "product_id": 1, "product_type": "H", "price": 35,
        "round": 2, "starting_price": 40, "prices_if_unsold": [30, 25, 20],
    }
    inventories = ({"H": 0, "S": 0, "T": 1}, {"H": 1, "S": 1, "T": 1}, {"H": 2, "S": 0, "T": 3})
    prompts = {"long": instructions}
    cases = [(i, offer, stock, 60, "T") for i, stock in enumerate(inventories, 1)]
    if length_suite:
        prompts["short"] = (
            "You're a Dutch fish auction merchant. BUY bids for one fish at the current price; "
            "WAIT skips this round. If unsold, prices_if_unsold lists later prices in order through "
            "the floor. An empty list means the last chance; without a winning bid the fish is "
            "discarded. A rival may win first. Use the starting price as a reference. "
            "Aim for one hake, sole, and tuna and as many favorites as budget allows. "
            "WAIT if unaffordable. Treat personality as a tendency: cautious saves for missing "
            "types but may buy to avoid losing one; greedy secures useful fish early while "
            "considering later goals; preference-driven favors favorites while weighing gaps. "
            + conversational_wording
            + " In one natural sentence, how many hake, sole, and tuna do you own before buying?"
        )
        floor = {**offer, "price": 20, "round": 5, "prices_if_unsold": []}
        cases = [
            ("missing_at_35", offer, inventories[0], 60, "T"),
            ("missing_at_floor", floor, inventories[0], 60, "T"),
            ("favorite_extra_at_floor", floor, inventories[1], 100, "H"),
            ("nonfavorite_extra_at_floor", floor, inventories[1], 100, "T"),
        ]
    if style_suite:
        styles = {
            "tell_the_seller": "Say what you'd tell the seller in one short sentence.",
            "current": "Give one short, conversational sentence in the first person. A brief reaction like 'oh' or 'wow' is fine when it feels natural.",
            "thinking_aloud": "In one short sentence, say what's going through your mind as you decide.",
            "quick_reaction": "Give a quick, natural reaction to the offer, then say what tipped your decision in the same sentence.",
            "direct": "Give your main reason in one short sentence, the way you'd answer if someone asked 'why?'",
            "tradeoff": "In one conversational sentence, say what makes this offer tempting or what makes you hesitate.",
            "colleague": "Explain your choice to another fish merchant in one short, casual sentence.",
            "price_judgment": "In one short sentence, say whether this price feels worth it for you right now and why.",
        }
        grounding = (
            " Use the actual price, budget, or inventory to explain your choice. "
            "Any claim about what you own or still need must agree with the supplied inventory."
        )
        prompts = {
            name: INSTRUCTIONS.replace(original_wording, "Return BUY or WAIT. " + style + grounding)
            + "\\nIn one natural sentence, how many hake, sole, and tuna do you own before buying?"
            for name, style in styles.items()
        }
        cases = [
            ("missing_at_35", offer, inventories[0], 60, "T"),
            ("extra_nonfavorite_at_35", offer, inventories[1], 60, "T"),
        ]
    if dialogue_suite:
        schema = AUCTION_SCHEMA
        prompts = {"dialogue": AUCTION_INSTRUCTIONS}
        floor = {**offer, "price": 20, "round": 5, "prices_if_unsold": []}
        cases = [
            ("missing_at_35", offer, inventories[0], 60, "T"),
            ("missing_at_floor", floor, inventories[0], 60, "T"),
            ("favorite_extra_at_floor", floor, inventories[1], 100, "H"),
            ("nonfavorite_extra_at_floor", floor, inventories[1], 100, "T"),
        ]
    pairs = [
        (case, current_offer, stock, budget, preference, personality, trial)
        for case, current_offer, stock, budget, preference in cases
        for personality in (PERSONALITIES if length_suite or dialogue_suite else ("cautious",))
        for trial in range(1, 2 if style_suite or dialogue_suite else 4 if length_suite else 3)
    ]
    if benchmark:
        cases.append(("unaffordable_at_35", offer, inventories[0], 30, "T"))
        rng = Random(42)
        pairs = []
        for trial in range(1, 5 if retry_benchmark else 8):
            block = [
                (*case, personality, trial)
                for case_index, case in enumerate(cases)
                for index, personality in enumerate(PERSONALITIES)
                if ((trial < 4 or index == case_index % len(PERSONALITIES)) if retry_benchmark
                    else (trial < 7 or index != case_index % len(PERSONALITIES)))
            ]
            rng.shuffle(block)
            pairs.extend(block)
    root = Path("runs")
    root.mkdir(exist_ok=True)
    artifact = Path(mkdtemp(prefix="gemini-retry-benchmark-" if retry_benchmark else "gemini-latency-benchmark-" if benchmark else "gemini-dialogue-" if dialogue_suite else "gemini-reason-style-" if style_suite else "gemini-prompt-length-" if length_suite else "gemini-inventory-missing-types-", dir=root)) / "comparison.json"
    results = []
    next_start = 0.0
    try:
        for pair_index, (index, current_offer, inventory, budget, preference, personality, trial) in enumerate(pairs):
            merchant = {
                "merchant_id": 1, "budget": budget, "preference": preference,
                "personality": personality, "inventory": inventory,
                "missing_types": [kind for kind, count in inventory.items() if count == 0],
            }
            order = tuple(prompts)
            for variant in (order if pair_index % 2 == 0 else order[::-1]):
                body = {
                    "systemInstruction": {"parts": [{"text": prompts[variant]}]},
                    "contents": [{"role": "user", "parts": [{"text": json.dumps({
                        "offer": current_offer, "merchant_state": merchant,
                    })}]}],
                    "generationConfig": {
                        "responseMimeType": "application/json", "responseJsonSchema": schema,
                        "maxOutputTokens": 256, "thinkingConfig": {"thinkingLevel": "MINIMAL"},
                    },
                }
                request = Request(ENDPOINT, json.dumps(body).encode(), {"Content-Type": "application/json"})
                request.add_unredirected_header("x-goog-api-key", key)
                decision_started = None
                for attempt in range(1, 3 if retry_benchmark else 2):
                    row = {"case": index, "trial": trial, "expected": inventory, "missing_types": merchant["missing_types"]}
                    row.update(variant=variant, personality=personality, offer=current_offer,
                               budget=budget, preference=preference)
                    if length_suite or style_suite or dialogue_suite:
                        delay = next_start - perf_counter()
                        if delay > 0:
                            sleep(delay)
                    elif results:
                        sleep(5)
                    if retry_benchmark:
                        row.update(decision_id=pair_index + 1, attempt=attempt)
                    row["started_utc"] = datetime.now(timezone.utc).isoformat()
                    started = perf_counter()
                    if decision_started is None:
                        decision_started = started
                    next_start = started + 4.1
                    retryable = False
                    try:
                        with urlopen(request, timeout=4.5 if retry_benchmark else None if benchmark else 10) as response:
                            payload = json.load(response)
                        candidate = payload["candidates"][0]
                        if benchmark:
                            row["usage"] = payload.get("usageMetadata", {})
                        if candidate["finishReason"] != "STOP":
                            raise ValueError("Incomplete reply")
                        answer = json.loads("".join(
                            part["text"] for part in candidate["content"]["parts"] if not part.get("thought")
                        ))
                        sentence = answer["dialogue" if dialogue_suite else "inventory_sentence"]
                        if (
                            answer["action"] not in ("BUY", "WAIT")
                            or not isinstance(answer["reason"], str)
                            or not answer["reason"].strip()
                            or not isinstance(sentence, str) or not sentence.strip()
                        ):
                            raise ValueError("Invalid reply")
                        row.update(answer=answer, status="review")
                    except (URLError, OSError, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
                        retryable = (
                            getattr(exc, "code", None) in (429, 503)
                            or isinstance(exc, TimeoutError)
                            or isinstance(getattr(exc, "reason", None), TimeoutError)
                        )
                        row.update(status="error", error=f"HTTP {exc.code}" if hasattr(exc, "code") else type(exc).__name__)
                        if retry_benchmark and hasattr(exc, "code"):
                            row["http_status"] = exc.code
                            row["retry_after"] = exc.headers.get("Retry-After") if exc.headers else None

                    row["latency_ms"] = round((perf_counter() - started) * 1000)
                    will_retry = retry_benchmark and attempt == 1 and retryable
                    if retry_benchmark:
                        row.update(final_attempt=not will_retry, will_retry=will_retry)
                        if not will_retry:
                            row["decision_elapsed_ms"] = round((perf_counter() - decision_started) * 1000)
                            row["recovered_on_retry"] = attempt == 2 and row["status"] == "review"
                    results.append(row)
                    if benchmark:
                        with artifact.with_name("requests.jsonl").open("a", encoding="utf-8") as file:
                            file.write(json.dumps(row) + "\n")
                    print(json.dumps(row), flush=True)
                    if not will_retry:
                        break
                    next_start = max(next_start, perf_counter() + 1.0)
    finally:
        artifact.write_text(json.dumps({
            "model": GEMINI_MODEL, "offer": offer, "instructions": instructions,
            "request_timeout_seconds": 4.5 if retry_benchmark else None if benchmark else 10,
            "max_attempts": 2 if retry_benchmark else 1,
            "prompts": prompts, "prompt_chars": {name: len(prompt) for name, prompt in prompts.items()}, "results": results,
        }, indent=2), encoding="utf-8")
        if benchmark:
            columns = [
                "case", "personality", "trial", "started_utc", "status", "error",
                "latency_ms", "action", "reason", "dialogue", "input_tokens", "output_tokens",
            ]
            if retry_benchmark:
                columns = [
                    "decision_id", "attempt", "final_attempt", "will_retry", "decision_elapsed_ms",
                    "recovered_on_retry", "http_status", "retry_after", *columns,
                ]
            with artifact.with_name("requests.csv").open("w", newline="", encoding="utf-8-sig") as file:
                writer = csv.DictWriter(file, fieldnames=columns, extrasaction="ignore")
                writer.writeheader()
                for row in results:
                    usage = row.get("usage", {})
                    writer.writerow({
                        **row, **row.get("answer", {}),
                        "input_tokens": usage.get("promptTokenCount"),
                        "output_tokens": usage.get("candidatesTokenCount"),
                    })
        print(f"Results saved to {artifact.resolve()}")
    return 0 if all(row["status"] == "review" for row in results if row.get("final_attempt", True)) else 1


if __name__ == "__main__":
    raise SystemExit(main())
