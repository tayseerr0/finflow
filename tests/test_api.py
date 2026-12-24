"""HTTP behaviour: streaming, validation, limits and access rules. No network calls."""
import json
import logging
import socket
import threading
import time
from unittest.mock import patch

import pytest
import uvicorn
from fastapi.testclient import TestClient

import api
from economy import LIMITS, Settings, simulate
from live_market import LiveMarket

BASE = "http://127.0.0.1:8787"
SMALL = {"days": 2, "consumers": 2, "fishers": 1, "catch_min": 1, "catch_max": 1}


@pytest.fixture
def client():
    with TestClient(api.create_app(), base_url=BASE) as client:
        yield client


def test_settings_and_health(client):
    body = client.get("/settings").json()
    assert Settings.parse(body["defaults"]) == Settings()
    assert body["limits"] == {key: list(bounds) for key, bounds in LIMITS.items()}
    assert body["live"] == 0
    assert client.get("/healthz").json() == {"status": "ok"}


def test_run_streams_the_same_days_as_the_engine(client):
    response = client.post("/simulate", json=SMALL)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/x-ndjson")
    *days, last = [json.loads(line) for line in response.text.splitlines()]
    assert [record["day"] for record in days] == json.loads(json.dumps(list(simulate(Settings(**SMALL)))))
    assert last["seconds"] >= 0


@pytest.mark.parametrize("bad", [
    {"days": 31}, {"days": True}, {"days": "3"}, {"unknown": 1}, {"floor": 40}, {"policy": "live"}, [], None,
])
def test_invalid_settings_are_rejected(client, bad):
    assert client.post("/simulate", json=bad).status_code == 422


def test_body_limits(client):
    assert client.post("/simulate", content=b" " * 2049).status_code == 413
    assert client.post("/simulate", content=iter([b"{}"])).status_code == 411


def test_other_sites_and_unknown_hosts_are_refused(client):
    assert client.post("/simulate", json=SMALL, headers={"Origin": "https://example.com"}).status_code == 403
    assert client.post("/simulate", json=SMALL, headers={"Origin": BASE}).status_code == 200
    assert client.get("/settings", headers={"Host": "example.com"}).status_code == 400


def test_interface_is_served_with_security_headers(client):
    page = client.get("/")
    assert page.status_code == 200 and "FinFlow" in page.text
    assert "frame-ancestors 'none'" in page.headers["content-security-policy"]
    assert client.get("/missing").headers["x-content-type-options"] == "nosniff"
    assert client.get("/%2e%2e/api.py").status_code == 404


def test_live_runs_need_confirmation_and_budget(client):
    live = {**SMALL, "policy": "gemini"}
    assert client.post("/simulate", json=live, headers={"Origin": BASE}).status_code == 403
    confirmed = {"Origin": BASE, "X-FinFlow-Live": "confirmed"}
    # More refusals than run slots: each one must give its slot back.
    for _ in range(3):
        assert client.post("/simulate", json=live, headers=confirmed).status_code == 409
    assert client.post("/simulate", json=SMALL).status_code == 200


def test_live_run_is_released_when_it_ends():
    with patch.dict("os.environ", {"GEMINI_API_KEY": "offline-only"}):
        live = LiveMarket(20)
    config = {**SMALL, "days": 1, "consumers": 1, "policy": "gemini"}
    reply = {"action": "BUY", "reason": "Dinner", "status": "llm"}
    with TestClient(api.create_app(live), base_url=BASE) as client, \
            patch("live_market.decide_with_gemini", return_value=reply):
        response = client.post("/simulate", json=config,
                               headers={"Origin": BASE, "X-FinFlow-Live": "confirmed"})
    assert response.status_code == 200
    assert not live.active


def run_summaries(caplog):
    return [r.data for r in caplog.records if r.name == "finflow.runs" and r.message == "run finished"]


def test_each_run_logs_its_outcome(caplog):
    caplog.set_level(logging.INFO)
    with TestClient(api.create_app(), base_url=BASE, raise_server_exceptions=False) as client:
        client.post("/simulate", json={**SMALL, "seed": 7})
        with patch("api.simulate", side_effect=RuntimeError("ledger diverged")):
            client.post("/simulate", json=SMALL)
    completed, failed = run_summaries(caplog)
    assert completed["outcome"] == "completed"
    assert (completed["seed"], completed["days_requested"], completed["days_computed"]) == (7, 2, 2)
    assert completed["seconds"] >= 0
    assert (failed["outcome"], failed["days_computed"]) == ("failed", 0)


def test_disconnecting_frees_the_only_slot(caplog):
    """Leave a real connection halfway through a run, then start another run."""
    caplog.set_level(logging.INFO)
    first_day, resume = threading.Event(), threading.Event()

    def slow_days(config, live):
        yield {"day": 1}
        first_day.set()
        resume.wait(5)
        # Endless on purpose: only noticing the closed connection can end this run.
        while True:
            yield {"day": 2}
            time.sleep(0.01)

    server = uvicorn.Server(uvicorn.Config(api.create_app(max_runs=1), log_level="error"))
    listener = socket.create_server(("127.0.0.1", 0))
    port = listener.getsockname()[1]
    thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    request = (f"POST /simulate HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
               "Content-Type: application/json\r\nContent-Length: 2\r\n\r\n{}").encode()

    def status():
        with socket.create_connection(("127.0.0.1", port), timeout=5) as connection:
            connection.sendall(request)
            return int(connection.recv(64).split()[1])

    with patch("api.simulate", slow_days):
        thread.start()
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=5) as connection:
                connection.sendall(request)
                assert first_day.wait(5)
                assert status() == 503
            resume.set()
            deadline = time.monotonic() + 5
            while (code := status()) == 503 and time.monotonic() < deadline:
                time.sleep(0.05)
            assert code == 200
            assert run_summaries(caplog)[0]["outcome"] == "disconnected"
        finally:
            resume.set()
            server.should_exit = True
            thread.join(5)
