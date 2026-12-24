"""Local FinFlow launcher. Run with the project's Python environment."""
import argparse
import json
import logging
import os
import webbrowser
from dataclasses import asdict
from urllib.request import urlopen

import uvicorn

from api import LOCAL_HOSTS, create_app
from economy import Settings
from live_market import LiveMarket


class JsonLines(logging.Formatter):
    """Write each log record as one JSON object, including any fields passed as data."""

    def format(self, record):
        entry = {"time": self.formatTime(record), "level": record.levelname, "logger": record.name,
                 "message": record.getMessage(), **getattr(record, "data", {})}
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1", help="Address to listen on, 0.0.0.0 in a container")
    parser.add_argument("--port", type=int, default=os.getenv("PORT", "8787"))
    parser.add_argument("--open", action="store_true", help="Open the local simulator in a browser")
    parser.add_argument("--gemini-budget", type=int, default=0,
                        help="Enable live markets and cap HTTP attempts for this server process")
    args = parser.parse_args()
    try:
        live = LiveMarket(args.gemini_budget)
    except ValueError as error:
        parser.error(str(error))
    address = f"http://127.0.0.1:{args.port}"
    if args.open and not args.gemini_budget:
        try:
            with urlopen(address + "/settings", timeout=1) as response:
                running = json.load(response)
            if running.get("defaults") == asdict(Settings()) and running.get("live") == 0:
                webbrowser.open(address)
                raise SystemExit(0)
        except (OSError, ValueError, AttributeError):
            pass
    handler = logging.StreamHandler()
    handler.setFormatter(JsonLines())
    logging.basicConfig(level=logging.INFO, handlers=[handler])
    # Extra host names, separated by commas, that a deployed server should answer to.
    extra_hosts = [host.strip() for host in os.getenv("FINFLOW_ALLOWED_HOSTS", "").split(",") if host.strip()]
    app = create_app(live, allowed_hosts=[*LOCAL_HOSTS, *extra_hosts])
    config = uvicorn.Config(app, host=args.host, port=args.port, log_level="warning", log_config=None)
    # Listen before opening the browser so that its first request waits instead of failing.
    listener = config.bind_socket()
    listener.listen()
    address = f"http://127.0.0.1:{listener.getsockname()[1]}"
    print(f"FinFlow 2.0 running on {address}", flush=True)
    if args.open:
        webbrowser.open(address)
    uvicorn.Server(config).run(sockets=[listener])
