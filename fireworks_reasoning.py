"""Optional Fireworks transport. Same contract as the Gemini one, for a second model family."""
import json
from urllib.request import Request

from gemini_reasoning import send_request

FIREWORKS_MODEL = "accounts/fireworks/models/deepseek-v4p1-flash-1214"
# The API page names no default. This is what the model card recommends.
FIREWORKS_TEMPERATURE = 1.0
FIREWORKS_ENDPOINT = "https://api.fireworks.ai/inference/v1/chat/completions"


def request_fireworks(content, parse, *, instructions, schema, api_key, timeout, max_output_tokens=256,
                      pace=None, on_reply=None):
    """Send one structured request, retry one transient failure and validate the JSON answer."""
    request = Request(
        FIREWORKS_ENDPOINT,
        data=json.dumps({
            "model": FIREWORKS_MODEL,
            "messages": [{"role": "system", "content": instructions},
                         {"role": "user", "content": json.dumps(content)}],
            "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "schema": schema}},
            # This model otherwise reasons at length first, which is slow and billed as output.
            "reasoning_effort": "none",
            "temperature": FIREWORKS_TEMPERATURE,
            "max_tokens": max_output_tokens,
        }).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    request.add_unredirected_header("Authorization", f"Bearer {api_key}")
    return send_request(request, "Fireworks", _answer_text, parse, timeout=timeout, pace=pace, on_reply=on_reply)


def _answer_text(payload):
    """Return the answer, or None if the model stopped early."""
    choice = payload["choices"][0]
    return choice["message"]["content"] if choice["finish_reason"] == "stop" else None
