"""Get a tab in the shared Chrome: opened in the background, always closed afterwards.

    from one_browser import page
    with page() as pg:
        pg.goto("https://example.com")
        print(pg.title())

The browser itself is never closed here; it is shared and holds your logins.
"""
import contextlib

from playwright.sync_api import sync_playwright

from . import browser


def connect(p):
    """Attach a Playwright instance to the shared Chrome. Returns (browser, context)."""
    browser.ensure_running()
    b = p.chromium.connect_over_cdp(browser.cdp_url())
    ctx = b.contexts[0] if b.contexts else b.new_context()
    return b, ctx


def background_page(b, ctx):
    """Open a new tab behind the current one, so the user's focus stays where it is.

    Playwright's ctx.new_page() opens a foreground tab and Chrome switches to it. CDP's
    Target.createTarget with background=true does not. If Chrome ignores that call, fall back
    to a normal tab: a moved focus is better than a failed job.

    The new tab is picked up with ctx.expect_page(): the sync API only handles Playwright
    events inside its own calls, so polling ctx.pages around time.sleep() never sees it.
    """
    try:
        session = b.new_browser_cdp_session()
        try:
            with ctx.expect_page(timeout=5000) as info:
                session.send("Target.createTarget", {"url": "about:blank", "background": True})
            return info.value
        finally:
            try:
                session.detach()
            except Exception:
                pass
    except Exception:
        return ctx.new_page()


@contextlib.contextmanager
def page(viewport=None):
    """A throwaway background tab in the shared Chrome, closed when the block ends."""
    with sync_playwright() as p:
        b, ctx = connect(p)
        pg = background_page(b, ctx)
        if viewport:
            pg.set_viewport_size(viewport)
        try:
            yield pg
        finally:
            try:
                pg.close()
            except Exception:
                pass
