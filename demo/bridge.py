"""Python side of the browser demo. Runs inside Pyodide, without LangGraph."""
import json
import time

from economy import Settings, simulate
from local_auction import run_local_auction


def run(config, send):
    """Send one JSON record per simulated day, then the computation time, as the server does."""
    started = time.perf_counter()
    for day in simulate(Settings.parse(json.loads(config)), auction=run_local_auction):
        send(json.dumps({"day": day}, separators=(",", ":")))
    send(json.dumps({"seconds": round(time.perf_counter() - started, 3)}))
