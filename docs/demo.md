# Browser demo

The demo is a static site. Python runs in the visitor's browser through [Pyodide](https://pyodide.org), so there is no server, account or installation.

- **Opening run:** the page starts with a recorded run of Easy while Python loads. LangGraph produced it when the site was built.
- **Visitor runs:** these use the plain-loop engine in `local_auction.py`, because LangGraph depends on packages that Pyodide does not provide. The results page names the engine that produced each run.
- **Games:** **Play** uses the same engine, and nothing about a game leaves the browser.
- **Gemini:** not available. A public page cannot keep an API key secret.
- **First load:** the browser downloads Pyodide from the jsDelivr CDN, about 6 MB compressed. If that fails, the recorded run still plays.

## Build and check

```sh
python tools/build_demo.py
python -m http.server --directory site 8000
```

Then open http://127.0.0.1:8000. The build copies `web/`, replaces `backend.js` with the version in `demo/`, and packs the simulation into `engine.zip`.

`python tools/check_demo.py chromium firefox webkit` uses the built site as a visitor would, on desktop and phone screen sizes, and compares the downloaded runs with LangGraph. It needs `pip install playwright` and `playwright install`.

## Publishing

CI publishes the site after every check passes on `main`. This needs **Settings > Pages > Source** set to **GitHub Actions**, otherwise the publish job fails.
