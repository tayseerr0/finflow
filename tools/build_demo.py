"""Build the browser demo, a static site that needs no server.

Copies web/, swaps in the files from demo/, packs the simulation for Pyodide and records the
opening run with LangGraph. Usage: python tools/build_demo.py [output directory, default site]
"""
import json
import shutil
import sys
import time
from dataclasses import asdict
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from economy import LIMITS, Settings, simulate  # noqa: E402

# Everything the simulation imports. None of these may need LangGraph.
ENGINE = ("auction_merchant.py", "auction_resolver.py", "auction_scenario.py", "economy.py",
          "local_auction.py", "play.py", "shared_reasoning.py", "demo/bridge.py")
PRESETS = {preset["name"]: Settings(**preset["settings"])
           for preset in json.loads((ROOT / "web/presets.json").read_text(encoding="utf-8"))}
OPENING = PRESETS["Easy"]
# Runs are saved by ID, so a fixed one keeps repeat visits from filling the visitor's history.
OPENING_ID = 1798146000000


def pack_engine(target):
    with ZipFile(target, "w") as archive:
        for name in ENGINE:
            archive.write(ROOT / name, Path(name).name)


def build(site):
    if site.exists():
        # Only ever replace an earlier build, never some other directory.
        if any(site.iterdir()) and not (site / "engine.zip").exists():
            raise SystemExit(f"{site} is not an earlier demo build")
        shutil.rmtree(site)
    shutil.copytree(ROOT / "web", site)
    for name in ("backend.js", "worker.js"):
        shutil.copy(ROOT / "demo" / name, site / name)
    pack_engine(site / "engine.zip")
    (site / "settings.json").write_text(json.dumps(
        {"defaults": asdict(Settings()), "limits": LIMITS, "live": 0}))
    started = time.perf_counter()
    days = list(simulate(OPENING))
    (site / "opening.json").write_text(json.dumps({
        "id": OPENING_ID, "config": asdict(OPENING), "days": days,
        "seconds": round(time.perf_counter() - started, 3), "engine": "LangGraph",
    }, separators=(",", ":")))


if __name__ == "__main__":
    target = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "site").resolve()
    build(target)
    print(f"Demo built in {target}")
