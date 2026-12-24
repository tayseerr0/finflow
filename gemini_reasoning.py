"""Optional Gemini transport for testing the merchant reasoning contract."""

import json
import logging
from collections.abc import Mapping
from collections.abc import Callable
from time import perf_counter, sleep
from typing import Literal
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from shared_reasoning import Decision, FISH_TYPES

GEMINI_MODEL = "gemini-3.5-flash-lite"
ENDPOINT = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
DECISION_SCHEMA = {
    "type": "object",
    "properties": {
        "action": {"type": "string", "enum": ["BUY", "WAIT"]},
        "reason": {"type": "string"},
    },
    "required": ["action", "reason"],
    "additionalProperties": False,
}
INSTRUCTIONS = """You are a merchant in a simulated Dutch fish auction. Decide whether to bid on the single fish in the current offer.

BUY means you bid at the current price. WAIT means you skip this round. The offer gives you the starting price and the current price. Use the starting price as a reference when weighing the offer. The prices_if_unsold list contains the lower prices in order if the fish remains unsold. The first entry is the next price and the last is the floor. An empty list means the current round is the last chance. Another merchant may win before you get another chance. If nobody wins at the floor, the fish is discarded.

Try to obtain at least one hake (H), one sole (S), and one tuna (T), and as many of your preferred fish as your budget allows. If the current price exceeds your budget, choose WAIT.

Use the style named in your merchant state as a tendency. Weigh it against the current opportunity and your remaining budget:
- cautious: Prefer to preserve enough budget for types you still lack. You may buy now if the fish fills a gap and waiting risks losing it.
- greedy: Prefer to secure useful fish early, even at a higher price. Consider whether the purchase leaves enough budget for the rest of your goals.
- preference-driven: Put extra weight on your favorite fish. Balance buying or saving for it with opportunities to fill missing types.

Return BUY or WAIT and one short reason grounded in the offer, inventory, or budget trade-off."""
AUCTION_SCHEMA = {
    **DECISION_SCHEMA,
    "properties": {**DECISION_SCHEMA["properties"], "dialogue": {"type": "string"}},
    "required": [*DECISION_SCHEMA["required"], "dialogue"],
}
AUCTION_INSTRUCTIONS = INSTRUCTIONS.rsplit("\n\n", 1)[0] + """

Return three fields:
- action: BUY or WAIT.
- reason: One short sentence explaining the main trade-off. Use the actual offer, budget, or inventory. Keep claims about what you own or lack consistent with the supplied inventory. A later price is available only if the fish remains unsold.
- dialogue: One short line you'd actually say to the seller or yourself. React naturally and human. The line must express the same choice as action."""
DEFAULT_REQUEST_TIMEOUT = 4.5
logger = logging.getLogger(__name__)


def _wait(
    status: Literal["provider_timeout", "provider_rate_limit", "provider_error", "invalid_response"],
    reason: str,
) -> Decision:
    logger.warning("Model reply unusable (%s): %s", status, reason)
    return {"action": "WAIT", "reason": reason, "status": status}


def decide_with_gemini(
    offer: Mapping[str, object],
    merchant_state: Mapping[str, object],
    *,
    api_key: str,
    timeout: float = DEFAULT_REQUEST_TIMEOUT,
    pace: Callable[[], None] | None = None,
    instructions: str = AUCTION_INSTRUCTIONS,
) -> Decision:
    """Ask Gemini for a decision, retrying one transient failure."""
    inventory = merchant_state.get("inventory", {})
    snapshot = {
        **merchant_state,
        "missing_types": [kind for kind in FISH_TYPES if not inventory.get(kind, 0)],
    }
    return request_gemini(
        {"offer": dict(offer), "merchant_state": snapshot}, _parse_decision,
        instructions=instructions, schema=AUCTION_SCHEMA, api_key=api_key, timeout=timeout, pace=pace,
    )


def request_gemini(
    content: Mapping[str, object],
    parse: Callable[[object], dict | None],
    *,
    instructions: str,
    schema: Mapping[str, object],
    api_key: str,
    timeout: float = DEFAULT_REQUEST_TIMEOUT,
    max_output_tokens: int = 256,
    pace: Callable[[], None] | None = None,
    on_reply: Callable[[object], None] | None = None,
) -> dict:
    """Send one structured request, retry one transient failure and validate the JSON answer.

    parse returns the accepted fields, or None when the answer breaks the contract.
    on_reply receives each decoded provider response, for example to store it.
    """
    prompt = json.dumps(content)
    request = Request(
        ENDPOINT,
        data=json.dumps({
            "systemInstruction": {"parts": [{"text": instructions}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseJsonSchema": schema,
                "maxOutputTokens": max_output_tokens,
                "thinkingConfig": {"thinkingLevel": "MINIMAL"},
            },
        }).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    request.add_unredirected_header("x-goog-api-key", api_key)
    return send_request(request, "Gemini", _answer_text, parse, timeout=timeout, pace=pace, on_reply=on_reply)


def _answer_text(payload):
    """Return the answer, or None if Gemini stopped early."""
    candidate = payload["candidates"][0]
    if candidate["finishReason"] != "STOP":
        return None
    return "".join(part["text"] for part in candidate["content"]["parts"] if not part.get("thought"))


def send_request(request, provider, read_text, parse, *, timeout, pace=None, on_reply=None) -> dict:
    """Send a prepared request to any provider, with one retry, a trace per attempt and strict parsing."""
    attempts = []
    for attempt in (1, 2):
        if pace is not None:
            pace()
        started = perf_counter()
        trace = {"attempt": attempt}
        failure = None
        retryable = False
        try:
            with urlopen(request, timeout=timeout) as response:
                payload = json.load(response)
        except HTTPError as exc:
            trace.update(
                http_status=exc.code,
                retry_after=exc.headers.get("Retry-After") if exc.headers else None,
            )
            exc.close()
            retryable = exc.code in (429, 503)
            status = "provider_rate_limit" if exc.code == 429 else "provider_error"
            failure = (status, f"{provider} returned HTTP {exc.code}.")
        except (URLError, OSError) as exc:
            retryable = isinstance(exc, TimeoutError) or isinstance(getattr(exc, "reason", None), TimeoutError)
            failure = (
                ("provider_timeout", f"{provider} request timed out.") if retryable
                else ("provider_error", f"{provider} network request failed.")
            )
        except ValueError:
            failure = ("invalid_response", f"{provider} returned an unreadable response.")
        trace["latency_ms"] = round((perf_counter() - started) * 1000)
        trace["status"] = failure[0] if failure else "received"
        attempts.append(trace)
        if not failure:
            break
        if not retryable or attempt == 2:
            return {**_wait(*failure), "attempts": attempts}
        sleep(1)

    if on_reply is not None:
        on_reply(payload)
    decision = _parse_response(payload, provider, read_text, parse)
    attempts[-1]["status"] = decision["status"]
    return {**decision, "attempts": attempts}


def _parse_response(payload, provider, read_text, parse: Callable[[object], dict | None]) -> dict:
    try:
        text = read_text(payload)
        if text is None:
            return _wait("invalid_response", f"{provider} did not finish its answer.")
        answer = json.loads(text)
    except (AttributeError, IndexError, KeyError, TypeError, ValueError):
        return _wait("invalid_response", f"{provider} did not return a readable decision.")

    accepted = parse(answer)
    if accepted is None:
        return _wait("invalid_response", f"{provider} returned a decision outside the expected schema.")
    return {**accepted, "status": "llm"}


def _parse_decision(decision) -> dict | None:
    if (
        not isinstance(decision, dict)
        or set(decision) != {"action", "reason", "dialogue"}
        or decision["action"] not in ("BUY", "WAIT")
        or not isinstance(decision["reason"], str)
        or not decision["reason"].strip()
        or not isinstance(decision["dialogue"], str)
        or not decision["dialogue"].strip()
    ):
        return None
    return {"action": decision["action"], "reason": decision["reason"].strip(), "dialogue": decision["dialogue"].strip()}
