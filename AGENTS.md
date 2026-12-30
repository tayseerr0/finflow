# FinFlow project guide

FinFlow 2.0 is a local multi-day fish market. LangGraph runs every auction. Follow [README.md](README.md) for setup and [docs/guide.md](docs/guide.md) for the economic rules. Get Tayseer's permission before pushing or merging into `main`.

## Layout

- `economy.py` simulates days, households, hunger, spoilage and prices.
- `langgraph_auction.py` runs the auction graph, with `auction_scenario.py` for state and `auction_resolver.py` for winner selection.
- `shared_reasoning.py` holds the deterministic collection policy. `gemini_reasoning.py` and `live_market.py` handle optional Gemini decisions, pacing and the request budget. `fireworks_reasoning.py` sends the same requests to Fireworks, only for `pilot.py` and `ai_markets.py`.
- `play.py` puts a person in one consumer's place. It replays their answers up to the next question and must never send anything that comes after it. `web/play.js` holds the texts and results of a game.
- `experiment.py` regenerates `docs/experiment-tables.md` offline, using the rules in `strategies.py` and the plain-loop engine in `local_auction.py`. `daily_plans.py` holds the one-plan-per-day interface and `decision_checks.py` scores clearly wrong decisions.
- `auction_merchant.py` holds the merchant reply and schedule checks that both engines share. It must not import LangGraph.
- `demo/` holds the browser demo files and `tools/build_demo.py` builds the site. `web/backend.js` and `demo/backend.js` must keep the same exports.
- `tools/` draws the sprites and synthesises the sounds and music. Change those scripts, not the generated files.
- `Dockerfile` packages the server and `.github/workflows/ci.yml` tests every pull request.
- `api.py` is the FastAPI application. It validates settings, limits concurrent runs and streams each day to the browser interface in `web/`, which has no build step. `serve.py` launches it locally.

## Rules to preserve

- Reasoning only advises. Settlement validates bids, charges the winner and changes inventory.
- Reject stale, duplicate or unaffordable bids, prevent negative balances, and settle each fish at most once.
- Break ties uniformly with the dedicated seeded generator. Seeded local runs must stay reproducible.
- The plain-loop engine must give the same records as LangGraph. The app always uses LangGraph. Only the experiments and the browser demo use the plain loop.
- Live model calls stay off by default. The server keeps to its request budget, and `pilot.py` and `ai_markets.py` to `--max-requests`.
- Keep credentials, virtual environments and generated runs out of Git.
