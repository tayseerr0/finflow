# FinFlow

[![CI](https://github.com/tayseerr0/finflow/actions/workflows/ci.yml/badge.svg)](https://github.com/tayseerr0/finflow/actions/workflows/ci.yml)

A multi-agent island economy where LangGraph agents compete in Dutch auctions, manage money and food, and can starve. Every seeded local run can be replayed step by step in the browser.

![A Dutch auction in progress, with each consumer showing a buy or wait decision](previews/auction.png)

[Harbor view](previews/harbor.png) · [Results view](previews/results.png)

**[Try it in your browser](https://tayseerr0.github.io/finflow/)**, with nothing to install. The [browser demo](docs/demo.md) uses the plain-loop engine, which CI checks against LangGraph.

## Highlights

- **Agent orchestration:** a LangGraph graph broadcasts each price, sends every merchant an isolated snapshot, and joins the replies before resolving the round.
- **Settlement the model cannot override:** agents only advise. Code rejects stale, duplicate or unaffordable bids and breaks ties with a dedicated seed.
- **Measured LLM reliability:** across 100 decisions measured on FinFlow 1.0, one retry raised usable responses from 82 to 96. Version 2.0 keeps that adapter but adds a survival prompt that has not been benchmarked. See the [Gemini evaluation](GEMINI_RESULTS.md).
- **Streaming API:** FastAPI sends each simulated day as it is computed, limits concurrent runs and frees the slot when a browser leaves.
- **Controlled cost:** live calls are off by default, paced, capped by a request budget and logged per attempt.
- **Tested offline:** CI runs the suite on Python 3.10 and 3.13 with simulated model replies, then runs a simulation inside the Docker image.

## How a round works

```mermaid
flowchart LR
    A[Announce fish and price] --> B[Send a snapshot to each merchant]
    B --> C1[Merchant 1]
    B --> C2[Merchant 2]
    B --> C3[Merchant n]
    C1 --> D[Validate bids and resolve]
    C2 --> D
    C3 --> D
    D -->|winner| E[Settle payment and stock]
    D -->|no bid| F[Lower price or discard at floor]
    F --> B
    E --> A
```

## Run it

With Docker:

```sh
docker build -t finflow .
docker run --rm -p 127.0.0.1:8787:8787 finflow
```

With Python 3.10 or later:

```sh
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python serve.py
```

Then open http://127.0.0.1:8787. On Windows, double-click **Run FinFlow.cmd** instead.

To take part yourself, choose **Play** and try to survive seven days. For a quick demonstration, choose **Watch a market** and start **Learn**, which explains each step. Then compare **Easy** with **Hard**, which has the same catch but consumers without memory. The [guide](docs/guide.md) covers the controls, the economic rules, the logs and the optional Gemini mode, which consumes provider quota.

A server reached under another host name must list that name in `FINFLOW_ALLOWED_HOSTS`. It listens on `PORT`, 8787 by default.

## Tests

```sh
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
```

## Offline experiments

Single runs can mislead, so one command repeats each comparison over 300 seeds without any model calls:

```sh
.venv/bin/python experiment.py
```

- **Scarcity creates a conflict.** When all 12 consumers bid frugally, 10.3 survive on average. When all 12 raise their bids as they get hungry, 5.0 do.
- **Restraint does not protect the one who shows it.** A frugal consumer among 11 who raise their bids survives 10% of the time, against 45% for one who bids like them.
- **The cause is a price race.** Higher bids lift prices until a day's income no longer buys a day's food. The sellers gain.

Read the [method and limits](docs/experiments.md) or the [full tables](docs/experiment-tables.md). How a language model behaves in this conflict has not been measured.

## Code guide

| File | Role |
|---|---|
| `langgraph_auction.py`, `auction_scenario.py` | Auction graph and its state |
| `auction_resolver.py` | Bid validation and seeded tie-breaking |
| `economy.py` | Multi-day economy, hunger, spoilage and prices |
| `shared_reasoning.py` | Deterministic collection policy |
| `gemini_reasoning.py`, `live_market.py` | Gemini adapter, pacing and request budget |
| `fireworks_reasoning.py`, `pilot.py` | Fireworks adapter, and a two-model pilot that makes no calls unless asked |
| `ai_markets.py` | Whole markets where one model plans for all 12 consumers. Makes no calls unless asked |
| `experiment.py`, `strategies.py` | Offline experiments and the rules they compare |
| `play.py` | A game with a person in one consumer's place, replayed from their answers |
| `local_auction.py` | Plain-loop engine for experiments and the browser demo, checked against LangGraph |
| `daily_plans.py`, `decision_checks.py` | One bidding plan per day, and checks for clearly wrong decisions |
| `api.py`, `serve.py` | FastAPI application and launcher |
| `auction_merchant.py` | Merchant replies and checks shared by both auction engines |
| `web/` | Canvas interface, no build step |
| `demo/`, `tools/build_demo.py` | Browser demo that needs no server |
| `tools/` | Scripts that draw the sprites, synthesise the sounds and music, and build and check the demo |

## Limitations

- A seed reproduces local policies, not live Gemini replies.
- The reliability figures come from 100 decisions in two FinFlow 1.0 runs on one model.
- Runs are stored in the browser only. The server keeps no history.

## Credits

Built by Tayseer Samara. The LangGraph auction and Gemini adapter began in FinFlow 1.0, a university project built with a teammate. The teammate's separate osBrain implementation is not part of this repository. See the [artwork, sound and font credits](web/CREDITS.md).
