# FinFlow project guide

FinFlow 2.0 is a local multi-day fish market. LangGraph runs every auction. Follow [README.md](README.md) for setup and [docs/guide.md](docs/guide.md) for the economic rules. Get Tayseer's permission before pushing or merging into `main`.

## Layout

- `economy.py` simulates days, households, hunger, spoilage and prices.
- `langgraph_auction.py` runs the auction graph, with `auction_scenario.py` for state and `auction_resolver.py` for winner selection.
- `shared_reasoning.py` holds the deterministic collection policy. `gemini_reasoning.py` and `live_market.py` handle optional Gemini decisions, pacing and the request budget.
- `tools/` draws the sprites and synthesises the sounds. Change those scripts, not the generated files.
- `Dockerfile` packages the server and `.github/workflows/ci.yml` tests every pull request.
- `api.py` is the FastAPI application. It validates settings, limits concurrent runs and streams each day to the browser interface in `web/`, which has no build step. `serve.py` launches it locally.

## Rules to preserve

- Reasoning only advises. Settlement validates bids, charges the winner and changes inventory.
- Reject stale, duplicate or unaffordable bids, prevent negative balances, and settle each fish at most once.
- Break ties uniformly with the dedicated seeded generator. Seeded local runs must stay reproducible.
- Live Gemini calls stay off by default and within the server's request budget.
- Keep credentials, virtual environments and generated runs out of Git.
