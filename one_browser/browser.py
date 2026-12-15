"""Start, find and stop the one long-lived Chrome that every script attaches to.

Chrome locks its profile directory, so two processes cannot share one profile. Instead one
Chrome runs with a persistent profile and a CDP port, you log in to your sites there once, and
every script attaches to it over CDP.

Settings (environment variables, each also a CLI flag):
  ONE_BROWSER_PORT      CDP port                       default 9222
  ONE_BROWSER_PROFILE   persistent profile directory   default ~/.one-browser/profile
  ONE_BROWSER_CHROME    Chrome or Chromium binary      default: found automatically
  ONE_BROWSER_CDP       full CDP URL to attach to      default http://127.0.0.1:<port>
  ONE_BROWSER_ATTACH_ONLY=1   never start Chrome, fail if it is not running
"""
import glob
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.request


def port():
    return int(os.environ.get("ONE_BROWSER_PORT", "9222"))


def cdp_url():
    return os.environ.get("ONE_BROWSER_CDP", f"http://127.0.0.1:{port()}").rstrip("/")


def profile_dir():
    return os.path.expanduser(os.environ.get("ONE_BROWSER_PROFILE", "~/.one-browser/profile"))


def _pidfile():
    return os.path.join(os.path.dirname(profile_dir().rstrip("/")) or ".", f"chrome-{port()}.pid")


def find_chrome():
    env = os.environ.get("ONE_BROWSER_CHROME")
    if env:
        return env
    candidates = [
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        os.path.expanduser("~/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
    ]
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome"):
        p = shutil.which(name)
        if p:
            candidates.append(p)
    pw = os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or (
        os.path.expanduser("~/Library/Caches/ms-playwright") if sys.platform == "darwin"
        else os.path.expanduser("~/.cache/ms-playwright"))
    candidates += sorted(glob.glob(os.path.join(pw, "chromium-*/chrome-mac*/Chromium.app/Contents/MacOS/Chromium")))
    candidates += sorted(glob.glob(os.path.join(pw, "chromium-*/chrome-linux*/chrome")))
    for c in candidates:
        if c and os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    return None


def version():
    """The CDP /json/version answer, or None when nothing is listening."""
    try:
        with urllib.request.urlopen(f"{cdp_url()}/json/version", timeout=2) as r:
            return json.loads(r.read().decode())
    except Exception:
        return None


def start(headless=False, wait=20):
    """Start Chrome on the CDP port with the persistent profile. Does nothing if it is up."""
    if version():
        return True
    chrome = find_chrome()
    if not chrome:
        raise RuntimeError("no Chrome or Chromium found; set ONE_BROWSER_CHROME to its binary")
    prof = profile_dir()
    os.makedirs(prof, exist_ok=True)
    args = [chrome, f"--remote-debugging-port={port()}", f"--user-data-dir={prof}",
            "--no-first-run", "--no-default-browser-check", "--window-size=1440,900"]
    if headless:
        args.append("--headless=new")
    args.append("about:blank")
    proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            stdin=subprocess.DEVNULL, start_new_session=True)
    with open(_pidfile(), "w") as f:
        f.write(str(proc.pid))
    for _ in range(wait * 4):
        if version():
            return True
        if proc.poll() is not None:
            break
        time.sleep(0.25)
    raise RuntimeError(f"Chrome did not open CDP on {cdp_url()} (is another Chrome using {prof}?)")


def ensure_running(headless=None):
    """Attach-or-start. Honours ONE_BROWSER_ATTACH_ONLY and ONE_BROWSER_HEADLESS."""
    if version():
        return True
    if os.environ.get("ONE_BROWSER_ATTACH_ONLY") == "1":
        raise RuntimeError(f"no Chrome on {cdp_url()} and ONE_BROWSER_ATTACH_ONLY=1")
    if headless is None:
        headless = os.environ.get("ONE_BROWSER_HEADLESS") == "1"
    return start(headless=headless)


def stop():
    """Stop the Chrome this tool started (by its pid file). Returns True if one was stopped."""
    pf = _pidfile()
    if not os.path.exists(pf):
        return False
    try:
        pid = int(open(pf).read().strip())
        os.kill(pid, signal.SIGTERM)
        for _ in range(40):
            try:
                if os.waitpid(pid, os.WNOHANG)[0] == pid:
                    break  # it was our own child and has exited
            except ChildProcessError:
                pass
            os.kill(pid, 0)
            time.sleep(0.25)
    except (ProcessLookupError, ValueError):
        pass
    finally:
        try:
            os.remove(pf)
        except OSError:
            pass
    return True
