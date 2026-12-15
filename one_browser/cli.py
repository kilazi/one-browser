"""one-browser command line: start | status | stop | qa | open"""
import argparse
import os
import sys

from . import __version__, browser


def _common(ap):
    ap.add_argument("--port", type=int, help="CDP port (env ONE_BROWSER_PORT, default 9222)")
    ap.add_argument("--profile", help="profile directory (env ONE_BROWSER_PROFILE, default ~/.one-browser/profile)")
    ap.add_argument("--chrome", help="Chrome/Chromium binary (env ONE_BROWSER_CHROME)")


def _apply(a):
    for flag, env in (("port", "ONE_BROWSER_PORT"), ("profile", "ONE_BROWSER_PROFILE"), ("chrome", "ONE_BROWSER_CHROME")):
        v = getattr(a, flag, None)
        if v is not None:
            os.environ[env] = str(v)
    if getattr(a, "headless", False):
        os.environ["ONE_BROWSER_HEADLESS"] = "1"


def main(argv=None):
    ap = argparse.ArgumentParser(prog="one-browser", description="One long-lived logged-in Chrome for all your scripts.")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd")

    s = sub.add_parser("start", help="start the shared Chrome (log in to your sites in it once)")
    _common(s)
    s.add_argument("--headless", action="store_true", help="no window (servers, CI)")
    _common(sub.add_parser("status", help="is it running, and where"))
    _common(sub.add_parser("stop", help="stop the Chrome that start opened"))

    o = sub.add_parser("open", help="open a URL in a background tab and print its title")
    _common(o)
    o.add_argument("url")
    o.add_argument("--headless", action="store_true", help="if it has to start Chrome, start it headless")

    q = sub.add_parser("qa", help="render pages on a phone viewport and report what is broken")
    _common(q)
    q.add_argument("urls", nargs="*", help="full URLs, or paths when --base is given")
    q.add_argument("--base", default=os.environ.get("ONE_BROWSER_BASE_URL"), help="base URL for paths (env ONE_BROWSER_BASE_URL)")
    q.add_argument("--width", type=int, default=390)
    q.add_argument("--height", type=int, default=844)
    q.add_argument("--require", default="", help="comma list of: images,form,submit")
    q.add_argument("--json", action="store_true")
    q.add_argument("--headless", action="store_true", help="if it has to start Chrome, start it headless")

    a = ap.parse_args(argv)
    _apply(a)

    if a.cmd == "start":
        browser.start(headless=a.headless)
        v = browser.version() or {}
        print(f"running: {v.get('Browser', 'Chrome')} on {browser.cdp_url()}, profile {browser.profile_dir()}")
        if not a.headless:
            print("log in to your sites in that window once; every script attaches to it from now on")
        return 0
    if a.cmd == "status":
        v = browser.version()
        print(f"running: {v.get('Browser')} on {browser.cdp_url()}" if v else f"not running on {browser.cdp_url()}")
        return 0 if v else 1
    if a.cmd == "stop":
        print("stopped" if browser.stop() else "nothing started by one-browser on this port")
        return 0
    if a.cmd == "open":
        from .attach import page
        with page() as pg:
            pg.goto(a.url, wait_until="domcontentloaded", timeout=60000)
            print(pg.title())
        return 0
    if a.cmd == "qa":
        urls = a.urls
        if a.base:
            base = a.base.rstrip("/")
            urls = [u if "://" in u else f"{base}/{u.lstrip('/')}" for u in (urls or [""])]
        if not urls:
            q.error("give at least one URL (or --base)")
        req = tuple(x.strip() for x in a.require.split(",") if x.strip())
        from . import qa
        unknown = [x for x in req if x not in qa.REQUIRES]
        if unknown:
            q.error(f"unknown --require value(s): {', '.join(unknown)}")
        return 1 if qa.run(urls, width=a.width, height=a.height, require=req, as_json=a.json) else 0
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
