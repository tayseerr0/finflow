# FinFlow guide

## Explore

1. Choose **Watch a market**, pick a preset and press **Start**. **Advanced settings** opens every setting of the selected preset under **Market**, **Food** and **Money**. Yellow values differ from the defaults, and **Undo changes** returns to the preset. Changed settings appear as **Your market** in the list. **Shuffle** draws a new random seed for another run of the same market. The main menu also has **Play**, **Sound** and, after a completed run, **Past runs**.
2. Watch morning income, gathering, the market, dinner and night. A green check signals BUY, an hourglass signals WAIT, a star marks the winner and a red face marks a bidder who missed out or a fisherman whose fish was discarded. Hover over a consumer for its decision or click to pin its finances, inventory and memory. Click a grave to identify the consumer and day of death.
3. Use **Previous** and **Next step** (← and →) to inspect one event at a time, such as one price or one round of bids. Consumers stroll around in the morning, until they gather for the auction, and again between dinner and sleep. This is only for show and changes nothing in the run. Press Play to resume continuous playback at 0.5× to 10×. Space toggles playback with focus on the world. The **FinFlow** button pauses and opens a menu to resume, watch from day 1 or return to the main menu. The timeline covers computed days. **Skip to next fish**, **Skip to next day** and **Skip to end** wait for recorded events.
4. Open **Results** for the daily chart, species totals, household finances, sale log, full JSON and sales CSV. **Watch** returns to the selected lot. **Run with same seed** changes strategy while preserving the other input settings. Select the earlier run in the comparison. The last six completed runs are stored in IndexedDB for this browser origin. Export any run you want to keep. Replay uses only saved decisions.

### Playing a villager

**Play** in the main menu puts you in one consumer's place, against 5 others and 2 fishermen with 4 to 6 fish each. The goal is to survive 7 days. The economic rules are the same as in a watched market.

- **Morning:** walk with the arrow keys or WASD, or click or tap where you want to go. The glowing spot marks your place at the auction, and an arrow points to it when it is out of view. Walk into it, or press **Go to the auction**. You can walk behind trees and buildings, which turn see-through while you are there.
- **Auction:** at each price choose **Buy**, **Wait** or **Skip this fish** (B, W and S). The price waits for you, and everyone's choices appear together afterwards. If several of you want the fish, the winner is drawn at random. Prices you can't afford pass without a question. Once you have food for two nights, you wait automatically unless you press **Buy** in time.
- **Done for today:** you stop bidding, then stay and watch or go straight to the evening. It warns you when you don't have enough food for tonight.
- **Evening:** after dinner you can walk around again, then go home or press **Sleep**.
- **The end:** your result appears next to that of a computer consumer who had your place in the same market. **Same fish again** repeats the catches, and **New game** draws new ones.

The coins, reasons and memories of the others stay hidden during a game. A finished game is saved under **Past runs**, where you can replay it.

### Following an auction

The auction manager on the podium calls each fish, price and result. All catches appear together. Each price appears before the group decisions. When several consumers bid at the same price, dice mark them and a light runs over them before it stops on the recorded random winner. A winner is highlighted before the exchange updates balances and stock. A dash means the decision was unavailable. After the market, watch the return home, dinner, hunger and spoilage, then night and deaths.

Double-click a villager to follow them. Use **Return to overview** or Escape to release the camera. Click a consumer and expand **Decision history** to see revealed actions and reasons up to the current step. Rewinding restores the earlier ledger and history. **Sound**, here and in the main menu, controls music, ambience and effects separately. Pause silences all three. The music follows the day: guitar and flute in the morning, marimba for the market and a lullaby from dinner. Playback uses local recordings and saved decisions.

### Presets

| Preset | Settings that matter | Average survivors |
|---|---|---|
| Learn | 1 fisherman and 4 consumers for 3 days | 4.0 of 4 |
| Easy, Lean Season | 7 days, 5 to 8 fish per fisherman, 45 coins a day | 9.0 of 12 |
| Medium, Stormy Seas | 7 days, 0 to 12 fish per fisherman | 6.8 of 12 |
| Hard, Bidding War | Easy without memory | 5.1 of 12 |

**Learn** pauses the first time each kind of event happens and explains it. **Continue** plays on and **No more tips** turns the explanations off.

The averages come from seeds 1 to 200 with adaptive consumers. Each preset opens on a fixed seed whose result is close to its average, and `web/presets.json` holds them all. The minutes shown are for watching at 1×. In Hard most consumers spend their coins in a price race that remembered prices would have stopped. It has the same seed and catch as Easy, so compare the two under **Results**.

To see the preferred bonus, finish a run, view its results and select **Run same seed with preferred bonus**.

With the bonus, a preferred fish restores 2 food instead of 1. Adaptive and frugal buyers count this when deciding whether they have enough. The original collection policy keeps its original bidding rule. Meals count the nights on which a consumer ate, however many fish that took.

During dinner and hunger, the bar above each consumer shows its food level from 0 to 3. Hover over a consumer to see the number. Runs saved before this rule still replay with their old missed-meal display, but running them again uses the current rules.

Scroll or pinch to zoom, drag to pan and double-click empty space to restore the automatic view. Stepping holds the event while idle motion and sound continue. Explicit Pause freezes motion and audio. On a live server the **Gemini demo** preset sets up one fish and one buyer. Starting it requires confirmation and at most ten attempts.

## Economic rules

- Every consumer starts with an empty pantry, the configured balance, a seeded preference and a personality. Living consumers receive income each morning. Each fisherman draws an independent inclusive catch count. Supply and fish types are generated by day and seed, independent of bidding. The market interleaves the fishermen's queues.
- The graph broadcasts each price, sends independent snapshots to merchants and joins their replies. It filters stale or unaffordable bids, deduplicates IDs and breaks ties uniformly with a dedicated seed. A price drops by a rounded-up quarter of its opening spread. A fish with no buyer at the floor is discarded. Only the winner pays. The corresponding fisherman earns the sale price.
- **Adaptive** bidding adjusts willingness to pay for hunger, preference, personality and scarcity. **Frugal** bidding waits closer to the floor. Both buy at any affordable price while food level plus stock cannot cover tonight, and stop once they cover two nights. With **Days remembered** above 0, both also recall the average sale prices, the sales they bid on and lost, and the hungry nights of their last days. Lost sales and hungry nights raise what they will pay, but never above the usual price they remember, unless they need food tonight. Set it to 0 to switch memory off, as in the published experiments. The **Original** collection policy ignores memory and uses the inherited deterministic diversity and preference rule with its fixed 20-coin reserve in the same multi-day world.
- Consumers start with a food level of 3, or lower if you change **Starting food**. At 0, everyone needs two fish on the first evening. Each evening it falls by 2, then they eat fish until it is back to 2. Each fish restores 1. When there is a choice they eat the fish that restores the most, then the oldest. Fish that would spoil tonight can raise the level to 3, and any left over spoil. Fish keep for the selected number of nights, counting the purchase night. A consumer whose level is below 0 after eating dies and leaves the market. The run ends at the day limit or extinction.
- Variable opening prices respond to each species' realized revenue per offered fish, with discards worth zero. At least 75% of the opening price increases tomorrow's opening by two coins. Below 55% decreases it by two. The bounds are floor plus one and original opening plus twelve. Unoffered species retain their price.
- Revenue is gross seller income. Mean sale excludes discards. Runtime measures server computation and streaming, separate from viewing time. Seeded local runs reproduce economic outcomes. The same seed alone cannot reproduce live model replies.

## Logs

The server writes one JSON object per line to standard error. Each run ends with a summary such as

```json
{"time": "2026-12-24 15:00:00,000", "level": "INFO", "logger": "finflow.runs", "message": "run finished", "policy": "adaptive", "seed": 42, "consumers": 12, "days_requested": 10, "days_computed": 10, "outcome": "completed", "seconds": 1.53}
```

The outcome is `completed`, `failed` or `disconnected`, the last when the browser left early. Runs refused because the server was busy or over its live budget are logged as warnings.

## Optional Gemini mode

This mode consumes provider quota. Supply `GEMINI_API_KEY` through the server environment and start a separate local process with an explicit request allowance, for example `python serve.py --port 8788 --gemini-budget 20`. Select **Gemini** as the bidding style under **Advanced settings** at that port. A small compatible configuration is one day, one fisherman, two consumers, minimum and maximum catch both one. The browser asks before a live run. Only one live run can execute per server at a time.

The upper bound is days × fishermen × maximum catch × consumers × five prices × two attempts. The server checks this against its remaining process allowance, capped at 180. Each admitted attempt including a retry consumes one unit. Closing playback can leave the current day computing. Live days may take minutes. The inherited Gemini 3.5 Flash-Lite adapter receives market and household state, uses structured JSON, paces requests and records failed decisions separately. Exported JSON contains the attempt trace. Replays and strategy comparisons initiated from results use stored data or local policies.
