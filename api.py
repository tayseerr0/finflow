"""HTTP API and static interface for FinFlow. See serve.py for the launcher."""
import json
import logging
import time
from collections.abc import Callable, Iterator
from dataclasses import asdict
from pathlib import Path
from threading import BoundedSemaphore
from typing import Annotated, Any
from urllib.parse import urlsplit

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.datastructures import Headers, MutableHeaders
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import PlainTextResponse

from economy import LIMITS, Settings, simulate
from langgraph_auction import run_auction
from live_market import LiveMarket
from play import Finished, play

WEB = Path(__file__).parent.resolve() / "web"
MAX_BODY = 2048
LOCAL_HOSTS = ("127.0.0.1", "localhost")
SECURITY_HEADERS = {
    "Cache-Control": "no-cache",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy":
        "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'",
}
logger = logging.getLogger("finflow.runs")


class RequestGuard:
    """Cap request bodies before they are read and add security headers to every reply."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_secured(message):
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message).update(SECURITY_HEADERS)
            await send(message)

        headers = Headers(scope=scope)
        app = self.app
        # The server enforces Content-Length, so a chunked body is the only way around it.
        if "transfer-encoding" in headers:
            app = PlainTextResponse("Content-Length is required", 411)
        elif int(headers.get("content-length", 0)) > MAX_BODY:
            app = PlainTextResponse("Request body is too large", 413)
        await app(scope, receive, send_secured)


class RunStream(StreamingResponse):
    """Stream a run and always release it, even if the browser leaves before the first day."""

    def __init__(self, records: Iterator[str], release: Callable[[], None]):
        super().__init__(records, media_type="application/x-ndjson")
        self.release = release

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            self.release()


def records(config: Settings, live: LiveMarket | None, summary: dict) -> Iterator[str]:
    """Yield one JSON line per simulated day, then the computation time."""
    started = time.perf_counter()
    try:
        for day in simulate(config, live):
            summary["days_computed"] += 1
            yield json.dumps({"day": day}, separators=(",", ":")) + "\n"
        summary["outcome"] = "completed"
    except Exception:
        summary["outcome"] = "failed"
        raise
    finally:
        summary["seconds"] = round(time.perf_counter() - started, 3)
    yield json.dumps({"seconds": summary["seconds"]}) + "\n"


def create_app(live: LiveMarket | None = None, *, allowed_hosts=LOCAL_HOSTS,
               max_runs: int = 2) -> FastAPI:
    live = live or LiveMarket(0)
    slots = BoundedSemaphore(max_runs)
    # Moves of a game are short, so they wait their turn instead of being refused.
    moves = BoundedSemaphore(max_runs)
    finished = Finished()
    app = FastAPI(title="FinFlow", version="2.0", docs_url=None, redoc_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(allowed_hosts))
    app.add_middleware(RequestGuard)

    @app.get("/healthz")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/settings")
    def settings() -> dict:
        return {"defaults": asdict(Settings()), "limits": LIMITS, "live": live.remaining}

    def same_origin(request, origin):
        # Browsers always send Origin on a POST. Other sites must not start runs here.
        if origin and urlsplit(origin).netloc != request.headers["host"]:
            raise HTTPException(403, "Cross-origin runs are not allowed")

    @app.post("/play")
    def move(body: dict[str, Any], request: Request, origin: Annotated[str | None, Header()] = None) -> dict:
        same_origin(request, origin)
        if not moves.acquire(timeout=20):
            raise HTTPException(503, "Too many games are waiting")
        try:
            return play(Settings.parse(body.get("config")), body.get("answers"), run_auction,
                        body.get("known", 0), finished)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        finally:
            moves.release()

    @app.post("/simulate", response_class=StreamingResponse)
    def run(body: dict[str, Any], request: Request,
            origin: Annotated[str | None, Header()] = None,
            x_finflow_live: Annotated[str | None, Header()] = None):
        same_origin(request, origin)
        try:
            config = Settings.parse(body)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        is_live = config.policy == "gemini"
        if is_live and (not origin or x_finflow_live != "confirmed"):
            raise HTTPException(403, "Live runs need confirmation in the browser")
        if not slots.acquire(blocking=False):
            logger.warning("run refused", extra={"data": {"reason": "busy"}})
            raise HTTPException(503, f"{max_runs} simulations are already running")
        if is_live:
            try:
                live.begin(config)
            except ValueError as error:
                slots.release()
                logger.warning("run refused", extra={"data": {"reason": "live budget"}})
                raise HTTPException(409, str(error)) from error

        # The browser may leave at any point, so that is the outcome until the run ends.
        summary = {"policy": config.policy, "seed": config.seed, "consumers": config.consumers,
                   "days_requested": config.days, "days_computed": 0, "outcome": "disconnected"}

        def release():
            if is_live:
                live.finish()
            logger.info("run finished", extra={"data": summary})
            slots.release()

        return RunStream(records(config, live if is_live else None, summary), release)

    # Mounted last so that it only handles paths the API did not.
    app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
    return app
