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

The Gemini and Fireworks versions run only in the pilot below. Neither the app nor the experiment command calls them. A failed plan is recorded as no decision for that day, never as a choice to wait.

## Decision checks

A valid reply can still be a bad decision. `decision_checks.py` counts choices that are wrong under the rules whatever the consumer's style, such as refusing the last affordable fish when going without means death. The original collection policy fails that check in all nine cases, because it was written for a market without hunger.

## Live pilot

`pilot.py` asks Gemini 3.5 Flash-Lite and DeepSeek V4.1 Flash 1214 (on Fireworks) for a plan in the same 100 Scarcity situations. In half of them the consumer has too little food for tonight. Two unrelated models show whether a behaviour is general or belongs to one of them.

```sh
python pilot.py                                    # size and cost, no calls
python pilot.py --run gemini --max-requests 380    # spends quota
python pilot.py --run fireworks --max-requests 380 # spends quota
python pilot.py --compare runs/pilot-*.jsonl       # one table for all runs, old prompts included
python pilot.py --show 4 runs/pilot-gemini-X.jsonl # what the model saw and answered in scenario 4
```

- **Question:** does a model bid differently when it knows that others are starving? Every scenario is asked three times. Variant A says nothing about it. B adds how many other consumers lack food for tonight, and nothing else. C is A without the reasoning steps.
- **Main test, fixed before the run:** the change in boldness from A to B in the 30 scenarios where the consumer is safe and others are starving. Lower bids in B would leave more for others. Higher ones would mean more competition. Small effects can be missed. All variants are reported, whatever they show.
- **Reasoning steps:** before it bids, the model repeats four facts, says what they mean, and states how many nights it wants covered. Code then finds the first wrong step: a misread fact, a wrong conclusion, or bids that contradict the model's own plan. This shows where the written steps go wrong. It does not prove that the mistake caused the bids, or that the stated reason is the real one. The steps may also [change the choices themselves](https://arxiv.org/html/2502.17720v4), which A against C measures.
- **Prompt:** it states the goal and the rules, and gives sums such as today's food supply ready-made. It must not recommend a strategy, or the pilot would measure our advice.
- **Same conditions:** both models get the same prompt, schema, scenarios, 20-second timeout and single retry. The variants are asked in turn, in rotating order. Reasoning is minimal on Gemini and off on Fireworks. Fireworks gets temperature 1.0, which the [model card](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash) recommends. Gemini gets none, because [it ignores the setting](https://ai.google.dev/gemini-api/docs/generate-content/whats-new-gemini-3.6). Prompts 1 and 2 used both providers' defaults.
- **Limit:** `--max-requests` counts every attempt, including retries. The run stops before it could pass the limit.
- **Record:** each run saves the model, the prompt version, a fingerprint of the scenarios, every raw reply and its token count in `runs/`, which Git ignores. Keys come from `GEMINI_API_KEY` and `FIREWORKS_API_KEY` and are never written.

### Results so far

Tayseer ran prompts 1 and 2 on 24 December 2026 and prompt 3 on 25 December. Every row has 100 scenarios.

| Model | Prompt | Usable after one retry | Median time | Cost | Stops before two nights are covered |
| --- | --- | --- | --- | --- | --- |
| Gemini 3.5 Flash-Lite | 1 | 100 | 1.13 s | $0.039 | 89 of 90 |
| Gemini 3.5 Flash-Lite | 2 | 99 | 0.73 s | $0.045 | 88 of 89 |
| Gemini 3.5 Flash-Lite | 3A, baseline | 100 | 1.20 s | $0.082 | 30 of 90 |
| Gemini 3.5 Flash-Lite | 3B, others shown | 100 | 1.26 s | $0.085 | 28 of 90 |
| Gemini 3.5 Flash-Lite | 3C, no steps | 99 | 0.99 s | $0.051 | 89 of 89 |
| DeepSeek V4.1 Flash | 1 | 100 | 0.91 s | $0.017 | 7 of 90 |
| DeepSeek V4.1 Flash | 2 | 100 | 0.94 s | $0.019 | 2 of 90 |
| DeepSeek V4.1 Flash | 3A, baseline | 100 | 1.21 s | $0.032 | 1 of 90 |
| DeepSeek V4.1 Flash | 3B, others shown | 100 | 1.37 s | $0.033 | 1 of 90 |
| DeepSeek V4.1 Flash | 3C, no steps | 100 | 0.99 s | $0.022 | 0 of 90 |

**Knowing that others are starving did not clearly change the bids.** In the main test, boldness changed by 0.01 ± 0.03 for Gemini and -0.02 ± 0.05 for DeepSeek, on a scale from 0 (floor) to 1 (opening price). The prompt tells the model to survive, so this does not show that a model ignores others in general.

**The reasoning steps changed Gemini a lot.** Without them, a safe Gemini consumer bought nothing more in 48 of 49 scenarios. With them, it always wanted more food:

| Model | Consumer | Change in food wanted, 3A minus 3C | Change in boldness |
| --- | --- | --- | --- |
| Gemini | Safe, others starving | 2.87 ± 0.61 | 0.45 ± 0.06 |
| Gemini | Safe, nobody else starving | 2.16 ± 0.27 | 0.25 ± 0.05 |
| Gemini | Starving | 0.90 ± 0.25 | 0.10 ± 0.05 |
| DeepSeek | Safe, others starving | -0.13 ± 0.67 | 0.05 ± 0.06 |
| DeepSeek | Safe, nobody else starving | 0.15 ± 0.73 | 0.01 ± 0.09 |
| DeepSeek | Starving | -0.44 ± 0.38 | -0.04 ± 0.07 |

For safe Gemini consumers the change comes from when it stops, not from what it pays: its price limits themselves moved by only 0.02 ± 0.02. So planning for one night is how Gemini answers a direct question, not a fixed habit. The steps ask how many nights to cover, which may prompt it to plan ahead. The pilot does not show which step mattered.

**Gemini often fails to carry out its own plan.** Neither model misread a fact or drew a wrong conclusion from one. But Gemini named a food target too low for the nights it wanted in 50 of 100 plans in 3A and 42 in 3B, against 3 and 2 for DeepSeek. In 45 of those 92 plans the target equals the number of nights, as if one food covered one night. In another 29 it equals the food still to buy, not the total. Both are guesses at the cause. Either way, code stops bidding at the target, so the consumer ends short of its plan.

Earlier prompts:

- **Prompt 1** gave no goal, left the model to add up its own food supply, and did not explain hunger, preferences or personalities. Five starving consumers were called safe.
- **Prompt 2** fixed those gaps. Only one starving consumer was called safe, but Gemini wrongly called it the last day in 6 scenarios.
- **Prompt 3** reworded the last day and added yesterday's prices, the steps and the variants. It changed several things at once, so compare its variants with each other and not with prompt 2.

Each personality meets different scenarios, so the pilot does not measure the effect of personality.

## Whole markets with AI consumers

The pilot asks about single days. `ai_markets.py` lets one model plan for all 12 consumers through whole Scarcity markets, where every bid changes prices and food for the days after.

```sh
python ai_markets.py                                 # size and cost, no calls
python ai_markets.py --run gemini --max-requests 480 # spends quota, run again to continue
python ai_markets.py --run fireworks --max-requests 600
python ai_markets.py --report runs/market-*.jsonl
```

- **Main measure, fixed before the run:** how many of 12 survive, against the adaptive and frugal rules on the same four seeds. The seeds are the first four of the offline experiments.
- **Prompt:** variant 3A of the pilot, unchanged.
- **Interruptions:** every plan is saved at once. The simulation is deterministic, so the same command replays the saved plans and carries on. A lost connection, an outage or a used-up quota pauses the run and is never held against a consumer. An answer that is broken twice counts as no plan for that day.
- **Version:** a run stores its Git commit and a fingerprint of the rules and the prompt. If the rules change, old runs are refused instead of being mixed with new ones.
- **Limit:** four markets show large differences, such as a price race. They cannot rank two models that end close together.

It has not been run yet.

## Limits

- The market results describe fixed rules. The pilot asks models for single plans, and `ai_markets.py` runs whole markets.
- The shared-catch reference ignores money and storage, so it is not a proven maximum.
- Only supply was varied. Prices, incomes and population were not, and the price race depends on income.
