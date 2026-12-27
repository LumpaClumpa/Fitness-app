# KAJZEN Training Club

A minimal, dark strength-training tracker (EU first: kg, cm, Monday weeks, data stays on your device).

**Live app:** https://lumpaclumpa.github.io/Fitness-app/ (on iPhone: Share → Add to Home Screen)

- `index.html`: the whole app in one file, no dependencies
- `manifest.webmanifest`, `sw.js`, `icons/` (app icons): app icon and offline support (bump `CACHE` in `sw.js` on every release)
- On every release: bump `VERSION` and `CHANGELOG` in `index.html` (with the date and who uploads; mark fixes with `'f'` and other changes with `'o'`), date the privacy policy (`PRIVACY_UPDATED`), and go through the FAQ (`FAQ`) so it matches the app, then set `FAQ_VERSION` to the new version. The tests fail until all of these are done.
- `tools/logo.py`: draws the logo, the app icons and the intro's letters
- `tests/test_app.py`: end-to-end test that clicks every button (Playwright + Chromium)

Run the test: `python3 tests/test_app.py . /tmp/shots`

The changelog lives in the app under Settings → Changelog (`CHANGELOG` in `index.html`).
