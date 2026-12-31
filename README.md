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

## Design: B2 glass (from 0.79)

The look is called B2: calm glass panels with a thin rim, raised glass controls, and real blur only on what floats. The styles are in one place: `SECTION glass` at the end of the CSS in `index.html`, with one block per area (`b2:today`, `b2:splits` and so on) under the shared variables.

- **Content panels (new in B2):** exercises, lists, numbers and settings sit on calm glass panels: a soft white gradient over the background and a 1.5 px rim. Use `background:var(--pnl); border:var(--pnlb); box-shadow:var(--pnlsh)`. Content panels are never blurred.
- **One coloured rim per screen:** the most important panel gets the orange to plum rim (`--pnlhi`, class `b2hi`). Arena and Ranks use the teal rim (`--pnlar`, class `b2ar`) and a light behind your rank (`b2glow`) in your own rank's colour.
- **Controls:** buttons, chips and round icon buttons use `--ctl` and `--ctlsh`. The chosen one uses `--sel`. Segmented tracks use `--segtr`.
- **Floating glass:** the tab bar, the rest timer, the bar of a running workout, sheets, menus, short messages, the side menu and the number pad keep the blur (`--gs1`, `--gs2`, `--gsf1`, `--gsf2`, `--gsedge`, `--gsdrop`, `--gsgap`).
- **Never glass:** the member card and the achievement cards. They look the same in dark and light. The most important button on a screen stays filled: white in dark mode, black in light mode.
- **Dark:** background #000, muted text #A9A9AF. **Light:** background from #F4F4F7 to #E9E9EE, text #000, muted #5E5E64, white panels with a soft shadow, switches green (#34C759), the chosen tab in the tab bar grey.
- **Colour:** rank names always in the rank's colour (in light: `TIERS[].ink`). Streaks use the orange flame, PR streaks and new records the blue, and the flame on the member card is cream. The rest timer fills from the left (`--restfill`).
- **Use the variables, not new values.** Text must be readable on every panel: check with `python3 tests/contrast_audit.py` in both themes.
- **Glass moves like gel:** the field on your tab lifts, stretches and lights up only on its way to another tab (`lensPlay`), and a swipe pulls it along (`lensPull`). Reduced animations: it simply changes place.
- **Fallback:** a phone without blur, or set to less transparency or more contrast, gets dense panels with more contrast.

Run the test: `python3 tests/test_app.py . /tmp/shots`

The changelog lives in the app under Settings → Changelog (`CHANGELOG` in `index.html`).
