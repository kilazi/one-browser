# one-browser
One long-lived, logged-in Chrome that all your Playwright scripts and agents share over CDP, with human-paced input and a phone-size page QA.

![one-browser qa finding a broken image, sideways scroll and a missing form on a made-up page](docs/qa.png)

```
pipx install git+https://github.com/kilazi/one-browser
```

## Use
`one-browser start` opens Chrome with a persistent profile (`~/.one-browser/profile`, CDP port 9222). Log in to your sites there once.
In scripts, `with one_browser.page() as pg:` gives you a tab in that Chrome. It opens in the background and closes when the block ends. `one_browser.human` clicks, types and scrolls at a person's pace.
`one-browser qa URL...` renders pages at 390px and lists broken images, sideways scroll and console errors. Add `--require form,submit` to also flag a missing form or submit button.
Settings: `ONE_BROWSER_PORT`, `ONE_BROWSER_PROFILE`, `ONE_BROWSER_CHROME`, `ONE_BROWSER_ATTACH_ONLY=1`. Uses your installed Chrome, or else `playwright install chromium`.

## Why not chromium.launch() or launch_persistent_context()?
`launch()` starts a fresh browser with no cookies, so every script runs into a login wall. Real accounts also flag the fast, robot-like input.
`launch_persistent_context()` keeps the logins, but Chrome locks the profile, so a second script can't open it at the same time.
one-browser runs one Chrome, and every script attaches to it over CDP. Each script opens its own tab with `Target.createTarget(background=true)`, so your focus stays where it is, and the tab is always closed after. The browser itself keeps running.

Apache-2.0. Reusing it? Keep the NOTICE: credit kilazi/one-browser.

More: https://kilazi.com/wiki/one-browser/ · by kilazi
