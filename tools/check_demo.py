"""Use the built demo as a visitor would and compare its runs with LangGraph.

Needs Playwright. Usage: python tools/check_demo.py [chromium firefox webkit]
"""
import json
import shutil
import sys
import tempfile
from dataclasses import asdict
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from economy import Settings, simulate  # noqa: E402
from langgraph_auction import run_auction  # noqa: E402
from play import play  # noqa: E402
from tools.build_demo import PRESETS  # noqa: E402

DESKTOP = {"viewport": {"width": 1280, "height": 800}}
PHONE = {"viewport": {"width": 390, "height": 844}, "has_touch": True}
CONFIGS = (Settings(), Settings(catch_min=6, catch_max=8, seed=7, policy="baseline", bonus=True),
           Settings(days=4, food=2, memory=0))


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


TABS = {"market": ("fishers", "consumers", "days", "memory", "policy"),
        "food": ("food", "catch_min", "catch_max", "shelf_life", "bonus"),
        "money": ("cash", "income", "start", "floor", "dynamic")}


def fill(page, config):
    """Set every value on the advanced screen."""
    page.locator("#customize").click()
    tab_of = {key: tab for tab, keys in TABS.items() for key in keys}
    for key, value in asdict(config).items():
        if key in tab_of:
            page.locator(f'[data-tab="{tab_of[key]}"]').click()
        field = page.locator(f'[name="{key}"]')
        if key == "policy":
            field.select_option(value)
        elif type(value) is bool:
            field.set_checked(value)
        else:
            field.fill(str(value))


def game(page):
    """Buy one fish, then leave every auction early until the player starves."""
    page.locator("#start-game").click()
    onward = page.locator("#onward")
    expect(onward).to_have_text("Go to the auction", timeout=60_000)
    page.locator("#speed").select_option("10")
    onward.click()
    buy = page.locator('[data-move="B"]')
    expect(buy).to_be_enabled(timeout=20_000)
    buy.click()
    end = page.locator("#same")
    while True:
        page.locator("#leave-auction").click(timeout=20_000)
        page.locator("#to-evening").click()
        expect(onward).to_contain_text("Sleep", timeout=20_000)
        onward.click()
        morning = onward.filter(has_text="Go to the auction")
        expect(end.or_(morning).first).to_be_visible(timeout=20_000)
        if end.is_visible():
            break
        morning.click()
    expect(page.locator("#content")).to_contain_text("You starved on day")
    page.locator("#rest").click()
    onward.click()
    expect(page.locator("#content")).to_contain_text("You starved on day")
    page.locator("#all").click()
    with page.expect_download() as download:
        page.locator("#json").click()
    run = json.loads(Path(download.value.path()).read_text(encoding="utf-8"))
    expected = json.loads(json.dumps(play(Settings(**run["config"]), run["answers"], run_auction)))
    assert run["days"] == expected["days"], "Game differs from LangGraph"
    assert run["computer"] == expected["computer"]


def visit(page, address):
    problems = []
    page.on("pageerror", lambda error: problems.append(str(error)))
    page.on("console", lambda message: problems.append(message.text) if message.type == "error" else None)
    page.goto(address)
    # The recorded run plays by itself while Python loads.
    expect(page.locator("#phase")).to_contain_text("Day 1/7")
    page.locator("#invite").click()
    expect(page.locator("#engine")).to_contain_text("plain-loop engine")
    for config in (None, *CONFIGS):
        if config:
            fill(page, config)
        else:
            page.get_by_role("button", name="Learn").click()
            config = PRESETS["Learn"]
        page.locator("#launch").click()
        if config == PRESETS["Learn"]:
            expect(page.locator("#tip")).to_contain_text("A new day starts", timeout=60_000)
            page.locator("#continue").click()
            expect(page.locator("#tip")).to_contain_text("Today's catch", timeout=60_000)
            page.locator("#quiet").click()
        expect(page.locator("#stats")).to_be_enabled(timeout=90_000)
        # The FinFlow button pauses and keeps the run.
        page.locator("#home").click()
        expect(page.locator("#content")).to_contain_text("Paused")
        page.locator("#resume").click()
        expect(page.locator("#game")).to_have_attribute("data-playback", "playing")
        page.locator("#stats").click()
        expect(page.locator("#content")).to_contain_text("Plain-loop engine")
        with page.expect_download() as download:
            page.locator("#json").click()
        run = json.loads(Path(download.value.path()).read_text(encoding="utf-8"))
        assert run["config"] == asdict(config), run["config"]
        assert run["days"] == json.loads(json.dumps(list(simulate(config)))), "Days differ from LangGraph"
        page.locator("#new").click()
    page.locator('#markets [data-go="menu"]').click()
    game(page)
    assert not problems, problems


def main(browsers):
    with tempfile.TemporaryDirectory() as folder:
        # GitHub Pages serves the site from a subfolder, so the check does too.
        shutil.copytree(ROOT / "site", Path(folder) / "finflow")
        server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=folder))
        Thread(target=server.serve_forever, daemon=True).start()
        address = f"http://127.0.0.1:{server.server_port}/finflow/"
        with sync_playwright() as playwright:
            for name in browsers:
                browser = getattr(playwright, name).launch()
                for size, options in (("desktop", DESKTOP), ("phone", PHONE)):
                    page = browser.new_page(**options)
                    visit(page, address)
                    page.close()
                    print(f"{name} {size}: matches LangGraph", flush=True)
                browser.close()
        server.shutdown()


if __name__ == "__main__":
    main(sys.argv[1:] or ["chromium"])
