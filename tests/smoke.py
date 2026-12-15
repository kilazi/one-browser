#!/usr/bin/env python3
"""Smoke test: start a headless shared Chrome on a spare port with a temp profile, then check
that tabs open in the background and close, human typing and clicking work, a cookie survives
between two separate attaches, and the page QA tells the good page from the broken one.

    python3 tests/smoke.py
"""
import functools
import http.server
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


tmp = tempfile.mkdtemp(prefix="one-browser-smoke-")
os.environ["ONE_BROWSER_PORT"] = str(free_port())
os.environ["ONE_BROWSER_PROFILE"] = os.path.join(tmp, "profile")
os.environ["ONE_BROWSER_HEADLESS"] = "1"
os.environ["ONE_BROWSER_SPEED"] = "0.1"

from one_browser import browser, human, page  # noqa: E402
from one_browser import qa  # noqa: E402

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


handler = functools.partial(Quiet, directory=os.path.join(HERE, "site"))
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
site = f"http://127.0.0.1:{srv.server_address[1]}"

fails = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    if not cond:
        fails.append(name)


try:
    browser.start(headless=True)
    check("chrome is up on the CDP port", browser.version() is not None)

    with page() as pg:
        human.goto(pg, f"{site}/good.html")
        human.type_text(pg, "#name", "Ada")
        human.click(pg, "#send")
        check("human typing and click submit the form", pg.inner_text("#done") == "thanks, Ada", pg.inner_text("#done"))
        pg.evaluate("document.cookie = 'session=kept; max-age=3600'")
        human.scroll(pg, steps=2)

    # the background path must be the one taken: make the foreground fallback fail loudly
    from playwright.sync_api import sync_playwright
    from one_browser import connect, background_page
    with sync_playwright() as p:
        b, ctx = connect(p)

        def no_foreground():
            raise AssertionError("fell back to a foreground tab")
        ctx.new_page = no_foreground
        try:
            bg = background_page(b, ctx)
            check("worker tab is opened with background=true", True)
            bg.close()
        except AssertionError as e:
            check("worker tab is opened with background=true", False, str(e))

    with page() as pg:
        pg.goto(f"{site}/good.html")
        check("cookie survives a second, separate attach", "session=kept" in pg.evaluate("document.cookie"))

    with sync_playwright() as p:
        b = p.chromium.connect_over_cdp(browser.cdp_url())
        left = [pg.url for c in b.contexts for pg in c.pages if site in pg.url]
    check("worker tabs are closed afterwards", not left, str(left))

    lines = []
    bad = qa.run([f"{site}/good.html", f"{site}/broken.html"], require=("images", "form", "submit"), out=lines.append)
    report = "\n".join(lines)
    print(report)
    check("qa: exactly one page is bad", bad == 1, str(bad))
    check("qa: good page OK (lazy image below the fold is not a false alarm)", lines[0].startswith("OK "), lines[0])
    for want in ("broken image", "sideways scroll at 390px", "no form", "no submit button", "console error"):
        check(f"qa: broken page reports '{want}'", want in lines[1], lines[1])

    out = subprocess.run([sys.executable, "-m", "one_browser", "qa", "--json", "--base", site, "good.html"],
                         capture_output=True, text=True, cwd=os.path.dirname(HERE), env=os.environ)
    miss = []
    qa.run([f"{site}/missing.html"], out=miss.append)
    check("qa: a 404 page is reported as HTTP 404", miss[0].startswith("BAD") and "HTTP 404" in miss[0] and "console" not in miss[0], miss[0])

    check("cli qa --json --base works and exits 0", out.returncode == 0 and json.loads(out.stdout)[0]["ok"], out.stderr[-300:])
finally:
    browser.stop()
    srv.shutdown()

check("chrome stopped", browser.version() is None)
print(f"\n{'ALL PASS' if not fails else str(len(fails)) + ' FAILED'}")
sys.exit(1 if fails else 0)
