"""one-browser: one long-lived logged-in Chrome that every Playwright script attaches to."""
__version__ = "0.1.0"

from .attach import page, connect, background_page  # noqa: E402,F401
from . import browser, human  # noqa: E402,F401
