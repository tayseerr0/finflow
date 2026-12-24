# Offline experiments

These experiments ask whether the market rewards good decisions, before spending any quota on a language model. The answer is yes, as long as food is scarce. All numbers are in the [generated tables](experiment-tables.md).

## Reproduce

```sh
python experiment.py --output docs/experiment-tables.md
```

This takes about four minutes on four cores and makes no model calls. The same number of seeds always gives the same file. Use `--seeds 30` for a quick look.

## What the results show

Each evening costs 2 food, and at the default supply the island catches about 22 fish for 12 consumers who need 24. Fish and coins are both short.

- **Under Scarcity, individual and group interests conflict.** Adaptive consumers pay more when they are hungry. Frugal ones wait for low prices. If all 12 are frugal, 10.3 survive on average. If all 12 are adaptive, 5.0 do.
- **Yet switching to adaptive helps the consumer who switches.** Among 11 adaptive consumers, an adaptive one survives 45% of the time and a frugal one 10%. Among 11 frugal ones the two are close, 89% against 86%, which is within the uncertainty. With two or more adaptive consumers, switching clearly pays.
- **The cause is a price race.** Adaptive bidding lifts the mean price from 29 to 36 coins. An income of 55 then no longer buys the two fish a day that a consumer needs. Survivors are left with 6 coins, against 102 in frugal markets.
- **Buying at any price fails for everyone.** A grabber among adaptive consumers almost never survives, and an all-grabber market keeps 0.4 alive. It runs out of coins.
- **Sellers and consumers want different things.** Under Scarcity adaptive markets earn the sellers 6,949 coins and frugal ones 5,842. Every coin of revenue is a coin a consumer spent, so revenue measures the sellers' result, not the island's.
- **Frugal markets come close to the reference.** Sharing out each night's catch, ignoring money, would keep about 10.8 alive.
- **The conflict depends on supply.** It is strong at 5 to 7 and 6 to 8 fish per fisherman, weaker at the default 6 to 9, and gone from 7 to 9 upwards.

## How it works

- **Same seeds.** Every rule faces the same catches and consumers, so differences are also reported seed by seed. Seeds are spaced so that runs do not share tie-break draws.
- **Engine.** `local_auction.py` runs the auction in a plain loop, because LangGraph is too slow for thousands of runs. The report checks that both engines give identical records. The app still uses LangGraph.
- **Reference rules.** `strategies.py` holds the built-in rules, the grabber and a random bidder. Any consumer can follow a different rule from the rest.
- **Three viewpoints.** Sellers: revenue and price. One consumer: its survival, meals, preferred fish and coins. The group: survivors, total meals and how equally they are shared. Leftover coins have no use after the last day, so they are reported but not treated as success.
- **Intervals.** Means use a normal 95% interval and single-consumer survival uses a Wilson interval.

## Daily plans

A Dutch auction only asks one real question: at what price do you stop waiting? `daily_plans.py` asks it once each morning, as a limit price per species while tonight is not covered, another once it is, and the food supply at which to stop. Code then answers each offer.

Plans taken from the adaptive and frugal rules reproduce those rules' runs exactly. They need 120 plans in the default run, instead of 6,180 replies for adaptive. This does not show that a language model plans as well as it reacts. That needs a live comparison.

The Gemini and Fireworks versions are tested with simulated replies only. Neither the app nor the experiment command calls them. A failed plan is recorded as no decision for that day, never as a choice to wait.

## Decision checks

A valid reply can still be a bad decision. `decision_checks.py` counts choices that are wrong under the rules whatever the consumer's style, such as refusing the last affordable fish when going without means death. The original collection policy fails that check in all nine cases, because it was written for a market without hunger.

## Live pilot, not run yet

`pilot.py` asks Gemini 3.5 Flash-Lite and DeepSeek V4.1 Flash 1214 (on Fireworks) for a plan in the same 100 Scarcity situations. In half of them the consumer has too little food for tonight. Two unrelated models show whether a behaviour is general or belongs to one of them.

```sh
python pilot.py                                    # size and cost, no calls
python pilot.py --run gemini --max-requests 200    # spends quota
python pilot.py --run fireworks --max-requests 200 # spends quota
python pilot.py --compare runs/pilot-gemini-*.jsonl runs/pilot-fireworks-*.jsonl
```

- **Same conditions:** both models get the same prompt, schema, scenarios, 20-second timeout and single retry. Reasoning is minimal on Gemini and off on Fireworks. Other settings are the provider's defaults.
- **Limit:** `--max-requests` counts every attempt, including retries. The run stops before it could pass the limit.
- **Record:** each run saves the model, a fingerprint of the prompt and scenarios, every raw reply and its token count in `runs/`, which Git ignores. Keys come from `GEMINI_API_KEY` and `FIREWORKS_API_KEY` and are never written.
- **Reported:** usable replies, time, tokens and cost, then clear mistakes and how boldly each model bids next to the adaptive and frugal rules.
- **Next step:** the Scarcity market is worth running with a model only if at least 96 of its 100 replies are usable after one retry, which Gemini reached in FinFlow 1.0.

## Limits

- The results describe fixed rules, not language models.
- The shared-catch reference ignores money and storage, so it is not a proven maximum.
- Only supply was varied. Prices, incomes and population were not, and the price race depends on income.
