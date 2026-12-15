"""Load pages on a phone-sized viewport and report what the browser actually rendered.

A page can return 200, have valid HTML and still look broken: an image whose file is missing in
the format the browser picked, a row wider than the phone, a form that never rendered. This
check renders each page in the shared Chrome and looks at the result.

Checks, per page:
  - images that did not decode, after scrolling the whole page so lazy-loaded images load first
    (a loading="lazy" image below the fold reports naturalWidth 0 until it is scrolled near,
    which would otherwise be a false alarm)
  - an HTTP error status (4xx/5xx) for the page itself
  - horizontal scroll at the viewport width (390 px by default)
  - console errors and uncaught page errors (a missing /favicon.ico is ignored)
  - with --require: no images at all, no <form>, no submit button
"""
import json

from playwright.sync_api import sync_playwright

from . import attach

SCROLL_AND_DECODE = """async () => {
  const step = window.innerHeight;
  for (let y = 0; y < document.body.scrollHeight; y += step) {
    window.scrollTo({top: y, behavior: 'instant'});
    await new Promise(r => setTimeout(r, 120));
  }
  await Promise.race([
    Promise.all([...document.images].map(i => i.decode().catch(() => {}))),
    new Promise(r => setTimeout(r, 10000))
  ]);
  window.scrollTo({top: 0, behavior: 'instant'});
}"""

INSPECT = """() => {
  const imgs = [...document.images];
  return {
    images: imgs.length,
    broken: imgs.filter(i => !i.complete || i.naturalWidth === 0).map(i => i.currentSrc || i.src),
    overflow: document.documentElement.scrollWidth > window.innerWidth + 1,
    width: document.documentElement.scrollWidth,
    forms: document.querySelectorAll('form').length,
    submits: document.querySelectorAll('button[type=submit], input[type=submit], form button:not([type])').length,
    title: document.title || ''
  };
}"""

REQUIRES = ("images", "form", "submit")


def check_page(pg, url, width=390, require=(), timeout=45000):
    errors = []

    def on_console(m):
        if m.type != "error":
            return
        src = (m.location or {}).get("url") or ""
        if src.split("?")[0].endswith("/favicon.ico"):
            return  # the browser asks for it on its own; a missing one is not a page fault
        if src and src not in m.text:
            name = src.split("?")[0].rstrip("/").split("/")[-1] or src
            errors.append(f"{m.text.split(' (')[0]} [{name}]")
        else:
            errors.append(m.text)
    on_pageerror = lambda e: errors.append(str(e))
    pg.on("console", on_console)
    pg.on("pageerror", on_pageerror)
    try:
        try:
            resp = pg.goto(url, wait_until="networkidle", timeout=timeout)
        except Exception as e:
            return {"url": url, "ok": False, "problems": [f"load failed: {str(e).splitlines()[0][:90]}"]}
        pg.evaluate(SCROLL_AND_DECODE)
        info = pg.evaluate(INSPECT)
    finally:
        pg.remove_listener("console", on_console)
        pg.remove_listener("pageerror", on_pageerror)
    bad = []
    if resp is not None and resp.status >= 400:
        bad.append(f"HTTP {resp.status}")
        errors = [e for e in errors if "status of %d" % resp.status not in e or url.rstrip("/").split("/")[-1] not in e]
    if info["broken"]:
        names = ", ".join(s.rstrip("/").split("/")[-1] or s for s in info["broken"][:4])
        bad.append(f"{len(info['broken'])} broken image(s): {names}")
    if info["overflow"]:
        bad.append(f"sideways scroll at {width}px (page is {info['width']}px wide)")
    if "images" in require and info["images"] == 0:
        bad.append("no images")
    if "form" in require and info["forms"] == 0:
        bad.append("no form")
    if "submit" in require and info["submits"] == 0:
        bad.append("no submit button")
    if errors:
        bad.append(f"{len(errors)} console error(s): {errors[0][:90]}")
    return {"url": url, "ok": not bad, "problems": bad, **info}


def run(urls, width=390, height=844, require=(), as_json=False, out=print):
    """Check every URL in one background tab. Returns the number of pages with problems."""
    results = []
    with sync_playwright() as p:
        b, ctx = attach.connect(p)
        pg = attach.background_page(b, ctx)
        try:
            pg.set_viewport_size({"width": width, "height": height})
            for url in urls:
                r = check_page(pg, url, width=width, require=require)
                results.append(r)
                if not as_json:
                    tag = "OK " if r["ok"] else "BAD"
                    imgs = f"imgs={r.get('images', '-')}"
                    out(f"{tag} {url}  {imgs}  {'; '.join(r['problems'])}".rstrip())
        finally:
            try:
                pg.close()
            except Exception:
                pass
    bad = sum(not r["ok"] for r in results)
    if as_json:
        out(json.dumps(results, indent=1))
    else:
        out(f"\n{bad} of {len(results)} page(s) with problems")
    return bad
