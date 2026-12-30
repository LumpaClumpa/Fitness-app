# KAJZEN Training Club

A minimal, dark strength-training tracker (EU first: kg, cm, Monday weeks, data stays on your device).

**Live app:** https://lumpaclumpa.github.io/Fitness-app/ (on iPhone: Share → Add to Home Screen)

- `index.html`: the whole app in one file, no dependencies
- `vendor/supabase-*.js`: the Supabase client (MIT), loaded only once someone uses an account (0.73)
- `supabase/001_user_state.sql`: the account table and its Row Level Security, run once in the Supabase SQL editor
- `manifest.webmanifest`, `sw.js`, `icons/` (app icons): app icon and offline support (bump `CACHE` in `sw.js` on every release)
- On every release: bump `VERSION` and `CHANGELOG` in `index.html` (with the date and who uploads; mark fixes with `'f'` and other changes with `'o'`), date the privacy policy (`PRIVACY_UPDATED`), and go through the FAQ (`FAQ`) so it matches the app, then set `FAQ_VERSION` to the new version. The tests fail until all of these are done.
- `tools/logo.py`: draws the logo, the app icons and the intro's letters
- `tests/test_app.py`: end-to-end test that clicks every button (Playwright + Chromium)

## Design: glass (from 0.72)

Apple's Liquid Glass is the guide for what floats over the page. The styles are in one place: `SECTION glass` at the end of the CSS in `index.html`.

- **Glass:** the tab bar, the rest timer, the bar of a running workout, sheets, menus, short messages, the side menu's panel and the number pad.
- **Never glass:** the member card, exercises, sets, lists, ranks and numbers. The most important button on a screen stays solid (white in dark mode, black in light mode).
- **Black, white and grey only.** Glass gets its colour from what lies behind it.
- **Use the variables, not new values:** `--gs1` and `--gsf1` for bars, `--gs2` and `--gsf2` for panels with much text, `--gsedge` for the bright edge, `--gsdrop` for the shadow, `--gsgap` for the space under the tab bar.
- **Text must be readable** with a white card or button behind the glass. That is why the page behind is dimmed before the tint in dark mode. Check with `python3 tests/contrast_audit.py`.
- **Glass moves like gel:** at rest it is calm. The field on your tab lifts, stretches and lights up only on its way to another tab (`lensPlay`), and a swipe pulls it along (`lensPull`). Reduced animations: it simply changes place.
- **Fallback:** a phone without blur, or set to less transparency or more contrast, gets solid panels.

Run the test: `python3 tests/test_app.py . /tmp/shots`

The changelog lives in the app under Settings → Changelog (`CHANGELOG` in `index.html`).
