# Offline experiments

These experiments ask whether the market rewards good decisions, before spending any quota on a language model. The answer is yes, but only when food is scarce. All numbers are in the [generated tables](experiment-tables.md).

## Reproduce

```sh
python experiment.py --output docs/experiment-tables.md
```

This takes one to two minutes on four cores and makes no model calls. The same number of seeds always gives the same file. Use `--seeds 30` for a quick look.

## What the results show

- **Default supply is not a test of intelligence.** Everyone survives under every rule, even random bidding.
- **Under Scarcity, individual and group interests conflict.** A grabber buys one fish at any affordable price whenever it has none. One grabber among 11 adaptive consumers survives 98% of the time, against 88% for an adaptive consumer. If all 12 grab, average survivors fall from 10.6 to 7.2. The total number of meals barely changes, only who eats.
- **Sellers and the group want different things.** Under Scarcity, all-grabber markets bring sellers the most revenue (1,996 coins) and keep 7.2 consumers alive. Frugal markets bring the least (1,350) and keep 10.7 alive. Every coin of revenue is a coin a consumer spent, so revenue measures the sellers' result, not the island's.
- **Revenue separates rules when survival cannot.** At default supply everyone survives, but revenue runs from 1,941 (frugal) to 3,247 (grabber).
- **Grabbing makes meals less equal.** Meal inequality rises from 0.21 with adaptive consumers to 0.36 with grabbers, on a scale where 0 means equal meals.
- **There is room to do better.** Feeding the hungriest first would keep about 11.5 alive.
- **The conflict depends on supply.** It is strong at catches of 1 and of 1 to 2 per fisherman, weak at 1 to 3, and gone for the lone grabber above that.

## How it works

- **Same seeds.** Every rule faces the same catches and consumers, so differences are also reported seed by seed. Seeds are spaced so that runs do not share tie-break draws.
- **Engine.** `local_auction.py` runs the auction in a plain loop, because LangGraph is too slow for thousands of runs. The report checks that both engines give identical records. The app still uses LangGraph.
- **Reference rules.** `strategies.py` holds the built-in rules, the grabber and a random bidder. Any consumer can follow a different rule from the rest.
- **Three viewpoints.** Sellers: revenue and price. One consumer: its survival, meals, preferred fish and coins. The group: survivors, total meals and how equally they are shared. Leftover coins have no use after the last day, so they are reported but not treated as success.
- **Intervals.** Means use a normal 95% interval and single-consumer survival uses a Wilson interval.

## Daily plans

A Dutch auction only asks one real question: at what price do you stop waiting? `daily_plans.py` asks it once each morning, as a limit price per species when the consumer has no food, another when it has some, and a maximum stock. Code then answers each offer.

Plans taken from the adaptive and frugal rules reproduce those rules' runs exactly. They need 120 plans in the default run, instead of 4,788 replies for adaptive. This does not show that a language model plans as well as it reacts. That needs a live comparison.

The Gemini version is tested with simulated replies only. Neither the app nor the experiment command calls it. A failed plan is recorded as no decision for that day, never as a choice to wait.

## Decision checks

A valid reply can still be a bad decision. `decision_checks.py` counts choices that are wrong under the rules whatever the consumer's style, such as refusing the last affordable fish when missing dinner means death. The original collection policy fails that check in all nine cases, because it was written for a market without hunger.

## Limits

- The results describe fixed rules, not language models.
- The hungriest-first reference ignores money and storage, so it is not a proven maximum.
- Only the supply and hunger settings in the tables were varied. Prices, incomes and population were not.
