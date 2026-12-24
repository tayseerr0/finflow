"""Optional Gemini decisions. The default local server has no live allowance."""
import os
from threading import Lock
from time import monotonic, sleep

from gemini_reasoning import AUCTION_INSTRUCTIONS, decide_with_gemini

SURVIVAL = """Your first goal is to stay alive. Each night you eat one fish, oldest first.
A meal resets hunger to zero. Missing a meal raises hunger by one and reaching hunger_limit
kills you permanently. You earn income every morning. Stock expires after shelf_life nights
including today. Prefer your favorite fish when you can, and avoid wasting food or money.
There are days_left days including today. If the price exceeds your budget, WAIT."""

# Keep the auction protocol, merchant tendencies and structured output contract.
INSTRUCTIONS = "\n\n".join(SURVIVAL if p.startswith("Try to obtain") else p
                           for p in AUCTION_INSTRUCTIONS.split("\n\n"))


class LiveMarket:
    def __init__(self, budget):
        if not 0 <= budget <= 180:
            raise ValueError("Choose a server budget from 0 to 180 attempts")
        self.key = os.getenv("GEMINI_API_KEY", "").strip() if budget else ""
        if budget and not self.key:
            raise ValueError("GEMINI_API_KEY is required for live mode")
        self.remaining = budget
        self.lock = Lock()
        self.next_start = 0.0
        self.active = False

    def begin(self, config):
        # At most five prices per fish, and one retry per decision.
        maximum = 10 * config.days * config.fishers * config.catch_max * config.consumers
        with self.lock:
            if not self.key or self.active or maximum > self.remaining:
                raise ValueError("Live market unavailable or over the remaining budget")
            self.active = True

    def finish(self):
        with self.lock:
            self.active = False

    def pace(self):
        with self.lock:
            if not self.active or self.remaining <= 0:
                raise RuntimeError("Live market allowance exhausted")
            sleep(max(0, self.next_start - monotonic()))
            self.next_start = monotonic() + 4.1
            self.remaining -= 1

    def decide(self, offer, buyer):
        rules = INSTRUCTIONS
        if buyer.get("preferred_bonus"):
            rules += (" Eating a preferred fish also covers the following night's dinner. "
                      "If meal_credit is true, tonight is covered without consuming inventory.")
        return decide_with_gemini(offer, buyer, api_key=self.key, pace=self.pace,
                                  instructions=rules)
