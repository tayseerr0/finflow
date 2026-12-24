# Gemini evaluation and live-auction checkpoint

The live auction uses Gemini 3.5 Flash-Lite, the long prompt, a Python-derived list of missing fish types, and separate action, technical reason, and dialogue fields. The client timeout is 4.5 seconds per attempt. It retries an HTTP 429, HTTP 503, or timeout once. The auction trace records exhausted requests as NO_DECISION.

## Key results

| Check | Observed result |
| --- | --- |
| Inventory diagnostic | Conversational wording alone produced 2 inventory contradictions in 6 reasons. The same wording plus missing_types produced 0 in 12 across two runs. This is a small sample. |
| Prompt length comparison | The long and short prompts had median latencies of 0.92 s and 1.47 s. Among 31 pairs with two valid replies, short was 0.45 s slower at the median. These are end-to-end times from one batch. |
| Final-prompt first-attempt benchmark | 77 usable replies and 23 HTTP 503s across 100 requests. Median successful latency was 0.78 s and p95 was 4.34 s. A simulated 4.5 s cutoff would have dropped 2 usable replies. |
| Two 4.5 s retry runs | 82 usable first replies across 100 decisions. One retry recovered 14 of 18 failures, giving 96 usable decisions. Retried decisions averaged 6.05 s including both attempts and the intervening wait. |
| Live auction smoke test | Two fish sold exactly once. Merchant 1 bought sole at 20 and hake at 30. Of 16 merchant decisions, 14 were usable, four recovered on retry, and two were recorded as NO_DECISION. |
| Offline verification | 31 unit tests and the LangGraph smoke test passed in FinFlow 1.0. The current suite is larger and runs in CI. |

The retry runs demonstrate recovery within those runs. They do not establish that the timeout caused the difference in first-attempt success compared with the earlier batch. The live smoke test validates LangGraph integration. These results come from FinFlow 1.0, whose decision adapter this version still uses.

## Reproduce from PowerShell

Use the repository's Python environment. The first two commands install the test tools and run the full offline suite. For live commands, set GEMINI_API_KEY locally.

~~~powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe smoke_gemini_inventory.py
.\.venv\Scripts\python.exe smoke_gemini_inventory.py --length-suite
.\.venv\Scripts\python.exe smoke_gemini_inventory.py --latency-benchmark
.\.venv\Scripts\python.exe smoke_gemini_inventory.py --retry-benchmark
.\.venv\Scripts\python.exe langgraph_auction.py --reasoning gemini --operators 2 --merchants 2 --fish-per-operator 1
~~~

The current inventory diagnostic reproduces the missing_types variant. The wording-only figures are historical observations from the earlier diagnostic. Run the retry command twice to reproduce the sample size. Gemini outcomes and latency can vary.

Each live command writes its own directory under runs/. The benchmarks save the prompt, inputs, and attempt data in JSON and CSV. The auction writes setup, purchase, and decision CSVs. Generated logs stay local.
