"""Act on a page at a human pace instead of a script's.

Sites that profile behaviour look for instant clicks, a cursor that jumps, perfectly even
typing and scrolls of exactly one screen. These helpers move the mouse along a curved, eased
path, click off-centre, pause to read, type with uneven gaps and scroll in uneven bursts.

    from one_browser import page, human
    with page() as pg:
        human.goto(pg, "https://example.com/login")
        human.type_text(pg, "#email", "someone@example.com")
        human.click(pg, "button[type=submit]")

Set ONE_BROWSER_SPEED to scale every pause (0.2 = five times faster, for tests).
"""
import os
import random
import time

_last = {}


def _speed():
    try:
        return max(0.0, float(os.environ.get("ONE_BROWSER_SPEED", "1")))
    except ValueError:
        return 1.0


def _sleep(s):
    time.sleep(s * _speed())


def pause(a=0.35, b=1.1):
    _sleep(random.uniform(a, b))


def read_pause(words=40):
    """About the time a person spends glancing over `words` words."""
    _sleep(min(6.0, max(0.9, words / random.uniform(45, 80) * 6)))


def goto(pg, url, wait="domcontentloaded", timeout=60000):
    pg.goto(url, wait_until=wait, timeout=timeout)
    pause(1.2, 2.6)
    return pg


def curve(x0, y0, x1, y1, steps):
    """Points on an arced, eased path with a small wobble. A straight constant-speed line is a tell."""
    cx = (x0 + x1) / 2 + random.uniform(-90, 90)
    cy = (y0 + y1) / 2 + random.uniform(-90, 90)
    pts = []
    for i in range(steps + 1):
        t = i / steps
        e = t * t * (3 - 2 * t)  # ease in and out: speed up, then slow onto the target
        x = (1 - e) ** 2 * x0 + 2 * (1 - e) * e * cx + e ** 2 * x1
        y = (1 - e) ** 2 * y0 + 2 * (1 - e) * e * cy + e ** 2 * y1
        pts.append((x + random.uniform(-1.2, 1.2), y + random.uniform(-1.2, 1.2)))
    pts[-1] = (x1, y1)
    return pts


def move_to(pg, x, y):
    start = _last.get(id(pg), (300.0, 300.0))
    for px, py in curve(start[0], start[1], x, y, random.randint(18, 34)):
        pg.mouse.move(px, py)
        _sleep(random.uniform(0.004, 0.018))
    _last[id(pg)] = (x, y)


def click(pg, selector, settle=True, timeout=30000):
    el = pg.wait_for_selector(selector, timeout=timeout)
    el.scroll_into_view_if_needed()
    pause(0.4, 1.0)
    box = el.bounding_box()
    if not box:
        el.click()
        return
    x = box["x"] + box["width"] * random.uniform(0.32, 0.68)   # people click off-centre
    y = box["y"] + box["height"] * random.uniform(0.34, 0.66)
    move_to(pg, x, y)
    pause(0.12, 0.4)
    pg.mouse.down()
    _sleep(random.uniform(0.045, 0.13))
    pg.mouse.up()
    if settle:
        pause(0.8, 2.0)


def type_text(pg, selector, text):
    click(pg, selector, settle=False)
    pause(0.2, 0.5)
    for ch in text:
        pg.keyboard.type(ch)
        d = random.uniform(0.045, 0.17)
        if ch == " ":
            d += random.uniform(0.02, 0.09)
        if random.random() < 0.04:  # an occasional longer gap
            d += random.uniform(0.25, 0.7)
        _sleep(d)
    pause(0.3, 0.9)


def scroll(pg, amount=None, steps=None):
    """Scroll in uneven bursts with pauses, sometimes back up a little, the way people skim."""
    for _ in range(steps or random.randint(3, 7)):
        pg.mouse.wheel(0, amount or random.randint(180, 520))
        _sleep(random.uniform(0.35, 1.2))
        if random.random() < 0.18:
            pg.mouse.wheel(0, -random.randint(60, 180))
            _sleep(random.uniform(0.3, 0.8))
