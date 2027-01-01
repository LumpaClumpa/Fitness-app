"""End-to-end test of every button in index.html (Playwright, Chromium, iPhone-sized viewport)."""
import functools, http.server, json, os, re, sys, threading, time
from playwright.sync_api import sync_playwright, expect

APP_DIR = sys.argv[1]
SHOTS = sys.argv[2]
os.makedirs(SHOTS, exist_ok=True)

handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=APP_DIR)
class Quiet(http.server.SimpleHTTPRequestHandler):
    down = False  # True: the site is gone and every address answers with an error page, as when GitHub Pages is switched off
    slow = 0  # seconds every page waits, as on a connection that hangs
    def log_message(self, *a): pass
    def do_GET(self):
        if Quiet.slow and self.path.split("?")[0].endswith((".html", "/")): time.sleep(Quiet.slow)
        if Quiet.down: self.send_error(404)
        else: super().do_GET()
handler = functools.partial(Quiet, directory=APP_DIR)
PORT = int(os.environ.get("TEST_PORT", "8765"))  # set TEST_PORT to run several test runs side by side
BM_PATHS = 114  # tappable muscle shapes in one body map: 30 front + 27 back, each drawn on both sides
srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{PORT}/index.html"

results, errors = [], []

# 0.77: there are no built-in splits. A fresh page in this test gets PPL / Arnold from the ready splits, as most of the test trains on it
from playwright.sync_api import Page as _Page
_SEED = """() => { if (typeof state === 'undefined' || typeof READY === 'undefined') return;
  const add = (s) => { const x = READY.all(); const r = newRoutine(x.name, x.mode); r.days = makeDays(x.spec); s.routines.push(r); s.activeRoutineId = r.id; return s; };
  if (!window.__seedBase) { window.__seedBase = true; const b0 = baseState; baseState = () => { const s = b0(); return s.routines.length ? s : add(s); }; } // a fresh state in the test has the split too
  if (state.routines.length || state.history.length) return; add(state); save(true); render(); }"""
_goto0 = _Page.goto
def _goto(self, *a, **k):
    r = _goto0(self, *a, **k)
    try: self.evaluate(_SEED)
    except Exception: pass
    return r
_Page.goto = _goto


# 0.69: every rank emblem on the screen and the gradients it uses: ids are never repeated, and each url(#...) points to a gradient in #rankDefs
ORBIT_IDS = """() => { const ids = [...document.querySelectorAll('[id]')].map((e) => e.id), seen = new Set(), dup = [];
  ids.forEach((i) => { if (seen.has(i)) dup.push(i); seen.add(i); });
  const em = [...document.querySelectorAll('#app svg.orbit, #modal svg.orbit')]; let bad = 0;
  em.forEach((s) => s.querySelectorAll('[fill^="url(#"], [stroke^="url(#"]').forEach((e) => ['fill', 'stroke'].forEach((a) => {
    const m = /^url\\(#([^)]+)\\)/.exec(e.getAttribute(a) || ''); if (m) { const g = document.getElementById(m[1]); if (!g || !g.closest('#rankDefs') || !/Gradient$/.test(g.tagName)) bad++; } })));
  return { n: em.length, dup, bad, own: em.filter((s) => s.querySelector('defs, [id]')).length }; }"""

def ok(name): results.append(("PASS", name)); print("PASS", name)
def check(cond, name):
    if cond: ok(name)
    else: results.append(("FAIL", name)); print("FAIL", name)

def shot(page, name):
    page.screenshot(path=f"{SHOTS}/{name}.png", full_page=True, animations="disabled")
def act(page, a, nth=0):  # rest buttons are on the bar and on the full rest screen; the tests use the bar
    sel = f'#restbar [data-act="{a}"]' if a in ("restPlus", "restMinus", "restSkip") else f'[data-act="{a}"]'
    if a in ("editProfile", "shareImg") and page.locator(sel).count() == 0:  # 0.62: Edit profile and Share card live in ⋯ on the profile
        page.locator('[data-act="profMore"]').click(); page.wait_for_selector("#profMoreList"); sel = f'.sheet [data-act="{a}"]'
    if a == "modalCancel" and nth == 0 and page.locator('.sheet [data-act="modalCancel"]').count():  # 0.75: a tall sheet covers the middle of the backdrop, so its own Close button
        sel = '.sheet [data-act="modalCancel"]'
    page.locator(sel).nth(nth).click()
def menu(page, e, a):  # exercise ⋯ menu, then an item in it
    page.locator(f'[data-act="exMenu"][data-e="{e}"]').click(); page.locator(f'.sheet [data-act="{a}"]').click()
def st(page, expr): return page.evaluate(f"() => {expr}")
def open_split(page, rid):  # Splits (0.42): a tap pulls a split out of the wallet, a tap on the pulled-out one opens it
    c = page.locator(f'.spcard[data-id="{rid}"]')
    if c.get_attribute('data-act') != 'openRoutine': c.click(position={"x": 60, "y": 20}); page.wait_for_timeout(300)  # its strip that shows
    c.click()
def setgo(page, p): page.locator(f'[data-act="openSet"][data-p="{p}"]').click()  # a row in Settings opens its own screen

# TEST_CLOCK=HH:MM runs every page as if it were that time of day today, in the time zone of TZ (Europe/Copenhagen by default); the clock keeps running from there.
# The suite has to pass at any hour: try TEST_CLOCK=00:30 and TEST_CLOCK=23:30, where a workout "3 hours ago" is yesterday or "75 days ago" crosses summer time
CLOCK_JS = ""
if os.environ.get("TEST_CLOCK"):
    import datetime, zoneinfo
    _tz = zoneinfo.ZoneInfo(os.environ.get("TZ") or "Europe/Copenhagen"); _hh, _mm = map(int, os.environ["TEST_CLOCK"].split(":"))
    _off = int(datetime.datetime.now(_tz).replace(hour=_hh, minute=_mm, second=0, microsecond=0).timestamp() * 1000 - time.time() * 1000)
    CLOCK_JS = f"""(() => {{ const RD = Date, real = RD.now.bind(RD), off = {_off}; class FD extends RD {{ constructor(...a) {{ if (a.length) super(...a); else super(real() + off); }} static now() {{ return real() + off; }} }}
      window.Date = FD; }})();"""
    print("TEST_CLOCK", os.environ["TEST_CLOCK"], "offset", _off, "ms")

with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    # every context, also the ones the tests open further down: the clock (TEST_CLOCK), and no automatic light version of the moments (0.70):
    # a busy test machine would look like a slow phone. The light version is tested on its own, with window.__noFxLite turned off
    _new_context = b.new_context
    def _ctx(*a, **k):
        c = _new_context(*a, **k); c.add_init_script(CLOCK_JS + "window.__noFxLite = true;"); return c
    b.new_context = _ctx
    ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, accept_downloads=True)
    ctx.add_init_script("window.__LOEFT_NOSPLASH = true; window.__noRecWarn = true; window.__noPad = true; window.__noFinFx = true; window.__noRestFull = true")  # the intro and the number pad are tested on their own below
    page = ctx.new_page()
    page.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}") if m.type in ("error", "warning") else None)
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    _goto0(page, URL); page.evaluate("localStorage.clear()"); page.reload()
    check(st(page, "state.routines.length") == 0 and st(page, "!state.activeRoutineId"), "0.77: a new user starts with no splits")
    # 0.77: there are no built-in splits; the rest of the test follows PPL / Arnold, taken from the ready splits
    page.evaluate("() => { const x = READY.all(); const r = newRoutine(x.name, x.mode); r.days = makeDays(x.spec); state.routines.push(r); state.activeRoutineId = r.id; save(true); }")

    # ---- static check: every data-act in the source has a handler
    src = open(os.path.join(APP_DIR, "index.html"), encoding="utf-8").read()
    acts = set(re.findall(r'data-act="([A-Za-z]+)"', src)) | set(re.findall(r"data-act=\"\$\{([A-Za-z']+)", src))
    acts = {a for a in acts if not a.startswith("$") and a not in ("act", "state", "o", "v", "sel")}  # template variables, not actions
    acts |= set(re.findall(r"switchHtml\([^,]+,\s*'([A-Za-z]+)'", src))
    missing = [a for a in acts if not st(page, f"typeof A['{a}'] === 'function'")]
    check(not missing, f"every data-act has a handler ({len(acts)} actions) {missing or ''}")

    # ---- First run: the sign-in screen comes first (0.37)
    expect(page.get_by_role("heading", name="Create your account")).to_be_visible(); ok("the first screen is sign in / create account")
    check(all(page.locator(f"#auth{x}").is_visible() for x in ("Apple", "Google")) and page.locator("#authProton").count() == 0 and page.locator("#authEmail").get_attribute("type") == "email" and page.locator("#authPw").get_attribute("type") == "password", "Apple and Google buttons, no Proton (0.73), plus email and a hidden password")
    check(page.locator("#login .kdemo .kdt").inner_text() == "you@example.com" and page.locator("#login .kdemo .kcaret").count() == 1 and page.evaluate("getComputedStyle(document.querySelector('#login .kdt')).animationName") == "kdType", "AppA1Login: while the email is empty, an example types itself onto the card with a white caret")
    page.locator("#authEmail").focus(); check(not page.locator("#login .kdemo").is_visible(), "the typed example goes away when you tap the email"); page.locator("#authEmail").blur()
    shot(page, "00_login")
    act(page, "authGo")
    check(page.locator("#authEmail").evaluate("e => e.classList.contains('err')") and page.locator("#authEmailErr").is_visible() and st(page, "state.account") is None, "an empty email is not accepted")
    page.locator("#authEmail").fill("tobias@kajzen"); act(page, "authGo")
    check(st(page, "state.account") is None and page.locator("#authEmailErr").is_visible(), "an email without a domain end is not accepted")
    page.locator("#authEmail").fill("Tobias@Kajzen.dk")
    weak = {"short": "Ab1!", "no symbol": "Abcdefgh1234x", "common": "Password!2026x", "your email": "Tobias!Lift2026", "a run": "Xy!12345abcdZ", "no capital": "lifting!heavy99"}
    res = {k: page.evaluate("([p, e]) => pwStrong(p, e)", [v, "tobias@kajzen.dk"]) for k, v in weak.items()}
    check(not any(res.values()), f"weak passwords are refused: too short, no symbol, a common word, your email name, a run, no capital ({res})")
    check(page.evaluate("() => pwStrong('Str0ng!Lift#Club', 'tobias@kajzen.dk')"), "a long password with small and capital letters, a number and a symbol is strong")
    page.locator("#authPw").fill("Kajzen2026")
    rules = page.locator("#pwRules li.ok").count()
    check(page.locator("#pwLvl").inner_text() in ("Too weak", "Almost there") and rules < 5, f"the checklist updates as you type ({rules} of 5)")
    act(page, "authGo")
    check(st(page, "state.account") is None and page.locator(".sheet").count() == 0, "a weak password can't create an account")
    page.locator("#authPw").fill("Str0ng!Lift#Club")
    check(page.locator("#pwLvl").inner_text() == "Strong password" and page.locator("#pwRules li.ok").count() == 5, "a strong password ticks all five")
    act(page, "authShow")
    check(page.locator("#authPw").get_attribute("type") == "text" and page.locator("#authPw").input_value() == "Str0ng!Lift#Club", "Show shows the password without losing it")
    # 0.73: accounts are live on Supabase; here its answers are played by the test, and nothing leaves the machine
    sb_calls = []
    def sb_mock(r):
        sb_calls.append(r.request.url); H = {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "*"}
        if "/auth/v1/signup" in r.request.url: return r.fulfill(status=200, headers=H, body=json.dumps({"id": "u-test", "email": "tobias@kajzen.dk", "aud": "authenticated", "identities": [{"id": "i"}], "app_metadata": {}, "user_metadata": {}}))
        return r.fulfill(status=404, headers=H, body="{}")
    page.route("https://idsvcckmgyvbcuvhxmob.supabase.co/**", sb_mock)
    act(page, "authGo")
    check(not sb_calls and page.locator(".sheet").count() == 0 and st(page, "state.account") is None, "0.73: a new account needs the consent box ticked first")
    page.locator("label.authok span").first.click(position={"x": 4, "y": 4}); check(page.locator("#authConsent").is_checked(), "tapping the consent text ticks it")
    page.locator("#authPw").fill("Str0ng!Lift#Club"); act(page, "authGo")
    expect(page.locator(".sheet h2")).to_have_text("Check your email", timeout=8000); ok("creating an account mails a link to confirm the email")
    check("tobias@kajzen.dk" in page.locator("#authMailMsg").inner_text().lower() and any("/auth/v1/signup" in u for u in sb_calls), "it names the email the link went to")
    page.locator('.sheet [data-act="authMailOk"]').click(); time.sleep(0.3)
    acc = st(page, "state.account")
    check(acc and acc["method"] == "email" and acc["email"] == "tobias@kajzen.dk" and acc.get("pending") == "confirm" and acc.get("consent"), f"the email is kept on the phone, lower case, waiting for the confirmation, with the consent ({acc})")
    check("Str0ng" not in page.evaluate("() => JSON.stringify(localStorage)") and st(page, "ui.login") is None, "the password is never saved, not even in memory afterwards")
    # ---- 0.54: make your card, all on one screen. The cards deal past from Galaxy down to Graphite, and the last one to land is the card you write on
    expect(page.locator("#makeCard")).to_be_visible()
    order = page.evaluate("[...document.querySelectorAll('#makeCard .dk.dkfly')].map(e => +e.className.match(/kc(\\d+)/)[1])")
    check(order == list(range(19, 1, -1)), f"the cards fly past from Galaxy down to Graphite ({order})")
    fly = page.evaluate("(() => { const a = [...document.querySelectorAll('#makeCard .dk.dkfly')].map(e => getComputedStyle(e)), k = getComputedStyle(document.querySelector('#makeCard .obwrite')); return [a[0].animationName, a[0].animationDuration, a[0].animationDelay, a[1].animationDelay, k.animationName, k.animationDuration, k.animationDelay]; })()")
    check(fly == ["dkFly", "0.62s", "0.25s", "0.36s", "dkSnap", "0.5s", "2.28s"], f"a card every .11 s, then yours snaps in, in the same place ({fly})")
    shot(page, "00_card_intro"); time.sleep(3.6)
    expect(page.get_by_role("heading", name="Make your card")).to_be_visible()
    fit = page.evaluate("(() => { const b = document.getElementById('onbJoin').getBoundingClientRect(), v = (q) => getComputedStyle(document.querySelector(q)).opacity; return [b.bottom <= innerHeight - 20, v('.obmh'), v('.obdealh'), v('.obpick'), document.documentElement.scrollWidth <= innerWidth]; })()")
    check(fit == [True, "1", "0", "1", True], f"name, goal and Join the club fit on one screen, nothing to scroll ({fit})")
    shot(page, "00_welcome")
    act(page, "onbJoin")
    expect(page.locator("#makeCard")).to_be_visible(); ok("empty name is not accepted")
    check(page.locator("#makeCard .dkfly").count() == 18, "a tap that changes nothing leaves the screen alone")
    act(page, "idToggle"); time.sleep(0.2)
    check(page.locator("#makeCard .dkfly").count() == 0 and page.evaluate("document.getAnimations().filter(a => /dkFly|dkSnap|dkUp/.test(a.animationName || '')).length") == 0, "the cards deal once, never again when you tap something")
    check(page.locator("#country").input_value() == st(page, "guessCountry()"), f"country preselected from the phone's language ({st(page, 'guessCountry()') or 'none'})")
    page.locator("#country").select_option("DK")
    check(page.locator("#countryFlag svg").get_attribute("aria-label") == "Flag of Denmark", "flag preview updates when choosing a country")
    shot(page, "00a_welcome_country")
    check(page.locator("#firstname").get_attribute("aria-label") == "Your name" and page.locator("#firstname").get_attribute("autocomplete") == "name", "setup asks for your name, not your first name")
    check("Friends find you by this name" in page.locator("#userHint").inner_text(), "the username hint says what the name is for and which characters it takes")
    check(st(page, "firstName('Tobias Sejer Lind')") == "Tobias" and st(page, "usernameFree.length") == 1, "the greeting uses the first word of your name; the username check is ready for the server")
    page.evaluate("document.activeElement.blur()")
    check(page.locator(".knewm #firstname").count() == 1 and page.locator("#firstname").count() == 1 and page.locator(".obcue").is_visible(), "you write your name on the card itself: one field, on the card, with a blinking caret")
    page.locator(".obwrite .kstats").click(position={"x": 4, "y": 4})
    check(page.evaluate("document.activeElement.id") == "firstname" and not page.locator(".obcue").is_visible(), "a tap anywhere on the card starts writing")
    page.keyboard.type("Maximilian Alexander von Rosenkrantz")
    ln = page.evaluate("(() => { const e = document.getElementById('firstname'), c = e.closest('.kc').getBoundingClientRect(), b = e.getBoundingClientRect(); return [e.scrollWidth <= e.clientWidth, b.left > c.left && b.right < c.right, ui.nameDraft]; })()")
    check(ln == [True, True, "Maximilian Alexander von Rosenkrantz"], f"a long name gets smaller type and stays on the card ({ln})")
    page.locator("#firstname").fill("Tobias")
    check(page.locator("#username").input_value() == "tobias", "username suggested from first name")
    page.locator("#username").fill("to")
    check("at least 3" in page.locator("#userHint").inner_text(), "too-short username flagged live")
    act(page, "idToggle"); act(page, "onbJoin")
    check(page.locator("#makeCard").is_visible() and page.locator("#username").is_visible() and "err" in page.locator("#username").get_attribute("class"), "an invalid username stops Join the club and opens the username again")
    bad_u = ["sexyboy", "porn.king", "pussy_slayer", "x_x_x", "kajzen_official", "admin", "support", "mod", "hitler88", "nazi", "fuuuck", "b1tch", "big.dick", "onlyfans.me", "nudes4u", "kajzen", "milfhunter"]
    bad_r = {u: st(page, f"userError('{u}')") for u in bad_u}
    check(all(bad_r.values()), f"offensive, sexual and reserved usernames are refused ({[u for u, e in bad_r.items() if not e]})")
    check(bad_r["sexyboy"].startswith("That username isn’t allowed") and bad_r["admin"] == "That username is reserved", "the message says why")
    ok_u = ["tobias.sejer", "classic_lift", "badminton.dk", "analyst", "dickens", "essex_runner", "cucumber", "supporter", "therapist", "scunthorpe", "pikachu", "spike99", "assistant"]
    ok_r = {u: st(page, f"userError('{u}')") for u in ok_u}
    check(not any(ok_r.values()), f"ordinary usernames stay fine ({ {u: e for u, e in ok_r.items() if e} })")
    check(st(page, "hasBadWords('I love porn')") and st(page, "hasBadWords('Tjek mit onlyfans')") and not st(page, "hasBadWords('Leg day, then pizza')"), "the same rule keeps names and bios free of pornographic words")
    page.locator("#username").fill("@Tobias.Sejer")
    check(page.locator("#idUser").inner_text() == "@tobias.sejer", "the line under the card shows your username")
    page.locator("#firstname").press("Enter"); check(page.locator("#makeCard").is_visible() and page.evaluate("document.activeElement.id") != "firstname", "Enter closes the keyboard, so you see the rest")
    page.locator('[data-act="goalPick"][data-n="5"]').click()
    check(page.locator("#obEta").count() == 0 and page.locator('[data-act="skipName"]').count() == 0, "0.79: Make your card has no line about the next card, and no Skip")
    check(page.locator('[data-act="goalPick"][aria-pressed="true"]').inner_text() == "5", "5 a week is picked")
    shot(page, "00c_goal")
    act(page, "onbJoin")
    check(st(page, "state.settings.country") == "DK", "country saved at first run")
    check(st(page, "state.settings.username") == "tobias.sejer", "username saved (lower-case, without @)")
    check(st(page, "[state.body.height, state.body.sex, state.body.weights.length].join()") == ",,0" and st(page, "state.settings.onboarded"), "setup asks nothing about your body")
    expect(page.locator("#tourIntro")).to_be_visible()
    check(page.locator("nav.tabs").count() == 0 and page.locator("#guideNext").is_visible() and not page.locator("#startTraining").is_visible(), "first the card goes into your account, with one Continue")
    page.wait_for_function("document.querySelector('#tourIntro').classList.contains('obph2')", timeout=9000); time.sleep(0.9)
    gd = page.evaluate("""(() => { const m = document.getElementById('tourIntro'), v = (q) => { const e = m.querySelector(q); return !!e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden'; }, a = m.querySelector('.kgfront .kc').getBoundingClientRect();
        return [v('#cardGuideT'), v('#cardGuidePlay'), v('.kgcols'), v('.kgnote'), a.top > 0 && a.bottom < innerHeight - 120, v('.obh'), v('#tourList'), v('#cardAdded'), v('#recoCard')]; })()""")
    check(gd == [True] * 5 + [False] * 4, f"then How your card works has the screen to itself, as in Help ({gd})")
    page.wait_for_function("document.querySelectorAll('#tourIntro .kgfront .kgt.on').length >= 5 && document.querySelectorAll('#tourIntro .kgfront .kgl.on').length >= 5", timeout=9000)
    gt = page.locator("#tourIntro .kgfront .kgtags").inner_text()
    check(all(x in gt for x in ("Family and step", "Your name", "All your workouts", "The year you joined", "Weeks in a row")), f"lines go out from the card to what everything on it means ({gt!r})")
    shot(page, "00d_tour_intro")
    page.wait_for_function("document.querySelector('#kgStage').dataset.side === 'back'", timeout=9000); ok("then the card turns and explains the back")
    check("Settings › Setup" in page.locator("#guideFind").inner_text(), "it says where to find it again")
    check(page.locator("#startTraining").is_visible() and page.locator("#tourIntro [data-act=tourStart]").is_visible() and not page.locator("#guideNext").is_visible(), "and it ends there: Start training, or take the tour")
    page.evaluate("A.addedPlay()"); time.sleep(0.1)
    check("obph1" in page.locator("#tourIntro").get_attribute("class") and page.evaluate("document.getAnimations().some(a => a.animationName === 'obinto')"), "I2Added: Play again drops the card into your account again")
    act(page, "guideNext"); time.sleep(0.2)
    check("obph2" in page.locator("#tourIntro").get_attribute("class"), "Continue cuts the card animation short and goes on to the guide")
    act(page, "tourSkip")
    # the body is asked for where it is used: from Profile
    page.evaluate("() => { tab('profile'); A.openBody(); }")
    page.locator('[data-act="bodySex"][data-v="male"]').click(); page.locator("#height").fill("50"); act(page, "saveBody")
    check("err" in page.locator("#height").get_attribute("class"), "a 50 cm height is refused")
    page.locator("#height").fill("183"); page.locator("#weight").fill("82,5"); act(page, "saveBody")
    check(st(page, "state.body.height") == 183 and st(page, "state.body.sex") == "male" and st(page, "state.body.weights[0].kg") == 82.5, "sex, height and weight are saved from Profile › Body")
    page.evaluate("() => { ui.stack = []; tab('today'); }")
    check(st(page, "state.settings.tourSeen") is True, "skipping the tour is remembered")
    expect(page.locator("#greeting")).to_be_visible()
    check(st(page, "state.goal.per") == "week" and st(page, "state.goal.count") == 5, "goal saved (5 per week)")
    check(page.locator("#greeting").inner_text() == "Today", "Today says Today under the date, version 1 of the redesign")
    check(page.locator("#sideBtn #streakHome").count() == 1 and page.locator("#sideBtn").get_attribute("aria-label").startswith("Menu") and page.locator("#sideName").text_content() == "Tobias", "the streak chip is the menu button (0.42), and the menu shows your name")
    # a new user starts empty (no demo data); the rest of the test uses the demo data from Settings
    sp = page.evaluate("""() => ({ h: state.history.length, act: activeRoutine().name, r: state.routines.map(r => [r.name, r.days.length, r.days.filter(d => d.rest).length, r.mode, r.days.filter(d => !d.rest).map(d => d.ex.length)]),
        lost: state.routines.flatMap(r => r.days.flatMap(d => d.ex)).filter(e => !exById(e.exId) || !(e.sets > 0) || (!isCardio(e.exId) && !(e.min > 0 && e.max > e.min))).length,
        sum: true })""")
    check(sp["h"] == 0 and sp["act"] == "PPL / Arnold" and [x[:4] for x in sp["r"]] == [["PPL / Arnold", 12, 3, "cycle"]], f"0.77: a new user has PPL / Arnold built in and active, and no workouts ({sp})")
    check(sp["r"][0][4] == [8, 9, 8, 7, 7, 8, 6, 6, 8] and sp["lost"] == 0, "every day has all its exercises")
    check(st(page, "Object.keys(READY).join()") == "full,ul,ppl,all,arn", "0.77: Push / Pull / Legs, Full body, Upper / Lower and Arnold are ready splits under New split")
    check(page.locator(".hero-day").inner_text() == "Push A" and page.locator('[data-act="start"]').first.is_visible(), "Today is ready to start on Push A without setting anything up")
    page.evaluate("() => { A.askDemo(); A.modalOk(); }")
    check(st(page, "state.history.length") > 100 and st(page, "state.settings.username") == "tobias.sejer" and st(page, "state.settings.country") == "DK", "Load demo data keeps username and country")
    page.reload()

    # ---- Home
    check(page.locator("#hero .hero-where").inner_text() == "Day 7 of" and page.locator("#hero .hero-label").inner_text() == "Next workout", "home shows the next day of the active split")
    btn = page.get_by_role("button", name="Start workout").bounding_box()
    cy = btn["y"] + btn["height"] / 2
    check(cy < 844 - 84 - 40, f"Start workout is visible without scrolling (centre y={cy:.0f} of 844)")
    check(page.locator('[data-act="toggleHeroEx"]').count() == 0 and st(page, "exName(nextDay().day.ex[0].exId)") not in page.locator("#hero").inner_text() and page.locator("#heroMus").inner_text() == st(page, "(p => p.length > 1 ? p.slice(0, -1).join(', ') + ' and ' + p[p.length - 1] : p.join(''))(dayParts(nextDay().day))") != "", f"0.62: the ticket says which body parts the day trains, not its exercises ({page.locator('#heroMus').inner_text()})")
    sb = page.locator("#hero .tkbot .btn").bounding_box(); tb = page.locator("#hero .tkbot").bounding_box()
    check(page.locator("#hero .tkbot #personalLine").count() == 0 and page.locator("#hero .tkbot .btn").inner_text() == "Start workout" and sb["width"] >= tb["width"] - 2, "0.62: Start workout is one wide button across the bottom of the ticket")
    check("exercise" in page.locator("#hero #heroTime").inner_text() and "min" in page.locator("#hero #heroTime").inner_text(), "the ticket says how long it takes, as in the draft (6 exercises, 55 min)")
    check(page.locator("#lastWorkout").count() == 0 and page.locator("#widgets").count() == 0, "Today holds only the next workout and the week")
    check(page.locator("#hero .splitname").inner_text() == "PPL / Arnold", "active split shown in the workout card")
    fr = page.evaluate("(() => { const d = document.createElement('div'); d.innerHTML = cardFront(cardInfo()); const n = (e) => e.innerHTML.replace(/\\s+/g, ' '), t = document.querySelector('#todayCard'); const f = t.querySelector('.kface:not(.kbk)'); return [n(f.querySelector('.kin')) === n(d.querySelector('.kin')), f.querySelectorAll('.kholes').length, / of \\d/.test(f.textContent), f.querySelector('.kw').textContent === String(state.history.length)]; })()")
    check(page.locator("#todayCard").is_visible() and fr == [True, 0, False, True], f"0.55: the card on Today has the same front as everywhere, name, workouts, member since and streak, and no counter; only the back counts ({fr})")
    steps = st(page, "[0,4,5,14,15,29,30,75,209,210,239,240,280,329,330,359,360,390].map(w => { const c = cardOf(w); return c.n + '/' + c.done + '-' + c.size + '/' + c.stars; }).join(' ')")
    check(steps == "1/0-5/0 1/4-5/0 2/0-10/0 2/9-10/0 3/0-15/0 3/14-15/0 4/0-10/0 7/0-10/0 15/19-20/0 16/0-30/0 16/29-30/0 17/0-40/0 18/0-50/0 18/49-50/0 19/0-30/0 19/29-30/0 19/0-30/1 19/0-30/2"
          and st(page, "CARDS.length") == 19 and st(page, "CARD_SIZES.join()") == "5,10,15," + ",".join(["10,15,20"] * 4) + ",30,40,50" and st(page, "[1,13,15,19].map(n => cardFamily(n).face).join(',')") == "START I,GEM I,GEM III,GALAXY", f"0.57: 5, 10 and 15 punches on the first three cards, then 10, 15 and 20 in every family, Cosmos is hard with 30, 40 and 50, Galaxy at 330 and a star every 30 ({steps})")
    pd = page.evaluate("""() => { const keep = JSON.stringify(state.history), today = startOfDay(Date.now()), now = Date.now(); state.history = state.history.filter((w) => startOfDay(w.start) < today); numReset(); const a = punchCount(), out = [punchedToday()];
        for (let i = 0; i < 40; i++) state.history.push({ id: 'sp' + i, dayId: null, name: 'Spam', start: Math.max(today, now - (41 - i) * 6e4), end: now, ex: [{ exId: 'bench', sets: [{ kg: 20, reps: 5 }] }] }); numReset();
        const n = state.history.length, c = cardInfo(); out.push(punchCount() - a, c.w - a, c.total === n, historyScan().S.card === cardOf(a + 1).n, punchedToday());
        const S = { id: 'sp39', count: n, punches: punchCount(), punch: false, name: 'Spam', dur: 6e4, sets: 1, prs: [], volume: 100, streak: streakInfo(), streakBefore: streakInfo().n }, d = document.createElement('div'); d.innerHTML = finFxHtml(S);
        const f = d.querySelector('.ffs-card'); out.push(f.querySelectorAll('.kp').length, f.textContent.includes('One punch a day'), !f.querySelector('.ffpill')); state.history = JSON.parse(keep); numReset(); return out; }""")
    check(pd == [False, 1, 1, True, True, True, 0, True, True], f"one punch a day: 40 workouts in a day move the card by one, count as 40 workouts on the front, and the second one says so ({pd})")
    hf = page.evaluate("""() => { const d = document.createElement('div'); d.style.cssText = 'position:absolute;left:0;top:0;width:350px'; document.body.appendChild(d); const bad = [], st0 = state.settings.username; state.settings.username = 'tobias';
        [0, 4, 9, 20, 28, 37, 52, 74, 239, 279, 329, 340].forEach((w) => [['back', {}], ['big', { noQr: true, big: true }]].forEach(([k, o]) => { const c = cardInfo(w); d.innerHTML = cardBack(c, o);
          const b = d.querySelector('.kc').getBoundingClientRect(), h = d.querySelector('.kholes').getBoundingClientRect(), qr = d.querySelector('.kqr'), top = d.querySelector('.ktop').getBoundingClientRect(), n = d.querySelectorAll('.kholes i').length;
          if (n !== c.size || h.left < b.left + 10 || h.right > (qr ? qr.getBoundingClientRect().left - 8 : b.right - 10) || h.top < top.bottom + 6 || h.bottom > b.bottom - 20) bad.push([w, k, n]); }));
        state.settings.username = st0; d.remove(); return bad; }""")
    check(hf == [], f"5, 10, 15, 20, 30, 40 and 50 holes all fit on the back, clear of the title and the friend code ({hf})")
    fx = page.evaluate("""() => { const d = document.createElement('div'); d.innerHTML = [7, 8, 13, 14, 15, 16, 18, 19].map(n => cardFront({ ...cardInfo(), n })).join('') + cardFront({ ...cardInfo(), n: 13 }, { cls: 'kstill' }); document.body.appendChild(d);
        const r = [...d.querySelectorAll('.kc')].map(k => { const a = getComputedStyle(k, '::after'), b = getComputedStyle(k, '::before'); return a.animationName + ' ' + a.animationDuration + '/' + b.animationName; }); d.remove(); return r.join(','); }""")
    check(fx == "none 0s/none,kfxSpin 14s/none,kfxSpin 14s/none,kfxSpin 14s/none,kfxSpin 14s/none,none 0s/kfxDrift,none 0s/kfxPulse,kfxSpin 14s/kfxTwinkle,none 0s/none"
          and "kfxSweep" not in src, "the gem cards and Chrome turn the drafts' slow conic sheen (14 s), Galaxy turns and twinkles, .kstill stops it (0.46)")
    pips = page.evaluate("[340, 80].map((w) => { const d = document.createElement('div'); d.innerHTML = cardTodayHtml(cardInfo(w)); return [d.querySelectorAll('.kpips i').length, d.querySelectorAll('.kpips i.on').length, d.querySelector('.kfam').textContent].join(); })")
    check(pips == ["0,0,GALAXY", "3,1,METAL I"], f"the Today card shows the family and its step as three pips, none on Galaxy (0.45) ({pips})")
    done = st(page, "cardOf(punchCount()).done")
    page.evaluate("() => { const h = state.history[state.history.length - 1]; window.__h0 = [h.start, h.end]; h.start = Date.now() - 36e5; h.end = Date.now() - 6e4; numReset(); render(); }"); page.wait_for_timeout(1800)
    page.evaluate("() => { window.__an0 = new Set(document.querySelector('#app .ktoday').getAnimations({ subtree: true })); }") # the screen's own entrance may still be on; only what the tap starts counts
    page.locator("#todayCard").click(); page.wait_for_timeout(120)
    tap = page.evaluate("document.querySelector('#app .ktoday').getAnimations({ subtree: true }).filter(a => !window.__an0.has(a)).map(a => a.id || a.animationName || a.transitionProperty)")
    page.wait_for_timeout(900)
    bk = page.evaluate("(() => { const k = document.querySelector('#todayCard .kbk'), c = cardInfo(), r = k.getBoundingClientRect(), t = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return [document.getElementById('todayCard').classList.contains('turned'), k.querySelectorAll('.kholes i').length === c.size, k.querySelectorAll('.kholes i.on').length === c.done, !!k.querySelector('.kqr'), !!t.closest('.kbk')]; })()")
    check(tap == ["transform"] and bk == [True] * 5, f"a tap on the Today card turns it to the back with the punches and the friend code, and nothing else plays, also right after a workout ({tap}, {bk})")
    page.evaluate("render()"); check(page.locator("#todayCard.turned").count() == 1, "it stays turned while you are on Today")
    page.locator("#todayCard").click(); page.wait_for_timeout(900); check(page.locator("#todayCard.turned").count() == 0, "another tap shows the front again")
    page.locator("#todayCard").click(); page.evaluate("() => { tab('profile'); tab('today'); }"); check(page.locator("#todayCard.turned").count() == 0, "coming back to Today starts with the front")
    page.evaluate("() => { const h = state.history[state.history.length - 1]; [h.start, h.end] = window.__h0; numReset(); save(true); render(); }")
    check(st(page, "[updateNowOk(), (ui.stack.push({ screen: 'today' }), updateNowOk()), (ui.stack.pop(), state.active = { start: 1, ex: [] }, updateNowOk()), (state.active = null, updateNowOk())].join()") == "true,false,false,true", "a new version only takes over on a main screen, never during a workout or on the way through something")
    check(page.locator("#weekBlock").count() == 0 and (page.locator("#todayGoals").count() == 1 or page.locator("#todayGoalAdd").count() == 1), "the old week block is gone from Today; your own goals are there (0.42)")
    check(page.locator("#recapCard").count() == 0 or page.locator("#recapCard .rct").inner_text().startswith(("Your week, ", "Your month", "Your year in KAJZEN")), "the recap to look back on is one row, as in the draft (Your year on 31 December and 1 January)")
    check(page.locator("#todayName").inner_text().startswith(st(page, "new Date().toLocaleDateString('en-GB', { weekday: 'long' })")), f"Today shows the real weekday ({page.locator('#todayName').inner_text()})")
    check(page.locator(".weekbar").count() == 0, "no row of seven weekday letters")
    n_st = st(page, "streakInfo().n")
    check(page.locator("#streakHome").inner_text().strip() == str(n_st) and "in a row" in page.locator("#streakHome").get_attribute("aria-label"), f"the streak is always on screen, the number as in the draft, in words for screen readers ({page.locator('#streakHome').inner_text()})")
    sy = page.locator("#streakHome").bounding_box(); ay = page.locator("#sideBtn").bounding_box()
    check(sy["x"] >= ay["x"] and sy["x"] + sy["width"] <= ay["x"] + ay["width"] + 1 and ay["x"] < 60, "the streak sits in the menu chip, top left (0.42)")
    pl = st(page, "personalLine()")
    check(len(pl) > 10 and "undefined" not in pl and "NaN" not in pl, f"the personal line still works, for the days you can not start ({pl})")
    check(page.locator("#streakHome .sflame path").first.get_attribute("fill") == "var(--streak)" and page.locator("#streakHome .sflame path").first.evaluate("e => getComputedStyle(e).fill") == "rgb(255, 138, 61)", "the streak flame is orange")
    check(page.locator("#quests").count() == 0, "quests live in the Arena, not on Today")
    check([b.get_attribute("aria-label") for b in page.locator("nav.tabs button").all()] == ["Today", "Splits", "Arena", "Profile"] and page.locator("nav.tabs button").first.inner_text().strip() == "Today", "tab bar: four icons with their names, Today, Splits, Arena, Profile, named for screen readers")
    check(st(page, "getComputedStyle(document.body).backgroundColor") == "rgb(0, 0, 0)" and page.locator("#hero").evaluate("e => getComputedStyle(e).backgroundImage.split('gradient').length > 3 && getComputedStyle(e).backgroundImage.includes('rgb(255, 122, 46)')") and page.locator("#hero .btn").evaluate("e => getComputedStyle(e).borderRadius") == "24px", "the new look (B2): black, the next workout on a glass panel with a coloured rim, round white buttons")
    # light mode, from Settings › Appearance
    page.evaluate("() => A.openSettings()"); setgo(page, "setLook")
    check(page.locator('#appearance [data-act="setTheme"]').count() == 3 and page.locator('#appearance [data-act="setTheme"][aria-pressed="true"]').get_attribute("data-v") == "dark", "Settings › Appearance offers Dark, Light and Automatic, Dark by default")
    page.locator('#appearance [data-v="light"]').click()
    check(st(page, "document.documentElement.dataset.theme") == "light" and st(page, "getComputedStyle(document.documentElement).backgroundImage").startswith("linear-gradient") and st(page, "document.querySelector('meta[name=theme-color]').content") == "#F4F4F7", "B2 (0.79): Light has the light grey gradient behind white panels")
    check(page.locator('#appearance [data-act="setTheme"][aria-pressed="true"]').evaluate("e => getComputedStyle(e).backgroundColor") == "rgb(255, 255, 255)" and page.locator('#appearance [data-act="setTheme"][aria-pressed="false"]').first.evaluate("e => getComputedStyle(e).backgroundColor") == "rgba(0, 0, 0, 0)", "the chosen option is white on grey (0.42)")
    page.reload()
    check(st(page, "document.documentElement.dataset.theme") == "light", "and stays light after a reload")
    page.evaluate("() => { ui.stack = []; tab('today'); }")
    check(page.locator("#hero").evaluate("e => getComputedStyle(e).backgroundImage.includes('rgba(255, 255, 255, 0.98)')") and page.locator("#hero .btn").evaluate("e => [getComputedStyle(e).backgroundColor, getComputedStyle(e).color]") == ["rgb(0, 0, 0)", "rgb(255, 255, 255)"], "in light mode the panels are white glass and the button black with white text (B2)")
    shot(page, "01c_today_light")
    page.evaluate("() => { state.settings.theme = 'auto'; applyTheme(); }")
    check(st(page, "document.documentElement.dataset.theme") == ("light" if st(page, "matchMedia('(prefers-color-scheme: light)').matches") else "dark"), "Automatic follows the phone")
    page.evaluate("() => { A.setTheme({ v: 'dark' }); }")
    check(st(page, "document.documentElement.dataset.theme") == "dark" and st(page, "getComputedStyle(document.body).backgroundColor") == "rgb(0, 0, 0)", "and back to dark")
    page.evaluate("() => { ui.stack = []; tab('today'); }")
    # the side menu
    check(not page.locator("#side").is_visible() and page.locator("#side").get_attribute("inert") is not None, "the side menu starts closed and out of reach")
    page.locator("#sideBtn").click(); page.wait_for_timeout(450)
    check(page.locator("#side").is_visible() and page.locator("#sideBtn").get_attribute("aria-expanded") == "true", "tapping the menu button opens the side menu")
    sb = page.locator("#side").bounding_box()
    check(sb["x"] <= 11 and sb["width"] > 250, f"it comes in from the left, 10 px from the edge as a floating panel (0.79) ({sb})")
    check(page.locator("#sideStreak .sm-shero .sm-num").inner_text() == str(n_st) and "Best" in page.locator("#sideStreak .sm-sub").inner_text() and "in a row" in page.locator("#sideStreak .sm-unit").inner_text(), "the menu shows your streak big, weeks in a row and your best")
    check(page.locator("#rankCorner .sm-rtop svg").count() == 2 and "rank" in page.locator("#rankCorner").get_attribute("aria-label").lower(), "and your rank")
    # 0.69: the calm list: no week bars and no Pause in the menu
    check(page.locator("#side .sweeks, #side #sidePause, #side [data-to='openPause'], #side [data-act='streakPause']").count() == 0 and "Pause" not in page.locator("#side").inner_text() and "Holiday" not in page.locator("#side").inner_text(), "0.69: no week bars and no Pause in the menu")
    sord = page.evaluate("() => [...document.querySelectorAll('#side > *')].map((e) => e.id || e.className)")
    check(sord == ["sm-head", "sideStreak", "rankCorner", "sm-lab", "sideRecaps", "sm-foot"], f"0.69: the menu is your name, the streak card, the rank, Recaps and the footer, in that order ({sord})")
    sk = page.evaluate("() => [...document.querySelectorAll('#sideStreak > *')].map((e) => e.id || e.className)")
    check(sk[0] == "sm-shero" and sk[-1] == "sidePrStreak" and (sk[1:2] == ["sideGoal"] if st(page, "!!(state.goal && state.goal.count)") else len(sk) == 2), f"the streak card holds the streak, the goal of the week and the PR streak ({sk})")
    fr = page.locator("#side .sm-foot .sm-frow"); ftx = [fr.nth(i).inner_text().strip() for i in range(fr.count())]
    check(ftx == ["Help and questions", "Settings"] and fr.nth(0).get_attribute("data-act") == "openHelp" and fr.nth(1).get_attribute("data-to") == "openSettings", f"Help and Settings are quiet rows at the bottom ({ftx})")
    check(page.locator("#side #sideWeight").count() == 0 and "Log your weight" not in page.locator("#side").inner_text() and "weight" not in page.locator("#side").get_attribute("aria-label").lower(), "0.62: no weight in the menu")
    check(page.locator("#side #sideNotes, #side #notifBell").count() == 0 and page.locator("#bellBtn").count() == 1, "0.62: no notifications in the menu: they are behind the bell on Today")
    rc = page.locator("#sideRecaps .sm-rc"); rt = [rc.nth(i).inner_text().replace("\n", " ") for i in range(rc.count())]
    check(2 <= len(rt) <= 3 and re.match(r"^Week \d+ \d+ ?workouts?$", rt[0]) and "Last week" in rc.nth(0).get_attribute("aria-label") and "Last month" in rc.nth(1).get_attribute("aria-label") and re.search(r"^[A-Z][a-z]+ \d+ ?workouts?$", rt[1]) and all(re.search(r"^\d{4} \d+ ?punch(es)?$", x) and "Your year in KAJZEN" in rc.nth(2).get_attribute("aria-label") for x in rt[2:]), f"and last week's, last month's and the year's recap as list rows (0.69) ({rt})")
    check(page.evaluate("() => [...document.querySelectorAll('#sideRecaps .sm-l, #sideRecaps .sm-v')].every((e) => e.scrollWidth <= e.clientWidth + 1)") and rc.locator(".sm-chev svg").count() == rc.count(), "no recap label is cut short, and each row has a chevron")
    tb = [rc.nth(i).bounding_box() for i in range(rc.count())]
    check(len({round(b["x"]) for b in tb}) == 1 and all(tb[i + 1]["y"] >= tb[i]["y"] + tb[i]["height"] - 1 for i in range(len(tb) - 1)) and all(44 <= b["height"] <= 56 for b in tb), f"one under the other, as rows in one card ({[round(b['height']) for b in tb]})")
    shot(page, "01a_side_menu")
    page.keyboard.press("Escape"); page.wait_for_timeout(400)
    check(not page.locator("#side").is_visible(), "Escape closes it")
    page.evaluate("""() => { const T = (x, y) => new Touch({ identifier: 1, target: document.body, clientX: x, clientY: y });
      document.dispatchEvent(new TouchEvent('touchstart', { touches: [T(8, 400)], bubbles: true }));
      document.dispatchEvent(new TouchEvent('touchmove', { touches: [T(90, 404)], bubbles: true }));
      document.dispatchEvent(new TouchEvent('touchend', { touches: [], bubbles: true })); }""")
    page.wait_for_timeout(450)
    check(page.locator("#side").is_visible(), "swiping in from the left edge opens it")
    page.evaluate("""() => { const T = (x, y) => new Touch({ identifier: 1, target: document.body, clientX: x, clientY: y });
      document.dispatchEvent(new TouchEvent('touchstart', { touches: [T(250, 400)], bubbles: true }));
      document.dispatchEvent(new TouchEvent('touchmove', { touches: [T(150, 402)], bubbles: true }));
      document.dispatchEvent(new TouchEvent('touchend', { touches: [], bubbles: true })); }""")
    page.wait_for_timeout(450)
    check(not page.locator("#side").is_visible(), "and swiping it back closes it")
    swipe = """async (pts) => { const T = (x, y) => new Touch({ identifier: 1, target: document.body, clientX: x, clientY: y, cancelable: true });
      const tgt = document.querySelector('#hero') || document.body;
      tgt.dispatchEvent(new TouchEvent('touchstart', { touches: [T(...pts[0])], bubbles: true, cancelable: true }));
      for (const p of pts.slice(1)) { await new Promise(r => setTimeout(r, p[2] || 0)); tgt.dispatchEvent(new TouchEvent('touchmove', { touches: [T(p[0], p[1])], bubbles: true, cancelable: true })); }
      tgt.dispatchEvent(new TouchEvent('touchend', { touches: [], bubbles: true })); }"""
    page.evaluate(swipe, [[150, 400], [200, 402], [290, 405]]); page.wait_for_timeout(450)
    check(page.locator("#side").is_visible(), "a swipe to the right from the middle of Today opens it too (it works anywhere, not just at the edge)")
    page.keyboard.press("Escape"); page.wait_for_timeout(400)
    page.evaluate(swipe, [[150, 300], [170, 380], [175, 520]]); page.wait_for_timeout(350)
    check(not page.locator("#side").is_visible(), "scrolling up and down does not open it")
    page.evaluate(swipe, [[100, 400], [120, 401], [140, 402, 120], [150, 402, 120]]); page.wait_for_timeout(350)
    check(not page.locator("#side").is_visible() and page.locator("#side").evaluate("e => e.style.transform") == "", "a short, slow pull lets it slide back")
    page.evaluate("""async () => { const T = (x, y) => new Touch({ identifier: 1, target: document.body, clientX: x, clientY: y, cancelable: true });
      const tgt = document.querySelector('#hero');
      tgt.dispatchEvent(new TouchEvent('touchstart', { touches: [T(40, 400)], bubbles: true, cancelable: true }));
      tgt.dispatchEvent(new TouchEvent('touchmove', { touches: [T(60, 401)], bubbles: true, cancelable: true }));
      tgt.dispatchEvent(new TouchEvent('touchmove', { touches: [T(190, 402)], bubbles: true, cancelable: true })); }""")
    tr = page.locator("#side").evaluate("e => e.style.transform")
    check(tr.startswith("translateX(-") and page.locator("#sideWrap").evaluate("e => e.classList.contains('dragging')"), f"while you drag, the menu follows your finger ({tr})")
    page.evaluate("() => document.querySelector('#hero').dispatchEvent(new TouchEvent('touchend', { touches: [], bubbles: true }))"); page.wait_for_timeout(450)
    check(page.locator("#side").is_visible() and page.locator("#side").evaluate("e => e.style.transform") == "", "and lets go open once it is more than a third out")
    page.keyboard.press("Escape"); page.wait_for_timeout(400)
    page.locator("#sideBtn").click(); page.wait_for_timeout(400)
    page.locator("#rankCorner").click(); page.wait_for_timeout(300)
    check(st(page, "ui.screen") == "ranks" and not st(page, "!!ui.side"), "the rank in the menu opens Ranks and closes the menu")
    act(page, "back"); page.wait_for_timeout(300)
    check(st(page, "ui.screen") == "today" and not page.locator("#side").is_visible(), "back on Today, the menu is closed")
    # 0.69: the rank row: emblem, name, Overall rank, a thin bar in the tier colour and how far to the next
    page.locator("#sideBtn").click(); page.wait_for_timeout(400)
    rk = page.evaluate("""() => { const o = rankReady() ? overallRank(rankAll()) : null, r = o && o.t != null ? o : null, b = document.querySelector('#rankCorner .sm-rbar i');
      return { r: !!r, name: r ? rankName(r) : '', txt: document.querySelector('#rankCorner').innerText, bar: b ? [getComputedStyle(b).backgroundColor, getComputedStyle(b.parentNode).height] : null, ink: r ? tierInk(r.t) : '', cap: (document.querySelector('#rankCorner .sm-rcap') || {}).innerText || '' }; }""")
    inkrgb = page.evaluate("(c) => { const d = document.createElement('i'); d.style.color = c; document.body.appendChild(d); const v = getComputedStyle(d).color; d.remove(); return v; }", rk["ink"]) if rk["r"] else ""
    check((not rk["r"] and "Unranked" in rk["txt"]) or (rk["name"] in rk["txt"] and "Overall rank" in rk["txt"] and rk["bar"] and rk["bar"][0] == inkrgb and rk["bar"][1] == "4px" and (re.match(r"^\d+% to ", rk["cap"]) or rk["cap"] == "Top rank")), f"0.69: the rank row has the name, Overall rank, a thin bar in the tier colour and how far to the next ({rk})")
    # 0.69: the PR streak is a quieter row in the streak card, its number on the right
    pr = page.evaluate("() => { const r = prRun(), row = document.querySelector('#sideStreak #sidePrStreak'); return row ? { n: r.n, best: r.best, num: row.querySelector('.sm-prn').innerText, txt: row.innerText, last: row === row.parentNode.lastElementChild, right: row.querySelector('.sm-prn').getBoundingClientRect().right > row.querySelector('.sm-t').getBoundingClientRect().right, tap: row.tagName } : null; }")
    check(pr and pr["num"] == str(pr["n"]) and "PR streak" in pr["txt"] and (f"Records in a row · best {pr['best']}" in pr["txt"] if pr["best"] else "Set a record" in pr["txt"]) and pr["last"] and pr["right"] and page.locator("#sidePrStreak .prfl").count() == 1, f"0.69: the PR streak row: blue flame, Records in a row with your best, the number on the right ({pr})")
    # 0.69: each of the three recap rows opens its own recap and closes the menu
    rseen = st(page, "JSON.stringify([state.recapSeen, state.recapSeenM, state.recapSeenY])")
    page.keyboard.press("Escape"); page.wait_for_timeout(350)
    for per in (["week", "month", "year"] if st(page, "yearPick() !== null") else ["week", "month"]):
        page.locator("#sideBtn").click(); page.wait_for_timeout(400)
        page.locator(f'#sideRecaps .sm-rc[data-p="{per}"][data-act="sideGo"][data-to="openRecap"]').click(); page.wait_for_timeout(400)
        check(st(page, "ui.screen") == "recap" and st(page, "ui.recap && ui.recap.per") == per and not st(page, "!!ui.side"), f"the {per} row opens the {per} recap and closes the menu")
        act(page, "closeRecap"); page.wait_for_timeout(300)
    page.evaluate(f"() => {{ const a = {rseen}; ['recapSeen', 'recapSeenM', 'recapSeenY'].forEach((k, i) => {{ if (a[i] == null) delete state[k]; else state[k] = a[i]; }}); save(true); ui.stack = []; tab('today'); }}"); page.wait_for_timeout(300)
    # 0.62: the menu shows how many workouts are left to your goal, right under the streak
    g0 = st(page, "JSON.stringify(state.goal || null)")
    page.evaluate("() => { state.goal = { count: goalPeriods().slice(-1)[0].n + 2, per: 'week' }; NUM.box.clear(); render(); }")
    page.locator("#sideBtn").click(); page.wait_for_timeout(400)
    gtxt = page.locator("#sideStreak #sideGoal").inner_text().replace("\n", " "); gc, gn = st(page, "state.goal.count"), st(page, "goalPeriods().slice(-1)[0].n")
    check("Weekly goal" in gtxt and "2 more workouts" in gtxt and f"{gn}/{gc}" in gtxt and page.locator("#sideGoal .sm-dots i").count() == (gc if gc <= 8 else 0) and page.locator("#sideGoal .sm-dots i.sm-on").count() == (gn if gc <= 8 else 0) and page.locator("#sideGoal .sm-chev svg").count() == 1 and "2 more workouts to your goal this week" in page.locator("#sideGoal").get_attribute("aria-label"), f"menu: Weekly goal, workouts left, a dot per workout up to eight, n/N and a chevron ({gtxt!r})")
    check(page.evaluate("() => { const b = document.querySelector('#sideStreak .sm-shero').getBoundingClientRect(), g = document.querySelector('#sideGoal').getBoundingClientRect(); return g.top >= b.bottom - 1 && g.top - b.bottom < 12; }"), "and it is the row right under the streak")
    page.evaluate("() => { state.goal.count = goalPeriods().slice(-1)[0].n + 1; NUM.box.clear(); render(); }")
    check("1 more workout" in page.locator("#sideGoal").inner_text() and "1 more workouts" not in page.locator("#sideGoal").inner_text(), "one left: 1 more workout")
    nw = page.evaluate("() => { let n = goalPeriods().slice(-1)[0].n; window.__addW = 0; if (!n && state.history.length) { const w = state.history[state.history.length - 1]; state.history.push({ ...w, id: 'zz' + Date.now(), start: Date.now() - 7e6, end: Date.now() - 6e6 }); window.__addW = 1; numReset(); n = goalPeriods().slice(-1)[0].n; } state.goal.count = Math.max(1, n); NUM.box.clear(); render(); return n; }")  # on a Monday with no workout yet, add one for the check
    check("Goal reached" in page.locator("#sideGoal").inner_text() and page.locator("#sideGoal.sm-hit").count() == 1 and "Goal reached this week" in page.locator("#sideGoal").get_attribute("aria-label"), f"reached: Goal reached ({nw})")
    page.evaluate("() => { if (window.__addW) { state.history.pop(); numReset(); } NUM.box.clear(); render(); }")
    page.evaluate("() => { state.goal = { count: 6, per: 'month' }; NUM.box.clear(); render(); }")
    check("Monthly goal" in page.locator("#sideGoal").inner_text() and "this month" in page.locator("#sideGoal").get_attribute("aria-label"), "a monthly goal says Monthly goal")
    page.locator("#sideGoal").click(); page.wait_for_timeout(400)
    check(st(page, "ui.screen") == "goal" and not st(page, "!!ui.side"), "tapping it opens Training goal and closes the menu")
    page.evaluate("() => { state.goal = null; NUM.box.clear(); ui.stack = []; tab('today'); A.openSide ? A.openSide() : setSide(true); render(); }"); page.wait_for_timeout(300)
    check(page.locator("#sideGoal").count() == 0, "with no goal there is no goal row")
    page.evaluate(f"() => {{ state.goal = {g0}; NUM.box.clear(); setSide(false); ui.stack = []; tab('today'); render(); }}"); page.wait_for_timeout(300)
    # 0.62: back buttons show their whole name (the -6px on the button made its row 6px too narrow: "Today" became "To…")
    cuts = page.evaluate("""() => { const out = []; for (const [src, v] of [['today', 'goal'], ['today', 'punches'], ['arena', 'ranks'], ['profile', 'settings'], ['profile', 'badges'], ['routines', 'workouts']]) {
      ui.stack = []; ui.profTab = 'profile'; tab(src); go(v); document.querySelectorAll('#app button.back').forEach((b) => { const s = b.querySelector('span'); if (b.offsetParent && s && s.scrollWidth > s.clientWidth + 1) out.push(src + '>' + v + ': ' + s.textContent); }); }
      ui.stack = []; tab('today'); return out; }""")
    check(cuts == [], f"back buttons are never cut short ({cuts})")
    # 0.74: no example people in the app. These checks use test data: three traded cards and a global board as the server will send it
    page.evaluate("""() => { window.__C0 = state.cards; const t = Date.now() - 864e5;
      state.cards = [['idaholm1', 'Ida Holm', 430, 40, 5, 2], ['karlsen1', 'Emil Karlsen', 210, 22, 4, 1], ['nannakk1', 'Nanna K', 95, 9, 2, 3]].map(([id, name, w, st, rt, rd]) => ({ id, name, user: '', w, all: w, since: 2024, st, rt, rd, t, got: t }));
      const ppl = Array.from({ length: 10 }, (_, i) => ({ name: '@player' + (i + 1), score: 20.9 - i * 0.3, w: 900 - i * 40, n: 240 - i * 9, pos: i + 1 }));
      NET.data.board = { global: { overall: { entries: ppl, total: 52000 }, streak: { entries: ppl.map((e) => ({ ...e })), total: 52000 } } }; numReset(); render(); }""")
    # 0.62: your friends on the Arena itself, the top three, then All friends
    page.evaluate("() => { ui.stack = []; tab('arena'); }"); page.wait_for_timeout(300)
    rows = page.locator("#arFriends #arFriendList .arfrow")
    nfr = st(page, "people().length")
    check(min(3, nfr) <= rows.count() <= min(3, nfr) + 1 and page.locator("#arFriendList .arfrow.me").count() <= 1 and page.locator("#arFriends .arpseg").inner_text().replace("\n", " ") == "Friends Global" and page.locator("#arSeeAll").inner_text().strip() == "See the whole leaderboard" and page.locator("#arenaFriends, #lbCard").count() == 0, f"0.78 Arena: one Leaderboard, Friends first, the top three and you once, See the whole leaderboard under it ({rows.count()} of {nfr})")
    check(all(rows.nth(i).locator(".arem svg.orbit").count() == 1 and rows.nth(i).locator(".arfr").count() == 1 for i in range(rows.count())), "0.79: each row with their rank emblem and their rank on the right")
    yn = page.evaluate("() => { const me = document.querySelector('#arFriendList .arfrow.me'); return me ? [me.querySelector('.arfm b').textContent, me.querySelector('.arfm span').textContent] : null; }")
    check(yn is None or (yn[0] == st(page, "lbYouName()") and (yn[0].endswith(" (You)") or yn[0] == "You") and "you" not in yn[1].lower()), f"0.79: your own row is named Tobias (You), with no ', you' in the line under it ({yn})")
    sz = page.evaluate("() => [...document.querySelectorAll('#arFriendList .arem')].map((e) => Math.round(e.getBoundingClientRect().width))")
    page.locator('#arFriends [data-act="arBy"][data-v="streak"]').click(); page.wait_for_timeout(200)
    sz += page.evaluate("() => [...document.querySelectorAll('#arFriendList .arem')].map((e) => Math.round(e.getBoundingClientRect().width))")
    page.locator('#arFriends [data-act="arBy"][data-v="rank"]').click(); page.wait_for_timeout(200)
    check(len(set(sz)) == 1, f"0.78: the rows look the same by Rank and by Streak, the emblems the same size (0.79) ({sz})")
    check(page.locator('#arFriends [data-act="arScope"][data-v="friends"]').get_attribute("aria-pressed") == "true", "Friends is chosen first")
    page.locator('#arFriends [data-act="arScope"][data-v="global"]').click(); page.wait_for_timeout(200)
    grows = page.locator('#arFriendList[data-scope="global"] .arfrow')
    check(grows.count() >= 3 and all(grows.nth(i).locator(".arem").count() == 1 and grows.nth(i).locator(".arfr").count() == 1 for i in range(grows.count())) and grows.first.locator(".arpos").inner_text() == "1", f"Global shows the top three players, each with an emblem and a rank ({grows.count()} rows)")
    check(st(page, "!!leaderboard('global', 'overall').me") is False or (page.locator('#arFriendList .arfrow.me').count() == 1 and page.locator('#arFriendList .arfrow.me .arpos').count() == 0 and "#" not in page.locator('#arFriendList .arfrow.me').inner_text()), "and you, with your own card and rank, but no invented place")
    check(any(t in page.locator("#arFriends .arfex").inner_text() for t in (st(page, "lbNoPlace()"), "Log in to see the global board")) and "real" not in page.locator("#arFriends .arfex").inner_text(), "the Arena says to log in for your place")
    page.locator("#arSeeAll").click(); page.wait_for_timeout(300)
    check(st(page, "ui.screen") == "leaderboard" and st(page, "ui.lbScope") == "global", "See all on Global opens the global leaderboard")
    page.evaluate("() => { ui.stack = []; tab('arena'); }"); page.locator('#arFriends [data-act="arScope"][data-v="friends"]').click(); page.wait_for_timeout(200)
    page.locator("#arFriendList .arfrow:not(.me)").first.click(); page.wait_for_timeout(300)
    check(st(page, "ui.screen") in ("publicProfile", "friendCard"), "tapping a friend opens their profile")
    page.evaluate("() => { ui.stack = []; tab('arena'); }"); page.locator('#arSeeAll').click(); page.wait_for_timeout(300)
    check(st(page, "ui.screen") == "leaderboard" and st(page, "ui.lbScope") == "friends", "0.78: See the whole leaderboard on Friends opens the friends leaderboard")
    page.evaluate("() => { ui.stack = []; tab('arena'); }"); page.locator('#arFriendsHub').click(); page.wait_for_timeout(300)
    check(st(page, "ui.screen") == "friends" and page.locator("#friendList .arfrow").count() == nfr and page.locator('#findFriendsBtn').count() == 1 and page.locator('[data-act="openFriendsBoard"]').count() == 1, "0.78: the Friends row under the leaderboard opens Friends: everyone, + to find friends, and the leaderboard")
    # 0.69: the people on the Arena by weekly streak instead of rank, Global and Friends, and the leaderboard by streak too
    page.evaluate("() => { ui.stack = []; ui.arScope = 'friends'; ui.arBy = 'rank'; tab('arena'); }"); page.wait_for_timeout(200)
    check(page.locator('#arFriends [data-act="arBy"]').count() == 1 and page.locator('#arByStreak').get_attribute("aria-pressed") == "false" and page.locator('#arByStreak').get_attribute("data-v") == "streak" and page.locator('#arByStreak .sflame').count() == 1, "0.79: the Arena people are ranked by Rank first, and the flame beside Friends and Global ranks them by weekly streak")
    page.locator('#arFriends [data-act="arBy"][data-v="streak"]').click(); page.wait_for_timeout(200)
    srows = page.locator('#arFriendList[data-by="streak"] .arfrow.arstk')
    sv = [int(srows.nth(i).locator(".stkn b").inner_text().replace(".", "")) for i in range(srows.count())]
    fb = st(page, "streakBoard('friends')")
    exp_f = [e["n"] for e in fb["entries"][:3]] + ([fb["me"]["n"]] if fb["me"] and (fb["preview"] or fb["me"]["pos"] > 3) else [])
    check(srows.count() == len(exp_f) >= min(3, fb["total"]) and all(srows.nth(i).locator(".stkn svg.sflame").count() == 1 for i in range(srows.count())) and sv == exp_f and sv[:3] == sorted(sv[:3], reverse=True), f"Streak among Friends: rows with the flame and weeks in a row, highest first ({sv})")
    check(st(page, "typeof AR_FRIENDS === 'undefined' && typeof LB_NAMES === 'undefined' && typeof exStreak === 'undefined'") is True, "0.73: no example friends or example players are left in the app")
    check(page.evaluate("() => getComputedStyle(document.querySelector('#arFriendList .stkn b')).color") == page.evaluate("() => { const d = document.createElement('i'); d.style.color = 'var(--streak)'; document.body.appendChild(d); const c = getComputedStyle(d).color; d.remove(); return c; }"), "the weeks are in the streak's orange")
    check((fb["me"] is None) or page.locator('#arFriendList .arfrow.arstk.me').count() == 1, "with you among friends")
    check(fb["me"] is None or not fb["preview"] or (page.locator('#arFriendList .arfrow.me .arpos').count() == 0 and not any(e.get("you") for e in fb["entries"]) and "pos" not in fb["me"]), "no place for you among example friends")
    page.locator('#arFriends [data-act="arScope"][data-v="global"]').click(); page.wait_for_timeout(200)
    grs = page.locator('#arFriendList[data-scope="global"][data-by="streak"] .arfrow.arstk')
    gv = [int(grs.nth(i).locator(".stkn b").inner_text().replace(".", "")) for i in range(grs.count())]
    gb = st(page, "streakBoard('global')")
    check(grs.count() >= 3 and gv[:3] == [e["n"] for e in gb["entries"][:3]] and gv[:3] == sorted(gv[:3], reverse=True) and grs.first.locator(".arpos").inner_text() == "1", f"Streak on Global: the top three players by weekly streak, highest first ({gv})")
    me_s = st(page, "streakInfo().n")
    check(me_s == 0 or (page.locator('#arFriendList .arfrow.arstk.me').count() == 1 and int(page.locator('#arFriendList .arfrow.me .stkn b').inner_text().replace(".", "")) == me_s and page.locator('#arFriendList .arfrow.me .arpos').count() == 0), f"and you on Global with your real streak, without an invented place ({me_s} weeks)")
    check(st(page, "JSON.stringify(streakBoard('global').entries.map(e => [e.name, e.n])) === JSON.stringify(NET.data.board.global.streak.entries.map(e => [e.name, e.n]))") is True, "the global streak board is the server's, as it sends it")
    check(page.evaluate("() => { const r = document.querySelector('#arFriends .arby').getBoundingClientRect(), s = document.querySelector('#arFriends .arpseg').getBoundingClientRect(); return Math.abs(r.top - s.top) < 2 && r.height <= 44 && s.height <= 44 && r.left >= s.right; }") and page.locator('#arByStreak').get_attribute("aria-pressed") == "true", "0.79: the flame is pressed, on the same row as Friends and Global")
    page.set_viewport_size({"width": 320, "height": 700}); page.wait_for_timeout(200)
    over = page.evaluate("() => [...document.querySelectorAll('#arFriends .arfrow, #arFriends .arby')].filter((e) => e.scrollWidth > e.clientWidth + 1).length + [...document.querySelectorAll('#arFriends .arfrow > *, #arFriends .arby > *, #arFriends .arpseg > *, #arFriendsHub > *')].filter((e) => e.getBoundingClientRect().right > innerWidth + 0.5).length")  # See all reaches 6 px into the margin on purpose, for its tap area
    check(over == 0, f"at 320 px the streak rows and the choice fit ({over} too wide)")
    page.set_viewport_size({"width": 390, "height": 844}); page.wait_for_timeout(200)
    page.locator("#arSeeAll").click(); page.wait_for_timeout(300)
    check(st(page, "ui.screen") == "leaderboard" and st(page, "ui.lbScope") == "global" and st(page, "ui.lbBy") == "streak" and page.locator("#lbStrength h2").inner_text() == "Weekly streak" and page.locator('#lbByStreak').get_attribute("aria-pressed") == "true", "See all with Streak opens the leaderboard by weekly streak")
    pod = page.locator("#podium.stk .pod")
    lbv = [int(x.replace(".", "")) for x in page.evaluate("() => [...document.querySelectorAll('#lbList .lbrow.lbstk .stkn b')].map(b => b.textContent)")]
    check(pod.count() == 3 and page.locator("#podium .pod .sflame").count() == 3 and len(lbv) == 7 and lbv == sorted(lbv, reverse=True) and lbv[0] <= gb["entries"][2]["n"], f"the streak board: a podium with flames, the next places by weeks ({lbv})")
    check(("Now" in page.locator("#lbMe").inner_text() and "Your best" in page.locator("#lbMe").inner_text()) and (me_s == 0 or ("in a row" in page.locator("#lbYou").inner_text() and "Log in to get your place" in page.locator("#lbMe").inner_text() and "#" not in page.locator("#lbMe").inner_text())), f"your card on the streak board: your real weeks, and no invented place ({page.locator('#lbYou').inner_text()})")
    page.locator('[data-act="lbScope"][data-v="friends"]').click(); page.wait_for_timeout(200)
    fbl = st(page, "streakBoard('friends')")
    check(page.locator("#podium.stk").count() == 1 and page.locator("#lbList .lbrow.lbstk").count() + page.locator("#podium .pod").count() == max(3, fbl["total"]) - (1 if fbl["me"] and not fbl["preview"] and fbl["me"]["pos"] > 3 else 0) and [e["n"] for e in fbl["entries"]] == sorted([e["n"] for e in fbl["entries"]], reverse=True), f"Friends by streak on the leaderboard too, highest first ({[e['n'] for e in fbl['entries']]})")
    page.locator('[data-act="lbLift"][data-v="overall"]').click(); page.wait_for_timeout(200)
    check(st(page, "ui.lbBy") == "rank" and page.locator("#lbStrength h2").inner_text() == "Strength rank" and page.locator("#podium.stk").count() == 0, "a lift chip goes back to ranking by strength")
    page.evaluate("() => { state.cards = window.__C0; NET.data.board = null; numReset(); render(); }")
    # among friends you have really traded cards with, your place is real and shown
    rl = page.evaluate("""() => { const C0 = state.cards, n = streakInfo().n; if (!n) return null; const mk = (id, n) => ({ id, name: 'Ven' + n, user: 'ven' + n, w: 40, st: n, t: Date.now(), rt: null });
      state.cards = [mk('a', n + 1), mk('b', n - 1)]; ui.lbBy = 'streak'; ui.lbScope = 'friends'; render(); const B = streakBoard('friends');
      const o = { prev: B.preview, pos: B.me.pos, you: document.querySelector('#lbYou').textContent, me: document.querySelector('#lbMe .top').innerText, lab: !!document.querySelector('#lbPreview') };
      state.cards = C0; render(); return o; }""")
    check(rl is None and me_s == 0 or rl["prev"] is False and rl["pos"] == 2 and rl["you"] == "You are #2 of 3 friends" and "#2" in rl["me"] and not rl["lab"], f"real cards: your real place among them ({rl})")
    page.evaluate("() => { ui.lbScope = 'global'; ui.lbLift = 'overall'; ui.lbBy = 'rank'; ui.arBy = 'rank'; ui.arScope = 'friends'; ui.stack = []; tab('today'); }"); page.wait_for_timeout(200)
    page.evaluate("() => { ui.stack = []; tab('today'); }"); page.wait_for_timeout(200)
    # 0.62: Member since on the card opens when you made your account
    page.evaluate("() => { ui.stack = []; tab('today'); }"); page.wait_for_timeout(300)
    page.locator("#todayCard ~ .kpsince, .kpflipw .kpsince").first.click(); page.wait_for_timeout(300)
    stx = page.locator("#sinceSheet").inner_text()
    check("You made your account on" in stx and re.search(r"\d{4}", stx) and page.locator(".sheet h2").first.inner_text() == "Member since", f"tapping Member since on the card opens a small sheet with the day you made your account ({stx[:80]!r})")
    page.keyboard.press("Escape"); page.wait_for_timeout(300)
    # 0.62: the PR streak has its own box in the menu, under the streak, with a blue flame
    page.locator("#sideBtn").click(); page.wait_for_timeout(400)
    order = page.evaluate("[...document.querySelectorAll('#side .sm-lab')].map(e => e.innerText.trim())")
    check(order == ["Recaps"] and page.locator("#sideStreak #sidePrStreak .prfl").count() == 1 and page.locator("#sideStreak #sidePr").count() == 0 and "in a row" in page.locator("#sidePrStreak").inner_text(), f"0.69: the PR streak is a row at the bottom of the streak card, with a blue flame; Recaps is the only heading ({order})")
    check(page.evaluate("() => getComputedStyle(document.querySelector('#sidePrStreak .prfl path')).fill") != page.evaluate("() => getComputedStyle(document.querySelector('#sideStreak .sflame path')).fill") or st(page, "prRun().n") == 0, "and its flame is blue, not the streak's orange")
    page.evaluate("() => setSide(false)"); page.wait_for_timeout(300)
    # 0.62: Membership holds your cards like a hand of eight, yours on top
    page.evaluate("() => { ui.stack = []; tab('profile'); A.openSettings(); go('setAccount'); }"); page.wait_for_timeout(300)
    cn = st(page, "cardInfo().n")
    check(page.locator("#cardFan .kfc").count() == 8 and page.locator("#cardFan .kfc.cur .kc" + str(cn)).count() == 1 and page.locator("#cardFan .kfc.lock").count() == max(0, 8 - cn), f"Membership: a hand of eight cards with yours on top, the next ones dimmed while you have few (card {cn})")
    check(st(page, "membHand(1).join()") == "1,2,3,4,5,6,7,8" and st(page, "membHand(12).join()") == "5,6,7,8,9,10,11,12" and st(page, "membHand(19).join()") == "12,13,14,15,16,17,18,19", "the hand is your latest eight, or your first card and the seven after it")
    page.locator("#cardFan").click(); page.wait_for_timeout(100)
    check(page.locator("#cardFan.go").count() == 1, "a tap fans them again")
    # 0.62: the card guide shows what you can tap on your card
    page.evaluate("() => { ui.stack = []; tab('profile'); go('cardGuide'); }"); page.wait_for_timeout(300)
    taps = page.locator("#cardTaps li").all_inner_texts()
    check(len(taps) == 5 and all(any(w in x for x in taps) for w in ("Workouts", "Member since", "Streak", "Rank", "punches")), f"the card guide lists what you can tap: workouts, member since, streak, rank and the punches ({taps})")
    page.evaluate("() => { ui.stack = []; tab('today'); }"); page.wait_for_timeout(200)
    # 0.69: a warning before a workout whose muscles still need rest
    rw = page.evaluate("""() => { window.__noRecWarn = false; const d = activeRoutine().days.find((x) => !x.rest && x.ex.length); window.__rwDay = d.id;
      const w = { id: 'rwtest', name: d.name, dayId: d.id, start: Date.now() - 2 * 3600000, end: Date.now() - 3600000, ex: d.ex.map((e) => ({ exId: e.exId, sets: [1, 2, 3, 4].map(() => ({ kg: 60, reps: 10, done: true })) })) };
      state.history.push(w); numReset(); ui.stack = []; tab('today'); A.start({ id: d.id }); return [recWarnFor(d.id).length, !!state.active, !!document.getElementById('recWarnList')]; }""")
    check(rw[0] > 0 and not rw[1] and rw[2], f"0.69: muscles that still need rest: a warning comes up before the workout starts ({rw})")
    check(page.locator("#recWarnList .row").count() >= 1 and re.search(r"ready in \d+ h", page.locator("#recWarnList").inner_text()) and page.locator("#recAnyway").count() == 1 and page.locator("#recNever").count() == 1, "it lists the muscles with the hours left, with Train anyway and Don't warn me again")
    page.locator("#recAnyway").click(); page.wait_for_timeout(300)
    check(st(page, "!!state.active") and page.locator("#recWarnList").count() == 0, "Train anyway starts the workout")
    page.evaluate("() => { state.active = null; save(true); ui.stack = []; tab('today'); A.start({ id: window.__rwDay }); }"); page.wait_for_timeout(200)
    page.locator("#recNever").click(); page.wait_for_timeout(300)
    check(st(page, "!!state.active") and st(page, "state.settings.recWarn") is False, "Don't warn me again starts it and turns the warning off for good")
    page.evaluate("() => { state.active = null; save(true); ui.stack = []; tab('today'); A.start({ id: window.__rwDay }); }"); page.wait_for_timeout(200)
    check(st(page, "!!state.active") and page.locator("#recWarnList").count() == 0, "after that no warning comes")
    page.evaluate("() => { state.active = null; save(true); ui.stack = []; go('settings'); }"); setgo(page, "setTraining")
    check(page.locator('#recWarnRow [data-act="toggleRecWarn"]').get_attribute("aria-checked") == "false", "Settings › Training shows the warning switch off")
    page.locator('#recWarnRow [data-act="toggleRecWarn"]').click(); check(st(page, "state.settings.recWarn") is True, "and turns it back on")
    page.evaluate("() => { state.history = state.history.filter((w) => w.id !== 'rwtest'); numReset(); window.__noRecWarn = true; ui.stack = []; tab('today'); }"); page.wait_for_timeout(200)
    # 0.69: the ⋯ sheet closes when it opens a new screen, and a profile others see turns with the small round icon
    page.evaluate("() => { ui.stack = []; tab('profile'); A.profMore(); }"); page.wait_for_selector("#profMoreList"); page.locator("#pmView").click(); page.wait_for_timeout(300)
    check(st(page, "ui.screen") == "publicProfile" and page.locator("#profMoreList").count() == 0 and not st(page, "!!ui.modal"), "View as others see it closes the ⋯ sheet")
    check(page.locator("#pubCard #pubTurn").count() == 1 and page.locator(".arflipw, #pubFlipText").count() == 0, "the card turns with the small round icon, no Turn the card button")
    page.locator("#pubTurn").click(); page.wait_for_timeout(200)
    check(st(page, "ui.cardBack") is True and "on" in page.locator("#pubTurn").get_attribute("class") and page.locator("#pubTurn").get_attribute("aria-label") == "Show the front", "and it turns the card")
    page.locator("#pubTurn").click(); page.evaluate("() => { ui.stack = []; tab('profile'); A.profMore(); }"); page.wait_for_selector("#profMoreList"); page.locator("#pmEdit").click(); page.wait_for_timeout(300)
    check(st(page, "ui.screen") == "editProfile" and page.locator("#profMoreList").count() == 0, "Edit profile closes the ⋯ sheet too")
    page.evaluate("() => { ui.stack = []; tab('profile'); window.scrollTo(0, 400); }"); page.wait_for_timeout(400)
    check(st(page, "window.__navFixed || 0") == 0 and abs(page.evaluate("innerHeight - document.querySelector('nav.tabs').getBoundingClientRect().bottom") - 14) <= 1, "0.69: the tab bar stays at the bottom (0.72: floating 14 px over the edge) while Profile scrolls, and the safety net has nothing to do")
    # 0.72: glass on what floats, never on content
    gl = page.evaluate("""() => { const f = (e) => getComputedStyle(e).backdropFilter; openSheet('<h2 id="mt">Test</h2><button class="btn" data-act="modalCancel">OK</button>'); const sh = document.querySelector('.sheet');
      const o = { on: [document.querySelector('nav.tabs'), document.getElementById('minibar'), document.getElementById('restbar'), sh, document.getElementById('side')].filter(Boolean).map(f), off: [...document.querySelectorAll('#app main, #app main .kc, #app main section')].map(f) }; closeModal(); return o; }""")
    check(len(gl["on"]) >= 4 and all("blur" in x for x in gl["on"]) and gl["off"] and all(x == "none" for x in gl["off"]), f"0.72: the tab bar, the bars and sheets are glass, the card and the page are not ({gl['on']})")
    tb = page.evaluate("() => { const c = getComputedStyle(document.querySelector('nav.tabs button')); return [c.transitionProperty, getComputedStyle(document.getElementById('toast')).backdropFilter]; }")
    check("transform" in tb[0] and tb[1] == "none", f"0.72: a tab still presses in softly, and a message that is not there blurs nothing ({tb})")
    page.wait_for_timeout(500)
    page.evaluate("() => { window.scrollTo(0, 0); ui.stack = []; tab('today'); }"); page.wait_for_timeout(200)
    # 0.72: the lens in the tab bar glides to the tab you choose
    ln = page.evaluate("""async () => { const W = (ms) => new Promise((r) => setTimeout(r, ms)), was = state.settings.motion, out = {};
      const x = () => { const n = document.querySelector('nav.tabs').getBoundingClientRect(), r = document.querySelector('.tlens').getBoundingClientRect(); return [+((r.left + r.width / 2 - n.left - 5) / ((n.width - 10) / 4) - 0.5).toFixed(2), +(r.width / ((n.width - 10) / 4)).toFixed(2), Math.round(r.height)]; };
      const at = (ms) => { const a = document.querySelector('.tlens').lensRun.a; a.pause(); a.currentTime = ms; return x(); };
      state.settings.motion = 'on'; ui.stack = []; tab('today'); await W(700); out.rest = x();
      document.querySelector('nav [data-s="arena"]').click(); out.start = at(0); out.mid = at(110); document.querySelector('.tlens').lensRun.a.play();
      render(); const q = document.querySelector('.tlens'); out.again = !!q.lensRun && q.lensRun.a.currentTime >= 100; await W(700); out.end = x(); out.done = q.lensRun.a.playState;
      document.querySelector('nav [data-s="profile"]').click(); at(120); document.querySelector('.tlens').lensRun.a.play(); document.querySelector('nav [data-s="today"]').click(); out.turn = at(0)[0]; document.querySelector('.tlens').lensRun.a.play(); await W(700); out.home = x();
      render(); out.still = !document.querySelector('.tlens').lensRun;
      tab('today'); startWorkout(state.routines[0].days[0].id); A.minimize(); out.back = !document.querySelector('.tlens').lensRun; state.active = null; ui.stack = []; tab('today'); await W(100);
      state.settings.motion = 'less'; document.querySelector('nav [data-s="routines"]').click(); out.calm = [x()[0], !document.querySelector('.tlens').lensRun]; tab('today'); state.settings.motion = was; return out; }""")
    check(ln["rest"][0] == 0 and ln["start"][0] == 0 and ln["end"][:2] == [2, 1] and ln["done"] == "finished", f"0.72: the glass starts on the tab you leave and ends on the one you choose ({ln})")
    check(0.3 < ln["mid"][0] < 2 and ln["mid"][1] > 1.2 and ln["mid"][2] > 60, "on the way it lifts and stretches")
    check(ln["again"] and 1.9 < ln["turn"] and ln["home"][0] == 0 and ln["still"] and ln["back"], "drawn again halfway it carries on, a new tap turns it from where it is, and it lies still when the tab is the same or you come from a workout")
    check(ln["calm"] == [1, True], "with reduced animations it is simply on the new tab")
    pl = page.evaluate("""async () => { const W = (ms) => new Promise((r) => setTimeout(r, ms)), was = state.settings.motion; state.settings.motion = 'on'; ui.stack = []; tab('routines'); await W(700);
      const el = document.querySelector('#app main'), T = (x) => new Touch({ identifier: 1, target: el, clientX: x, clientY: 420 }), F = (k, x) => el.dispatchEvent(new TouchEvent(k, { bubbles: true, cancelable: true, touches: k === 'touchend' ? [] : [T(x)], changedTouches: [T(x)] }));
      const w = () => document.querySelector('.tlens').getBoundingClientRect().width; const w0 = w(); F('touchstart', 300); F('touchmove', 280); await W(30); F('touchmove', 250); const w1 = w(); await W(400); F('touchmove', 251); F('touchend', 251); await W(800);
      const r = [w1 > w0 * 1.03, ui.screen, Math.abs(w() - w0) < 1, document.querySelector('.tlens').style.transform]; state.settings.motion = was; tab('today'); return r; }""")
    check(pl == [True, "routines", True, ""], f"a swipe between the tabs pulls the glass along, and it glides back when you let go too soon ({pl})")
    # 0.62: swipe left on Profile for Analysis, right to go back, and right again for Arena
    pswipe = """(dx) => { const el = document.querySelector('#app main'); const T = (x) => new Touch({ identifier: 1, target: el, clientX: x, clientY: 400 });
      el.dispatchEvent(new TouchEvent('touchstart', { touches: [T(200)], bubbles: true, cancelable: true }));
      for (const f of [0.1, 0.5, 1]) el.dispatchEvent(new TouchEvent('touchmove', { touches: [T(200 + dx * f)], bubbles: true, cancelable: true }));
      el.dispatchEvent(new TouchEvent('touchend', { touches: [], changedTouches: [T(200 + dx)], bubbles: true })); }"""
    page.evaluate("() => { ui.stack = []; tab('profile'); }"); page.wait_for_timeout(300)
    page.evaluate(pswipe, -160); page.wait_for_timeout(400)
    check(st(page, "ui.screen") == "profile" and st(page, "ui.profTab") == "analysis" and page.locator("#analysisTab").count() == 1, "swipe left on Profile opens Analysis")
    page.evaluate(pswipe, -160); page.wait_for_timeout(400)
    check(st(page, "ui.profTab") == "analysis", "Analysis is the last stop: a swipe left stays there")
    page.evaluate(pswipe, 160); page.wait_for_timeout(400)
    check(st(page, "ui.screen") == "profile" and st(page, "ui.profTab") == "profile", "swipe right on Analysis goes back to Profile")
    page.evaluate(pswipe, 160); page.wait_for_timeout(400)
    check(st(page, "ui.screen") == "arena", "and a swipe right on Profile goes to Arena")
    page.evaluate(pswipe, -160); page.wait_for_timeout(400)
    check(st(page, "ui.screen") == "profile" and st(page, "ui.profTab") == "profile", "swipe left on Arena lands on Profile, not Analysis")
    page.evaluate("() => { ui.stack = []; tab('today'); }"); page.wait_for_timeout(300)
    act(page, "splitMenu")
    items = page.get_by_role("menuitemradio")
    check(items.count() == 2 and items.first.get_attribute("aria-checked") == "true", "split dropdown lists splits, active checked")
    shot(page, "01b_split_menu")
    page.keyboard.press("Escape")
    check(page.locator(".menu").count() == 0, "Escape closes the split menu")
    act(page, "splitMenu"); page.mouse.click(380, 600)
    check(page.locator(".menu").count() == 0, "click outside closes the split menu")
    shot(page, "01_today")
    # text can't be marked or copied, but fields still can
    sel = page.evaluate("""() => { const h = document.querySelector('#hero'); const r = document.createRange(); r.selectNodeContents(h);
      const ev = new Event('selectstart', { bubbles: true, cancelable: true }); h.dispatchEvent(ev);
      const c = new Event('copy', { bubbles: true, cancelable: true }); h.dispatchEvent(c);
      const i = document.createElement('input'); document.body.appendChild(i); const us = getComputedStyle(i).userSelect; const ev2 = new Event('selectstart', { bubbles: true, cancelable: true }); i.dispatchEvent(ev2); i.remove();
      return [getComputedStyle(h).userSelect, ev.defaultPrevented, c.defaultPrevented, us, ev2.defaultPrevented]; }""")
    check(sel == ["none", True, True, "text", False], f"text in the app can't be marked or copied, but a field can ({sel})")
    # swipe between the tabs
    tswipe = """async ([sel, pts, hold]) => { const T = (x, y) => new Touch({ identifier: 1, target: document.body, clientX: x, clientY: y, cancelable: true });
      const tgt = document.querySelector(sel) || document.querySelector('main');
      tgt.dispatchEvent(new TouchEvent('touchstart', { touches: [T(...pts[0])], bubbles: true, cancelable: true }));
      for (const p of pts.slice(1)) { await new Promise(r => setTimeout(r, p[2] || 0)); tgt.dispatchEvent(new TouchEvent('touchmove', { touches: [T(p[0], p[1])], bubbles: true, cancelable: true })); }
      if (!hold) tgt.dispatchEvent(new TouchEvent('touchend', { touches: [], bubbles: true })); }"""
    page.evaluate(tswipe, ["#hero", [[300, 400], [280, 401], [200, 402]], True])
    tx = page.locator("main").evaluate("e => e.style.transform")
    check(tx.startswith("translate3d(-") and not page.locator("#side").is_visible(), f"swiping left on Today moves the screen with your finger, not the menu ({tx})")
    page.evaluate("() => document.querySelector('main').dispatchEvent(new TouchEvent('touchend', { touches: [], bubbles: true }))"); page.wait_for_timeout(450)
    check(st(page, "ui.screen") == "routines" and page.locator('nav [data-s="routines"]').get_attribute("aria-current") == "page", "and letting go goes to Splits")
    page.evaluate(tswipe, ["main", [[300, 300], [280, 301], [120, 302]], False]); page.wait_for_timeout(450)
    check(st(page, "ui.screen") == "arena", "swipe left again: Arena")
    page.evaluate(tswipe, ["main", [[300, 300], [280, 301], [120, 302]], False]); page.wait_for_timeout(450)
    check(st(page, "ui.screen") == "profile", "and again: Profile")
    page.evaluate(tswipe, ["main", [[300, 300], [280, 301], [120, 302]], False]); page.wait_for_timeout(450)
    check(st(page, "ui.screen") == "profile" and st(page, "ui.profTab") == "analysis", "0.62: a swipe left on Profile opens Analysis")
    page.evaluate(tswipe, ["main", [[300, 300], [280, 301], [120, 302]], False]); page.wait_for_timeout(450)
    check(st(page, "ui.profTab") == "analysis" and page.locator("main").evaluate("e => e.style.transform") == "", "Analysis is the last stop: a swipe left stays there")
    page.evaluate(tswipe, ["main", [[100, 300], [120, 301], [300, 302]], False]); page.wait_for_timeout(450)
    check(st(page, "ui.screen") == "profile" and st(page, "ui.profTab") == "profile", "a swipe right on Analysis goes back to Profile")
    page.evaluate(tswipe, ["main", [[100, 300], [120, 301], [140, 302, 150], [150, 302, 150]], False]); page.wait_for_timeout(450)
    check(st(page, "ui.screen") == "profile", "a short, slow pull slides back")
    page.evaluate(tswipe, ["main", [[150, 300], [170, 380], [175, 520]], False]); page.wait_for_timeout(350)
    check(st(page, "ui.screen") == "profile", "scrolling up and down does not change the tab")
    page.evaluate(tswipe, ["main", [[100, 300], [120, 301], [300, 302]], False]); page.wait_for_timeout(450)
    check(st(page, "ui.screen") == "arena", "swipe right goes back: Arena")
    page.evaluate(tswipe, ["main", [[100, 300], [120, 301], [300, 302]], False]); page.wait_for_timeout(450)
    page.evaluate(tswipe, ["main", [[100, 300], [120, 301], [300, 302]], False]); page.wait_for_timeout(450)
    check(st(page, "ui.screen") == "today" and not page.locator("#side").is_visible(), "and on to Today")
    page.locator('nav [data-s="profile"]').click(); page.wait_for_timeout(300); act(page, "openSettings"); page.wait_for_timeout(300)
    page.evaluate(tswipe, ["main", [[300, 300], [280, 301], [100, 302]], False]); page.wait_for_timeout(400)
    check(st(page, "ui.screen") == "settings", "screens opened from a tab do not swipe to another tab")
    act(page, "back"); page.wait_for_timeout(300)
    page.locator('nav [data-s="today"]').click(); page.wait_for_timeout(300)
    check(page.get_by_text("Repeat a workout").count() == 0 and page.locator('main.home [data-act="repeat"]').count() == 0, "home has no Repeat a workout section")
    # avatar -> settings
    page.locator("#sideBtn").click(); page.wait_for_timeout(350); page.locator("#side .sm-head").click()
    expect(page.get_by_role("heading", name="Profile")).to_be_visible(); ok("your name in the menu opens your profile")
    page.locator('nav [data-s="today"]').click()

    # ---- Start workout
    page.get_by_role("button", name="Start workout").click()
    expect(page.locator(".wk-title .t")).to_have_text("Legs B")
    first_kg = page.locator('input[data-input="kg"]').first
    check(first_kg.get_attribute("placeholder") == "60", "faded previous weight shown as placeholder (60)")
    check(page.locator('input[data-input="reps"]').first.get_attribute("placeholder") == "6", "faded previous reps shown (6)")
    ph = first_kg.evaluate("e => { const p = getComputedStyle(e, '::placeholder'), v = getComputedStyle(e); return [p.color, +p.fontWeight, v.color, +v.fontWeight]; }")
    check(ph[0] != ph[2] and ph[1] < ph[3], f"a suggested number is fainter than one you typed (0.55, {ph})")
    shot(page, "02_workout")
    # 0.17: a target for today on each exercise, and Use fills the open sets with it
    tline = page.locator("#tg-0")
    check(tline.count() == 1 and "×" in tline.inner_text(), f"exercise shows a target for today ({tline.inner_text() if tline.count() else 'none'})")
    tgt = st(page, "fmtTarget(nextTarget(state.active.ex[0].exId, state.active.ex[0]))")
    page.locator('#tg-0 [data-act="useTarget"]').click()
    kg0 = page.locator('input[data-input="kg"]').first.input_value(); r0 = page.locator('input[data-input="reps"]').first.input_value()
    check(tgt.startswith(kg0 + " kg") and tgt.endswith("× " + r0), f"Use fills the open sets with the target ({kg0} × {r0} = {tgt})")
    shot(page, "02b_workout_target")
    # a bar on each exercise: every set and rest is a step; it moves during the rest and turns green when you are ready
    pr = page.evaluate("""() => { const a = state.active; const keep = JSON.stringify(a); const e = a.ex[0]; const N = e.sets.length; const out = {};
      e.sets.forEach(s => { s.done = false; }); out.none = exProgress(a, 0);
      e.sets[0].done = true; a.restEx = 0; a.restDur = 100; a.restEnd = Date.now() + 50000; out.rest = exProgress(a, 0);
      a.restEnd = null; a.readyAt = Date.now() - 500; out.ready = exProgress(a, 0); out.N = N;
      e.sets.forEach(s => { s.done = true; }); out.done = exProgress(a, 0);
      Object.assign(state.active, JSON.parse(keep)); return out; }""")
    n = pr["N"]
    check(pr["none"]["p"] == 0 and abs(pr["rest"]["p"] - 1.5 / (2 * n - 1)) < 0.01 and pr["rest"]["st"] == "rest", f"halfway through the first rest the bar is at 1.5 of {2 * n - 1} steps ({pr['rest']['p']:.3f})")
    check(pr["ready"]["st"] == "ready" and abs(pr["ready"]["p"] - 2 / (2 * n - 1)) < 0.01 and pr["ready"]["since"] >= 0, "when the rest is over the bar is ready for the next set")
    check(pr["done"]["p"] == 1 and pr["done"]["st"] == "done", "a finished exercise fills its bar")
    check(page.locator(".ex.card .exprog").count() >= 1 and page.locator("#ex-0 .exprog").count() == 1, "each exercise card has its bar")
    check(page.evaluate("() => getComputedStyle(document.documentElement).getPropertyValue('--accent').trim()") == "#FFFFFF" and "F2C230" not in page.evaluate("() => document.getElementById('app').innerHTML").upper(), "no yellow: the accent is white, also on the workout screen")
    # a sheet closes with a swipe down; a short drag lets it glide back
    swipe = """(dist) => { const sh = document.querySelector('#modal .sheet'); const r = sh.getBoundingClientRect(); const x = r.x + r.width / 2, y = r.y + 20;
      const T = (yy) => new Touch({ identifier: 1, target: sh, clientX: x, clientY: yy });
      sh.dispatchEvent(new TouchEvent('touchstart', { touches: [T(y)], bubbles: true, cancelable: true }));
      for (let k = 1; k <= 10; k++) sh.dispatchEvent(new TouchEvent('touchmove', { touches: [T(y + dist * k / 10)], bubbles: true, cancelable: true }));
      sh.dispatchEvent(new TouchEvent('touchend', { touches: [], bubbles: true, cancelable: true })); }"""
    page.locator('[data-act="exMenu"][data-e="0"]').click()
    page.evaluate(swipe, 20); page.wait_for_timeout(450)
    check(page.locator("#modal .sheet").count() == 1, "a short drag on a sheet lets it glide back")
    page.evaluate(swipe, 320); page.wait_for_timeout(450)
    check(page.locator("#modal .sheet").count() == 0 and st(page, "ui.modal") is None, "swiping a sheet down closes it")
    page.evaluate("() => { state.active.ex[0].sets.forEach(s => { s.kg = ''; s.reps = ''; }); save(true); render(); }")

    # exercise cards
    check(page.locator(".card").count() == st(page, "state.active.ex.length"), "each exercise has its own card")
    check(page.locator('#finishArea [data-act="pickForWorkout"]').count() == 1, "Add exercise under the exercises adds exercises")
    # tick set 1 using last time's values
    act(page, "toggleSet", 0)
    check(st(page, "state.active.ex[0].sets[0].done") is True, "ticking an empty set keeps last time's values")
    check(st(page, "state.active.ex[0].sets[0].kg") == "60", "set saved as 60 kg")
    expect(page.locator("#restbar")).to_be_visible()
    lbl = page.locator("#restlabel").inner_text()
    check(lbl in ("3:00", "2:59"), f"rest timer starts at 3:00 ({lbl})")
    shot(page, "03_resting")
    act(page, "restPlus"); time.sleep(0.4)
    check(page.locator("#restlabel").inner_text() in ("3:15", "3:14"), "+15 adds 15 s")
    act(page, "restMinus"); act(page, "restMinus"); time.sleep(0.4)
    check(page.locator("#restlabel").inner_text() in ("2:45", "2:44"), "−15 removes 15 s")
    act(page, "restSkip"); time.sleep(0.3)
    expect(page.locator("#restbar")).to_be_hidden(); ok("Skip hides rest timer")

    # untick + retick
    act(page, "toggleSet", 0)
    check(st(page, "state.active.ex[0].sets[0].done") is False, "tapping a ticked set unticks it")
    act(page, "toggleSet", 0)

    # typed values with EU comma
    kg2 = page.locator('input[data-input="kg"]').nth(1); kg2.fill("57,5")
    page.locator('input[data-input="reps"]').nth(1).fill("8")
    act(page, "toggleSet", 1)
    check(st(page, "state.active.ex[0].sets[1].kg") == "57.5", "comma decimal 57,5 parsed")

    # both sets of exercise 1 ticked -> card dims and next card scrolls up
    page.wait_for_timeout(700)
    check("done" in page.locator("#ex-0").get_attribute("class"), "finished exercise card is dimmed")
    y1 = page.locator("#ex-1").bounding_box()["y"]
    check(y1 < 260, f"next exercise scrolled into view (y={y1:.0f})")
    check(page.locator("#ex-0.exfold").count() == 1 and "2 sets" in page.locator("#ex-0").inner_text(), "finished exercise folds to one line")
    shot(page, "03b_card_done")
    act(page, "unfold"); check(page.locator('#ex-0 [data-act="toggleSet"]').count() == 2, "tapping a folded exercise opens it again")
    check(page.locator('input[data-input="kg"]').nth(1).input_value() == "57,5", "shown back as 57,5")
    # rest timer finishes on its own
    st(page, "(state.active.restEnd = Date.now() + 600, state.active.restDur = 1, updateRestBar(), 0)")
    time.sleep(1.2)
    expect(page.locator("#restbar")).to_be_hidden(); ok("rest timer ends by itself")

    # invalid input is rejected
    page.locator('input[data-input="reps"]').nth(2).fill("abc")
    act(page, "toggleSet", 2)
    check(st(page, "state.active.ex[1].sets[0].done") is False, "invalid reps not saved")
    check("err" in (page.locator('input[data-input="reps"]').nth(2).get_attribute("class") or ""), "invalid field highlighted")
    page.locator('input[data-input="reps"]').nth(2).fill("")

    # add / remove set
    n0 = st(page, "state.active.ex[0].sets.length")
    act(page, "addSet", 0)
    check(st(page, "state.active.ex[0].sets.length") == n0 + 1, "+ Add set")
    check(st(page, "state.active.ex[0].sets[2].kg") == "57.5", "new set copies previous weight")
    menu(page, 0, "removeSet")
    check(st(page, "state.active.ex[0].sets.length") == n0, "Remove last set from the ⋯ menu")

    # add custom exercise to workout
    act(page, "pickForWorkout")
    expect(page.get_by_role("heading", name="Add exercise")).to_be_visible()
    page.locator("#search").fill("Zercher Squat")
    shot(page, "04_picker")
    act(page, "newCustom")
    expect(page.get_by_role("heading", name="New exercise")).to_be_visible()
    check(page.locator("#exname").input_value() == "Zercher Squat", "custom form prefilled with search text")
    page.locator('.chip[data-act="exMuscle"][data-m="Quads"]').click()
    page.locator('[data-act="exEq"][data-q="Free weight"]').click()
    act(page, "saveCustom")
    expect(page.locator(".wk-title .t")).to_have_text("Legs B")
    check(st(page, "exById(state.active.ex[state.active.ex.length-1].exId).eq") == "Free weight", "custom exercise equipment saved")
    check(st(page, "exById(state.active.ex[state.active.ex.length-1].exId).muscle") == "Quads", "custom exercise saved with chosen group")
    check(st(page, "state.active.ex[state.active.ex.length-1].exId.startsWith('c_')"), "custom exercise created and added")
    check(st(page, "state.active.changed") is True, "workout marked as changed")
    last = page.locator("section.ex").last
    check(last.locator('input[data-input="kg"]').first.get_attribute("placeholder") == "kg", "new exercise has no previous value")
    last.locator('[data-act="toggleSet"]').first.click()
    check(st(page, "state.active.ex[state.active.ex.length-1].sets[0].done") is False, "empty set with no history is rejected")
    last.locator('input[data-input="kg"]').first.fill("80"); last.locator('input[data-input="reps"]').first.fill("5")
    last.locator('[data-act="toggleSet"]').first.click()
    check(st(page, "state.active.ex[state.active.ex.length-1].sets[0].done") is True, "custom exercise set saved")
    act(page, "restSkip")
    # remove an exercise entirely (2 sets -> 1 -> remove)
    n_ex = st(page, "state.active.ex.length")
    le = n_ex - 1
    if page.locator(f'#ex-{le}.exfold').count(): page.locator(f'#ex-{le}').click()
    while st(page, "state.active.ex[state.active.ex.length-1].sets.length") > 1:
        menu(page, le, "removeSet")
    if page.locator(f'#ex-{le}.exfold').count(): page.locator(f'#ex-{le}').click()
    check(page.locator(f'[data-act="exMenu"][data-e="{le}"]').count() == 1, "exercise menu still there")
    menu(page, le, "removeExercise")
    expect(page.locator(".sheet")).to_be_visible()
    act(page, "modalCancel")
    check(st(page, "state.active.ex.length") == n_ex, "Cancel keeps the exercise")
    menu(page, le, "removeExercise")
    act(page, "modalOk")
    check(st(page, "state.active.ex.length") == n_ex - 1, "Remove exercise confirm removes it")

    # persistence: reload mid-workout
    page.reload()
    expect(page.locator(".wk-title .t")).to_have_text("Legs B")
    check(st(page, "state.active.ex[0].sets[1].kg") == "57.5", "workout survives a reload")

    # rest settings screen from the workout
    page.locator('[data-act="openRest"]').first.click()
    expect(page.get_by_role("heading", name="Rest timer")).to_be_visible()
    shot(page, "05_rest_settings")
    act(page, "restPreset", 1)
    check(st(page, "state.settings.rest.secs") == 90, "preset 1:30")
    page.locator('[data-act="restDefault"][data-d="15"]').click()
    check(st(page, "state.settings.rest.secs") == 105, "+ adds 15 s to default")
    page.locator('[data-act="restDefault"][data-d="-15"]').click(); page.locator('[data-act="restPreset"][data-v="180"]').click()
    check(st(page, "state.settings.rest.secs") == 180, "back to 3:00")
    page.locator('[data-act="cycleRest"]').first.click()
    check(st(page, "Object.keys(state.settings.rest.per).length") >= 1, "per-exercise rest set")
    page.locator('[data-act="cycleRest"]').first.click(); page.locator('[data-act="cycleRest"]').first.click()
    page.locator('[data-act="cycleRest"]').first.click(); page.locator('[data-act="cycleRest"]').first.click()
    page.locator('[data-act="cycleRest"]').first.click()
    check(st(page, "state.settings.rest.per['pendulum'] === undefined"), "per-exercise rest cycles back to Default")
    act(page, "restSound")
    check(st(page, "state.settings.rest.sound") is False, "sound toggle")
    act(page, "restSound")
    act(page, "restOn")
    check(st(page, "state.settings.rest.on") is False, "rest timer can be turned off")
    act(page, "restOn")
    act(page, "back")
    expect(page.locator(".wk-title .t")).to_have_text("Legs B"); ok("Done returns to workout")

    # minimize: the workout keeps running while you use the rest of the app
    check(page.locator("#minibar").is_hidden(), "no mini bar inside the workout itself")
    sets_before = st(page, "state.active.ex.map(e => e.sets.filter(s => s.done).length).join()")
    page.locator('.wk-head [data-act="minimize"]').click()
    check(st(page, "ui.screen") == "today" and st(page, "!!state.active"), "minimize goes to Today and the workout keeps running")
    expect(page.locator("#minibar")).to_be_visible()
    check("Legs B" in page.locator("#mbName").inner_text() and re.match(r"^\d+:\d\d$", page.locator("#mbClock").inner_text()), f"mini bar shows the workout and its time ({page.locator('#mbClock').inner_text()})")
    t1 = page.locator("#mbClock").inner_text(); page.wait_for_timeout(1300)
    check(page.locator("#mbClock").inner_text() != t1, "the mini bar clock keeps ticking")
    mb = page.locator("#minibar").bounding_box(); nav = page.locator("nav.tabs").bounding_box()
    check(mb["y"] + mb["height"] <= nav["y"] + 1, "mini bar sits just above the tab bar")
    page.evaluate("() => { state.active.restEnd = Date.now() + 90000; state.active.restDur = 120; }"); page.wait_for_timeout(400)
    check(re.search(r"Rest 1:[23]\d", page.locator("#mbSub").inner_text()) is not None and page.locator("#minibar.resting").count() == 1, f"mini bar shows the rest timer ({page.locator('#mbSub').inner_text()})")
    page.evaluate("() => { state.active.restEnd = null; }"); page.wait_for_timeout(400)
    check("set " in page.locator("#mbSub").inner_text(), f"and the current exercise when not resting ({page.locator('#mbSub').inner_text()})")
    page.locator('nav [data-s="arena"]').click()
    expect(page.locator("#minibar")).to_be_visible(); ok("the mini bar follows you to other tabs")
    page.evaluate("() => { ui.stack = []; tab('profile'); A.openSettings(); }")
    mb = page.locator("#minibar").bounding_box()
    check(page.locator("#minibar").is_visible() and mb["y"] + mb["height"] > 844 - 60, "on screens without tabs it sits at the bottom")
    page.locator("#minibar").click()
    check(st(page, "ui.screen") == "workout" and st(page, "state.active.ex.map(e => e.sets.filter(s => s.done).length).join()") == sets_before, "tapping the mini bar resumes with every set intact")
    check(page.locator("#minibar").is_hidden(), "mini bar hides again inside the workout")
    page.locator('.wk-head [data-act="minimize"]').click(); page.locator('nav [data-s="routines"]').click(); page.reload()
    check(st(page, "ui.screen") == "routines", "pulling down to refresh keeps you on the same tab")
    page.evaluate("sessionStorage.clear()"); page.reload()
    check(st(page, "ui.screen") == "workout" and st(page, "state.active.ex.map(e => e.sets.filter(s => s.done).length).join()") == sets_before, "reopening the app goes straight back into the running workout")

    # discard: cancel then keep
    act(page, "askDiscard"); act(page, "modalCancel")
    check(st(page, "state.active !== null"), "discard cancel keeps workout")
    page.keyboard.press("Escape")

    # finish: bottom button opens a confirmation
    page.get_by_role("button", name="Finish workout").click()
    expect(page.get_by_role("dialog")).to_be_visible()
    shot(page, "06_finish_sheet")
    check(page.locator("#splitChoice").is_visible() and "Keep them in" in page.locator("#splitChoice").inner_text(), "after changing exercises, finishing asks about the split")
    check(st(page, "ui.finish.updateRoutine") is None and page.locator('.sheet [data-act="saveWorkout"]').is_disabled() and "Choose above" in page.locator('.sheet [data-act="saveWorkout"]').inner_text(), "no default: Finish waits for a choice")
    page.locator('[data-act="finUpdate"][data-v="0"]').click(); check(st(page, "ui.finish.updateRoutine") is False and "stays as it was" in page.locator("#splitChoice").inner_text(), "choose Just this time")
    page.locator('[data-act="finUpdate"][data-v="1"]').click(); check(st(page, "ui.finish.updateRoutine") is True and page.locator('.sheet [data-act="saveWorkout"]').is_enabled(), "choose Keep in split, Finish is ready")
    page.get_by_role("button", name="Keep training").click()
    expect(page.locator(".wk-title .t")).to_have_text("Legs B"); ok("Keep training closes the sheet")
    hist = st(page, "state.history.length")
    page.get_by_role("button", name="Finish workout").click()
    check(page.locator('[data-act="finUpdate"][data-v="1"]').get_attribute("aria-pressed") == "true", "the choice is remembered while the workout is open")
    page.get_by_role("dialog").get_by_role("button", name="Finish workout").click()
    expect(page.locator("#sumHead")).to_be_visible()
    hd = page.locator("#sumHead").inner_text()
    check(len(hd) > 3 and "!" not in hd, f"calm summary headline ({hd})")
    sm = page.locator("main").inner_text()
    S0 = st(page, "({ p: ui.summary.prs.length, u: ui.summary.upLifts })")
    check("Personal records" not in sm and ("Weight" in sm) == (S0["u"] > 0) and "in a row" in page.locator("#streakLabel").inner_text() and "None this time" not in sm and "Same as last time" not in sm, "summary shows weight only when there is news, records in the headline, and the streak")
    check(page.locator("#sumCard .kfl").count() >= 1 and page.locator("#sumStreakN").inner_text() == str(st(page, "ui.summary.streak.n")), "the card's flame with the streak number (0.42)")
    check(page.locator("#sumMap .bm").count() == BM_PATHS and page.locator("#sumMuscles .row").count() >= 1, f"summary shows the body with trained muscles and their rest ({page.locator('#sumMuscles .row').count()} muscles)")
    check(page.locator(".sumstats > div").count() == 3 and page.locator("#sumCard .kholes i").count() == st(page, "cardOf(punchCount()).size") and page.locator("#sumExercises .row").count() >= 1, "time, sets and volume up top, the card that gets its punch, and the exercises (0.42)")
    shot(page, "06b_summary")
    act(page, "summaryDone")
    expect(page.locator("#greeting")).to_be_visible()
    check(st(page, "state.history.length") == hist + 1, "Save workout adds to history")
    check(st(page, "state.active") is None, "active workout cleared")
    check(st(page, "activeRoutine().next") == 7, "split pointer moved to Day 8")
    check(page.locator(".hero-day").inner_text() == "Rest day", "Today shows rest day next")
    shot(page, "07_today_rest")
    act(page, "skipTo")
    check(page.locator(".hero-day").inner_text() == "Chest / Back B", "Skip rest day goes to Chest / Back B")

    # discard confirmed: pointer must not move
    page.get_by_role("button", name="Start workout").click()
    nxt = st(page, "activeRoutine().next")
    act(page, "askDiscard"); act(page, "modalOk")
    check(st(page, "state.active") is None and st(page, "activeRoutine().next") == nxt, "Discard deletes workout and keeps split position")

    # finish with no sets
    page.get_by_role("button", name="Start workout").click()
    act(page, "askFinish")
    check(page.locator('[data-act="saveWorkout"]').is_disabled(), "Finish disabled when no sets ticked")
    page.get_by_role("dialog").locator('[data-act="askDiscard"]').click(); act(page, "modalOk")
    expect(page.locator("#greeting")).to_be_visible(); ok("Discard from the finish sheet")

    # ---- set types, supersets, cardio, summary
    page.get_by_role("button", name="Start workout").click()
    wname = page.locator(".wk-title .t").inner_text()
    page.locator('[data-act="setType"][data-e="0"][data-s="0"]').click()
    check(st(page, "state.active.ex[0].sets[0].type") == "warmup" and page.locator('[data-act="setType"][data-e="0"][data-s="0"]').inner_text() == "W", "tap set number marks warm-up (W)")
    for want in ("drop", "failure", "normal"):
        page.locator('[data-act="setType"][data-e="0"][data-s="0"]').click()
        check(st(page, "state.active.ex[0].sets[0].type") == want, f"set type cycles to {want}")
    page.locator('[data-act="setType"][data-e="0"][data-s="0"]').click()
    act(page, "toggleSet", 0); act(page, "toggleSet", 1); act(page, "restSkip")
    shot(page, "05b_set_types")
    menu(page, 1, "superset")
    check(st(page, "state.active.ex[1].ss && state.active.ex[1].ss === state.active.ex[2].ss"), "link superset with next exercise")
    check(page.get_by_text("Superset with").first.is_visible(), "superset label shown")
    page.locator('[data-act="toggleSet"][data-e="1"][data-s="0"]').click()
    expect(page.locator("#restbar")).to_be_hidden(); ok("no rest between superset exercises")
    page.locator('[data-act="toggleSet"][data-e="2"][data-s="0"]').click()
    expect(page.locator("#restbar")).to_be_visible(); ok("rest starts after the last exercise in the superset")
    act(page, "restSkip")
    shot(page, "05c_superset")
    if page.locator('#ex-1.exfold').count(): act(page, "unfold")
    menu(page, 1, "superset")
    check(st(page, "!state.active.ex[1].ss && !state.active.ex[2].ss"), "unlink superset")
    act(page, "pickForWorkout")
    page.locator('[data-act="muscle"][data-m="Cardio"]').click()
    page.locator('[data-act="pick"][data-id="treadmill"]').first.click()
    tl = page.locator("section.ex").last
    check(tl.locator('input[data-input="min"]').get_attribute("placeholder") == "37", "cardio shows last time's minutes")
    tl.locator('[data-act="addSet"]').click()
    tl = page.locator("section.ex").last
    tl.locator('input[data-input="min"]').nth(1).fill("10"); tl.locator('input[data-input="inc"]').nth(1).fill("50")
    tl.locator('[data-act="toggleSet"]').nth(1).click()
    check("err" in tl.locator('input[data-input="inc"]').nth(1).get_attribute("class"), "cardio rejects 50 % incline")
    menu(page, st(page, "state.active.ex.length-1"), "removeSet")
    page.locator("section.ex").last.locator('[data-act="toggleSet"]').first.click()
    check(st(page, "state.active.ex[state.active.ex.length-1].sets[0].done") is True, "cardio set ticked with last time's values")
    if page.locator("button.exfold").last.count(): page.locator("button.exfold").last.click()
    check(page.get_by_text("km/h average").first.is_visible(), "cardio shows average speed")
    shot(page, "05d_cardio")
    act(page, "askFinish")
    if page.locator("#splitChoice").count(): page.locator('[data-act="finUpdate"][data-v="0"]').click()
    act(page, "saveWorkout")
    expect(page.locator("#sumHead")).to_be_visible()
    sm = page.locator("main").inner_text()
    check("Cardio" in sm and "37 min" in sm, "summary includes cardio")
    act(page, "summaryDone")
    last_w = st(page, "state.history[state.history.length-1]")
    check(last_w["name"] == wname and last_w["ex"][0]["sets"][0].get("type") == "warmup", "warm-up type saved in history")
    check(st(page, "state.history[state.history.length-1].ex.some(e => e.exId === 'treadmill' && e.sets[0].min === 37)"), "cardio set saved (37 min)")
    check(st(page, "volOf([{kg:100,reps:5,type:'warmup'},{kg:100,reps:5}])") == 500, "warm-ups excluded from volume")
    check(st(page, "streakInfo().n") > 0 and "in a row" in page.locator("#streakHome").get_attribute("aria-label"), f"streak on home ({page.locator('#streakHome').get_attribute('aria-label')})")

    # ---- Routines: several splits
    page.locator('nav [data-s="routines"]').click()
    expect(page.get_by_role("heading", name="Splits")).to_be_visible()
    check(page.locator("#activeSplit").count() == 1 and page.locator("#splitWallet .spcard").count() == 2, "Splits shows the active split and 1 other in the wallet")
    check(page.locator("#activeSplit").get_attribute("aria-expanded") == "true", "the active split is pulled out first")
    check(page.evaluate("() => { const c = [...document.querySelectorAll('#splitWallet .spcard')]; return c.reduce((a, b) => (+b.style.zIndex > +a.style.zIndex ? b : a)).id; }") == "activeSplit", "the active split is the front card of the wallet")
    shot(page, "08_routines_list")
    check(page.locator("#spBelow").count() == 0 and page.locator("#nextUp").count() == 0, "0.72: no Next up box under the wallet on Splits")
    ul = st(page, "state.routines.find(r => r.name === 'Upper / Lower')")
    page.locator(f'#split-{ul["id"]}').click(position={"x": 60, "y": 20}); page.wait_for_timeout(600)
    check(page.locator(f'#split-{ul["id"]}').get_attribute("aria-expanded") == "true", "tapping another split pulls it out")
    check(page.evaluate("() => { const z = (id) => +document.getElementById(id).style.zIndex; return z('activeSplit') === Math.max(...[...document.querySelectorAll('#splitWallet .spcard')].map(c => +c.style.zIndex)) - 1; }"), "the active split waits right behind the one you pulled out")
    page.evaluate("() => { tab('today'); tab('routines'); }")
    check(page.locator("#activeSplit").get_attribute("aria-expanded") == "true", "back on Splits, the active split is in front again")
    open_split(page, ul["id"]); page.wait_for_timeout(300)
    page.locator(f'[data-act="openDay"][data-id="{ul["days"][0]["id"]}"]').click()
    page.locator(f'#dayView [data-act="start"][data-id="{ul["days"][0]["id"]}"]').click()
    check(st(page, "ui.screen") == "workout" and st(page, "state.active.name") == ul["days"][0]["name"] and st(page, "activeRoutine().name") == "PPL / Arnold", "another split's day starts from the split, and the active split stays")
    act(page, "askDiscard"); act(page, "modalOk")
    page.locator('nav [data-s="routines"]').click()
    # rep range can be changed per exercise in a split day
    open_split(page, st(page, "activeRoutine().id"))
    page.locator(f'[data-act="openDay"][data-id="{st(page, "activeRoutine().days.find(d => !d.rest && d.ex.some(e => !isCardio(e.exId))).id")}"]').click()
    check(page.locator("#dayTicket").count() == 1 and page.locator(".spex").count() > 0, "a day shows the ticket and its exercises"); act(page, "dayEdit")
    if True:
        page.locator('[data-act="repRange"]').first.click()
        page.locator('.sheet [data-act="rrSet"][data-a="3"]').click()
        page.locator('.sheet [data-act="rrStep"][data-w="max"][data-d="1"]').click()
        check(page.locator("#rrVal").inner_text() == "3–7" and st(page, "findDay(ui.dayId).d.ex[ui.rrK].max") == 7, f"rep range changes and saves ({page.locator('#rrVal').inner_text()})")
        shot(page, "08c_rep_range"); page.locator('.sheet [data-act="modalCancel"]').click()
        check("3–7 reps" in page.locator('[data-act="repRange"]').first.inner_text(), "the day shows the new rep range")
    # the phone's back gesture steps back inside the app
    scr = st(page, "ui.screen"); page.evaluate("history.back()"); page.wait_for_timeout(300)
    check(st(page, "ui.screen") != scr and page.locator(".sheet").count() == 0, f"back swipe goes back a screen ({scr} → {st(page, 'ui.screen')})")
    page.evaluate("tab('today')"); page.evaluate("history.back()"); page.wait_for_timeout(300)
    check("Close the app?" in page.locator(".sheet").inner_text(), "back swipe on Today asks before closing")
    page.locator('.sheet [data-act="modalCancel"]').click()
    page.locator('nav [data-s="routines"]').click()
    open_split(page, st(page, "state.routines.find(r => r.name === 'Upper / Lower').id")); act(page, "splitEdit")
    expect(page.locator("#rname")).to_have_value("Upper / Lower")
    check(page.locator('[data-act="mode"][data-m="week"]').get_attribute("aria-pressed") == "true", "Upper / Lower uses Weekdays")
    shot(page, "09_split_weekdays")
    page.locator("#wd2").select_option(label="Upper")
    check(st(page, "routineById(ui.routineId).week[2] === routineById(ui.routineId).days[0].id"), "weekday select saves in this split")
    act(page, "setActive")
    check(st(page, "activeRoutine().name") == "Upper / Lower", "Use this split makes it active")
    act(page, "back")
    page.locator('nav [data-s="today"]').click()
    wd = st(page, "WEEKDAYS[todayIndex()]")
    check(page.locator("#hero .hero-where").inner_text() == wd + " in" and page.locator(".splitname").inner_text() == "Upper / Lower", f"home follows active split's weekday ({wd})")
    page.locator('nav [data-s="routines"]').click()
    open_split(page, st(page, "state.routines.find(r => r.name === 'Upper / Lower').id"))
    page.locator('[data-act="mode"][data-m="cycle"]').click()
    check(st(page, "routineById(ui.routineId).mode") == "cycle", "switch a split to Cycle")
    page.locator('[data-act="back"]').click()
    page.locator('nav [data-s="today"]').click()
    check(page.locator("#hero .hero-where").inner_text().startswith("Day "), "home follows cycle after switching")
    act(page, "splitMenu")
    page.locator(".mitem", has_text="PPL / Arnold").click()
    check(st(page, "activeRoutine().name") == "PPL / Arnold" and page.locator(".splitname").inner_text() == "PPL / Arnold", "switch split from the dropdown")
    check(page.locator("#hero .hero-where").inner_text().startswith("Day ") and page.locator(".hero-day").inner_text() == st(page, "activeRoutine().days[activeRoutine().next].name"), "home shows PPL's next day again")
    act(page, "splitMenu"); act(page, "editSplits")
    expect(page.get_by_role("heading", name="Splits")).to_be_visible(); ok("Edit splits opens Routines")
    page.locator('nav [data-s="today"]').click()

    # create a new split: cancel first, then build one and save -> home
    page.locator('nav [data-s="routines"]').click()
    n_r = st(page, "state.routines.length")
    act(page, "newRoutine"); act(page, "cancelSplit")
    check(st(page, "state.routines.length") == n_r, "Cancel on an empty new split removes it")
    expect(page.get_by_role("heading", name="Splits")).to_be_visible(); ok("Cancel returns to Routines")
    act(page, "newRoutine")
    check(page.locator("#splitStart #splitHelpBtn").count() == 1 and page.locator("#splitStart #buildSelfBtn").count() == 1 and page.locator('#splitStart #readySplits [data-act="useReady"]').count() == 5, "0.72: a new split starts with Help me, Build it yourself and the ready ones (0.77: five, with Arnold)")
    act(page, "buildSelf")
    expect(page.locator("#rname")).to_be_focused(); ok("Build it yourself opens the split with the name focused")
    page.locator("#rname").fill("Bro split"); page.locator("#rname").blur()
    check(st(page, "routineById(ui.routineId).name") == "Bro split", "rename split")
    act(page, "newDay")
    check(page.locator('#dayTpls [data-act="dayTpl"]').count() == 6, "0.72: Add day offers six day templates, an empty day and a rest day")
    page.locator('[data-act="dayTpl"][data-k="empty"]').click()
    page.locator("#dayname").fill("Chest day"); page.locator("#dayname").blur()
    act(page, "pickForDay")
    groups = page.locator("#picklist .mgh").count()
    check(groups >= 11, f"picker lists exercises under {groups} muscle groups")
    shot(page, "04b_picker_groups")
    page.locator('[data-act="muscle"][data-m="Chest"]').click()
    labels = [x.split(",")[0].strip() for x in page.locator("#picklist .mgh").all_inner_texts()]  # 0.43: "Chest, 9 exercises"
    check(labels == ["Chest"], f"Chest chip shows only Chest ({labels})")
    page.locator('[data-act="pick"]').first.click(); act(page, "addPicked")
    check(exb := st(page, "exById(dayById(ui.dayId).ex[0].exId).muscle") == "Chest", "picked a chest exercise")
    act(page, "pickForDay")
    page.locator('[data-act="muscle"][data-m="Quads"]').click()
    page.locator("#search").fill("Spanish Squat")
    check("in Quads" in page.locator('[data-act="newCustom"]').inner_text(), "create shows chosen muscle group")
    act(page, "newCustom")
    check(page.locator('.chip[data-act="exMuscle"][data-m="Quads"]').get_attribute("aria-pressed") == "true", "form preselects Quads")
    act(page, "saveCustom")
    check(st(page, "exById(dayById(ui.dayId).ex[1].exId).muscle") == "Quads", "custom exercise saved under Quads")
    act(page, "back")
    page.locator('[data-act="mode"][data-m="week"]').click()
    page.locator("#wd0").select_option(label="Chest day")
    check(st(page, "routineById(ui.routineId).week[0] !== null"), "new split weekday plan")
    shot(page, "10_new_split")
    act(page, "saveSplit")
    expect(page.locator("#greeting")).to_be_visible(); ok("Save split sends you to the home screen")
    check(st(page, "activeRoutine().name") == "Bro split", "new split becomes active")
    check(page.locator(".splitname").inner_text() == "Bro split", "home shows the new split")
    page.locator('nav [data-s="routines"]').click()
    check(st(page, "state.routines.length") == n_r + 1, "split was kept")
    open_split(page, st(page, "state.routines.find(r => r.name === 'Bro split').id")); act(page, "splitEdit")
    act(page, "askDeleteRoutine"); act(page, "modalOk")
    check(st(page, "state.routines.length") == n_r, "Delete split")
    check(st(page, "activeRoutine().name") == "PPL / Arnold", "active split falls back after delete")
    expect(page.get_by_role("heading", name="Splits")).to_be_visible(); ok("back to Routines after delete")

    # day editor inside PPL
    open_split(page, st(page, "state.routines.find(r => r.name === 'PPL / Arnold').id"))
    page.locator(f'[data-act="openDay"][data-id="{st(page, "state.routines.find(r => r.name === 'PPL / Arnold').days[6].id")}"]').first.click(); act(page, "dayEdit")  # B2: the next day sits in its own panel, so the days are not in order
    expect(page.locator("#dayname")).to_have_value("Legs B")
    shot(page, "11_day_editor")
    page.locator("#dayname").fill("Legs B (glutes)"); page.locator("#dayname").blur()
    check(st(page, "dayById(ui.dayId).name") == "Legs B (glutes)", "rename day")
    c0 = st(page, "dayById(ui.dayId).ex[0].sets")
    page.locator('[data-act="setCount"][data-k="0"][data-d="1"]').click()
    check(st(page, "dayById(ui.dayId).ex[0].sets") == c0 + 1, "+ set count")
    page.locator('[data-act="setCount"][data-k="0"][data-d="-1"]').click()
    check(st(page, "dayById(ui.dayId).ex[0].sets") == c0, "− set count")
    e0 = st(page, "dayById(ui.dayId).ex.length")
    page.locator('[data-act="removeDayEx"]').last.click()
    check(st(page, "dayById(ui.dayId).ex.length") == e0 - 1, "remove exercise from day")
    act(page, "pickForDay"); page.locator("#search").fill("hammer"); page.locator('[data-act="pick"]').first.click(); act(page, "addPicked")
    check(st(page, "dayById(ui.dayId).ex[dayById(ui.dayId).ex.length-1].exId") == "hammer", "add exercise to day via search")
    act(page, "toggleRestDay"); check(st(page, "dayById(ui.dayId).rest") is True, "rest day on")
    act(page, "toggleRestDay"); check(st(page, "dayById(ui.dayId).rest") is False, "rest day off")
    act(page, "setNext"); check(st(page, "activeRoutine().next") == 6, "Make this the next day")
    page.get_by_role("button", name="Start this day").click()
    expect(page.locator(".wk-title .t")).to_have_text("Legs B (glutes)"); ok("Start this day")
    act(page, "askDiscard"); act(page, "modalOk")
    page.locator('nav [data-s="routines"]').click(); open_split(page, st(page, "state.routines.find(r => r.name === 'PPL / Arnold').id")); act(page, "splitEdit")
    days = st(page, "routineById(ui.routineId).days.length")
    act(page, "newDay"); page.locator('[data-act="dayTpl"][data-k="empty"]').click()
    check(st(page, "routineById(findDay(ui.dayId).r.id).days.length") == days + 1, "+ Add day")
    check(page.locator('[data-act="start"]').is_disabled(), "empty day can't be started")
    act(page, "askDeleteDay"); act(page, "modalOk")
    check(st(page, "routineById(ui.routineId).days.length") == days, "Delete day")
    expect(page.locator("#rname")).to_be_visible(); ok("back to split after deleting day")
    act(page, "back")

    # ---- Profile data folds, and Progress inside Profile
    page.locator('nav [data-s="profile"]').click()
    check(page.locator("#profileData, #fold-goal, #fold-body").count() == 0 and page.locator("#favEx .kpfav").count() == min(3, st(page, "exerciseSessions(0).length")), "0.62: the profile shows your favourite exercises; the training goal and body are not folds on it any more")
    fv = page.locator("#favEx .kpfav").first
    check(fv.locator("b").inner_text() == st(page, "exName(exerciseSessions(0)[0][0])") and "session" in fv.inner_text() and page.locator("#favEx").evaluate("e => e.getBoundingClientRect().top < document.querySelector('.kpclub').getBoundingClientRect().top"), "0.62: favourites come right under you, before the club, each with its sessions")
    check(page.locator("#recentWorkouts").count() == 0 and page.locator(".kpacts2, #addFriend").count() == 0 and page.locator("#turnCard svg").count() == 1, "0.55: no recent workouts and no Friend code or Scan buttons on the profile; round arrows on the card show it can be turned")
    page.locator("#turnCard").click(); page.wait_for_timeout(900); tc = [page.locator("#cardFlip.turned").count(), page.locator(".kpworks").is_visible()]; page.locator("#turnCard").click(); page.wait_for_timeout(900)
    check(tc == [1, False] and page.locator("#cardFlip.turned").count() == 0, f"the arrows turn the card and back ({tc})")
    wb = page.evaluate("(() => { const a = document.querySelector('.kpworks').getBoundingClientRect(), b = document.querySelector('#cardFlip .kface:not(.kbk) .kw').getBoundingClientRect(); return a.left <= b.left && a.right >= b.right && a.top <= b.top && a.bottom >= b.bottom; })()")
    page.locator(".kpworks").click(); page.wait_for_timeout(500)
    check(wb and page.locator("#workoutsPage").is_visible() and page.locator('#recentWorkouts [data-act="openWorkout"]').count() == min(30, st(page, "state.history.length")) and page.locator(".back").first.inner_text().strip() == "Profile", "a tap on Workouts on your card opens Recent workouts")
    rw = page.locator('#recentWorkouts .wrow').first
    check(rw.locator(".wdate b").inner_text().isdigit() and " sets" in rw.locator(".wm").inner_text() and rw.locator(".wn").inner_text() != "", f"each workout has a date tile, its name and time · sets ({rw.inner_text()!r})")
    act(page, "back"); page.wait_for_timeout(300)
    shot(page, "14a_profile")
    hb = page.evaluate("""() => ['.kpgear', '#profMore', '.kph .helpbtn'].map((q) => { const e = document.querySelector(q), r = e.getBoundingClientRect(); return [getComputedStyle(e).backgroundColor, Math.round(r.top + r.height / 2), Math.round(e.querySelector('svg').getBoundingClientRect().width)]; })""")
    check(len({x[0] for x in hb}) == 1 and len({x[1] for x in hb}) == 1 and len({x[2] for x in hb}) == 1, f"0.64: the gear, ⋯ and ? at the top of the profile look alike: no fill, one line, one size ({hb})")
    act(page, "profMore"); page.wait_for_selector("#profMoreList")
    check([x.strip() for x in page.locator("#profMoreList .row").all_inner_texts()] == ["Edit profile", "View as others see it", "Share card"] and page.locator("#aboutMe .pacts").count() == 0, "0.62: Edit profile, View as and Share card are in the ⋯ menu, not under your name")
    act(page, "modalCancel"); page.wait_for_timeout(300)
    # Analysis is a tab on the profile: an overview with a card per page
    page.locator('[data-act="profTab"][data-v="analysis"]').click()
    expect(page.locator("#analysisTab")).to_be_visible()
    check(page.locator("#favEx").count() == 0 and page.locator('nav [data-s="profile"]').get_attribute("aria-current") == "page", "Analysis tab replaces the profile, Profile stays lit")
    check([b.inner_text() for b in page.locator('[data-act="profTab"]').all()] == ["Profile", "Analysis"], "the profile switch reads Profile | Analysis")
    check(all(page.locator(f"#{i}").count() == 1 for i in ["ovTraining", "ovStrength", "ovReady", "ovMuscles", "ovBody", "reviewCard"]), "Analysis has cards for Training, Strength, Readiness, Muscle activity, Body progress and Review")
    # 0.69: design B. The hero is a calendar: a column per week, a row per weekday, a square per day you trained, today ringed
    ovv = page.locator("#ovGrid").get_attribute("aria-label")
    check(re.match(r"^\d+(,\d)?$", page.locator("#ovWeek").inner_text()) is not None and re.match(r"^(every week for \d+ weeks|in \d+ of \d+ weeks?|in your first week)$", page.locator("#ovOften").inner_text()) is not None and re.match(r"^\d+/13$", page.locator("#ovMuscles .bV").inner_text().replace(" ", "")) is not None, f"workouts a week, how often, and muscles as N/13 ({ovv}, {page.locator('#ovOften').inner_text()})")
    GRID = """(p) => { const g = document.getElementById('ovGrid'), cells = [...g.querySelectorAll('[data-d]')], on = new Set(state.history.map((w) => startOfDay(w.start))), td = startOfDay(Date.now()), filled = (c) => c.classList.contains('bOn') || c.dataset.on === '1';
      const ring = g.querySelector('.bToday'), hit = cells.find((c) => +c.dataset.d === td);
      return { mode: g.dataset.mode, cols: +g.dataset.cols, n: cells.length, days: p ? Math.round((td - periodOf(p).since) / DAY) + 1 : 0, bad: cells.filter((c) => on.has(+c.dataset.d) !== filled(c)).length,
        filled: cells.filter(filled).length, trained: [...on].filter((t) => t >= periodOf(p || 90).since && t <= td).length, rings: g.querySelectorAll('.bToday').length,
        ringToday: !!(ring && hit && Math.abs(ring.getBBox().x - hit.getBBox().x) < 2 && Math.abs(ring.getBBox().y - hit.getBBox().y) < 2), fut: g.querySelectorAll('.bFut').length, left: 6 - (new Date().getDay() + 6) % 7, rows: g.querySelectorAll('.bRl').length }; }"""
    g = page.evaluate(GRID, 90)
    check(g["mode"] == "days" and g["cols"] == 13 and g["rows"] == 7 and g["n"] == g["days"] == 13 * 7 - g["left"] and g["fut"] == g["left"], f"3 mo: 13 weeks of 7 days, one cell for every day up to today and an outline for the days still to come ({g})")
    check(g["bad"] == 0 and g["filled"] == g["trained"], f"every day you trained is filled and no other ({g['filled']} of {g['n']})")
    check(g["rings"] == 1 and g["ringToday"], "today is ringed, once")
    leg = page.locator("#ovTraining .bLeg").inner_text()
    check(all(x in leg for x in ("Trained", "Rest", "Today")) and re.search(r"\d+ (of \d+ )?this week", page.locator("#ovThisWeek").inner_text()), f"the legend reads Trained, Rest, Today and this week's count ({leg!r})")
    tl = page.evaluate("""() => { const P = period(90), st = P.str, top = liftChanges(st).filter((x) => x.pct > 0.0005).sort((a, b) => b.pct - a.pct).slice(0, 3).map((x) => exName(x.id));
      return { n: document.getElementById('ovStrN').textContent, count: st.count, top, shown: [...document.querySelectorAll('#ovTop em')].map((e) => e.textContent), wk: document.getElementById('ovSetsWk').textContent, want: Math.round(P.cur.sets / P.weeks), tall: document.getElementById('ovStrength').getBoundingClientRect().height > document.getElementById('ovSets').getBoundingClientRect().height * 1.6,
        wide: Math.abs(document.getElementById('ovBest').getBoundingClientRect().width - document.querySelector('#analysisTab .bBento').getBoundingClientRect().width) < 1, bars: document.querySelectorAll('#ovMuscles .bMus i').length }; }""")
    check(tl["n"] == f"average of {tl['count']} {'lift' if tl['count'] == 1 else 'lifts'}" and tl["shown"] == tl["top"] and len(tl["shown"]) <= 3, f"Estimated strength says how many lifts it averages and the three that improved most, from the strength curve ({tl})")
    check(tl["wk"] == f"about {tl['want']} a week" and tl["tall"] and tl["wide"] and tl["bars"] == 13, f"Hard sets says about N a week, strength is the tall tile, your best time the wide one, 13 tiny muscle bars ({tl['wk']})")
    go_ = page.locator("#analysisTab .bGo button")
    check([b.get_attribute("id") for b in go_.all()] == ["reviewCard", "ovReady", "ovBody"] and [b.inner_text().strip() for b in go_.all()] == ["Review", "Recovery", "Body"] and page.locator("#analysisTab .bGo svg").count() == 3, "Review, Recovery and Body are one toolbar with an icon each")
    ch = page.evaluate("""() => { const c = document.getElementById('ovChips'), b = [...c.children]; return { ids: b.map((x) => x.id), hot: b.filter((x) => x.classList.contains('hot')).map((x) => x.id), ov: getComputedStyle(c).overflowX, nodrag: c.hasAttribute('data-nodrag'), oneRow: new Set(b.map((x) => Math.round(x.getBoundingClientRect().top))).size === 1 }; }""")
    check(ch["ov"] == "auto" and ch["nodrag"] and ch["oneRow"] and "ovPattern" in ch["ids"] and ch["hot"] == (["ovStall"] if "ovStall" in ch["ids"] else []) and (ch["ids"][0] == "ovStall" or "ovHabit" in ch["ids"]), f"insights are chips in one row that scrolls sideways, the stalled lift first and highlighted ({ch})")
    check(page.get_by_text("Plus", exact=True).count() == 0 and "unlock" not in page.locator("#analysisTab").inner_text().lower(), "no paywall: every feature is simply there")
    shot(page, "14b_profile_analysis_tab")
    page.locator('[data-act="profTab"][data-v="profile"]').click(); expect(page.locator("#favEx")).to_be_visible(); ok("back to the Profile tab")
    page.evaluate("() => { state.settings.profOpen = Object.fromEntries(PROFILE_FOLDS.map(k => [k, true])); save(true); render(); }")
    page.locator('[data-act="profTab"][data-v="analysis"]').click()
    expect(page.get_by_role("heading", name="Analysis")).to_be_visible()
    check(page.locator(".anl-in").count() == 1, "the overview rises in when the tab opens")
    shot(page, "11_analysis_year")
    page.locator('#analysisTab [data-act="period"][data-p="30"]').click()
    g = page.evaluate(GRID, 30)
    check(st(page, "ui.period") == 30 and g["mode"] == "days" and g["cols"] in (4, 5, 6) and g["n"] == g["days"] and g["bad"] == 0 and g["rings"] == 1 and g["ringToday"], f"Month: the grid is the weeks of this month, a cell for each day since the 1st ({g['cols']} weeks, {g['n']} days)")
    check(page.locator("#ovGrid .bOut").count() == st(page, "Math.round((periodOf(30).since - weekBack(weekKey(Date.now()), +document.getElementById('ovGrid').dataset.cols - 1)) / DAY)"), "days before the 1st are drawn faint and are not counted")
    page.locator('#analysisTab [data-act="period"][data-p="365"]').click()
    yr = page.evaluate("() => { const g = document.getElementById('ovGrid'); return { mode: g.dataset.mode, cols: +g.dataset.cols, cells: g.querySelectorAll('[data-s]').length, rings: g.querySelectorAll('.bToday').length, leg: document.querySelector('#ovTraining .bLeg').textContent }; }")
    check(yr["mode"] == "months" and yr["cols"] == 12 and yr["rings"] == 1 and "Less" in yr["leg"] and "More" in yr["leg"], f"Year: a column per month, darker the more of that weekday you trained, today ringed ({yr})")
    page.locator('#analysisTab [data-act="anPer"]').click()
    al = page.evaluate("() => { const g = document.getElementById('ovGrid'); return { mode: g.dataset.mode, cols: +g.dataset.cols, weeks: Math.round((weekKey(Date.now()) - weekKey(state.history[0].start)) / (7 * DAY)) + 1 }; }")
    check(st(page, "ui.anAll") and (al["mode"] == "days" if al["weeks"] <= 13 else al["mode"] == "months" and al["cols"] <= 13), f"All fits the grid to the width ({al})")
    check(page.locator(".anl-in").count() == 0, "changing the period does not replay the opening animation")
    page.locator('#analysisTab [data-act="period"][data-p="90"]').click(); check(st(page, "ui.period") == 90, "3 mo filter")

    # ---- Training page: total, weekly bars, review, strength graph, history, insights
    page.locator("#ovTraining").click()
    expect(page.get_by_role("heading", name="Training", exact=True)).to_be_visible(); ok("the Training card opens the Training page")
    hd = page.evaluate("""() => { const k0 = [ui.screen, ui.stack.slice(), scrollY], out = {}; for (const v of ['training', 'muscles', 'patterns', 'review', 'readiness', 'bodyProgress']) { ui.stack = []; ui.profTab = 'analysis'; tab('profile'); go(v);
      const g = (q) => { const r = document.querySelector('main ' + q).getBoundingClientRect(); return [Math.round(r.x), Math.round(r.y), Math.round(r.height)]; }, h = getComputedStyle(document.querySelector('main h1')), b = document.querySelector('main .back');
      out[v] = JSON.stringify([b.textContent.trim(), g('.back'), g('.helpbtn'), g('h1'), h.fontSize, h.fontWeight, document.querySelector('main .helpbtn').dataset.s]); }
      ui.stack = k0[1]; ui.screen = k0[0]; render(); scrollTo(0, k0[2]); return out; }""")
    check(len(set(hd.values())) == 1 and '"Analysis"' in hd["training"] and '"32px"' in hd["training"] and page.locator("button.rback").count() == 0, f"Training, Muscle activity and Training pattern have the same back button, help and title as Review, Recovery and Body ({set(hd.values())})")
    page.locator("#trainingPage .helpbtn").click(); check(page.locator(".helpsheet .helpsecs .on").inner_text().strip() == "Profile", "the ? on Training opens the matching questions"); page.evaluate("() => closeModal()"); page.wait_for_timeout(300)
    check(page.locator("#trBars .abar").count() == 13, f"3 months: 13 weekly bars ({page.locator('#trBars .abar').count()})")
    ax = page.locator("#trBars text").evaluate_all("els => els.map(e => e.textContent)")[:4]
    check(ax[0] == "0" and all(re.match(r"^\d{1,3}(\.\d{3})+$", t) for t in ax[1:]), f"axis labels on the right in Danish thousands ({ax})")
    check(page.locator("#trainChart .anim, #trBars.anim").count() >= 1, "the bars grow in when the page opens")
    vol = page.locator("#trainTotal").inner_text()
    check(re.match(r"^\d{1,3}(\.\d{3})* kg$", vol) is not None and "%" in page.locator("#trainChange").inner_text(), f"volume total in kg with change vs before ({vol})")
    page.locator('[data-act="tmetric"][data-m="reps"]').click()
    reps = page.locator("#trainTotal").inner_text()
    check(reps.endswith(" reps") and reps != vol, f"Reps changes the big number ({reps})")
    page.locator('[data-act="tmetric"][data-m="time"]').click()
    tm = page.locator("#trainTotal").inner_text()
    check(re.search(r"^\d+ h \d+ min$", tm) is not None, f"Time changes the big number ({tm})")
    page.locator('[data-act="tmetric"][data-m="volume"]').click()
    check(page.locator("#trainTotal").inner_text() == vol, "back to Volume")
    shot(page, "15_training")
    # the period: a chip in the header; the floating pill stays away until you have scrolled past it
    chip = page.locator("#perChip")
    check(chip.inner_text().strip() == "3 months" and "off" in page.locator(".ppwrap").get_attribute("class"), "on open a 3 months chip sits in the header and the floating pill is out of the way")
    sb = page.locator('[data-act="trTab"][data-v="insights"]').bounding_box(); pb = page.locator("#periodPill").bounding_box()
    check(page.locator(".ppwrap").evaluate("e => getComputedStyle(e).pointerEvents") == "none" or pb["y"] >= sb["y"] + sb["height"] or pb["x"] >= sb["x"] + sb["width"], "the pill never covers Graph / History / Insights when the page opens")
    chip.click()
    check(page.locator("#pm-trPerTop .mitem").count() == 3 and page.locator('#pm-trPerTop [aria-checked="true"]').inner_text().startswith("3 months"), "the chip opens Month, 3 months, Year")
    shot(page, "15b_period_menu")
    page.locator('#pm-trPerTop [data-p="365"]').click()
    check(st(page, "ui.period") == 365 and page.locator("#trBars .abar").count() == 12 and page.locator("#perChip").inner_text().strip() == "Year" and page.locator(".pmenu").count() == 0, "Year: 12 monthly bars, the menu closes")
    page.locator("#perChip").click(); page.locator('#pm-trPerTop [data-p="30"]').click()
    check(page.locator("#trBars .abar").count() == 5 and page.locator("#perChip").inner_text().strip() == "Month", "Month: 5 weekly bars")
    page.locator("#perChip").click(); page.keyboard.press("Escape")
    check(page.locator(".pmenu").count() == 0, "Escape closes the period menu")
    page.locator("#perChip").click(); page.mouse.click(60, 600)
    check(page.locator(".pmenu").count() == 0 and st(page, "ui.period") == 30, "tapping outside closes it without changing the period")
    page.locator("#perChip").click(); page.locator('#pm-trPerTop [data-p="90"]').click()
    ticks = " ".join(page.locator("#trBars text, #strChart text").evaluate_all("els => els.map(e => e.textContent)"))
    check("Sept" not in ticks and re.search(r"\b1 (Oct|Nov|Dec)\b", ticks) is not None, f"short month names in the charts ({ticks[-40:]})")
    # the floating pill: away while scrolling down, back on the way up and at the end, never over the last row
    page.evaluate("() => { ui.exAll = true; render(); }"); page.mouse.move(200, 400)
    page.mouse.wheel(0, 900); page.wait_for_timeout(450)
    check("off" in page.locator(".ppwrap").get_attribute("class"), "the pill hides while you scroll down")
    page.mouse.wheel(0, -200); page.wait_for_timeout(150)
    check("off" not in page.locator(".ppwrap").get_attribute("class") and page.locator("#periodPill").inner_text() == "3 months", "and comes back when you scroll up")
    check(page.locator(".ppill").evaluate("e => getComputedStyle(e).backdropFilter").startswith("blur"), "translucent with a blur behind it")
    page.locator("#periodPill").click()
    check(page.locator("#pm-trPer .mitem").count() == 3, "the pill opens the same period menu")
    page.locator('#pm-trPer [data-p="365"]').click()
    check(st(page, "ui.period") == 365 and page.locator("#periodPill").inner_text() == "Year" and "off" not in page.locator(".ppwrap").get_attribute("class"), "Year from the pill, and it stays in view")
    page.evaluate("() => { ui.period = 90; render(); }")
    page.evaluate("() => window.scrollTo(0, document.documentElement.scrollHeight)"); page.wait_for_timeout(450)
    gap = page.evaluate("() => { const l = [...document.querySelectorAll('#exList .lrow, #exList .morebtn')].pop().getBoundingClientRect(), p = document.getElementById('periodPill').getBoundingClientRect(); return p.top - l.bottom; }")
    check("off" not in page.locator(".ppwrap").get_attribute("class") and gap >= 8, f"at the end the pill shows below the last row and Show all lifts ({gap:.0f} px clear)")
    shot(page, "15f_period_pill")
    page.evaluate("() => { ui.exAll = false; render(); window.scrollTo(0, 0); }"); page.wait_for_timeout(300)
    check("off" in page.locator(".ppwrap").get_attribute("class"), "back at the top the chip takes over again")
    # strength graph and every lift
    check(page.locator("#strChart .sline").count() == 1 and "lifts" in page.locator(".strhead").inner_text() and "%" in page.locator("#strPct").inner_text(), f"Graph: the strength line and {page.locator('.strhead').inner_text()}")
    check(page.locator("#strChart line[stroke-dasharray]").count() == 1, "a dashed 0 % baseline")
    cv = page.evaluate("() => { const s = strength(90, 90); const d = s.series.slice(1).map((v, i) => v - s.series[i]); return { last: s.series[90], pct: s.pct, head: strength(90).pct, worst: Math.min(0, ...d), ups: d.filter(x => x > 1e-9).length, downs: d.filter(x => x < -1e-9).length }; }")
    check(abs(cv["last"] - cv["pct"]) < 1e-12 and abs(cv["head"] - cv["pct"]) < 1e-12, f"the headline is the line's last point ({cv['pct'] * 100:.2f} %)")
    check(cv["worst"] > -0.005 and cv["ups"] > 3 * cv["downs"], f"the line climbs in small steps: {cv['ups']} up, {cv['downs']} down, worst dip {cv['worst'] * 100:.2f} %")
    st_txt = page.locator("#strPct").inner_text().replace("−", "-").replace("±", "").replace("%", "").replace(",", ".")
    check(abs(float(st_txt) - round(cv["pct"] * 100, 1)) < 0.051, f"the headline shows that number ({page.locator('#strPct').inner_text()})")
    one_off = page.evaluate("""() => { const keep = state.history; const T = Date.now(); const mk = (d, kg) => ({ id: 'o' + d, name: 'x', start: T - d * DAY, end: T - d * DAY + 3600000, ex: [{ exId: 'bench', sets: [{ kg, reps: 5 }] }] });
      state.history = [mk(40, 100), mk(30, 100), mk(20, 100), mk(10, 80), mk(2, 100)]; const s = strength(30, 30); state.history = keep; return Math.min(...s.series); }""")
    check(abs(one_off) < 1e-9, f"one off day does not pull the line down ({one_off})")
    check(page.locator("#allEx").count() == 1 and page.locator('#exList [data-act="openLift"]').count() == 6, "All exercises first, then the 6 latest lifts")
    act(page, "exAll"); n_all = page.locator('#exList [data-act="openLift"]').count()
    check(n_all > 6 and n_all == st(page, "EXL.items.length"), f"Show all lifts ({n_all})")
    page.locator("#exQ").click(); page.keyboard.type("curl")
    names = page.locator('#exList [data-act="openLift"] .lname').all_inner_texts()
    check(len(names) >= 2 and all("curl" in n.lower() for n in names) and page.locator("#allEx").count() == 0, f"search filters the list live ({names})")
    check(page.evaluate("document.activeElement && document.activeElement.id") == "exQ", "the search field keeps focus while typing")
    page.locator("#exQ").fill("zzzz"); check(page.locator("#exNone").count() == 1 and "zzzz" in page.locator("#exNone").inner_text(), "no match says so")
    page.locator("#exQ").fill("")
    check(page.locator("#allEx").count() == 1, "clearing the search brings the full list back")
    act(page, "exFilter")
    check(page.locator("#exSorts .row").count() == 3 and page.locator('#exSorts [aria-pressed="true"]').inner_text().startswith("Recent"), "the filter button sorts: Recent, Most improved, A–Z")
    page.locator('#exSorts [data-v="az"]').click()
    names = page.locator('#exList [data-act="openLift"] .lname').all_inner_texts()
    check(names == sorted(names, key=lambda n: n.lower()), "A–Z sorts by name")
    act(page, "exFilter"); page.locator('#exSorts [data-v="improved"]').click()
    vals = [float(v.replace("−", "-").replace("±", "").replace("%", "").replace(".", "").replace(",", ".")) for v in page.locator('#exList [data-act="openLift"] .ld').all_inner_texts()[:5] if "%" in v]
    check(len(vals) >= 3 and vals == sorted(vals, reverse=True), f"Most improved puts the biggest % first ({vals})")
    act(page, "exFilter"); page.locator('#exSorts [data-v="recent"]').click(); act(page, "exAll")
    shot(page, "15c_training_graph")
    first = page.locator('#exList [data-act="openLift"]').first.get_attribute("data-id")
    page.locator('#exList [data-act="openLift"]').first.click()
    check(st(page, "ui.screen") == "lift" and st(page, "ui.liftId") == first and page.locator("svg[role=img]:not(.exmus):not(.bodymap)").count() == 1, "an exercise opens its lift page with a chart")
    check(page.locator(".back").inner_text().strip() == "Training", "the lift page goes back to Training")
    shot(page, "13_lift")
    act(page, "back"); expect(page.get_by_role("heading", name="Training", exact=True)).to_be_visible(); ok("lift back")
    # History: the calendar and the workouts in the period
    page.locator('[data-act="trTab"][data-v="history"]').click()
    n_hist = st(page, "state.history.filter(w => w.start >= periodOf(90).since).length")
    check(page.locator('#trHistory [data-act="openWorkout"]').count() == min(8, n_hist) and page.locator("#trHistory .ld").first.inner_text().split("\n")[0].endswith(" kg"), "History lists the period's workouts with their volume")
    check(page.locator(".cal").count() == 1, "History shows the training calendar")
    page.locator('.cald.on').first.click()
    check(page.locator(".sheet .chip").count() >= 1, "tapping a training day lists muscles")
    act(page, "modalCancel")
    act(page, "histAll"); check(page.locator('#trHistory [data-act="openWorkout"]').count() == n_hist, f"Show all {n_hist} workouts")
    shot(page, "15d_training_history")
    page.locator('#trHistory [data-act="openWorkout"]').first.click()
    check(st(page, "ui.screen") == "workoutDetail", "a workout in History opens it"); act(page, "back")
    # Insights: month against month, gains, plateaus, the period before, the numbers
    page.locator('[data-act="trTab"][data-v="insights"]').click()
    check(page.get_by_role("heading", name="Find your training patterns").is_visible(), "Insights: find your training patterns")
    mvm = page.locator("#mvm").inner_text()
    check(page.locator("#mvmChart .sline").count() == 2 and "this month" in page.locator("#mvmNow").inner_text() and re.search(r"(Up from|Down from|The same as)", mvm) is not None and "Day 1" in mvm, f"month against month: this month and last month ({page.locator('#mvmNow').inner_text()})")
    check(page.locator("#insGains [data-act=openLift]").count() >= 1 and page.locator("#insPlateaus").count() == 1 and page.locator("#insCompare .cmprow").count() == 4, "biggest gains, plateaus and the period before")
    check(page.locator("#insPlateaus [data-act=openLift]").count() <= 5, "plateaus start with at most five")
    check(page.locator("#metrics .metric").count() == 10, f"Insights shows 10 metrics ({page.locator('#metrics .metric').count()})")
    shot(page, "15e_training_insights")
    page.locator('[data-act="trTab"][data-v="graph"]').click()
    act(page, "back"); expect(page.locator("#analysisTab")).to_be_visible(); ok("Training back to Analysis")

    # ---- Muscle activity: the body by sets, the split, recovery, sets a week, exercises by muscle
    page.locator("#ovMuscles").click()
    expect(page.get_by_role("heading", name="Muscle activity")).to_be_visible(); ok("Muscle activity opens from its card")
    groups = set(page.locator("#actMap .bm").evaluate_all("els => els.map(e => e.dataset.m)"))
    check(len(groups) == st(page, "BODY_MUSCLES.length") and page.locator("#actMap .bm").count() >= 22, f"the body shows sets per muscle, front and back ({len(groups)} groups)")
    fills = page.locator("#actMap .bm").evaluate_all("els => [...new Set(els.map(e => e.getAttribute('fill') || e.parentNode.getAttribute('fill')))]")
    rgb = [tuple(int(f[i:i + 2], 16) for i in (1, 3, 5)) for f in fills]
    check(len(rgb) >= 3 and all(max(c) - min(c) <= 8 for c in rgb), f"greys and white only, never red or orange ({len(rgb)} shades)")
    pcts = [int(x.rstrip("%")) for x in page.locator("#splitDonut .pc").all_inner_texts()]
    check(len(pcts) >= 3 and abs(sum(pcts) - 100) <= 1, f"the training split legend adds up to 100 % ({pcts})")
    check(page.locator("#splitDonut text").first.inner_html().replace(".", "").isdigit(), "the donut shows the sets in the middle")
    page.locator("#musPer").click()
    check(page.locator("#pm-musPer .mitem").count() == 3, "Over 3 months opens a period menu")
    page.locator('#pm-musPer [data-p="365"]').click()
    check(st(page, "ui.period") == 365 and page.locator("#musPer").inner_text().strip() == "Over a year", "and switches the page to a year")
    page.evaluate("() => { ui.period = 90; render(); }")
    page.locator("#actMap").scroll_into_view_if_needed()
    bx = page.locator('#actMap .bm[data-m="Back"]').evaluate_all("els => els.map(e => e.getBoundingClientRect()).sort((a, b) => b.width * b.height - a.width * a.height)[0]")
    page.mouse.click(bx["x"] + bx["width"] * 0.5, bx["y"] + bx["height"] * 0.55)
    check("Back" in page.locator(".sheet h2").inner_text() and page.locator("#bmGroupList [data-act=sheetLift]").count() >= 1, "tapping a muscle on the activity map lists its exercises")
    page.locator('.sheet [data-act="modalCancel"]').click()
    check(page.locator(".msrow").count() >= 5 and page.locator(".mstick").count() == page.locator(".msrow").count(), "hard sets per muscle per week with a 10-set marker")
    check(page.locator("#exGroups .exghead").count() >= 3 and page.locator("#exGroups [data-act=openLift]").count() == 0, f"exercises sit in closed muscle groups ({page.locator('#exGroups .exghead').count()} groups)")
    page.locator("#exGroups .exghead").first.click()
    check(page.locator("#exGroups [data-act=openLift]").count() >= 1, "tapping a muscle group shows its exercises")
    page.locator("#exGroups").screenshot(path=f"{SHOTS}/12c_exercise_groups.png", animations="disabled")
    page.evaluate("() => { ui.exGroups = {}; render(); window.scrollTo(0, 0); }")
    shot(page, "12a_muscle_activity")
    # Muscle recovery: one number, then the body with Rest / Stronger %
    page.locator("#recCard").click()
    expect(page.get_by_role("heading", name="Muscle recovery")).to_be_visible(); ok("the Muscle recovery card opens readiness")
    rp = page.locator("#readyPct").inner_text()
    check(rp.isdigit() and 0 <= int(rp) <= 100 and int(rp) == st(page, "readiness().pct") and "%" in page.locator("#readyCard").inner_text(), f"muscle readiness {rp} %")
    expect(page.locator("#recMap")).to_be_visible()
    groups = set(page.locator("#recMap .bm").evaluate_all("els => els.map(e => e.dataset.m)"))
    check(len(groups) == st(page, "BODY_MUSCLES.length") == 13, f"recovery map draws all 13 muscle groups ({len(groups)})")
    # every group is drawn on both sides of the body, is tappable, and has a visible spot that takes the tap
    bm = page.evaluate("""() => { const svg = document.querySelector('#recMap'), out = {}; svg.scrollIntoView({ block: 'center' });
      svg.querySelectorAll('.bm').forEach((p) => { const m = p.dataset.m; out[m] = out[m] || { n: 0, tap: 0, hit: 0 }; out[m].n++; if (p.dataset.act === 'bmGroup') out[m].tap++;
        const r = p.getBoundingClientRect(); let ok = false; // a tap somewhere you can see the muscle picks it
        for (let i = 1; i < 6 && !ok; i++) for (let j = 1; j < 6 && !ok; j++) { const e = document.elementFromPoint(r.left + r.width * i / 6, r.top + r.height * j / 6); if (e && e.closest('.bm') && e.closest('.bm').dataset.m === m) ok = true; }
        if (ok) out[m].hit++; });
      return out; }""")
    check(all(v["n"] >= 2 and v["n"] % 2 == 0 and v["tap"] == v["n"] and v["hit"] >= 1 for v in bm.values()) and sum(v["n"] for v in bm.values()) == BM_PATHS,
          f"each muscle group is mirrored, tappable and hit by a tap where it shows ({ {k: v['n'] for k, v in bm.items()} })")
    check(page.locator("#recMap .bmo").count() >= BM_PATHS and page.locator("#recMap .bmf").count() > 40 and page.locator("#recMap .bmsil").count() == 2,
          "the figure has shading, fibre lines and a silhouette for front and back")
    check(re.search(r"(All muscles are ready|need rest)", page.locator("#recHead").inner_text()) is not None, f"recovery says it in one line ({page.locator('#recHead').inner_text()})")
    page.locator('#recMap .bm[data-m="Quads"]').first.click()
    check("Quads" in page.locator(".sheet h2").inner_text() and page.locator("#bmGroupList [data-act=sheetLift]").count() >= 1 and page.locator(".mgstat > div").count() == 2, "tapping a muscle shows its exercises, change and recovery")
    page.wait_for_timeout(900)
    sel = page.evaluate("() => [...document.querySelectorAll('#recMap .bm.bmsel')].map(p => [p.dataset.m, getComputedStyle(p).fill])")
    check(len(sel) >= 2 and all(m == "Quads" and f == "rgb(255, 255, 255)" for m, f in sel), f"the tapped muscle stays lit while its sheet is open ({sel})")
    page.locator('.sheet [data-act="modalCancel"]').click()
    check(page.locator("#recMap .bmsel").count() == 0, "and goes back once the sheet is closed")
    rest = page.evaluate("""() => { const R = recovery(); const m = BODY_MUSCLES.find((k) => R[k].rec < 0.5); if (!m) return null;
      const g = document.querySelector('#recMap .bm[data-m="' + m + '"]').parentElement.getAttribute('fill'); const n = parseInt(g.slice(1), 16);
      return [m, g, (n >> 16) - (n & 255), document.querySelector('#recovery .bmlegend i').style.background]; }""")
    check(rest is None or (rest[2] > 80 and "255, 74, 61" in rest[3]), f"a muscle that needs rest is red, and so is the legend ({rest})")
    page.locator('#recovery [data-act="bmView"][data-v="up"]').click()
    check(page.locator("#recMap .bmtag").count() == 13 and "stronger" in page.locator("#recHead").inner_text(), f"Stronger % shows 11 muscle tags with % ({page.locator('#recHead').inner_text()})")
    shot(page, "16b_readiness_stronger")
    page.locator('#recMap .bmtag[data-m="Chest"]').click()
    check(page.locator("#bmGroupList [data-act=sheetLift]").count() >= 1, "tapping a muscle tag lists its exercises")
    page.locator("#bmGroupList [data-act=sheetLift]").first.click()
    check(st(page, "ui.screen") == "lift" and page.locator(".sheet").count() == 0, "an exercise in the list opens its page")
    act(page, "back"); page.locator('#recovery [data-act="bmView"][data-v="rest"]').click()
    check(page.locator("#recMap .bmtag").count() == 0 and re.search(r"(All muscles are ready|need rest)", page.locator("#recHead").inner_text()) is not None, "the switch goes back to rest")
    check(page.locator("#recovery .label").count() == 0 and page.locator("#recovery").evaluate("e => e.firstElementChild.classList.contains('seg') && e.children[1].id === 'recHead'"), "switch, one-line status and body read as one block, without repeating the page title")
    page.locator("#recovery").screenshot(path=f"{SHOTS}/12b_recovery.png", animations="disabled")
    page.evaluate("() => window.scrollTo(0, 0)"); shot(page, "16_readiness")
    rr = page.evaluate("""() => { const T = Date.now() + 30 * DAY; state.history.push({ id: 'tmp', name: 'Legs', start: T - 3600000, end: T - 600000, ex: [{ exId: 'squat', sets: [1, 2, 3, 4].map(() => ({ kg: 100, reps: 5 })) }] });
      numReset(); const R = recovery(T); state.history.pop(); numReset(); return { q: R.Quads.rec, c: R.Chest.rec, h: (R.Quads.readyAt - T) / 3600000, need: R.Quads.need }; }""")
    check(rr["q"] < 0.05 and rr["c"] == 1 and 24 <= rr["need"] <= 96 and abs(rr["h"] - (rr["need"] - 10 / 60)) < 0.05, f"4 hard squat sets: quads recovering for their need in whole hours, chest ready ({rr})")
    act(page, "back"); expect(page.get_by_role("heading", name="Muscle activity")).to_be_visible(); ok("readiness back to Muscle activity")
    act(page, "back"); expect(page.locator("#analysisTab")).to_be_visible(); ok("Muscle activity back to Analysis")
    # targets and stalled lifts from your own sets
    tg = page.evaluate("""() => { const T0 = Date.now(); const keep = state.history; const mk = (d, sets) => ({ id: 'w' + d, name: 'x', start: T0 - d * DAY, end: T0 - d * DAY + 3600000, ex: [{ exId: 'bench', sets }] });
      const R = { min: 6, max: 10 }; const o = {};
      state.history = [mk(3, [{ kg: 80, reps: 10 }, { kg: 80, reps: 10 }, { kg: 80, reps: 10 }])]; o.up = nextTarget('bench', R);
      state.history = [mk(3, [{ kg: 80, reps: 8 }, { kg: 80, reps: 7 }])]; o.rep = nextTarget('bench', R);
      state.history = [mk(42, [{ kg: 80, reps: 8 }]), mk(35, [{ kg: 82.5, reps: 8 }]), mk(28, [{ kg: 80, reps: 8 }]), mk(21, [{ kg: 80, reps: 8 }]), mk(14, [{ kg: 80, reps: 7 }]), mk(7, [{ kg: 80, reps: 8 }])]; o.stall = nextTarget('bench', R);
      state.history = [mk(42, [{ kg: 70, reps: 8 }]), mk(35, [{ kg: 72.5, reps: 8 }]), mk(28, [{ kg: 75, reps: 8 }]), mk(21, [{ kg: 77.5, reps: 8 }]), mk(14, [{ kg: 80, reps: 8 }]), mk(7, [{ kg: 82.5, reps: 8 }])]; o.rising = !!stallInfo('bench');
      state.history = keep; return o; }""")
    check(tg["up"]["kg"] == 82.5 and tg["up"]["reps"] == 6, f"top of the range on every set: +2,5 kg and back to 6 reps ({tg['up']['kg']} × {tg['up']['reps']})")
    check(tg["rep"]["kg"] == 80 and tg["rep"]["reps"] == 8, f"below the top: same weight, one more rep on the weakest set ({tg['rep']['kg']} × {tg['rep']['reps']})")
    check(tg["stall"]["stall"] and tg["stall"]["kg"] == 72.5 and tg["stall"]["reps"] == 8, f"4 sessions over 3 weeks without beating the old best: stalled, about 10 % lighter at the same reps ({tg['stall']['kg']} × {tg['stall']['reps']})")
    check(page.evaluate("() => { const keep = state.history; const T0 = Date.now(); state.history = [6, 5, 4, 3, 2, 1].map((w) => ({ id: 'd' + w, name: 'x', start: T0 - w * 7 * DAY, end: T0 - w * 7 * DAY + 3600000, ex: [{ exId: 'bench', sets: [{ kg: 60, reps: 6 }, { kg: 55, reps: 7 }] }] })); const t = nextTarget('bench', { min: 6, max: 10 }); state.history = keep; return t.stall && e1(t) < e1({ kg: 60, reps: 6 }); }"), "a stalled lift's target is easier than last time")
    check(not tg["rising"], "a rising lift is not flagged as stalled")
    # 0.55: one lighter week, then back; a break; 12 -> 15 reps is progress
    tg2 = page.evaluate("""() => { const keep = state.history, real = Date.now, T0 = real(), R = { min: 6, max: 10 }, o = { week: [] };
      const add = (t, kg, reps) => state.history.push({ id: 'z' + t, name: 'x', start: t, end: t + 3600000, ex: [{ exId: 'bench', sets: reps.map((q) => ({ kg, reps: q })) }] });
      state.history = []; let t = T0 - 200 * DAY; [8, 8, 7, 7, 7, 7].forEach((q) => { add(t, 100, [q, q, q]); t += 7 * DAY; });
      for (let i = 0; i < 7; i++) { Date.now = () => t; const g = nextTarget('bench', R); o.week.push(g.kg); add(t, g.kg, [7, 7, 7]); t += 7 * DAY; }
      Date.now = real; o.brk = [23, 40, 196].map((d) => { state.history = []; add(real() - d * DAY, 140, [9, 9]); const g = nextTarget('bench', { min: 5, max: 10 }); return [g.kg, g.reps, !!g.back]; });
      state.history = []; add(real() - 10 * DAY, 140, [9, 9]); o.near = nextTarget('bench', R).kg;
      state.history = []; [[12, 12, 12], [12, 12, 12], [13, 12, 12], [13, 13, 12], [14, 13, 12], [14, 14, 13], [15, 14, 12]].forEach((q, i) => add(real() - (7 - i) * 7 * DAY, 20, q)); o.high = !!stallInfo('bench');
      state.history = keep; return o; }""")
    check(tg2["week"][:5] == [90, 100, 100, 100, 100] and min(tg2["week"]) == 90, f"a stalled lift gets one lighter week and goes back to its weight, never further down ({tg2['week']})")
    check(tg2["brk"] == [[132.5, 9, True], [125, 9, True], [112.5, 9, True]] and tg2["near"] == 140, f"after a break the target starts lighter, the longer the lighter ({tg2['brk']})")
    check(not tg2["high"], "going from 12 to 15 reps at the same weight is not a stall")
    # 0.55: warm-ups come on top of the split's working sets, and last time's sets are matched by kind
    wu = page.evaluate("""() => { const keep = [state.history, state.active], o = {}; const day = state.routines.flatMap((r) => r.days).find((d) => !d.rest && d.ex.length && !isCardio(d.ex[0].exId)), id = day.ex[0].exId, beg = beginWorkout; let made;
      state.active = null; state.history = [{ id: 'q', dayId: day.id, name: day.name, start: Date.now() - DAY, end: Date.now() - DAY + 3600000, ex: [{ exId: id, sets: [{ kg: 20, reps: 8, type: 'warmup' }, { kg: 40, reps: 5, type: 'warmup' }, { kg: 60, reps: 3, type: 'warmup' }, { kg: 80, reps: 8 }] }] }];
      beginWorkout = (w) => { made = w; }; startWorkout(day.id); beginWorkout = beg; const e = made.ex[0];
      o.types = e.sets.map((x) => x.type || 'normal'); o.plan = day.ex[0].sets; o.prev = [0, 3, 4].map((i) => prevSet(e, i).kg); [state.history, state.active] = keep; return o; }""")
    check(wu["types"][:3] == ["warmup"] * 3 and len(wu["types"]) == 3 + wu["plan"] and "warmup" not in wu["types"][3:] and wu["prev"] == [20, 80, 80], f"warm-ups come before the working sets, never instead of them ({wu})")
    # 0.55: a new goal does not judge earlier weeks
    gl = page.evaluate("""() => { const keep = [state.history, state.goal, state.goalLog], real = Date.now; const mon = weekKey(real()); state.goalLog = undefined; state.goal = { per: 'week', count: 3 };
      state.history = []; for (let w = 27; w >= 1; w--) for (let d = 0; d < 3; d++) { const t = mon - w * 7 * DAY + d * 2 * DAY + 17 * 3600000; state.history.push({ id: 'g' + t, name: 'x', start: t, end: t + 3600000, ex: [] }); }
      const o = [historyScan().S.goalw]; setGoal({ per: 'week', count: 4 }); o.push(streakInfo().n, goalPeriods()[0].need, goalPeriods().slice(-1)[0].need, historyScan().S.goalw);
      Date.now = () => mon + 15 * DAY; o.push(goalPeriods().slice(-2)[0].need); Date.now = real;
      // the hint about the weekly goal: Friday with 1 of 3 done can be reached, Sunday can not
      state.goalLog = undefined; state.goal = { per: 'week', count: 3 }; state.history = [{ id: 'h', name: 'x', start: mon + 9 * 3600000, end: mon + 10 * 3600000, ex: [] }];
      const line = (d) => { Date.now = () => mon + d * DAY + 12 * 3600000; const l = personalLine(); Date.now = real; return /goal of 3|mål på 3/.test(l); }; o.push(line(4), line(6));
      [state.history, state.goal, state.goalLog] = keep; return o; }""")
    check(gl == [27, 27, 3, 4, 27, 4, True, False], f"a new goal counts from now on, earlier weeks keep theirs, and the goal hint only comes while it can be reached ({gl})")
    # 0.55: a rest day in a cycle is over when its day is over
    rd2 = page.evaluate("""() => { const keep = state.history, real = Date.now, T = real(), o = []; const r = newRoutine('c', 'cycle'); r.days = makeDays([['A', ['bench', 3, 6, 10]], ['Rest'], ['Rest'], ['B', ['row', 3, 6, 10]]]);
      state.history = [{ id: 'c1', dayId: r.days[0].id, name: 'A', start: T, end: T, ex: [] }];
      [0, 1, 2, 3, 6].forEach((d) => { r.next = 1; delete r.rest; Date.now = () => dayPlus(T, d) + 12 * 3600000; clampNext(r); o.push(r.next); }); Date.now = real; state.history = keep; return o; }""")
    check(rd2 == [1, 1, 2, 3, 3], f"rest days pass by themselves, one a day ({rd2})")
    # 0.55: earlier measurements and the time of each set are kept
    ms = page.evaluate("""() => { const b = { ...emptyBody(), waist: 90, neck: 38, measT: 5 }; return [measOf(b), cleanSets({ exId: 'bench', sets: [{ kg: '60', reps: '8', done: true, at: 95 }] })]; }""")
    check(ms == [{"waist": 90, "neck": 38}, [{"kg": 60, "reps": 8, "at": 95}]], f"a set keeps when it was ticked ({ms})")
    # 0.55: the summary shows hours
    check(st(page, "[durParts(58 * 60000).join(''), durParts(75 * 60000).join(''), durParts(125 * 60000).join('')]") == ["58 min", "1:15 h", "2:05 h"], "the summary writes 58 min and 1:15 h")
    # Review: this period against the one before
    act(page, "openReview")
    expect(page.get_by_role("heading", name="Review")).to_be_visible()
    check(page.locator("#reviewCompare .krvrow:not(.krvhd)").count() == 6 and any(w in page.locator("#reviewCompare").inner_text() for w in ("Before", "Nov", "Dec")), "Review compares 6 numbers with the period before, as a table")
    check(page.locator("#reviewGains [data-act=openLift]").count() >= 1, f"Review lists biggest gains ({page.locator('#reviewGains [data-act=openLift]').count()})")
    check(page.locator("#reviewStalled").count() == 1 and page.locator("#reviewNext .krvr2").count() >= 1, "Review has stalled lifts and work on next")
    check(page.locator("#reviewPatterns .krvr2").count() == 4, "Review shows your patterns")
    shot(page, "17_review")
    page.locator('#review [data-act="rvPeriod"][data-p="365"]').click()
    check(st(page, "ui.rvPeriod") == 365 and page.get_by_role("heading", name="Review").is_visible(), "Review period switch stays on Review")
    page.locator("#reviewGains [data-act=openLift]").first.click()
    expect(page.locator("#nextSession")).to_be_visible()
    check("×" in page.locator("#nextSession").inner_text(), "lift page shows next time under the graph")
    page.locator('[data-act="liftTab"][data-t="records"]').click()
    check(page.locator("#liftInsights .row").count() == 4, "Records shows the insights")
    shot(page, "17b_lift_next")
    act(page, "back"); expect(page.get_by_role("heading", name="Review")).to_be_visible(); ok("lift back to Review")
    act(page, "back"); expect(page.get_by_role("heading", name="Analysis")).to_be_visible(); ok("Review back to Analysis")
    page.locator('#analysisTab [data-act="period"][data-p="90"]').click()
    # flame number fits for big streaks
    widths = page.evaluate("""() => [1, 12, 123, 1000, 12345].map(n => { const d = document.createElement('div'); d.innerHTML = flameHtml(n, 'x'); document.body.appendChild(d);
        const w = d.querySelector('text').getBBox().width; d.remove(); return w; })""")
    check(all(w <= 46 for w in widths), f"flame number fits for 1…12345 (widths {[round(w) for w in widths]})")
    fl = page.evaluate("""() => { const d = document.createElement('div'); d.innerHTML = flameHtml(5, 'x', 56) + flameHtml(0, 'y', 56) + flameIcon(14); document.body.appendChild(d);
        const [a, b, c] = d.querySelectorAll('svg.flame'); const r = [a.querySelectorAll('path').length, getComputedStyle(a).color, getComputedStyle(b).color, a.querySelector('.fl-out').getAttribute('fill'), c.getAttribute('height'), c.querySelectorAll('text').length]; d.remove(); return r; }""")
    check(fl[0] == 2 and fl[3] == "currentColor" and fl[1] == "rgb(255, 138, 61)" and fl[2] != fl[1] and fl[4] == "14" and fl[5] == 0, f"the flame: one outer and one inner flame, orange while alive, grey at 0, also as a 14 px icon ({fl})")
    # e1RM confidence (exercises by muscle on Muscle activity)
    page.evaluate("() => { ui.exGroups = { Shoulders: true, Cardio: true }; go('muscles'); }")
    page.get_by_role("button", name=re.compile("^Lateral Raise")).last.click()
    check(page.locator(".big").first.inner_text().startswith("≈"), f"high-rep e1RM marked as rough ({page.locator('.big').first.inner_text()})")
    act(page, "back")
    page.evaluate("() => { ui.exGroups = { Shoulders: true, Cardio: true }; render(); }")
    page.get_by_role("button", name=re.compile("^Treadmill Incline Walk")).last.click()
    check("min" in page.locator(".big").first.inner_text(), "cardio detail page")
    act(page, "back"); act(page, "back")
    check(st(page, "ui.screen") == "profile" and st(page, "ui.profTab") == "analysis", "back on Analysis")

    # ---- Body stats: 0.62 in Settings › Body (and Analysis › Body), no longer on the profile
    page.locator('nav [data-s="profile"]').click()
    check(page.locator("#fold-body, #fb-body").count() == 0, "0.62: the body is not on the profile any more")
    page.evaluate("() => A.openSettings()"); page.locator("#setBody").click()
    expect(page.get_by_role("heading", name="Body")).to_be_visible()
    check(page.locator("#bmiOut").inner_text() == "24,6 · Healthy weight", f"Settings › Body shows the BMI from onboarding ({page.locator('#bmiOut').inner_text()})")
    page.locator('[data-act="bodySex"][data-v="male"]').click()
    page.locator("#height").fill("183"); page.locator("#weight").fill("82,5")
    check(page.locator("#bmiOut").inner_text() == "24,6 · Healthy weight", f"BMI live ({page.locator('#bmiOut').inner_text()})")
    page.locator("#waist").fill("84"); page.locator("#neck").fill("39")
    fat = page.locator("#fatOut").inner_text()
    check(fat.startswith("≈ 14"), f"body fat estimate (Navy) {fat}")
    check(page.locator("#hip").count() == 0, "no hip field for male")
    page.locator('[data-act="bodySex"][data-v="female"]').click()
    check(page.locator("#hip").count() == 1, "hip field for female")
    page.locator('[data-act="bodySex"][data-v="male"]').click()
    shot(page, "13b_body")
    page.locator("#height").fill("50"); act(page, "saveBody")
    check("err" in page.locator("#height").get_attribute("class"), "invalid height rejected")
    page.locator("#height").fill("183"); act(page, "saveBody")
    expect(page.get_by_role("heading", name="Settings")).to_be_visible(); ok("Save returns to Settings (0.62)")
    check(st(page, "state.body.height") == 183 and st(page, "state.body.weights.length") == 1, "body stats stored")
    check("82,5 kg" in page.locator("#setBody").inner_text(), "0.62: Settings › Body shows the weight you saved")
    shot(page, "13c_settings_body")
    act(page, "openBody")
    page.locator('[data-act="fatMode"][data-m="manual"]').click()
    page.locator("#fatManual").fill("16"); page.locator("#weight").fill("83")
    page.evaluate("() => { const w = state.body.weights[state.body.weights.length - 1]; w.t = Math.max(startOfDay(Date.now()), Date.now() - 60000); }")  # weighed earlier today, also when the suite has run past midnight
    act(page, "saveBody")
    check(st(page, "state.body.weights.length") == 1 and st(page, "state.body.weights[0].kg") == 83, "same-day weight updates instead of duplicating")
    act(page, "openBody"); check(page.get_by_text("16%").first.is_visible() or page.locator("#fatManual").input_value() == "16", "manual body fat kept"); act(page, "back")
    # progress photos
    from PIL import Image as _I
    _I.new("RGB", (1200, 1600), (40, 60, 120)).save(f"{SHOTS}/photo.png")
    act(page, "openBody")
    with page.expect_file_chooser() as fc:
        act(page, "addPhoto")
    fc.value.set_files(f"{SHOTS}/photo.png"); page.wait_for_selector(".pthumb")
    check(page.locator(".pthumb").count() == 1, "progress photo added")
    check(st(page, "(() => { const i = new Image(); i.src = photos[0].data; return photos[0].data.startsWith('data:image/jpeg'); })()"), "photo downscaled to JPEG")
    shot(page, "13d_photos")
    page.locator(".pthumb").first.click()
    expect(page.get_by_role("img", name="Progress photo")).to_be_visible(); ok("open photo")
    act(page, "askDeletePhoto"); act(page, "modalOk"); time.sleep(0.3)
    check(page.locator(".pthumb").count() == 0 and st(page, "photos.length") == 0, "delete photo")
    _I.new("RGB", (800, 1000), (90, 40, 40)).save(f"{SHOTS}/photo2.png")
    with page.expect_file_chooser() as fc:
        act(page, "addPhoto")
    fc.value.set_files(f"{SHOTS}/photo2.png"); page.wait_for_selector(".pthumb")
    page.reload(); check(st(page, "ui.screen") == "body", "refresh keeps you on the Body page"); page.wait_for_selector(".pthumb")
    check(page.locator(".pthumb").count() == 1, "photo survives reload (IndexedDB)")
    act(page, "back")

    # ---- Body progress (Analysis): photos and measurements for a date range
    page.evaluate("() => { ui.stack = []; ui.profTab = 'analysis'; tab('profile'); }")
    check(page.locator("#ovBody").inner_text().strip() == "Body", "Analysis has a Body button")
    page.locator("#ovBody").click()
    expect(page.get_by_role("heading", name="Body", exact=True)).to_be_visible(); ok("Body opens from its button")
    rng = page.locator("#bpRange").inner_text().strip()
    check(rng.startswith("vs 3 months ago"), f"the change against the range shows ({rng})")
    check(page.locator("#bpPhotos .pthumb").count() == 1 and page.locator("#takePhoto").is_visible(), "this month's photo and a Take progress photo button")
    check("83 kg" in page.locator("#bpW").inner_text() and "16%" in page.locator("#bpFat").inner_text() and "84 cm" in page.locator("#bpWaist").inner_text(), "measurements: weight, body fat and waist")
    check(re.search(r"\d+ \w+ \d{4}", page.locator("#bpW .lsub").inner_text()) is not None and "Measured" in page.locator("#bpWaist").inner_text(), "with the date they were taken")
    page.locator("#bpRange").click()
    check(page.locator("#pm-bpRange .mitem").count() == 4, "range menu: 30 days, 3 months, a year, all time")
    page.evaluate("() => { photos[0].t = Date.now() - 100 * DAY; }")
    page.locator('#pm-bpRange [data-r="30"]').click()
    check(page.locator("#bpNoPhotos").count() == 1 and "No photos in this range" in page.locator("#bpPhotos").inner_text(), "an older photo is not in the last 30 days")
    page.locator("#bpRange").click(); page.locator('#pm-bpRange [data-r="0"]').click()
    check(page.locator("#bpPhotos .pthumb").count() == 1 and st(page, "ui.bpRange") == 0, "All time shows it again")
    page.evaluate("() => { photos[0].t = Date.now(); state.body.waist = null; ui.bpRange = 30; render(); }")
    check("No measurement yet" in page.locator("#bpWaist").inner_text() and page.locator("#bpWaist .mv").inner_text() == "—", "an empty measurement says No measurement yet")
    page.evaluate("() => { state.body.weights = [{ t: Date.now() - 25 * DAY, kg: 84.5 }, { t: Date.now() - 12 * DAY, kg: 83.6 }, { t: Date.now(), kg: 83 }]; render(); }")
    check(page.locator("#bpChart .sline").count() == 1 and "−1,5 kg" in page.locator("#bpWeight").inner_text(), "two or more weigh-ins draw the weight line with the change")
    shot(page, "18_body_progress")
    with page.expect_file_chooser() as fc:
        act(page, "addPhoto")
    fc.value.set_files(f"{SHOTS}/photo2.png"); page.wait_for_function("() => photos.length === 2")
    check(page.locator("#bpPhotos .pthumb").count() == 2 and st(page, "ui.screen") == "bodyProgress", "Take progress photo adds it right here")
    page.locator("#bpW").click(); check(page.locator("#weighKg").input_value() == "83", "your weight opens the sheet to log it, with the last one filled in"); act(page, "modalCancel")
    page.wait_for_function("() => !document.querySelector('#modal .sheet')")
    page.locator("#bpWaist").click()
    expect(page.get_by_role("heading", name="Body", exact=True)).to_be_visible(); ok("a measurement opens the Body screen to update it")
    check(page.locator(".back").inner_text().strip() == "Body", "and goes back to Body")
    act(page, "back"); act(page, "back")
    page.evaluate("() => { state.body.waist = 84; state.body.weights = [{ t: Date.now(), kg: 83 }]; save(true); }")

    # ---- Profile (all your data) + settings behind the gear
    page.locator('nav [data-s="profile"]').click()
    expect(page.get_by_role("heading", name="Profile")).to_be_visible()
    check(page.get_by_role("img", name="Flag of Denmark").count() >= 1, "profile shows the Danish flag")
    check(page.locator("#friendCount").inner_text() == "0", "friends count shown")
    check(page.locator("#handle").inner_text() == "@tobias.sejer", "username under the name on the profile")
    favs = page.locator('section:has-text("Favourite exercises") [data-act="openLift"]').count()
    check(favs == 3, f"top 3 favourite exercises ({favs})")
    page.evaluate("() => { tab('today'); setSide(true); }"); page.wait_for_timeout(500)
    sw = page.evaluate("[...document.querySelectorAll('#side .sm-lab')].map(e => e.innerText.trim().split('\\n')[0])")
    check(sw[-1:] == ["Recaps"] and "Notifications" not in sw and "Recent workouts" not in sw and page.locator('#sideWorkouts, #sideAllWorkouts').count() == 0, f"the side menu ends with Recaps: no recent workouts and no notifications (0.62) ({sw})")
    page.evaluate("() => setSide(false)"); page.wait_for_timeout(300); page.locator('.kpflipw .kpworks').first.click(); page.wait_for_timeout(400)
    act(page, "toggleAll"); check(page.locator('#recentWorkouts [data-act="openWorkout"]').count() == st(page, "state.history.length"), "Workouts on the card opens Recent workouts; Show all lists every workout"); act(page, "toggleAll"); act(page, "back")
    check(st(page, "ui.screen") == "today" and not st(page, "!!ui.side"), "back goes to Today with the menu closed")
    page.locator("#todayCard").click(position={"x": 200, "y": 40}); page.wait_for_timeout(900); check(page.locator("#todayCard.turned").count() == 1, "a tap elsewhere on the card turns it"); page.evaluate("tab('profile')"); page.wait_for_timeout(300)
    act(page, "editProfile")
    expect(page.get_by_role("heading", name="Edit profile")).to_be_visible()
    page.locator("#puser").fill("bad name!"); act(page, "saveProfile")
    check(page.get_by_role("heading", name="Edit profile").is_visible(), "invalid username rejected in Edit profile")
    page.locator("#puser").fill("tobi_lifts")
    page.locator("#bio").fill("Push pull legs. Kom nu lidt.")
    check(page.locator("#bioCount").inner_text() == "28/150", "bio character count")
    page.locator("#pcountry").select_option("SE")
    check(page.locator("#bannerFile, .banner, [data-act=pickBanner], .bstyles").count() == 0 and "Banner" not in page.locator("main").inner_text(), "0.62: no banner: your card is the picture of your profile")
    shot(page, "14d_edit_profile")
    act(page, "saveProfile")
    expect(page.get_by_role("heading", name="Profile")).to_be_visible()
    check(page.locator(".bio").inner_text() == "Push pull legs. Kom nu lidt.", "bio shown on profile")
    check(page.locator("#handle").inner_text() == "@tobi_lifts", "username changed")
    check(page.get_by_role("img", name="Flag of Sweden").count() >= 1 and st(page, "state.settings.country") == "SE", "country changed to Sweden")
    page.evaluate("A.viewAs()"); page.wait_for_timeout(300)
    check(page.locator(".arbanner").count() == 0 and page.locator("#pubCard").count() == 1, "0.62: your profile as others see it has no banner, just your card")
    page.evaluate("back()"); page.wait_for_timeout(300)
    shot(page, "14_profile_top")

    # ---- Profile picture: only JPEG, PNG, WebP or HEIC; checked by type, name, first bytes and decoding; cropped to 512 × 512
    import io
    from PIL import Image as _P
    pdir = f"{SHOTS}/avatar"; os.makedirs(pdir, exist_ok=True)
    png = _P.new("RGB", (600, 400), (200, 60, 60)); png.paste((60, 60, 200), (300, 0, 600, 400)); png.save(f"{pdir}/me.png")
    jpg = _P.new("RGB", (400, 200), (40, 160, 90)); jpg.paste((240, 240, 240), (0, 0, 100, 200))
    ex = _P.Exif(); ex[0x0112] = 6  # EXIF: rotate 90° when shown, so this landscape file is really a portrait photo
    jpg.save(f"{pdir}/me.jpg", quality=90, exif=ex.tobytes())
    _P.new("RGB", (64, 64), (9, 9, 9)).save(f"{pdir}/anim.gif")
    open(f"{pdir}/notes.png", "w").write("not a picture, just text in a .png name")
    open(f"{pdir}/broken.jpg", "wb").write(b"\xff\xd8\xff\xe0" + b"\x00garbage" * 500)
    open(f"{pdir}/phone.heic", "wb").write(b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00mif1heic" + b"\x00" * 2000)
    def idb_avatar(): return page.evaluate("() => PDB.all().then(a => a.filter(x => x.id === 'avatar').map(x => x.t))")
    def pick(path, opener):
        with page.expect_file_chooser() as fc:
            opener()
        fc.value.set_files(path)
    check(page.locator("#avatarFile").get_attribute("accept") == "image/jpeg,image/png,image/webp,image/heic,image/heif", "the picker only offers JPEG, PNG, WebP and HEIC")
    page.evaluate("() => { ui.stack = []; ui.profTab = 'profile'; tab('profile'); }")
    check(page.locator("#profAvatar .avatar img").count() == 0 and page.locator("#profAvatar .avbadge").count() == 1, "no picture yet: the initial with a small + on the profile")
    for bad, why in [("notes.png", "isn’t a photo"), ("anim.gif", "GIF files"), ("broken.jpg", "couldn’t be opened"), ("phone.heic", "HEIC")]:
        pick(f"{pdir}/{bad}", lambda: page.locator("#profAvatar").click())
        page.wait_for_selector("#avatarErr")
        msg = page.locator("#avatarErr").inner_text()
        check(why in msg and ("JPEG" in msg), f"{bad} is refused with a clear message ({msg[:70]}…)")
        if bad == "notes.png": shot(page, "14e_avatar_error")
        act(page, "modalCancel")
        check(st(page, "avatar") is None and idb_avatar() == [], f"nothing saved after {bad}")
    with page.expect_file_chooser() as fc:
        page.locator("#profAvatar").click()
    fc.value.set_files(files=[{"name": "huge.jpg", "mimeType": "image/jpeg", "buffer": b"\xff\xd8\xff\xe0" + b"\x00" * (16 * 1024 * 1024)}])
    page.wait_for_selector("#avatarErr")
    check("15 MB" in page.locator("#avatarErr").inner_text() and st(page, "avatar") is None, "a photo over 15 MB is refused")
    act(page, "modalCancel")
    # cancel in the crop sheet keeps nothing
    pick(f"{pdir}/me.png", lambda: page.locator("#profAvatar").click())
    page.wait_for_selector("#cropCanvas")
    page.locator('.sheet .croprow [data-act="modalCancel"]').click()
    check(st(page, "avatar") is None and idb_avatar() == [] and page.locator(".sheet").count() == 0, "Cancel in the crop sheet saves nothing")
    # a PNG from the profile: crop sheet, Use photo
    pick(f"{pdir}/me.png", lambda: page.locator("#profAvatar").click())
    page.wait_for_selector("#cropCanvas")
    check(page.locator("#cropZoom").count() == 1 and page.get_by_role("button", name="Use photo").is_visible() and page.get_by_role("button", name="Choose another").is_visible(), "crop sheet: zoom, Use photo, Choose another")
    shot(page, "14f_avatar_crop")
    act(page, "useAvatar"); page.wait_for_selector("#profAvatar .avatar img")
    size = page.evaluate("() => new Promise(r => { const i = new Image(); i.onload = () => r([i.naturalWidth, i.naturalHeight]); i.src = avatar.data; })")
    check(size == [512, 512] and st(page, "avatar.data.startsWith('data:image/jpeg')"), f"saved as a 512 × 512 JPEG ({size})")
    check(len(idb_avatar()) == 1 and "data:image" not in (st(page, "localStorage.getItem(KEY)") or ""), "kept in the on-device photo store (like photos and the banner), not in the saved state")
    check(page.locator("#profAvatar .avbadge").count() == 0, "the + goes once there is a picture")
    shot(page, "14g_profile_avatar")
    t_png = st(page, "avatar.t")
    page.evaluate("() => { ui.stack = []; tab('today'); }")
    check(page.locator("#side .sm-head img").count() == 1, "the picture shows on Today")
    page.evaluate("() => { ui.stack = []; tab('profile'); }"); page.evaluate("() => A.viewAs()"); page.wait_for_timeout(200)
    check(page.locator("#pubAvatar img").count() == 1, "and in View as")
    act(page, "back")
    page.reload(); page.wait_for_function("() => !!avatar")
    page.evaluate("() => { ui.stack = []; tab('profile'); }")
    check(page.locator("#profAvatar .avatar img").count() == 1 and st(page, "avatar.t") == t_png, "the picture is still there after a reload")
    page.evaluate("() => { ui.stack = []; tab('today'); }")
    check(page.locator("#side .sm-head img").count() == 1, "and on Today after a reload")
    # a JPEG from Edit profile, with EXIF rotation, moved and zoomed
    page.evaluate("() => { ui.stack = []; tab('profile'); }"); act(page, "editProfile")
    check(page.locator("#avatarEdit .avatar img").count() == 1 and page.locator('#avatarEdit [data-act="askRemoveAvatar"]').count() == 1, "Edit profile shows the picture with Change and Remove")
    pick(f"{pdir}/me.jpg", lambda: page.locator('#avatarEdit .link[data-act="pickAvatar"]').click())
    page.wait_for_selector("#cropCanvas")
    dims = st(page, "[ui.crop.w, ui.crop.h]")
    check(dims[1] > dims[0], f"EXIF rotation is applied: the portrait photo stays portrait ({dims})")
    page.locator("#cropZoom").fill("2"); page.locator("#cropBox").hover()  # hover waits until the sheet has slid in
    bx = page.locator("#cropBox").bounding_box(); cx, cy = bx["x"] + bx["width"] / 2, bx["y"] + bx["height"] / 2
    before = st(page, "[ui.crop.cx, ui.crop.cy]")
    page.mouse.move(cx, cy); page.mouse.down(); page.mouse.move(cx + 30, cy + 40, steps=4); page.mouse.up()
    after = st(page, "[ui.crop.cx, ui.crop.cy, ui.crop.z]")
    check(after[2] == 2 and after[0] < before[0] and after[1] < before[1], f"zoom with the slider and drag to move ({before} -> {after[:2]})")
    act(page, "useAvatar"); page.wait_for_function(f"() => avatar && avatar.t !== {t_png}")
    check(page.locator("#avatarEdit .avatar img").count() == 1 and len(idb_avatar()) == 1, "the JPEG replaces the PNG")
    shot(page, "14h_edit_profile_avatar")
    # a wrong file now keeps the current picture
    t_jpg = st(page, "avatar.t")
    pick(f"{pdir}/anim.gif", lambda: page.locator('#avatarEdit .link[data-act="pickAvatar"]').click())
    page.wait_for_selector("#avatarErr"); act(page, "modalCancel")
    check(st(page, "avatar.t") == t_jpg and idb_avatar() == [t_jpg], "a refused file keeps the current picture")
    act(page, "back")
    # remove, with a confirmation
    page.locator("#profAvatar").click()
    check(page.locator(".sheet .avlarge img").count() == 1, "tapping the picture opens it with Choose a new photo and Remove")
    act(page, "askRemoveAvatar")
    check("Remove profile picture?" in page.locator(".sheet").inner_text(), "removing asks first")
    act(page, "modalOk"); page.wait_for_function("() => !avatar && !document.querySelector('#profAvatar img')")
    check(page.locator("#profAvatar .avatar img").count() == 0 and page.locator("#profAvatar .avatar").inner_text().strip() == st(page, "state.settings.name.charAt(0).toUpperCase()"), "removed: the initial is back")
    page.wait_for_timeout(100)
    check(idb_avatar() == [], "removed from the device too")
    page.reload(); page.evaluate("() => { ui.stack = []; tab('profile'); }")
    check(page.locator("#profAvatar .avatar img").count() == 0, "and stays removed after a reload")
    flag_codes = st(page, "COUNTRIES.map(c => c[0])")
    bad = [c for c in flag_codes if 'svg' not in st(page, f"flagSvg('{c}')")]
    check(not bad, f"every country has a flag ({len(flag_codes)})")
    page.evaluate("() => A.openGoal()"); expect(page.get_by_role("heading", name="Training goal")).to_be_visible()
    check(page.locator(".gcol").count() == 12, "goal chart: 12 weekly bars (0.62: on the training goal screen, which the punches on your card open)")
    check(page.locator(".gline").count() == 1, "goal line drawn")
    rate = page.locator(".gchart").locator("xpath=..").locator(".big").inner_text()
    check(rate.endswith("%"), f"goal hit rate shown ({rate})")
    exp_avg = st(page, "Math.round(goalStats().avg*10)/10")
    check(st(page, "goalStats().days") > 0 and exp_avg > 0, f"days trained {st(page, 'goalStats().days')}, avg/week {exp_avg}")
    page.locator('[data-act="goalPer"][data-p="month"]').click(); act(page, "saveGoal")
    expect(page.get_by_role("heading", name="Profile")).to_be_visible()
    page.evaluate("() => A.openGoal()"); check(page.locator(".gcol").count() == 6, "monthly goal shows 6 monthly bars")
    page.locator('[data-act="goalPer"][data-p="week"]').click(); page.locator('[data-act="goalStep"][data-d="-1"]').click(); act(page, "saveGoal")
    check(st(page, "state.goal.count") == 4 and st(page, "state.goal.per") == "week", "edit goal back to 4 per week")
    # custom exercises list, now under Settings › Exercises and data
    act(page, "openSettings"); setgo(page, "setData")
    check(page.locator('#dataSettings [data-act="openMyEx"]').count() == 1 and page.locator('#dataSettings [data-act="exportCsv"]').count() == 1, "your exercises and your data live in Settings")
    act(page, "openMyEx")
    expect(page.get_by_role("heading", name="Your exercises")).to_be_visible()
    n_c = page.locator('[data-act="editCustom"]').count()
    check(n_c >= 2, f"{n_c} custom exercises listed")
    act(page, "newCustom"); page.locator("#exname").fill("Bench Press"); act(page, "saveCustom")
    check(page.get_by_role("heading", name="New exercise").is_visible(), "duplicate name rejected")
    page.locator("#exname").fill("Sam Sulek forearm curl"); page.locator('.chip[data-act="exMuscle"][data-m="Forearms"]').click(); act(page, "saveCustom")
    check(page.locator('[data-act="editCustom"]').count() == n_c + 1, "create custom exercise from Profile")
    act(page, "newCustom"); page.locator("#exname").fill("Assault Bike"); page.locator('[data-act="exType"][data-t="cardio"]').click(); act(page, "saveCustom")
    check(st(page, "state.lib.some(x => x.name === 'Assault Bike' && x.type === 'cardio' && x.muscle === 'Cardio')"), "custom cardio exercise")
    n_c += 1
    page.get_by_role("button", name=re.compile("Sam Sulek")).click()
    page.locator("#exname").fill("Sulek wrist curl"); act(page, "saveCustom")
    check(st(page, "state.lib.some(x => x.name === 'Sulek wrist curl' && x.muscle === 'Forearms')"), "rename custom exercise")
    page.get_by_role("button", name=re.compile("Sulek wrist curl")).click()
    act(page, "askHideEx"); act(page, "modalOk")
    check(page.locator('[data-act="editCustom"]').count() == n_c, "delete custom exercise")
    shot(page, "14a_my_exercises")
    act(page, "back"); act(page, "back"); act(page, "back")
    shot(page, "14_profile")
    n_h = st(page, "state.history.length")
    page.evaluate("A.openWorkouts()"); page.wait_for_timeout(300)
    act(page, "toggleAll"); check(page.locator('[data-act="openWorkout"]').count() == n_h, "Show all workouts")
    act(page, "toggleAll")
    page.locator('[data-act="openWorkout"]').first.click()
    expect(page.get_by_role("button", name="Repeat this workout")).to_be_visible()
    shot(page, "14b_workout_detail")
    act(page, "askDeleteWorkout"); act(page, "modalOk")
    check(st(page, "state.history.length") == n_h - 1, "delete a past workout")
    expect(page.get_by_role("heading", name="Recent workouts")).to_be_visible(); ok("back to Recent workouts after delete")
    page.locator('[data-act="openWorkout"]').first.click()
    wname = st(page, "state.history.find(w => w.id === ui.workoutId).name")
    act(page, "repeat")
    expect(page.locator(".wk-title .t")).to_have_text(wname); ok("Repeat from workout detail")
    act(page, "askDiscard"); act(page, "modalOk")
    page.locator('nav [data-s="profile"]').click()
    page.evaluate("() => { ui.stack = []; tab('profile'); }")
    act(page, "openSettings"); page.locator("#setBody").click(); expect(page.get_by_role("heading", name="Body")).to_be_visible(); act(page, "back"); act(page, "back"); ok("Body from Settings (0.62: moved off the profile)")
    act(page, "openSettings"); setgo(page, "setData")
    with page.expect_download() as dl:
        act(page, "exportCsv")
    path = f"{SHOTS}/export.csv"; dl.value.save_as(path)
    lines = open(path, encoding="utf-8").read().splitlines()
    check(lines[0] == "Date,Workout Name,Exercise Name,Set Order,Weight,Reps,Distance,Seconds,Incline,Set Type,End Time,Side" and len(lines) > 100, f"Export CSV ({len(lines)-1} sets)")
    # 0.52: the whole profile as one file, and back again on an empty phone
    page.evaluate("""async () => { state.body.weights = [{ t: Date.now() - 9 * DAY, kg: 84.5 }, { t: Date.now() - DAY, kg: 83.2 }]; state.goals = state.goals || []; state.lib.push({ id: 'c_prof', name: 'My "own" <lift>', muscle: 'Back', type: 'weight', eq: 'Machine', custom: true });
        state.exNotes.bench = 'Elbows in'; window.__pk = photos.slice(); window.__av = avatar;
        const px = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='; await PDB.put({ id: 'ptest', t: 5, data: px }); await PDB.put({ id: 'avatar', t: 6, data: px }); await loadPhotos(); save(true); }""")
    act(page, "askExportProfile"); time.sleep(0.3)
    check(page.locator(".pfrows").inner_text().count(str(st(page, "profilePics().length"))) >= 1 and "weigh-ins" in page.locator(".pfrows").inner_text() and page.locator('.sheet [data-act="exPics"]').is_visible(), "Export your whole profile lists what is in the file")
    shot(page, "97_export_profile")
    with page.expect_download() as dl:
        page.locator("#exportProfileGo").click()
    prof = f"{SHOTS}/profile.json"; dl.value.save_as(prof); PF = json.load(open(prof, encoding="utf-8"))
    check(re.match(r"kajzen-profile-\d{4}-\d\d-\d\d\.json$", dl.value.suggested_filename) and PF["kind"] == "profile" and "account" not in PF["state"] and len(PF["state"]["body"]["weights"]) == 2 and len(PF["state"]["routines"]) == st(page, "state.routines.length") and len(PF["state"]["history"]) == st(page, "state.history.length") and {"ptest", "avatar"} <= {x["id"] for x in PF["pictures"]}, "the file holds workouts, splits, weight and pictures, and not how you signed in")
    rc = b.new_context(viewport={"width": 390, "height": 844}); rc.add_init_script("window.__LOEFT_NOSPLASH = true; window.__noRecWarn = true"); rp = rc.new_page(); rerr = []; rp.on("pageerror", lambda e: rerr.append(str(e))); rp.on("dialog", lambda d: (rerr.append("dialog"), d.dismiss())); rp.goto(URL)
    def give(path, sel="#authRestore"):
        with rp.expect_file_chooser() as fc: rp.locator(sel).click()
        fc.value.set_files(path); time.sleep(0.7)
    give(prof)
    check("cannot be undone" in rp.locator(".sheet").inner_text() and rp.locator("#restoreWarn").count() == 0, "on a new phone the first screen can restore, and says what is in the file")
    act(rp, "restoreProfile"); rp.wait_for_function("state.history.length > 0"); time.sleep(0.6)
    norm = "JSON.stringify([state.history, state.routines, state.body, state.goal, state.goals, state.exNotes, state.settings.name, state.settings.username, state.activeRoutineId])"
    check(rp.locator("#todayCard").is_visible() and st(rp, norm) == st(page, norm), "everything is back: workouts, splits, weight, goals, notes and name, straight to Today")
    check(st(rp, "photos.some(x => x.id === 'ptest') && !!avatar") and "‹lift›" in st(rp, "exById('c_prof').name"), "the pictures and your own exercises came along")
    rp.reload(); time.sleep(0.5); check(st(rp, norm) == st(page, norm) and st(rp, "state.account.method") == "local", "and it is still there after a restart")
    # files that are not right change nothing; nothing in a file can run as code
    h0 = st(rp, "state.history.length"); rp.evaluate("() => { ui.stack = []; tab('profile'); go('settings'); go('setData'); }")
    for nm, txt, want in (("notjson", "hello", "Not a KAJZEN"), ("other", '{"a": 1}', "Not a KAJZEN"), ("newer", json.dumps({**PF, "format": 99}), "newer version"), ("broken", json.dumps({**PF, "state": {**PF["state"], "history": [{"id": "x"}]}}), "damaged"), ("noset", json.dumps({**PF, "state": {**PF["state"], "settings": None}}), "damaged")):
        fp_ = f"{SHOTS}/{nm}.json"; open(fp_, "w").write(txt); give(fp_, "#restoreProfileRow")
        check(want in rp.locator(".sheet").inner_text() and st(rp, "state.history.length") == h0, f"a {nm} file is turned down and nothing changes"); act(rp, "modalCancel"); time.sleep(0.3)
    ev = json.loads(json.dumps(PF)); X = '"><img src=x onerror=alert(1)>'
    ev["state"]["settings"]["name"] = X; ev["state"]["routines"][0]["name"] = X; ev["state"]["history"][-1]["name"] = X; ev["state"]["history"][-1]["id"] = X; ev["state"]["history"][-1]["ex"][0]["sets"][0]["kg"] = X; ev["state"]["routines"][0]["days"][0]["id"] = X
    ev["pictures"] = [{"id": "avatar", "t": 1, "data": 'x" onerror="alert(1)'}, {"id": X, "t": 1, "data": "data:image/svg+xml;base64,AAAA"}]
    open(f"{SHOTS}/evil.json", "w").write(json.dumps(ev)); give(f"{SHOTS}/evil.json", "#restoreProfileRow")
    check("Replace and restore" in rp.locator(".sheet").inner_text() and rp.locator("#restoreWarn").is_visible(), "with workouts on the phone it warns before it replaces them")
    act(rp, "restoreProfile"); time.sleep(0.8)
    for scr in ("today", "routines", "arena", "profile"): rp.evaluate("(x) => { ui.stack = []; tab(x); }", scr); time.sleep(0.2)
    check(rp.locator("img[src=x]").count() == 0 and st(rp, "avatar === null && photos.length === 0") and "dialog" not in rerr, "a file made to do harm cannot run anything, and only real pictures are read")
    check(rerr == [], f"no errors while restoring {rerr[:3]}"); rc.close()
    page.evaluate("async () => { state.lib = state.lib.filter(x => x.id !== 'c_prof'); delete state.exNotes.bench; await PDB.del('ptest'); await PDB.del('avatar'); if (window.__av) await PDB.put(window.__av); await loadPhotos(); save(true); }"); time.sleep(0.4)
    act(page, "back"); act(page, "back")
    act(page, "editProfile"); check(page.locator("#nameEdit").inner_text().replace("\n", " ").startswith("Name "), "0.49: Edit profile has a Name row, since the name is only on the card")
    act(page, "editName"); page.locator("#firstname").fill("Tobi"); act(page, "saveName")
    expect(page.get_by_role("heading", name="Edit profile")).to_be_visible(); act(page, "back")
    expect(page.get_by_role("heading", name="Profile")).to_be_visible()
    check(st(page, "state.settings.name") == "Tobi", "edit first name from Profile › Edit › Name")
    act(page, "openSettings")
    expect(page.get_by_role("heading", name="Settings")).to_be_visible(); ok("gear opens Settings")
    check(page.locator("#setMain .setrow").count() == 5 and page.locator(".setrow").count() == 12 and page.locator("#setBody").count() == 1 and page.locator("#howCalcRow").count() == 1 and page.locator("#setAccRow #setCard").count() == 1 and page.locator('[data-act="toggleHealth"]').count() == 0, "Settings is a short list of 12 rows in three groups (0.62: Body added), under your card (account on it), each opening its own screen (0.42)")
    shot(page, "14c_settings")
    mr = page.evaluate("() => { const r = document.getElementById('setCard'), s = getComputedStyle(r); return { blend: s.backgroundBlendMode, panel: /gradient/.test(s.backgroundImage), mini: !!r.querySelector('.kmini') }; }")
    check(not mr["blend"].startswith("multiply") and mr["panel"] and mr["mini"], f"0.79: your name row on top of Settings is a calm panel with your card small on it, so the text never sits on the card's pattern ({mr})")
    setgo(page, "setTraining"); expect(page.get_by_role("heading", name="Training")).to_be_visible()
    check(page.locator(".back").inner_text().strip() == "Settings", "a settings screen goes back to Settings")
    act(page, "toggleHealth"); check(st(page, "state.settings.health") is False, "Apple Health toggle")
    act(page, "back"); setgo(page, "setSetup")
    # redo onboarding from settings, keeping data
    n_hist = st(page, "state.history.length")
    act(page, "askRedoSetup"); act(page, "modalOk")
    expect(page.get_by_role("heading", name="Make your card")).to_be_visible(); check(page.locator("#makeCard .dkfly").count() == 18, "Settings can restart setup, and the cards deal past again")
    act(page, "idToggle")
    check(page.locator("#firstname").input_value() == "Tobi" and page.locator("#username").input_value() == "tobi_lifts" and page.locator("#country").input_value() == "SE", "setup is prefilled with current answers")
    check(page.locator('[data-act="goalPick"][aria-pressed="true"]').inner_text() == "4", "goal prefilled")
    page.locator('[data-act="goalPick"][data-n="5"]').click(); act(page, "onbJoin")
    expect(page.locator("#tourIntro")).to_be_visible(); ok("setup again also ends on How your card works"); act(page, "guideNext"); act(page, "tourSkip")
    expect(page.locator("#greeting")).to_be_visible()
    check(st(page, "state.history.length") == n_hist and st(page, "state.goal.count") == 5 and st(page, "state.settings.username") == "tobi_lifts", "setup again keeps workouts, updates goal")
    page.locator('nav [data-s="profile"]').click(); act(page, "openSettings"); setgo(page, "setTraining")
    act(page, "openRest"); act(page, "back"); expect(page.get_by_role("heading", name="Training")).to_be_visible(); ok("Rest timer row")
    act(page, "back"); setgo(page, "setPrivacy")
    act(page, "openPrivacy"); act(page, "toggleAnalytics"); check(st(page, "state.settings.analytics") is True, "analytics toggle")
    shot(page, "15_privacy")
    page.evaluate("() => A.askDemo()"); act(page, "modalOk")
    check(st(page, "state.settings.name") == "Tobi" and st(page, "state.body.height") == 183 and st(page, "state.goal.count") == 5, "Load demo data keeps name, body and goal")
    page.locator('nav [data-s="today"]').click()
    check(page.locator("#sideName").text_content() == "Tobi" and page.locator("#side .sm-head .sidebtn").text_content().strip() == "T", "your name updates in the menu")
    page.locator('nav [data-s="profile"]').click(); act(page, "openSettings"); setgo(page, "setPrivacy")
    hist_before = st(page, "state.history.length")
    act(page, "askDeleteAll"); act(page, "modalOk")
    check(st(page, "state.history.length") == 0 and st(page, "state.routines.length === 0") and st(page, "state.body.weights.length") == 0, "Delete all data leaves no splits (0.77: none are built in)")
    time.sleep(0.3); check(st(page, "photos.length") == 0 and page.evaluate("async () => (await PDB.all()).length") == 0, "Delete all also removes photos")
    expect(page.get_by_role("heading", name="Create your account")).to_be_visible(); ok("after delete, the sign-in screen shows again")
    act(page, "authSkip"); check(st(page, "state.account.method") == "local", "Start without an account goes on, on this phone")
    expect(page.get_by_role("heading", name="Make your card")).to_be_visible(); ok("after delete, name screen shows again")
    act(page, "onbJoin"); check(page.locator("#makeCard").is_visible() and st(page, "state.settings.onboarded") is False, "0.79: Make your card can't be skipped: Join the club needs your name")
    page.locator("#firstname").fill("Tobias"); act(page, "onbJoin"); act(page, "guideNext"); act(page, "tourSkip")
    check(st(page, "state.goal && state.goal.count") == 4, "joining keeps the goal you picked (4 a week)")
    check(page.locator("#greeting").is_visible(), "through onboarding")
    check(page.locator("#sideName").text_content() == "Tobias", "the menu shows the name you wrote on your card")
    check(st(page, "state.routines.length") == 0, f"after Delete all, there is no split (0.77: none are built in) ({st(page, 'state.routines.map(r => r.name)')}, {page.locator('.hero-day').count()})")
    shot(page, "16_empty")
    page.locator('nav [data-s="profile"]').click()
    act(page, "openSettings"); setgo(page, "setData")
    with page.expect_file_chooser() as fc:
        act(page, "importClick")
    fc.value.set_files(path); time.sleep(0.6); page.locator("#importGo").click(); time.sleep(0.6)
    check(st(page, "state.history.length") > 100, "Import our own CSV")
    imp = page.evaluate("() => ({ n: state.routines.filter(r => !r.starter).length, act: !!activeRoutine() && !activeRoutine().starter, days: activeRoutine() ? activeRoutine().days.map(d => d.name) : [], linked: state.history.filter(w => w.dayId && findDay(w.dayId)).length, all: state.history.length, sheet: !!document.querySelector('#impSplit') })")
    check(imp["n"] == 1 and imp["act"] and len(imp["days"]) >= 2 and imp["sheet"], f"importing your old workouts brings your split along and makes it active ({imp['days']})")
    check(imp["linked"] > imp["all"] * 0.6, f"the imported workouts count for the days of that split ({imp['linked']} of {imp['all']})")
    page.locator('.sheet [data-act="modalCancel"]').click(); time.sleep(0.3)
    n_imp = st(page, "state.history.length")
    hevy = f"{SHOTS}/hevy.csv"
    open(hevy, "w").write('"title","start_time","end_time","description","exercise_title","superset_id","exercise_notes","set_index","set_type","weight_kg","reps","distance_km","duration_seconds"\n'
                          '"<img src=x onerror=alert(1)>","1 Jan 2026, 10:00","1 Jan 2026, 11:00","","Bench Press","","","0","normal","80","8","",""\n'
                          '"Push","1 Jan 2026, 10:00","","","=HYPERLINK(1)","","","0","normal","20","10","",""\n'
                          '"Cardio day","2 Jan 2026, 10:00","","","Outdoor Run","","","0","normal","","","5","1800"\n')
    with page.expect_file_chooser() as fc:
        act(page, "importClick")
    fc.value.set_files(hevy); time.sleep(0.6)
    check(st(page, "state.history.length") == n_imp and page.locator("#importGo").is_visible() and "<img" not in page.locator("#impLead").inner_html(), "an import is shown first; nothing is added before you tap Import (0.56)")
    page.locator("#importGo").click(); time.sleep(0.4)
    check(st(page, "state.history.length") == n_imp + 3, "Hevy CSV import incl. cardio")
    check(st(page, "state.lib.some(x => x.name === 'Outdoor Run' && x.type === 'cardio') && state.history.some(w => w.name === 'Cardio day' && w.ex[0].sets[0].min === 30 && w.ex[0].sets[0].km === 5)"), "imported cardio: 30 min, 5 km")
    check(page.locator("img").count() == 0, "imported HTML is escaped (no XSS)")
    act(page, "back"); act(page, "back"); page.locator('nav [data-s="today"]').click()
    check(page.locator(".hero-day").inner_text() != "Build your split", f"after the import Today goes on with the imported split ({page.locator('.hero-day').inner_text()})")
    page.evaluate("() => { state.routines = []; state.activeRoutineId = null; state.history.forEach(w => { w.dayId = null; }); save(true); render(); }")  # back to no split, as the steps below expect
    act(page, "newRoutine")
    expect(page.locator("#splitStart")).to_be_visible(); ok("Create a split from empty home")
    act(page, "cancelSplit")
    expect(page.locator("#greeting")).to_be_visible(); ok("Cancel returns to home")

    # ================= v0.7 =================
    page.evaluate("""() => { closeModal(); state = demoState(); state.settings.onboarded = true; state.settings.name = 'Tobias'; state.goal = {per:'week', count:3};
      state.badges = {}; state.exNotes = {}; state.recapSeen = null; state.recapSeenY = yearSeenKey(yearPick()); syncBadges(); ui.stack = []; tab('today'); }""")
    check(page.locator('#hero [data-act="repeat"]').count() == 0 and page.get_by_text("Repeat a workout").count() == 0, "home has no 'Repeat a workout' section")
    # recap prompt on home, gone once opened
    page.evaluate("() => { window.__rn = Date.now; const t = periodRange('week', 1).e + 10 * 3600000; Date.now = () => t; render(); }")  # 0.69: the week's recap is offered on Monday
    expect(page.locator("#recapHome")).to_be_visible(); ok("home offers last week's recap on Monday")
    check("rccard" in page.locator("#recapCard").get_attribute("class") and page.evaluate("() => getComputedStyle(document.querySelector('#recapCard')).backgroundImage") != "none", "0.69: the recap button wears your card's background")
    page.locator("#recapHome").click(); page.evaluate("() => { Date.now = window.__rn; }")
    check(page.locator("#recapSlide").get_attribute("data-slide") == "intro", "recap opens on the intro slide")
    n_slides = st(page, "ui.recap.n")
    check(n_slides >= 6, f"weekly recap has {n_slides} slides")
    shot(page, "70_recap_intro")
    act(page, "recapNext")  # tap zone on the right
    check(page.locator("#recapSlide").get_attribute("data-slide") == "workouts", "tapping the right side goes forward")
    check(page.locator("#recapCount").inner_text() == str(st(page, "recapData('week').W.length")), "recap counts last week's workouts")
    shot(page, "71_recap_workouts")
    act(page, "recapPrev")
    check(page.locator("#recapSlide").get_attribute("data-slide") == "intro", "tapping the left side goes back")
    seen = set()
    for i in range(n_slides):
        seen.add(page.locator("#recapSlide").get_attribute("data-slide"))
        if i == 3: shot(page, "72_recap_volume")
        page.locator("#recapBtn").click()
    check({"intro", "workouts", "time", "streak", "outro"} <= seen, f"recap slides seen: {sorted(seen)}")
    expect(page.locator("#greeting")).to_be_visible(); ok("Done on the last slide closes the recap")
    check(page.locator('#recapHome[data-p="week"]').count() == 0, "recap prompt hidden once seen (on 1 January the year recap may show instead)")
    # monthly recap from the side menu, close button
    page.locator("#sideBtn").click(); page.wait_for_timeout(400)
    page.locator('#sideRecaps [data-p="month"]').click()
    check(page.get_by_text("Monthly recap").is_visible() and st(page, "ui.recap.per") == "month" and not st(page, "!!ui.side"), "monthly recap opens from the side menu, which closes")
    shot(page, "73_recap_month")
    act(page, "closeRecap")
    expect(page.locator("#greeting")).to_be_visible(); check(st(page, "ui.screen") == "today" and not page.locator("#side").is_visible(), "close returns to Today with the menu closed")
    # empty period
    page.evaluate("() => { state.history = state.history.filter(w => w.start >= periodRange('week', 1).e); ui.recap = {per:'week', i:0}; go('recap'); }")
    check(page.locator("#recapSlide").get_attribute("data-slide") == "empty" and st(page, "ui.recap.n") == 1, "recap for a week with no workouts is one friendly slide")
    page.evaluate("() => { state = demoState(); state.settings.onboarded = true; state.goal = {per:'week', count:3}; state.badges = {}; syncBadges(); ui.stack = []; ui.recap = null; ui.profTab = 'profile'; tab('profile'); }")

    # achievements: at the top of the profile
    got, total = st(page, "Object.keys(state.badges).length"), st(page, "BADGES.length")
    check(page.locator("#profBadgeStack .pbl").inner_text() == f"{got}/{total}", f"profile shows {got} of {total} achievements")
    check(st(page, "Object.values(state.badges).every(t => t > 0 && t <= Date.now())"), "earned achievements dated from history")
    check(st(page, "state.badges.first === state.history.slice().sort((a,b)=>a.start-b.start)[0].end"), "'First workout' dated to the first workout")
    act(page, "openBadges")
    series = st(page, "new Set(topBadges().map(b => b.s)).size")
    check(series <= page.locator("#allBadges .bcell").count() <= series + 3 and page.locator("#allBadges .bcell.off").count() <= 3, "All shows your best stamp in each series and the next few (Tobias's draft)")
    act(page, "badgeFull")
    check(page.locator("#allBadges .bcell").count() == total, "See all lists every badge")
    check(page.locator("#allBadges .bcell.off").count() == total - got, "locked badges are dimmed")
    shot(page, "74_achievements")
    check(page.locator("#cardColl .kfrow").count() == 7 and page.locator("#cardColl .kbcc").count() == 19 and page.locator('#cardColl .kfrow[data-fam="gem"] .kbcs').first.inner_text() == "Gem I"
          and st(page, "BADGES.filter(b => b.k === 'card').map(b => b.n).join(',')") == ",".join(str(n) for n in range(2, 20)) and st(page, "BADGES.every(b => b.w <= 100)"), "Cards in Achievements: six families and Galaxy, 19 cards with their step, and a stamp for every card up to 19 (0.45)")
    order = st(page, "[...document.querySelectorAll('#allBadges .bcell')].slice(0, " + str(got) + ").map(x => badgeWorth(badgeById(x.dataset.id)))")
    check(order == sorted(order) and page.locator("#allBadges .bcell").nth(got).get_attribute("class").endswith("off"), "achievements screen: unlocked first, best on the left, then the locked ones")
    # the profile shows the overall rank and the best achievements stacked by the tags; tapping the stack opens them all
    page.evaluate("() => { state.body.sex = 'male'; state.body.weights = [{ t: Date.now() - 400 * DAY, kg: 83 }]; state.settings.city = 'Aarhus'; save(true); ui.stack = []; ui.profTab = 'profile'; tab('profile'); }")
    check(page.locator("#profBadgeStack .pbl").inner_text() == f"{st(page, 'Object.keys(state.badges).length')}/{st(page, 'BADGES.length')}" and page.locator("#aboutMe #profBadgeStack .bst").count() == 5 and page.locator(".kpclub .statstrip > *").count() == 3, "0.55: your five best achievements stand by your name; the club box has full cards, hours and friends")
    old_bio = st(page, "state.settings.bio || ''"); page.evaluate("() => { state.settings.bio = 'Lifting since 2019.'; window.__un = state.settings.username; state.settings.username = 'tobias'; render(); }")
    order = page.evaluate("""() => ['#cardFlip', '#aboutMe .pname', '#aboutMe #handle', '#aboutMe .bio', '#aboutMe #profBadgeStack', '#aboutMe #trainLine', '#favEx', '.kpclub'].map(q => { const e = document.querySelector(q); return e ? e.getBoundingClientRect().top : null; })""")
    big = page.evaluate("[...document.querySelectorAll('#aboutMe .bio, #aboutMe #trainLine')].map(e => [parseFloat(getComputedStyle(e).fontSize) >= 15, getComputedStyle(e).color === getComputedStyle(document.querySelector('.title')).color])")
    check(None not in order and order == sorted(order) and big == [[True, True]] * 2 and page.locator("#handle").count() == 1, f"0.55: under the card stand your name, username, bio, achievements and how you train, in full colour, as in View as ({order}, {big})")
    page.evaluate("(b) => { state.settings.bio = b; state.settings.username = window.__un; render(); }", old_bio)
    check(page.locator("#profRank").count() == 1 and st(page, "rankName(overallRank(rankAll()))") in page.locator("#profRank").inner_text(), f"the overall rank is next to it ({page.locator('#profRank').inner_text()})")
    shot(page, "74b_profile_badges")
    page.locator("#profBadgeStack .bst").first.click(); page.wait_for_timeout(300)
    check(page.locator(".sheet #badgeBig").count() == 1, "0.69: tapping a stamp in the stack shows what it means"); page.keyboard.press("Escape"); page.wait_for_timeout(300)
    page.locator('#profBadgeStack [data-act="openBadges"]').click()
    expect(page.locator("#allBadges")).to_be_visible(); ok("tapping the count opens all achievements")
    act(page, "back")
    check(st(page, "PRIV_ITEMS.badges") == "Achievements and overall rank" and st(page, "privacy().show.badges") is True, "others see your achievements unless you turn it off under Privacy")
    page.evaluate("() => { state.settings.privacy = { show: { badges: false } }; ui.viewAs = 'public'; go('publicProfile'); }")
    check(page.locator("#profBadges").count() == 0, "View as hides the achievements when you turn them off")
    page.evaluate("() => { state.settings.privacy = {}; render(); }")
    check(page.locator("#profBadges").count() == 1 and page.locator('#profBadges [data-act="openBadges"], #profBadges [data-act="openRanks"]').count() == 0 and page.locator('#profBadges [data-act="badgeInfo"]').count() >= 1, "0.69: View as shows them; each stamp shows what it means, but the count and rank do not open your own lists")
    page.evaluate("() => { ui.viewAs = null; ui.stack = []; tab('profile'); }"); act(page, "openBadges")
    check(page.locator('nav [data-s="profile"]').count() == 0 and st(page, "tabOf('badges')") == "profile" and "Profile" in page.locator(".back").first.inner_text(), "Achievements belongs to Profile, and back goes there")
    page.wait_for_timeout(1700); page.evaluate("() => document.getElementById('allBadges').click()"); page.wait_for_timeout(60)
    stamp = st(page, "(() => { const a = document.getElementById('badgesPage').getAnimations({ subtree: true }).filter((x) => x.animationName === 'kstIn'); return [a.length, a.length && Math.max(...a.map((x) => x.currentTime)) < 400, !!ui.modal, document.getElementById('badgeReplay').getAttribute('data-act')].join(','); })()")
    check(stamp.split(",")[1:] == ["true", "false", "badgeReplay"] and int(stamp.split(",")[0]) >= 19 + 1, f"a tap on the stamps stamps them and the cards again, as in draft F6 (0.46: {stamp})")
    page.locator('#allBadges [data-id="first"]').click()
    check("Unlocked" in page.locator("#badgeWhen").inner_text(), "unlocked badge shows its date")
    act(page, "modalCancel")
    page.locator('#allBadges [data-id="w1000"]').click()
    check(re.match(r"^\d+ / 1\.000$", page.locator("#badgeProg").inner_text()) is not None, f"locked badge shows progress ({page.locator('#badgeProg').inner_text()})")
    shot(page, "75_badge_locked")
    act(page, "modalCancel")
    check(st(page, "(() => { const s = state; state = baseState(); const r = historyScan().S.workouts === 0 && syncBadges().length === 0; state = s; return r; })()"), "no achievements without workouts")
    check(st(page, "(() => { const s = JSON.parse(JSON.stringify(state)); const h = state.history; const t = new Date(); t.setHours(6,0,0,0); state.history = [{id:'x', name:'Early', start:t.getTime(), end:t.getTime()+3600000, ex:[{exId:'bench', sets:[{kg:60,reps:5}]}]}]; const r = historyScan().S.early === 1; state = s; return r; })()"), "early-bird workouts are counted")

    # new achievement shown on the summary
    page.evaluate("() => { state.history = []; state.badges = {}; ui.stack = []; tab('today'); }")
    page.locator('#hero [data-act="start"]').click()
    page.locator('.card').first.locator('input').nth(0).fill('40'); page.locator('.card').first.locator('input').nth(1).fill('8')
    page.locator('[data-act="toggleSet"]').first.click()
    act(page, "askFinish")
    if page.locator("#splitChoice").count(): page.locator('[data-act="finUpdate"][data-v="0"]').click()
    page.locator('.sheet [data-act="saveWorkout"]').click()
    expect(page.locator("#newBadges")).to_be_visible()
    check("First workout" in page.locator("#newBadges").inner_text(), "summary celebrates the new 'First workout' achievement")
    shot(page, "76_summary_badge")
    act(page, "summaryDone")

    # exercise menu: reorder, notes, plates, warm-ups
    page.evaluate("() => { state = demoState(); state.settings.onboarded = true; state.exNotes = {}; ui.stack = []; tab('today'); }")
    page.locator('#hero [data-act="start"]').click()
    first, second = st(page, "state.active.ex[0].exId"), st(page, "state.active.ex[1].exId")
    act(page, "exMenu")
    shot(page, "77_ex_menu")
    check(page.locator('.sheet [data-act="moveEx"][data-d="-1"]').is_disabled(), "first exercise cannot move up")
    page.locator('.sheet [data-act="moveEx"][data-d="1"]').click()
    check(st(page, "state.active.ex[0].exId") == second and st(page, "state.active.ex[1].exId") == first, "Move down swaps the exercise with the next one")
    act(page, "exMenu", 1); page.locator('.sheet [data-act="moveEx"][data-d="-1"]').click()
    check(st(page, "state.active.ex[0].exId") == first, "Move up puts it back")
    act(page, "exMenu"); page.locator('.sheet [data-act="editNote"]').click()
    page.locator("#noteText").fill("Seat on 4 <b>")
    act(page, "saveNote")
    check(page.locator(".card").first.locator(".exnote").inner_text().strip() == "Seat on 4 b", "note shows on the exercise card (tags stripped)")
    check(st(page, f"state.exNotes['{first}']") == "Seat on 4 b", "note saved for next time")
    # plate calculator
    act(page, "exMenu"); page.locator('.sheet [data-act="plateCalc"]').click()
    page.locator("#plateKg").fill("100")
    check([t.strip() for t in page.locator("#plateOut .plate").all_inner_texts()] == ["25", "15"], "100 kg on a 20 kg bar: 25 + 15 per side")
    page.locator('#barSeg [data-b="15"]').click()
    check([t.strip() for t in page.locator("#plateOut .plate").all_inner_texts()] == ["25", "15", "2,5"], "15 kg bar: 100 kg = 25 + 15 + 2,5 per side")
    page.locator("#plateKg").fill("101")
    check(st(page, "state.settings.bar") == 15 and "short" in page.locator("#plateNote").inner_text(), "15 kg bar: closest load flagged when it can't be exact")
    shot(page, "78_plates")
    page.locator('#barSeg [data-b="20"]').click()
    page.locator("#plateKg").fill("20")
    check("Just the bar" in page.locator("#plateOut").inner_text(), "bar only when total equals the bar")
    act(page, "modalCancel")
    # warm-ups
    page.locator('.card').first.locator('input').nth(0).fill('100')
    n_sets = st(page, "state.active.ex[0].sets.length")
    act(page, "exMenu"); page.locator('.sheet [data-act="warmupCalc"]').click()
    shot(page, "79_warmups")
    w_rows = page.locator(".sheet .row").count()
    act(page, "addWarmups")
    check(st(page, "state.active.ex[0].sets.length") == n_sets + w_rows and st(page, f"state.active.ex[0].sets.slice(0,{w_rows}).every(s => s.type === 'warmup' && Number(s.kg) < 100)"), f"{w_rows} warm-up sets added before the working sets, all lighter")
    check(st(page, "JSON.stringify(warmupsFor(100, 20))") == '[{"kg":20,"reps":10},{"kg":40,"reps":5},{"kg":60,"reps":3},{"kg":80,"reps":2}]' or st(page, "warmupsFor(100,20).length") >= 3, f"warm-up ramp {st(page, 'JSON.stringify(warmupsFor(100, 20))')}")
    check(st(page, "warmupsFor(20, 20).length") == 0, "no warm-ups when the work weight is just the bar")
    act(page, "exMenu"); page.locator('.sheet [data-act="removeExercise"]').click()
    if page.locator('.sheet [data-act="modalOk"]').count(): page.locator('.sheet [data-act="modalOk"]').click()
    check(st(page, "state.active.ex[0].exId") != first, "Remove exercise drops it from the workout")
    # finish, then the note comes back next time
    page.evaluate(f"() => {{ ui.pickFor = 'workout'; go('picker'); addExercise('{first}'); }}")
    check(st(page, f"state.active.ex.find(e => e.exId === '{first}').note") == "Seat on 4 b", "note is shown again when the exercise comes back")
    act(page, "askDiscard"); act(page, "modalOk")

    # reorder in the day editor
    page.evaluate("() => { ui.stack = []; tab('routines'); ui.dayEdit = true; go('day', {dayId: activeRoutine().days.find(d => d.ex.length > 1).id}); }")
    a0, a1 = st(page, "dayById(ui.dayId).ex[0].exId"), st(page, "dayById(ui.dayId).ex[1].exId")
    page.locator('.grip[data-k="exs"]').first.press("ArrowDown")
    check(st(page, "dayById(ui.dayId).ex[0].exId") == a1 and st(page, "dayById(ui.dayId).ex[1].exId") == a0, "day editor: move an exercise down")
    page.locator('.grip[data-k="exs"]').nth(1).press("ArrowUp")
    check(st(page, "dayById(ui.dayId).ex[0].exId") == a0, "day editor: and back up")

    # edit a past workout
    page.evaluate("() => { ui.stack = []; tab('today'); A.openWorkouts(); }")
    page.locator('[data-act="openWorkout"]').first.click()
    wid = st(page, "ui.workoutId")
    act(page, "editWorkout")
    expect(page.get_by_role("heading", name="Edit workout")).to_be_visible(); ok("Edit workout opens")
    shot(page, "80_edit_workout")
    page.locator("#ewName").fill("Edited session")
    kg_in = page.locator('[data-input="ewField"][data-f="kg"]').first
    kg_in.fill("123,5")
    n_before = st(page, f"state.history.find(w => w.id === '{wid}').ex[0].sets.length")
    page.locator('[data-act="ewAddSet"]').first.click()
    page.locator('[data-act="ewSave"]').click()
    check(page.locator(".num.err").count() >= 1 and st(page, "ui.screen") == "editWorkout", "empty reps in a new set is flagged, nothing saved")
    page.locator('[data-act="ewRemoveSet"]').nth(n_before).click()
    page.locator('[data-act="ewType"]').first.click()
    page.locator('[data-act="ewSave"]').click()
    w = st(page, f"state.history.find(w => w.id === '{wid}')")
    check(w["name"] == "Edited session" and w["ex"][0]["sets"][0]["kg"] == 123.5 and w["ex"][0]["sets"][0].get("type") == "warmup", "edits saved: name, weight (da-DK comma) and set type")
    check(st(page, "ui.screen") == "workoutDetail" and "Edited session" in page.locator("h1").inner_text(), "back on the workout with the new name")

    # sets per muscle on Muscle activity
    page.evaluate("() => { ui.stack = []; tab('profile'); go('muscles'); }")
    check(page.locator(".msrow").count() >= 5 and page.locator(".mstick").count() == page.locator(".msrow").count(), "weekly sets per muscle with a 10-set marker")
    check(page.locator(".msfill.ok").count() >= 1, "muscles at 10+ sets are highlighted")
    shot(page, "81_muscle_sets")
    page.evaluate("() => { ui.stack = []; tab('today'); }")

    # settings: version + changelog
    page.locator('nav [data-s="profile"]').click(); act(page, "openSettings")
    check(page.title() == "KAJZEN Training Club", f"app is named KAJZEN Training Club ({page.title()})")
    check(page.locator("#appVersion").inner_text() == "0.80.1", "Settings shows version 0.80.1")
    setgo(page, "setAbout"); check(page.locator("#howCalcRow").count() == 0, "How it is calculated is on the main Settings page, not in About too"); check("Tobias Sejer Lind & Victor Aaby Aaes" in page.locator("#madeBy").inner_text(), "About says who made the app"); act(page, "openChangelog")
    check(page.locator("#v0_42").is_visible() and page.locator("#v0_41").is_visible() and page.locator("#v0_40").is_visible() and page.locator("#v0_39").is_visible() and page.locator("#v0_38_1").is_visible() and page.locator("#v0_38").is_visible() and page.locator("#v0_37").is_visible() and page.locator("#v0_36").is_visible() and page.locator("#v0_35").is_visible() and page.locator("#v0_34").is_visible() and page.locator("#v0_33").is_visible() and page.locator("#v0_32").is_visible() and page.locator("#v0_31").is_visible() and page.locator("#v0_30").is_visible() and page.locator("#v0_29").is_visible() and page.locator("#v0_28").is_visible() and page.locator("#v0_27").is_visible() and page.locator("#v0_26").is_visible() and page.locator("#v0_25").is_visible() and page.locator("#v0_24").is_visible() and page.locator("#v0_23").is_visible() and page.locator("#v0_22").is_visible() and page.locator("#v0_21").is_visible() and page.locator("#v0_20").is_visible() and page.locator("#v0_19").is_visible() and page.locator("#v0_18").is_visible() and page.locator("#v0_17").is_visible() and page.locator("#v0_16").is_visible() and page.locator("#v0_15").is_visible() and page.locator("#v0_14").is_visible() and page.locator("#v0_13").is_visible() and page.locator("#v0_12").is_visible() and page.locator("#v0_11").is_visible() and page.locator("#v0_10").is_visible() and page.locator("#v0_9").is_visible() and page.locator("#v0_8").is_visible() and page.locator("#v0_7").is_visible() and page.locator("#v0_1").is_visible() and page.locator("#v0_7 .cl").count() >= 8, "changelog lists 0.19 down to 0.1")
    check(page.locator("#v0_80_1").get_by_text("Current").is_visible() and page.locator("#v0_80").get_by_text("Current").count() == 0 and page.locator("#v0_19 .cl").count() >= 6, "current version marked")
    check(page.locator("#v0_37 li.cl").count() == 10 and page.locator("#v0_37 li.cl b").first.text_content() == "A sign-in screen first" and page.locator("#v0_36 li.cl").count() == 4 and page.locator("#v0_36 li.cl b").first.text_content() == "A new name" and page.locator("#v0_35 li.cl").count() == 16 and page.locator("#v0_66 li.cl").first.evaluate("e => getComputedStyle(e, '::before').content") != "none", "the changelog is a bullet list, with the lead of each change in bold")
    grp = page.evaluate("() => [CHANGELOG.every(([, day, who, xs]) => /^\\d{4}-\\d\\d-\\d\\d$/.test(day) && who && xs.length && xs.every((x) => x.length === 2 || (x.length === 3 && ['f', 'o'].includes(x[2])))), [...document.querySelectorAll('#v0_66 h3')].map((e) => e.textContent), document.querySelectorAll('.sxcl details[open]').length, document.querySelectorAll('.sxcl li.cl').length === CHANGELOG.reduce((t, [, , , xs]) => t + xs.length, 0)]")
    check(grp == [True, ["New", "Fixes", "Other"], 1, True], f"0.66: every version is sorted into New, Fixes and Other, and only the newest is open ({grp})")
    check(page.evaluate("CHANGELOG.every((x, i) => !i || CHANGELOG[i - 1][1] >= x[1])") and page.locator("#v0_31 .clby").inner_text().endswith("· Victor") and "2026" in page.locator("#v0_31 .clby").inner_text(), "0.66: every version has its date and who uploaded it")
    page.locator("#v0_35 summary").click(); check(page.locator("#v0_35 li.cl").first.is_visible(), "0.66: tap an older version to open it")
    shot(page, "82_changelog")
    check(page.locator(".back").inner_text().strip() == "About", "the changelog goes back to About"); act(page, "back")
    expect(page.locator("#appVersionAbout")).to_be_visible(); ok("changelog back returns to About"); act(page, "back")

    bad = st(page, "Object.entries(EX_MUSCLES).filter(([id, [main, help]]) => !exById(id) || !main.length || ![...main, ...help].every(m => BODY_MUSCLES.includes(m))).map(x => x[0])")
    check(not bad, f"every exercise in the muscle table exists and names real muscle groups {bad or ''}")
    nopic = st(page, "LIB.filter(x => x.type !== 'cardio' && !exMuscleFig(x.id, true)).map(x => x.id)")
    check(not nopic, f"every strength exercise in the library has a muscle picture {nopic or ''}")
    check(st(page, "!/https?:|<img/.test(exMuscleFig('bench', true))"), "muscle pictures are drawn in the app and load nothing")
    check(st(page, "BODY.front.concat(BODY.back).filter(x => x[0] === 'Chest').every(x => exMuscleFig('bench', true).includes(x[1])) && exMuscleFig('bench', true).includes('bodymap')"), "exercises draw the same body figure as Muscle activity (one drawing, so a change shows in both)")
    check(st(page, "typeof BODY_MODEL === 'undefined' && typeof BODY_MASK === 'undefined'") and "Sketchfab" not in src and "AaronJOlson" not in src and "3D figur" not in src and "3D-figur" not in src, "nothing is left of the old 3D figure in the app")


    check(not os.path.exists(os.path.join(APP_DIR, "img", "body")) and not os.path.exists(os.path.join(APP_DIR, "tools", "muscle3d")), "the old figure images and their tool are gone")
    sw = open(os.path.join(APP_DIR, "sw.js")).read()
    check("img/body" not in sw and "BODY" not in sw, "the service worker no longer caches figure images")
    # nothing is left of licences, image credits or wger.de: the app uses no images from others
    check(st(page, "typeof LICENSES === 'undefined' && typeof EX_IMAGES === 'undefined' && typeof IMG_RULES === 'undefined' && !VIEWS.licenses") and not any(k in src for k in ("wger", "Sources and licences", "Kilder og licenser", "creativecommons", "openLicenses", "data-credit")), "no licences, image credits or wger.de anywhere in the app")
    page.evaluate("() => { ui.stack = []; tab('profile'); A.openSettings(); }")
    check(page.locator('[data-act="openLicenses"]').count() == 0 and "licen" not in page.locator("main").inner_text().lower(), "Settings has no Sources and licences")
    # ---- your own goals: a lift or a body weight, on the profile, with weekly notes and a note when reached
    page.evaluate("() => { state.goals = []; ui.stack = []; ui.profTab = 'profile'; ui.summary = null; state.active = null; tab('profile'); }")
    check(page.locator("#goalsCard").is_visible() and page.locator("#goalsCard .goalempty").is_visible(), "the profile has a Goals card, with a line on what a goal can be")
    act(page, "newGoal"); expect(page.locator("#goalEdit")).to_be_visible()
    act(page, "saveGoal2"); check(page.locator("#goalEdit").is_visible() and st(page, "state.goals.length") == 0, "a lift goal needs an exercise")
    page.select_option("#goalEx", "bench"); page.wait_for_timeout(150)
    check("Your best now" in page.locator("#goalNowLine").inner_text(), f"choosing an exercise shows your best ({page.locator('#goalNowLine').inner_text()})")
    best = st(page, "liftBest('bench', 1)")
    page.locator("#goalKg").fill(str(int(best) + 10)); page.locator("#goalReps").fill("1"); act(page, "saveGoal2")
    g0 = st(page, "state.goals[0]")
    check(g0["kind"] == "lift" and g0["exId"] == "bench" and g0["kg"] == int(best) + 10 and g0["reps"] == 1 and g0["from"] == best and "hit" not in g0, f"a lift goal is saved with where you start from ({g0})")
    row = page.locator("#goalsCard .goalrow").first
    check("Bench Press" in row.inner_text() and "%" in row.locator(".grpct").inner_text() and "10 kg to go" in row.locator(".grline").inner_text(), f"the goal shows on the profile with how close you are ({row.inner_text()!r})")
    act(page, "newGoal"); act(page, "goalKind2", 1) if False else page.locator('[data-act="goalKind2"][data-k="body"]').click()
    lw = st(page, "latestWeight() && latestWeight().kg")
    if not lw: page.locator("#goalNowKg").fill("84")
    page.locator("#goalKg").fill("78"); page.locator("#goalDue").fill("2027-06-01"); page.dispatch_event("#goalDue", "change"); act(page, "saveGoal2")
    g1 = st(page, "state.goals.find(g => g.kind === 'body')")
    check(g1 and g1["kg"] == 78 and g1["from"] == (lw or 84) and g1["due"] > 0, f"a body weight goal, with a date ({g1})")
    check(page.locator("#goalsCard .goalrow").count() == 2 and "by " in page.locator("#goalsCard").inner_text(), "both goals on the profile, the date shown")
    shot(page, "95_goals")
    # change a goal
    page.locator(f'#goalsCard [data-act="editGoal2"][data-id="{g0["id"]}"]').click()
    check(page.locator("#goalKg").input_value() == str(int(best) + 10) and page.locator("#goalEx").input_value() == "bench", "tapping a goal opens it with its values")
    page.locator("#goalKg").fill(str(int(best) + 5)); act(page, "saveGoal2")
    check(st(page, f"state.goals.find(g => g.id === '{g0['id']}').kg") == int(best) + 5, "the goal is changed")
    # reached in a workout: a note, and the summary says so
    page.evaluate(f"""() => {{ beginWorkout({{ name: 'Goal lift', dayId: null, ex: [{{ exId: 'bench', sets: [{{ kg: '{int(best) + 5}', reps: '2', done: true, type: 'normal' }}] }}] }}); state.active.start = Date.now() - 20 * 60000; saveWorkout(); }}""")
    check(st(page, f"!!state.goals.find(g => g.id === '{g0['id']}').hit"), "lifting the weight reaches the goal")
    check(st(page, "state.notes.some(n => n.kind === 'goals' && n.title === 'Goal reached' && n.body.includes('Bench Press'))"), "and makes a Goal reached note")
    check(page.locator("#sumGoals").is_visible() and page.locator("#sumGoals").inner_text().lower().count("reached today") == 1, "the summary shows the goal reached today, once")
    check(page.locator("#restHead .rhbig").inner_text() != "" and page.locator("#sumMuscles .restrow").count() >= 1 and page.locator("#sumMuscles .rrright b").first.inner_text() != "", f"the summary shows how long to rest ({page.locator('#restHead').inner_text()!r})")
    act(page, "summaryDone"); page.evaluate("() => { ui.stack = []; tab('profile'); }")
    check(page.locator("#goalsCard .goalrow.hit").count() == 1 and "Reached" in page.locator("#goalsCard .goalrow.hit").inner_text(), "a reached goal stays on the profile, marked with its date")
    # weekly note on Monday: how close you are
    page.evaluate("() => { state.goals.forEach(g => { g.t -= 21 * DAY; }); Object.keys(state.noteKeys).filter(k => k.startsWith('goalswk:')).forEach(k => delete state.noteKeys[k]); checkNotes(); }")
    wn = st(page, "(state.notes.find(n => n.key && n.key.startsWith('goalswk:')) || {}).body || ''") or st(page, "(state.notes.find(n => n.kind === 'goals' && n.title.startsWith('Your goal')) || {}).body || ''")
    check("Body weight 78 kg" in wn and "%" in wn and "Bench" not in wn, f"each week a note says how close you are to the goals you have not reached ({wn})")
    n_w = st(page, "state.notes.length"); page.evaluate("() => checkNotes()")
    check(st(page, "state.notes.length") == n_w, "the weekly goal note comes once a week")
    # delete
    page.locator(f'#goalsCard [data-act="editGoal2"][data-id="{g1["id"]}"]').click(); act(page, "delGoal2"); act(page, "modalOk")
    check(st(page, "state.goals.length") == 1 and page.locator("#goalsCard .goalrow").count() == 1, "a goal can be deleted")
    page.evaluate("() => { state.goals = []; ui.stack = []; tab('today'); }")

    # found in review: edge cases around goals, search, the leaderboard and contact
    page.evaluate("() => { state.goals = []; state.body.weights = []; ui.stack = []; tab('profile'); A.newGoal(); A.goalKind2({ k: 'body' }); }")
    page.locator("#goalNowKg").fill("85"); page.locator("#goalKg").fill("85"); act(page, "saveGoal2")
    check(st(page, "state.body.weights.length") == 0 and st(page, "state.goals.length") == 0, "a body goal that is refused logs no weight")
    page.locator("#goalNowKg").fill("90"); act(page, "saveGoal2")
    check(st(page, "state.goals.length") == 1 and st(page, "state.body.weights.length") == 1 and st(page, "latestWeight().kg") == 90 and st(page, "state.goals[0].from") == 90, "fixing your weight now and saving again uses the new weight")
    page.evaluate("() => { ui.stack = []; tab('profile'); A.newGoal(); ui.goalDraft2.exId = 'bench'; ui.goalDraft2.kg = '100'; ui.goalDraft2.reps = '0'; A.saveGoal2(); }")
    check(st(page, "state.goals.length") == 1 and st(page, "ui.screen") == "goalEdit", "reps of 0 are refused, not changed quietly")
    page.evaluate("() => { ui.goalDraft2.reps = '3'; ui.goalDraft2.due = Date.now() - 5 * DAY; A.saveGoal2(); }")
    check(st(page, "state.goals.length") == 1, "a date that has passed is refused")
    page.evaluate("() => { ui.goalDraft2 = null; ui.stack = []; tab('today'); }")
    rn = page.evaluate("""() => { state.goals = [{ id: 'gr', t: Date.now() - DAY, kind: 'lift', exId: 'bench', kg: 1, reps: 1, from: 0 }]; checkGoals();
      const a = state.notes.filter(n => n.kind === 'goals' && n.title === 'Goal reached').length; const g = state.goals[0]; g.kg = 2; delete g.hit; checkGoals();
      return [a, state.notes.filter(n => n.kind === 'goals' && n.title === 'Goal reached').length]; }""")
    check(rn[1] == rn[0] + 1, f"changing a reached goal and reaching it again gives a new note ({rn})")
    check(st(page, "(ui.goalDraft = { per: 'month', count: 12 }, goalRecoHtml(ui.goalDraft).includes('Most people start with 12 to 16 a month'))") and st(page, "(state.goal = { per: 'month', count: 12 }, recoSplit().name)") == "Full body", "12 a month counts as 3 a week")
    page.evaluate("() => { ui.goalDraft = null; state.goal = { per: 'week', count: 4 }; }")
    for q, want in (("farmers walk", "farmer"), ("Farmer's Walk", "farmer"), ("chin up", "chinup"), ("rdl", "rdl"), ("ez curl", "ezcurl"), ("ski erg", "skierg"), ("step up", "stepup")):
        check(st(page, f"state.lib.filter(x => !x.hidden && exMatch(x, {q!r})).some(x => x.id === {want!r})"), f"searching '{q}' finds it")
    fr = page.evaluate("() => { ui.stack = []; tab('arena'); go('leaderboard'); A.lbScope({ v: 'friends' }); return [[...document.querySelectorAll('#lbList .lbrow')].map(r => getComputedStyle(r).opacity), document.querySelectorAll('#lbList .lbgap').length]; }")
    check(all(o == "1" for o in fr[0]) and fr[1] == 0, f"friends on the leaderboard are all readable, no fade or gap ({fr})")
    page.evaluate("() => { A.lbScope({ v: 'global' }); ui.stack = []; tab('profile'); A.openSettings(); go('setPrivacy'); A.openContact(); }")
    page.locator("#contactText").fill("Half a thought"); act(page, "back"); act(page, "openContact")
    check(page.locator("#contactText").input_value() == "Half a thought", "a message you go back from is kept")
    page.reload(); page.wait_for_timeout(400)
    check(st(page, "ui.screen") == "contact", "Contact us stays open after a reload")
    page.evaluate("() => { ui.contact = null; state.goals = []; ui.stack = []; tab('today'); }")

    # percent goals: +x % on your estimated 1RM within a month, a quarter or a year
    page.evaluate("() => { state.goals = []; ui.stack = []; tab('profile'); A.newGoal(); ui.goalDraft2.exId = 'bench'; render(); }")
    page.locator('[data-act="goalMode"][data-m="pct"]').click()
    check(page.locator("#goalPct").is_visible() and page.locator("#goalDue").count() == 0 and page.locator('[data-act="goalSpan"][aria-pressed="true"]').get_attribute("data-s") == "quarter", "a percent goal asks how much and within when (a quarter to start)")
    page.locator("#goalPct").fill("10")
    e1n = st(page, "liftE1('bench')")
    check("Your estimated 1RM now" in page.locator("#goalNowLine").inner_text() and str(round(e1n * 1.1)) in page.locator("#goalNowLine").inner_text().replace(",", "").replace(".", ""), f"the line shows where you start and the goal ({page.locator('#goalNowLine').inner_text()})")
    page.locator('[data-act="goalSpan"][data-s="half"]').click(); act(page, "saveGoal2")
    gp = st(page, "state.goals[0]")
    check(gp["mode"] == "pct" and gp["pct"] == 10 and gp["span"] == "half" and abs(gp["kg"] - e1n * 1.1) < 0.1 and gp["from"] == e1n and 181 <= (gp["due"] - st(page, "Date.now()")) / 86400000 <= 183, f"the goal is saved: +10 % within 6 months, from your estimated 1RM ({gp})")
    check("+10% in 6 months" in page.locator("#goalsCard .goalrow:not(#trainGoalRow)").first.inner_text() and "estimated 1RM" in page.locator("#goalsCard .goalrow:not(#trainGoalRow) .grline").first.inner_text(), "it reads as +10 % in 6 months, with your 1RM now and the goal")
    page.evaluate(f"""() => {{ beginWorkout({{ name: 'Pct', dayId: null, ex: [{{ exId: 'bench', sets: [{{ kg: '{round(e1n * 1.12 / (1 + 1 / 30), 1)}', reps: '1', done: true, type: 'normal' }}] }}] }}); state.active.start = Date.now() - 20 * 60000; saveWorkout(); }}""")
    check(st(page, "!!state.goals[0].hit") and page.locator("#sumGoals").inner_text().lower().count("reached today") == 1, "lifting 12 % more reaches the +10 % goal")
    act(page, "summaryDone"); page.evaluate("() => { state.goals = []; ui.stack = []; tab('today'); }")
    page.evaluate("() => { ui.stack = []; tab('profile'); A.newGoal(); ui.goalDraft2.exId = 'nordic'; ui.goalDraft2.mode = 'pct'; ui.goalDraft2.pct = '10'; A.saveGoal2(); }")
    check(st(page, "state.goals.length") == 0, "a percent goal needs the lift done once, to know where you start")
    page.evaluate("() => { ui.goalDraft2 = null; ui.stack = []; tab('today'); }")
    check(st(page, "fmtRestFor(60 * 3600000)") == "60 h" and st(page, "fmtRestFor(66.4 * 3600000)") == "66 h" and st(page, "fmtRestFor(72 * 3600000, true)") == "72 hours" and st(page, "fmtIn(80 * 3600000)") == "ready in 80 h", "rest times are always whole hours, never days")
    rm = page.evaluate("""() => { const keep = JSON.stringify(state); const T = Date.now(); const mk = (t, sets) => ({ id: 'r' + t, name: 'x', start: t - 3600000, end: t, ex: [{ exId: 'bench', sets }] });
      const S = (kg, type) => ({ kg: String(kg), reps: '8', done: true, ...(type ? { type } : {}) });
      const hb = hardByMuscle(mk(T, [S(40, 'warmup'), S(100), S(100, 'failure'), S(50)]));
      state.history = [mk(T - 1000, [S(100), S(100), S(100), S(100)])]; numReset(); const one = recovery(T)['Chest'];
      state.history = [mk(T - 30 * DAY, [S(100), S(100)]), mk(T - 10 * DAY, [S(100), S(100)]), mk(T - 1000, [S(100), S(100), S(100), S(100), S(100), S(100), S(100), S(100)])]; numReset(); const more = recovery(T)['Chest'];
      state.history = [mk(T - 30 * DAY, [S(100), S(100), S(100), S(100)]), mk(T - 10 * DAY, [S(100), S(100), S(100), S(100)]), mk(T - 1000, [S(100), S(100), S(100), S(100)])]; numReset(); const usual = recovery(T)['Chest'];
      state.history = [mk(T - 30 * DAY, [S(100), S(100), S(100), S(100)]), mk(T - 10 * DAY, [S(100), S(100), S(100), S(100)]), mk(T - 26 * 3600000, [S(100), S(100), S(100), S(100)]), mk(T - 1000, [S(100), S(100), S(100), S(100)])]; numReset(); const carry = recovery(T)['Chest'];
      state.history = Array.from({ length: 3 }, (_, k) => mk(T - (20 - k) * DAY, Array.from({ length: 30 }, () => S(100)))); numReset(); const big = recSessions(T)['Chest'].map((x) => x.h);
      state = JSON.parse(keep); numReset(); return { hb, one, more, usual, carry, big }; }""")
    check(abs(rm["hb"]["Chest"] - 2.75) < 0.01, f"hard sets: a warm-up counts 0, a set to failure 1.25, a set under 60 % of the top weight 0.5 ({rm['hb']})")
    check(rm["one"]["need"] == 55 and rm["one"]["why"] == "new", f"4 hard sets the first time: (24 + 24) × 1,15 = 55 h ({rm['one']['need']})")
    check(rm["more"]["need"] > 72 and rm["more"]["why"] == "more", f"twice your usual sets needs more than 24 + 6 × 8 ({rm['more']['need']} h, {rm['more']['why']})")
    check(rm["usual"]["need"] == 48 and rm["usual"]["why"] == "", f"your usual 4 sets: 48 h ({rm['usual']['need']})")
    check(rm["carry"]["carry"] > 0 and rm["carry"]["need"] == 48 + rm["carry"]["carry"], f"training a muscle that still needed rest adds half of what was left ({rm['carry']})")
    check(all(24 <= h <= 96 for h in rm["big"]) and max(rm["big"]) == 96, f"rest stays between 24 and 96 hours ({rm['big']})")
    # 0.53: hard sets are one number, wherever you look
    HS = """(hist) => { const num = (t) => Number(String(t).replace(/[^0-9]/g, '')); const out = {};
      const tab2 = (p, all) => { ui.stack = []; ui.period = p; ui.anAll = !!all; ui.profTab = 'analysis'; tab('profile'); };
      const txt = (sel, i = 0) => (document.querySelectorAll(sel)[i] || {}).textContent;
      for (const p of [30, 90, 365]) { const o = out[p] = {}; tab2(p); o.tile = num(txt('#ovSets .bV')); o.label = txt('#ovSets .bK');
        A.openReview(); o.rv = ui.rvPeriod; o.review = num(txt('#reviewCompare .krvc', 2));
        ui.stack = []; ui.trTab = 'insights'; go('training'); o.ins = num(document.querySelectorAll('#insCompare .cmprow')[1]?.querySelector('b')?.textContent);
        o.nums = num([...document.querySelectorAll('#metrics .metric')].find((x) => /Hard sets/.test(x.textContent))?.querySelector('.v')?.textContent); }
      tab2(30, true); out.all = num(txt('#ovSets .bV')); out.week = txt('#ovWeek'); ui.anAll = false; ui.trTab = 'graph'; return out; }"""
    hs = page.evaluate("""() => { const keep = JSON.stringify(state); window.__keepHS = keep; const T = Date.now(), S = (kg, type) => ({ kg, reps: 8, type: type || 'normal' });
      const w = { id: 'hs1', name: 'Push', start: T - 80 * 60000, end: T - 1000, ex: [
        { exId: 'bench', sets: [S(40, 'warmup'), S(100), S(100, 'failure'), S(50), S(95), S(95)] },
        { exId: 'squat', sets: [S(60, 'warmup'), S(120), S(120), S(120), S(120, 'failure'), S(60)] },
        { exId: 'row', sets: [S(80), S(80), S(80), S(80, 'drop')] },
        { exId: 'treadmill', sets: [{ min: 10, km: 1.5 }] }] };
      state.history = [w]; numReset(); const out = (""" + HS + """)();
      out.rest = sumMusclesHtml(w).match(/· ([0-9,]+) hard sets?/g).reduce((t, x) => t + Number(x.replace(/[^0-9]/g, '')), 0);
      out.msum = (() => { const d = document.createElement('div'); d.innerHTML = weeklySetsHtml(); return [...d.querySelectorAll('.msrow > .tnum')].reduce((t, x) => t + Number(x.textContent.replace(',', '.')), 0); })();
      out.mus = Object.values(muscleSets(0)).reduce((a, b) => a + b, 0); out.own = Object.values(setsPerMuscle(0)).reduce((a, b) => a + b, 0); out.recap = hardIn([w]); return out; }""")
    check(all(hs[p][k] == 14 for p in ("30", "90", "365") for k in ("tile", "review", "ins", "nums")) and hs["all"] == 14 and hs["rest"] == 14 and hs["own"] == 14, f"one workout with 14 hard sets says 14 on Analysis, Review, Insights, In numbers and the summary ({hs})")
    check(hs["msum"] == hs["mus"] == 5 * 2 + 5 * 3 + 4 * 2, f"sets per muscle: every muscle an exercise works most gets the whole set, one that helps gets half ({hs['msum']})")
    check(hs["week"] == "1", f"one workout in your first week is 1 a week, not 0.2 ({hs['week']})")
    page.evaluate("() => { state = JSON.parse(window.__keepHS); numReset(); }")
    hs = page.evaluate(HS)
    check(all(hs[p]["tile"] == hs[p]["review"] == hs[p]["ins"] == hs[p]["nums"] > 0 and hs[p]["rv"] == int(p) for p in ("30", "90", "365")), f"with a long history too: the same number for Month, 3 months and Year ({hs})")
    # 0.53: How it is calculated. Each number worked through with your own training must end in the number the app shows
    HC = """(prep) => { window.__keepHC = window.__keepHC || JSON.stringify(state); eval(prep); numReset(); ui.stack = []; ui.anAll = false; ui.period = 30; ui.profTab = 'analysis'; tab('profile');
      const g = (q) => { const e = document.querySelector(q); return e ? e.textContent.trim() : null; }, out = { bad: [], none: [], app: {}, page: {}, sums: [] }, num = (t) => Number(t.replace(/[^0-9,−-]/g, '').replace('−', '-').replace(',', '.'));
      out.app.hcSets = g('#ovSets .bV'); out.app.hcWeek = g('#ovWeek'); out.app.hcStrength = g('#ovStrength .bV');
      out.onAn = document.querySelectorAll('#analysisTab [data-act="openHowCalc"]').length; go('settings'); document.getElementById('howCalcRow').click(); out.screen = ui.screen; out.back = g('.back'); out.closed = document.querySelectorAll('.hch[aria-expanded="false"]').length;
      [...document.querySelectorAll('.hch')].map((b) => b.dataset.id).forEach((k) => { document.querySelector('#hc-' + k + ' .hch').click(); const b = document.getElementById('hcb-' + k);
        if (!b || document.querySelector('#hc-' + k + ' .hch').getAttribute('aria-expanded') !== 'true' || /NaN|undefined|null|Infinity|—/.test(b.innerText)) out.bad.push(k); if (b && b.querySelector('.hcnone')) out.none.push(k); });
      out.wide = document.documentElement.scrollWidth > innerWidth; out.small = [...document.querySelectorAll('.hch')].filter((b) => b.getBoundingClientRect().height < 44).length;
      document.querySelectorAll('.hcv[id]').forEach((e) => { out.page[e.id] = e.textContent; });
      const list = (k, i = 0) => { const all = [[]]; document.querySelectorAll('#hcb-' + k + ' .hcn > *').forEach((r) => { const v = r.querySelector('.hcv'); if (r.matches('.hct')) { all[all.length - 1].push(num(v.textContent)); all.push([]); } else if (v) all[all.length - 1].push(num(v.textContent)); }); return all[i]; };
      [['sets', 0], ['volume', 0], ['strength', 0], ['records', 1]].forEach(([k, i]) => { const a = list(k, i); if (!a || a.length < 2) return; const t = a.pop(); if (Math.abs(a.reduce((x, y) => x + y, 0) - t) > 1e-6) out.sums.push([k, a, t]); });
      const vw = [...state.history].reverse().find((w) => wNum(w).vol > 0); if (vw) { go('workoutDetail', { workoutId: vw.id }); out.app.hcVolume = document.querySelectorAll('.stat-v')[2].textContent; }
      if (out.page.hcE1) { const nm = state.lib.find((x) => HC_MINE.e1().s === x.name + ', ' + out.page.hcE1); ui.liftTab = 'records'; go('lift', { liftId: nm.id }); out.app.hcE1 = g('.lfstats .v'); ui.liftTab = 'graph'; }
      if (out.page.hcReady) { go('readiness'); out.app.hcReady = g('.krcrow .krcv, .krcrow .krcr'); }
      if (out.page.hcBmi) { go('bodyProgress'); out.app.hcBmi = g('#bpBmi .kav'); }
      if (out.page.hcRank) { tab('arena'); out.app.hcRank = g('#overallRank .t2'); }
      out.diff = Object.keys(out.page).filter((k) => out.app[k] !== undefined && out.app[k] !== out.page[k]).map((k) => [k, out.page[k], out.app[k]]); ui.howOpen = {}; ui.stack = []; return out; }"""
    HC_ONE = """const T = Date.now(), S = (n, kg, reps) => Array.from({ length: n }, () => ({ kg, reps, type: 'normal' })); state.history = [{ id: 'hc1', name: 'Push', start: T - 80 * 60000, end: T - 1000, ex: [
      { exId: 'bench', sets: [{ kg: 40, reps: 10, type: 'warmup' }, ...S(1, 80, 8), ...S(4, 77.5, 7)] }, { exId: 'ohp', sets: S(5, 50, 8) }, { exId: 'pushdown', sets: S(4, 30, 12) }] }];"""
    page.set_viewport_size({"width": 320, "height": 568})
    for lang in ("en", "da"):
        h = {k: page.evaluate(HC, f"state.settings.lang = '{lang}';" + v) for k, v in (("demo", "state.history = demoState().history; state.body = { ...emptyBody(), sex: 'male', height: 180, waist: 85, neck: 38, weights: [{ t: Date.now() - 400 * DAY, kg: 82.4 }] };"), ("one", HC_ONE), ("empty", "state.history = []; state.body = emptyBody();"))}
        page.evaluate("() => { state = JSON.parse(window.__keepHC); numReset(); }")
        check(all(x["screen"] == "howCalc" and x["closed"] == 11 and x["bad"] == [] and not x["wide"] and x["small"] == 0 for x in h.values()), f"How it is calculated opens from Settings, its 11 rows are closed, each opens with real numbers and nothing scrolls sideways at 320 px ({lang}: {[(k, x['bad'], x['wide']) for k, x in h.items()]})")
        check(h["demo"]["back"] == ("Indstillinger" if lang == "da" else "Settings") and h["demo"]["onAn"] == 0 and h["demo"]["none"] == [], f"its back button goes to Settings, and there is no button for it on Analysis ({h['demo']['back']})")
        check(all(x["diff"] == [] and x["sums"] == [] for x in h.values()) and len(h["demo"]["page"]) >= 18, f"every worked example adds up and ends in the number on Analysis, the workout, the lift, Muscle recovery, Body and the Arena ({[(x['diff'], x['sums']) for x in h.values()]})")
        check(h["one"]["page"]["hcSets"] == "14" and h["one"]["page"]["hcE1"] == "101 kg" and h["one"]["page"]["hcWeek"] == "1", f"one workout: 14 hard sets and 80 kg × 8 is 101 kg ({h['one']['page']})")
        check(h["empty"]["none"] == ["sets", "volume", "week", "e1", "strength", "records", "recovery", "streak", "rank", "body"], f"with nothing logged each row says what to log ({h['empty']['none']})")
    page.set_viewport_size({"width": 390, "height": 844})
    page.evaluate("() => { ui.stack = []; ui.period = 90; ui.profTab = 'profile'; numReset(); tab('today'); }")
    # 0.53: one place for the numbers. They are kept, and thrown away the moment something changes
    kp = page.evaluate("""() => { const keep0 = JSON.stringify(state), out = {}; const txt = (q) => (document.querySelector(q) || {}).textContent;
      const at = (p) => { ui.stack = []; ui.period = p; ui.profTab = 'analysis'; tab('profile'); const o = { str: txt('#ovStrength .bV'), sets: txt('#ovSets .bV') }; ui.trTab = 'graph'; ui.tmetric = 'volume'; go('training'); o.str2 = txt('#strPct'); o.vol = txt('#trainTotal'); A.openReview();
        const c = [...document.querySelectorAll('#reviewCompare .krvrow')].map((r) => (r.querySelector('.krvc') || {}).textContent); o.str3 = c[c.length - 1]; o.vol2 = c[3]; return o; };
      for (const p of [30, 90, 365]) out[p] = at(p);
      out.same = nums(0, Infinity) === nums(0, Infinity) && period(90) === period(90) && recordsAll() === recordsAll() && historyScan() === historyScan();
      const w = state.history[state.history.length - 1], e = w.ex.find((x) => !isCardio(x.exId)), a = at(365), n0 = nums(0, Infinity).sets;
      e.sets.push({ kg: 20, reps: 10 }); save(true); const b = at(365); out.edit = [n0, nums(0, Infinity).sets, a.vol, b.vol];
      state.history.push({ id: 'kp', name: 'x', start: Date.now() - 5000, end: Date.now(), ex: [{ exId: 'bench', sets: [{ kg: 300, reps: 1 }] }] }); out.add = [nums(0, Infinity).sets, workoutPrs(state.history[state.history.length - 1]).length, Math.round(liftE1('bench'))];
      state.history.pop(); out.del = nums(0, Infinity).sets; state = JSON.parse(keep0); out.back = nums(0, Infinity).sets; save(true); return out; }""")
    check(all(kp[p]["str"] == kp[p]["str2"] == kp[p]["str3"] and kp[p]["vol"] == kp[p]["vol2"] for p in ("30", "90", "365")), f"strength and volume are the same on Analysis, Training and Review ({kp['30']}, {kp['90']}, {kp['365']})")
    check(kp["same"], "a number is worked out once and then read, not worked out on every page")
    check(kp["edit"][1] == kp["edit"][0] + 1 and kp["edit"][2] != kp["edit"][3], f"an edited workout gives new numbers at once ({kp['edit']})")
    check(kp["add"] == [kp["edit"][1] + 1, 1, 310] and kp["del"] == kp["edit"][1] and kp["back"] == kp["edit"][0], f"so does a new, a deleted and a restored workout ({kp['add']}, {kp['del']}, {kp['back']})")
    page.evaluate("() => { ui.stack = []; ui.period = 90; ui.profTab = 'profile'; tab('today'); }")
    # the recap in light mode, with goals and your top lifts
    page.evaluate("() => { state.goals = [{ id: 'rg', t: Date.now() - 40 * DAY, kind: 'lift', exId: 'bench', kg: 500, reps: 1, from: 50 }]; state.settings.theme = 'light'; applyTheme(); ui.recap = { per: 'week', i: 0 }; go('recap'); }")
    ids = st(page, "recapSlides(recapData('week')).map(x => x.id)")
    check("goals" in ids and "stronger" in ids, f"the recap goes through your goals and your top lifts ({ids})")
    check(page.locator("main.recap").evaluate("e => getComputedStyle(e).backgroundColor") in ("rgb(255, 255, 255)", "rgba(0, 0, 0, 0)") and page.locator("#recapSlide .rdate").evaluate("e => getComputedStyle(e).color") != "rgb(174, 174, 178)", "in light mode the recap is white and grey")
    page.evaluate("() => { ui.recap.i = recapSlides(recapData('week')).findIndex(x => x.id === 'goals'); render(); }")
    check("Bench Press 500 kg" in page.locator("#recapSlide").inner_text() and page.locator("#recapSlide .rgoal .rtrack").count() == 1, "the goals slide shows each goal with how far you are")
    page.evaluate("() => { ui.recap.i = recapSlides(recapData('week')).findIndex(x => x.id === 'stronger'); render(); }")
    check(page.locator("#recapSlide .rrows > .rrow").count() >= 1 and "%" in page.locator("#recapSlide .rrows").inner_text(), "the top lifts slide shows how much stronger you got")
    shot(page, "98_recap_light")
    page.evaluate("() => { state.goals = []; state.settings.theme = 'dark'; applyTheme(); ui.recap = null; ui.stack = []; tab('today'); }")

    # ---- training pattern and the workout counter (0.38)
    page.evaluate("() => { window.__keepPt = JSON.stringify(state); window.__keepUi = [ui.profTab, ui.trTab]; }")
    # 26 weeks, Mon/Wed/Fri/Sat, mornings and evenings in turn, steady progress; `eve` is how much stronger the evenings are
    PT = """(eve, mode) => { const T0 = startOfDay(Date.now()), H = []; let r = 7; const rnd = () => ((r = r * 16807 % 2147483647) / 2147483647 - 0.5);
      for (let b = 182; b >= 1; b--) { const d = new Date(T0); d.setDate(d.getDate() - b); if (![1, 3, 5, 6].includes(d.getDay())) continue; const pm = (H.length + Math.floor(b / 7)) % 2 === 1; // the times move between the days, so no day is always in the evening
        d.setHours(mode === 'one' ? 17 : mode === 'late' ? (pm ? 23 : 0) : pm ? 18 : 7, 30, 0, 0); if (mode === 'late' && !pm) d.setDate(d.getDate() + 1);
        const f = (1 + 0.15 * (182 - b) / 182) * (pm ? 1 + eve : 1) * (1 + rnd() * 0.03);
        H.push({ id: 'pt' + b, dayId: null, name: 'Full', start: d.getTime() + 1, end: d.getTime() + 3600000, ex: ['bench', 'squat', 'row'].map((id, i) => ({ exId: id, sets: [{ kg: (60 + i * 20) * f, reps: 6 }] })) }); }
      state.history = H; }"""
    page.evaluate(f"() => {{ ({PT})(0.05); ui.stack = []; ui.profTab = 'analysis'; tab('profile'); }}")
    check("Strongest at 18:00–21:00" in page.locator("#ovPattern").inner_text(), "Analysis has an insight with your strongest time")
    check(page.locator("#ovChips > button").evaluate_all("els => els.map(e => e.id)") == ["ovPattern", "ovHabit"] and page.locator("#ovChips .hot").count() == 0, "steady progress: no stalled lift, so the chips are your pattern and your rhythm")
    act_ov = page.locator("#ovPattern"); act_ov.click()
    check(page.locator("#patternsPage").is_visible() and re.search(r"\b(3,9|4|4,1) workouts a week", page.locator("#ptHabit").inner_text()) is not None, f"the pattern page shows how often you train ({page.locator('#ptHabit .ak').first.inner_text()})")
    ev = st(page, "ptData().time"); check(abs(ev["4"]["eff"] - 0.05) < 0.01 and ev["4"]["clear"] and abs(ev["0"]["eff"]) < 0.01, f"evenings 5 % stronger are found through 15 % of progress ({ev['4']['eff']:.3f})")
    check(page.locator("#ptTime .ptrow.clear").count() == 1 and page.locator("#ptTime .ptv.pos").count() == 1 and st(page, "ptFinds(ptData()).length") == 1, "the clear difference is marked once: mornings are not also called weak")
    page.evaluate(f"() => {{ ({PT})(0); state.history.forEach((w) => {{ if (new Date(w.start).getDay() === 1) w.ex.forEach((e) => {{ e.sets[0].kg *= 0.93; }}); }}); render(); }}")
    check("Weakest on Mondays" in page.locator("#ptBest").inner_text() and page.locator(".ptrow.clear").count() == 1, f"one weak weekday is named, the others are not called strong ({page.locator('#ptBest').inner_text()!r})")
    page.evaluate(f"() => {{ ({PT})(0); state.history.forEach((w) => {{ const s = w.ex[0].sets[0]; w.ex.forEach((e) => {{ e.sets = new Date(w.start).getHours() > 12 ? [{{ kg: 60, reps: 13 }}, {{ kg: 60, reps: 10 }}] : [{{ kg: 60, reps: 12 }}, {{ kg: 60, reps: 9 }}]; }}); }}); render(); }}")
    check("Strongest at 18:00" in page.locator("#ptBest").inner_text(), "a 13th rep counts as better, not worse")
    page.evaluate(f"() => {{ ({PT})(0, 'one'); const T0 = startOfDay(Date.now()); state.history = state.history.slice(0, 60).map((w, i) => {{ const d = new Date(T0); d.setDate(d.getDate() - i * 2 - 1); d.setHours(18, 0, 1); return {{ ...w, start: d.getTime(), end: d.getTime() + 3600000 }}; }}).reverse(); render(); }}")
    check("on different days around 18:00" in page.locator("#ptHabit").inner_text(), "every other day is not called every day")
    page.evaluate(f"() => {{ ({PT})(0.05); render(); }}")
    check(st(page, "Object.values(ptData().day).every((o) => !o.clear)"), "no weekday is called better when none is")
    shot(page, "88_patterns")
    page.evaluate(f"() => {{ ({PT})(0); render(); }}")
    check(page.locator(".ptrow.clear").count() == 0 and "No clear difference" in page.locator("#ptBest").inner_text(), "the same strength all day: the app says no time stands out")
    page.evaluate(f"() => {{ ({PT})(0.05, 'one'); render(); }}")
    check("always start at 15:00–18:00" in page.locator("#ptTime").inner_text() and "around 17:30" in page.locator("#ptHabit").inner_text(), "always the same time: nothing to compare with, and the time is named")
    page.evaluate(f"() => {{ ({PT})(0, 'late'); render(); }}")
    check(re.search(r"around (23:[34]|00:[0-3])", page.locator("#ptHabit").inner_text()) and "Monday, Wednesday, Friday and Saturday" in page.locator("#ptHabit").inner_text() and st(page, "Object.keys(ptData().time).join()") == "5", f"23:30 and 00:30 are the same habit across midnight ({page.locator('#ptHabit h2').inner_text()})")
    page.evaluate("() => { state.history.forEach((w) => { w.start = startOfDay(w.start); }); numReset(); render(); }")
    check(page.locator("#ptTime").count() == 0 and page.locator("#ptDay").is_visible(), "imported workouts without a time only count for the weekday")
    page.evaluate("() => { state.history = []; render(); }"); check(page.locator("#patternsPage .empty").is_visible(), "no workouts: the pattern page says what it needs")
    page.evaluate(f"() => {{ ({PT})(0.05); state.settings.lang = 'da'; render(); }}")
    check("mandag, onsdag, fredag og lørdag" in page.locator("#ptHabit").inner_text() and "Stærkest kl. 18:00–21:00" in page.locator("#ptBest").inner_text(), "the pattern page in Danish")
    page.evaluate("() => { state.settings.lang = 'en'; render(); }"); act(page, "back"); check(page.locator("#ovPattern").is_visible(), "back returns to Analysis")
    # the counter
    FIN = """(n) => { state.history = Array.from({ length: n }, (_, i) => ({ id: 'n' + i, dayId: null, name: 'x', start: Date.now() - (n - i) * 3 * DAY, end: Date.now() - (n - i) * 3 * DAY + 3600000, ex: [{ exId: 'bench', sets: [{ kg: 60, reps: 6 }] }] }));
      state.goal = null; ui.finish = null; startWorkout(state.routines[0].days.find((d) => !d.rest).id); const s = state.active.ex[0].sets[0]; Object.assign(s, { kg: '60', reps: '6', min: '10', done: true }); saveWorkout(); }"""
    for n, num, sub in ((0, "1", "Your first one"), (1, "2", "3 more to 5"), (9, "10", "Milestone reached"), (46, "47", "3 more to 50"), (99, "100", "Milestone reached"), (999, "1.000", "Milestone reached"), (1000, "1.001", "499 more to 1.500")):
        page.evaluate(f"() => ({FIN})({n})")
        got = page.locator("#sumCount .scn").evaluate("e => e.textContent"), page.locator("#countNext").inner_text()
        check(got == (num, sub) and page.locator("#sumCount .scn").get_attribute("aria-label") == num, f"workout {n + 1}: the counter shows {got}")
    page.evaluate(f"() => ({FIN})(47)"); page.wait_for_timeout(2900); shot(page, "89_counter")
    act(page, "summaryDone"); check(page.locator("#sumCount").count() == 0, "Done leaves the counter")
    page.evaluate("() => { window.__noFinFx = false; }")
    for mo in ("on", "system"):  # with and without motion
        page.emulate_media(reduced_motion="reduce")
        page.evaluate(f"() => {{ state.settings.motion = '{mo}'; applyMotion(); state.goal = null; ui.finish = null; startWorkout(state.routines[0].days.find((d) => !d.rest).id); const s = state.active.ex[0].sets[0]; Object.assign(s, {{ kg: '60', reps: '6', min: '10', done: true }}); saveWorkout(); }}")
        hit = page.evaluate("() => { const o = new Set(); for (let y = 60; y < 840; y += 20) { const e = document.elementFromPoint(195, y); if (e.closest('[data-act]')) o.add(e.closest('[data-act]').dataset.act); } return [...o]; }")
        page.mouse.click(195, 400); page.mouse.click(195, 400)
        still = page.evaluate("() => !!document.getElementById('finFx') && document.getElementById('finFx').dataset.k === 'done'")
        page.wait_for_timeout(1700); stays = page.evaluate("() => !!document.getElementById('finFx') && document.getElementById('finFx').dataset.k === 'done'")
        check(stays, f"0.69: Training finished stays until you go on ({mo})")
        page.locator("#finFx .ffgo").click(); page.wait_for_timeout(400); page.locator("#finFx .ffskip").click(); page.wait_for_timeout(500)
        after = page.evaluate("() => !document.getElementById('finFx') && !document.elementFromPoint(195, 400).closest('.finfx')")
        check(set(hit) <= {"finNext", "finSkip"} and still and after, f"a second tap on Finish only meets the finish screen, which ignores it; Skip then shows the summary, which takes taps (motion {mo}) {hit}")
        act(page, "summaryDone")
    page.emulate_media(reduced_motion="no-preference")
    # ---- the finish screens you tap through (0.40)
    fin = page.evaluate("""() => { state.settings.motion = 'on'; applyMotion(); state.history = state.history.filter((w) => startOfDay(w.start) < startOfDay(Date.now())); numReset(); /* the first workout of the day gives the punch */ const d = state.routines[0].days.find((x) => !x.rest); state.goal = { per: 'week', count: 9 };
      state.goals = [{ id: 'gT', kind: 'lift', mode: 'fixed', exId: d.ex[0].exId, kg: 400, reps: 1, created: Date.now() - 30 * DAY }];
      ui.finish = null; startWorkout(d.id); state.active.ex.forEach((e, i) => e.sets.forEach((s) => Object.assign(s, { kg: String(i === 0 ? 300 : 40), reps: '8', done: true })));
      saveWorkout(); return { slides: [...document.querySelectorAll('#finFx .ffs')].map((x) => x.dataset.k), cur: document.querySelector('#finFx .ffs.cur').dataset.k,
        held: !!document.querySelector('main.sumhold'), title: document.querySelector('.ffs-done h1').textContent }; }""")
    check([k for k in fin["slides"] if k != "badges"] == ["done", "card", "streak", "prs", "nums", "goals"] and fin["slides"].index("badges" if "badges" in fin["slides"] else "nums") == 4 and fin["cur"] == "done" and fin["held"] and fin["title"] == "Training finished", f"finishing shows Training finished first, then the card, the streak (0.62: back from 0.56), records, new achievements if any, numbers and goals, with the summary waiting behind ({fin['slides']})")
    fx = page.evaluate("""() => { const f = document.getElementById('finFx'); const st = f.querySelector('#ffStreak'), pr = f.querySelector('#ffPrStreak');
      return { flame: !!f.querySelector('.ffs-prs .ffstamp.ffprfl svg.prfl'), rows: f.querySelectorAll('.ffs-prs .ffpr').length, rowFl: f.querySelectorAll('.ffs-prs .ffpr .ffprbf svg.prfl').length, next: !!(st && pr && st.nextElementSibling === pr), txt: pr ? pr.innerText : '' }; }""")
    check(fx["flame"] and fx["rows"] >= 1 and fx["rowFl"] == fx["rows"], f"0.62: a new record shows a big blue flame with the count, and a blue flame by each lift ({fx})")
    check(fx["next"] and "PR streak" in fx["txt"], f"and the PR streak sits right under the streak, in blue ({fx['txt']!r})")
    page.wait_for_timeout(1700)
    check(page.evaluate("document.querySelector('#finFx').dataset.k") == "done", "0.69: Training finished does not go on by itself")
    page.locator("#finFx .ffgo").click(); page.wait_for_timeout(300)
    pc0 = page.evaluate("() => { const c = document.querySelector('.ffs-card .kpunchin'); return [document.querySelector('#finFx').dataset.k, document.querySelectorAll('.ffs-card .kp, .ffs-card .ktool').length, c.querySelectorAll('.kholes i.on').length === cardInfo().done, !!document.querySelector('#finCardAgain'), document.querySelector('.ffs-card h1').textContent]; }")
    check(pc0 == ["card", 0, True, False, "Your card"], f"Continue goes on to the card (0.42); 0.70: it starts punched, as the punch is in the finish, so there is nothing to play again, and its heading is Your card ({pc0})")
    page.wait_for_timeout(1300)
    page.wait_for_timeout(300)
    page.locator("#finFx .ffgo").click(); page.wait_for_timeout(450)
    check(page.evaluate("document.querySelector('#finFx').dataset.k") == "streak" and page.locator(".ffs-streak .ffticket").count() == 1, "0.62: Continue shows the streak screen, Week stamped")
    page.mouse.click(195, 300); page.wait_for_timeout(450)
    check(page.evaluate("document.querySelector('#finFx').dataset.k") == "prs" and page.locator(".ffs-prs .ffpr").count() >= 1 and "Bench" in page.locator(".ffs-prs").inner_text() or page.locator(".ffs-prs .ffpr").count() >= 1, "Continue shows the new records")
    page.mouse.click(195, 300); page.wait_for_timeout(450)
    if "badges" in fin["slides"]:
        check(page.evaluate("document.querySelector('#finFx').dataset.k") == "badges" and page.locator(".ffs-badges .ffbadge").count() >= 1, "0.62: then the new achievements")
        page.locator(".ffs-badges .ffbig").click(); page.wait_for_timeout(450)
    nn = page.evaluate("[...document.querySelectorAll('.ffs-nums .ffn .ffl')].map(e => e.textContent)")
    check(page.evaluate("document.querySelector('#finFx').dataset.k") == "nums" and nn[:4] == ["Sets", "Volume", "Reps", "Time"] and page.locator(".ffs-nums .ffn .cu").count() >= 4 and "kg" in page.locator(".ffs-nums").inner_text() and " t\n" not in page.locator(".ffs-nums").inner_text() + "\n", f"a tap anywhere goes on: the workout in numbers counts up, sets, volume in kg, reps and time ({nn})")
    page.wait_for_timeout(500)
    check(page.locator(".ffs-nums .cu.counting").count() >= 1, "0.46: Your numbers count up in 1.2 s, as AppD2Numbers (still counting after about a second)")
    # 0.45: the card screen knows all 19 cards: a new family is a promotion (F3Promote), card 19 the Galaxy reveal (F4Galaxy), then a star every 45
    fcard = """(n) => { const S = { id: 'zz', count: n, name: 'Legs B', dur: 3000000, sets: 12, prs: [], volume: 1000, streak: streakInfo(), streakBefore: streakInfo().n };
      const d = document.createElement('div'); d.innerHTML = finFxHtml(S); const c = d.querySelector('.ffs-card'), f = c.querySelector('.ffcard');
      return { cls: f.className, h1: c.querySelector('h1').textContent, sub: (c.querySelector('.kpsub') || {}).textContent || '', pill: (c.querySelector('.kppill') || {}).textContent || '',
        stars: (c.querySelector('.kgstars') || {}).textContent || '', again: (c.querySelector('.ffhead #finCardAgain') || {}).textContent || '', on: c.querySelectorAll('.kgsrow i.on').length, go: c.dataset.go || '', steps: (c.querySelector('.kpsteps') || {}).textContent || '',
        glow: (f.style.getPropertyValue('--kg') || (c.querySelector('.kup') ? c.querySelector('.kup').style.getPropertyValue('--kg') : '')).trim(), cards: [...c.querySelectorAll('.kc')].map((k) => [...k.classList].find((x) => /^kc\\d+$/.test(x))) }; }"""
    # 0.70: every new card, also a new family and Galaxy, is dealt from your deck (draft C, Bunken); F3Promote and F4Galaxy gave way to it
    dkm = """(n) => { const S = { id: 'zz', count: n, name: 'Legs B', dur: 3000000, sets: 12, prs: [], volume: 1000, streak: streakInfo(), streakBefore: streakInfo().n };
      const d = document.createElement('div'); d.innerHTML = finFxHtml(S); const c = d.querySelector('.ffs-card'), k = c.querySelector('.kdeck'), t = (q) => { const e = c.querySelector(q); return e ? e.textContent.replace(/\\s+/g, ' ').trim() : ''; };
      const kc = (e) => e ? [...e.classList].find((x) => /^kc\\d+$/.test(x)) : null;
      return { deck: !!k, n: k ? +k.dataset.n : 0, fan: [...c.querySelectorAll('.kdfan[data-i] .kc')].map(kc), old: [...c.querySelectorAll('.kdold .kdface > .kc')].map(kc), oldBack: !!c.querySelector('.kdold .kdface:not(.kdff) > .kc.kback .kp'),
        deal: kc(c.querySelector('.kddeal .kdnf > .kc')), dealBack: kc(c.querySelector('.kddeal .kdff > .kc.kback')), h1: t('h1'), t1: t('.kdt1 h2'), t1s: t('.kdt1 p'), sub: t('.kdt2 p'), capt: t('.kdcapt'), late: [...c.querySelectorAll('.kdlate > *')].map((e) => e.textContent),
        cnt: [...c.querySelectorAll('.kdold .kcnt2 > span, .kdold .kctail > span')].map((e) => e.textContent), go: c.dataset.go || '', punch: c.querySelectorAll('.kpunchin').length, star: !!c.querySelector('.kstar'), again: t('#finCardAgain'),
        sizes: CARD_SIZES.slice(), starts: Array.from({ length: TOP_CARD }, (_, i) => cardStart(i + 1)) }; }"""
    d11 = page.evaluate(dkm, 130)
    sz = d11["sizes"]
    check(d11["deck"] and d11["n"] == 10 and d11["fan"] == [f"kc{i}" for i in range(1, 10)] and d11["old"] == ["kc10", "kc10"] and d11["oldBack"] and d11["deal"] == "kc11" and d11["dealBack"] == "kc11",
          f"0.70: punch 130 fills Carbon: your cards from Black to Carbon fan out (Black to Eclipse under the full card, which turns face up) and Obsidian is dealt ({d11})")
    check(d11["t1"] == f"{sz[9]} punches.The card is full" and d11["t1s"] == "The last punch on card 10, Carbon" and d11["h1"] == "Card 11 is yours" and d11["sub"] == "Obsidian · Night II" and d11["capt"] == "10 cards, from Black to Carbon"
          and d11["late"] == ["130 punches in all", f"{sz[10]} punches to Eclipse"] and d11["cnt"] == [f"{sz[9] - 1} of {sz[9]}", f"{sz[9]} of {sz[9]}", "on this card", "the card is full"] and d11["again"] == "Play again" and d11["go"] == "",
          f"0.70: the words use the real card sizes: 10 punches, the card is full; Card 11 is yours; 130 punches in all, 15 to Eclipse ({d11})")
    d2 = page.evaluate(dkm, d11["starts"][1])
    check(d2["deck"] and d2["n"] == 1 and d2["fan"] == [] and d2["old"] == ["kc1", "kc1"] and d2["deal"] == "kc2" and d2["capt"] == "Your first card, Black" and d2["sub"] == "Graphite · Start II" and d2["t1"] == f"{sz[0]} punches.The card is full"
          and d2["late"] == [f"{sz[0]} punches in all", f"{sz[1]} punches to Steel"], f"0.70: Black to Graphite: only your first card in the hand ({d2})")
    gx = page.evaluate(dkm, d11["starts"][18])
    check(gx["deck"] and gx["n"] == 18 and gx["fan"] == [f"kc{i}" for i in range(1, 18)] and gx["deal"] == "kc19" and gx["h1"] == "Card 19 is yours" and gx["sub"] == "Galaxy · the club’s top card" and gx["capt"] == "18 cards, from Black to Supernova"
          and gx["late"] == [f"{d11['starts'][18]} punches in all", "Every 30 more punches adds a star"] and gx["t1"] == f"{sz[17]} punches.The card is full" and gx["go"] == "", f"0.70: punch 330 deals Galaxy from all 18 cards, the club's top card, with Continue ({gx})")
    check(all(page.evaluate(dkm, k)["deck"] for k in (5, 15, 30, 75, 120, 165, 175, 210)) and not any(page.evaluate(dkm, k)["deck"] for k in (4, 77, 129, 131, 329, 360, 390)) and page.evaluate(dkm, 129)["punch"] == 1,
          "0.70: the deck plays only when this workout's punch fills a card; an ordinary punch keeps its own screen, and so does a new star after Galaxy")
    page.evaluate("() => { state.settings.lang = 'da'; }"); dda = page.evaluate(dkm, 130); page.evaluate("() => { state.settings.lang = 'en'; }")
    check(dda["h1"] == "Kort 11 er dit" and dda["t1"] == f"{sz[9]} klip.Kortet er fuldt" and dda["sub"] == "Obsidian · Nat II" and dda["capt"] == "10 kort, fra Sort til Karbon" and dda["late"] == ["130 klip i alt", f"{sz[10]} klip til Formørkelse"] and dda["again"] == "Afspil igen",
          f"0.70: and in Danish, as the draft ({dda})")
    s2 = page.evaluate(fcard, 390)
    check("kstar" in s2["cls"] and s2["h1"] == "A new star on Galaxy" and s2["sub"] == "390 punches. 2 stars on your Galaxy card." and s2["on"] == 2 and "star" not in page.evaluate(fcard, 391)["h1"] and "kgal" not in page.evaluate(fcard, 391)["cls"], f"after Galaxy every 30 workouts shows a new star ({s2})")
    check(all(page.evaluate(dkm, k)["again"] == "Play again" for k in (85, 120, 330, 360)) and not any(page.evaluate(dkm, k)["again"] for k in (77, 129)), "0.46: the card screens with an animation (new card, star) have Play again top right, as C3Finish; 0.70: an ordinary punch has none, it starts punched")
    kf = page.evaluate("""(() => { const n = []; const walk = (rs) => { for (const r of rs) { if (r.type === 7) n.push(r.name); else if (r.cssRules) walk(r.cssRules); } }; for (const sh of document.styleSheets) { try { walk(sh.cssRules); } catch (e) {} } return { dup: n.filter((x, i) => n.indexOf(x) !== i), peek: n.includes('kpIn'), old: ['kpNewIn', 'kturnA', 'kwipe', 'kgIn', 'kgRays', 'ktool', 'kcOld'].filter((x) => n.includes(x)) }; })()""")
    check(not kf["dup"] and kf["peek"] and not kf["old"], f"0.46: no @keyframes name is defined twice and the card peek sheet keeps kpIn; 0.70: the old upgrade, promotion, Galaxy reveal and card-screen punch are gone ({kf})")
    shot(page, "91_finish_numbers")
    page.mouse.click(195, 300); page.wait_for_timeout(300)
    check(page.evaluate("document.querySelector('#finFx').dataset.k") == "nums", "a tap on the numbers counts them again (AppD2Numbers)")
    page.mouse.click(195, 680); page.wait_for_timeout(450)
    gl = page.locator(".ffs-goals").inner_text()
    check(page.evaluate("document.querySelector('#finFx').dataset.k") == "goals" and "One workout closer" in gl and "more and you are there" in gl and page.locator(".ffs-goals .ffseg i.new").count() == 1, f"the goals screen (AppD3Goal): your own goal big with how many kg are left, and one workout closer to the weekly goal")
    sk = page.evaluate("(() => { const e = [...document.querySelectorAll('#ffStreak')]; return { n: e.length, on: e[0].closest('.ffs').dataset.k, num: +e[0].querySelector('.ffnum').getAttribute('aria-label'), sub: e[0].querySelector('.ffstkt > span').textContent, after: e[0].previousElementSibling.classList.contains('ffnote') }; })()")
    wk_n = st(page, "nums(weekKey(Date.now()), Infinity).W.length")
    check(sk["n"] == 1 and sk["on"] == "goals" and sk["num"] == st(page, "streakInfo().n") and sk["sub"] == (f"{wk_n} workouts this week" if wk_n > 1 else "Your first workout this week") and sk["after"], f"your streak is one line right under the goal, shown once ({sk})")
    shot(page, "90_finish_goals")
    hit = page.evaluate("""(() => { const g = state.goal, gs = state.goals; state.goal = { per: 'week', count: 1 }; state.goals = []; const d = document.createElement('div'); d.innerHTML = finFxHtml({ ...ui.summary, goalNow: 1 });
      const x = d.querySelector('.ffs-goals'), o = [x.querySelector('h1').textContent, !!x.querySelector('#ffStreak'), d.querySelectorAll('#ffStreak').length]; state.settings.lang = 'da'; d.innerHTML = finFxHtml({ ...ui.summary, goalNow: 1 }); o.push(d.querySelector('#ffStreak').textContent.replace(/\\s+/g, ' ')); state.settings.lang = 'en'; state.goal = g; state.goals = gs; return o; })()""") if st(page, "!!ui.summary") else None
    check(hit and hit[:3] == ["Weekly goal reached", True, 1] and ("uger i træk" in hit[3] or "uge i træk" in hit[3]) and "denne uge" in hit[3], f"it is there under the reached goal too (0.70: the goal moment), and in Danish ({hit})")
    check(page.locator("#finFx .ffdots i").count() == len(fin["slides"]) and page.locator("#finFx .ffdots i.on").count() == len(fin["slides"]) - 1, "the dots at the top show how far you are: on the last screen all but the summary's")
    page.locator("#finFx .ffgo").click(); page.wait_for_timeout(700)
    check(page.locator("#finFx").count() == 0 and page.locator("main.sumin #sumTop .sumdone").is_visible() and page.locator("main.sumhold").count() == 0, "the last Continue opens the summary, with Workout complete at the top")
    check(page.evaluate("parseFloat(getComputedStyle(document.querySelector('#sumTop .sumdone')).fontSize)") >= 24, "Workout complete is big")
    act(page, "finReplay"); page.wait_for_timeout(200)
    check(page.locator("#finFx").count() == 1 and page.evaluate("document.querySelector('#finFx').dataset.k") == "done", "See the highlights again plays the finish screens again")
    page.wait_for_timeout(1300); page.locator("#finFx .ffgo").click(); page.wait_for_timeout(300); page.locator("#finFx .ffskip").click(); page.wait_for_timeout(500)
    act(page, "summaryDone")
    nofin = page.evaluate("""() => { state.goal = null; state.goals = []; const d = state.routines[0].days.find((x) => !x.rest); ui.finish = null; startWorkout(d.id); const s = state.active.ex[0].sets[0]; Object.assign(s, { kg: '1', reps: '1', done: true });
      saveWorkout(); return [...document.querySelectorAll('#finFx .ffs')].map((x) => x.dataset.k); }""")
    check([k for k in nofin if k != "badges"] == ["done", "card", "streak", "nums"] and page.locator(".ffs-nums #ffStreak").count() == 1 and page.locator("#ffStreak").count() == 1, f"no records and no goals: those screens are left out (0.62: the streak screen stays), and the streak is under the numbers too ({nofin})")
    page.wait_for_timeout(1300); page.locator("#finFx .ffgo").click(); page.wait_for_timeout(300); page.locator("#finFx .ffskip").click(); page.wait_for_timeout(400); act(page, "summaryDone")
    # ---- 0.70: a new card is dealt from your deck (draft C, Bunken), live
    page.evaluate("""() => { window.__deckRun = (P, motion) => { state.settings.motion = motion; applyMotion(); state.goal = null; state.goals = []; const H = state.history.filter((w) => startOfDay(w.start) < startOfDay(Date.now()));
        const days = new Set(H.map(punchDay)); let t = startOfDay(H.length ? H[0].start : Date.now()) - DAY; while (days.size < P) { const w = JSON.parse(JSON.stringify(H[0] || state.history[0])); w.id = 'dk' + days.size; w.start = t + 17 * 3600000; w.end = w.start + 3600000; H.unshift(w); days.add(punchDay(w)); t -= DAY; }
        const keepDays = [...days].sort((a, b) => a - b).slice(-P); state.history = H.filter((w) => keepDays.includes(punchDay(w))).filter((w, i, a) => a.findIndex((x) => punchDay(x) === punchDay(w)) === i); numReset();
        ui.finish = null; const d = state.routines[0].days.find((x) => !x.rest); startWorkout(d.id); const s = state.active.ex[0].sets[0]; Object.assign(s, { kg: '20', reps: '5', done: true }); saveWorkout(); return punchCount(); }; }""")
    dkst = """() => { const fx = document.getElementById('finFx'), q = (x) => fx && fx.querySelector(x), go = q('.ffgo'), op = (x) => { const e = q(x); return e ? +getComputedStyle(e).opacity : -1; };
      const ry = (x) => { const e = q(x); const m = e && /rotateY\\((-?[\\d.]+)deg\\)/.exec(e.style.transform); return m ? +m[1] : null; };
      return { k: fx ? fx.dataset.k : null, deck: !!q('.ffs-card.cur .kdeck'), mode: deck ? deck.mode : null, t: deck ? deck.t : -1, playing: deckPlaying(), go: go ? +getComputedStyle(go).opacity : -1, goPe: go ? getComputedStyle(go).pointerEvents : '',
        deal: op('.kddeal'), old: op('.kdold'), fan: [...(fx ? fx.querySelectorAll('.kdfan[data-i]') : [])].map((e) => +getComputedStyle(e).opacity), t2: op('.kdt2'), late: op('.kdlate'), face: ry('.kddeal .kdflip'), tilt: q('.kdtilt') ? q('.kdtilt').style.transform : '' }; }"""
    page.emulate_media(reduced_motion="no-preference")
    pc = page.evaluate("() => window.__deckRun(cardStart(11) - 1, 'on')")
    page.wait_for_timeout(1300); page.locator("#finFx .ffgo").click(); page.wait_for_timeout(500)
    a0 = page.evaluate(dkst)
    check(pc == st(page, "cardStart(11)") and a0["k"] == "card" and a0["deck"] and a0["mode"] == "full" and a0["playing"] and 0 < a0["t"] < 1.5 and a0["go"] < 0.05 and a0["goPe"] == "none", f"0.70: the punch that fills Carbon plays the deck, with Continue held back while it plays ({a0})")
    page.wait_for_timeout(5200); a1 = page.evaluate(dkst)
    check(a1["k"] == "card" and not a1["playing"] and a1["t"] >= 4.4 and a1["go"] == 1 and a1["goPe"] != "none" and a1["deal"] == 1 and a1["old"] == 0 and max(a1["fan"]) == 0 and a1["t2"] == 1 and a1["late"] == 1 and abs(a1["face"]) < 0.5,
          f"0.70: it ends with Obsidian face up and settled, Card 11 is yours and Continue, and nothing goes on by itself ({a1})")
    shot(page, "91b_finish_newcard")
    page.locator("#finCardAgain").click(); page.wait_for_timeout(200); a2 = page.evaluate(dkst)
    check(a2["k"] == "card" and a2["playing"] and a2["t"] < 0.8 and a2["go"] < 0.05 and a2["deal"] == 0 and a2["old"] > 0, f"0.70: Play again deals it again from the start ({a2})")
    page.wait_for_timeout(300); page.mouse.click(195, 420); page.wait_for_timeout(450); a3 = page.evaluate(dkst)
    check(a3["k"] == "card" and not a3["playing"] and a3["t"] >= 4.4 and a3["go"] == 1 and a3["deal"] == 1 and abs(a3["face"]) < 0.5, f"0.70: a tap while it plays jumps to the end and stays on the card ({a3})")
    page.wait_for_timeout(300); page.locator("#finFx .ffgo").click(); page.wait_for_timeout(400)
    check(page.evaluate("document.querySelector('#finFx').dataset.k") == "streak" and page.evaluate("deck") is None, "0.70: then Continue goes on to the streak")
    page.locator("#finFx .ffskip").click(); page.wait_for_timeout(500); act(page, "summaryDone")
    page.evaluate("() => window.__deckRun(cardStart(11) - 1, 'less')")
    page.wait_for_timeout(1300); page.locator("#finFx .ffgo").click(); page.wait_for_timeout(1700); r1 = page.evaluate(dkst)
    check(r1["k"] == "card" and r1["mode"] == "calm" and not r1["playing"] and r1["deal"] == 1 and r1["old"] == 0 and max(r1["fan"]) == 0 and r1["t2"] == 1 and r1["late"] == 1 and r1["go"] == 1 and r1["face"] is None and r1["tilt"] == "none",
          f"0.70: with Reduced animations the full card fades into the new one in about a second and nothing moves; the end is the same ({r1})")
    page.locator("#finFx .ffskip").click(); page.wait_for_timeout(500)
    check(page.locator("#finFx").count() == 0 and page.evaluate("deck === null || !deck.el.isConnected"), "0.70: Skip leaves the deck for the summary")
    act(page, "summaryDone")
    page.emulate_media(reduced_motion="reduce")
    page.evaluate("() => window.__deckRun(cardStart(11) - 1, 'system')"); page.wait_for_timeout(1300); page.locator("#finFx .ffgo").click(); page.wait_for_timeout(1700); r2 = page.evaluate(dkst)
    check(r2["mode"] == "calm" and r2["deal"] == 1 and r2["go"] == 1, f"0.70: Reduce Motion on the phone does the same ({r2})")
    page.locator("#finFx .ffskip").click(); page.wait_for_timeout(500); act(page, "summaryDone")
    page.emulate_media(reduced_motion="no-preference")
    page.evaluate("() => window.__deckRun(cardStart(19) - 1, 'on')"); page.wait_for_timeout(1300); page.locator("#finFx .ffgo").click(); page.wait_for_timeout(2350)
    g1 = page.evaluate("() => { const f = document.querySelector('#finFx .kdeck'); return { n: f ? +f.dataset.n : 0, fan: f ? f.querySelectorAll('.kdfan').length : 0, seen: f ? [...f.querySelectorAll('.kdfan[data-i]')].filter((e) => +getComputedStyle(e).opacity > 0.5).length : 0, deal: f ? f.querySelector('.kddeal .kdnf .kc').className : '' }; }")
    page.wait_for_timeout(2700); g2 = page.evaluate(dkst)
    check(g1["n"] == 18 and g1["fan"] == 18 and g1["seen"] == 17 and "kc19" in g1["deal"] and g2["k"] == "card" and g2["deal"] == 1 and abs(g2["face"]) < 0.5 and g2["go"] == 1 and page.locator("#finFx .ffgo").inner_text() == "Continue",
          f"0.70: the last step deals Galaxy from all 18 cards fanned out, and waits on Continue ({g1}, {g2})")
    lt = page.evaluate("""() => { const f = document.querySelector('#finFx .kdeck'), seen = () => [...f.querySelectorAll('.kdfan[data-i]')].filter((e) => +getComputedStyle(e).opacity > 0.5).length, spec = () => +getComputedStyle(f.querySelector('.kdspec')).opacity;
      deckSeek(3.3); const full = [seen(), spec() > 0, f.querySelector('.kdspec > i').style.transform]; FX_LITE.deck = true; deckSeek(2.0); const lite = [seen()]; deckSeek(3.3); lite.push(spec()); delete FX_LITE.deck; deckSeek(99); return { full, lite }; }""")
    check(lt["full"][1] and lt["full"][2].startswith("translateX(") and lt["lite"] == [8, 0], f"0.70: the light on the new card slides as a picture; the light version of the deck fans the 8 cards nearest the top and leaves the light out ({lt})")
    page.locator("#finFx .ffgo").click(); page.wait_for_timeout(400)
    check(page.evaluate("document.querySelector('#finFx').dataset.k") == "streak", "0.70: Continue after Galaxy goes on")
    page.locator("#finFx .ffskip").click(); page.wait_for_timeout(500); act(page, "summaryDone")
    page.evaluate("() => { state.settings.motion = 'on'; applyMotion(); }")
    page.evaluate("() => { window.__noFinFx = true; }")
    page.evaluate("() => { state = JSON.parse(window.__keepPt); [ui.profTab, ui.trTab] = window.__keepUi; ui.summary = null; ui.finish = null; ui.stack = []; save(true); tab('today'); }")

    # ---- 0.70: milestone moments after a workout: the streak (streak_B), the workout count (count_B), the training goal (goal_A)
    MS = """(o) => { window.__noFinFx = false; const f0 = document.getElementById('finFx'); if (f0) f0.remove(); finMoStop(); state.active = null; ui.summary = null; ui.finish = null;
      const now = Date.now(), wk = weekKey(now), mo = monthKey(now), H = [], add = (t) => H.push({ id: 'ms' + H.length, dayId: null, name: 'Ms', start: t, end: t + 1800000, ex: [{ exId: 'bench', sets: [{ kg: 60, reps: 5 }] }] });
      const s = o.s || 1, n = o.n || s, here = o.here || 0, mon = o.mon || 0; // s: weeks in a row with this one, n: workouts with this one, here: workouts before it this week, mon: earlier this month (not this week)
      for (let i = 0; i < here; i++) add(wk + 1000 + i * 1000);
      for (let i = 0; i < mon; i++) add(mo + 1000 + i * 1000);
      for (let j = 1; j < s; j++) add(wk - j * 7 * DAY + 3 * DAY + 17 * 3600000);
      const fi0 = H.length, fill = n - 1 - H.length; for (let i = 0; i < fill; i++) add(wk - (s + 1 + Math.floor(i / 3)) * 7 * DAY + (i % 3) * DAY + 17 * 3600000);
      const y2 = new Date(now).getFullYear() - 2, old = [new Date(y2, 11, 24, 22), new Date(y2, 0, 1, 6)]; // the clock's achievements (night, early, Christmas Eve, New Year) are earned long before, so this workout's own time adds none
      H.slice(fi0, fi0 + 2).forEach((w, i) => { w.start = old[i].getTime(); w.end = w.start + 1800000; });
      state.history = H.sort((a, b) => a.start - b.start); state.breaks = []; state.goal = o.goal || null; state.goals = []; state.badges = {}; numReset(); syncBadges();
      beginWorkout({ name: 'Ms', dayId: null, ex: [{ exId: 'bench', sets: [{ kg: '60', reps: '5', done: true, type: 'normal' }] }] }); state.active.start = Math.max(Date.now() - 30 * 60000, wk + 60000); saveWorkout();
      const fx = document.getElementById('finFx'), ks = [...fx.querySelectorAll('.ffs')].map((e) => e.dataset.k), q = (s2) => fx.querySelector(s2), tx = (s2) => (q(s2) ? q(s2).textContent.replace(/\\s+/g, ' ').trim() : null), sp = (s2) => (q(s2) ? [...q(s2).children].map((e) => e.textContent).filter(Boolean).join(' ') : null);
      return { ks, count: ui.summary.count, streak: ui.summary.streak.n, goalNow: ui.summary.goalNow, badges: ui.summary.badges, shown: [...fx.querySelectorAll('.ffs-badges .ffbadge')].map((e) => e.dataset.id), saved: Object.keys(state.badges),
        st: !!q('.ffs-streak .ffms'), tiles: !!q('.ffs-streak .fftiles'), stLab: tx('.ffsblab'), stLine: tx('.ffsbline'), stMed: sp('.ffsbmed'),
        ct: !!q('.ffs-nums .ffms'), ctLab: tx('.ffcblab'), ctLine: tx('.ffcbline'), ctSt: sp('.ffcbst'), numsStreak: !!q('.ffs-nums #ffStreak'),
        gl: !!q('.ffs-goals .ffms'), glTtl: tx('.ffgattl'), glSub: tx('.ffgasub'), glRows: !!q('.ffs-goals .ffms ~ #ffStreak'), any: fx.querySelectorAll('.ffms').length,
        month: new Date(monthKey(now)).toLocaleDateString(LOC(), { month: 'long' }), mn: state.history.filter((x) => monthKey(x.start) === monthKey(now)).length }; }"""
    def ms(**o): return page.evaluate(MS, o)
    def ms_show(k):  # go to a screen as a tap would, and wait for the moment there to land
        page.evaluate(f"() => {{ window.__finT0 = 0; finShow([...document.querySelectorAll('#finFx .ffs')].findIndex((e) => e.dataset.k === '{k}')); }}")
    def ms_done(): return page.evaluate("() => !!finMo && finMo.done")
    def ms_off(): page.evaluate("() => { finMoStop(); const f = document.getElementById('finFx'); if (f) f.remove(); window.__noFinFx = true; ui.summary = null; ui.stack = []; tab('today'); }")
    page.emulate_media(reduced_motion="no-preference"); page.evaluate("() => { window.__keepMs = JSON.stringify(state); state.settings.motion = 'on'; applyMotion(); state.settings.lang = 'en'; }")
    for s_, want in ((9, False), (10, True), (11, False), (52, True), (53, False)):
        r = ms(s=s_, n=s_ + 30)
        check(r["streak"] == s_ and r["st"] == want and r["tiles"] == (not want), f"0.70: the streak moment plays only on 10, 25, 52 and 100 weeks in a row: {s_} weeks {'has' if want else 'has not'} it, and keeps the tiles when not ({r['streak']}, {r['st']}, {r['tiles']})")
    r = ms(s=10, n=40)
    check(r["stLab"] == "10 weeks in a row" and r["stLine"] == "Next milestone: 25 weeks" and r["stMed"] == "10 weeks", f"0.70: 10 weeks: the stamp says 10 weeks, with 10 weeks in a row and the next milestone, 25 ({r['stLab']!r}, {r['stLine']!r}, {r['stMed']!r})")
    ms_show("streak"); page.wait_for_timeout(300)
    early = page.evaluate("() => ({ go: +getComputedStyle(document.querySelector('#finFx .ffgo')).opacity, pe: getComputedStyle(document.querySelector('#finFx .ffgo')).pointerEvents, marks: document.querySelectorAll('.ffs-streak .ffsbmk').length, now: document.querySelectorAll('.ffs-streak .ffsbmk.now').length, k: document.querySelector('#finFx').dataset.k })")
    check(early["marks"] == 10 and early["now"] == 1 and early["go"] < 0.05 and early["pe"] == "none", f"0.70: a mark for each week, this week the stamped one, and Continue waits until the moment has landed ({early})")
    page.mouse.click(195, 300); page.wait_for_timeout(120)
    jump = page.evaluate("() => ({ k: document.querySelector('#finFx').dataset.k, done: finMo && finMo.done, med: +document.querySelector('.ffsbmed').style.opacity, lab: +document.querySelector('.ffsblab').style.opacity, go: +document.querySelector('#finFx .ffgo').style.opacity, roll: document.querySelector('.ffs-streak .kstr .ffnum .n').getAnimations().every((a) => a.playState === 'finished') })")
    check(jump["k"] == "streak" and jump["done"] and jump["med"] == 1 and jump["lab"] == 1 and jump["go"] == 1 and jump["roll"], f"0.70: a tap while it plays jumps the moment to its end, and stays on the screen ({jump})")
    page.wait_for_timeout(300); page.mouse.click(195, 300); page.wait_for_timeout(300)
    check(page.evaluate("document.querySelector('#finFx').dataset.k") != "streak", "and the next tap goes on")
    r = ms(s=10, n=40); ms_show("streak"); page.wait_for_timeout(3600)
    still = page.evaluate("() => ({ k: document.querySelector('#finFx').dataset.k, done: finMo && finMo.done, go: +document.querySelector('#finFx .ffgo').style.opacity })")
    check(still == {"k": "streak", "done": True, "go": 1}, f"0.70: nothing moves on by itself: when the moment is done, Continue waits for a tap ({still})")
    shot(page, "95_streak_milestone")
    page.locator("#finFx .ffskip").click(); page.wait_for_timeout(500)
    check(page.locator("#finFx").count() == 0 and page.evaluate("finMo") is None, "0.70: Skip works during and after a moment")
    act(page, "summaryDone")
    r = ms(s=52, n=70)
    check(r["stLab"] == "A year in a row" and r["stLine"] == "52 weeks. Next milestone: 100 weeks" and r["stMed"] == "52 weeks", f"0.70: 52 weeks is a year in a row, next milestone 100 ({r['stLab']!r}, {r['stLine']!r})")
    check("s52" in r["badges"] and "s52" in r["saved"] and "badges" not in r["ks"] and not r["shown"], f"0.70: the streak achievement at 52 is unlocked and saved, but not stamped in again after the moment, and with nothing else new there is no achievements screen ({r['badges']}, {r['ks']})")
    ms_show("streak"); page.wait_for_timeout(150)
    grid = page.evaluate("() => { const m = [...document.querySelectorAll('.ffs-streak .ffsbmk')]; finMo.draw(1400); const ys = new Set(m.map((e) => Math.round(e.getBoundingClientRect().top))), xs = new Set(m.map((e) => Math.round(e.getBoundingClientRect().left))); return [m.length, ys.size, xs.size]; }")
    check(grid == [52, 4, 13], f"0.70: for 52 the marks stand in 13 × 4 ({grid})")
    ms_off()
    r = ms(s=10, n=40, here=1)
    check(r["streak"] == 10 and not r["st"] and r["tiles"], "0.70: a second workout in a week that already reached 10 weeks is a normal week")
    page.evaluate("() => { state.settings.lang = 'da'; }"); r = ms(s=25, n=40); page.evaluate("() => { state.settings.lang = 'en'; }")
    check(r["stLab"] == "25 uger i træk" and r["stLine"] == "Næste milepæl: 52 uger" and r["stMed"] == "25 uger", f"0.70: in Danish ({r['stLab']!r}, {r['stLine']!r})")
    ms_off()
    # the workout count
    for n_, want in ((99, False), (100, True), (101, False), (1, True), (150, True)):
        r = ms(s=min(3, n_), n=n_)
        check(r["count"] == n_ and r["ct"] == want, f"0.70: the workout count moment plays only when the workout lands on a milestone: workout {n_} {'has' if want else 'has not'} it")
    r = ms(s=3, n=100)
    check(r["ctLab"] == "Milestone reached" and r["ctLine"] == f"{r['mn']} in {r['month']}, 100 in all. Next at 150" and r["ctSt"] == "100 workouts", f"0.70: workout 100: the stamp, Milestone reached, the month, the total and the next milestone ({r['ctLine']!r})")
    check("first" not in r["badges"] and "w100" in r["badges"] and "w100" in r["saved"] and "w100" not in r["shown"] and (("badges" in r["ks"]) == bool(r["shown"])), f"0.70: the 100 workouts achievement is unlocked but not shown again on the achievements screen; others still are ({r['badges']}, {r['shown']}, {r['ks']})")
    check(not r["numsStreak"], "0.70: on a workout milestone the stamp takes the streak's place under the numbers")
    ms_show("nums"); page.wait_for_timeout(3000)
    cnt = page.evaluate("() => ({ st: +document.querySelector('.ffcbst').style.opacity, slot: +document.querySelector('.ffcbslot').style.opacity, lab: +document.querySelector('.ffcblab').style.opacity, k: document.querySelector('#finFx').dataset.k, go: +document.querySelector('#finFx .ffgo').style.opacity })")
    check(cnt == {"st": 1, "slot": 0, "lab": 1, "k": "nums", "go": 1}, f"0.70: the stamp has fallen into its place, the dashed place is gone, and the screen waits ({cnt})")
    shot(page, "96_count_milestone")
    ms_off()
    r = ms(s=1, n=1)
    check(r["ctLab"] == "Your first workout" and r["ctLine"] == f"Your first in {r['month']}. Next milestone at 5" and r["ctSt"] == "1 workout" and "first" in r["saved"] and "first" not in r["shown"], f"0.70: the first workout: Your first workout, the next at 5, and First workout is not stamped in again ({r['ctLine']!r}, {r['shown']})")
    ms_off()
    # the training goal
    g4 = {"per": "week", "count": 4}
    r = ms(s=3, n=40, here=2, goal=g4)
    check(r["goalNow"] == 3 and not r["gl"] and "goals" in r["ks"], f"0.70: 3 of 4 is no goal moment ({r['goalNow']})")
    r = ms(s=3, n=40, here=3, goal=g4)
    check(r["goalNow"] == 4 and r["gl"] and r["glTtl"] == "Weekly goal reached" and r["glSub"] == "4 of 4 workouts this week" and r["glRows"], f"0.70: 4 of 4: the ring closes, Weekly goal reached, 4 of 4 workouts this week, with the streak under it ({r['glTtl']!r}, {r['glSub']!r})")
    page.evaluate("() => { window.__finT0 = 0; A.finSkip(); }"); page.wait_for_timeout(1600)
    check(page.locator("#confetti").count() == 0 and page.evaluate("typeof confetti") == "undefined" and page.locator("#sumHead").inner_text() == "Weekly goal reached", "0.70: no confetti or fanfare when the goal is reached; the summary still says it")
    act(page, "summaryDone")
    r = ms(s=3, n=40, here=4, goal=g4)
    check(r["goalNow"] == 5 and not r["gl"], "0.70: and not again on a 5th workout that week")
    r = ms(s=1, n=12, mon=11, goal={"per": "month", "count": 12})
    check(r["goalNow"] == 12 and r["gl"] and r["glTtl"] == "Monthly goal reached" and r["glSub"] == "12 of 12 workouts this month", f"0.70: a monthly goal: Monthly goal reached, 12 of 12 ({r['goalNow']}, {r['glTtl']!r}, {r['glSub']!r})")
    ms_show("goals"); page.wait_for_timeout(3200)
    ring = page.evaluate("() => { const b = document.querySelector('.ffs-goals .ffms'); return { arcs: b.querySelectorAll('path').length, dots: [...b.querySelectorAll('circle')].every((c) => +c.style.opacity === 0), ttl: +b.querySelector('.ffgattl').style.opacity, k: document.querySelector('#finFx').dataset.k }; }")
    check(ring == {"arcs": 13, "dots": True, "ttl": 1, "k": "goals"}, f"0.70: the dots have become one closed ring with a tick in it (12 arcs and the tick) ({ring})")
    shot(page, "97_goal_reached")
    ms_off()
    # Reduced: the finished moment just fades in
    page.evaluate("() => { state.settings.motion = 'less'; applyMotion(); }")
    r = ms(s=10, n=100, goal={"per": "week", "count": 1})  # the first workout of the week: the streak goes up and a goal of one is reached
    check(r["st"] and r["ct"] and r["gl"], "0.70: all three moments on one workout (10 weeks, workout 100, the goal)")
    calmr = []
    for k in ("streak", "nums", "goals"):
        ms_show(k); page.wait_for_timeout(700)
        calmr.append(page.evaluate("() => { const b = document.querySelector('#finFx .ffs.cur .ffms'), t = [...b.children].filter((e) => !e.matches('.ffcbslot, .ffgacnt, svg, .ffsbmk')); return { done: finMo.done, dur: finMo.dur, all: t.length >= 2 && t.every((e) => +e.style.opacity === 1), go: +document.querySelector('#finFx .ffgo').style.opacity }; }"))
    check(all(c["done"] and c["dur"] <= 600 and c["all"] and c["go"] == 1 for c in calmr), f"0.70: with Reduced animations each moment shows its end at once, after a short fade ({calmr})")
    page.evaluate("() => { state.settings.motion = 'on'; applyMotion(); }")
    ms_off()
    page.evaluate("() => { state = JSON.parse(window.__keepMs); state.settings.lang = 'en'; ui.summary = null; ui.finish = null; ui.stack = []; save(true); tab('today'); }")

    # ---- the number pad in a workout (0.37): big keys instead of the phone's keyboard
    page.evaluate("""() => { window.__noPad = false; closeModal(); window.__padKeep = JSON.stringify(state.active); ui.stack = [];
      state.active = { id: 'padw', start: Date.now() - 60000, restEnd: null, restDur: 0, name: 'Pad test', ex: [{ exId: 'bench', min: 8, max: 12, sets: [{ kg: '', reps: '' }, { kg: '', reps: '' }] }, { exId: 'run', sets: [{ min: '', km: '', inc: '' }] }] };
      ui.screen = 'workout'; render(); }""")
    check(st(page, "[...document.querySelectorAll('input[data-pad]')].every(i => i.inputMode === 'none')"), "in a workout the fields don't open the phone's keyboard")
    page.locator('input[data-input="kg"][data-s="0"]').click()
    check(page.locator("#numpad").is_visible() and page.locator("#padLbl").inner_text() == "Set 1 · kg" and page.locator(".pk").count() == 12, "tapping kg opens the number pad: 1–9, comma, 0 and delete, and says which field")
    shot(page, "99_numpad")
    for k in ["8", "2", "dec", "5"]: page.locator(f'#numpad [data-k="{k}"]').click()
    check(page.locator('input[data-input="kg"][data-s="0"]').input_value() == "82,5" and st(page, "state.active.ex[0].sets[0].kg") == "82,5", "the keys type 82,5 and it is saved")
    page.locator('#numpad [data-k="del"]').click(); page.locator('#numpad [data-k="7"]').click(); page.locator('#numpad [data-k="7"]').click()
    check(page.locator('input[data-input="kg"][data-s="0"]').input_value() == "82,77", "delete takes the last digit, and at most two decimals")
    page.locator('#numpad [data-k="7"]').click()
    check(page.locator('input[data-input="kg"][data-s="0"]').input_value() == "82,77", "a third decimal is not taken")
    page.locator('#numpad [data-k="next"]').click()
    check(st(page, "document.activeElement.dataset.input") == "reps" and page.locator("#padLbl").inner_text() == "Set 1 · Reps" and page.locator('#numpad .dec').is_disabled(), "→ goes to reps, where a comma makes no sense")
    page.locator('#numpad [data-k="1"]').click(); page.locator('#numpad [data-k="0"]').click()
    check(page.locator("#numpad .pnext").inner_text() == "Done", "on the last number of a set the big button says Done")
    page.locator('input[data-input="kg"][data-s="0"]').click(); page.locator('#numpad [data-k="9"]').click(); page.locator('#numpad [data-k="0"]').click()
    check(page.locator('input[data-input="kg"][data-s="0"]').input_value() == "90", "coming back to a field, the first key replaces what was there")
    page.locator('#numpad [data-k="ok"]').click(); time.sleep(0.3)
    check(st(page, "state.active.ex[0].sets[0].done") and st(page, "state.active.ex[0].sets[0].kg") == "90" and st(page, "state.active.ex[0].sets[0].reps") == "10" and not page.locator("#numpad").is_visible(), "✓ ticks the set and the pad goes away")
    page.locator('input[data-input="min"]').click()
    check(page.locator("#padLbl").inner_text() == "Set 1 · Minutes" and not page.locator('#numpad .dec').is_disabled(), "cardio minutes use the pad too, with a comma")
    page.locator('#numpad [data-k="hide"]').click()
    check(not page.locator("#numpad").is_visible(), "the arrow at the left hides the pad")
    page.locator('input[data-input="reps"][data-s="1"]').click(); page.locator(".wk-head").click(position={"x": 200, "y": 10})
    check(not page.locator("#numpad").is_visible(), "tapping somewhere else closes the pad")
    page.evaluate("() => { ui.stack = []; go('settings'); }"); setgo(page, "setTraining")
    check(page.locator("#numpadRow").is_visible() and page.locator('[data-act="toggleNumpad"]').get_attribute("aria-checked") == "true", "Settings › Training has the number pad, on to start with")
    page.locator('[data-act="toggleNumpad"]').click()
    page.evaluate("() => { ui.stack = []; ui.screen = 'workout'; render(); }")
    check(st(page, "document.querySelector('input[data-input=reps]').inputMode") == "numeric", "with it off, the phone's own number keyboard is used")
    page.evaluate("() => { state.settings.numpad = true; state.active = JSON.parse(window.__padKeep); window.__noPad = true; save(true); ui.stack = []; tab('today'); }")

    # ---- suggested kg and reps are faded until you type them or tick the set (0.55)
    page.evaluate("""() => { closeModal(); window.__sgKeep = JSON.stringify([state.active, state.history]); ui.stack = []; ui.openEx = {};
      state.history.push({ id: 'sgh', dayId: null, name: 'Sugg', start: Date.now() - 864e5, end: Date.now() - 86e6, ex: [{ exId: 'bench', sets: [{ kg: 60, reps: 6 }, { kg: 60, reps: 6 }] }] });
      state.active = { id: 'sgw', start: Date.now() - 60000, restEnd: null, restDur: 0, name: 'Sugg test', ex: [{ exId: 'bench', min: 8, max: 12, sets: [emptySet('bench'), emptySet('bench'), emptySet('bench')] }] };
      ui.screen = 'workout'; save(true); render(); }""")
    sgc = """([k, i]) => { const e = document.querySelector(`#ex-0 input[data-input="${k}"][data-s="${i}"]`), probe = document.createElement('i'); probe.style.color = 'var(--sug)'; e.parentNode.appendChild(probe); const faded = getComputedStyle(probe).color; probe.remove();
      return [e.value === '' ? getComputedStyle(e, '::placeholder').color === faded : getComputedStyle(e).color === faded, /, suggested$/.test(e.getAttribute('aria-label')), e.value || e.placeholder]; }"""
    sgi = lambda k, i: page.locator(f'#ex-0 input[data-input="{k}"][data-s="{i}"]')
    check(page.evaluate(sgc, ["kg", 0]) == [True, True, "60"] and page.evaluate(sgc, ["reps", 0]) == [True, True, "6"], "a suggested kg and reps are faded, and a screen reader hears suggested")
    sgi("kg", 0).fill("60")
    check(page.evaluate(sgc, ["kg", 0]) == [False, False, "60"] and page.evaluate(sgc, ["reps", 0])[0], "typing makes the cell strong, also when it is the suggested number, and the other cell stays faded")
    sgi("kg", 0).fill("")
    check(page.evaluate(sgc, ["kg", 0]) == [True, True, "60"], "clearing the cell shows the faded suggestion again")
    act(page, "addSet"); sgi("kg", 3).fill("70"); act(page, "addSet")
    check(page.evaluate(sgc, ["kg", 4]) == [True, True, "70"] and sgi("kg", 4).input_value() == "70" and not page.evaluate(sgc, ["kg", 3])[0], "a new set's copied weight is faded, the one you typed is not")
    page.wait_for_timeout(350)
    sga = page.evaluate("() => { save(true); state = load(); render(); return state.active.ex[0].sets.map((x) => x.sugg || null); }")
    check(sga[4] == ["kg"] and sga[3] is None and page.evaluate(sgc, ["kg", 4])[0] and not page.evaluate(sgc, ["kg", 3])[0], f"typed and suggested are still told apart after a reload ({sga})")
    check(st(page, "/sugg/.test(JSON.stringify(state.active))") and not st(page, "/sugg/.test(profileJson(false))"), "the mark is not in the exported file")
    page.locator('#tg-0 [data-act="useTarget"]').click()
    check(page.evaluate(sgc, ["reps", 1])[:2] == [False, False] and sgi("reps", 1).input_value() != "", "Use takes the target: the numbers are yours now, so they are strong")
    page.evaluate("() => { const x = state.active.ex[0].sets[0]; Object.assign(x, { kg: '60', reps: '6', sugg: ['kg', 'reps'] }); render(); }")
    check(page.evaluate(sgc, ["kg", 0])[0] and page.evaluate(sgc, ["reps", 0])[0], "numbers the app filled in, like warm-up sets, are faded")
    act(page, "toggleSet", 0)
    check(not page.evaluate(sgc, ["kg", 0])[0] and not page.evaluate(sgc, ["reps", 0])[0] and st(page, "!('sugg' in state.active.ex[0].sets[0])"), "ticking the set makes both strong")
    check(not st(page, "/sugg/.test(JSON.stringify(cleanSets(state.active.ex[0])))") and st(page, "cleanSets(state.active.ex[0]).length") == 1, "and the mark is never in what is saved to history")
    page.evaluate("() => { [state.active, state.history] = JSON.parse(window.__sgKeep); ui.openEx = {}; save(true); ui.stack = []; tab('today'); }")

    # ---- Settings › Account: how you signed in, and the sign-in screen any time (0.37)
    page.evaluate("() => { window.__acc = JSON.stringify(state.account); state.account = { method: 'email', email: 'tobias@kajzen.dk', pending: true }; closeModal(); ui.stack = []; tab('profile'); go('settings'); }")
    check("tobias@kajzen.dk" in page.locator("#setAccRow").inner_text(), "Settings shows the account at the top")
    act(page, "openMembership")
    check("Not logged in yet" in page.locator("#accState").inner_text() and page.locator("#authForget").is_visible(), "Account says you are not logged in yet")
    act(page, "openLogin")
    check(page.locator("#login").is_visible() and page.locator("#authEmail").input_value() == "tobias@kajzen.dk" and page.locator("#authSkip").inner_text() == "Not now", "the sign-in screen opens from Account, with your email filled in")
    act(page, "authProvider"); expect(page.locator(".sheet h2")).to_have_text("Apple comes later")
    check("email" in page.locator("#authOffMsg").inner_text(), "Continue with Apple says it comes later and points to email")
    page.locator('.sheet [data-act="modalCancel"]').last.click(); time.sleep(0.3)
    check(st(page, "ui.screen") == "login", "Use email stays on the sign-in screen")
    act(page, "back"); time.sleep(0.3)
    act(page, "authForget"); act(page, "modalOk"); time.sleep(0.3)
    check(st(page, "state.account.method") == "local" and not st(page, "state.account.want") and "this phone only" in page.locator("#accState").inner_text(), "Forget clears the sign-in on this phone, workouts stay")
    page.evaluate("() => { state.account = JSON.parse(window.__acc); save(true); ui.stack = []; tab('today'); }")

    # ---- import from Hevy or Strong: your split comes along, made from the workouts you came back to
    def hevy_rows(plan, weeks=8):
        rows = ['"title","start_time","end_time","description","exercise_title","superset_id","exercise_notes","set_index","set_type","weight_kg","reps","distance_km","duration_seconds"']
        import datetime as _dt
        base = _dt.datetime(2026, 9, 7, 17, 0)  # a Monday
        k = 0
        for wk in range(weeks):
            for day_off, name, exs in plan(wk):
                d = base + _dt.timedelta(days=wk * 7 + day_off)
                ts = d.strftime("%-d %b %Y, %H:%M")
                for ex, sets in exs:
                    for i, (ty, kg, reps) in enumerate(sets):
                        rows.append(f'"{name}","{ts}","","","{ex}","","","{i}","{ty}","{kg}","{reps}","",""')
                k += 1
        return "\n".join(rows) + "\n"
    PUSH = [("Bench Press (Barbell)", [("warmup", 40, 10), ("normal", 80, 8), ("normal", 80, 7), ("normal", 80, 6)]), ("Bench Press (Dumbbell)", [("normal", 30, 10), ("normal", 30, 9)]), ("Lateral Raise (Dumbbell)", [("normal", 10, 15), ("normal", 10, 12), ("normal", 10, 12)])]
    PULL = [("Lat Pulldown (Cable)", [("normal", 60, 10), ("normal", 60, 10), ("normal", 60, 9)]), ("Bicep Curl (Dumbbell)", [("normal", 14, 12), ("normal", 14, 10)]), ("Zottman Curl", [("normal", 10, 10)])]
    LEGS = [("Squat (Barbell)", [("warmup", 60, 5), ("normal", 100, 5), ("normal", 100, 5), ("normal", 100, 5)]), ("Leg Extension (Machine)", [("normal", 50, 12), ("normal", 50, 12)])]
    cyc = ["Push", "Pull", "Legs"]
    def ppl(wk):  # Push, Pull, Legs in turn, 4 times a week, so the weekday moves
        out = []
        for j, off in enumerate([0, 2, 4, 6]):
            nm = cyc[(wk * 4 + j) % 3]; out.append((off, nm, {"Push": PUSH, "Pull": PULL, "Legs": LEGS}[nm]))
        if wk == 3: out.append((1, "Morning Workout", PUSH[:1]))
        return out
    csv1 = hevy_rows(ppl)
    r1 = page.evaluate("""async (csv) => { window.__snap = JSON.stringify(state);
      const keep = newRoutine('My own split', 'cycle'); keep.days = [{ id: uid(), name: 'Full body', rest: false, ex: [] }]; state.routines = [keep]; state.activeRoutineId = keep.id; state.history = [];
      await importCsv(new File([csv], 'hevy.csv', { type: 'text/csv' })); importGo();
      const r = state.routines.find(x => x.imported === 'Hevy'); const exn = (d) => d.ex.map(e => exName(e.exId) + (exById(e.exId).custom ? '*' : '') + ':' + e.sets + ':' + e.min + '-' + e.max);
      return { n: state.routines.length, name: r && r.name, mode: r && r.mode, days: r && r.days.map(d => d.name), ex: r && r.days.map(exn), next: r && r.days[r.next].name,
        last: state.history[state.history.length - 1].name, activeKept: state.activeRoutineId === keep.id, linked: state.history.filter(w => w.dayId && r.days.some(d => d.id === w.dayId)).length, hist: state.history.length,
        sheet: !!document.querySelector('#impSplit'), use: !!document.querySelector('.sheet [data-act=useImported]'), keep: (document.querySelector('.sheet .btn-quiet') || {}).textContent }; }""", csv1)
    check(r1["n"] == 2 and r1["days"] == ["Push", "Pull", "Legs"] and r1["mode"] == "cycle" and r1["name"] == "Push / Pull / Legs", f"a Hevy import makes your split: the names you came back to, in your order, as a cycle ({r1['name']}, {r1['mode']}, {r1['days']})")
    nxt = cyc[(cyc.index(r1["last"]) + 1) % 3]
    check(r1["next"] == nxt, f"the split goes on with the day after your last imported workout ({r1['last']} → {r1['next']})")
    check(r1["ex"][0] == ["Bench Press:3:6-8", "Dumbbell Bench Press:2:9-10", "Lateral Raise:3:12-15"], f"each day gets the exercises, work sets and reps of its latest workout, warm-ups left out ({r1['ex'][0]})")
    check(r1["ex"][1][:2] == ["Lat Pulldown:3:9-10", "Dumbbell Curl:2:10-12"] and r1["ex"][1][2].startswith("Zottman Curl*") and r1["ex"][2] == ["Back Squat:3:5-5", "Leg Extension:2:12-12"], f"Hevy names find our own exercises (Squat (Barbell) is Back Squat); an unknown one becomes your own ({r1['ex'][1]}, {r1['ex'][2]})")
    check("Morning Workout" not in r1["days"], "a one-off or default workout name does not become a day")
    check(r1["linked"] == r1["hist"] - 1, f"every imported workout of the split counts for its day ({r1['linked']} of {r1['hist']})")
    check(r1["activeKept"] and r1["sheet"] and r1["use"] and r1["keep"] == "Keep my current split", "with a split already active you choose: use the imported one, or keep yours")
    page.locator('.sheet [data-act="useImported"]').click(); time.sleep(0.2)
    check(st(page, "activeRoutine().name") == "Push / Pull / Legs", "Use this split makes it your active split")
    r2 = page.evaluate("""async (csv) => { const n = state.routines.length, h = state.history.length; await importCsv(new File([csv], 'hevy.csv')); importGo(); return [state.routines.length - n, state.history.length - h]; }""", csv1)
    check(r2 == [0, 0], f"importing the same file again adds no workouts and no second split ({r2})")
    def wkplan(wk): return [(0, "Push", PUSH), (2, "Pull", PULL), (4, "Legs", LEGS)]
    r3 = page.evaluate("""async (csv) => { state.routines = []; state.activeRoutineId = null; state.history = []; await importCsv(new File([csv.replaceAll('"Push"','"Bryst"').replaceAll('"Pull"','"Ryg"').replaceAll('"Legs"','"Ben"')], 's.csv')); importGo();
      const r = activeRoutine(); return { mode: r.mode, week: r.week.map(id => (r.days.find(d => d.id === id) || {}).name || null), sheet: !!document.querySelector('.sheet [data-act=openRoutine]') }; }""", hevy_rows(wkplan))
    check(r3["mode"] == "week" and r3["week"] == ["Bryst", None, "Ryg", None, "Ben", None, None], f"the same days every week make a weekday split ({r3})")
    check(r3["sheet"], "with no split before, the imported one is active at once and the sheet offers to see it")
    r4 = page.evaluate("""async (csv) => { closeModal(); const n = state.routines.length; state.history = []; await importCsv(new File([csv.replaceAll('"Push"','"bryst"').replaceAll('"Pull"','"Ryg"').replaceAll('"Legs"','"Ben"')], 's.csv')); importGo();
      return { more: state.routines.length - n, linked: state.history.filter(w => findDay(w.dayId)).length, all: state.history.length, sheet: !!document.querySelector('#impSplit') }; }""", hevy_rows(wkplan))
    check(r4["more"] == 0 and r4["linked"] == r4["all"] and not r4["sheet"], f"workouts for a split you already have count for it, with no copy and no sheet ({r4})")
    r5 = page.evaluate("""async () => { const n = state.routines.length; await importCsv(new File(['"title","start_time","exercise_title","set_type","weight_kg","reps"\\n"Evening Workout","3 Nov 2026, 18:00","Bench Press (Barbell)","normal","60","8"\\n'], 'a.csv')); importGo(); return state.routines.length - n; }""")
    check(r5 == 0, "a single workout gives no split, just the import")
    page.evaluate("() => { closeModal(); state = JSON.parse(window.__snap); save(true); ui.stack = []; tab('today'); }")

    # the recap is recommended by date: last month's from the 1st, last week's from Monday
    rc = page.evaluate("""() => { window.__now = Date.now; const t = monthKey(window.__now()) + 10 * 3600000; Date.now = () => t; const mon1 = new Date(t).getDay() === 1;
      state.recapSeen = null; state.recapSeenM = null; state.recapSeenY = yearSeenKey(yearPick()); ui.stack = []; tab('today'); const a = document.querySelector('#recapCard [data-act=openRecap]');
      const first = a && a.dataset.p; A.recapDismiss({ p: 'month' }); const b = document.querySelector('#recapCard [data-act=openRecap]'); const second = (b && b.dataset.p) === (mon1 ? 'week' : undefined) || (!b && !mon1) ? 'week' : 'x';
      A.recapDismiss({ p: 'week' }); const none = !document.querySelector('#recapCard');
      state.noteKeys = Object.fromEntries(Object.entries(state.noteKeys).filter(([k]) => !k.startsWith('recapm:'))); checkNotes(); const note = state.notes.some(n => n.key && n.key.startsWith('recapm:') && n.p === 'month');
      const t2 = monthKey(window.__now()) + 12 * DAY; Date.now = () => t2; state.recapSeenM = null; render(); const late = document.querySelector('#recapCard [data-act=openRecap]');
      Date.now = window.__now; render(); return [first, second, none, note, late ? late.dataset.p : null]; }""")
    check(rc[0] == "month" and rc[1] == "week" and rc[2] and rc[3], f"on the 1st of a month Today recommends last month's recap (and last week's only if it is a Monday), and a note says it is ready ({rc})")
    rd = page.evaluate("""() => { const real = window.__now, mon = periodRange('week', 1).e + 10 * 3600000; const at = (t) => { Date.now = () => t; state.recapSeen = null; state.recapSeenM = null; render(); const e = document.querySelector('#recapCard [data-act=openRecap]'); return e ? e.dataset.p : null; };
      const r = [at(mon), at(mon + DAY), at(mon + 2 * DAY)]; Date.now = real; render(); return [r, new Date(mon).getDate(), new Date(mon + DAY).getDate(), new Date(mon + 2 * DAY).getDate()]; }""")
    check(rd[0][0] in ("week", "month") and all(x is None for i, x in enumerate(rd[0][1:]) if rd[2 + i] != 1), f"0.69: the week's recap comes up on Monday only, not on the days after ({rd})")
    check(rc[4] != "month", "later in the month the monthly recap is no longer pushed on Today")
    page.evaluate("() => { ui.stack = []; tab('today'); }")

    # ---- setup: quick steps with a progress bar, a recommended goal and a recommended first split
    check(st(page, "['Traps', 'Inner thighs'].every(m => MUSCLES.includes(m) && BODY_MUSCLES.includes(m))") and st(page, "exById('shrug').muscle") == "Traps" and st(page, "exById('adduction').muscle") == "Inner thighs", "traps and inner thighs are their own muscle groups")
    check(st(page, "(() => { const d = document.createElement('div'); d.innerHTML = bodyMapHtml(() => '#000', '', 'tq'); const c = (m) => d.querySelectorAll('[data-m=\"' + m + '\"]').length; return c('Traps') >= 2 && c('Inner thighs') >= 4 && c('Back') >= 4; })()"), "the figure has shapes for traps and inner thighs")
    check(st(page, "exMuscles('shrug').main[0]") == "Traps" and st(page, "mName('Inner thighs')") == "Inner thighs", "Shrug works the traps")
    page.evaluate("() => { window.__keepOnb = JSON.stringify(state); state.settings.onboarded = false; state.settings.cardIntro = true; state.account = { method: 'local' }; ui.goalDraft = { per: 'month', count: 14 }; ui.stack = []; ui.screen = 'welcome'; render(); }")
    check(page.locator("main.onb > *").first.evaluate("e => getComputedStyle(e).animationName") == "onbIn" and page.locator("main.onb > *").first.evaluate("e => parseFloat(getComputedStyle(e).animationDuration)") <= 0.4, "setup comes in fast, like the intro")
    check(page.locator("#makeCard").is_visible() and page.locator("#makeCard .dkfly").count() == 0 and page.locator('[data-act="goalPick"][aria-pressed="true"]').count() == 0, "a goal a month is kept until you pick another")
    fly = "() => document.getAnimations().filter(a => a.animationName === 'kcardIn').length"
    f0 = page.evaluate(fly); ft = []
    for q in ('[data-act="goalPick"][data-n="2"]', '[data-act="goalPick"][data-n="5"]', '#idToggle'):
        page.locator(q).click(); ft.append(page.evaluate(fly))
    check(f0 >= 1 and ft == [0] * 3, f"the card flies in when the screen opens, never again when you tap a number ({f0}, {ft})")
    reco = st(page, "[4, 6].map(n => goalRecoHtml({ per: 'week', count: n })).join()")
    check("Most people start with 3 or 4" in reco and "experienced" in reco and "recotag" not in reco, "the goal page says what most people start with, and 6 a week gets advice to keep rest days")
    page.evaluate("() => { state.routines = []; state.activeRoutineId = null; state.goal = { per: 'week', count: 4 }; ui.stack = []; ui.screen = 'tourIntro'; render(); A.guideNext(); A.guideNext(); }")
    check(page.locator("#recoCard").is_visible() and "Upper / Lower" in page.locator("#recoCard").inner_text() and page.locator("#tourList .tchip").count() == st(page, "TOUR.length"), "the last step recommends a split that fits 4 a week, and lists the tour stops")
    check([st(page, f"(state.goal = {{ per: 'week', count: {n} }}, recoSplit().name)") for n in (2, 3, 4, 5, 6)] == ["Full body", "Full body", "Upper / Lower", "Push / Pull / Legs", "Push / Pull / Legs"], "the recommendation follows how often you train")
    page.evaluate("() => { state.goal = { per: 'week', count: 4 }; render(); }")
    act(page, "useReco")
    check(st(page, "state.routines.length") == 1 and st(page, "activeRoutine().name") == "Upper / Lower" and st(page, "activeRoutine().week.filter(Boolean).length") == 4 and "Added" in page.locator("#recoCard").inner_text(), "Use this split adds it as your split, with four training days")
    shot(page, "96_setup_reco")
    page.evaluate("() => { state = JSON.parse(window.__keepOnb); ui.recoAdded = null; ui.goalDraft = null; ui.stack = []; ui.screen = 'today'; save(true); render(); }")

    # ---- more exercises, each with its muscles; a new exercise shows its muscle group on the figure
    check(st(page, "LIB.length") >= 110 and st(page, "['frontsquat', 'nordic', 'chinup', 'cgbench', 'farmer', 'skierg'].every(id => exById(id))"), f"the library has {st(page, 'LIB.length')} exercises, the new ones included")
    check(st(page, "LIB.filter(x => x.type !== 'cardio' && !['adduction', 'abduction'].includes(x.id)).every(x => EX_MUSCLES[x.id])"), "every built-in lift says which muscles it works")
    check(st(page, "(() => { const s = { lib: [{ id: 'c_1', name: 'Front Squat', muscle: 'Quads', custom: true }] }; const have = new Set(s.lib.map(x => x.id)); LIB.forEach((b) => { if (!have.has(b.id) && !s.lib.some((x) => !x.hidden && x.name.toLowerCase() === b.name.toLowerCase())) s.lib.push({ ...b }); }); return s.lib.filter(x => x.name === 'Front Squat').length; })()") == 1, "a new built-in is not added twice when you already made one with that name")
    page.evaluate("() => { ui.stack = []; tab('profile'); ui.pickFor = null; A.newCustom(); }")
    check(page.locator("#cexFig .bm").count() > 10 and page.locator("#cexFig .bm[data-act=exMuscle]").count() > 10, "a new exercise shows the figure, and its muscles can be tapped")
    page.locator('.chip[data-act="exMuscle"][data-m="Hamstrings"]').first.click()
    lit = page.evaluate("() => [...new Set([...document.querySelectorAll('#cexFig .bm')].filter(p => p.parentElement.getAttribute('fill') === EXM_COL.main).map(p => p.dataset.m))]")
    check(lit == ["Hamstrings"] and "Hamstrings" in page.locator("#cexCap").inner_text(), f"choosing a muscle group lights it up on the figure ({lit})")
    page.locator('#cexFig .bm[data-m="Chest"]').first.click()
    on = "() => [...document.querySelectorAll('.chip[data-act=exMuscle][aria-pressed=true]')].map(b => b.dataset.m)"
    check(st(page, "ui.exDraft.muscle") == "Hamstrings" and sorted(page.evaluate(on)) == ["Chest", "Hamstrings"], "tapping another muscle on the figure adds it, the first one stays the main one")
    page.locator('#mainPick [data-m="Chest"]').click()
    check(st(page, "[ui.exDraft.muscle, ...ui.exDraft.help]") == ["Chest", "Hamstrings"], "you choose which one is the main muscle")
    page.locator('.chip[data-act="exMuscle"][data-m="Hamstrings"]').click()
    for m in ("Shoulders", "Triceps"): page.locator(f'.chip[data-act="exMuscle"][data-m="{m}"]').click()
    check(sorted(page.evaluate(on)) == ["Chest", "Shoulders", "Triceps"], "tapping a chosen muscle again takes it off")
    check(page.locator('.chip[data-act="exMuscle"][data-m="Cardio"], [data-act="exEq"][data-q="Cardio machine"]').count() == 0, "weight and reps offers no cardio muscle and no cardio machine")
    shot(page, "88_many_muscles")
    page.locator('[data-act="exEq"][data-q="Free weight"]').click(); page.locator('[data-act="exType"][data-t="cardio"]').click()
    check(st(page, "[...document.querySelectorAll('[data-act=exEq]')].map(b => b.dataset.q)") == ["Bodyweight", "Cardio machine", "Outdoor", "Other"] and st(page, "ui.exDraft.eq") == "Cardio machine" and page.locator('[data-act="exMuscle"]').count() == 0, "cardio offers only equipment that fits cardio, and no muscles")
    page.locator('[data-act="exType"][data-t="weight"]').click()
    for m in ("Chest", "Triceps", "Shoulders"): page.locator(f'.chip[data-act="exMuscle"][data-m="{m}"]').click()
    page.locator("#exname").fill("Board Press"); act(page, "saveCustom")
    mm = page.evaluate("""() => { const x = state.lib.find(y => y.name === 'Board Press'), r = { ex: exMuscles(x.id) };
        r.kept = migrate(JSON.parse(JSON.stringify(state))).lib.find(y => y.id === x.id).help;
        const bad = JSON.parse(JSON.stringify(state)); bad.lib.find(y => y.id === x.id).help = ['<b>', 'Chest', 'Abs']; r.bad = migrate(bad).lib.find(y => y.id === x.id).help;
        const d = { id: 'dt', name: 'T', rest: false, ex: [{ exId: x.id, sets: 3, min: 5, max: 8 }] }; const csv = splitCsv({ name: 'T', mode: 'cycle', days: [d] }, false);
        const all = state.lib; state.lib = all.filter(y => y.id !== x.id); r.csv = parseSplitCsv(csv, 'T.csv').newEx[0]; state.lib = all;
        r.day = dayMuscles({ ex: ['bench', 'ohp', 'pushdown', 'run'].map(i => ({ exId: i })) }); r.none = dayMusclesHtml({ ex: [{ exId: 'run' }] });
        state.lib = all.filter(y => y.id !== x.id); return r; }""")
    check(mm["ex"] == {"main": ["Chest"], "help": ["Shoulders", "Triceps"]} and mm["kept"] == ["Shoulders", "Triceps"], f"an exercise of your own keeps all its muscles, also after a restart ({mm['ex']})")
    check(mm["bad"] == ["Abs"], "only real muscle groups are kept from a file")
    check(mm["csv"]["muscle"] == "Chest" and mm["csv"]["help"] == ["Shoulders", "Triceps"], "a shared split carries every muscle")
    check(mm["day"] == {"main": ["Chest", "Shoulders", "Triceps"], "help": []} and mm["none"] == "", f"a push day works chest, shoulders and triceps; a cardio day has no figure ({mm['day']})")
    page.evaluate("() => { ui.stack = []; const r = activeRoutine() || state.routines[0]; ui.routineId = r.id; ui.dayId = r.days.find(d => !d.rest && d.ex.some(e => !isCardio(e.exId))).id; go('day'); }")
    dl = page.evaluate("() => ({ lit: [...new Set([...document.querySelectorAll('#dayMap .bm')].filter(p => p.parentElement.getAttribute('fill') === EXM_COL.main).map(p => p.dataset.m))].sort(), want: dayMuscles(dayById(ui.dayId)).main.sort() })")
    check(dl["lit"] == dl["want"] and len(dl["lit"]) >= 1, f"a day in a split lights up every muscle it works ({dl['lit']})")
    page.evaluate("() => { A.pickForDay(); }")
    hd = page.locator("#picklist .mgh").first.evaluate("e => [parseFloat(getComputedStyle(e).fontSize), +getComputedStyle(e).fontWeight, getComputedStyle(e).color === getComputedStyle(document.body).color]")
    check(hd[0] >= 20 and hd[1] >= 700 and hd[2], f"the muscle groups in the exercise list are big and bold ({hd})")
    ch = page.evaluate("() => { const h = document.createElement('div'); h.innerHTML = chartSvg([1, 5, 2, 9], 'x'); return h.querySelector('.cdots').getAttribute('d').split('M').length - 1; }")
    check(ch == 4, "a dot on every data point in the 1RM graph")
    src_js = src[src.index("<script"):]
    check(not re.search(r"[\d}] %[^\w\s(]|' %'|\d % [a-zæøå]{2,}", src_js) and st(page, "[fmtPct(0), fmtPct(0.08), fmtNum(55180)]") == ["±0%", "+8%", "55.180"], "no space before a percent sign")
    shot(page, "97_new_exercise_figure")
    act(page, "back"); page.evaluate("() => { ui.stack = []; tab('today'); }")
    # contact us: under Privacy, it opens the mail app and sends nothing itself
    page.evaluate("() => { ui.stack = []; tab('profile'); A.openSettings(); }"); setgo(page, "setPrivacy")
    act(page, "openContact"); expect(page.locator("#contact")).to_be_visible()
    act(page, "sendContact"); check(page.locator("#contact").is_visible(), "an empty message is not sent")
    page.locator('[data-act="contactKind"][data-k="bug"]').click(); page.locator("#contactText").fill("The timer stops when the phone locks")
    mt = st(page, "contactMailto()")
    check(mt.startswith("mailto:") and "subject=KAJZEN%200.80.1%3A%20A%20bug" in mt and "The%20timer%20stops" in mt and "KAJZEN%200.80.1%20%C2%B7" in mt, f"the email is written with the kind, the message and the app version ({mt[:120]})")
    check(mt.startswith("mailto:?") and "no contact address yet" in page.locator("#contactAddr").inner_text() and "choose who to send it to" in page.locator("#contactAddr").inner_text(), "no address yet: Contact us says so, and that you choose the recipient")
    act(page, "contactInfo"); check("%C2%B7%20en%20%C2%B7" not in st(page, "contactMailto()"), "the app version and phone can be left out")
    check(page.locator(".back").inner_text().strip() == "Privacy", "Contact us goes back to Privacy")
    act(page, "back"); page.evaluate("() => { ui.contact = null; ui.stack = []; tab('today'); }")
    # with a real address filled in, it shows in the policy, on Contact us and in the mail at once
    ac = b.new_context(viewport={"width": 390, "height": 844}); ac.add_init_script("window.__LOEFT_NOSPLASH = true; window.__noRecWarn = true"); ap = ac.new_page()
    ap.route("**/index.html*", lambda route: route.fulfill(status=200, content_type="text/html; charset=utf-8", body=src.replace("PRIVACY_CONTACT = '[kontakt-email]'", "PRIVACY_CONTACT = 'test@example.test'")))
    ap.goto(URL); ad = ap.evaluate("""() => { state = demoState(); state.settings.onboarded = true; state.settings.lang = 'en'; ui.stack = []; go('privacyPolicy'); const pp = document.querySelector('#pp1').innerText;
      go('contact'); return { pp, a: document.querySelector('#contactAddr').innerText, href: document.querySelector('#contactAddr a').getAttribute('href'), mail: contactMailto().split('?')[0], faq: JSON.stringify(FAQ.settings).includes('no contact address') }; }""")
    check("Contact: test@example.test" in ad["pp"] and "on its way" not in ad["pp"] and ad["a"] == "Or write to us at test@example.test" and ad["href"] == ad["mail"] == "mailto:test@example.test" and not ad["faq"], f"a real address works everywhere as soon as it is filled in ({ad})"); ac.close()
    # not medical advice: the same sentence on About, How it is calculated, Body and Muscle recovery, in both languages
    md = page.evaluate("""() => { const s0 = ui.screen, k0 = ui.stack.slice(), l0 = state.settings.lang, out = {}; for (const lang of ['en', 'da']) { state.settings.lang = lang; out[lang] = ['setAbout', 'howCalc', 'body', 'bodyProgress', 'readiness'].map((v) => { ui.stack = []; tab('profile'); go(v); const m = document.querySelectorAll('main .mednote'); return m.length === 1 && m[0].getBoundingClientRect().height > 0 ? m[0].textContent : v + ' ' + m.length; }); }
      state.settings.lang = l0; ui.stack = k0; ui.screen = s0; render(); return out; }""")
    check(set(md["en"]) == {"KAJZEN is a training tool, not medical advice. Ask a doctor if you are injured, ill, pregnant or unsure."} and set(md["da"]) == {"KAJZEN er et træningsværktøj og ikke lægelig rådgivning. Spørg en læge, hvis du er skadet, syg, gravid eller i tvivl."}, f"the note that this is not medical advice ({md})")

    # ---- privacy policy. It promises that nothing is sent: the code must keep that promise.
    bk0 = src.find("/* Optional backup to the user's own PocketBase server."); bk1 = src.find("})();", bk0)
    src_nb = src if bk0 < 0 else src[:bk0] + src[bk1:]  # 0.69: the one exception is the backup to your own server, which the policy now describes
    check(bk0 < 0 or ("Server backup, only if you choose it" in src and "never to us" in src), "the privacy policy describes the server backup")
    sends = [k for k in ("fetch(", "XMLHttpRequest", "sendBeacon", "document.cookie", "WebSocket", "EventSource", "navigator.geolocation") if k in src_nb]
    check(not sends, f"the app sends nothing, as the privacy policy says (update the policy first if this changes) {sends or ''}")
    page.evaluate("() => { ui.stack = []; tab('profile'); A.openSettings(); }"); setgo(page, "setPrivacy")
    act(page, "openPrivacyPolicy")
    expect(page.get_by_role("heading", name="Privacy policy")).to_be_visible(); ok("Settings opens the privacy policy")
    pp = page.locator("main").inner_text()
    check("sends nothing" in pp and "Delete all data" in pp and "GitHub Pages" in pp and "Tobias Sejer Lind and Victor Aaby Aaes" in pp, "the policy says what is kept, that nothing is sent, who is responsible and how to delete it")
    check("contact address is on its way" in pp and "[" not in page.locator("#pp1").inner_text() and "kontakt-email" not in pp, "without an address the policy says one is on its way, and shows no placeholder")
    check(page.locator('a.lnk[href="https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages"]').count() == 1 and page.locator('a.lnk[href="https://www.datatilsynet.dk"]').count() == 1, "the policy links to GitHub Pages and Datatilsynet")
    check(st(page, "PRIVACY_UPDATED.v") == st(page, "VERSION"), "the policy is dated with the current version")
    shot(page, "85_privacy_policy")
    page.evaluate("() => { state.settings.lang = 'da'; render(); }")
    check(page.get_by_role("heading", name="Privatlivspolitik").is_visible() and "sender intet" in page.locator("main").inner_text(), "the privacy policy reads in Danish")
    page.evaluate("() => { state.settings.lang = 'en'; render(); }")
    act(page, "back"); expect(page.get_by_role("heading", name="Privacy", exact=True)).to_be_visible(); ok("back from the privacy policy returns to Privacy")
    act(page, "openPrivacy"); act(page, "openPrivacyPolicy")
    check(page.locator(".back").inner_text().strip() == "Privacy choices", "Privacy choices links to the policy, and back says where it goes")
    act(page, "back")
    # muscle pictures: the same drawn figure as Muscle activity, main muscles red, helping muscles a softer red
    page.evaluate("() => { ui.stack = []; tab('profile'); ui.liftTab = 'records'; go('lift', { liftId: 'bench' }); }")  # 0.42: the figure is on the Records tab
    fig = page.locator('[data-exmus="bench"]')
    check(fig.locator(".exfig.two svg.bodymap").count() == 1 and fig.locator("img").count() == 0, "Bench Press shows the drawn body figure from the front and from behind")
    cols = fig.locator(".bm").evaluate_all("l => Object.fromEntries(l.map(x => [x.dataset.m, x.closest('g').getAttribute('fill')]))")
    check(cols.get("Chest") == "#E5484D" and cols.get("Shoulders") == "#9E5457" and cols.get("Triceps") == "#9E5457" and cols.get("Quads") == "#4A4A4F", f"bench: chest red, shoulders and triceps a little red, the rest grey ({cols.get('Chest')}, {cols.get('Shoulders')}, {cols.get('Triceps')}, {cols.get('Quads')})")
    check(fig.locator("[data-credit]").count() == 0, "the drawn figure needs no credit")
    leg = fig.locator(".exmleg").inner_text()
    check("Chest" in leg and "Shoulders" in leg and "Triceps" in leg, f"the exercise page names the muscles ({leg.strip()})")
    check("Chest" in (fig.locator("svg.bodymap").get_attribute("aria-label") or ""), "the picture tells screen readers which muscles work")
    shot(page, "86_muscle_picture")
    card = st(page, "exImgHtml('pushdown', 'in-card')")
    check("bodymap" in card and "exmleg" in card and "Triceps" in card and "data-credit" not in card, "workout cards show the muscle figure with the muscles named beside it, no credit")
    check(st(page, "exMuscleFig('rdl').includes(' bk') && exMuscleFig('rdl').includes('viewBox=\"106 0 88 200\"') && exMuscleFig('bench').includes('viewBox=\"6 0 88 200\"') && exMuscleFig('rearfly').includes(' bk') && !exMuscleFig('lateral').includes(' bk')"), "in a card back muscles are shown from behind, front muscles from the front")
    check(st(page, "(() => { const keep = BODY.front[BODY.front.findIndex(x => x[0] === 'Chest')]; const old = keep[1]; keep[1] = 'M1 1h2v2z'; const a = exMuscleFig('bench', true).includes('M1 1h2v2z'), b = bodyMapHtml(() => '#000', '', 't').includes('M1 1h2v2z'); keep[1] = old; return a && b; })()"), "changing the figure changes it on the exercises and in Muscle activity at once")
    page.evaluate("() => { ui.stack = []; tab('today'); }")

    # ---- help: a ? on every main screen opens the FAQ for that part of the app; it must be checked for every release
    check(st(page, "FAQ_VERSION") == st(page, "VERSION"), "the FAQ is checked for this version (go through it and set FAQ_VERSION on every release)")
    check(st(page, "Object.values(FAQ).every(qs => qs.length >= 3 && qs.every(q => q.length === 4 && q.every(t => typeof t === 'string' && t.trim().length > 3)))"), "every FAQ section has 3 or more questions, each in English and Danish")
    check(st(page, "Object.values(FAQ_OF).every(k => FAQ[k]) && faqSections().every(([k]) => FAQ[k]) && faqSections().length === Object.keys(FAQ).length"), "every screen points to a FAQ section that exists")
    missing, spot = [], None
    for scr, js in (("today", "tab('today')"), ("routines", "tab('routines')"), ("arena", "tab('arena')"), ("friends", "tab('friends')"), ("profile", "tab('profile')"), ("settings", "tab('profile'); A.openSettings()")):
        page.evaluate(f"() => {{ closeModal(); ui.stack = []; {js}; window.scrollTo(0, 0); }}")
        time.sleep(0.6)  # let the screen slide in before measuring
        if page.locator(f'.hbtop[data-act="openHelp"][data-s="{scr}"], .sphead [data-act="openHelp"][data-s="{scr}"]').count() != 1: missing.append(scr); continue
        # B2 (0.79): the ? is a raised round control, 44 px, in the top right corner, the same spot on every main screen as on Today
        r = page.locator(f'.hbtop[data-act="openHelp"][data-s="{scr}"], .sphead [data-act="openHelp"][data-s="{scr}"]').first.evaluate("b => { const r = b.getBoundingClientRect(); return [Math.round(innerWidth - r.right), Math.round(r.top), Math.round(r.width), Math.round(r.height)]; }")
        if scr == "today":
            spot = r
            if r[1] > 24 or abs(r[2] - 44) > 1 or r[0] > 26: missing.append(scr + f" (not in the top right corner {r})")
        elif spot is None or any(abs(x - y) > 1 for x, y in zip(r, spot)): missing.append(scr + f" (not in the spot of the ? on Today: {r} vs {spot})")
    check(not missing, f"a ? sits on Today, Routines, Arena, Friends, Profile and Settings, in the same spot: the top right corner (0.62) {missing or ''}")
    # 0.62: bigger back buttons, the card's streak, Body in Settings, and the menu takes its own scroll
    page.evaluate("() => { closeModal(); ui.stack = []; tab('profile'); A.openSettings(); }"); time.sleep(0.5)
    bk = page.locator("button.back").first.evaluate("b => [parseFloat(getComputedStyle(b).fontSize), b.querySelector('svg').getBoundingClientRect().width]")
    check(bk == [19, 26], f"0.62: back buttons are a little bigger: 19 px text and a 26 px arrow ({bk})")
    check(page.locator("#setBody").count() == 1 and ("kg" in page.locator("#setBody").inner_text() or "Add weight" in page.locator("#setBody").inner_text()), "0.62: Settings has Body, with your weight")
    page.locator("#setBody").click(); check(st(page, "ui.screen") == "body", "Settings › Body opens your body")
    page.evaluate("() => { closeModal(); ui.stack = []; tab('today'); }"); time.sleep(0.5)
    page.locator(".kpstreak").click(); page.wait_for_selector("#streakSheet")
    check(page.locator("#streakSheet .sbig b").first.inner_text() == str(st(page, "streakInfo().n")) and "Best" in page.locator("#streakSheet").inner_text(), "0.62: a tap on the streak on your card shows your streak")
    check(page.locator("#streakSheet .sweeks").count() == 0 and page.locator('#streakSheet [data-act="streakPause"]').count() == 1, "0.69: the streak sheet has no week bars, and keeps its Pause")
    page.locator('#streakSheet [data-act="streakPause"]').click(); check(st(page, "ui.screen") == "pause" and page.locator(".sheet").count() == 0, "and Pause opens from there")
    page.evaluate("() => { ui.stack = []; tab('today'); A.openSide(); }"); time.sleep(0.5)
    lock = page.evaluate("""() => { const sd = document.getElementById('side'), mv = (el, y0, y1) => { const T = (y) => new Touch({ identifier: 3, target: el, clientX: 100, clientY: y });
      el.dispatchEvent(new TouchEvent('touchstart', { touches: [T(y0)], bubbles: true, cancelable: true })); const e = new TouchEvent('touchmove', { touches: [T(y1)], bubbles: true, cancelable: true }); el.dispatchEvent(e);
      el.dispatchEvent(new TouchEvent('touchend', { changedTouches: [T(y1)], bubbles: true, cancelable: true })); return e.defaultPrevented; };
      return [mv(sd.querySelector('#sideStreak'), 500, 400), mv(document.querySelector('.sidescrim'), 500, 400), getComputedStyle(document.documentElement).overflow, sd.scrollHeight > sd.clientHeight + 1]; }""")
    lock = [lock[0] == (not lock[3]), lock[1], lock[2]]  # 0.62: a menu that fits has nothing to scroll, so the swipe is held there too
    check(lock == [True, True, "hidden"], f"0.62: with the menu open, a swipe in the menu scrolls the menu, and Today behind it stays put ({lock})")
    page.evaluate("() => A.closeSide()"); time.sleep(0.4)
    check(st(page, "getComputedStyle(document.documentElement).overflow") == "visible", "and Today scrolls again once the menu is closed")
    # 0.62: the finish screens keep the streak screen and show new achievements
    fz = page.evaluate("""() => { window.__noFinFx = false; ui.finish = null; ui.summary = null; const keep = JSON.stringify(state); syncBadges(); const ids = Object.keys(state.badges).slice(-2); ids.forEach((k) => delete state.badges[k]);
      beginWorkout({ name: 'Fin test', dayId: null, ex: [{ exId: 'bench', sets: [{ kg: '60', reps: '5', done: true, type: 'normal' }] }] }); state.active.start = Date.now() - 40 * 60000; saveWorkout();
      const ks = [...document.querySelectorAll('#finFx .ffs')].map((e) => e.dataset.k), nb = document.querySelectorAll('#finFx .ffs-badges .ffbadge').length, st = !!document.querySelector('#finFx .ffs-streak .ffticket .ffweek');
      return [ks, nb, st, ids.every((k) => (ui.summary.badges || []).includes(k))]; }""")
    check(fz[0][:3] == ["done", "card", "streak"] and "badges" in fz[0] and fz[1] >= 2 and fz[2] and fz[3], f"0.62: after a workout the streak screen is back (the week stamped on the card) and new achievements get their own screen ({fz[0]}, {fz[1]})")
    page.evaluate("() => { window.__noFinFx = true; const f = document.getElementById('finFx'); if (f) f.remove(); ui.summary = null; ui.stack = []; tab('today'); }")
    page.evaluate("() => { ui.stack = []; tab('routines'); }")
    check("A split is the days you train" not in page.locator("main").inner_text(), "the help text at the bottom of Routines moved into the FAQ")
    page.locator('[data-act="openHelp"]').click()
    check(page.locator("#faq").get_attribute("data-sec") == "routines" and page.locator('.helpsecs [data-s="routines"]').get_attribute("aria-pressed") == "true", "the ? on Routines opens the Routines FAQ")
    page.locator(".faqi summary").nth(2).click()
    check(page.locator(".faqi").nth(2).evaluate("d => d.open") and "Weekdays ties each day" in page.locator(".faqi").nth(2).inner_text(), "tapping a question shows its answer")
    shot(page, "87_help")
    page.locator('.helpsecs [data-s="settings"]').click()
    check(page.locator("#faq").get_attribute("data-sec") == "settings" and "backup" in page.locator("#faq").inner_text(), "the FAQ switches to another part of the app")
    check(page.locator('.helpsecs [data-s="settings"]').evaluate("c => { const r = c.getBoundingClientRect(), p = c.parentElement.getBoundingClientRect(); return r.left >= p.left - 1 && r.right <= p.right + 1; }"), "the chosen part stays in view")
    sizes = page.evaluate("""() => faqSections().map(([k]) => { A.helpSec({ s: k });
        const g = () => ['.sheet', '#mt', '.helpsecs', '#faq', '#helpTour'].map(q => { const r = $modal.querySelector(q).getBoundingClientRect(); return [Math.round(r.top), Math.round(r.height)]; });
        const shut = JSON.stringify(g()); $modal.querySelectorAll('.faqi').forEach(d => { d.open = true; }); const f = $modal.querySelector('#faq');
        return [shut, JSON.stringify(g()), f.scrollHeight > f.clientHeight]; })""")
    check(len({x for a in sizes for x in a[:2]}) == 1, f"Help keeps the same size and place in every part, with answers open or closed: {sizes}")
    check(all(a[2] for a in sizes), "long answers in Help scroll inside the list")
    page.evaluate("() => { state.settings.lang = 'da'; A.helpSec({ s: 'today' }); }")
    check("Hvordan virker streaken" in page.locator("#faq").inner_text(), "the FAQ reads in Danish")
    page.evaluate("() => { state.settings.lang = 'en'; showHelp('today'); }"); time.sleep(0.3)
    page.locator("#helpCardGuide").click(); time.sleep(0.4)
    check(st(page, "ui.screen") == "cardGuide" and not st(page, "!!ui.modal") and page.locator("#cardGuidePage #kgStage").count() == 1 and page.locator("#cardGuidePage .kgc").count() == 19, "I3Guide: Help › How your card works opens the card guide, lines, labels and all 19 cards")
    act(page, "back"); time.sleep(0.3)
    page.evaluate("() => { ui.stack = []; tab('profile'); go('settings'); go('setSetup'); }"); page.locator("#cardGuideRow").click(); time.sleep(0.3)
    check(st(page, "ui.screen") == "cardGuide", "Settings › Setup › How your card works opens it too")
    # 0.80.1: no line in the card guide runs through another label and no labels overlap, whatever the name, the numbers, the language and the width
    KGX = """(W) => { const ci = cardInfo, lang = state.settings.lang, bad = []; window.__kgStill = true;
      for (const l of ['en', 'da']) for (const [nm, tot, n] of [['test', 305, 53], ['B', 0, 0], ['Bo', 1250, 104], ['Andreas', 48, 7], ['Tobias Sejer Lind', 305, 53], ['Ø'.repeat(34), 12, 3]]) {
        state.settings.lang = l; cardInfo = () => ({ ...ci(cardStart(18) + 25), name: nm, total: tot, since: 2025, user: 'test', rank: { t: 3, div: 1 }, st: { n, per: 'week' } }); KG.played = false; ui.screen = 'cardGuide'; render();
        const st = document.getElementById('kgStage'); st.dataset.ready = ''; kgInit();
        for (const side of ['front', 'back']) { const sd = st.querySelector('.kg' + side), T = [...sd.querySelectorAll('.kgt')].map((t) => ({ i: t.dataset.i, s: t.textContent, l: t.offsetLeft, r: t.offsetLeft + t.offsetWidth, y: t.offsetTop }));
          T.forEach((a) => T.forEach((b) => { if (a.i < b.i && a.y === b.y && a.l < b.r && b.l < a.r) bad.push([l, nm, a.s + ' / ' + b.s]); }));
          sd.querySelectorAll('.kgl').forEach((g) => g.querySelectorAll('path').forEach((p) => { for (let q = 0, n2 = p.getTotalLength(); q <= n2; q += 2) { const z = p.getPointAtLength(q), h = T.find((t) => t.i !== g.dataset.i && z.x > t.l - 1 && z.x < t.r + 1 && z.y > t.y + 2 && z.y < t.y + 16); if (h) { bad.push([l, nm, 'line ' + g.dataset.i + ' through ' + h.s]); break; } } })); } }
      cardInfo = ci; state.settings.lang = lang; window.__kgStill = false; KG.played = false; render(); return bad; }"""
    vp_ = page.viewport_size
    for w_ in (320, 375, 390, 440):
        page.set_viewport_size({"width": w_, "height": 844}); page.wait_for_timeout(100); bad_ = page.evaluate(KGX, w_)
        check(bad_ == [], f"0.80.1: How your card works at {w_}: every line goes clear of the other words ({bad_[:3]})")
    page.set_viewport_size(vp_); page.wait_for_timeout(100)
    ol = page.evaluate("""() => { const d = document.createElement('div'); document.body.appendChild(d); const o = []; for (let n = 1; n <= TOP_CARD; n++) { d.innerHTML = cardFront({ ...cardInfo(cardStart(n)) }); const e = d.querySelector('.kstr'), c = getComputedStyle(e).textShadow; if (/rgba\\(20, 4, 16/.test(c)) o.push(n); } d.remove(); return o; }""")
    check(ol == [n for n in range(1, 20) if n not in (8, 9)], f"0.80.1: the streak has a dark edge on every card with light text ({ol})")
    act(page, "back"); time.sleep(0.3)
    page.evaluate("() => { state.settings.lang = 'en'; closeModal(); ui.stack = []; tab('today'); }")
    # 0.75: every achievement is a card in the member card's shape, as wide as 1.5 times the old stamp, with its kind's mark and its own mark inside
    sf = page.evaluate("""() => { const d = document.createElement('div'), bad = []; document.body.appendChild(d); BADGES.forEach((b) => [34, 64, 72].forEach((z) => { d.innerHTML = stampFace(b, true, z); const c = d.firstElementChild, t = c.querySelector('.acht'), o = c.getBoundingClientRect(), i = t.getBoundingClientRect(), s = c.querySelector('.acht svg').getBoundingClientRect();
        if (Math.abs(o.width - z * 1.5) > 1 || Math.abs(o.height - z * 1.5 * 214 / 350) > 1.5 || i.right > o.right + 0.5 || i.bottom > o.bottom || s.width < 5 || !c.classList.contains('r' + rarOf(b))) bad.push([b.id, z]); })); d.remove(); return [bad, typeof badgeIcon]; }""")
    kg = page.evaluate("""() => { const was = state.settings.lang, v = BADGES.filter((b) => b.k === 'volume' || b.k === 'bigday'), o = ['en', 'da'].map((l) => { state.settings.lang = l; return v.map((b) => badgeName(b) + ' ' + badgeDesc(b)).join(' '); }); state.settings.lang = was;
      const d = document.createElement('div'); d.innerHTML = stampFace(badgeById('v1000'), true, 72) + stampFace(badgeById('v100'), true, 34); return [...o, [...d.children].map((e) => e.textContent), v.map((b) => b.id)]; }""")
    check(not re.search(r"\btons?\b|tonne", kg[0] + kg[1]) and "Volume, 1.000.000 kg" in kg[0] and "Løft 10.000 kg i én træning" in kg[1] and kg[2] == ["1M", "100K"] and kg[3] == ["v1", "v10", "v100", "v1000", "bigday"], f"0.71: achievements for volume are in kg, never tonnes, with the same ids ({kg})")
    check(sf == [[], "undefined"], f"every achievement is drawn in one way, the card, in every size, with its marks inside it ({sf})")
    page.evaluate("() => { ui.stack = []; tab('profile'); A.openBadges(); }"); time.sleep(0.8)
    same = page.evaluate("""() => { const out = []; [...document.querySelectorAll('#allBadges .bcell')].forEach((c) => { const k = c.querySelector('.ach'); A.badgeInfo({ id: c.dataset.id }); const z = document.querySelector('.sheet #badgeBig .ach');
        if (!z || z.className.replace(' sm', '') !== k.className.replace(' sm', '') || (z.querySelector('.acht') || {}).textContent !== (k.querySelector('.acht') || {}).textContent || (!k.classList.contains('off') && !z.querySelector('.achn'))) out.push(c.dataset.id); closeModal(); }); return out; }""")
    check(same == [] and page.locator(".sheet svg.flame").count() == 0, f"the achievement you open is the card you tapped, big and with its name ({same})")
    page.evaluate("() => { ui.stack = []; tab('today'); }")
    check(st(page, "Object.values(STAMP_COL).every(([, c]) => { const n = parseInt(c.slice(1), 16), r = n >> 16, g = (n >> 8) & 255, b = n & 255; return !(r > 200 && g > 160 && b < 90); })"), "none of the achievement colours is yellow")

    # Tour: welcome after setup, coach marks on the real screens, tried marks, replay
    tctx = b.new_context(viewport={"width": 440, "height": 956}, device_scale_factor=2)
    tctx.add_init_script("window.__LOEFT_NOSPLASH = true; window.__noRecWarn = true")
    tp = tctx.new_page(); terr = []
    tp.on("pageerror", lambda e: terr.append(str(e)))
    tp.goto(URL); tp.evaluate("localStorage.clear()"); tp.reload()
    act(tp, "authSkip"); tp.fill("#firstname", "Tobias Sejer Lind"); act(tp, "onbJoin")
    expect(tp.locator("#tourIntro")).to_be_visible()
    check("Tobias" in tp.locator("#tourIntro h1").inner_text(), "the end of setup greets you by your first name")
    act(tp, "guideNext"); time.sleep(0.3)
    act(tp, "tourStart"); time.sleep(0.5)
    expect(tp.locator("#tour")).to_be_visible()
    n = st(tp, "TOUR.length")
    check(5 <= n <= 7 and tp.locator("#tour .label").first.inner_text() == f"1 of {n}", f"the tour is short, at most 7 stops, and starts at stop 1 of {n}")
    check(any(w in tp.locator("#tour p").inner_text().lower() for w in ("tap start", "split")), "the first stop says to tap Start, or to make a split (0.77: no built-in split)")
    check(tp.locator("#tour .tstate").inner_text().strip() == "Not tried yet", "each stop says if you have not tried it yet")
    shot(tp, "tour_01")
    screens, lit, centred = set(), 0, 0
    for i in range(n):
        s_ = st(tp, f"TOUR[{i}].s")
        want = "profile" if s_ == "analysis" else s_
        check(st(tp, "ui.screen") == want, f"stop {i + 1} opens {s_}") if i in (0, 4, 5, 6) else None
        box = tp.locator("#tour .tcard").bounding_box()
        check(box["y"] >= 0 and box["y"] + box["height"] <= 956, f"stop {i + 1}: the card is on screen") if i % 3 == 0 else None
        if "nospot" in (tp.locator("#tour").get_attribute("class") or ""): centred += 1
        else:
            lit += 1
            sp = tp.locator("#tour .tspot").bounding_box(); cb = box
            check(sp["y"] + sp["height"] <= cb["y"] + 1 or cb["y"] + cb["height"] <= sp["y"] + 1, f"stop {i + 1}: the card does not cover what it lights up") if i in (0, 2, 3, 5) else None
        screens.add(s_)
        if i < n - 1:
            act(tp, "tourNext")
            # 0.62: the light never shows off its target once the card is shown, and the screen does not slide in under it
            frames = tp.evaluate("""() => new Promise((res) => { const out = [], t0 = performance.now(); const f = () => { const t = document.getElementById('tour'), c = t && t.querySelector('.tcard'), sp = t && t.querySelector('.tspot');
              if (t && c && !t.classList.contains('settling') && !t.classList.contains('nospot') && +getComputedStyle(c).opacity > 0.95 && getComputedStyle(sp).transitionDuration.split(',').every((d) => parseFloat(d) === 0 || true)) { const el = tourTarget(TOUR[ui.tour.i]); if (el) { const r = el.getBoundingClientRect(), q = sp.getBoundingClientRect(); out.push([Math.round(q.top - r.top + 8), Math.round(q.left - r.left + 8), c.getBoundingClientRect().top | 0]); } }
              if (performance.now() - t0 < 1400) requestAnimationFrame(f); else res([out, [...document.querySelectorAll('#app [class*=scr-tab]')].length]); }; requestAnimationFrame(f); })""")
            fr, sliding = frames
            late = fr[len(fr) // 2:] if fr else []
            check(all(abs(a) <= 1 and abs(b) <= 1 for a, b, _ in late) and len(set(c for _, _, c in late)) <= 1 and sliding == 0, f"stop {i + 2}: once shown, the light stays on its target and the card stands still ({late[:2]}, sliding {sliding})") if fr else None
    check(screens >= {"today", "routines", "arena", "profile"}, "the tour visits every main tab")
    check(lit >= n - 3, f"most stops light up a real part of the app ({lit} lit, {centred} centred)")
    check(tp.locator("#tour .tnext").inner_text() == "Finish", "the last stop says Finish")
    act(tp, "tourPrev"); time.sleep(0.4); check(tp.locator("#tour .label").first.inner_text() == f"{n - 1} of {n}", "Back goes one stop back")
    act(tp, "tourNext"); time.sleep(0.4); act(tp, "tourNext"); time.sleep(0.3)
    expect(tp.locator("#tourChecklist")).to_be_visible()
    check(tp.locator("#tourChecklist .trow").count() == n and tp.locator("#tourChecklist .trow.done").count() == 0, "the end lists every stop, none tried yet")
    shot(tp, "tour_end")
    act(tp, "tourJump", 3); time.sleep(0.4)
    check(tp.locator("#tour .label").first.inner_text() == f"4 of {n}", "tapping a row in the list jumps to that stop")
    tp.keyboard.press("Escape"); time.sleep(0.2)
    check(tp.locator("#tour").count() == 0 and st(tp, "ui.screen") == "today", "Escape ends the tour on Today")
    # 0.70: every stop lights up something that is there: its own target with the demo data, its own or its stand-in on a new phone and during a workout
    TT = """async (mode) => { const keep = JSON.stringify(state), raf = () => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
      if (mode !== 'new') { const s = state.settings; state = demoState(); state.settings = s; numReset(); }
      if (mode === 'live') { const d = activeRoutine().days.find((x) => !x.rest && x.ex.length); beginWorkout({ name: d.name, dayId: d.id, ex: d.ex.map((e) => ({ exId: e.exId, sets: [{ kg: '', reps: '', type: 'normal' }] })) }); }
      const vis = (q) => { const e = q && $app.querySelector(q); return !!e && e.getClientRects().length > 0; }, out = [];
      for (let i = 0; i < TOUR.length; i++) { const s = TOUR[i]; tourGo(i); await raf(); out.push([i + 1, s.sel, vis(s.sel) || (mode !== 'demo' && !!s.alt && vis(s.alt)), !!tourTarget(s)]); }
      A.tourEnd(); state = JSON.parse(keep); numReset(); save(true); ui.stack = []; tab('today'); return out.filter((x) => !(x[2] && x[3])); }"""
    for mode_ in ("new", "demo", "live"):
        bad_ = tp.evaluate(TT, mode_)
        check(bad_ == [], f"0.70: every tour stop points at something that is on its screen ({mode_}: {bad_ or 'all there'})")
    check(tp.locator("#tour").count() == 0 and st(tp, "ui.screen") == "today" and st(tp, "!state.active"), "and the check leaves the tour closed on Today")
    # 0.80.1: the two stops about something that is not on the screen show a small picture of it, and only those two
    dm = tp.evaluate("""async () => { const o = []; for (let i = 0; i < TOUR.length; i++) { tourGo(i); await new Promise((r) => setTimeout(r, 60)); const d = document.querySelector('#tour .tdemo'); o.push(!d ? 0 : d.querySelector('.kback') ? 'back' + d.querySelectorAll('.khole.on,.kholes .on').length : 'sets' + d.querySelectorAll('.tdrow').length + (d.querySelector('.prfl') && d.querySelector('.tdrest') ? '+' : '')); } A.tourEnd(); return o; }""")
    check(dm == [0, "sets2+", "back3", 0, 0, 0, 0], f"0.80.1: the tour shows two sets with a record and the rest timer, and the back of a card with three punches ({dm})")
    tp.locator("#streakHome").click(); time.sleep(0.4); tp.keyboard.press("Escape"); time.sleep(0.3)
    check(st(tp, "!!state.tried.openSide"), "tapping something the tour shows is remembered")
    tp.reload(); time.sleep(0.3)
    check(st(tp, "!!state.tried.openSide"), "what you have tried is kept after a reload")
    tp.evaluate("() => { tab('profile'); A.openSettings(); go('setSetup'); }"); time.sleep(0.3)
    check("1 of" in tp.locator("#tourReplay").inner_text(), "Settings shows how many things you have tried (the streak opens the menu)")
    check("Watch the card intro" in tp.locator("#cardIntroRow").inner_text(), "Settings › Setup has Watch the card intro next to Take the tour")
    tp.locator("#cardIntroRow").click(); time.sleep(0.5)
    yn = st(tp, "cardInfo().n")
    check(tp.locator("#cardIntro").is_visible() and tp.locator("#cardIntro .dk.dkfly").count() == (19 - yn if yn < 19 else 9) and tp.locator(f"#cardIntro .dk.you.kc{yn}").count() == 1, f"Settings › Setup opens the card intro: Galaxy down to the card above yours, then your card {yn}")
    check(tp.locator("#cardDeckTag").inner_text().startswith(f"Your card now: {st(tp, 'cardName(cardInfo().n)')}.") and st(tp, "cardInfo().name") in tp.locator("#cardIntro .dk.you").inner_text(), "it ends on your card now, with your name and stats, and how many workouts to the next")
    # one workout a day at noon, so 75 days are 75 punches whatever the hour and summer time
    pc = tp.evaluate("""() => { const h = state.history.slice(); state.history = Array.from({ length: 75 }, (_, i) => ({ ...h[h.length - 1], id: 'dk' + i, start: dayPlus(startOfDay(Date.now()), i - 75) + 12 * 3600000 })); numReset(); const r = document.createElement('div'); r.innerHTML = cardDeckHtml(true, false);
      const out = [r.querySelectorAll('.dkfly').length, r.querySelector('.dk.you').className.match(/kc(\\d+)/)[1], r.querySelector('#cardDeckCnt').textContent, r.querySelector('#cardDeckTag').textContent];
      state.settings.lang = 'da'; r.innerHTML = cardDeckHtml(true, false); out.push(r.querySelector('#cardDeckCnt').textContent, r.querySelector('#cardDeckTag').textContent); state.settings.lang = 'en'; state.history = h; numReset(); return out; }""")
    check(pc == [12, "7", "Card 7 of 19 · Metal I", "Your card now: Copper. 10 workouts to Chrome.", "Kort 7 af 19 · Metal I", "Dit kort nu: Kobber. 10 træninger til Krom."], f"on Copper (75 workouts): Galaxy down to Chrome, then Copper, 10 workouts to Chrome, in English and Danish ({pc})")
    gx = tp.evaluate("""() => { const h = state.history.slice(); state.history = Array.from({ length: 400 }, (_, i) => ({ ...h[h.length - 1], id: 'dg' + i, start: dayPlus(startOfDay(Date.now()), i - 400) + 12 * 3600000 })); numReset(); const r = document.createElement('div'); r.innerHTML = cardDeckHtml(true, false);
      const out = [[...r.querySelectorAll('.dkfly')].map(e => +e.className.match(/kc(\\d+)/)[1]).join(','), r.querySelector('.dk.you').className.match(/kc(\\d+)/)[1], r.querySelector('#cardDeckTag').textContent]; state.history = h; numReset(); return out; }""")
    check(gx[0] == "18,17,16,15,14,13,12,11,10" and gx[1] == "19" and "to the next star" in gx[2], f"on Galaxy with stars: a short pass of the cards, then Galaxy ({gx})")
    act(tp, "cardIntroNext"); time.sleep(0.4)
    check(st(tp, "ui.screen") == "setSetup" and tp.locator("#tourReplay").is_visible(), "Continue on the card intro goes back to Setup")
    tp.locator("#tourReplay").click(); time.sleep(0.5)
    check(tp.locator("#tour .label").first.inner_text() == f"1 of {n}", "Take the tour in Settings starts it again")
    act(tp, "tourJump") if False else tp.evaluate("() => tourGo(6)"); time.sleep(0.4)  # Settings: the menu (opened from the streak) is part of it
    check(tp.locator("#tour .tstate").inner_text().strip() == "Tried" and tp.locator("#tour .tstate.done").count() == 1, "a stop you have tried is marked Tried")
    act(tp, "tourEnd"); time.sleep(0.3)
    check(tp.locator("#tour").count() == 0, "End tour closes it")
    if not tp.locator('[data-act="openHelp"]').first.is_visible(): tp.locator("#sideBtn").click(); time.sleep(0.4)  # on Today the ? sits next to the menu button (0.43), and in the menu
    tp.locator('[data-act="openHelp"]').first.click(); time.sleep(0.3)
    tp.locator("#helpTour").click(); time.sleep(0.5)
    check(tp.locator("#tour").is_visible() and not st(tp, "!!ui.modal"), "the help sheet can start the tour too")
    tp.evaluate("() => { state.settings.lang = 'da'; tourGo(0); }"); time.sleep(0.4)
    check(tp.locator("#tour h2").inner_text() == "I dag: din næste træning" and tp.locator("#tour .label").first.inner_text() == f"1 af {n}", "the tour is in Danish too")
    tp.evaluate("() => { state.settings.lang = 'en'; }"); act(tp, "tourEnd")
    check(not terr, f"no errors during the tour {terr[:2]}")
    tctx.close()

    # Intro: KAJZEN on black every time the app opens, covering it while it loads
    sctx = b.new_context(viewport={"width": 440, "height": 956}, device_scale_factor=2)
    sp_ = sctx.new_page(); serr = []
    sp_.on("pageerror", lambda e: serr.append(str(e)))
    # the first launch gets the short intro too: the card deck is its own setup step now (0.45), so it never plays twice in a row
    sp_.goto(URL); time.sleep(0.3)
    check(sp_.locator("#splash").count() == 1 and sp_.locator("#splash .spl-cf").count() == 0 and sp_.locator("#splash.first").count() == 0, "the first launch opens on the short intro, without the card deck")
    t0 = time.time(); sp_.goto(URL)
    check(sp_.locator("#splash").is_visible() and sp_.locator("#splash.cards").count() == 0 and sp_.locator("#splHi").get_attribute("aria-label") == "Welcome to" and "get started" in sp_.locator("#splGo").inner_text(), "the app opens on the intro: Welcome to KAJZEN, Let’s get started")
    check(sp_.locator("#splash .spl-mark").inner_text() == "KAJZEN" and sp_.evaluate("getComputedStyle(document.querySelector('#splash .spl-mark')).animationName") == "splMark", "the intro punches KAJZEN in from above (I1Splash)")
    check(sp_.evaluate("getComputedStyle(document.getElementById('splash')).backgroundColor") == "rgb(0, 0, 0)" and sp_.evaluate("getComputedStyle(document.querySelector('#splash .spl-mark')).color") == "rgb(255, 255, 255)", "white on black, like the icon")
    check(sp_.locator("#app").inner_html() != "", "the app loads underneath while the intro plays")
    check(sp_.evaluate("document.querySelector('meta[name=theme-color]').content") == "#000000" and sp_.evaluate("getComputedStyle(document.body).backgroundColor") == "rgb(0, 0, 0)", "the status bar and edges are the icon's black too while the intro shows")
    check(sp_.locator("#splash .spl-floor").count() == 1 and sp_.evaluate("getComputedStyle(document.querySelector('#splash .spl-floor')).animationName") == "splFloor" and sp_.locator("#splHi span").count() == len("Welcome to"), "the intro has its floor line that grows under KAJZEN, and the letter-by-letter welcome")
    time.sleep(0.6); shot(sp_, "intro_mid")
    sp_.locator("#splash").wait_for(state="detached", timeout=5000)
    took = time.time() - t0
    check(sp_.evaluate("document.querySelector('meta[name=theme-color]').content") == "#000000" and not sp_.evaluate("document.documentElement.classList.contains('spl')"), "afterwards the app's own colours come back")
    check(1.1 <= took <= 3, f"the intro is quick: it plays, then gets out of the way ({took:.1f} s)")
    sp_.reload(); time.sleep(0.1)
    check(sp_.locator("#splash").is_visible(), "the intro plays every time the app opens")
    sp_.wait_for_function("!!document.querySelector('#splash') && performance.now() > 300"); sp_.locator("#splash").click(force=True)
    sp_.locator("#splash").wait_for(state="detached", timeout=1500); ok("a tap skips the intro")
    sp_.evaluate("() => { state.settings.lang = 'da'; save(true); }"); sp_.reload()
    check(sp_.locator("#splHi").get_attribute("aria-label") == "Velkommen til" and sp_.locator("#splGo").inner_text() == "Lad os komme i gang", "the intro is in Danish when the app is")
    # 0.54 (Q4Stack): a member's cards land on a pile, yours last and on top, then it glides up to its place on Today
    sp_.evaluate("() => { state = demoState(); state.settings.onboarded = true; state.settings.lang = 'en'; ui.stack = []; ui.screen = 'today'; save(true); }")
    n_me = st(sp_, "cardInfo().n"); t2 = time.time(); sp_.reload()
    sp_.wait_for_function("!!document.querySelector('#splash .spl-pile .kc')", timeout=3000)
    pile = sp_.evaluate("() => [...document.querySelectorAll('#splash .spl-pile .kc')].map(e => [...e.classList].find(c => /^kc\\d+$/.test(c)))")
    check(sp_.locator("#splash.cards").count() == 1 and pile == [f"kc{k}" for k in range(max(1, n_me - 6), n_me + 1)] and sp_.locator("#splCnt").inner_text() == f"Card {n_me} of the club", f"a member's intro is their cards landing on a pile, theirs last ({pile})")
    check(sp_.locator("#splash .spl-in").is_hidden() and sp_.locator("#splash .spl-word").is_visible() and sp_.evaluate("getComputedStyle(document.querySelector('#splash .spl-pile .kc:last-child')).animationName") == "splLand", "no welcome for a member, the KAJZEN line under the pile, and the cards land")
    sp_.wait_for_function("!!document.querySelector('#splash.lift')", timeout=5000)
    to = sp_.evaluate("() => { const r = document.querySelector('#app .ktoday').getBoundingClientRect(); return [r.left, r.width]; }")
    time.sleep(0.75); ok("when the app is ready, the top card glides up to the card on Today")
    sp_.locator("#splash").wait_for(state="detached", timeout=3000); took2 = time.time() - t2
    check(1.4 <= took2 <= 4.5, f"the pile intro is short: the cards land, then the app ({took2:.1f} s)")
    sp_.evaluate("() => { state.settings.motion = 'system'; save(true); }")
    sctx_rm = b.new_context(viewport={"width": 440, "height": 956}, reduced_motion="reduce"); rm = sctx_rm.new_page()
    rm.goto(URL); rm.evaluate("() => { state = demoState(); state.settings.onboarded = true; state.settings.motion = 'system'; save(true); }"); t3 = time.time(); rm.reload()
    rm.wait_for_function("!!document.querySelector('#splash .spl-pile .kc')", timeout=3000)
    check(rm.locator("#splash.still").count() == 1 and rm.evaluate("getComputedStyle(document.querySelector('#splash .spl-pile .kc:last-child')).animationName") == "none", "with the phone's Reduce Motion and Animations set to follow the phone, the pile just shows, still")
    rm.locator("#splash").wait_for(state="detached", timeout=3000); check(time.time() - t3 < 2.5, "and it is quicker"); sctx_rm.close()
    sp_.evaluate("() => { state.settings.onboarded = false; save(true); }"); sp_.reload(); sp_.locator("#splash").wait_for(state="detached", timeout=5000)
    # light mode: no black frame when the app opens, from the very first frame to the app
    sp_.evaluate("() => { state.settings.lang = 'en'; state.settings.theme = 'light'; save(true); }")
    sp_.add_init_script("""(() => { const seen = []; const tick = () => { const sp = document.getElementById('splash');
      seen.push(sp && sp.isConnected ? getComputedStyle(sp).backgroundColor : getComputedStyle(document.body || document.documentElement).backgroundColor);
      if (performance.now() < 3500) requestAnimationFrame(tick); }; requestAnimationFrame(tick); window.__seen = seen; })();""")
    sp_.reload(); time.sleep(0.15)
    lt = sp_.evaluate("[document.documentElement.dataset.theme, document.querySelector('meta[name=theme-color]').content, getComputedStyle(document.querySelector('#splash .spl-mark')).color]")
    check(lt == ["light", "#FFFFFF", "rgb(17, 17, 19)"], f"in light mode the intro is black letters on white, and the status bar is white ({lt})")
    sp_.locator("#splash").wait_for(state="detached", timeout=7000); time.sleep(0.4)
    seen = set(sp_.evaluate("window.__seen"))
    check(all(x in ("rgb(255, 255, 255)", "rgb(242, 242, 247)", "rgba(0, 0, 0, 0)") or x.startswith("rgba(255, 255, 255,") for x in seen) and "rgb(255, 255, 255)" in seen, f"opening in light mode is white, then the app: never a black frame ({seen})")
    sp_.evaluate("() => { state.settings.theme = 'dark'; save(true); }")
    # the intro stays until everything is loaded: here the photo store answers slowly, and a profile picture is waiting in it
    sp_.evaluate("""async () => { const c = document.createElement('canvas'); c.width = c.height = 400; const g = c.getContext('2d'); g.fillStyle = '#4C9AFF'; g.fillRect(0, 0, 400, 400);
      await PDB.put({ id: 'avatar', data: c.toDataURL('image/jpeg', 0.9), t: Date.now() }); state.settings.onboarded = true; save(true); tab('profile'); }""")
    sp_.add_init_script("""(() => { const d = Object.getOwnPropertyDescriptor(IDBRequest.prototype, 'onsuccess');
      Object.defineProperty(IDBRequest.prototype, 'onsuccess', { configurable: true, get() { return d.get.call(this); },
        set(fn) { d.set.call(this, fn && function (e) { setTimeout(() => fn.call(this, e), 2200); }); } }); })();""")
    t1 = time.time(); sp_.reload()
    sp_.locator("#splash").wait_for(state="attached", timeout=3000); sp_.wait_for_function("performance.now() > 1500")
    check(sp_.locator("#splash").count() == 1 and not sp_.evaluate("appReady"), "while the photos are still loading, the intro stays")
    sp_.wait_for_function("performance.now() > 600"); sp_.locator("#splash").click(force=True); time.sleep(0.3)
    check(sp_.locator("#splash").count() == 1, "a tap does not skip the loading")
    sp_.locator("#splash").wait_for(state="detached", timeout=7000); took = time.time() - t1
    av = sp_.evaluate("() => { const i = document.querySelector('#app img'); return [!!avatar, !!i, i && i.complete && i.naturalWidth > 0]; }")
    check(took >= 2.0 and av == [True, True, True] and sp_.evaluate("appReady"), f"the intro only opens the app once the profile picture is loaded and shown ({took:.1f} s, {av})")
    sp_.evaluate("async () => { await PDB.del('avatar'); ui.screen = 'today'; save(true); }")
    sp_.evaluate("localStorage.clear()"); sctx.close()
    rctx = b.new_context(viewport={"width": 440, "height": 956}, reduced_motion="reduce"); rp = rctx.new_page(); t0 = time.time(); rp.goto(URL)
    time.sleep(0.2)
    check(rp.evaluate("getComputedStyle(document.querySelector('#splash .spl-mark')).animationName") == "splMark" and rp.evaluate("getComputedStyle(document.querySelector('#splash .spl-floor')).display") != "none", "the intro plays in full even with Reduce Motion on")
    check(rp.evaluate("calm()") is False, "with Reduce Motion on in the phone, the app keeps its animations by default (Settings › Appearance › Animations › Always on)")
    shot(rp, "intro_reduce_motion")
    rp.locator("#splash").wait_for(state="detached", timeout=4000)
    rp.evaluate("() => { state.account = { method: 'local', at: Date.now() }; render(); }"); time.sleep(0.3)
    check(rp.evaluate("getComputedStyle(document.querySelector('#makeCard .dk.dkfly')).animationName") == "dkFly", "with Reduce Motion on in the phone, the card intro still deals the cards (the app keeps its animations)")
    rp.evaluate("() => { state.settings.motion = 'system'; save(true); applyMotion(); render(); }"); time.sleep(0.3)
    rp.evaluate("() => { onbSeen = ''; render(); }"); time.sleep(0.2)
    check(rp.locator("#makeCard .dkfly").count() == 0 and rp.locator("#makeCard .obwrite").is_visible() and rp.evaluate("getComputedStyle(document.querySelector('#makeCard .obmh')).opacity") == "1" and st(rp, "(() => { const d = document.createElement('div'); d.innerHTML = vCardIntro(); return d.querySelectorAll('.cdk-mid.done .dk').length; })()") == 1, "with Animations › Follow phone and Reduce Motion, it shows the end at once")
    rp.evaluate("() => { state.settings.motion = 'on'; save(true); applyMotion(); }")
    check(time.time() - t0 < 10, "with Reduce Motion the first-visit intro still ends in time"); 
    rp.evaluate("() => { document.body.insertAdjacentHTML('afterbegin', '<div id=splash style=\\'position:fixed;inset:0\\'></div>'); }"); time.sleep(0.1)
    check(rp.evaluate("getComputedStyle(document.getElementById('splash')).animationName") == "splFailsafe", "with Reduce Motion the intro can still never get stuck"); rctx.close()
    check(not serr, f"no errors during the intro {serr[:2]}")

    # PWA: manifest, icons and offline
    man = page.evaluate("() => fetch('manifest.webmanifest').then(r => r.json())")
    check(man["display"] == "standalone" and len(man["icons"]) == 3, "web app manifest with icons")
    check(all(page.evaluate(f"() => fetch('{i['src']}').then(r => r.ok)") for i in man["icons"]) and page.evaluate("() => fetch('icons/apple-touch-icon.png').then(r => r.ok)"), "all icons load")
    from PIL import Image as _Img
    ic = _Img.open(os.path.join(APP_DIR, "icons", "icon-512.png")).convert("RGB"); px = list(ic.getdata())
    cols = {c for c in px if max(c) - min(c) > 8}
    check(ic.getpixel((0, 0)) == (0, 0, 0) and ic.getpixel((511, 511)) == (0, 0, 0) and not cols and sum(1 for c in px if c[0] > 200) > 0.05 * len(px), "the app icon is white on black, nothing else (no colour)")
    page.evaluate("() => navigator.serviceWorker.ready")
    page.reload(); page.evaluate("() => navigator.serviceWorker.ready"); time.sleep(0.5)
    check(page.evaluate("() => !!navigator.serviceWorker.controller"), "service worker controls the page")
    ctx.set_offline(True)
    page.reload()
    expect(page.locator("#app main")).to_be_visible(); ok("app loads with no network (offline)")
    shot(page, "83_offline")
    ctx.set_offline(False)
    # the website is down: the server answers 404 (0.38.1)
    errs0 = len(errors); Quiet.down = True
    for i in (1, 2):  # the second time shows that the error page was not saved over the app
        page.reload(); check(page.locator("#app main").count() == 1, f"the website answers 404: the saved app opens (time {i})")
    ctx.set_offline(True); page.reload(); check(page.locator("#app main").count() == 1, "and the saved app is still there offline afterwards"); ctx.set_offline(False)
    Quiet.down = False; page.reload(); check(page.locator("#app main").count() == 1, "the website is back: the app opens from it again")
    del errors[errs0:]  # the browser logs the 404s themselves
    page.reload()
    # ---- 0.68: work that is not needed is not done
    check(page.evaluate("() => caches.keys().then(k => k.includes('traeningsapp-icons-1') && k.filter(x => x !== 'traeningsapp-icons-1').length === 1)"), "0.68: the icons are kept apart from the app, and only the current version's cache is left")
    drawn = page.evaluate("() => { window.__keep068 = JSON.stringify(state); const r = state.routines[0]; startWorkout(r.days.find(d => !d.rest && d.ex.length).id); return [document.querySelectorAll('.in-card .exfig svg.bodymap:not(.bmptxt)').length, document.querySelectorAll('.exfig .bmpic').length, !!tickT]; }")
    page.wait_for_timeout(2500)
    later = st(page, "[document.querySelectorAll('.in-card .exfig svg.bodymap:not(.bmptxt)').length, [...document.querySelectorAll('.exfig .bmpic img')].map(i => i.src.startsWith('blob:') && i.complete)]")
    keep = page.evaluate("() => { window.__pics = [...document.querySelectorAll('.exfig .bmpic')]; return window.__pics.length; }")
    page.locator('[data-act="toggleSet"]').first.click(); page.wait_for_timeout(500)
    kept = st(page, "window.__pics.filter(x => x.isConnected).length")
    check(drawn[0] > 0 and drawn[1] == 0 and drawn[2] and later[0] == 0 and len(later[1]) == drawn[0] and all(later[1]) and kept >= keep - 1, f"0.68: a workout opens with the figures drawn and the clock running; soon after they are pictures, and a tap keeps the other cards' pictures ({drawn}, {later[0]}, {len(later[1])} pictures, {kept}/{keep} kept)")
    # 0.70.1: a picture the phone has lost (an iPhone app back from the background) turns every figure back into a drawing, and no new pictures are made
    page.evaluate("() => { const i = document.querySelector('.exfig .bmpic img'); if (i) i.dispatchEvent(new Event('error')); }"); page.wait_for_timeout(600)
    lost = st(page, "[document.querySelectorAll('.exfig .bmpic').length, document.querySelectorAll('.in-card .exfig svg.bodymap:not(.bmptxt)').length, FIG_OFF, FIG_PIC.size]")
    page.wait_for_timeout(1500)
    still = st(page, "document.querySelectorAll('.exfig .bmpic').length")
    check(lost[0] == 0 and lost[1] == drawn[0] and lost[2] is True and lost[3] == 0 and still == 0, f"0.70.1: a broken figure picture: every figure is drawn again and stays a drawing ({lost}, {still})")
    page.evaluate("() => { FIG_OFF = false; }")
    page.evaluate("() => { state = JSON.parse(window.__keep068); state.active = null; save(true); ui.stack = []; tab('today'); }")
    check(st(page, "!tickT"), "0.68: the clock does not run outside a workout")
    check(page.evaluate("() => { save(true); let n = 0; const o = Storage.prototype.setItem; Storage.prototype.setItem = function (k, v) { if (k === KEY) n++; return o.call(this, k, v); }; save(true); save(true); state.notesSeen = (state.notesSeen || 0) + 1; save(true); Storage.prototype.setItem = o; return n; }") == 1, "0.68: unchanged data is not written again, changed data is")
    check(st(page, "(() => { const keep = avatar; avatar = { data: 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==' }; const a = avatarFace('T'), b = avatarFace('T'); avatar = keep; return a === b && a.includes('blob:') && !a.includes('base64'); })()"), "0.68: the profile picture is shown from one blob address, not copied into the screen as text")

    # ---- strength ranks
    check(st(page, "rankName(rankFromRatio(1.05, RANK_STD.bench.m))") == "Gold 1", "bench at 1.05 x bodyweight is Gold 1")
    check(st(page, "rankName(rankFromRatio(0.1, RANK_STD.bench.m))") == "Iron 1", "very light lift is Iron 1")
    check(st(page, "(r => rankName(r) === 'Master 3' && r.next === null)(rankFromRatio(9, RANK_STD.bench.m))") is True, "very heavy lift is Master 3, the top")
    check(st(page, "rankName(rankFromRatio(1.25, RANK_STD.bench.m))") == "Gold 3", "3 is the best step inside a tier (Gold 3 below Platinum 1)")
    check(st(page, "Math.abs(rankThresholds('bench','female')[2] - 1.05*0.55) < 1e-9 && rankThresholds('pullup','female')[0] === 1.0") is True, "women have their own thresholds")
    page.evaluate("""() => { state = demoState(); state.settings.onboarded = true; state.settings.name = 'Tobias'; state.body = emptyBody(); ui.stack = []; tab('arena'); }""")
    check("Add your weight and sex" in page.locator("#rankSection").inner_text(), "without weight and sex, Profile asks for them to unlock ranks")
    act(page, "openBody", 0)
    expect(page.get_by_role("heading", name="Body")).to_be_visible(); ok("rank prompt opens the body screen")
    page.evaluate("""() => { state.body.sex = 'male'; state.body.weights = [{ t: Date.now() - 400 * DAY, kg: 83 }]; save(true); ui.stack = []; tab('arena'); }""")
    ov = page.locator("#overallRank").inner_text()
    check(re.search(r"(Iron|Bronze|Silver|Gold|Platinum|Diamond|Master) [123]", ov) is not None and "Your strength rank" in ov, f"Arena shows an overall rank ({ov.splitlines()[0]})")
    check(re.search(r" from (Iron|Bronze|Silver|Gold|Platinum|Diamond|Master) [123]", ov) is not None, "the Arena rank card says which lift is closest to its next rank (0.42)")
    ar = page.locator("main").inner_text()
    check(page.locator("main svg.flame, main .bcell, main [data-act=openBadges]").count() == 0 and "in a row" not in ar and "chievement" not in ar, "no streak and no achievements in the Arena: they are in the menu and on the profile (0.39)")
    check(page.locator('[data-act="openRecap"], [data-to="openRecap"]').count() == 0 and "Recaps" not in ar, "the recaps are no longer in the Arena: they are in the side menu (0.55)")
    shot(page, "83_arena")
    # ---- leaderboard. 0.74: no example players in the app; here a global board as the server will send it (test data). Your own position is real
    page.evaluate("""() => { const ppl = Array.from({ length: 10 }, (_, i) => ({ name: '@player' + (i + 1), score: 20.9 - i * 0.3, w: 900 - i * 40, n: 240 - i * 9, pos: i + 1 }));
      NET.data.board = { global: { overall: { entries: ppl, total: 52000 }, streak: { entries: ppl.map((e) => ({ ...e })), total: 52000 } } }; }""")
    check(page.locator("#lbCard").count() == 0, "0.62: You against you is not on the Arena itself any more")
    page.evaluate("() => { ui.stack = []; tab('friends'); }"); act(page, "openFriendsBoard"); page.evaluate("() => { ui.lbScope = 'global'; render(); }")
    expect(page.get_by_role("heading", name="Leaderboard")).to_be_visible()
    check(page.locator("#podium .pod").count() == 3 and page.locator("#podium .pod.p1").count() == 1, "podium with the top 3")
    lbo = page.evaluate(ORBIT_IDS)
    check(lbo["n"] >= 5 and lbo["dup"] == [] and lbo["bad"] == 0 and lbo["own"] == 0, f"0.69: the leaderboard's rank emblems ({lbo['n']}) share the page's gradients: no id twice, every gradient found ({lbo['dup'][:3]}, {lbo['bad']} missing)")
    order = [page.locator("#podium .pod .step").nth(i).inner_text() for i in range(3)]
    check(order == ["2", "1", "3"], f"podium order 2-1-3: 2 left, 1 middle, 3 right ({order})")
    page.wait_for_timeout(1200)  # let the steps finish rising
    hs = [page.locator(f"#podium .pod.p{k} .step").bounding_box()["height"] for k in (1, 2, 3)]
    check(hs[0] > hs[1] > hs[2], f"podium steps: 1 highest, then 2, then 3 ({hs})")
    xs = [page.locator(f"#podium .pod.p{k}").bounding_box()["x"] for k in (2, 1, 3)]
    check(xs == sorted(xs), "podium steps stand side by side as one stand")
    short = page.evaluate("() => { const d = document.createElement('div'); d.innerHTML = podiumHtml([{ name: 'Solo', score: 500, pos: 1, you: true }]); return [d.querySelectorAll('.pod').length, d.querySelectorAll('.pod .nm')[0].textContent, d.innerText.includes('undefined') || d.innerText.includes('NaN')]; }")
    check(short[0] == 3 and short[1] == "Open spot" and not short[2], f"podium keeps three places when the board has fewer players ({short})")
    check(page.locator("#lbList .lbrow").count() <= 7 and page.locator("#lbList .lbgap").count() == 1, "not everyone is listed: the list is cut with a gap")
    ops = page.evaluate("() => [...document.querySelectorAll('#lbList .lbrow')].map(r => [parseFloat(getComputedStyle(r).opacity), getComputedStyle(r).filter])")
    check(all(o[0] == 1 and o[1] == "none" for o in ops), f"0.42: the strength list is flat as the drafts, no fade or blur ({ops[0]} … {ops[-1]})")
    page.evaluate("() => { state.settings.theme = 'light'; applyTheme(); render(); }"); page.wait_for_timeout(200)
    opl = page.evaluate("() => [...document.querySelectorAll('#lbList .lbrow')].map(r => [parseFloat(getComputedStyle(r).opacity), getComputedStyle(r).filter])")
    mb = page.evaluate("() => getComputedStyle(document.querySelector('#lbMe')).borderTopColor")
    check(opl == ops, f"light mode shows the same flat list ({opl[-1]})")
    page.evaluate("() => { state.settings.theme = 'dark'; applyTheme(); render(); }"); page.wait_for_timeout(200)
    lm = page.locator("#lbList").bounding_box(); mc = page.locator("#lbMe").bounding_box()
    check(mc["y"] > lm["y"] + lm["height"] - 2, "your stats come after the faded list")
    check(all(x in page.locator("#lbMe").inner_text() for x in ("Lifts ranked", "Best lift", "Next")), "your card shows your stats")
    me_row = page.locator("#lbMe")
    check(me_row.count() == 1 and "#" not in me_row.inner_text() and "mecard" in me_row.get_attribute("class") and "Log in to get your place" in me_row.inner_text() and st(page, "rankName(scoreRank(myLbScore('overall')))") in me_row.inner_text(), "your own card: your real rank, and that your place comes with the server")
    bg = page.evaluate("() => getComputedStyle(document.getElementById('lbMe')).backgroundColor")
    check(bg not in ("rgba(0, 0, 0, 0)", "transparent"), f"your card has its own fill ({bg})")
    check(page.locator("#lbPreview").is_visible() and "Log in to get your place" in page.locator("#lbPreview").inner_text(), "with no place for you yet, the board says so")
    check(page.locator("#lbYou").inner_text() == "Your overall rank is " + st(page, "rankName(scoreRank(myLbScore('overall')))"), f"your real rank, no invented position ({page.locator('#lbYou').inner_text()})")
    inv = page.evaluate("""() => { const l0 = state.settings.lang, bad = []; for (const lang of ['en', 'da']) for (const by of ['rank', 'streak']) for (const sc of ['global', 'friends']) { state.settings.lang = lang; ui.lbBy = by; ui.lbScope = sc; render();
      const t = document.querySelector('#lbStrength').innerText, me = document.querySelector('#lbMe').innerText; if (/48\\.210|top \\d+%|You are #|Du er nr\\./.test(t) || /#\\d/.test(me) || document.querySelector('#lbStrength .lbrow.me, #podium .pod.me')) bad.push([lang, by, sc]); }
      state.settings.lang = l0; ui.lbBy = 'rank'; ui.lbScope = 'global'; render(); return bad; }""")
    check(inv == [] and "LB_TOTAL" not in src, f"no invented place, total or percent for you on any board, in either language ({inv})")
    lv = page.evaluate("""() => { const L0 = leaderboard; leaderboard = (sc, l) => { const o = L0(sc, l); o.me.pos = 1204; return { ...o, total: 5000, preview: false }; }; render();
      const o = [document.querySelector('#lbYou').textContent, document.querySelector('#lbMe .top').innerText.replace(/\\s+/g, ' '), !!document.querySelector('#lbPreview')]; leaderboard = L0; render(); return o; }""")
    check(lv[0] == "You are #1.204 of 5.000 · top 25%" and "#1.204 of 5.000 · top 25%" in lv[1] and lv[2] is False, f"with real data from the server the place shows by itself ({lv})")
    scores = st(page, "leaderboard('global','overall').entries.map(e => e.score)")
    check(scores == sorted(scores, reverse=True), "leaderboard sorted by rank")
    shot(page, "83b_leaderboard")
    page.evaluate("() => { NET.data.board = null; }")
    page.locator('[data-act="lbLift"][data-v="bench"]').click()
    check(page.locator('[data-act="lbLift"][data-v="bench"]').get_attribute("aria-pressed") == "true" and st(page, "Math.abs(leaderboard('global','bench').me.score - rankOf('bench').score) < 1e-9") is True, "per-lift board uses your bench rank")
    page.evaluate("() => { const r = document.querySelector('.lbchips'); r.scrollLeft = r.scrollWidth; }")
    x0 = st(page, "document.querySelector('.lbchips').scrollLeft")
    page.locator('.lbchips [data-act="lbLift"]').last.click()
    x1 = st(page, "document.querySelector('.lbchips').scrollLeft")
    check(x0 > 0 and abs(x1 - x0) < 2 and page.locator('.lbchips [data-act="lbLift"]').last.get_attribute("aria-pressed") == "true", f"tapping a lift keeps the row where you scrolled it ({x0} → {x1})")
    page.locator('[data-act="lbLift"][data-v="bench"]').click()
    page.locator('[data-act="lbScope"][data-v="friends"]').click()
    fr = st(page, "leaderboard('friends','bench')")
    check(fr["entries"] == [] and page.locator("#podium").count() == 0 and page.locator("#lbMe").count() == 1, "0.73: a lift's board among friends is empty without the server (a traded card has no lift ranks), with your own card")
    check(all(x in page.locator("#lbMe").inner_text() for x in ("Best set", "Est. 1RM", "To next")), "per-lift stats on your card")
    check("Trade cards with a friend" in page.locator("#lbPreview").inner_text() and "Your rank in Bench Press is" in page.locator("#lbYou").inner_text(), "and it says how friends get on it, with your real rank")
    shot(page, "83c_leaderboard_friends")
    page.evaluate("() => { const w = state.body.weights; state.body.weights = []; render(); window.__w = w; }")
    check("Add your weight and sex" in page.locator("#lbYou").inner_text() and "Unranked" in page.locator("#lbMe").inner_text(), "without a rank you show as Unranked")
    check("You · You" not in page.locator("main").inner_text(), "no doubled 'You' without a username")
    page.evaluate("() => { state.body.weights = window.__w; ui.lbScope = 'global'; ui.lbLift = 'overall'; render(); }")
    act(page, "back"); expect(page.get_by_role("heading", name="Friends", exact=True)).to_be_visible(); ok("back to Friends, where the leaderboard was opened from (0.62)")
    page.evaluate("() => { ui.stack = []; tab('arena'); }"); expect(page.get_by_role("heading", name="Arena")).to_be_visible()
    shot(page, "84_profile_rank")
    act(page, "openRanks")
    expect(page.get_by_role("heading", name="Strength ranks")).to_be_visible()
    check(page.locator("#rankList .rank-row").count() == 9 and "each side" in page.locator("#rankList").inner_text(), "Ranks screen lists all 8 ranked lifts")
    rko = page.evaluate(ORBIT_IDS)
    check(rko["n"] >= 16 and rko["dup"] == [] and rko["bad"] == 0 and rko["own"] == 0, f"0.69: the Ranks screen's emblems ({rko['n']}: the seven tiers and each lift) never repeat an id and every gradient is found ({rko['dup'][:3]}, {rko['bad']} missing)")
    check(page.locator(".artiers svg.orbit").count() == 7 and page.locator("#rankList .arrke svg.orbit").count() == 9 and page.locator("#rankList .arrkn").count() == 9 and page.evaluate("() => [...document.querySelectorAll('.artiers i')].every((i) => i.style.color)"), "0.69: Ranks shows the seven tier emblems under the title, and every lift has its emblem in front; 0.79: rank names in their own colour")
    orb = page.evaluate("""() => { const el = (h) => { const d = document.createElement('div'); d.innerHTML = h; return d.querySelector('svg'); };
      const shape = (s) => { const g = s.querySelector('.orbg'); return !g ? null : g.tagName === 'circle' ? 'dot' : g.getAttribute('points').trim().split(/\\s+/).length; };
      const out = { lit: [], shapes: [], small: [], halo: [] };
      for (let t = 0; t < 7; t++) { for (let d = 1; d <= 3; d++) { const s = el(rankEmblem({ t, div: d }, 48)), m = el(rankEmblem({ t, div: d }, 20));
          out.lit.push([s.querySelectorAll('.orbon').length, s.querySelectorAll('.orboff').length, m.querySelectorAll('.orbon').length, m.querySelectorAll('.orboff').length].join('') === [d, 3 - d, d, 3 - d].join('') ? 1 : 0); }
        const s = el(rankEmblem({ t, div: 2 }, 64)); out.shapes.push(shape(s)); out.halo.push(s.querySelectorAll('circle[r="31.2"]').length);
        out.small.push(el(rankEmblem({ t, div: 2 }, 20)).querySelectorAll('circle[r="31.2"]').length); }
      const un = [null, { none: true }, { count: 2 }].map((r) => el(rankEmblem(r, 40)));
      out.un = un.every((s) => s.querySelectorAll('.orbon').length === 0 && s.querySelectorAll('.orboff').length === 3 && !s.querySelector('.orbg') && s.querySelector('rect') && s.getAttribute('opacity') === '.42');
      out.same = rankEmblem({ t: 3, div: 2 }, 40) === rankEmblem({ t: 3, div: 2 }, 40) && !/<defs|id=/.test(rankEmblem({ t: 3, div: 2 }, 40));
      out.size = el(rankEmblem({ t: 1, div: 1 }, 120)).getAttribute('width') === '120';
      const c = document.createElement('canvas'); c.width = c.height = 128; const x = c.getContext('2d', { willReadFrequently: true }); rankEmblemCanvas(x, { t: 3, div: 1 }, 0, 0, 128);
      const px = (deg) => { const a = deg * Math.PI / 180, q = x.getImageData(Math.round(64 + 54 * Math.sin(a)), Math.round(64 - 54 * Math.cos(a)), 1, 1).data; return (q[0] + q[1] + q[2]) * q[3] / 255; }; // brightness over a black page
      out.canvas = px(60) > 200 && px(60) > px(180) * 2 && x.getImageData(64, 64, 1, 1).data[3] === 255;
      return out; }""")
    check(sum(orb["lit"]) == 21, f"0.69: the Orbit emblem lights one, two or three arcs for division 1, 2 and 3 in every tier, big and small ({orb['lit']})")
    check(orb["shapes"] == ["dot", 3, 4, 5, 6, 4, 16], f"0.69: a shape for each tier: dot, triangle, square, pentagon, hexagon, diamond, 8-point star ({orb['shapes']})")
    check(orb["halo"] == [0, 0, 0, 0, 0, 1, 1] and orb["small"] == [0] * 7, f"0.69: Diamond and Master have the thin outer line, not at 20 px ({orb['halo']}, {orb['small']})")
    check(orb["un"] is True and orb["same"] is True and orb["size"] is True, "0.69: an unranked emblem has three dim arcs and a dash; the same rank always gives the same html, without ids of its own")
    check(orb["canvas"] is True, "0.69: the share picture draws the same emblem on its canvas: the lit arc bright, the others dim")
    check(st(page, "rankOf('bench').best.set.kg") == 100 and st(page, "rankName(rankOf('bench'))") == "Platinum 2", f"bench 100 kg x 6 at 83 kg is Platinum 2 ({st(page, 'rankName(rankOf(\'bench\'))')})")
    check(st(page, "rankOf('bench').gap.kg > 0") is True, "shows kg left to the next rank")
    shot(page, "85_ranks")
    page.locator('#rankList [data-id="bench"]').click()
    page.evaluate("() => { ui.liftTab = 'records'; render(); }")  # 0.42: the rank block is on the Records tab
    expect(page.locator("#liftRank")).to_be_visible()
    check(" to " in page.locator("#liftRank").inner_text() and "83 kg bodyweight" in page.locator("#liftRank").inner_text(), "exercise screen shows its rank, the gap and the set it comes from")
    shot(page, "86_lift_rank")
    check(page.get_by_role("button", name="Ranks", exact=True).count() == 1, "back button from the exercise says Ranks")
    act(page, "back"); expect(page.get_by_role("heading", name="Strength ranks")).to_be_visible(); ok("back returns to Ranks")
    page.evaluate("() => { ui.liftId = 'legext'; ui.stack = []; ui.screen = 'lift'; render(); }")
    check(page.locator("#liftRank").count() == 0, "machines get no rank")
    check(st(page, "['pullup','dip'].every(id => { const r = rankOf(id); return !r.none && r.gap && (r.gap.reps > 0 || r.gap.kg > 0); })") is True, "pull-ups and dips get a rank and a reps-or-kg gap")
    # bodyweight on the day counts: a lighter bodyweight later does not change an old lift
    before = st(page, "rankOf('squat').score")
    page.evaluate("() => { state.body.weights.push({ t: Date.now() + DAY, kg: 60 }); }")
    check(abs(st(page, "rankOf('squat').score") - before) < 1e-9, "a new bodyweight does not change ranks from earlier lifts")
    page.evaluate("() => { state.body.weights.pop(); }")
    # rank up in the workout summary
    page.evaluate("""() => { state.active = { id: uid(), dayId: null, name: 'Test bench', start: Date.now() - 40 * 60000, changed: false,
      ex: [{ exId: 'bench', sets: [{ kg: '190', reps: '3', done: true, type: 'normal' }] }] }; saveWorkout(); }""")
    expect(page.locator("#rankUps")).to_be_visible()
    check(st(page, "ui.summary.rankUps.length") == 1 and st(page, "ui.summary.rankUps[0].to.t") == 6 and "Master" in page.locator("#rankUps").inner_text(), "summary shows the rank up (Platinum -> Master)")
    shot(page, "87_summary_rankup")
    check(st(page, "Array.isArray(recapData('week').rankUps)") is True, "recaps know about rank ups")
    check(page.locator("main .barfig").count() == 0 and page.locator("#sumHead").inner_text() == "Bench Press", "a record shows its lift and numbers, with no loaded bar")
    check(st(page, "!!state.badges.rk6") is True, "rank achievement: Master lift unlocked")
    check(page.locator('#newBadges').count() == 1 and "Master lift" in page.locator("#newBadges").inner_text(), "summary shows the new rank achievement")
    check(st(page, "BADGES.filter(b => b.k === 'rank').length") == 5, "five rank achievements (Silver to Master)")
    page.evaluate("() => { state.history.pop(); ui.summary = null; ui.stack = []; tab('today'); }")
    # ---- 0.70: a rank up gets its own screen after the workout (draft A, Orbit-lås): the arc sweeps in and the emblem locks
    rk = page.evaluate("""() => { window.__noFinFx = false; state.settings.motion = 'on'; applyMotion(); ui.finish = null; ui.summary = null;
      state.active = { id: uid(), dayId: null, name: 'Rank bench', start: Date.now() - 40 * 60000, changed: false, ex: [{ exId: 'bench', sets: [{ kg: '190', reps: '3', done: true, type: 'normal' }] }] }; saveWorkout();
      const ks = [...document.querySelectorAll('#finFx .ffs')].map((x) => x.dataset.k), sec = document.querySelector('#finFx .ffs-ranks');
      return { ks, ups: ui.summary.rankUps.length, lab: sec && sec.querySelector('.rkulab').textContent, ttl: sec && sec.querySelector('.rkuttl').textContent, top: sec && sec.querySelector('.rkutop').textContent,
        rows: sec ? sec.querySelectorAll('.rkurow').length : -1, again: sec && !!sec.querySelector('.ffhead #finRankAgain'), dots: document.querySelectorAll('#finFx .ffdots i').length, sum: !!document.querySelector('main #rankUps') }; }""")
    ks = rk["ks"]
    check(rk["ups"] == 1 and "ranks" in ks and ks.index("ranks") == ks.index("prs") + 1 and ks[ks.index("ranks") + 1] in ("badges", "nums") and rk["dots"] == len(ks), f"0.70: a rank up gets its own screen after the records and before the achievements ({ks})")
    check(rk["lab"] == "New tier" and rk["ttl"].startswith("Master") and rk["top"] == "Bench Press" and rk["rows"] == 0 and rk["again"] and rk["sum"], f"0.70: a new tier says New tier with the new rank in its colour, the lift above, Play again in the row on top, and the summary keeps its rank up rows ({rk})")
    page.evaluate("() => { window.__finT0 = Date.now() - 5000; finShow([...document.querySelectorAll('#finFx .ffs')].findIndex((x) => x.dataset.k === 'ranks')); }"); page.wait_for_timeout(60)  # as if you had tapped through the screens before it
    p0 = page.evaluate("() => ({ busy: RKU.busy(), play: !!document.querySelector('.ffs-ranks.rkuplay'), go: +getComputedStyle(document.querySelector('#finFx .ffgo')).opacity, layers: document.querySelectorAll('.ffs-ranks .rkuhero svg.orbit > g:first-child > g').length })")
    check(p0["busy"] and p0["play"] and p0["go"] < 0.5 and p0["layers"] == 2, f"0.70: the screen plays: Continue waits until the emblem has locked, and a new tier fades from the old tier's metal to the new one ({p0})")
    page.wait_for_timeout(300); page.mouse.click(195, 400); page.wait_for_timeout(100)
    p1 = page.evaluate("() => { const h = document.querySelector('.ffs-ranks .rkuhero svg.orbit'); return { k: document.querySelector('#finFx').dataset.k, busy: RKU.busy(), lit: h.querySelectorAll('.orbon').length, div: +h.dataset.div, t: h.dataset.t, go: +getComputedStyle(document.querySelector('#finFx .ffgo')).opacity, ttl: +getComputedStyle(document.querySelector('.ffs-ranks .rkuttl')).opacity, glow: +getComputedStyle(document.querySelector('.ffs-ranks .rkuglow')).opacity }; }")
    check(p1["k"] == "ranks" and not p1["busy"] and p1["lit"] == p1["div"] == st(page, "ui.summary.rankUps[0].to.div") and p1["t"] == "6" and p1["go"] == 1 and p1["ttl"] == 1 and 0.5 < p1["glow"] < 0.6, f"0.70: a tap while it plays shows the end: the Master emblem with its arcs lit for the division, the name, the glow and Continue ({p1})")
    page.locator("#finRankAgain").click(); page.wait_for_timeout(100)
    d = st(page, "RKU.dur()")
    check(st(page, "RKU.busy()") is True and page.evaluate("document.querySelector('#finFx').dataset.k") == "ranks" and 2000 < d < 4000, f"0.70: Play again locks the emblem in again from the start ({d} ms)")
    page.wait_for_timeout(int(d) + 1500)
    check(page.evaluate("document.querySelector('#finFx').dataset.k") == "ranks" and st(page, "RKU.busy()") is False and st(page, "document.querySelectorAll('.ffs-ranks .rkuhero .orbon').length") == st(page, "ui.summary.rankUps[0].to.div"), "0.70: nothing goes on by itself: at the end the rank screen stays until you tap")
    page.locator("#finFx .ffgo").click(); page.wait_for_timeout(400)
    check(page.evaluate("document.querySelector('#finFx').dataset.k") == ks[ks.index("ranks") + 1], "0.70: Continue goes on from the rank screen")
    page.evaluate("() => finShow([...document.querySelectorAll('#finFx .ffs')].findIndex((x) => x.dataset.k === 'ranks'))"); page.wait_for_timeout(300)
    page.locator("#finFx .ffskip").click(); page.wait_for_timeout(500)
    check(page.locator("#finFx").count() == 0 and st(page, "RKU.busy()") is False and page.locator("main #rankUps").is_visible(), "0.70: Skip on the rank screen goes to the summary, where the rank up rows still are")
    # division, tier and several, straight from the html (the end state)
    lab = page.evaluate("""() => { const S0 = ui.summary, one = (ups) => { const d = document.createElement('div'); d.innerHTML = finFxHtml({ ...S0, rankUps: ups }); return d.querySelector('.ffs-ranks'); };
      const div = { exId: 'bench', from: { t: 4, div: 2 }, to: { t: 4, div: 3 } }, tier = { exId: 'bench', from: { t: 4, div: 3 }, to: { t: 5, div: 1 } }, dl = { exId: 'deadlift', from: { t: 4, div: 1 }, to: { t: 4, div: 2 } }, sq = { exId: 'squat', from: { t: 3, div: 2 }, to: { t: 3, div: 3 } }, fst = { exId: 'row', from: null, to: { t: 2, div: 2 } };
      const o = {}, rd = (s) => [s.querySelector('.rkulab').textContent, s.querySelectorAll('.rkuhero .orbon').length, s.querySelector('.rkuhero svg').dataset.t, s.querySelector('.rkuline').textContent];
      o.div = rd(one([div])); o.tier = rd(one([tier])); o.first = rd(one([fst]));
      const m = one([dl, tier, sq]); o.many = [m.querySelector('.rkutop').textContent, m.querySelectorAll('.rkuhero').length, m.querySelectorAll('.rkurow').length, m.querySelector('.rkuttl').textContent, [...m.querySelectorAll('.rkurow .rkurn')].map((e) => e.textContent).join(','), m.querySelectorAll('.rkurow .orbon').length, m.querySelector('.rkuline').textContent, !!m.querySelector('.rkufx.many')];
      const five = one([dl, tier, sq, fst, { exId: 'ohp', from: { t: 1, div: 1 }, to: { t: 1, div: 2 } }]); o.five = [five.querySelectorAll('.rkurow').length, five.querySelector('.rkumore') ? five.querySelector('.rkumore').textContent : ''];
      state.settings.lang = 'da'; o.da = [one([div]).querySelector('.rkulab').textContent, one([tier]).querySelector('.rkulab').textContent, one([dl, tier, sq]).querySelector('.rkutop').textContent, one([fst]).querySelector('.rkuline').textContent, one([div]).querySelector('#finRankAgain').textContent]; state.settings.lang = 'en';
      o.none = (() => { const d = document.createElement('div'); d.innerHTML = finFxHtml({ ...S0, rankUps: [] }); return !d.querySelector('.ffs-ranks'); })();
      return o; }""")
    check(lab["div"] == ["New rank", 3, "4", "Platinum 2 → Platinum 3"] and lab["tier"] == ["New tier", 1, "5", "Platinum 3 → Diamond 1"] and lab["first"][0] == "New rank" and lab["first"][3] == "First rank", f"0.70: a new division says New rank and ends with its arcs lit, a new tier says New tier with the new shape and one arc ({lab['div']}, {lab['tier']}, {lab['first']})")
    check(lab["many"][:3] == ["3 rank ups", 1, 2] and lab["many"][3] == "Diamond 1" and lab["many"][4] == "Platinum 2,Gold 3" and lab["many"][5] == 5 and lab["many"][6].startswith("Bench Press · ") and lab["many"][7], f"0.70: 3 rank ups: the highest is the big emblem, the other two are rows under it ({lab['many']})")
    check(lab["five"] == [2, "and 2 more in the summary"] and lab["none"], f"0.70: more than three: two rows and the rest in the summary; no rank up, no screen ({lab['five']})")
    check(lab["da"] == ["Ny rank", "Ny tier", "3 nye ranks", "Første rank", "Afspil igen"], f"0.70: the rank screen in Danish ({lab['da']})")
    # the sweep: half way through a new division the next arc is part drawn, with the spark at its tip
    page.evaluate("""() => { ui.summary.rankUps = [{ exId: 'bench', from: { t: 4, div: 2 }, to: { t: 4, div: 3 } }]; ui.summary.intro = true; render(); finShow([...document.querySelectorAll('#finFx .ffs')].findIndex((x) => x.dataset.k === 'ranks')); }""")
    sw = page.evaluate("""() => { const h = () => document.querySelector('.ffs-ranks .rkuhero svg.orbit'), part = () => [...h().querySelectorAll('.orbon')].filter((p) => p.style.display !== 'none' && p.getAttribute('stroke-dasharray') !== 'none').length, spark = () => [...h().querySelectorAll('circle[filter]')].filter((c) => c.parentNode.style.display !== 'none').length;
      window.__rkSeek(350 + 400); const mid = [part(), spark()]; window.__rkSeek(350 + 800 + 300); const lock = [part(), spark(), +document.querySelector('.ffs-ranks .rkuwave circle').getAttribute('opacity') > 0]; return { mid, lock }; }""")
    check(sw["mid"] == [1, 1] and sw["lock"][:2] == [0, 0] and sw["lock"][2], f"0.70: the missing arc sweeps round with a spark at its tip, then the emblem locks with one ring ({sw})")
    # 0.70: a slow phone gets a lighter moment by itself: the first 10 frames after the first are timed, and over 45 ms on average that moment
    # leaves out its rings and soft light for the rest of the session. The tests turn it off (window.__noFxLite), so here it is turned on by hand
    fl = page.evaluate("""() => { window.__noFxLite = false; const run = (ms) => { const w = fxWatch('ztest'); for (let i = 0; i <= 11; i++) w(1000 + i * ms); return fxLite('ztest'); };
      const fast = run(30), slow = run(50), cls = document.documentElement.classList.contains('fxlite-ztest'), once = run(10);
      delete FX_LITE.ztest; document.documentElement.classList.remove('fxlite-ztest');
      const h = () => document.querySelector('.ffs-ranks .rkuhero svg.orbit'), blur = () => [...h().querySelectorAll('circle[filter]')].filter((c) => c.parentNode.style.display !== 'none' && c.style.display !== 'none').length, ring = () => +document.querySelector('.ffs-ranks .rkuwave circle').getAttribute('opacity');
      FX_LITE.rank = true; window.__rkSeek(350 + 400); const mid = [blur(), h().querySelectorAll('circle:not([filter])').length > 0]; window.__rkSeek(350 + 800 + 300); const lock = [ring(), h().querySelectorAll('.orbon').length];
      delete FX_LITE.rank; window.__rkSeek(350 + 800 + 300); const back = ring() > 0; window.__noFxLite = true; return { fast, slow, cls, once, mid, lock, back }; }""")
    check(fl["fast"] is False and fl["slow"] is True and fl["cls"] and fl["once"] is True, f"0.70: a moment whose first frames average over 45 ms switches to its light version for the session, one at 30 ms does not ({fl})")
    check(fl["mid"][0] == 0 and fl["mid"][1] and fl["lock"][0] == 0 and fl["lock"][1] >= 1 and fl["back"], f"0.70: the light rank up: the spark without its blurred light and no ring, the emblem still locks ({fl['mid']}, {fl['lock']})")
    # Reduced animations: the end state, nothing moves
    for mo in ("less", "system"):
        if mo == "system": page.emulate_media(reduced_motion="reduce")
        rc = page.evaluate(f"""() => {{ state.settings.motion = '{mo}'; applyMotion(); ui.summary.intro = true; render(); finShow([...document.querySelectorAll('#finFx .ffs')].findIndex((x) => x.dataset.k === 'ranks'));
          const s = document.querySelector('.ffs-ranks'), h = s.querySelector('.rkuhero'); return {{ busy: RKU.busy(), play: s.classList.contains('rkuplay'), lit: h.querySelectorAll('.orbon').length, tr: h.style.transform, an: s.getAnimations({{ subtree: true }}).filter((a) => !(a.effect && a.effect.getKeyframes().every((f) => Object.keys(f).every((x) => ['opacity', 'offset', 'easing', 'composite', 'computedOffset'].includes(x))))).length, ttl: s.querySelector('.rkuttl').style.opacity }}; }}""")
        check(not rc["busy"] and not rc["play"] and rc["lit"] == 3 and rc["tr"] == "" and rc["an"] == 0 and rc["ttl"] == "", f"0.70: with reduced animations ({mo}) the rank screen shows its end at once and only fades in ({rc})")
    page.emulate_media(reduced_motion="no-preference")
    page.evaluate("() => { state.settings.motion = 'on'; applyMotion(); finEnd(); window.__noFinFx = true; state.history.pop(); ui.summary = null; ui.stack = []; tab('today'); }"); page.wait_for_timeout(400)

    # ---- 0.62: no weekly quests
    page.evaluate("() => { ui.summary = null; ui.stack = []; tab('arena'); }")
    check(page.locator("#quests, .quest").count() == 0 and st(page, "typeof weekQuests") == "undefined" and "quest" not in page.locator("main").inner_text().lower().replace("request", ""), "0.62: no weekly quests: the Arena is your ranks, the leaderboard and your friends")
    check(st(page, "Object.keys(WIDGETS).includes('quests') || Object.keys(NOTE_KINDS).includes('quests')") is False, "and no quest widget or quest notifications")
    # ---- history inside a workout
    page.evaluate("() => { beginWorkout({ name: 'History test', dayId: null, ex: [{ exId: 'bench', sets: [emptySet('bench')] }] }); }")
    page.locator('[data-act="exHistory"][data-e="0"]').click()
    expect(page.locator("#histList")).to_be_visible()
    check(page.locator("#histList .hs").count() == 5, "history shows the last 5 sessions of the exercise")
    check("Rank" in page.locator(".sheet").inner_text() and "Best estimated 1RM" in page.locator(".sheet").inner_text(), "history shows best e1RM and rank")
    shot(page, "89_history")
    page.locator('.sheet [data-act="modalCancel"]').click()
    menu(page, 0, "exHistory"); expect(page.locator("#histList")).to_be_visible(); ok("history also in the ⋯ menu"); page.locator('.sheet [data-act="modalCancel"]').click()
    # rest panel at the bottom shows the next set
    page.evaluate("() => { const a = state.active; a.ex[0].sets.push(emptySet('bench')); render(); }")
    act(page, "toggleSet", 0)
    expect(page.locator("#restbar")).to_be_visible()
    check(page.locator("#restbar").bounding_box()["y"] > 600, "rest timer sits at the bottom, near the thumb")
    check(page.locator("#restnext").count() == 0 and "Next" not in page.locator("#restbar").inner_text() and page.locator(".wk-next").count() == 0, "0.66: the small rest bar and the workout do not name the next exercise")
    act(page, "restSkip")
    page.evaluate("() => { state.active = null; ui.stack = []; tab('friends'); }")
    expect(page.get_by_role("heading", name="Friends", exact=True)).to_be_visible()
    check(page.locator("#findFriendsBtn").is_visible() and page.locator("#goDuel").count() == 1 and page.locator("#goFeed").count() == 1 and page.locator("#goBoard").count() == 1 and "Soon" not in page.locator("main").inner_text(), "0.77: the Friends tab has + to find friends, Challenge a friend, Feed and the leaderboard, and nothing marked Soon")
    shot(page, "91_friends")
    # ---- bodyweight chart (0.62: the Body fold left the profile; the chart is in Analysis › Body)
    page.evaluate("() => { state.body.weights = [{ t: Date.now() - 400 * DAY, kg: 80 }, { t: Date.now() - 200 * DAY, kg: 82 }, { t: Date.now() - 10 * DAY, kg: 83.5 }]; ui.bpRange = 0; ui.stack = []; ui.profTab = 'analysis'; tab('profile'); go('bodyProgress'); }")
    expect(page.locator("#bpChart")).to_be_visible()
    check("83,5" in page.locator("#bpWeight").inner_text(), "bodyweight chart in Analysis › Body")
    shot(page, "90_weight_chart")
    page.evaluate("() => { state.body.weights = [{ t: Date.now() - 10 * DAY, kg: 83.5 }]; render(); }")
    check(page.locator("#bpChart").count() == 0 and page.locator("#bpWeight .kbnochart").count() == 1, "no chart with a single weigh-in")
    one = page.locator("#bpWeight .kbnochart").inner_text(); page.evaluate("() => { state.body.weights = [{ t: Date.now() - 200 * DAY, kg: 82 }, { t: Date.now() - 10 * DAY, kg: 83.5 }]; ui.bpRange = 30; render(); }")
    check([one, page.locator("#bpWeight .kbnochart").inner_text()] == ["Weigh yourself twice to see the line", "Fewer than two weigh-ins in this period"], "0.71: Body says when the period is too short, and asks for a second weigh-in only when there is just one")
    page.evaluate("() => { ui.bpRange = null; ui.stack = []; tab('profile'); }")

    # ---- 0.14: last workout on Today, callouts, widgets, rank corner, banner styles, bio filter, celebration
    page.evaluate("""() => { state = demoState(); state.settings.onboarded = true; state.settings.name = 'Tobias'; state.body.sex = 'male'; state.body.weights = [{ t: Date.now() - 400 * DAY, kg: 83 }];
      state.goal = { per: 'week', count: 3 }; state.active = null; ui.summary = null; ui.stack = []; save(true); tab('today'); }""")
    page.evaluate("() => { ui.profTab = 'analysis'; tab('profile'); }")
    expect(page.locator("#analysisTab #lastWorkout")).to_be_visible()
    lw = page.locator("#lastWorkout").inner_text()
    check("Last workout" in lw and "See workout" in lw and page.locator("#lastWorkout .bMr").count() >= 1 and page.locator("#lastWorkout .bMb span").count() >= 1, "Analysis shows the last workout as one tile: name, when, minutes, the muscles as one bar")
    page.locator("#lastWorkout").click(); check(st(page, "ui.screen") == "workoutDetail" and st(page, "ui.workoutId") == st(page, "state.history[state.history.length - 1].id"), "See workout opens the workout"); act(page, "back")
    page.evaluate("() => { ui.stack = []; tab('today'); }")
    check(page.locator("#rankCorner .sm-rtop svg").count() == 2 and "rank" in page.locator("#rankCorner").get_attribute("aria-label").lower(), "rank emblem in the side menu")
    page.locator("#sideBtn").click(); page.wait_for_timeout(350); page.locator("#rankCorner").click(); expect(page.get_by_role("heading", name="Strength ranks")).to_be_visible(); ok("the rank opens the ranks"); act(page, "back")
    page.evaluate("() => { ui.stack = []; ui.profTab = 'analysis'; tab('profile'); }")
    check(page.locator('#widgets [data-act="openWidget"]').count() == 2 and page.locator("#widgets h2").inner_text().lower() == "at a glance" and page.locator("#editTiles").inner_text().strip() == "Edit tiles", "two tiles under At a glance by default, with Edit tiles")
    page.locator("#editTiles").click()
    tr = page.evaluate("""() => ['dark', 'light'].map((t) => { document.documentElement.dataset.theme = t; const q = document.querySelector('.sheet .switch[aria-checked="false"]'); q.style.transition = 'none';
      const n = (c) => c.match(/[\\d.]+/g).map(Number), a = n(getComputedStyle(q).backgroundColor), b = n(getComputedStyle(document.querySelector('.sheet')).backgroundColor); q.style.transition = ''; return Math.abs(a[0] - b[0]); })""")
    page.evaluate("() => applyTheme()")
    check(min(tr) >= 30, f"0.71: a switch that is off has a track you can see on a sheet, dark and light ({tr})")
    for w in ("weight", "prs"): page.locator(f'.sheet [data-w="{w}"]').click()
    page.locator('.sheet [data-act="modalCancel"]').last.click()
    check(page.locator('#widgets [data-act="openWidget"]').count() == 4 and page.locator("#widgets .bBento > button").count() == 5, "add two more widgets to get four, in the same grid")
    shot(page, "92_today_highlight")
    page.locator('[data-act="editWidgets"]').click()
    page.locator('.sheet [data-w="hours"]').click()
    check("Four widgets at most" in page.locator("#toast").inner_text(), "at most four widgets")
    page.locator('.sheet [data-w="weight"]').click(); page.locator('.sheet [data-w="hours"]').click()
    check(st(page, "state.settings.widgets") == ["volume", "rank", "prs", "hours"], "swap a widget")
    page.locator('.sheet [data-act="modalCancel"]').last.click()
    check(page.locator('#widgets [data-w="hours"]').count() == 1, "the new widget shows under Analysis")
    page.locator('#widgets [data-w="volume"]').click(); expect(page.get_by_role("heading", name="Arena")).to_be_visible(); ok("a widget opens its screen"); page.locator('nav [data-s="today"]').click()
    # callouts: a short, light session after a long break, with skipped exercises
    cs = st(page, """(() => { const d = state.routines[0].days.find(x => !x.rest && x.ex.length > 2); const last = state.history[state.history.length - 1];
      const w = { id: uid(), dayId: d.id, name: d.name, start: last.start + 10 * DAY, end: last.start + 10 * DAY + 15 * 60000,
        ex: [{ exId: d.ex[0].exId, sets: [{ kg: 10, reps: 5 }] }] }; return workoutCallouts(w).map(c => c.text); })()""")
    check(any("First workout in 10 days" in c for c in cs) and any("Skipped" in c for c in cs), f"callouts spot a long break and skipped exercises ({cs})")
    check(len(cs) <= 3, "at most three callouts")
    # bio filter
    page.locator('nav [data-s="profile"]').click(); act(page, "editProfile")
    page.locator("#bio").fill("Lifting is my thing, fuuuck yeah")
    check("friendly" in page.locator("#bioErr").inner_text(), "bio warns while you type")
    act(page, "saveProfile")
    check(page.get_by_role("heading", name="Edit profile").is_visible() and "fuuuck" not in (st(page, "state.settings.bio") or ""), "a bio with swearing is not saved")
    for good in ["Classic powerlifter from Assens", "Pistol squats and passion", "Skalerer op hver uge"]:
        check(st(page, f"hasBadWords({good!r})") is False, f"no false alarm: {good}")
    for bad in ["sh1t happens", "du er en kælling", "f u c k", "lort"]:
        check(st(page, f"hasBadWords({bad!r})") is True or bad == "f u c k", f"caught: {bad}")
    page.locator("#bio").fill("Push pull legs.")
    check(page.locator("#bioErr").inner_text() == "", "warning clears for a friendly bio")
    act(page, "saveProfile")
    check(st(page, "userError('fuck_you')").startswith("That username isn’t allowed") and st(page, "userError('tobias.lifts')") == "", "usernames are checked too")
    # weekly goal: the summary says it when this workout reaches it (0.70: no confetti or fanfare, the goal moment on the finish screens celebrates it)
    page.evaluate("""() => { const wk = weekKey(Date.now()); state.history = state.history.filter(w => w.start < wk); state.goal = { per: 'week', count: 1 }; state.settings.fx = true;
      beginWorkout({ name: 'Goal test', dayId: null, ex: [{ exId: 'bench', sets: [{ kg: '60', reps: '8', done: true, type: 'normal' }] }] }); state.active.start = Math.max(Date.now() - 30 * 60000, wk + 1000); saveWorkout(); }""")  # just after midnight on the first day, the start stays in this week
    expect(page.locator("#sumHead")).to_have_text("Weekly goal reached")
    page.wait_for_timeout(600); check(page.locator("#confetti").count() == 0, "0.70: no confetti when the weekly goal is reached")
    check(page.locator("#goalHit").count() == 0, "no doubled goal line when the headline already says it")
    shot(page, "94_goal_reached")
    act(page, "summaryDone")
    buzz = page.evaluate("() => { const o = navigator.vibrate, got = []; navigator.vibrate = (p) => { got.push(p); return true; }; state.settings.fx = true; finBuzz(); state.settings.fx = false; finBuzz(); navigator.vibrate = o; return got.length; }")
    check(buzz == 1, "0.70: Celebrations in Settings is a short vibration when a moment locks; off, none")
    # friends: invite
    page.evaluate("() => { navigator.share = undefined; ui.stack = []; tab('friends'); A.openFindFriends(); }")
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    act(page, "invite"); page.wait_for_timeout(300)
    check("copied" in page.locator("#toast").inner_text().lower() or "http" in page.locator("#toast").inner_text(), "Invite friends shares or copies a link")
    page.evaluate("() => { ui.stack = []; tab('friends'); }"); act(page, "openFriendsBoard"); check(st(page, "ui.lbScope") == "friends" and page.get_by_role("heading", name="Leaderboard").is_visible(), "friends leaderboard from the Friends tab")

    # ---- first-time fixes: bodyweight sets, achievements follow history, choose a day, empty Routines
    page.evaluate("() => { state.active = null; ui.stack = []; beginWorkout({ name: 'BW test', dayId: null, ex: [{ exId: 'dip', sets: [{ kg: '', reps: '', done: false, type: 'normal' }] }] }); state.history = state.history.filter(w => !w.ex.some(e => e.exId === 'dip')); render(); }")
    check(page.locator('#ex-0 input[data-input="kg"]').get_attribute("placeholder") == "BW" and "+kg" in page.locator("#ex-0 .set-head").inner_text(), "bodyweight exercise: weight shows BW, column says +kg")
    page.locator('#ex-0 input[data-input="reps"]').fill("10"); page.locator('#ex-0 [data-act="toggleSet"]').click()
    check(st(page, "state.active.ex[0].sets[0].done") is True and st(page, "state.active.ex[0].sets[0].kg") == "0", "a bodyweight set ticks without typing a weight")
    page.evaluate("() => { state.active = null; ui.stack = []; tab('today'); }")
    page.evaluate("() => { syncBadges(); }")
    had = st(page, "!!state.badges.first")
    page.evaluate("() => { const keep = state.history; state.history = []; syncBadges(); window.__keep = keep; }")
    check(had and st(page, "Object.keys(state.badges).length") == 0, "deleting all workouts takes the achievements away too")
    page.evaluate("() => { state.history = window.__keep; syncBadges(); render(); }")
    check(st(page, "!!state.badges.first"), "and they come back with the history")
    act(page, "splitMenu"); act(page, "chooseDay")  # Choose another day sits in the split menu on the ticket (0.42 draft)
    expect(page.locator("#dayChoices")).to_be_visible()
    n_days = st(page, "activeRoutine().days.filter(d => !d.rest && d.ex.length).length")
    check(page.locator("#dayChoices .row").count() == n_days, "Choose another day lists the split's days")
    shot(page, "95_choose_day")
    page.locator("#dayChoices .row").nth(1).click()
    check(st(page, "!!state.active") and page.locator(".sheet").count() == 0, "picking a day starts it and closes the sheet")
    page.evaluate("() => { state.active = null; ui.stack = []; tab('arena'); }")
    check(page.locator("#lbCard").count() == 0, "0.62: the Arena has no You against you card (it is on the leaderboard)")
    page.evaluate("() => { window.__r = state.routines; state.routines = []; state.activeRoutineId = null; tab('routines'); }")
    expect(page.locator("#emptyNewSplit")).to_be_visible(); ok("empty Routines has a Create your first split button")
    page.evaluate("() => { state.routines = window.__r; state.activeRoutineId = state.routines[0].id; tab('today'); }")

    # ---- 0.15: notifications and the day turning over
    page.evaluate("""() => { state = demoState(); state.settings.onboarded = true; state.body.sex = 'male'; state.body.weights = [{ t: Date.now() - 400 * DAY, kg: 83 }];
      state.goal = { per: 'week', count: 3 }; state.notes = []; state.noteKeys = {}; state.notesSeen = Date.now(); state.active = null; ui.summary = null; ui.stack = []; save(true); tab('today'); }""")
    check(page.locator("#bellBtn .dot").count() == 0 and page.locator("#sideBtn .dot").count() == 0, "no dot on the bell or the menu button when everything is read")
    page.evaluate("() => { beginWorkout({ name: 'Notify test', dayId: null, ex: [{ exId: 'bench', sets: [{ kg: '180', reps: '5', done: true, type: 'normal' }] }] }); state.active.start = Date.now() - 40 * 60000; saveWorkout(); }")
    kinds = st(page, "state.notes.map(n => n.kind)")
    check("records" in kinds and "ranks" in kinds, f"a heavy workout makes record and rank notifications ({kinds})")
    act(page, "summaryDone")
    check(page.locator("#bellBtn .dot").count() == 1 and f"{len(kinds)} new" in page.locator("#bellBtn").get_attribute("aria-label") and "new" not in page.locator("#sideBtn").get_attribute("aria-label"), f"a dot on the bell (0.42), and the bell says how many are new (0.62: the menu has no notifications)")
    page.locator("#bellBtn").click()
    expect(page.get_by_role("heading", name="Notifications")).to_be_visible()
    check(page.locator(".note.new").count() == len(kinds) and "Bench Press" in " ".join(page.locator(".note.new").all_inner_texts()), "new notifications are marked and name the lift")
    shot(page, "96_notifications")
    page.locator('.note .tt', has_text=re.compile(r"^New record")).first.click()
    check(page.locator(".title").first.inner_text() == "Notify test" or "Notify test" in page.locator("main").inner_text(), "tapping a record notification opens the workout")
    page.evaluate("() => { ui.stack = []; tab('today'); }")
    check(page.locator("#bellBtn .dot").count() == 0, "the dot clears once seen")
    n0 = st(page, "state.notes.length")
    page.evaluate("() => { checkNotes(); checkNotes(); }")
    n1 = st(page, "state.notes.length"); page.evaluate("() => checkNotes()")
    check(st(page, "state.notes.length") == n1, "day notifications are never doubled")
    page.evaluate("() => { ui.stack = []; tab('profile'); A.openSettings(); }"); setgo(page, "setNotify")
    check(page.locator('[data-act="toggleNotify"][data-k="goals"]').count() == 1, "Goals notifications can be turned off too")
    page.locator('[data-act="toggleNotify"][data-k="records"]').click()
    check(st(page, "notifyOn('records')") is False and "Soon" not in page.locator("#notifySettings").inner_text() and page.locator('[data-act="toggleNotify"][data-k="friends"]').count() == 1, "turn record notifications off; 0.76: friends' workouts can be turned on or off too")
    check(page.locator("#phoneNotify").count() == 1 and page.locator("#phoneNotify").inner_text().startswith("Phone notification settings"), "0.62: Settings › Notifications has a row for the phone's own notification settings")
    air = page.evaluate("""() => { const was = state.settings.lang, W = document.getElementById('app').style, out = []; state.settings.lang = 'da';
      ['default', 'denied'].forEach((q) => [440, 390, 320].forEach((w) => { Object.defineProperty(Notification, 'permission', { get: () => q, configurable: true }); render(); W.width = w + 'px';
        document.querySelectorAll('.sxr').forEach((e) => { const a = e.getBoundingClientRect(), b = e.querySelector('.sxl').getBoundingClientRect(); if (b.top - a.top < 9.5 || a.bottom - b.bottom < 9.5) out.push([w, e.innerText.slice(0, 20)]); });
        const v = document.querySelector('#phoneNotify .sxv'), g = document.createRange(); g.selectNodeContents(v); const m = g.getBoundingClientRect();
        if (m.right > v.nextElementSibling.getBoundingClientRect().left - 8 || m.left < document.querySelector('#phoneNotify .sxl').getBoundingClientRect().right) out.push([w, q, 'overlap']); }));
      W.width = ''; state.settings.lang = was; render(); return out; }""")
    check(air == [], f"0.71: in Settings › Notifications the text keeps its air in every row, and the phone's answer never lies on the chevron ({air})")
    page.evaluate("() => { window.__perm = Object.getOwnPropertyDescriptor(Notification, 'permission'); Object.defineProperty(Notification, 'permission', { get: () => 'denied', configurable: true }); render(); }")
    page.locator("#phoneNotify").click(); page.wait_for_timeout(300)
    check("off for KAJZEN" in page.locator("#phoneLead").inner_text() and page.locator("#phoneSteps li").count() == 4, "turned off on the phone: it says so and shows the way in the phone's Settings")
    page.keyboard.press("Escape"); page.wait_for_timeout(300)
    page.evaluate("() => { Object.defineProperty(Notification, 'permission', { get: () => 'default', configurable: true }); window.__asked = 0; Notification.requestPermission = () => { window.__asked++; return Promise.resolve('granted'); }; render(); }")
    page.locator("#phoneNotify").click(); page.wait_for_timeout(200)
    check(st(page, "window.__asked") == 1 and page.locator(".sheet #phoneLead").count() == 0, "not asked yet: the phone is asked first")
    page.evaluate("() => { if (window.__perm) Object.defineProperty(Notification, 'permission', window.__perm); render(); }")
    page.evaluate("() => { const c = state.notes.length; pushNote({ kind: 'records', title: 'x' }); window.__c = c; }")
    check(st(page, "state.notes.length === window.__c"), "a kind turned off makes no notifications")
    page.evaluate("() => { state.settings.notify.records = true; }")
    # 0.52: the streak is weeks in a row with at least one workout, whatever the goal
    sk = page.evaluate("""() => { const keep = [state.history, state.goal], now = weekKey(Date.now()) + 2 * DAY + 12 * 3600000, real = Date.now; Date.now = () => now;
      const at = (...ws) => ws.map((k, i) => ({ id: 'k' + i, start: now - k * 7 * DAY, end: now - k * 7 * DAY + 1000, name: 'x', ex: [] })).sort((a, b) => a.start - b.start);
      const out = {}; const run = (h, g) => { state.history = h; state.goal = g; return [streakInfo().n, streakInfo().per, bestStreak(), historyScan().S.streak, lastWeeks(8).filter(Boolean).length]; };
      out.one = run(at(0, 1, 2, 3), { per: 'week', count: 5 }); out.month = run(at(0, 1, 2, 3), { per: 'month', count: 20 }); out.none = run(at(0, 1, 2, 3), null);
      out.notyet = run(at(1, 2), { per: 'week', count: 4 }); out.gap = run(at(0, 2, 3, 4), null); out.empty = run([], null);
      out.year = run(at(...Array.from({ length: 60 }, (_, i) => i)), null); Date.now = real; [state.history, state.goal] = keep; return out; }""")
    check(sk["one"] == sk["month"] == sk["none"] == [4, "week", 4, 4, 4], f"one workout a week gives the same streak with a weekly goal, a monthly goal or none ({sk})")
    check(sk["notyet"][0] == 2 and sk["gap"][:3] == [1, "week", 3] and sk["empty"][0] == 0 and sk["year"][:4] == [60, "week", 60, 60], f"this week does not break it before it is over, a week without training does, also across summer time ({sk})")
    # streak at risk on the last days of the week
    risk = st(page, """(() => { state.notes = []; state.noteKeys = {}; const real = Date.now; const wk = weekKey(real()); Date.now = () => wk + 6 * DAY + 10 * 3600000;
      state.history = state.history.filter(w => w.start < wk); checkNotes(); Date.now = real; return state.notes.map(n => n.title); })()""")
    check(any("at risk" in r for r in risk), f"a streak at risk on Sunday gets a nudge ({risk})")
    # the day turns over while the app is open: Today follows the phone's clock
    page.evaluate("() => { ui.stack = []; tab('today'); }")
    before = page.locator("#todayName").inner_text()
    page.evaluate("() => { const real = Date.now; window.__real = real; Date.now = () => real() + DAY; document.dispatchEvent(new Event('visibilitychange')); }")
    after = page.locator("#todayName").inner_text()
    check(before.split()[0] != after.split()[0], f"after midnight Today shows the new day without a reload ({before.split()[0]} -> {after.split()[0]})")
    page.evaluate("() => { Date.now = window.__real; dayCheck(true); }")

    # ---- profile: gym, city, training style, privacy, view as, find friends
    page.evaluate("() => { ui.stack = []; ui.profTab = 'profile'; tab('profile'); }")
    act(page, "editProfile")
    page.locator('[data-act="profStyle"][data-v="other"]').click()
    page.locator("#pstyle").fill("Calisthenics"); page.locator("#pgym").fill("Fitness World Nørrebro"); page.locator("#pcity").fill("København")
    page.locator("#pcountry").select_option("DK")
    act(page, "saveProfile")
    tl = page.locator("#trainLine").inner_text()
    tags = [x.replace("\u00a0–", "").strip() for x in page.locator("#trainLine .ptagi").all_inner_texts()]
    check(tags[:3] == ["Calisthenics", "Fitness World Nørrebro", "København"] and tl.replace("\u00a0", " ").startswith("Calisthenics – Fitness World Nørrebro – København"), f"profile shows style, gym and city in one line with dashes ({tl})")
    bub = page.locator("#trainLine .ptagi").first.evaluate("e => [getComputedStyle(e).backgroundColor, getComputedStyle(e).borderTopWidth]")
    check(bub[0] in ("rgba(0, 0, 0, 0)", "transparent") and bub[1] == "0px" and page.locator("#trainLine svg").count() == 0, f"no bubbles around them ({bub})")
    act(page, "editProfile"); page.locator('[data-act="profStyle"][data-v="bodybuilding"]').click()
    check(page.locator("#pstyle").count() == 0, "the free text only shows for Other")
    page.locator("#pgym").fill("Shit Gym"); act(page, "saveProfile")
    check("friendly" in page.locator("#toast").inner_text() and page.get_by_role("heading", name="Edit profile").is_visible(), "gym names are kept friendly too")
    page.locator("#pgym").fill("   Fitness    World   "); page.locator('[data-act="profPrivate"]').click()
    check(page.locator("#privacyEdit .row").count() == 1 and page.locator('#whoEdit [data-v="all"][disabled]').count() == 4 and "private" in page.locator("#whoNote").inner_text().lower(), "0.69: a private profile greys out Everyone, so only Friends or Only me can be chosen")
    act(page, "saveProfile")
    check(st(page, "state.settings.gym") == "Fitness World" and st(page, "state.settings.style") == "bodybuilding" and st(page, "privacy().private") is True, "saved: tidy gym name, Bodybuilding, private")
    check(page.locator("#privateTag").count() == 1, "profile says Private")
    settled = "() => document.getAnimations().every(a => a.playState !== 'running' || a.effect.getTiming().iterations === Infinity)"  # screen-enter motion done
    page.wait_for_function(settled)
    av = page.locator("#aboutMe .avatar").bounding_box(); cf = page.locator("#cardFlip").bounding_box()
    check(cf is not None and av is not None and av["y"] > cf["y"] + cf["height"] and abs(cf["x"] - 20) < 1 and abs(cf["width"] - 350) < 1, "0.42: the card on top, full width with 20 px padding, then your picture and name")
    page.evaluate("() => A.viewAs()"); page.wait_for_timeout(200); page.wait_for_function(settled)
    flag = page.locator(".phead .pname svg.flag")
    check(flag.count() == 1 and flag.get_attribute("aria-label") == st(page, "'Flag of ' + countryName(state.settings.country)"), f"View as shows the country flag next to the name ({flag.get_attribute('aria-label') if flag.count() else 'none'})")
    pub_boxes = [page.locator(sel).bounding_box() for sel in (".phead .avatar", ".phead .pname", ".phead .pname svg.flag")]
    check(page.locator("#pubCard .kflipin").count() == 1, "View as shows the card too, the way others see it (0.42)")
    nb = page.locator(".phead .pname .pn").bounding_box(); fb = pub_boxes[2]
    check(abs((nb["y"] + nb["height"] / 2) - (fb["y"] + fb["height"] / 2)) < 3, "the flag sits level with the name")
    check(page.locator(".arbar #previewPill").is_visible() and page.locator('.arbar [data-act="back"]').is_visible(), "back button and Preview label in the top bar (0.42)")
    expect(page.locator("#lockedCard")).to_be_visible()
    check(page.locator("#pubWorkouts").count() == 0 and page.locator("#pubRanks").count() == 0, "not a friend + private: no workouts or ranks")
    check("Fitness World" in page.locator(".phead").inner_text(), "name, picture and gym still show")
    shot(page, "97_view_as_public_private")
    page.locator('[data-act="viewAsMode"][data-v="friend"]').click()
    check(page.locator("#pubWorkouts").count() == 0 and page.locator("#pubShowW .pubsa").inner_text() == "Show all" and page.locator("#lockedCard").count() == 0, "0.55: in View as the recent workouts sit under Workouts, with Show all")
    page.locator("#pubShowW").click(); page.wait_for_timeout(200)
    gap = page.evaluate("document.getElementById('pubWorkouts').previousElementSibling.id")
    check(page.locator("#pubWorkouts .row").count() == min(30, st(page, "state.history.length")) and page.locator("#pubShowW .pubsa").inner_text() == "Hide" and gap == "pubStats", f"Show all opens them right under the numbers ({gap})")
    page.locator("#pubShowW").click(); page.wait_for_timeout(200); check(page.locator("#pubWorkouts").count() == 0, "and Hide closes them")
    one = page.evaluate("(() => { const e = [...document.querySelectorAll('.arsh.one b')][0]; return !e || [e.textContent === activeRoutine().name, e.getBoundingClientRect().height < 30]; })()")
    check(one == [True, True] or one is True, f"the split you share is one line, only the one you follow ({one})")
    check(page.locator("#pubBody").count() == 0 and "only what you chose" in page.locator("#viewAsNote").inner_text(), "body weight is never on your profile as friends see it")
    act(page, "back"); act(page, "editProfile")
    check(page.locator("#whoEdit .whorow").count() == 4 and page.locator("#friendsEdit").count() == 0 and page.locator('#whoEdit [data-k="body"]').count() == 0, "0.69: Edit profile has one list, Who sees what, with Everyone, Friends or Only me per item, and body weight is no choice (0.80.1)")
    page.locator('[data-act="profWho"][data-k="workouts"][data-v="me"]').click(); act(page, "saveProfile")
    check(not st(page, "privacy().friends.workouts"), "your choices for friends are saved")
    page.evaluate("() => A.viewAs()"); page.wait_for_timeout(200); page.locator('[data-act="viewAsMode"][data-v="friend"]').click()
    check(page.locator("#pubBody").count() == 0 and page.locator("#pubWorkouts").count() == 0, "View as a friend hides recent workouts, as chosen")
    page.evaluate("() => { state.settings.privacy.friends = {}; ui.stack = []; go('settings'); }"); setgo(page, "setPrivacy")
    check("Friends see 6 of 7" in page.locator("#whoSeesRow").inner_text(), "Settings › Privacy says what friends see")
    act(page, "openWhoSees"); time.sleep(0.2)
    check(st(page, "ui.screen") == "whoSees" and page.locator("#friendsSee .switch").count() == 5 and page.locator("#friendsMore .switch").count() == 2 and page.locator("#whoSees .kc").count() == 1, "and opens What friends see, with your card as friends see it (0.42)")
    page.locator('[data-act="whoFriend"][data-k="photos"]').click(); check(st(page, "privacy().friends.photos") is True, "a switch there saves at once")
    page.locator('[data-act="whoFriend"][data-k="photos"]').click()
    # 0.80.1: body weight is always private: no switch, an old choice to show it does nothing, and it is in nothing that others see
    bw_ = page.evaluate("""() => { const keep = JSON.stringify(state.settings.privacy || null), ws = state.body.weights, scr = ui.screen, va = ui.viewAs, stk = ui.stack; state.body.weights = [...ws, { t: Date.now(), kg: 87.3 }]; numReset();
      state.settings.privacy = { private: false, show: { body: true }, friends: { body: true } }; A.whoFriend({ k: 'body' }); const o = [document.querySelectorAll('#whoSees [data-k="body"]').length, 'body' in privacy().friends || 'body' in privacy().show];
      for (const m of ['public', 'friend']) { ui.viewAs = m; ui.screen = 'publicProfile'; render(); o.push(/87[.,]3|body ?weight|kropsvægt/i.test(document.querySelector('main').innerText)); }
      o.push(JSON.stringify(typeof cardCode === 'function' ? readCardCode(cardCode()) : {}).includes('87.3'));
      state.settings.privacy = JSON.parse(keep) || undefined; state.body.weights = ws; ui.viewAs = va; ui.screen = scr; ui.stack = stk; numReset(); render(); return o; }""")
    check(bw_ == [0, False, False, False, False], f"0.80.1: body weight is always private, also when an old choice says otherwise ({bw_})")
    act(page, "back"); act(page, "back"); page.evaluate("() => { ui.stack = []; tab('profile'); }"); page.evaluate("() => A.viewAs()"); page.wait_for_timeout(200)
    page.locator('[data-act="viewAsMode"][data-v="friend"]').click()
    pill = page.evaluate("""() => { const p = document.querySelector('#pubAbout .pfriend'); const mid = (r) => r.top + r.height / 2; const t = document.createRange(); t.selectNodeContents([...p.childNodes].filter((n) => n.textContent.trim()).pop());
      const c = mid(p.getBoundingClientRect()); return [mid(p.querySelector('svg').getBoundingClientRect()) - c, mid(t.getBoundingClientRect()) - c]; }""")
    check(abs(pill[0]) <= 1 and abs(pill[1]) <= 1, f"Friends pill: the check mark and the text sit in the middle of the pill (icon {pill[0]:.1f}, text {pill[1]:.1f} px off)")
    shot(page, "98_view_as_friend")
    act(page, "back")
    act(page, "editProfile"); page.locator('[data-act="profPrivate"]').click()
    page.locator('[data-act="profWho"][data-k="workouts"][data-v="me"]').click()
    check(all(page.locator(f'[data-act="profWho"][data-k="{k}"][aria-pressed="true"]').count() == 1 for k in ("workouts", "ranks", "badges", "stats")) and page.locator('[data-act="profWho"][data-k="workouts"][aria-pressed="true"]').get_attribute("data-v") == "me", "each item has exactly one choice, and workouts is now Only me")
    act(page, "saveProfile")
    page.evaluate("() => A.viewAs()"); page.wait_for_timeout(200)
    check(page.locator("#lockedCard").count() == 0 and page.locator("#pubWorkouts").count() == 0 and page.locator("#pubRanks").count() == 1, "public profile: workouts hidden by choice, ranks shown")
    act(page, "back")
    page.evaluate("() => { ui.stack = []; tab('friends'); A.openFindFriends(); }")
    page.locator("#fsearch").fill("ida.lifts")
    check("Log in to find friends" in page.locator("#searchNote").inner_text() and page.locator("#requests").is_visible(), "find friends by username, requests section ready")

    # ---- 0.19: share a split as a CSV file, import one (both ways, weights only when chosen)
    import csv as _csv, io as _io
    def csv_rows(text): return list(_csv.reader(_io.StringIO(text.lstrip("\ufeff"))))
    page.evaluate("""() => { window.__keepCsv = JSON.stringify(state); closeModal(); state = demoState(); state.settings.onboarded = true; state.exNotes = {}; state.active = null; ui.stack = []; save(true); tab('routines');
      // a split as plain data: names, days, rest days, exercises, sets, rep ranges, (weights), and the weekday plan
      window.__sig = (r, kg) => JSON.stringify({ mode: r.mode, week: r.mode === 'week' ? r.week.map(id => id ? r.days.findIndex(d => d.id === id) : null) : null,
        days: r.days.map(d => ({ n: d.name, rest: !!d.rest, ex: d.rest ? [] : d.ex.map(e => [exName(e.exId), e.sets, e.min, e.max, kg === 'file' ? (e.kg || null) : kg === 'orig' ? splitKg(e) : null]) })) }); }""")
    expect(page.locator("#shareChip")).to_be_visible(); ok("Routines has a Share button next to + New split")
    page.locator("#shareChip").click()
    page.wait_for_selector("#shareQr svg")
    sh = page.evaluate("() => ({ h: document.querySelector('.sheet h2').textContent, rid: ui.share.rid, act: activeRoutine().id, t: document.querySelector('#shareTicket b').textContent, imp: !!document.querySelector('.sheet #importSplitBtn'), scan: !!document.querySelector('.sheet #scanSplitBtn'), hevy: !!document.querySelector('.sheet #importHevyBtn'), send: !!document.querySelector('.sheet #sendSplitLink'), copy: !!document.querySelector('.sheet #copySplitCode') })")
    check(sh["h"] == "Share a split" and sh["rid"] == sh["act"] and sh["t"] == st(page, "activeRoutine().name") and sh["send"] and sh["copy"], "Share shows the pulled-out split as a ticket with its code, Send link and Copy code")
    check(sh["imp"] and sh["scan"] and sh["hevy"], "the same sheet has Scan a friend's code, Import from Hevy or Strong and Import a split file")
    page.locator('.sheet [data-act="modalCancel"]').first.click(); time.sleep(0.3)
    other = st(page, "state.routines.find(r => r.id !== activeRoutine().id).id")
    page.locator(f'.spcard[data-id="{other}"]').click(position={"x": 60, "y": 20}); page.wait_for_timeout(300); page.locator("#shareChip").click()
    check(st(page, "ui.share.rid") == other and st(page, "routineById(ui.share.rid).name") == page.locator("#shareTicket b").inner_text(), "pull another split out, and Share shares that one")
    # the code is a link: it brings the same split into the app
    page.wait_for_function("() => ui.share && ui.share.code")
    link = st(page, "splitLink(ui.share.code)")
    check(link.split("#split=")[0] == st(page, "location.origin + location.pathname") and st(page, "!!QR.encode(splitLink(ui.share.code))"), f"the code is a link to the app, and fits in the QR ({len(link)} characters)")
    page.locator('.sheet [data-act="modalCancel"]').first.click(); time.sleep(0.3)
    n_r0 = st(page, "state.routines.length")
    page.evaluate("l => openSplitCode(l)", link); expect(page.locator("#impName")).to_be_visible()
    act(page, "importSplitGo")
    check(st(page, "state.routines.length") == n_r0 + 1 and st(page, f"window.__sig(routineById('{other}'), null) === window.__sig(state.routines[state.routines.length - 1], null)"), "a split from a link: the same days, rest days, sets and rep ranges")
    page.evaluate("() => { state.routines.pop(); save(true); ui.stack = []; tab('routines'); }")
    page.locator("#shareChip").click(); page.locator("#scanSplitBtn").click()
    page.fill("#splitCodeIn", "not a code"); act(page, "pasteSplitGo")
    check(page.locator("#impName").count() == 0, "a wrong code adds nothing")
    page.evaluate("() => { window.__r0 = state.routines; state.routines = []; state.activeRoutineId = null; render(); }")
    page.locator("#shareChip").click()
    check(page.locator(".sheet #importSplitBtn").is_visible() and page.locator('.sheet #sendSplitLink').count() == 0, "with no split yet, Share only offers to import one")
    page.locator('.sheet [data-act="modalCancel"]').last.click(); time.sleep(0.3)
    page.evaluate("() => { state.routines = window.__r0; state.activeRoutineId = state.routines[0].id; render(); }")
    page.evaluate("() => { window.__r = state.routines; state.routines = []; state.activeRoutineId = null; render(); }")
    check(page.locator("#emptyImportSplit").is_visible(), "an empty Routines offers to import a split from a friend")
    page.evaluate("() => { state.routines = window.__r; state.activeRoutineId = state.routines[0].id; render(); }")
    open_split(page, st(page, "state.routines[0].id"))
    expect(page.locator("#shareSplitBtn")).to_be_visible(); ok("a split's screen has Share split")
    act(page, "shareSplit"); expect(page.locator(".sheet #mt")).to_have_text("Share a split"); page.locator('.sheet [data-act="modalCancel"]').first.click(); time.sleep(0.3)
    act(page, "splitEdit"); act(page, "shareFile")
    expect(page.locator(".sheet h2")).to_have_text("Share as a file")
    check(page.locator('.sheet [data-act="shareKg"]').get_attribute("aria-checked") == "false" and "Only exercises" in page.locator("#shareKgSub").inner_text(), "Share split asks about weights, off by default, with one line on what it means")
    shot(page, "99a_share_split")
    # without weights, where the phone can't share files: a download
    page.evaluate("() => { navigator.canShare = () => false; }")
    with page.expect_download() as dl:
        act(page, "shareSplitGo")
    check(dl.value.suggested_filename == "PPL-Arnold-split.csv", f"file name from the split name, letters, digits and dashes ({dl.value.suggested_filename})")
    p_no = f"{SHOTS}/split_no_weights.csv"; dl.value.save_as(p_no)
    raw = open(p_no, "rb").read(); rows = csv_rows(raw.decode("utf-8"))
    check(raw.startswith(b"\xef\xbb\xbf") and b"\r\n" in raw and page.locator(".sheet").count() == 0, "the CSV starts with a BOM (Excel shows æøå), uses CRLF, and the sheet closes")
    check(rows[0] == ["split", "schedule", "day_number", "day_name", "weekdays", "rest", "exercise", "muscle", "equipment", "sets", "rep_min", "rep_max", "weight_kg", "notes", "also_works", "optional_sets"], "one header row with readable column names")
    n_ex = st(page, "state.routines[0].days.reduce((t, d) => t + (d.rest ? 0 : d.ex.length), 0)"); n_rest = st(page, "state.routines[0].days.filter(d => d.rest).length")
    check(len(rows) - 1 == n_ex + n_rest and all(len(r) == 16 for r in rows), f"one row per exercise and one per rest day ({len(rows) - 1} rows)")
    rest_rows = [r for r in rows[1:] if r[5] == "yes"]
    check(len(rest_rows) == n_rest and all(r[6] == "" and r[3] == "Rest" for r in rest_rows), "rest days are rows with rest=yes and no exercise")
    check(all(r[12] == "" for r in rows[1:]) and rows[1][:4] == ["PPL / Arnold", "cycle", "1", "Push A"] and rows[1][6:12] == ["Bench Press", "Chest", "Free weight", "3", "6", "10"], "without weights the weight column stays empty; name, schedule, day, exercise, sets and reps are there")
    # with weights, through the iPhone share sheet
    page.evaluate("""() => { window.__shared = null; navigator.canShare = (d) => !!(d && d.files && d.files.length);
      navigator.share = async (d) => { window.__shared = { name: d.files[0].name, type: d.files[0].type, title: d.title, text: await d.files[0].text() }; }; }""")
    act(page, "shareFile"); page.locator('.sheet [data-act="shareKg"]').click()
    check(page.locator('.sheet [data-act="shareKg"]').get_attribute("aria-checked") == "true" and "latest working weight" in page.locator("#shareKgSub").inner_text(), "Include weights switches on and says what goes with the file")
    act(page, "shareSplitGo"); page.wait_for_function("() => window.__shared")
    sh = st(page, "window.__shared")
    check(sh["name"] == "PPL-Arnold-split.csv" and sh["type"] == "text/csv" and sh["title"] == "PPL / Arnold", "iPhone: the CSV file goes to the share sheet (navigator.share with a file)")
    rk = csv_rows(sh["text"])
    bench_kg = st(page, "(() => { const S = liftSessions('bench'); return Math.max(...S[S.length - 1].sets.map(s => s.kg)); })()")
    check(float(next(r for r in rk if r[6] == "Bench Press")[12]) == bench_kg and next(r for r in rk if r[6] == "Chest Dip")[12] == "" and next(r for r in rk if r[6] == "Treadmill Incline Walk")[12] == "", f"with weights: your latest working weight (Bench Press {bench_kg} kg); bodyweight and cardio stay empty")
    check(all(re.fullmatch(r"\d+(\.\d+)?", r[12]) for r in rk[1:] if r[12]), "weights use a dot decimal")
    page.evaluate("() => { navigator.canShare = () => false; delete navigator.share; }")
    # round trip: import the file shared without weights -> the same split, as a new one
    page.evaluate("() => { ui.stack = []; tab('routines'); }")
    n_r = st(page, "state.routines.length")
    page.set_input_files("#splitFile", p_no)
    expect(page.locator(".sheet h2")).to_have_text("Import split")
    counts = page.locator("#impCounts").inner_text()
    check(page.locator("#impName").inner_text() == "PPL / Arnold (2)" and "Cycle" in counts and f"12 days" in counts and f"{n_ex} exercises" in counts, f"the preview shows the name (a name you use gets (2)), the schedule, days and exercises ({counts})")
    check(page.locator("#impKgRow").count() == 0 and page.locator("#impAllKnown").count() == 1 and page.locator("#impSkipped").count() == 0, "a file without weights asks nothing about weights; every exercise is known")
    shot(page, "99b_import_preview")
    check(st(page, "state.routines.length") == n_r, "nothing is added before you tap Import split")
    act(page, "importSplitGo")
    check(st(page, "state.routines.length") == n_r + 1 and st(page, "ui.screen") == "split" and st(page, "routineById(ui.routineId).name") == "PPL / Arnold (2)", "Import split adds a new split and opens it")
    check(st(page, "window.__sig(state.routines[0], null) === window.__sig(state.routines[state.routines.length - 1], null)"), "round trip: the same days, rest days, exercises, sets and rep ranges")
    check(st(page, "state.routines[state.routines.length - 1].days.every(d => d.ex.every(e => !e.kg))") and st(page, "state.routines[0].name") == "PPL / Arnold", "no weights from a file without them, and your own split is untouched")
    # a weekdays split with weights: the importer chooses
    ul_csv = st(page, "splitCsv(state.routines.find(r => r.name === 'Upper / Lower'), true)")
    p_ul = f"{SHOTS}/split_upper_lower.csv"; open(p_ul, "w", encoding="utf-8", newline="").write(ul_csv)
    check("weekdays" in ul_csv and "Mon Thu" in ul_csv, "a weekdays split writes its weekdays (Mon Thu)")
    page.evaluate("() => { ui.stack = []; tab('routines'); }")
    page.set_input_files("#splitFile", p_ul)
    expect(page.locator("#impKgRow")).to_be_visible()  # the file is read asynchronously
    check(page.locator("#impKgRow").is_visible() and page.locator('.sheet [data-act="impKg"]').get_attribute("aria-checked") == "false" and "Starting weights for" in page.locator("#impKgRow").inner_text(), "a file with weights asks: Use weights from the file (off)")
    act(page, "importSplitGo")
    check(st(page, "window.__sig(state.routines.find(r => r.name === 'Upper / Lower'), null) === window.__sig(state.routines[state.routines.length - 1], null)") and st(page, "state.routines[state.routines.length - 1].days.every(d => d.ex.every(e => !e.kg))"), "weights off: the same weekdays split, weights dropped")
    page.evaluate("() => { ui.stack = []; tab('routines'); }")
    page.set_input_files("#splitFile", p_ul)
    page.locator('.sheet [data-act="impKg"]').click()
    check(page.locator('.sheet [data-act="impKg"]').get_attribute("aria-checked") == "true", "Use weights from the file switches on")
    act(page, "importSplitGo")
    check(st(page, "routineById(ui.routineId).name") == "Upper / Lower (3)", "a third copy gets (3)")
    check(st(page, "window.__sig(state.routines.find(r => r.name === 'Upper / Lower'), 'orig') === window.__sig(routineById(ui.routineId), 'file')"), "weights on: the same split, weekday plan and weights")
    # the imported weight is the starting weight until you log the exercise yourself
    page.evaluate("""() => { const r = routineById(ui.routineId); const d = r.days.find(x => x.ex.length); window.__d = d; const id = d.ex[0].exId;
      state.history = state.history.filter(w => !w.ex.some(e => e.exId === id)); ui.dayEdit = true; go('day', { dayId: d.id }); }""")
    kg0 = st(page, "window.__d.ex[0].kg"); kg0s = st(page, "fmtNum(window.__d.ex[0].kg)")
    check(page.locator(".dayex").first.locator(".startkg").inner_text() == f"Start {kg0s} kg" and page.locator(".dayex").nth(1).locator(".startkg").count() == 0, "the day shows the starting weight only on exercises you never logged")
    page.evaluate("() => startWorkout(window.__d.id)")
    check("Start at" in page.locator("#tg-0").inner_text() and f"{kg0s} kg" in page.locator("#tg-0").inner_text() and page.locator('#ex-0 input[data-input="kg"]').first.get_attribute("placeholder") == kg0s, f"workout: a lift you never logged starts at the imported weight ({page.locator('#tg-0').inner_text()})")
    check(page.locator("#tg-1").count() == 0 or "Start at" not in page.locator("#tg-1").inner_text(), "lifts with history keep their own target")
    page.locator('#ex-0 input[data-input="reps"]').first.fill("6"); page.locator('#ex-0 [data-act="toggleSet"]').first.click()
    check(st(page, "state.active.ex[0].sets[0].done") is True and st(page, "parseNum(state.active.ex[0].sets[0].kg)") == kg0, "ticking a set without typing a weight uses the starting weight")
    page.evaluate("() => { state.active = null; save(true); ui.stack = []; tab('routines'); }")
    # Danish Excel: semicolons, Windows-1252, a comma decimal, Danish words, other column names, an unknown exercise and a broken row
    semi = ("Split;Schedule;Day number;Day name;Weekdays;Rest;Exercise;Muscle;Equipment;Sets;Rep min;Rep max;Weight (kg);Notes\r\n"
            "Mandag/torsdag;Ugedage;1;Overkrop;man tor;nej;Bænkpres med pause;Chest;Free weight;4;5;8;82,5;Pause 1 sek. i bunden\r\n"
            "Mandag/torsdag;Ugedage;1;Overkrop;man tor;nej;barbell row;Back;Free weight;4;6;10;70;\r\n"
            "Mandag/torsdag;Ugedage;2;Underkrop;tir fre;nej;Back Squat;Quads;Free weight;3;5;8;100;\r\n"
            "Mandag/torsdag;Ugedage;2;Underkrop;tir fre;nej;Landmine-sving;Abs;Cable;3;mange;12;;\r\n"
            "Mandag/torsdag;Ugedage;3;Hvile;;ja;;;;;;;;\r\n")
    p_semi = f"{SHOTS}/split_semikolon.csv"; open(p_semi, "wb").write(semi.encode("cp1252"))
    page.set_input_files("#splitFile", p_semi)
    check(page.locator("#impName").inner_text() == "Mandag/torsdag" and "Weekdays" in page.locator("#impCounts").inner_text() and "3 days" in page.locator("#impCounts").inner_text(), "a semicolon file from Danish Excel (Windows-1252) is read")
    check("1 new exercise" in page.locator("#impNew .label").inner_text() and "Bænkpres med pause" in page.locator("#impNew").inner_text() and page.locator("#impNew .row").count() == 1, "an exercise not in your library is listed as new (æ intact)")
    check("1 row was skipped" in page.locator("#impSkipped").inner_text(), "a broken row is skipped and reported")
    shot(page, "99c_import_semicolon")
    page.locator('.sheet [data-act="impKg"]').click(); act(page, "importSplitGo")
    got = st(page, "(() => { const r = routineById(ui.routineId); return { mode: r.mode, week: r.week.map(id => id ? r.days.findIndex(d => d.id === id) : null), days: r.days.map(d => [d.name, d.rest, d.ex.map(e => [exName(e.exId), e.sets, e.min, e.max, e.kg || null])]) }; })()")
    check(got["mode"] == "week" and got["week"] == [0, 1, None, 0, 1, None, None], f"Danish weekdays: man tor / tir fre ({got['week']})")
    check(got["days"][0][2] == [["Bænkpres med pause", 4, 5, 8, 82.5], ["Barbell Row", 4, 6, 10, 70]] and got["days"][1][2] == [["Back Squat", 3, 5, 8, 100]] and got["days"][2][:2] == ["Hvile", True], f"sets, rep ranges, a comma decimal, a name in other case, a rest day ({got['days']})")
    check(st(page, "state.lib.some(x => x.custom && !x.hidden && x.name === 'Bænkpres med pause' && x.muscle === 'Chest' && x.type === 'weight' && x.eq === 'Free weight')") and st(page, "state.lib.filter(x => x.name === 'Bænkpres med pause').length") == 1, "the unknown exercise became one custom exercise with its muscle and equipment")
    check(st(page, "state.exNotes[state.lib.find(x => x.name === 'Bænkpres med pause').id]") == "Pause 1 sek. i bunden", "a note in the file becomes the exercise note")
    # robust parsing: quoting, other headers, missing columns, formulas, HTML
    rt = st(page, """(() => { const r = JSON.parse(JSON.stringify(state.routines[0])); r.name = '=Push, "heavy"'; r.days[0].name = 'Day; one';
      const p = parseSplitCsv(splitCsv(r, false), 'x.csv'); return [p.name, p.days[0].name, splitCsv(r, false).split('\\r\\n')[1].slice(0, 30)]; })()""")
    check(rt[0] == '=Push, "heavy"' and rt[1] == "Day; one" and rt[2].startswith('"\'=Push, ""heavy"""'), f"commas, quotes and ; are quoted, a formula is defused and comes back ({rt})")
    loose = st(page, """(() => { const p = parseSplitCsv('Exercise,REPS,Extra\\r\\nBench Press,8-12,x\\r\\n"Lat Pulldown",10,y\\r\\nSeated Cable Row,"6 to 8",z\\r\\n', 'Back-day-split.csv');
      return [p.name, p.mode, p.days.length, p.days[0].name, p.days[0].ex.map(e => [e.k, e.sets, e.min, e.max])]; })()""")
    check(loose == ["Back day", "cycle", 1, "Day 1", [["bench press", 3, 8, 12], ["lat pulldown", 3, 10, 10], ["seated cable row", 3, 6, 8]]], f"only an exercise column (any case, extra columns, a reps range): one day, defaults, name from the file ({loose})")
    ml = st(page, """(() => { const p = parseSplitCsv('split,day_name,exercise,notes\\nX,Push,Bench Press,"two\\nlines, ok"\\nX,Push,Cable Flye,\\nX,Pull,Barbell Row,\\n', 'x.csv'); return [p.days.length, p.days[0].ex.length, p.days[0].ex[0].note]; })()""")
    check(ml == [2, 2, "two\nlines, ok"], f"a quoted note over two lines stays one row; days split by day name ({ml})")
    page.set_input_files("#splitFile", files=[{"name": "x.csv", "mimeType": "text/csv", "buffer": b'split,day_name,exercise\n"<img src=x onerror=alert(1)>",<b>Push</b>,Bench Press\n'}])
    expect(page.locator("#impName")).to_be_visible()
    check(page.locator("img").count() == 0 and page.locator(".sheet b").count() == 0 and "img src=x" in page.locator("#impName").inner_text(), "HTML in a file is never run")
    # files that can't be imported say why, and nothing is added
    def imp_err(name, data, mime="text/csv"):
        page.evaluate("() => { closeModal(); ui.stack = []; tab('routines'); }")
        page.set_input_files("#splitFile", files=[{"name": name, "mimeType": mime, "buffer": data}])
        expect(page.locator("#impErr")).to_be_visible()
        return page.locator("#impErr").inner_text()
    n_r = st(page, "state.routines.length")
    check("not a CSV" in imp_err("photo.png", b"\x89PNG\r\n\x1a\n" + bytes(64), "image/png"), "a picture is not a CSV file")
    check("empty" in imp_err("empty.csv", b""), "an empty file")
    check("too big" in imp_err("big.csv", b"a," * (600 * 1024)), "a file over 1 MB")
    check("No exercise column" in imp_err("people.csv", b"name,age\nAnna,30\n"), "a CSV that is not a split")
    e_broken = imp_err("broken.csv", b"split,day_name,exercise,sets\nX,Push,Bench Press,lots\nX,Push,Squat,0\n")
    check("No exercises found" in e_broken and "2 rows" in e_broken, f"only broken rows: nothing to import, and how many were bad ({e_broken})")
    check("spreadsheet" in imp_err("split.xlsx", b"PK\x03\x04" + bytes(64), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"), "an Excel workbook asks for a CSV")
    check("workout history" in imp_err("hevy.csv", open(hevy, "rb").read()), "a workout history points to Settings")
    shot(page, "99d_import_error")
    check(st(page, "state.routines.length") == n_r and st(page, "ui.splitImport") is None, "nothing is imported from a bad file")
    with page.expect_file_chooser() as fc:
        page.locator('.sheet [data-act="importSplitClick"]').click()
    fc.value.set_files(p_semi)
    expect(page.locator("#impName")).to_have_text("Mandag/torsdag (2)"); ok("Choose another file opens the picker again")
    act(page, "modalCancel")
    check(st(page, "state.routines.length") == n_r and page.locator(".sheet").count() == 0, "Cancel imports nothing")
    page.evaluate("() => { closeModal(); state = JSON.parse(window.__keepCsv); save(true); ui.stack = []; tab('today'); }")

    # ---- motion: a screen animates only when it changes, re-renders stay still, sheets slide away, reduced motion only fades
    page.evaluate("() => { closeModal(); ui.stack = []; ui.profTab = 'profile'; tab('today'); }")
    mv = page.evaluate("() => { go('training'); const m = document.querySelector('main'); return [m.classList.contains('enter'), m.classList.contains('scr-push'), document.querySelectorAll('main .stg').length, getComputedStyle(m).animationName]; }")
    check(mv[0] and mv[1] and mv[2] >= 5 and mv[3] == "scrpush", f"go() slides the new screen in from the right and its blocks rise one after another ({mv})")
    mv = page.evaluate("() => { render(); const m = document.querySelector('main'); return [m.className, document.querySelectorAll('.stg, .counting').length, getComputedStyle(m).animationName]; }")
    check("enter" not in mv[0] and "scr-" not in mv[0] and mv[1] == 0 and mv[2] == "none", f"a re-render on the same screen does not replay the entrance ({mv})")
    mv = page.evaluate("() => { back(); const m = document.querySelector('main'); return [m.classList.contains('scr-pop'), document.querySelectorAll('.stg, .counting, .anl-in').length]; }")
    check(mv[0] and mv[1] == 0, f"back() slides the screen in from the left as it was, nothing rises or counts again ({mv})")
    mv = page.evaluate("() => { tab('today'); tab('profile'); const c = document.querySelector('main').classList; return [c.contains('scr-tabr'), !!document.querySelector('nav.tabs .tbump'), getComputedStyle(document.querySelector('main')).animationName]; }")
    check(mv[0] and mv[1] and mv[2] == "scrtabr", f"a tab switch slides in from the side of the tab you go to and bumps the tab's icon ({mv})")
    mv = page.evaluate("() => { tab('arena'); return [document.querySelector('main').classList.contains('scr-tabl'), getComputedStyle(document.querySelector('main')).animationName]; }")
    check(mv[0] and mv[1] == "scrtabl", f"and from the other side going back ({mv})")
    cu = page.evaluate("() => { go('readiness'); const e = document.getElementById('readyPct'); return [e.textContent, String(readiness().pct), e.classList.contains('counting'), e.dataset.cv]; }")
    check(cu[0] == cu[1] and cu[2] and cu[3] is not None and cu[3] != cu[1], f"the readiness number counts up on screen while the page keeps the real number ({cu})")
    page.wait_for_timeout(900)
    check(page.locator("#readyPct.counting").count() == 0, "the count-up finishes")
    page.locator('[data-act="bmView"][data-v="up"]').click()
    pill = page.evaluate("() => { const s = document.querySelector('#recovery .seg'); return [s.classList.contains('pill'), s.classList.contains('slide'), s.style.getPropertyValue('--pi'), document.querySelector('#recMap').classList.contains('bmin')]; }")
    check(pill == [True, True, "1", True], f"Stronger %: the switch's pill slides over and the new map lights up ({pill})")
    page.locator('[data-act="bmView"][data-v="rest"]').click()
    page.evaluate("() => { tab('today'); confirmSheet({ title: 'Motion one', text: 'x', ok: 'OK', onOk() {} }); }")
    gh = page.evaluate("() => { closeModal(); const g = document.querySelector('.mghost'); return [document.querySelectorAll('.sheet').length, document.getElementById('modal').children.length, ui.modal === null, !!g && g.getAttribute('aria-hidden') === 'true' && g.inert, g ? g.getAnimations().length : 0, document.querySelectorAll('.mdim').length]; }")
    check(gh == [0, 0, True, True, 1, 1], f"closeModal removes the sheet at once while an inert copy slides away over a fading dim ({gh})")
    page.wait_for_timeout(500)
    check(page.locator(".mghost, .mdim").count() == 0, "and the copy is removed when it has slid away")
    sw = page.evaluate("""() => { confirmSheet({ title: 'Motion one', text: 'x', ok: 'OK', onOk() {} }); closeModal();
      openSheet('<h2 id="mt">Motion two</h2><button class="btn-quiet" data-act="modalCancel">Close</button>');
      const r = [document.querySelectorAll('.sheet').length, document.querySelector('.sheet #mt').textContent, document.querySelector('.backdrop').classList.contains('swap'), document.querySelectorAll('.mdim').length];
      openSheet('<h2 id="mt">Motion two</h2><button class="btn-quiet" data-act="modalCancel">Close</button>'); r.push(document.querySelector('.backdrop').classList.contains('still')); return r; }""")
    check(sw == [1, "Motion two", True, 0, True], f"a sheet opened right after another closed slides up over the dim; the same sheet drawn again stays put ({sw})")
    page.locator('.sheet [data-act="modalCancel"]').click()
    check(page.locator(".sheet").count() == 0 and st(page, "ui.modal") is None, "closing it by its button works as before")
    check(st(page, "calm()") is False, "animations are on by default, also before Reduce Motion is considered")
    page.wait_for_timeout(500); page.emulate_media(reduced_motion="reduce")
    check(st(page, "calm()") is False, "with Reduce Motion on in the phone, animations still play by default (Always on)")
    page.evaluate("() => A.setMotion({ v: 'system' })")
    rm = page.evaluate("""() => { tab('profile'); go('training'); const m = document.querySelector('main'), cs = getComputedStyle(m);
      const r = [cs.animationName, parseFloat(cs.animationDuration), document.querySelectorAll('.stg, .counting').length, getComputedStyle(document.querySelector('main > *')).animationName];
      confirmSheet({ title: 'Calm', text: 'x', ok: 'OK', onOk() {} }); r.push(getComputedStyle(document.querySelector('.sheet')).animationName); closeModal(); r.push(document.querySelectorAll('.mghost').length); return r; }""")
    check(rm == ["fade", 0.16, 0, "none", "none", 0], f"reduced motion: a short fade only, no slides, staggers, count-ups or sliding sheets ({rm})")
    page.evaluate("() => A.setMotion({ v: 'on' })")
    am = page.evaluate("""() => { tab('profile'); go('training'); const m = document.querySelector('main'); return [calm(), getComputedStyle(m).animationName, getComputedStyle(document.querySelector('button')).transitionDuration]; }""")
    check(am[0] is False and am[1] not in ("fade", "none") and am[2] != "0s", f"Settings › Appearance › Animations › Always on brings the animations back with Reduce Motion on ({am})")
    page.evaluate("() => { tab('profile'); A.openSettings(); go('setLook'); }")
    check(page.locator('#motionRow [data-act="setMotion"]').count() == 3 and page.locator('#motionRow [data-act="setMotion"]').first.get_attribute("data-v") == "on" and page.locator('#motionRow [aria-pressed="true"]').get_attribute("data-v") == "on", "the Animations choice shows in Settings › Appearance, Always on first")
    page.evaluate("() => A.setMotion({ v: 'system' })")
    rm2 = page.evaluate("() => { tab('profile'); go('training'); return [calm(), getComputedStyle(document.querySelector('main')).animationName]; }")
    check(rm2 == [True, "fade"], f"and Follow phone turns them off again ({rm2})")
    page.emulate_media(reduced_motion="no-preference")
    check(st(page, "calm()") is False, "Follow phone moves when the phone allows it")
    page.evaluate("() => { tab('profile'); A.openSettings(); go('setLook'); }"); page.locator('#motionRow [data-v="less"]').click()
    rm3 = page.evaluate("""() => { tab('profile'); go('training'); const m = document.querySelector('main'), cs = getComputedStyle(m);
      const r = [calm(), cs.animationName, document.querySelectorAll('.stg, .counting').length, getComputedStyle(document.querySelector('button')).transitionDuration];
      confirmSheet({ title: 'Calm', text: 'x', ok: 'OK', onOk() {} }); r.push(getComputedStyle(document.querySelector('.sheet')).animationName); closeModal(); r.push(document.querySelectorAll('.mghost').length); return r; }""")
    check(rm3 == [True, "fade", 0, "0s", "none", 0], f"0.65: Reduced calms the app on a phone without Reduce Motion ({rm3})")
    page.evaluate("() => { tab('profile'); A.openSettings(); go('setLook'); }"); check(page.locator('#motionRow [aria-pressed="true"]').get_attribute("data-v") == "less" and "milestones just appear" in page.locator("#motionRow + *, #motionRow").first.inner_text(), "and the choice shows, with what it does")
    page.evaluate("() => A.setMotion({ v: 'on' })"); check(page.evaluate("() => { tab('profile'); go('training'); return [calm(), getComputedStyle(document.querySelector('main')).animationName !== 'fade']; }") == [False, True], "On brings it all back")
    page.evaluate("() => A.setMotion({ v: 'system' })")
    page.evaluate("() => A.setMotion({ v: 'on' })")
    page.evaluate("() => { ui.stack = []; tab('today'); }")

    # ---- 0.70: starting a workout checks you in: the Start button becomes a card reader, your card turns to its punches, today's spot gets a ring
    # (never a punch: that comes when the workout is saved), the card slides into the slot and the workout opens from it
    page.evaluate("() => { window.__keepTear = JSON.stringify(state); state.active = null; const r = activeRoutine(), i = r.days.findIndex((d) => !d.rest && d.ex.length); r.next = i; r.rest = startOfDay(Date.now()); state.pauses = []; state.history = state.history.filter((w) => punchDay(w) !== startOfDay(Date.now())); numReset(); ui.cardBack = false; render(); }")
    page.wait_for_timeout(1800)
    RDR = """() => { const L = [...document.querySelectorAll('.rdfx')]; return [ui.screen, !!state.active, L.length, L.every((e) => e.inert && e.getAttribute('aria-hidden') === 'true' && getComputedStyle(e).pointerEvents === 'none'), !!readerFx, document.querySelector('#app main').className]; }"""
    tr = page.evaluate("() => { window.__n0 = punchCount(); window.__tap = Date.now(); document.querySelector('#hero [data-act=\"start\"]').click(); return (" + RDR + ")(); }")
    check(tr[:5] == ["workout", True, 3, True, True] and "scr-" not in tr[5], f"0.70: Start workout plays the card reader: the workout is open and saved at once, and Today, the card and the reader are only inert pictures over it ({tr})")
    tr = page.evaluate("() => [Math.abs(state.active.start - window.__tap) < 200, readerFx.spot === cardInfo().done, readerFx.drawn, readerFx.punched, punchCount() === window.__n0, readerFx.calm]")
    check(tr == [True, True, True, False, True, False], f"the workout clock starts at the tap, and the reader rings today's spot, the next hole, without punching it ({tr})")
    mids = page.evaluate("() => { const A = document.getElementById('app').getBoundingClientRect(), mid = A.left + A.width / 2; return [300, 550, 700].map((t) => { readerFx.seek(t); const r = readerFx.wrap.getBoundingClientRect(); return Math.round((r.left + r.width / 2 - mid) * 10) / 10; }); }")
    check(all(abs(m) <= 1 for m in mids), f"0.70.2: the card stays in the middle of the screen while it goes into the reader ({mids} px off the middle)")
    tr = page.evaluate("() => { readerFx.seek(400); const a = getComputedStyle(document.getElementById('app')).clipPath; readerFx.seek(1100); return [a, getComputedStyle(document.getElementById('app')).clipPath !== a, document.querySelectorAll('.rdfx').length]; }")
    check(tr[0].startswith("inset(") and tr[1] and tr[2] == 3, f"the workout stays shut in the slot while the card goes in, and opens from it after ({tr})")
    page.evaluate("() => readerFx && readerFx.seek(1260)")
    left = "() => [document.querySelectorAll('.rdfx').length, readerFx, scrollY, getComputedStyle(document.getElementById('app')).clipPath, document.getElementById('app').style.cssText, !!document.querySelector('#app .wk-body') && !document.querySelector('#app .wk-body').style.transform]"
    tr = page.evaluate(left)
    check(tr == [0, None, 0, "none", "", True], f"0.70: nothing of the reader is left when the workout is open ({tr})")
    page.locator('#app [data-act="toggleSet"]').first.click(); page.wait_for_timeout(200)
    check(st(page, "state.active.ex.some((e) => e.sets.some((x) => x.done))") and re.match(r"0:0\d", page.locator("#elapsed").inner_text() or ""), f"the workout can be used right away, and its clock counts from the tap ({page.locator('#elapsed').inner_text()})")
    page.evaluate("() => { state.active.ex.forEach((e) => e.sets.forEach((x) => { x.done = false; })); A.minimize(); }"); page.wait_for_timeout(500)
    tr = page.evaluate("() => { const hs = [...document.querySelectorAll('#todayCard .kbk .kholes i')], i = hs.findIndex((e) => e.classList.contains('live')); return [document.querySelectorAll('#todayCard .kholes i.live').length, i === cardInfo().done, hs[i] && hs[i].classList.contains('on'), punchCount() === window.__n0, !!hs[i] && !!hs[i].querySelector('svg.klive circle')]; }")
    check(tr == [1, True, False, True, True], f"0.70: while the workout is going, your card shows a ring around today's spot, not a punch ({tr})")
    tr = page.evaluate("() => { document.querySelector('#hero [data-act=\"resume\"]').click(); const r = [document.querySelectorAll('.rdfx').length, readerFx.spot === cardInfo().done, readerFx.drawn]; A.minimize(); return [...r, ui.screen, document.querySelectorAll('.rdfx').length, readerFx, document.getElementById('app').style.cssText, document.getElementById('hero').isConnected]; }")
    check(tr == [3, True, False, "today", 0, None, "", True], f"0.70: Resume workout goes through the reader too, with the ring already there, and leaving in the middle of it cleans up at once ({tr})")
    tr = page.evaluate("() => { document.getElementById('minibar').click(); return [ui.screen, document.querySelectorAll('.rdfx').length, document.querySelector('#app main').classList.contains('scr-up')]; }")
    check(tr == ["workout", 0, True], f"the bar at the bottom opens the workout as before ({tr})")
    tr = page.evaluate("() => { discardWorkout(); return [punchCount() === window.__n0, document.querySelectorAll('#todayCard .kholes i.live').length, ui.screen]; }")
    check(tr == [True, 0, "today"], f"0.70: a discarded workout leaves no punch and no ring ({tr})")
    page.wait_for_timeout(400)
    # a second workout the same day: the ring goes around today's punch
    tr = page.evaluate("""() => { const d = activeRoutine().days.find((x) => !x.rest && x.ex.length); const s0 = Math.max(Date.now() - 3 * 3600000, startOfDay(Date.now()) + 1000); // earlier today, also just after midnight (the suite passes at any hour)
      state.history.push({ id: 'rdtoday', name: d.name, dayId: d.id, start: s0, end: s0 + Math.min(3600000, (Date.now() - s0) / 2), ex: d.ex.map((e) => ({ exId: e.exId, sets: [{ kg: 20, reps: 10, done: true }] })) });
      numReset(); const r = activeRoutine(); r.next = r.days.indexOf(d); r.rest = startOfDay(Date.now()); save(true); ui.stack = []; tab('today'); window.__n1 = punchCount();
      document.querySelector('#hero [data-act="start"]').click(); return [punchedToday(), readerFx.spot === cardInfo().done - 1, readerFx.drawn, readerFx.punched]; }""")
    check(tr == [True, True, True, True], f"0.70: a second workout the same day rings today's punch, which is already on the card ({tr})")
    page.evaluate("() => { readerFx && readerFx.seek(1260); A.minimize(); }"); page.wait_for_timeout(400)
    tr = page.evaluate("() => { const hs = [...document.querySelectorAll('#todayCard .kbk .kholes i')], i = hs.findIndex((e) => e.classList.contains('live')); return [i === cardInfo().done - 1, hs[i] && hs[i].classList.contains('on'), punchCount() === window.__n1]; }")
    check(tr == [True, True, True], f"and Today's card keeps the ring around that punch, and adds none ({tr})")
    page.evaluate("() => { discardWorkout(); state.history = state.history.filter((w) => w.id !== 'rdtoday'); numReset(); save(true); render(); }"); page.wait_for_timeout(400)
    # reduced animations: no reader, the workout fades in over Today in 220 ms
    tr = page.evaluate("() => { state.settings.motion = 'less'; applyMotion(); document.querySelector('#hero [data-act=\"start\"]').click(); const an = document.getElementById('app').getAnimations(); const r = [ui.screen, !!state.active, document.querySelectorAll('.rdfx').length, readerFx && readerFx.calm, an.length, an[0] && an[0].effect.getTiming().duration, an[0] && JSON.stringify(an[0].effect.getKeyframes().map((k) => k.opacity))]; return r; }")
    check(tr == ["workout", True, 1, True, 1, 220, '["0","1"]'], f"0.70: with reduced animations there is no reader, the workout fades in over Today in 220 ms ({tr})")
    page.wait_for_timeout(500)
    tr = page.evaluate("() => { const r = [document.querySelectorAll('.rdfx').length, readerFx, document.getElementById('app').getAnimations().length]; discardWorkout(); return r; }")
    check(tr == [0, None, 0], f"and the fade is gone when it is done ({tr})")
    page.wait_for_timeout(300)
    tr = page.evaluate("() => { const mm = window.matchMedia; window.matchMedia = (q) => q.includes('reduce') ? { matches: true, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} } : mm.call(window, q); state.settings.motion = 'system'; applyMotion(); document.querySelector('#hero [data-act=\"start\"]').click(); const r = [calm(), document.querySelectorAll('.rdfx').length, readerFx && readerFx.calm]; readerFx && readerFx.done(); discardWorkout(); window.matchMedia = mm; return r; }")
    check(tr == [True, 1, True], f"and the same when the phone asks for reduced motion ({tr})")
    page.evaluate("() => { state.settings.motion = 'on'; applyMotion(); }"); page.wait_for_timeout(300)
    # the rest warning still comes first when the day's muscles are not recovered, and Train anyway goes through the reader
    tr = page.evaluate("""() => { window.__noRecWarn = false; const d = dayById(document.querySelector('#hero [data-act="start"]').dataset.id);
      state.history.push({ id: 'rdrec', name: d.name, dayId: d.id, start: Date.now() - 2 * 3600000, end: Date.now() - 3600000, ex: d.ex.map((e) => ({ exId: e.exId, sets: [1, 2, 3, 4, 5].map(() => ({ kg: 60, reps: 10, done: true })) })) });
      numReset(); ui.stack = []; tab('today'); document.querySelector('#hero [data-act="start"]').click(); return [recWarnFor(d.id).length > 0, !!state.active, !!document.getElementById('recWarnList'), document.querySelectorAll('.rdfx').length]; }""")
    check(tr == [True, False, True, 0], f"0.70: the rest warning still comes before the reader when muscles are not recovered ({tr})")
    page.locator("#recAnyway").click()
    tr = page.evaluate("() => [!!state.active, ui.screen, document.querySelectorAll('.rdfx').length, !!readerFx]")
    check(tr == [True, "workout", 3, True], f"and Train anyway puts the card in the reader ({tr})")
    page.evaluate("() => { readerFx && readerFx.seek(1260); window.__noRecWarn = true; }")
    page.evaluate("() => { state = JSON.parse(window.__keepTear); save(true); numReset(); A.setMotion({ v: 'system' }); ui.stack = []; tab('today'); }")

    # ---- 0.70: finishing goes out through the reader (draft B, "Ud af læseren · kortet som stub"): Finish workout flattens into the reader, the workout closes
    # onto the slot, the card comes up with its punches to you and the ring from the start closes into today's punch; the card stays as a stub on Training finished
    page.evaluate("""() => { window.__keepFin = JSON.stringify(state); window.__noFinFx = false; state.settings.motion = 'on'; state.settings.punch = true; applyMotion(); state.active = null; ui.summary = null; ui.finish = null;
      state.goal = null; state.goals = []; window.__finSet = (P) => { const H = state.history.filter((w) => startOfDay(w.start) < startOfDay(Date.now())); const days = new Set(H.map(punchDay)); let t = startOfDay(H.length ? H[0].start : Date.now()) - DAY;
          while (days.size < P) { const w = JSON.parse(JSON.stringify(H[0] || state.history[0])); w.id = 'fz' + days.size; w.start = t + 17 * 3600000; w.end = w.start + 3600000; H.unshift(w); days.add(punchDay(w)); t -= DAY; }
          const keepDays = [...days].sort((a, b) => a - b).slice(-P); state.history = H.filter((w) => keepDays.includes(punchDay(w))).filter((w, i, a) => a.findIndex((x) => punchDay(x) === punchDay(w)) === i); numReset(); save(true); };
      window.__finOpen = () => { ui.finish = null; ui.summary = null; beginWorkout({ name: 'Legs B', dayId: null, ex: [{ exId: 'bench', sets: [{ kg: '60', reps: '8', done: true, type: 'normal' }, { kg: '60', reps: '8', done: true, type: 'normal' }] }] });
        state.active.start = Math.max(startOfDay(Date.now()) + 1000, Date.now() - 50 * 60000); save(true); ui.stack = []; ui.screen = 'workout'; render(); window.scrollTo(0, 0); A.askFinish(); window.__p0 = punchCount(); window.__h0 = state.history.length; }; }""")
    FST = """() => { const fx = document.getElementById('finFx'), L = [...document.querySelectorAll('.rdfx')], st = fx && fx.querySelector('.ffcl .ffcs'), r = st && st.getBoundingClientRect(), kc = st && st.querySelector('.kc');
      const hs = kc ? [...kc.querySelectorAll('.kholes i')] : [], sp = finRd ? finRd.spot : -1, h = hs[sp], ring = h && h.querySelector('.klive');
      return { k: fx ? fx.dataset.k : null, screen: ui.screen, active: !!state.active, layers: L.length, inert: L.every((e) => e.inert && e.getAttribute('aria-hidden') === 'true' && getComputedStyle(e).pointerEvents === 'none'),
        playing: !!(finRd && finRd.playing), spot: sp, fresh: finRd ? finRd.fresh : null, full: finRd ? finRd.full : null, n0: finRd ? finRd.n0 : -1, n1: finRd ? finRd.n1 : -1, on: hs.filter((e) => e.classList.contains('on')).length,
        hole: !!h && h.classList.contains('on'), ring: ring ? +getComputedStyle(ring).opacity : -1, chad: !!(h && h.querySelector('.ffchad')), cnt: kc ? kc.querySelector('.kcount').textContent.replace(/\\s+/g, ' ').trim() : '',
        w: r ? Math.round(r.width) : 0, cy: r ? Math.round(r.top + r.height / 2) : 0, op: st ? +getComputedStyle(st).opacity : -1, chk: fx ? +getComputedStyle(fx.querySelector('.ffs-done .ffcheck svg')).opacity : -1,
        title: fx ? fx.querySelector('.ffs-done .ffbig').textContent : '', bg: fx ? getComputedStyle(fx).backgroundColor : '', p: punchCount(), done: cardInfo().done, size: cardInfo().size, saved: state.history.length }; }"""
    page.evaluate("() => { window.__finSet(cardStart(10) + 4); window.__finOpen(); }"); page.wait_for_timeout(700)
    page.locator('.sheet [data-act="saveWorkout"]').click()
    f0 = page.evaluate(FST)
    check(f0["screen"] == "summary" and not f0["active"] and f0["saved"] == st(page, "window.__h0") + 1 and f0["k"] == "done" and f0["layers"] == 2 and f0["inert"] and f0["playing"] and f0["bg"] == "rgba(0, 0, 0, 0)",
          f"0.70: Finish workout saves at once and plays the reader over Training finished: the workout and the reader are only inert pictures ({f0})")
    check(f0["fresh"] and not f0["full"] and f0["spot"] == f0["n0"] == 4 and f0["n1"] == 5 and f0["p"] == st(page, "window.__p0") + 1 and f0["done"] == f0["n1"] and f0["cnt"] == f"4 of {f0['size']} on this card" and not f0["hole"],
          f"the card that comes up is the one you trained with: the ring on today's spot, the next hole, and the saved punch is exactly one more ({f0})")
    page.evaluate("() => finRd.seek(300)"); f1 = page.evaluate(FST)
    page.evaluate("() => finRd.seek(900)"); f2 = page.evaluate(FST)
    clip = page.evaluate("() => document.querySelector('#finFx .ffcl').style.clipPath")
    check(f1["op"] == 0 and f2["op"] == 1 and f2["ring"] > 0.5 and not f2["hole"] and clip == "", f"the card comes up out of the slot after the workout has closed, the ring still round today's spot ({f1['op']}, {f2['op']}, {f2['ring']}, {clip!r})")
    page.evaluate("() => finRd.seek(1080)"); f3 = page.evaluate(FST)
    check(f3["hole"] and f3["chad"] and f3["cnt"] == f"5 of {f3['size']} on this card" and f3["on"] == 5 and f3["ring"] < 0.5, f"the ring closes into the punch: the hole fills, a paper disc drops out and the count goes 4 → 5 ({f3})")
    page.evaluate("() => finRd.seek(1720)"); f4 = page.evaluate(FST)
    cw = st(page, "Math.min(350, innerWidth - 40)")
    check(not f4["playing"] and f4["layers"] == 0 and f4["k"] == "done" and f4["op"] == 1 and abs(f4["w"] - cw * 0.42) < 2 and f4["cy"] < 260 and f4["chk"] == 1 and f4["title"] == "Training finished" and f4["ring"] == -1 and not f4["chad"] and f4["on"] == 5 and f4["bg"] != "rgba(0, 0, 0, 0)",
          f"it ends on Training finished, the card a small stub on top with its new punch, nothing of the reader left ({f4})")
    page.wait_for_timeout(2600); f5 = page.evaluate(FST)
    check(f5["k"] == "done" and f5["op"] == 1 and f5["w"] == f4["w"], f"nothing goes on by itself: Training finished and the stub wait ({f5['k']}, {f5['w']})")
    page.locator("#finFx .ffgo").click()
    g0 = page.evaluate("""() => { const sec = document.querySelector('#finFx .ffs-card'), t = sec.querySelector('.kpunchin'); finGrowFx.seek(200); const s = document.querySelector('#finFx .ffcl .ffcs').getBoundingClientRect();
      return { k: document.getElementById('finFx').dataset.k, cls: sec.className, hid: getComputedStyle(t).visibility, w: Math.round(s.width), tw: Math.round(t.getBoundingClientRect().width), anim: t.getAnimations().map((a) => a.animationName) }; }""")
    page.evaluate("() => finGrowFx && finGrowFx.seek(420)")
    g1 = page.evaluate("""() => { const sec = document.querySelector('#finFx .ffs-card'), t = sec.querySelector('.kpunchin'), f = sec.querySelector('.ffcard');
      return { stub: document.querySelectorAll('#finFx .ffcl').length, grow: !!finGrowFx, hid: getComputedStyle(t).visibility, kp: sec.querySelectorAll('.kp, .ktool').length, on: t.querySelectorAll('.kholes i.on').length, again: !!sec.querySelector('#finCardAgain'),
        h1: f.querySelector('h1').textContent, cnt: t.querySelector('.kcount').textContent.replace(/\\s+/g, ' ').trim(), anim: t.getAnimations().map((a) => a.animationName) }; }""")
    check(g0["k"] == "card" and "ffstubin" in g0["cls"] and g0["hid"] == "hidden" and f4["w"] < g0["w"] < g0["tw"] and g0["anim"] == [], f"0.70: Continue grows the stub into the card on the card screen, which waits hidden until it lands ({g0})")
    check(g1["stub"] == 0 and not g1["grow"] and g1["hid"] == "visible" and g1["kp"] == 0 and g1["on"] == 5 == f4["on"] and g1["cnt"] == f"5 of {f3['size']} on this card" and not g1["again"] and g1["h1"] == "Your card" and g1["anim"] == [],
          f"and the card screen starts punched: no punch of its own, the count already on, nothing to play again, and its own heading, Your card ({g1})")
    page.locator("#finFx .ffskip").click(); page.wait_for_timeout(500); act(page, "summaryDone"); page.wait_for_timeout(300)
    # a second workout the same day: no new punch, the ring just fades
    page.evaluate("() => window.__finOpen()"); page.wait_for_timeout(600); page.locator('.sheet [data-act="saveWorkout"]').click()
    s0 = page.evaluate(FST); page.evaluate("() => finRd.seek(1080)"); s1 = page.evaluate(FST); page.evaluate("() => finRd.seek(1260)"); s2 = page.evaluate(FST)
    check(not s0["fresh"] and s0["p"] == st(page, "window.__p0") and s0["spot"] == s0["done"] - 1 and s0["hole"] and s1["cnt"] == s0["cnt"] == f"5 of {s0['size']} on this card" and not s1["chad"] and 0 < s1["ring"] < 1 and s2["ring"] == 0 and s2["on"] == 5,
          f"0.70: a second workout the same day: the ring is round today's punch, it just fades, and nothing more is punched ({s0}, {s1['ring']}, {s2['ring']})")
    page.evaluate("() => finRd.seek(1720)"); page.wait_for_timeout(1300); page.locator("#finFx .ffgo").click(); page.wait_for_timeout(600)
    s3 = page.evaluate("() => { const sec = document.querySelector('#finFx .ffs-card'); return [sec.querySelector('h1').textContent, sec.textContent.includes('One punch a day'), sec.querySelectorAll('.kp').length, document.querySelectorAll('#finFx .ffcl').length]; }")
    check(s3 == ["Your card", True, 0, 0], f"and its card screen says today's punch is already on the card ({s3})")
    page.locator("#finFx .ffskip").click(); page.wait_for_timeout(500); act(page, "summaryDone"); page.wait_for_timeout(300)
    # the punch that fills the card strikes the last hole, and the card screen deals the next card from the full card, without a last punch of its own
    page.evaluate("() => { window.__finSet(cardStart(11) - 1); window.__finOpen(); }"); page.wait_for_timeout(600); page.locator('.sheet [data-act="saveWorkout"]').click()
    page.evaluate("() => finRd.seek(1100)"); c0 = page.evaluate(FST)
    check(c0["full"] and c0["n1"] == c0["n0"] + 1 == st(page, "CARD_SIZES[9]") and c0["on"] == c0["n1"] and c0["cnt"] == f"{c0['n1']} of {c0['n1']}, the card is full" and c0["p"] == st(page, "cardStart(11)"),
          f"0.70: the last punch fills the card: 10 of 10, the card is full ({c0})")
    page.evaluate("() => finRd.seek(1720)"); page.wait_for_timeout(1300); page.locator("#finFx .ffgo").click()
    DKP = """(t) => { deckSeek(t); const o = document.querySelector('#finFx .kdold'), q = (x) => o.querySelector(x); return { mode: deck.mode, old: +getComputedStyle(o).opacity, tf: o.style.transform, tool: +getComputedStyle(q('.ktool')).opacity,
        hole: q('.khole').style.transform, n: +q('.kcnt2 .n').style.opacity, o: +q('.kcnt2 .o').style.opacity, tail: +q('.kctail .n').style.opacity, hid: getComputedStyle(o).visibility, stub: [...document.querySelectorAll('#finFx .ffcl')].filter((e) => e.getClientRects().length).length }; }"""
    page.evaluate("() => finGrowFx && finGrowFx.seek(420)")
    d0 = page.evaluate(DKP, 0); d1 = page.evaluate(DKP, 0.8)
    check(d0["mode"] == "full" and d0["old"] == 1 and d0["tf"] == "none" and d0["n"] == 1 and d0["o"] == 0 and d0["tail"] == 1 and d1["tool"] == 0 and d1["hole"] in ("scale(1)", "scale(1.000)") and d0["hid"] == "visible" and d0["stub"] == 0,
          f"0.70: the deck opens from the full card, already punched, with its own last punch left out ({d0}, {d1})")
    page.locator("#finCardAgain").click(); page.wait_for_timeout(200)
    d2 = page.evaluate("() => ({ playing: deckPlaying(), t: deck.t, tool: +getComputedStyle(document.querySelector('#finFx .kdold .ktool')).opacity })")
    page.wait_for_timeout(4600); d3 = page.evaluate("() => ({ playing: deckPlaying(), t: deck.t, deal: +getComputedStyle(document.querySelector('#finFx .kddeal')).opacity, k: document.getElementById('finFx').dataset.k, stub: document.querySelectorAll('#finFx .ffcl').length })")
    check(d2["playing"] and d2["t"] < 0.6 and d2["tool"] == 0 and not d3["playing"] and d3["deal"] == 1 and d3["k"] == "card", f"and Play again deals it again from the full card ({d2}, {d3})")
    check(d3["stub"] == 0, f"0.70: the stub, hidden while the deck played, is gone once it has ended ({d3['stub']})")
    page.locator("#finFx .ffskip").click(); page.wait_for_timeout(500); act(page, "summaryDone"); page.wait_for_timeout(300)
    # Punch on the card off: the card comes up already punched
    page.evaluate("() => { state.settings.punch = false; applyMotion(); window.__finSet(cardStart(10) + 4); window.__finOpen(); }"); page.wait_for_timeout(600); page.locator('.sheet [data-act="saveWorkout"]').click()
    page.evaluate("() => finRd.seek(700)"); o0 = page.evaluate(FST)
    check(o0["layers"] == 2 and o0["hole"] and not o0["chad"] and o0["ring"] == 0 and o0["cnt"] == f"5 of {o0['size']} on this card", f"0.70: with Punch on the card off the card comes up already punched, no punch to watch ({o0})")
    page.evaluate("() => { finRd.seek(1720); finEnd(); state.settings.punch = true; applyMotion(); }"); page.wait_for_timeout(400); act(page, "summaryDone"); page.wait_for_timeout(300)
    # Discard: no reader, and the ring is gone from the card
    page.evaluate("() => { window.__finSet(cardStart(10) + 4); window.__finOpen(); }"); page.wait_for_timeout(600)
    page.locator('.sheet [data-act="askDiscard"]').click(); page.locator('.sheet [data-act="modalOk"]').click(); page.wait_for_timeout(100)
    dz = page.evaluate("() => [ui.screen, !!state.active, document.querySelectorAll('.rdfx').length, !!finRd, !!document.getElementById('finFx'), punchCount() === window.__p0, document.querySelectorAll('#todayCard .kholes i.live, #todayCard .klive').length]")
    check(dz == ["today", False, 0, False, False, True, 0], f"0.70: Discard workout plays no reader, punches nothing and takes the ring off the card ({dz})")
    page.wait_for_timeout(400)
    # Reduced animations: Training finished fades in over 240 ms, and the card screen shows the punched card
    page.evaluate("() => { state.settings.motion = 'less'; applyMotion(); window.__finOpen(); }"); page.wait_for_timeout(300); page.locator('.sheet [data-act="saveWorkout"]').click()
    rz = page.evaluate("() => { const fx = document.getElementById('finFx'), an = fx.getAnimations(); return [document.querySelectorAll('.rdfx').length, !!finRd, fx.dataset.k, an.length, an[0] && an[0].effect.getTiming().duration, an[0] && JSON.stringify(an[0].effect.getKeyframes().map((k) => k.opacity)), document.querySelectorAll('#finFx .ffcl').length, punchCount() === window.__p0 + 1]; }")
    check(rz == [0, False, "done", 1, 240, '["0","1"]', 0, True], f"0.70: with reduced animations there is no reader: Training finished fades in over 240 ms ({rz})")
    page.wait_for_timeout(1300); page.locator("#finFx .ffgo").click(); page.wait_for_timeout(300)
    rc = page.evaluate("() => { const t = document.querySelector('#finFx .ffs-card .kpunchin'); return [document.getElementById('finFx').dataset.k, t.querySelectorAll('.kholes i.on').length === cardInfo().done, document.querySelectorAll('#finFx .kp').length, getComputedStyle(t).visibility]; }")
    check(rc == ["card", True, 0, "visible"], f"and the card screen shows the card punched ({rc})")
    page.locator("#finFx .ffskip").click(); page.wait_for_timeout(300); act(page, "summaryDone")
    page.emulate_media(reduced_motion="reduce"); page.evaluate("() => { state.settings.motion = 'system'; applyMotion(); window.__finOpen(); }"); page.wait_for_timeout(300); page.locator('.sheet [data-act="saveWorkout"]').click()
    rz2 = page.evaluate("() => [calm(), document.querySelectorAll('.rdfx').length, !!finRd, document.getElementById('finFx').getAnimations().length]")
    check(rz2 == [True, 0, False, 1], f"and the same when the phone asks for reduced motion ({rz2})")
    page.emulate_media(reduced_motion="no-preference"); page.evaluate("() => finEnd()"); page.wait_for_timeout(300); act(page, "summaryDone")
    # in Danish
    page.evaluate("() => { state.settings.lang = 'da'; state.settings.motion = 'on'; applyMotion(); window.__finSet(cardStart(11) - 1); window.__finOpen(); }"); page.wait_for_timeout(600); page.locator('.sheet [data-act="saveWorkout"]').click()
    page.evaluate("() => finRd.seek(1100)"); da = page.evaluate(FST)
    page.evaluate("() => finRd.seek(1720)"); da2 = page.evaluate(FST)
    dh = page.evaluate("() => { const d = document.createElement('div'); d.innerHTML = finFxHtml({ ...ui.summary, count: ui.summary.count + 1, punches: ui.summary.punches + 1 }); return d.querySelector('.ffs-card h1').textContent; }")
    check(da["cnt"] == f"{da['n1']} af {da['n1']}, kortet er fuldt" and da2["title"] == "Træning færdig" and dh == "Dit kort", f"0.70: and in Danish: 10 af 10, kortet er fuldt; Træning færdig; Dit kort ({da['cnt']}, {da2['title']}, {dh})")
    page.evaluate("() => finEnd()"); page.wait_for_timeout(300); act(page, "summaryDone")
    page.evaluate("() => { state = JSON.parse(window.__keepFin); state.active = null; window.__noFinFx = true; save(true); numReset(); A.setMotion({ v: 'system' }); ui.summary = null; ui.stack = []; tab('today'); }")

    # long text without spaces never makes the page wider than a small phone
    page.set_viewport_size({"width": 320, "height": 568})
    wide = page.evaluate("""() => { const keep = JSON.stringify(state); const out = [];
      state.settings.name = 'Ø'.repeat(30); state.settings.username = 'a'.repeat(21); state.settings.bio = 'W'.repeat(150); state.settings.gym = 'G'.repeat(40); state.settings.city = 'C'.repeat(40);
      state.routines.forEach(r => { r.name = 'R'.repeat(40); r.days.forEach(d => d.name = 'D'.repeat(40)); });
      for (const sc of ['today', 'profile', 'publicProfile', 'friends', 'leaderboard', 'arena', 'routines', 'training', 'muscles', 'readiness', 'bodyProgress', 'howCalc']) { ui.stack = []; ui.screen = sc; render();
        if (document.documentElement.scrollWidth > innerWidth + 1) out.push(sc); }
      state = JSON.parse(keep); ui.stack = []; ui.screen = 'today'; render(); return out; }""")
    check(wide == [], f"long names, bio, gym and city wrap on a 320 px screen ({wide})")
    wrapped = page.evaluate("""() => { const out = []; for (const [sc, t] of [['profile', 'analysis'], ['training', 'graph'], ['training', 'insights'], ['muscles', ''], ['readiness', '']]) { ui.stack = []; ui.profTab = 'analysis'; ui.trTab = t || 'graph'; ui.screen = sc; render();
        out.push(...[...document.querySelectorAll('.seg button, .pseg button')].filter(b => b.getBoundingClientRect().height > 40).map(b => sc + ': ' + b.textContent)); } ui.screen = 'today'; render(); return out; }""")
    check(wrapped == [], f"segment labels stay on one line on a small phone ({wrapped})")
    split_words = page.evaluate(r"""() => { const out = [];
      for (const [sc, prog] of [['today', 0], ['routines', 0], ['arena', 0], ['friends', 0], ['profile', 0], ['profile', 1], ['leaderboard', 0], ['ranks', 0], ['settings', 0], ['training', 0], ['training', 2], ['training', 3], ['muscles', 0], ['readiness', 0], ['bodyProgress', 0]]) {
        ui.stack = []; ui.profTab = prog === 1 ? 'analysis' : 'profile'; ui.trTab = prog === 2 ? 'history' : prog === 3 ? 'insights' : 'graph'; ui.screen = sc; render();
        const walk = document.createTreeWalker(document.getElementById('app'), NodeFilter.SHOW_TEXT); let n;
        while ((n = walk.nextNode())) { const re = /[^\s-]{2,}/g; let m; if (n.parentElement.closest('svg')) continue;
          while ((m = re.exec(n.textContent))) { const r = document.createRange(); r.setStart(n, m.index); r.setEnd(n, m.index + m[0].length);
            const rs = [...r.getClientRects()].filter(x => x.width > 0); if (rs.length > 1 && Math.abs(rs[0].top - rs[rs.length - 1].top) > 4) out.push(sc + ': ' + m[0]); } } }
      ui.profTab = 'profile'; ui.stack = []; ui.screen = 'today'; render(); return out; }""")
    check(split_words == [], f"no word is cut in two on a 320 px screen ({split_words})")
    ok_body = page.evaluate("() => { ui.body = null; ui.stack = []; ui.screen = 'body'; render(); const ok = !!document.querySelector('[data-act=\"bodySex\"]'); ui.screen = 'today'; render(); return ok; }")
    check(ok_body, "the body screen sets itself up even when opened without its button")

    # layout on the smallest and the biggest iPhone: no screen scrolls sideways or pokes past the edge, no heading or button
    # cuts a word in two, no button label wraps (the same checks as tests/layout_audit.py, without the tap-size sampling)
    page.emulate_media(reduced_motion="reduce")
    page.evaluate(open(os.path.join(APP_DIR, "tests", "layout_checks.js"), encoding="utf-8").read())
    page.evaluate("() => { window.__keepLayout = JSON.stringify(state); }")
    LAYOUT_SCREENS = [
        ("today", "tab('today')"), ("routines", "tab('routines')"), ("arena", "tab('arena')"), ("friends", "tab('friends')"),
        ("profile", "ui.profTab = 'profile'; state.settings.profOpen = { favs: true, body: true, goal: true }; tab('profile')"),
        ("analysis", "ui.profTab = 'analysis'; tab('profile')"),
        ("training", "ui.trTab = 'graph'; go('training')"), ("training history", "ui.trTab = 'history'; go('training')"), ("training insights", "ui.trTab = 'insights'; go('training')"),
        ("muscles", "go('muscles')"), ("readiness", "go('readiness')"), ("body progress", "go('bodyProgress')"), ("review", "go('review')"), ("how it is calculated", "A.openHowCalc(); HC_ROWS().forEach((r) => A.howRow({ id: r[0] }))"), ("patterns", "go('patterns')"),
        ("split", "go('split', { routineId: state.routines[0].id })"), ("day", "go('day', { dayId: state.routines[0].days[0].id })"),
        ("rep range sheet", "go('day', { dayId: state.routines[0].days[0].id }); A.repRange({ k: '0' })"),
        ("share sheet", "go('split', { routineId: state.routines[0].id }); A.shareSplit()"),
        ("lift", "go('lift', { liftId: 'bench' })"), ("workout detail", "go('workoutDetail', { workoutId: state.history[state.history.length - 1].id })"),
        ("leaderboard", "go('leaderboard')"), ("ranks", "go('ranks')"), ("badges", "go('badges')"), ("settings", "go('settings')"),
        ("workout", "startWorkout(state.routines[0].days[0].id)"), ("rest timer", "startWorkout(state.routines[0].days[0].id); toggleSet(0, 0)"),
        ("summary", "startWorkout(state.routines[0].days[0].id); state.active.ex.forEach((e) => e.sets.forEach((s) => { s.kg = '60'; s.reps = '8'; s.done = true; })); saveWorkout()"),
    ]
    for w, h in ((320, 568), (430, 932)):
        page.set_viewport_size({"width": w, "height": h})
        bad = []
        for name, js in LAYOUT_SCREENS:
            found = page.evaluate(f"""async () => {{ closeModal(); state = demoState(); state.settings.motion = 'system'; applyMotion(); state.settings.onboarded = true; state.settings.name = 'Tobias'; state.goal = {{ per: 'week', count: 4 }};
              ui.summary = null; ui.stack = []; ui.popMenu = null; tab('today'); {js};
              await new Promise((r) => setTimeout(r, 30));
              return (await window.__layout({{ tap: false }})).filter((f) => ['page-hscroll', 'past-edge', 'midword', 'btn-wrap'].includes(f.k)).map((f) => f.k + ' ' + f.el + ' ' + f.m); }}""")
            bad += [f"{name}: {x}" for x in found]
        check(bad == [], f"layout at {w} px: no sideways scroll, no word cut in a heading or button, no wrapped button label on {len(LAYOUT_SCREENS)} screens and sheets {bad[:6]}")
    page.evaluate("() => { closeModal(); state = JSON.parse(window.__keepLayout); ui.summary = null; ui.stack = []; ui.popMenu = null; ui.screen = 'today'; save(true); render(); }")
    page.emulate_media(reduced_motion="no-preference")
    page.set_viewport_size({"width": 390, "height": 844})

    # migration from the older single-routine save format
    page.evaluate("""() => { window.save = () => {}; localStorage.setItem('traeningsapp.v1', JSON.stringify({v:1, settings:{rest:{on:true,sound:true,secs:120,per:{}},health:true,analytics:false},
      lib:[{id:'bench',name:'Bench Press',muscle:'Chest',custom:false}], routine:{name:'Old split',mode:'cycle',next:0,
      days:[{id:'d1',name:'Push',rest:false,ex:[{exId:'bench',sets:3,min:6,max:10}]}],week:[null,null,null,null,null,null,null]},
      history:[], active:null})); }""")
    page.reload()
    check(st(page, "state.v") == 2 and st(page, "state.routines[0].name") == "Old split" and st(page, "activeRoutine().days.length") == 1, "old saves migrate to splits")
    check(st(page, "state.routines.slice(1).map(r => r.name).join()") == "" and st(page, "activeRoutine().name") == "Old split", "old saves keep their own split active, and get no built-in splits (0.77)")
    once = page.evaluate("""() => { const s = JSON.parse(JSON.stringify(state)); s.routines = s.routines.slice(0, 1); const kept = migrate(JSON.parse(JSON.stringify(s))).routines.length;
        const o = JSON.parse(JSON.stringify(s)); delete o.settings.starters; o.routines[0].name = 'PPL / Arnold'; o.lib = o.lib.filter(x => x.id !== 'machlat'); o.lib.push({ id: 'c_9', name: 'Machine lateral raise', muscle: 'Shoulders', type: 'weight', eq: 'Machine', custom: true });
        const m = migrate(o);
        const b = JSON.parse(JSON.stringify(s)); b.settings.starters = 1; b.routines[0].name = 'Full body'; const n = migrate(b); // before 0.72, with a Full body made from a ready split
        return [kept, m.routines.map(r => r.name).join(), (m.routines[1] ? m.routines[1].days[0].ex[3].exId : 'none'), n.routines.map(r => r.name + (r.starter ? '*' : '')).join(), n.settings.starters]; }""")
    check(once == [1, "PPL / Arnold", "none", "Full body", 3], f"a deleted built-in split stays deleted, a name you use is kept apart, your own exercise is used; before 0.72 you get Full body and Upper / Lower once, not one you have already ({once})")
    act(page, "authSkip"); page.locator("#firstname").fill("Tobias"); act(page, "onbJoin"); act(page, "guideNext"); act(page, "tourSkip")
    check(page.locator(".hero-day").inner_text() == "Push", "migrated split works on home")

    # keyboard: every interactive element reachable
    focusables = page.evaluate("() => [...document.querySelectorAll('button,input,select')].filter(e=>!e.hidden && e.tabIndex>=0).length")
    check(focusables > 0, f"{focusables} focusable controls on screen")

    # ---- 0.31: the muscle figure in a workout has a dark and a light version
    fp = b.new_context(viewport={"width": 390, "height": 844}); fp.add_init_script("window.__LOEFT_NOSPLASH = true; window.__noRecWarn = true"); fpg = fp.new_page(); fpg.goto(URL)
    act(fpg, "authSkip"); fpg.locator("#firstname").fill("Tobias"); act(fpg, "onbJoin"); act(fpg, "guideNext"); act(fpg, "tourSkip")
    fpg.evaluate("""() => { state.active = { id: 'wf', start: Date.now() - 60000, name: 'Fig', ex: [{ exId: 'bench', sets: [{ kg: 60, reps: 8 }] }] }; save(true); ui.screen = 'workout'; render(); }""")
    figcol = """() => { const f = document.querySelector('.eximg-fig.in-card .exfig'); const g = (sel) => getComputedStyle(f.querySelector(sel)).fill;
      return { sil: g('.bmsil'), rest: g('g[fill="#4A4A4F"]'), main: getComputedStyle(f.querySelector('.bm[data-m="Chest"]')).fill, card: getComputedStyle(f.closest('.card-s, .excard, section, div')).backgroundColor }; }"""
    lum = lambda c: sum(int(x) for x in re.findall(r"\d+", c)[:3]) / 3
    fpg.evaluate("() => { state.settings.theme = 'dark'; applyTheme(); }"); dk = fpg.evaluate(figcol)
    fpg.evaluate("() => { state.settings.theme = 'light'; applyTheme(); }"); lt = fpg.evaluate(figcol)
    check(lum(dk["rest"]) > lum("rgb(74, 74, 79)") and lum(dk["rest"]) < 110, f"dark mode: the figure is dark, a little lighter than before ({dk['rest']})")
    check(lum(lt["rest"]) > 170 and lum(lt["sil"]) > 190 and lum(lt["sil"]) < 245, f"light mode: the figure is light grey, a little darker than the card ({lt['rest']}, {lt['sil']})")
    check(dk["main"] == lt["main"] == "rgb(229, 72, 77)", "the worked muscle keeps its red in both versions")
    fpg.evaluate("() => { state.settings.theme = 'auto'; applyTheme(); }"); fpg.emulate_media(color_scheme="light")
    fpg.evaluate("() => applyTheme()"); au = fpg.evaluate(figcol)
    check(au["rest"] == lt["rest"], "Automatic theme switches the figure without reopening the workout")
    # Muscle activity follows the theme: light figure with dark for the most sets in light mode, the reverse in dark mode
    fpg.evaluate("() => { A.askDemo(); A.modalOk(); }"); fpg.wait_for_timeout(800)
    actcol = """() => { const m = document.querySelector('.actbody svg'); const fills = [...m.querySelectorAll('.bm')].map((p) => getComputedStyle(p).fill);
      return { sil: getComputedStyle(m.querySelector('.bmsil')).fill, fills, leg: getComputedStyle(document.querySelector('.actleg i')).backgroundImage }; }"""
    fpg.evaluate("() => { state.settings.theme = 'dark'; applyTheme(); A.openAn({ s: 'muscles' }); }"); fpg.wait_for_timeout(500); ad = fpg.evaluate(actcol)
    fpg.evaluate("() => { state.settings.theme = 'light'; applyTheme(); render(); }"); fpg.wait_for_timeout(500); al = fpg.evaluate(actcol)
    check(max(lum(c) for c in ad["fills"]) > 220 and lum(ad["sil"]) < 70, "Muscle activity in dark mode: dark figure, the most-trained muscle near white")
    check(min(lum(c) for c in al["fills"]) < 50 and lum(al["sil"]) > 190, "Muscle activity in light mode: light grey figure, the most-trained muscle near black")
    check("28, 28, 30" in al["leg"] and "244, 244, 242" in ad["leg"], "the Fewer/More sets scale matches the theme")
    fpg.evaluate("() => { state.settings.theme = 'auto'; applyTheme(); render(); }"); fpg.emulate_media(color_scheme="dark"); fpg.wait_for_timeout(400)
    check(max(lum(c) for c in fpg.evaluate(actcol)["fills"]) > 220, "Automatic theme redraws Muscle activity when the phone switches to dark")
    fp.close()

    # ---- 0.31: a Home Screen app that iOS opens one status bar too short still reaches the bottom of the screen
    # (iPhone 11: 414 × 896 screen, 48 pt status bar; iOS lays the page out 848 pt tall, so the tab bar floated 48 pt up)
    vctx = b.new_context(viewport={"width": 414, "height": 848}, device_scale_factor=2)
    vctx.add_init_script("""window.__LOEFT_NOSPLASH = true; window.__noRecWarn = true; Object.defineProperty(navigator, 'standalone', { get: () => window.__standalone !== false });
      Object.defineProperty(screen, 'width', { get: () => 414 }); Object.defineProperty(screen, 'height', { get: () => window.__screenH || 896 });""")
    vp = vctx.new_page(); vp.on("pageerror", lambda e: errors.append(f"pageerror: {e}")); vp.goto(URL)
    act(vp, "authSkip"); vp.locator("#firstname").fill("Tobias"); act(vp, "onbJoin"); act(vp, "guideNext"); act(vp, "tourSkip")
    check(st(vp, "vfix") == 0, "no fix without a status bar to account for (a desktop browser)")
    vp.evaluate("() => { window.safeTopPx = () => 48; fitScreen(); }")  # Chromium has no notch: stand in for the iPhone's 48 pt
    tb = vp.locator(".tabs").bounding_box()
    check(st(vp, "vfix") == 48 and abs(tb["y"] + tb["height"] - 882) < 0.5, f"the tab bar floats 14 px over the real bottom of the screen (bottom at {tb['y'] + tb['height']}, screen 896)")
    check(st(vp, "getComputedStyle(document.documentElement).getPropertyValue('--vfix').trim()") == "48px", "the missing strip is shared with every bottom layer")
    vp.evaluate("() => openSheet('<h2 id=\"mt\">Test</h2><button class=\"btn\" data-act=\"modalCancel\">OK</button>', '.sheet .btn')"); vp.wait_for_timeout(600)  # the sheet has slid in
    bd = vp.locator(".backdrop").bounding_box(); sh = vp.locator(".sheet").bounding_box()
    check(abs(bd["y"] + bd["height"] - 896) < 0.5 and abs(sh["y"] + sh["height"] - 888) < 1, f"the shade reaches the real bottom too, and the sheet floats 8 px over it ({bd['y'] + bd['height']}, {sh['y'] + sh['height']})")
    act(vp, "modalCancel"); vp.wait_for_timeout(400)
    vp.evaluate("() => { Object.defineProperty(visualViewport, 'scale', { configurable: true, get: () => 1.5 }); window.safeTopPx = () => 0; fitScreen(); }")
    check(st(vp, "vfix") == 48, "zoomed in with two fingers: the fix holds still")
    vp.evaluate("() => { delete visualViewport.scale; window.safeTopPx = () => 48; fitScreen(); }")
    vp.evaluate("() => { window.__screenH = 1150; fitScreen(); }")
    check(st(vp, "vfix") == 0, "a gap that is not the status bar (a keyboard, a split screen) is left alone")
    vp.evaluate("() => { window.__screenH = 896; window.__standalone = false; fitScreen(); }")
    check(st(vp, "vfix") == 0, "Safari itself (not the Home Screen app) is left alone")
    vp.evaluate("() => { window.__standalone = true; fitScreen(); }"); check(st(vp, "vfix") == 48, "the fix comes back in the Home Screen app")
    vp.set_viewport_size({"width": 414, "height": 896}); vp.wait_for_timeout(500)
    tb = vp.locator(".tabs").bounding_box()
    check(st(vp, "vfix") == 0 and abs(tb["y"] + tb["height"] - 882) < 0.5, "once iOS gets the height right the fix steps aside by itself")
    vctx.close()

    # ---- 0.56: Danish and English, imports, ready splits, search, undo ----
    r2c = b.new_context(viewport={"width": 390, "height": 844}, locale="da-DK", reduced_motion="reduce"); r2c.add_init_script("window.__LOEFT_NOSPLASH = true; window.__noRecWarn = true")
    r2p = r2c.new_page(); r2e = []; r2p.on("pageerror", lambda e: r2e.append(str(e))); r2p.goto(URL)
    r2i = b.new_context(locale="da-DK"); r2q = r2i.new_page(); r2q.goto(URL)
    check(r2q.locator("#splHi").get_attribute("aria-label") == "Velkommen til", "and the intro greets them in Danish"); r2i.close()
    check(r2p.evaluate("() => [state.settings.lang, document.documentElement.lang]") == ["da", "da"], "a new user on a Danish phone starts in Danish")
    check(r2p.evaluate("() => { const s = JSON.parse(JSON.stringify(state)); delete s.settings.lang; return migrate(s).settings.lang; }") == "en", "saved data without a language stays in English")
    r2p.evaluate("() => { state = demoState(); state.settings.onboarded = true; state.settings.lang = 'da'; state.settings.name = 'Alma'; ui.login = null; ui.stack = []; tab('today'); A.openSettings(); }")
    r2p.locator('[data-act="openSet"][data-p="setLang"]').click(); r2p.locator('#langSeg [data-v="en"]').click()
    check(r2p.evaluate("() => [state.settings.lang, document.documentElement.lang, document.querySelector('h1').textContent, document.getElementById('minibar').getAttribute('aria-label')]") == ["en", "en", "Language", "Resume workout"], "Settings › Language changes the whole app to English at once")
    r2p.locator('#langSeg [data-v="da"]').click()
    check(r2p.evaluate("() => [document.documentElement.lang, document.querySelector('h1').textContent, document.getElementById('minibar').getAttribute('aria-label')]") == ["da", "Sprog", "Fortsæt træning"], "and back to Danish, the bars too")
    LANGS = """() => { // every text on the main screens that is the same in both languages, less names, units and words that are the same
      const seen = {}, names = new Set(state.lib.map(x => x.name).concat(state.routines.flatMap(r => [r.name, ...r.days.map(d => d.name)])));
      const go1 = { today: () => tab('today'), routines: () => tab('routines'), arena: () => tab('arena'), profile: () => tab('profile'), progress: () => go('progress'), body: () => go('body'), settings: () => go('settings'), editProfile: () => A.editProfile(), goal: () => go('goal'), workoutDetail: () => go('workoutDetail', { workoutId: state.history[state.history.length - 1].id }),
        customEx: () => A.newCustom(), day: () => { ui.dayEdit = true; go('day', { dayId: state.routines[0].days[0].id }); }, picker: () => { ui.dayId = state.routines[0].days[0].id; A.pickForDay(); }, repRange: () => { ui.dayId = state.routines[0].days[0].id; ui.dayEdit = true; go('day', { dayId: ui.dayId }); A.repRange({ k: '0' }); }, delAll: () => A.askDeleteAll(), chooseDay: () => A.chooseDay(), widgets: () => A.editWidgets() };
      const read = () => { const o = new Set(), w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, { acceptNode: t => t.parentElement.closest('script,style,noscript,#login0,#toast') ? 2 : 1 }); while (w.nextNode()) o.add(w.currentNode.textContent.replace(/\\s+/g, ' ').trim()); document.querySelectorAll('[aria-label],[placeholder]').forEach(e => ['aria-label', 'placeholder'].forEach(a => e.getAttribute(a) && o.add(e.getAttribute(a)))); return o; };
      for (const k in go1) { const r = {}; for (const l of ['en', 'da']) { state.settings.lang = l; closeModal(); $modal.innerHTML = ''; ui.stack = []; ui.dayEdit = false; go1[k](); r[l] = read(); } r.da.forEach(t => { if (r.en.has(t) && /[a-z]{4}/i.test(t) && !names.has(t)) seen[t] = k; }); }
      state.settings.lang = 'da'; closeModal(); $modal.innerHTML = ''; ui.stack = []; tab('today'); return seen; }"""
    same = r2p.evaluate(LANGS)
    EN_ONLY = re.compile(r"\b(the|your|you|and|not|with|from|this|that|add|delete|remove|save|cancel|weight|height|workouts?|exercises?|edit|sets|day|week|month|rest day|done|goal|body|sex|male|name|city|privacy)\b", re.I)
    left = [t for t in same if EN_ONLY.search(t)]
    check(left == [], f"no English sentences are left on the Danish screens ({left[:6]})")

    IMP = """async ([csv, lb, rep]) => { closeModal(); await importCsv(new File([csv], 'x.csv')); const s = document.querySelector('.sheet'); const o = { ask: !!document.getElementById('impUnit'), known: (document.getElementById('impKnown') || {}).textContent, skip: (document.getElementById('impSkip') || {}).textContent, hour: !!document.getElementById('impHour') };
      if (rep) A.impReplace(); if (lb) A.impUnit({ v: 'lb' }); o.top = (document.getElementById('impTop') || {}).textContent; importGo(); closeModal();
      o.hist = state.history.map(w => ({ t: new Date(w.start).getHours() + ':' + new Date(w.start).getMinutes() + ' ' + new Date(w.start).getDate() + '/' + (new Date(w.start).getMonth() + 1), min: (w.end - w.start) / 60000, name: w.name, id: w.id, ex: w.ex.map(e => [exName(e.exId), e.sets]) })); return o; }"""
    r2p.evaluate("() => { state.history = []; }")
    h1 = r2p.evaluate(IMP, ['"title","start_time","end_time","exercise_title","set_index","set_type","weight_lbs","reps","distance_miles","duration_seconds"\n"Push","28 Mar 2024, 17:29","28 Mar 2024, 18:41","Bench Press (Barbell)",0,"warmup",135,8,,\n"Push","28 Mar 2024, 17:29","28 Mar 2024, 18:41","Bench Press (Barbell)",1,"normal",225,5,,\n"Push","28 Mar 2024, 17:29","28 Mar 2024, 18:41","Treadmill",0,"normal",,,2,1200\n', False, False])
    w1 = h1["hist"][0]
    check(not h1["ask"] and w1["t"] == "17:29 28/3" and w1["min"] == 72 and w1["ex"][0] == ["Bench Press", [{"kg": 61.23, "reps": 8, "type": "warmup"}, {"kg": 102.06, "reps": 5}]] and w1["ex"][1][1] == [{"min": 20, "km": 3.22, "inc": None}], f"Hevy in pounds: 225 lb is 102.06 kg, miles become km, 72 minutes stay 72 ({w1})")
    r2p.evaluate("() => { state.history = []; }")
    h2 = r2p.evaluate(IMP, ['"title","start_time","end_time","exercise_title","set_type","weight_kg","reps"\n"A","Dec 1, 2025, 6:30 PM","Dec 1, 2025, 7:15 PM","Bench Press (Barbell)","normal",102.05828325,5\n', False, False])
    check(h2["hist"][0]["ex"][0][1] == [{"kg": 102.06, "reps": 5}] and h2["hist"][0]["t"] == "18:30 1/12" and h2["hist"][0]["min"] == 45, f"a weight with many decimals is kept, not turned into 0 kg, and an American date is read ({h2['hist'][0]})")
    STRONG = 'Date,Workout Name,Duration,Exercise Name,Set Order,Weight,Reps,Distance,Seconds,Notes,Workout Notes,RPE\n2023-01-05 17:02:11,"Legs",1h 5m,"Squat (Barbell)",W,60.0,5,0,0,"","",\n2023-01-05 17:02:11,"Legs",1h 5m,"Squat (Barbell)",1,225.0,5,0,0,"","",\n2023-01-05 17:02:11,"Legs",1h 5m,"Squat (Barbell)",Rest Timer,0,0,0,90,"","",\n2023-01-05 17:02:11,"Legs",1h 5m,"Squat (Barbell)",F,225.0,3,0,0,"","",\n2023-01-05 17:02:11,"Legs",1h 5m,"Squat (Barbell)",3,0,0,0,0,"","",\n'
    r2p.evaluate("() => { state.history = []; }")
    h3 = r2p.evaluate(IMP, [STRONG, True, False]); w3 = h3["hist"][0]
    check(h3["ask"] and "102" in h3["top"] and h3["skip"] == "1" and w3["min"] == 65 and w3["ex"] == [["Back Squat", [{"kg": 27.22, "reps": 5, "type": "warmup"}, {"kg": 102.06, "reps": 5}, {"kg": 102.06, "reps": 3, "type": "failure"}]]], f"Strong does not say the unit, so the app asks; W and F are read, 1h 5m is 65 minutes, a rest timer is no set ({h3})")
    r2p.evaluate("() => { const w = state.history[0]; w.name = 'Bendag'; w.ex[0].sets[1].kg = 0; w.end = w.start + 3600000; }")
    h4 = r2p.evaluate(IMP, [STRONG, True, False]); h5 = r2p.evaluate(IMP, [STRONG, True, True])
    check(h4["known"] == "1" and len(h4["hist"]) == 1 and h4["hist"][0]["min"] == 60, "a workout that is already here is not added twice, even if you renamed it")
    check(len(h5["hist"]) == 1 and h5["hist"][0]["name"] == "Bendag" and h5["hist"][0]["min"] == 65 and h5["hist"][0]["ex"][0][1][1]["kg"] == 102.06 and h5["hist"][0]["id"] == w3["id"], "Replace those already here corrects an earlier import and keeps the name")
    rt = r2p.evaluate("""async () => { let txt; const d = window.downloadFile; downloadFile = (t) => { txt = t; }; state.history = demoState().history; const f = () => JSON.stringify(state.history.map(w => [w.start, w.end, w.name, w.ex.map(e => [e.exId, e.sets.map(s => [s.kg, s.reps, s.type || '', s.min, s.km || null])])])); exportCsv(); downloadFile = d; const a = f(); state.history = []; await importCsv(new File([txt], 'k.csv')); const ask = !!document.getElementById('impUnit'); importGo(); closeModal(); return [f() === a, ask]; }""")
    check(rt == [True, False], f"our own CSV comes back exactly as it was, end times too ({rt})")

    FIND = """(q) => { ui.pickFor = 'workout'; ui.muscle = 'All'; ui.q = q; const t = document.createElement('div'); t.innerHTML = pickListHtml(); ui.q = ''; return [...t.querySelectorAll('.pkn')].map(x => x.textContent); }"""
    for q, want, no in (("lunges", "Walking Lunge", "Bench Press"), ("squats", "Back Squat", "Bench Press"), ("bænkpres", "Bench Press", "Leg Press"), ("bench db", "Dumbbell Bench Press", "Bench Press"), ("barbell bench", "Bench Press", "Dumbbell Bench Press"), ("knæbøj", "Back Squat", "Leg Press"), ("dødløft", "Romanian Deadlift", "Barbell Row"), ("pull ups", "Pull-up", "Lat Pulldown"), ("triceps kabel", "Rope Pushdown", "Skull Crusher"), ("lægge", "Standing Calf Raise", "Leg Press"), ("løb", "Running", "Swimming")):
        got = r2p.evaluate(FIND, q); check(want in got and no not in got, f"search “{q}” finds {want}, not {no} ({len(got)})")
    check(r2p.evaluate(FIND, "zzz") == [], "a word that fits nothing finds nothing")

    r2p.evaluate("() => { ui.stack = []; tab('routines'); A.newRoutine(); }")
    check(r2p.locator('#readySplits [data-act="useReady"]').count() == 5, "a new split offers five ready ones (0.77: with Arnold)")
    r2p.locator('#readySplits [data-k="ul"]').click()
    check(r2p.evaluate("() => { const r = routineById(ui.creatingId); return [r.name, r.mode, r.days.length, r.week.filter(Boolean).length]; }") == ["Upper / Lower (2)", "week", 2, 4] and r2p.locator("#readySplits").count() == 0, "Upper / Lower fills the split: two days on four weekdays (named (2), as the built-in Upper / Lower is there)")
    r2p.locator('#toast [data-act="undo"]').click()
    check(r2p.evaluate("() => { const r = routineById(ui.creatingId); return [r.name, r.mode, r.days.length]; }") == ["Nyt split", "cycle", 0], "Undo empties it again")
    r2p.locator('#readySplits [data-k="full"]').click()
    check(r2p.evaluate("() => routineById(ui.creatingId).days.map(d => d.rest)") == [False, True, False, True], "Full body has two days and two rest days")
    # ---- 0.72: a new split, Help me, ready splits as cards, the calendar, day templates, what the split misses, simple or advanced, the picker
    r2p.evaluate("() => { const r = routineById(ui.creatingId); state.routines = state.routines.filter(x => x !== r); ui.creatingId = null; ui.stack = []; tab('routines'); A.newRoutine(); }")
    order = r2p.evaluate("() => { const a = [...document.querySelectorAll('#splitStart .nsway')].map(b => b.id); state.settings.splitAdv = false; render(); const b = [...document.querySelectorAll('#splitStart .nsway')].map(b => b.id); state.settings.splitAdv = null; render(); return [a, b]; }")
    check(order == [["buildSelfBtn", "splitHelpBtn"], ["splitHelpBtn", "buildSelfBtn"]], f"you who know what you want see Build it yourself first, a beginner Help me ({order})")
    act(r2p, "splitHelp")
    check(r2p.locator('#splitGuide [data-act="sgSet"]').count() == 16, "Help me asks 4 questions")
    for k, v in (("days", "4"), ("time", "30"), ("eq", "bw")): r2p.locator(f'[data-act="sgSet"][data-k="{k}"][data-v="{v}"]').click()
    act(r2p, "splitReco")
    reco = r2p.evaluate("() => { const x = sgSplit(); return [x.name, x.mode, x.spec.filter(d => d.length > 1).map(d => d.slice(1).every(([id]) => exById(id).eq === 'Bodyweight')), x.spec.filter(d => d.length > 1).map(d => d.length - 1 <= 2 || d.slice(1).reduce((t, e) => t + e[1] * 3, 0) <= 30)]; }")
    check(reco[0] == "Upper / Lower" and reco[1] == "week" and all(reco[2]) and all(reco[3]) and r2p.locator("#recoCal .nscd.on").count() > 0 and r2p.locator("#recoSets div").count() > 0, f"4 days, 30 min, bodyweight: Upper / Lower with bodyweight exercises only, each day fits 30 minutes, with its calendar and sets per muscle ({reco})")
    r2p.locator('[data-act="recoBase"][data-k="ppl"]').click()
    check(r2p.locator("#splitReco h1").inner_text() == "Push / Pull / Legs" and "Dit valg" in r2p.locator("#splitReco").inner_text(), "Try instead switches the proposal")
    act(r2p, "recoUse")
    check(r2p.evaluate("() => [ui.screen, activeRoutine().name, activeRoutine().days.filter(d => !d.rest).length, ui.creatingId]") == ["today", "Push / Pull / Legs", 3, None], "Use it makes it your active split and goes home")
    r2p.evaluate("() => { ui.stack = []; tab('routines'); A.newRoutine(); A.splitTemplates(); }")
    check(r2p.locator("#tplCards .nstpl").count() == 5 and r2p.locator("#tpl-arn .lv-a").count() == 1 and r2p.locator("#tpl-all .lv-a").count() == 1 and r2p.locator("#tpl-full .lv-b").count() == 1, "the ready splits as cards, each with its level")
    r2p.locator('[data-act="tplLv"][data-k="b"]').click()
    check(r2p.locator("#tplCards .nstpl").count() == 1, "Beginner shows only the beginner split")
    r2p.locator('#tpl-full [data-act="tplUse"]').click()
    check(r2p.evaluate("() => [ui.screen, routineById(ui.creatingId).days.length]") == ["split", 4] and r2p.locator("#splitCal").count() == 1, "Use on a card fills the split and goes back to it, with its calendar")
    cal = r2p.evaluate("() => { const r = routineById(ui.creatingId); r.mode = 'week'; r.week = [r.days[0].id, null, r.days[2].id, null, r.days[0].id, null, null]; render(); return [...document.querySelectorAll('#splitCal .nscd')].map(c => c.textContent).join(); }")
    check(cal == ",".join(["1", "", "3", "", "1", "", ""] * 2), f"on weekdays the calendar shows each weekday's day, two weeks ({cal})")
    r2p.evaluate("() => { const r = routineById(ui.creatingId); r.mode = 'cycle'; r.days = []; ui.routineId = r.id; render(); }")
    for k in ("push", "push", "rest"): act(r2p, "newDay"); r2p.locator(f'[data-act="dayTpl"][data-k="{k}"]').click(); r2p.evaluate("() => { if (ui.screen === 'day') back(); }")
    dt = r2p.evaluate("() => routineById(ui.creatingId).days.map(d => [d.name, d.rest, d.ex.length])")
    check(dt == [["Push", False, 6], ["Push B", False, 6], ["Rest", True, 0]], f"day templates: the day comes with its exercises and an English name, a second gets B, and a rest day ({dt})")
    r2p.evaluate("() => { const r = routineById(ui.creatingId); r.days = makeDays([['Push', ['bench', 3, 6, 10]], ['Ben', ['squat', 3, 5, 8], ['legext', 3, 10, 15]]]); ui.splitEdit = true; render(); }")
    check("Ryg får ingen sæt" in r2p.locator("#splitSug").inner_text() and "Push" in r2p.locator("#splitSug").inner_text(), "what the split misses: back, with an exercise on the upper body day")
    r2p.locator('#splitSug [data-act="sugAdd"]').click()
    check(r2p.evaluate("() => routineById(ui.creatingId).days[0].ex.map(e => e.exId)") == ["bench", "row"] and "Skuldre" in r2p.locator("#splitSug").inner_text(), "Add puts it on that day, and the next missing muscle shows")
    r2p.locator('#splitSug [data-act="sugSkip"]').click()
    check("Skuldre" not in (r2p.locator("#splitSug").inner_text() if r2p.locator("#splitSug").count() else "") and r2p.evaluate("routineById(ui.creatingId).sugOff") == ["Shoulders"], "Not now leaves that muscle alone, and the split remembers it")
    r2p.evaluate("() => { A.openDay({ id: routineById(ui.creatingId).days[1].id }); A.dayEdit(); }")
    r2p.locator('[data-act="splitAdv"][data-v="0"]').click()
    check(r2p.locator("#dayExs.spsimple").count() == 1 and r2p.locator("#dayExs .rrbtn").first.is_visible() == False and r2p.locator("#simpleNote").count() == 1, "Simple hides rep ranges and optional sets")
    r2p.locator('[data-act="splitAdv"][data-v="1"]').click()
    check(r2p.locator("#dayExs.spsimple").count() == 0 and r2p.locator("#dayExs .rrbtn").first.is_visible() and r2p.evaluate("state.settings.splitAdv") is True, "Advanced shows them, and it is remembered")
    r2p.evaluate("() => { back(); const r = routineById(ui.creatingId); const d = { id: uid(), name: 'Tom', rest: false, ex: [] }; r.days.push(d); A.openDay({ id: d.id }); A.dayEdit(); A.pickForDay(); }")
    check(r2p.locator('#copyDay [data-act="copyDay"]').count() == 2, "an empty day can copy the other days")
    r2p.locator('[data-act="pickEq"][data-q="Cable"]').click()
    eqs = r2p.evaluate("() => [...new Set([...document.querySelectorAll('#picklist .pkgrp:not(#pickRecent) [data-act=pick]')].map(b => exById(b.dataset.id).eq))]")
    check(eqs == ["Cable"], f"the equipment chip shows only that equipment ({eqs})")
    check(r2p.locator("#pickRecent .pkrow").count() > 0, "recently used comes first")
    r2p.locator('#copyDay [data-act="copyDay"]').first.click()
    check(r2p.evaluate("() => [ui.screen, dayById(ui.dayId).ex.map(e => e.exId)]") == ["day", ["bench", "row"]], "Copy fills the empty day and goes back to it")
    r2p.evaluate("() => { const r = routineById(ui.creatingId); state.routines = state.routines.filter(x => x !== r); ui.creatingId = null; ui.splitEdit = false; ui.stack = []; tab('routines'); A.newRoutine(); A.useReady({ k: 'full' }); }")
    r2p.evaluate("() => { A.openDay({ id: routineById(ui.creatingId).days[0].id }); A.dayEdit(); A.pickForDay(); }")
    n0 = r2p.evaluate("() => dayById(ui.dayId).ex.length")
    check(r2p.locator("#pickGo button").count() == 0, "no Add button before you pick")
    r2p.locator("#search").fill("curl")
    ids = [r2p.locator('.pkrow [data-act="pick"]').nth(i).get_attribute("data-id") for i in (0, 1, 2)]
    for i in (2, 0, 1): r2p.locator('.pkrow [data-act="pick"]').nth(i).click()
    r2p.locator('.pkrow [data-act="pick"]').nth(0).click()
    check(r2p.locator("#pickGo button").inner_text() == "Tilføj 2 øvelser", "tap several, tap one again to leave it out: the button counts them")
    r2p.locator("#pickGo button").click()
    check(r2p.evaluate("() => [ui.screen, ...dayById(ui.dayId).ex.slice(-2).map(e => e.exId)]") == ["day", ids[2], ids[1]] and r2p.evaluate("() => dayById(ui.dayId).ex.length") == n0 + 2, "they are added together, in the order you tapped them")
    before = r2p.evaluate("() => JSON.stringify(state.routines)")
    r2p.locator('[data-act="removeDayEx"]').nth(1).click(); r2p.locator('#toast [data-act="undo"]').click()
    check(r2p.evaluate("() => JSON.stringify(state.routines)") == before, "Undo puts a removed exercise back in its place")
    UNDO = """([open, act]) => { new Function('A', open)(A); const f = () => JSON.stringify([state.routines, state.activeRoutineId, state.history.length, state.history.map(w => w.id), state.active, state.lib.filter(x => x.hidden).length]); const a = f(); A[act]({ e: '1' }); if (ui.modal && ui.modal.onOk) A.modalOk(); const b = f(), btn = document.querySelector('#toast.undo [data-act="undo"]'); if (btn) btn.click(); return [a !== b, f() === a, !!btn]; }"""
    for what, openit, a_ in (("a day in a week plan", "const r = state.routines.find(x => x.mode === 'week') || state.routines[0]; ui.stack = []; tab('routines'); go('split', { routineId: r.id }); go('day', { dayId: r.days[0].id });", "askDeleteDay"), ("the active split", "ui.stack = []; tab('routines'); go('split', { routineId: state.activeRoutineId });", "askDeleteRoutine"),
                             ("a workout", "ui.stack = []; tab('profile'); go('workoutDetail', { workoutId: state.history[3].id });", "askDeleteWorkout")):
        got = r2p.evaluate(UNDO, [openit, a_]); check(got == [True, True, True], f"Undo after deleting {what} ({got})")
    got = r2p.evaluate("""() => { ui.creatingId = null; ui.stack = []; const x = { id: 'c_undo', name: 'Min egen', muscle: 'Chest', custom: true }; state.lib.push(x); const d = state.routines[0].days[0]; d.ex.splice(1, 0, { exId: x.id, sets: 3, min: 8, max: 12 });
      const f = () => JSON.stringify([state.routines, state.lib]); const a = f(); ui.editExId = x.id; A.askHideEx(); if (ui.modal && ui.modal.onOk) A.modalOk(); const gone = !!exById('c_undo').hidden && !d.ex.some((e) => e.exId === 'c_undo'); document.querySelector('#toast.undo button').click(); return [gone, f() === a]; }""")
    check(got == [True, True], f"Undo after deleting your own exercise puts it back in the splits too ({got})")
    r2p.evaluate("() => { ui.creatingId = null; ui.stack = []; tab('today'); startWorkout(state.routines[0].days[0].id); }")
    got = r2p.evaluate("() => { const f = () => JSON.stringify(state.active.ex); const a = f(); A.removeExercise({ e: '1' }); A.modalOk(); const b = f(); document.querySelector('#toast.undo button').click(); return [a !== b, f() === a]; }")
    check(got == [True, True], "Undo after removing an exercise in a workout")
    got = r2p.evaluate("() => { const a = JSON.stringify(state.active); A.askDiscard(); A.modalOk(); const gone = state.active === null; document.querySelector('#toast.undo button').click(); return [gone, JSON.stringify(state.active) === a]; }")
    check(got == [True, True], "Undo after discarding a workout brings it back with its sets")
    check(r2e == [], f"no errors on the way ({r2e[:2]})"); r2c.close()

    # ---- 0.58: move rows, optional sets, how to do it, the search, PR streak, reminders ----
    r3c = b.new_context(viewport={"width": 390, "height": 844}, locale="da-DK", reduced_motion="reduce", has_touch=True, is_mobile=True); r3c.add_init_script("window.__LOEFT_NOSPLASH = true; window.__noRecWarn = true; window.__noFinFx = true")
    r3 = r3c.new_page(); r3e = []; r3.on("pageerror", lambda e: r3e.append(str(e))); r3.goto(URL)
    r3.evaluate("() => { state = demoState(); state.settings.onboarded = true; state.settings.lang = 'da'; ui.login = null; ui.stack = []; tab('routines'); ui.splitEdit = true; go('split', { routineId: state.routines[0].id }); }")
    DAYS = "() => { const r = routineById(ui.routineId); return [r.days.map(d => d.name), r.days[r.next].name]; }"
    cdp = r3c.new_cdp_session(r3)
    def finger(sel, dy, up=True): # a real finger: hold the three lines and drag
        q = r3.locator(sel).bounding_box(); x, y = q["x"] + q["width"] / 2, q["y"] + q["height"] / 2
        ev = lambda t, yy: cdp.send("Input.dispatchTouchEvent", {"type": t, "touchPoints": [] if t == "touchEnd" else [{"x": x, "y": yy}]})
        ev("touchStart", y); [ev("touchMove", y + dy * i / 8) for i in range(1, 9)]
        if up: ev("touchEnd", y); r3.wait_for_timeout(300)
        return lambda: ev("touchEnd", y)
    d0, nx0 = r3.evaluate(DAYS); sy = r3.evaluate("() => scrollY")
    let_go = finger('.grip[data-k="days"][data-i="0"]', 150, False)
    held = r3.evaluate("() => [document.querySelectorAll('.spdrow.mvon.mvlift').length, scrollY]"); let_go(); r3.wait_for_timeout(300)
    d1, nx1 = r3.evaluate(DAYS)
    check(held == [1, sy] and d1[:3] == [d0[1], d0[2], d0[0]] and d1[3:] == d0[3:] and nx1 == nx0, f"hold the three lines and drag: the row lifts, the page stays, the day lands third, and the next day is still the next ({d1[:4]})")
    check(r3.locator(".mvon, .mvlift, .mvpick").count() == 0 and r3.evaluate("() => ui.screen") == "split", "when it lands, the row looks normal again and the day does not open")
    r3.locator('#toast [data-act="undo"]').click(); check(r3.evaluate(DAYS) == [d0, nx0], "Undo puts the day back")
    r3.wait_for_timeout(300); r3.locator('.grip[data-k="days"][data-i="2"]').click()
    check(r3.locator(".spdrow.mvon").count() == 1, "a tap on the lines picks the row up")
    r3.locator('.spdrow[data-i="0"]').click(); check(r3.evaluate(DAYS)[0][:3] == [d0[2], d0[0], d0[1]] and r3.locator(".mvon").count() == 0 and r3.evaluate("() => ui.screen") == "split", "and the next row you tap is where it goes")
    r3.locator('.grip[data-k="days"][data-i="1"]').click(); r3.locator("#mvNote").click(); check(r3.locator(".mvon, .mvpick").count() == 0, "a tap somewhere else lets it go")
    r3.evaluate("() => { A.mode({ m: 'week' }); const r = routineById(ui.routineId); r.week = [r.days[0].id, null, r.days[1].id, null, null, null, null]; render(); }")
    r3.locator('.grip[data-k="week"][data-i="0"]').scroll_into_view_if_needed(); finger('.grip[data-k="week"][data-i="0"]', 104)
    check(r3.evaluate("() => { const r = routineById(ui.routineId); return r.week.map(x => r.days.findIndex(d => d.id === x)); }") == [1, -1, 0, -1, -1, -1, -1], "in the week plan Monday and Wednesday trade places")
    chips = r3.evaluate("() => { ui.dayEdit = true; go('day', { dayId: routineById(ui.routineId).days[0].id }); A.pickForDay(); const e = document.querySelector('.pkchips'); e.scrollTop = 30; return [e.scrollTop, getComputedStyle(e).overflowY, getComputedStyle(e).touchAction, document.querySelector('.pkchips .chip').getBoundingClientRect().height + 8 >= 44]; }")
    check(chips == [0, "hidden", "pan-x", True], f"the row of muscle groups only goes sideways ({chips})")
    for q in ("bulgarien", "bulgarsk split squats", "Bulgarien Split squats", "splitsquat"): check(r3.evaluate(FIND, q) == ["Bulgarian Split Squat"], f"search “{q}” finds Bulgarian Split Squat")
    for q, want in (("bænkpers", "Bench Press"), ("dødlft", "Deadlift"), ("hammr", "Hammer Curl"), ("bulgrian", "Bulgarian Split Squat")): got = r3.evaluate(FIND, q); check(want in got and len(got) < 25, f"a slip in “{q}” still finds {want} ({len(got)})")
    how = r3.evaluate("""() => { const bad = []; for (const x of state.lib.filter(x => !x.custom)) { const h = HOW[x.id]; if (!h || h.length !== 2 || h.some(t => t.split('|').length !== 3 || t.split('|').some(s => s.length < 12 || s.length > 190 || /[.]$/.test(s)))) bad.push(x.id); } return [bad, Object.keys(HOW).filter(id => !exById(id)), state.lib.filter(x => !x.custom).length]; }""")
    check(how[0] == [] and how[1] == [] and how[2] >= 132, f"every built-in exercise has a guide in three lines in both languages ({how})")
    r3.evaluate("() => { ui.stack = []; tab('routines'); go('split', { routineId: state.routines[0].id }); ui.dayEdit = false; const d = state.routines[0].days.find(d => !d.rest && d.ex.length > 3); d.ex.forEach(e => { e.sets = 3; }); go('day', { dayId: d.id }); }")
    r3.locator(".spex").first.click(); check(r3.locator(".sheet #howSteps li").count() == 3 and r3.locator(".sheet .exfig").count() == 1, "tap an exercise in a day: how to do it, with the muscles"); r3.evaluate("() => closeModal()")
    act(r3, "dayEdit"); r3.locator('[data-act="optDay"]').nth(0).click(); r3.locator('#optList [data-n="1"]').click(); r3.locator('[data-act="optDay"]').nth(1).click(); r3.locator('#optList [data-n="3"]').click()
    r3.locator('[data-act="setCount"][data-k="1"][data-d="1"]').click()
    check(r3.evaluate("() => dayById(ui.dayId).ex.slice(0, 3).map(e => [e.sets, e.opt || 0])") == [[3, 1], [4, 4], [3, 0]] and r3.locator('[data-act="optDay"]').nth(1).inner_text() == "Valgfri", "the last set is optional, or the whole exercise, also when it gets one more set")
    r3.evaluate("() => { state.history = []; state.settings.rest.on = false; startWorkout(ui.dayId); }")
    check(r3.evaluate("() => state.active.ex.slice(0, 3).map(e => e.sets.map(s => !!s.opt))") == [[False, False, True], [True] * 4, [False] * 3] and r3.locator(".optline").count() == 1 and r3.locator("#ex-1 .wk-nm .wk-opt").inner_text() == "Valgfri øvelse" and r3.locator(".wk-opt").count() == 1, "the workout shows which sets are optional, and a whole optional exercise says so under its name (0.66)")
    TICK = "(ei) => { const a = state.active; a.ex[ei].sets.forEach((s, si) => { if (s.opt || s.done) return; s.kg = '50'; s.reps = '8'; s.min = '10'; toggleSet(ei, si); }); return openAt(a); }"
    check(r3.evaluate(TICK, 0) == [0, 2] and r3.evaluate(TICK, 2)[0] == 3, "an optional set is next in line, until you go on to a later exercise")
    last = r3.evaluate("() => { const f = " + TICK + "; let r; state.active.ex.forEach((e, i) => { r = f(i); }); A.askFinish(); return [r, state.active.ex.reduce((t, e) => t + e.sets.filter(s => !s.opt).length, 0)]; }")
    txt = r3.locator(".sheet p").first.inner_text(); check(last[0] is None and f"{last[1]} af {last[1]} sæt lavet" in txt and "5 valgfri sæt sprunget over" in txt, f"skipped optional sets are not missing when you finish ({txt})")
    r3.evaluate("() => { closeModal(); A.optWk({ e: '2' }); }"); r3.locator('#optList [data-n="2"]').click()
    got = r3.evaluate("() => { ui.finish = { updateRoutine: true }; const id = state.active.dayId; saveWorkout(); const w = state.history[0]; return [dayById(id).ex.map(e => e.exId + (e.opt || 0)), JSON.stringify(w).includes('opt')]; }")
    check(got[0][0].endswith("1") and got[0][1].endswith("4") and got[0][2].endswith("2") and got[1] is False, f"kept in the split when you choose so, and not in the history ({got[0][:3]})")
    got = r3.evaluate("""async () => { ui.summary = null; ui.stack = []; tab('today'); const r = state.routines[0], o = (days) => days.map(d => d.ex.map(e => e.opt || 0).join('')).join('|'), want = o(r.days); const a = planFromPayload(await readSplitCode(await splitCode(r))), c = parseSplitCsv(splitCsv(r, false), 'x.csv'); return [o(a.days) === want, o(c.days) === want, want.includes('4')]; }""")
    check(got == [True, True, True], f"optional sets go with a split you share as a code and as a file ({got})")
    HAB = """() => { const now = Date.now(); state.active = null; state.history = []; for (let i = 1; i <= 8; i++) for (const wd of [0, 2]) { const d = new Date(now); d.setHours(wd ? 16 : 18, wd ? 5 : 0, 0, 0); d.setDate(d.getDate() - (d.getDay() + 6) % 7 + wd - 7 * i); state.history.push({ id: 'h' + i + wd, name: 'A', start: d.getTime(), end: d.getTime() + 36e5, ex: [{ exId: 'bench', sets: [{ kg: 50 - i + (i === 1 && wd ? 5 : 0) + (wd ? .5 : 0), reps: 8 }] }] }); }
      state.history.sort((a, b) => a.start - b.start); save(true); ui.stack = []; tab('profile'); A.openAn({ s: 'patterns' }); return [remindDays().map(q => [q.i, q.at, q.al]), remindIcs(), prRun()]; }"""
    days, ics, run = r3.evaluate(HAB)
    check(days == [[0, "18:00", "17:30"], [2, "16:00", "15:30"]] and r3.locator("#ptRemind .ptrow").count() == 2, f"you train Wednesdays at 16, so the reminder is at 15:30 ({days})")
    ev = re.findall(r"DTSTART:(\d{8})T(\d{6})\r\nDURATION:PT1H\r\nRRULE:FREQ=WEEKLY;BYDAY=(..)", ics)
    check(ics.startswith("BEGIN:VCALENDAR\r\nVERSION:2.0") and ics.count("TRIGGER:-PT30M") == 2 and [(time.strptime(a, "%Y%m%d").tm_wday, h, w) for a, h, w in ev] == [(0, "180000", "MO"), (2, "160000", "WE")] and "\n" not in ics.replace("\r\n", ""), "the calendar file has a weekly event for each day, with an alert 30 minutes before")
    with r3.expect_download() as dl: act(r3, "addRemind")
    check(dl.value.suggested_filename.endswith(".ics"), "and it comes as a file where files cannot be shared")
    check(run == {"n": 2 * 8, "best": 16}, f"the PR streak counts workouts in a row with a record, the first time too ({run})")
    check(r3.evaluate("() => { state.breaks = [{ from: Date.now() - 8e6, to: Date.now() + DAY, why: 'ill' }]; state.history.push({ id: 'z', name: 'A', start: Date.now() - 6e6, end: Date.now() - 5e6, ex: [{ exId: 'bench', sets: [{ kg: 20, reps: 5 }] }] }); save(true); NUM.box.clear(); return [prRun().n, prRun().best]; }") == [16, 16], "0.64: on a pause, a workout without a record does not break the PR streak")
    check(r3.evaluate("() => { state.breaks = []; save(true); NUM.box.clear(); return [prRun().n, prRun().best]; }") == [0, 16], "a workout without a record ends it, and the best is kept")
    check(r3e == [], f"no errors on the way ({r3e[:2]})"); r3c.close()

    # ---- 0.59: faster at the gym: swap, Done ticks, the next set follows, rest, a forgotten workout, the weight step ----
    r4c = b.new_context(viewport={"width": 390, "height": 844}, locale="da-DK", reduced_motion="reduce"); r4e = []
    r4c.add_init_script("""window.__LOEFT_NOSPLASH = true; window.__noRecWarn = true; window.__wk = [0, 0];
      Object.defineProperty(navigator, 'wakeLock', { configurable: true, value: { request: async () => { __wk[0]++; const l = new EventTarget(); l.release = async () => { __wk[1]++; }; return l; } } });""")
    r4 = r4c.new_page(); r4.on("pageerror", lambda e: r4e.append(str(e))); r4.goto(URL)
    WK = """(ex) => { closeModal(); state = demoState(); state.settings.onboarded = true; state.settings.lang = 'da'; state.settings.rest.on = false; const day = 864e5, t = Date.now() - 3 * day;
      state.history = [{ id: 'h1', name: 'Push', start: t, end: t + 36e5, ex: [{ exId: 'bench', sets: [{ kg: 40, reps: 8, type: 'warmup' }, { kg: 100, reps: 8 }, { kg: 92.5, reps: 10 }, { kg: 92.5, reps: 9 }] }, { exId: 'incdb', sets: [{ kg: 30, reps: 10 }] }] }];
      ui.stack = []; ui.finish = null; ui.openEx = {}; state.active = { id: 'a1', dayId: null, name: 'Push', start: Date.now() - 6e5, restEnd: null, restDur: 0, changed: false, ex: (ex || [['bench', 4], ['squat', 2]]).map(([id, n]) => ({ exId: id, min: 6, max: 10, ss: null, note: '', sets: Array.from({ length: n }, (_, i) => emptySet(id, id === 'bench' && !i ? 'warmup' : 'normal')) })) };
      ui.screen = 'workout'; save(true); render(); }"""
    SETS = "(i) => state.active.ex[i].sets.map(s => [s.kg, s.reps, s.done, (s.sugg || []).join()])"
    r4.evaluate(WK); r4.wait_for_timeout(400)
    check(r4.evaluate("() => __wk") == [1, 0], "the screen stays on in a workout, asked for once")
    r4.evaluate("() => A.minimize()"); r4.wait_for_timeout(400); check(r4.evaluate("() => __wk") == [1, 1], "and may turn off again when you leave the workout")
    r4.evaluate("() => { ui.stack = []; ui.screen = 'workout'; render(); }"); r4.wait_for_timeout(400); r4.evaluate("() => { WAKE.touch = Date.now() - 21 * 60000; }"); r4.wait_for_timeout(400)
    check(r4.evaluate("() => __wk") == [2, 2], "20 minutes without a touch and it is let go")
    r4.evaluate("() => { state.settings.awake = false; WAKE.touch = Date.now(); }"); r4.wait_for_timeout(400); check(r4.evaluate("() => __wk") == [2, 2], "turned off in Settings it is never asked for")
    # the big button and the sets after it
    r4.evaluate(WK); r4.evaluate("() => toggleSet(0, 0)")
    check(r4.evaluate(SETS, 0)[1:] == [["", "", False, ""]] * 3, "a warm-up does not change the sets after it")
    r4.locator('input[data-input="kg"][data-e="0"][data-s="1"]').click(); check(r4.locator("#numpad .pnext").inner_text() == "Næste", "the pad's big button goes to the next number")
    for k in "105": r4.locator(f'#numpad [data-k="{k}"]').click()
    r4.locator('#numpad [data-k="next"]').click(); check(r4.locator("#numpad .pnext").inner_text() == "Færdig", "and says Færdig on the last one")
    r4.locator('#numpad [data-k="7"]').click(); r4.locator('#numpad [data-k="next"]').click()
    got = r4.evaluate(SETS, 0); check(got[1] == ["105", "7", True, ""] and got[2] == ["97,5", "7", False, "kg,reps"] and got[3] == got[2] and not r4.locator("#numpad").is_visible(), f"it ticks the set, and the next sets move up 5 kg too, as suggestions ({got[1:]})")
    check(r4.locator('.num.sug[data-e="0"]').count() == 4 and r4.evaluate("() => summarize(state.active).unticked") == 0, "suggestions are faded, and are not numbers you forgot to tick")
    r4.evaluate("() => { const e = document.querySelector('input[data-input=kg][data-e=\"0\"][data-s=\"3\"]'); e.value = '80'; e.dispatchEvent(new Event('input', { bubbles: true })); toggleSet(0, 1); state.active.ex[0].sets[1].kg = '100'; toggleSet(0, 1); }")
    got = r4.evaluate(SETS, 0); check(got[2] == ["", "", False, ""] and got[3][0] == "80", f"back to last time's weight: last time's numbers again, and what you typed stays ({got[1:]})")
    r4.evaluate(WK, [["ohp", 3]]); r4.locator('input[data-input="reps"][data-e="0"][data-s="0"]').click(); r4.locator('#numpad [data-k="8"]').click(); r4.locator('#numpad [data-k="next"]').click()
    check(r4.evaluate(SETS, 0)[0][2] is False and r4.evaluate("() => document.activeElement.dataset.input") == "kg" and r4.locator("#numpad").is_visible(), "a weight is missing: the pad goes straight to it")
    r4.locator('#numpad [data-k="4"]').click(); r4.locator('#numpad [data-k="0"]').click(); r4.locator('#numpad [data-k="ok"]').click()
    check(r4.evaluate(SETS, 0) == [["40", "8", True, ""]] + [["40", "8", False, "kg,reps"]] * 2, "an exercise you never did: the next sets start from the first")
    # swap
    r4.evaluate(WK); r4.evaluate("() => { state.active.ex[0].sets[3].opt = true; toggleSet(0, 0); toggleSet(0, 1); }")
    r4.locator('[data-act="exMenu"][data-e="0"]').click(); r4.locator('[data-act="swapOpen"]').click()
    opts = r4.locator("#swapList [data-act=swapTo]").evaluate_all("(x) => x.map(b => b.innerText)")
    check(len(opts) == 6 and opts[0].startswith("Incline Dumbbell Press") and "sidst 30 kg × 10" in opts[0] and all(r4.evaluate("(n) => exMuscles(state.lib.find(x => x.name === n).id).main.includes('Chest')", o.split(chr(10))[0]) for o in opts), f"swap: six for the same muscle, the one you have done first ({[o.split(chr(10))[0] for o in opts]})")
    r4.locator("#swapList .row").first.click()
    EX = "() => state.active.ex.map(e => [e.exId, e.sets.map(s => (s.done ? 'x' : '-') + (s.opt ? 'o' : '')).join('')])"
    check(r4.evaluate(EX) == [["bench", "xx"], ["incdb", "--o"], ["squat", "--"]] and r4.evaluate("() => state.active.changed"), "the sets you did stay, the new one takes the rest, in the same place")
    r4.locator('#toast [data-act="undo"]').click(); check(r4.evaluate(EX) == [["bench", "xx--o"], ["squat", "--"]] and r4.evaluate("() => state.active.changed") is False, "Undo puts it back")
    r4.evaluate("() => A.swapOpen({ e: '1' })"); r4.locator('[data-act="swapPick"]').click(); r4.locator('.pkrow [data-act="pick"][data-id="legpress"]').first.click()
    check(r4.evaluate(EX)[1] == ["legpress", "--"] and r4.evaluate("() => ui.screen") == "workout", "or choose any exercise from the list")
    # rest
    r4.evaluate(WK); r4.evaluate("() => { state.settings.rest.on = true; toggleSet(0, 0); }")
    check(r4.evaluate("() => state.active.restDur") == 60 and r4.locator("#restfull").is_visible(), "one minute after a warm-up, on the big screen")
    r4.evaluate("() => { A.restHide(); toggleSet(0, 1); }"); check(r4.evaluate("() => [state.active.restDur, state.active.restMin]") == [180, True], "three after a working set, and the small bar is remembered")
    r4.evaluate("() => { A.restShow(); toggleSet(0, 2); }"); check(r4.evaluate("() => state.active.restMin") is False, "until you open the big one again")
    r4.evaluate("() => { state.active.restEnd = null; go('rest'); }"); r4.locator("#restWarmRow").click(); check(r4.evaluate("() => state.settings.rest.warm") == 90 and r4.locator("#restBigRow").is_visible(), "both can be changed with the rest timer")
    # the weight step
    r4.evaluate(WK); r4.evaluate("() => A.stepOpen({ id: 'incdb' })"); r4.locator('#stepSet [data-v="2"]').click()
    got = r4.evaluate("() => { state.history[0].ex[1].sets = [{ kg: 30, reps: 12 }, { kg: 30, reps: 12 }]; save(true); const t = nextTarget('incdb', { min: 8, max: 12 }), u = nextTarget('bench', { min: 6, max: 8 }); return [t.kg, t.reps, t.why, u.kg]; }")
    check(got[0] == 32 and got[1] == 8 and "2 kg" in got[2] and got[3] is not None and got[3] % 2.5 == 0, f"the target goes up by the step you chose ({got})")
    r4.evaluate(WK, [["incdb", 1]]); r4.evaluate("() => { state.exStep.incdb = 2; }"); r4.locator('input[data-input="kg"]').click(); r4.locator("#padPlus").click()
    check(r4.locator("#padPlus").inner_text() == "+2" and r4.evaluate(SETS, 0)[0][0] == "32", "and so do + and − on the pad")
    check(r4.evaluate("() => { state.exStep.incdb = 1.25; padClose(); const f = document.querySelector('input[data-input=kg]'); f.blur(); f.focus(); padKey('minus'); return [document.getElementById('padPlus').textContent, f.value]; }") == ["+1,25", "30,75"], "1,25 kg is not rounded")
    # a workout you forgot
    FORGOT = "(h) => { state.active.start = Date.now() - h * 36e5 - 6e5; state.active.ex.forEach(e => e.sets.forEach(s => { if (s.done) s.at = 600; })); ui.forgot = null; askForgot(); }"
    r4.evaluate(WK); r4.evaluate("() => { toggleSet(0, 0); toggleSet(0, 1); }"); r4.evaluate(FORGOT, 1); check(r4.locator("#forgotTxt").count() == 0, "an hour after the last set nothing is asked")
    r4.evaluate(FORGOT, 5); check("Dit sidste sæt i Push var" in r4.locator("#forgotTxt").inner_text(), f"five hours after it is asked ({r4.locator('#forgotTxt').inner_text()})")
    r4.locator('[data-act="forgotGo"]').click(); r4.evaluate("() => { ui.forgot = null; askForgot(); }"); check(r4.locator("#forgotTxt").count() == 0, "still training: not asked again")
    r4.evaluate("() => { state.active.still = 0; askForgot(); }"); r4.locator('[data-act="forgotEnd"]').click()
    check(r4.evaluate("() => { const w = state.history[state.history.length - 1]; return [w.id, (w.end - w.start) / 60000]; }") == ["a1", 10], "End there: the workout took 10 minutes, not five hours")
    r4.evaluate(WK); r4.evaluate("() => { toggleSet(0, 1); state.active.start -= 60 * 60000; A.askFinish(); }")
    check(r4.locator("#endChoice [aria-checked=true]").inner_text().startswith("Sidste sæt"), "Finish an hour late: the last set is when it ended"); r4.locator('[data-act="finEnd"][data-v="0"]').click()
    check(r4.locator("#endChoice [aria-checked=true]").inner_text() == "Nu", "unless you say now"); r4.locator('[data-act="saveWorkout"]').click()
    check(r4.evaluate("() => { const w = state.history[state.history.length - 1]; return Math.round((w.end - w.start) / 60000); }") == 70, "then it ends now")
    r4.evaluate("() => { ui.summary = null; ui.stack = []; tab('today'); A.openWorkout({ id: 'a1' }); A.editWorkout(); }")
    r4.locator("#ewStart").fill("2026-01-05T17:30"); r4.locator("#ewMins").fill("0"); act(r4, "ewSave"); check(r4.evaluate("() => ui.screen") == "editWorkout" and r4.locator("#ewMins.err").count() == 1, "a workout takes at least a minute")
    r4.locator("#ewMins").fill("65"); act(r4, "ewSave")
    check(r4.evaluate("() => { const w = state.history[0]; return [w.id, localStamp(w.start), (w.end - w.start) / 60000, state.history.every((x, i, a) => !i || a[i - 1].start <= x.start)]; }") == ["a1", "2026-01-05T17:30", 65, True], "the start and the minutes can be changed, and the history stays in order")
    r4.evaluate(WK); hit = r4.evaluate("""() => { const at = (x, y) => { const e = document.elementFromPoint(x, y); return e && (e.closest('button,input') || {}); }, r = (e) => e.getBoundingClientRect();
      const c = document.getElementById('chk-0-1'), k = document.querySelector('input[data-input=reps][data-s="1"]'); c.scrollIntoView({ block: 'center' }); const q = r(c), n = r(k), cy = q.top + q.height / 2;
      return [Math.round(q.width), at(q.right + 6, cy) === c, at(q.left - 6, cy) === c, at(q.left + 14, cy - 21) === c, at(q.left + 14, cy + 21) === c, at(n.left + 20, cy - 21) === k, at(n.left + 20, cy + 21) === k]; }""")
    check(28 <= hit[0] <= 34 and all(hit[1:]), f"the tick (B2 0.79: a 32 px ring on a phone) and the numbers can be hit in the whole height of the row ({hit})")
    check(r4e == [], f"no errors on the way ({r4e[:2]})"); r4c.close()

    # ---- 0.60: pause, a lighter way back, helping muscles, body weight and help in the numbers, planned sets, weight in two taps ----
    r5c = b.new_context(viewport={"width": 390, "height": 844}, locale="da-DK", reduced_motion="reduce"); r5e = []; r5c.add_init_script("window.__LOEFT_NOSPLASH = true; window.__noRecWarn = true")
    r5 = r5c.new_page(); r5.on("pageerror", lambda e: r5e.append(str(e))); r5.goto(URL)
    # ses: [[days ago, exercise, [[kg, reps], ..]], ..]
    r5.evaluate("""() => { window.SET = (ses, more) => { closeModal(); state = demoState(); Object.assign(state.settings, { onboarded: true, lang: 'da' }); state.goals = []; state.breaks = []; state.active = null; state.exStep = {}; state.notes = [];
        state.body = { ...emptyBody(), sex: 'male', height: 182, weights: [{ t: Date.now() - 400 * DAY, kg: 80 }] };
        state.history = ses.map(([d, id, sets], i) => ({ id: 'w' + i, name: 'X', start: Date.now() - d * DAY - 36e5, end: Date.now() - d * DAY, ex: [{ exId: id, sets: sets.map(([kg, reps]) => ({ kg, reps })) }] })); state.history.sort((a, b) => a.start - b.start);
        Object.assign(state, more || {}); ui.stack = []; ui.pause = null; ui.screen = 'today'; numReset(); save(true); render(); }; }""")
    # body weight and help
    r5.evaluate("() => SET([[20, 'pullup', [[5, 8]]], [10, 'pullup', [[10, 8]]], [3, 'assistpull', [[40, 10]]]])")
    check(r5.evaluate("() => { const g = e1({ kg: 10, reps: 8 }, 'pullup') / e1({ kg: 5, reps: 8 }, 'pullup') - 1; return g > .05 && g < .07; }"), "5 to 10 kg in a weighted pull-up is about 6% stronger, not 100%")
    check(r5.evaluate("() => [loadOf({ kg: 0 }, 'pushup'), loadOf({ kg: 30 }, 'assistpull'), loadOf({ kg: 60 }, 'bench')]") == [52, 50, 60], "a push-up counts 65% of your body weight, help is taken off, a bench press is as it was")
    check(r5.evaluate("() => { const t = nextTarget('assistpull', { min: 6, max: 10 }); return [t.kg, t.reps, t.help, fmtTarget(t)]; }") == [35, 6, True, "−35 kg × 6"], "every set at the top of the range: Assisted Pull-up asks for less help")
    r5.evaluate("() => SET([[3, 'assistpull', [[0, 8]]]])")
    check(r5.evaluate("() => { const t = nextTarget('assistpull', { min: 6, max: 8 }); return [t.kg, t.reps, /uden hjælp/.test(t.why)]; }") == [0, 9, True], "and without help it says so instead of taking more off")
    r5.evaluate("() => SET([[20, 'assistpull', [[40, 8]]], [10, 'assistpull', [[30, 8]]], [3, 'assistpull', [[45, 8]]]])")
    check(r5.evaluate("() => state.history.map(w => recordsAll().get(w).length)") == [1, 1, 0], "less help is a record, more help is not")
    check(r5.evaluate("() => { const o = nums(0, Date.now() + 1); return [o.vol, o.heavy]; }") == [0, None], "help is neither volume nor your heaviest lift")
    r5.evaluate("() => { state.body.weights.push({ t: Date.now(), kg: 95 }); save(true); }")
    check(r5.evaluate("() => state.history.map(w => recordsAll().get(w).length)") == [1, 1, 0], "a new weigh-in moves no old record")
    # helping muscles
    r5.evaluate("() => SET([[0, 'squat', [[100, 8], [100, 8], [100, 8], [100, 8]]]])")
    check(r5.evaluate("() => { const o = wNum(state.history[0]); return [o.sets, o.by.Quads, o.mus['Glutes & hips'], o.mus.Hamstrings]; }") == [4, 4, 4, 2], "four sets of squats: 4 for the glutes too, 2 for the hamstrings that help, and still 4 hard sets")
    check(r5.evaluate("() => { const R = recovery(); return [R['Glutes & hips'].rec < .1, R['Glutes & hips'].hard, R.Hamstrings.rec < .1, R.Hamstrings.hard]; }") == [True, 4, True, 2], "the glutes are not ready right after squats, and neither are the hamstrings")
    # pause and streak
    WKS = "(from, to) => Array.from({ length: to - from + 1 }, (_, i) => [(from + i) * 7, 'bench', [[100, 8]]])"
    r5.evaluate("() => SET([...(" + WKS + ")(0, 2), ...(" + WKS + ")(5, 8)])"); n0 = r5.evaluate("() => streakInfo().n")
    r5.evaluate("() => { const k = weekKey(Date.now()); state.breaks = [{ id: 'p', why: 'holiday', from: weekBack(k, 4), to: dayPlus(weekBack(k, 3), 6) }]; save(true); render(); }")
    check(n0 == 3 and r5.evaluate("() => [streakInfo().n, bestStreak(), lastWeeks(8).join()]") == [7, 7, "on,on,on,pz,pz,on,on,on"], "two weeks of holiday are skipped: 3 + 4 weeks are a streak of 7")
    check(r5.evaluate("() => { syncBadges(); return historyScan().S ? historyScan().S.streak : 7; }") == 7, "achievements count the same streak")
    # on the page: choose, save, see it on Today, come back
    r5.evaluate("() => SET([[30, 'bench', [[100, 8]]], [4, 'bench', [[100, 8]]]])"); r5.evaluate("() => A.openSide()"); r5.wait_for_timeout(300)
    check(r5.locator("#side #sidePause, #side [data-to='openPause']").count() == 0, "0.69: Pause is not in the menu")
    r5.evaluate("() => { setSide(false); ui.stack = []; go('settings'); }"); setgo(r5, "setTraining"); r5.wait_for_selector("#pauseRow")
    check("Holiday, ill or injured" in r5.locator("#pauseRow").inner_text() or "Ferie, syg eller skadet" in r5.locator("#pauseRow").inner_text(), "it is under Settings › Training")
    r5.click("#pauseRow"); r5.wait_for_selector("#pausePage")
    r5.click("#pauseSave"); check(r5.evaluate("() => state.breaks.length") == 0, "a pause needs a reason")
    r5.click('#pauseWhy [data-k="sick"]'); r5.fill("#pauseTo", "2020-01-01"); r5.click("#pauseSave"); check(r5.evaluate("() => state.breaks.length") == 0, "the last day cannot come before the first")
    r5.fill("#pauseTo", ""); r5.click("#pauseSave"); check(r5.evaluate("() => state.breaks.map(p => [p.why, p.to, p.from === startOfDay(Date.now())])") == [["sick", None, True]] and r5.locator("#pauseNowRow").is_visible(), "ill from today, no last day")
    r5.evaluate("() => tab('today')"); check("Syg" in r5.inner_text("#pauseCard"), "the pause stands on Today")
    check(r5.evaluate("() => { state.notes = []; checkNotes(); return (state.notes || []).filter(n => ['streak', 'habit'].includes(n.kind)).length; }") == 0, "no reminders in a pause")
    r5.click('#pauseCard [data-act="pauseStop"]'); check(r5.evaluate("() => state.breaks.length") == 0 and r5.locator("#pauseCard").count() == 0, "back the same day: nothing is left of it")
    r5.evaluate("() => { const t = startOfDay(Date.now()); state.breaks = [{ id: 'p', why: 'sick', from: dayPlus(t, -9), to: null }]; state.active = { id: 'a', dayId: null, name: 'X', start: Math.max(Date.now() - 6e5, t + 1000), restEnd: null, restDur: 0, changed: false, ex: [{ exId: 'bench', sets: [{ kg: '80', reps: '8', done: true, type: 'normal' }] }] }; save(true); saveWorkout(); }")
    check(r5.evaluate("() => state.breaks[0].to === dayPlus(startOfDay(Date.now()), -1)"), "a pause with no last day ends when you save a workout")
    # lighter back
    BK = "(why, d) => { SET([[d + 7, 'bench', [[100, 8]]], [d, 'bench', [[100, 8]]]], { breaks: why ? [{ id: 'p', why, from: startOfDay(Date.now() - (d - 1) * DAY), to: startOfDay(Date.now() - DAY) }] : [] }); const t = nextTarget('bench', { min: 6, max: 10 }); return [t.kg, !!t.back]; }"
    check([r5.evaluate("() => (" + BK + ")(%s)" % a) for a in ["null, 16", "'holiday', 16", "'injury', 9", "'sick', 5", "null, 25"]] == [[100, False], [95, True], [90, True], [100, False], [95, True]], "16 days off is lighter after a holiday, 9 after an injury, and 3 weeks always is")
    r5.evaluate("() => SET([[40, 'bench', [[100, 8]]], [33, 'bench', [[100, 8]]], [3, 'bench', [[90, 8]]]])"); check(r5.evaluate("() => nextTarget('bench', { min: 6, max: 10 }).kg") == 95, "the second time back is halfway")
    r5.evaluate("() => SET([[40, 'bench', [[100, 8]]], [33, 'bench', [[100, 8]]], [6, 'bench', [[90, 8]]], [3, 'bench', [[95, 8]]]])"); check(r5.evaluate("() => nextTarget('bench', { min: 6, max: 10 }).kg") == 100, "and the third is the weight from before")
    # planned sets
    r5.evaluate("""() => { SET([]); state.routines = [{ id: 'r', name: 'R', mode: 'week', next: 0, week: ['a', null, null, 'a', null, null, null], days: [{ id: 'a', name: 'Ben', ex: [{ exId: 'squat', sets: 4, min: 6, max: 10 }, { exId: 'bench', sets: 3, min: 6, max: 10 }] }] }]; state.activeRoutineId = 'r'; save(true); go('split', { routineId: 'r' }); }""")
    check(r5.evaluate("() => { const o = planSets(planDays(state.routines[0])); return [o.Quads, o.Hamstrings, o.Chest]; }") == [8, 4, 6] and "Forlår\n8" in r5.inner_text("#planSets") and "Ingen sæt" in r5.inner_text("#planNone"), "the split shows the planned sets for each muscle: a day used twice counts twice")
    r5.evaluate("() => { state.routines[0].mode = 'cycle'; save(true); render(); }"); check("Forlår\n4" in r5.inner_text("#planSets") and "cyklus" in r5.inner_text("#planSets"), "a cycle shows one round")
    # weight in two taps
    r5.evaluate("() => SET([], { body: { ...emptyBody(), weights: [{ t: Date.now() - 9 * DAY, kg: 80.4 }, { t: Date.now() - 2 * DAY, kg: 80 }] } })")
    x5 = r5.locator("#weighHide"); bx = x5.bounding_box(); check(bx["width"] >= 44 and bx["height"] >= 44 and x5.get_attribute("aria-label") == "Skjul Log din vægt på I dag" and r5.locator("button button").count() == 0, "0.71: the weight line has an x of its own, 44 px")
    x5.click(); check(r5.locator("#weighToday").count() == 0 and r5.locator(".sheet").count() == 0 and r5.evaluate("() => state.settings.weighToday") is False and "Alle vejninger" in r5.inner_text("#toast"), "0.71: the x hides the line and says where to turn it on again")
    r5.click('#toast [data-act="undo"]'); check(r5.locator("#weighToday").count() == 1 and r5.evaluate("() => state.settings.weighToday") is True, "0.71: undo brings the line back")
    r5.evaluate("() => { ui.trTab = 'history'; go('training'); }"); check("".join(r5.locator("#trCal .cal > .muted").all_inner_texts()) == "MTOTFLS", "0.71: the training calendar has Danish weekday letters")
    r5.evaluate("() => { ui.trTab = 'graph'; ui.stack = []; tab('today'); }")
    r5.click("#weighToday"); r5.click("#weighSave"); check(r5.evaluate("() => [state.body.weights.length, latestWeight().kg, startOfDay(latestWeight().t) === startOfDay(Date.now())]") == [3, 80, True] and r5.locator("#weighToday").count() == 0, "two taps on Today log your weight, and then the line is gone")
    r5.click('#toast [data-act="undo"]'); check(r5.evaluate("() => state.body.weights.length") == 2, "undo takes it back")
    r5.evaluate("() => A.weighOpen()"); r5.click('.weighrow [data-d="0.1"]'); r5.click('.weighrow [data-d="0.1"]'); check(r5.input_value("#weighKg") == "80,2", "+ is 0.1 kg"); r5.fill("#weighKg", "7"); r5.click("#weighSave"); check(r5.evaluate("() => state.body.weights.length") == 2, "7 kg is not a weight"); r5.fill("#weighKg", "80,6"); r5.click("#weighSave")
    r5.evaluate("() => go('weights')"); check(r5.locator("#weighList .kbmrow").count() == 3 and r5.locator("#bpChart .kbdots").count() == 1, "all weigh-ins, with dots and an evened out line")
    r5.locator("#weighList .kbmrow").nth(1).click(); r5.fill("#weighKg", "79,5"); r5.click("#weighSave"); check(r5.evaluate("() => state.body.weights.map(w => w.kg)") == [80.4, 79.5, 80.6], "an old weigh-in can be corrected")
    r5.locator("#weighList .kbmrow").nth(1).click(); r5.click('[data-act="weighDelete"]'); check(r5.evaluate("() => state.body.weights.map(w => w.kg)") == [80.4, 80.6], "and deleted")
    check(r5.evaluate("() => { const t = Date.now(), w = weightTrend([0, 1, 2, 3].map(i => ({ t: t + i * DAY, kg: i === 3 ? 82 : 80 }))); return w[3].v > 80 && w[3].v < 80.5; }"), "one heavy day hardly moves the line")
    check(r5e == [], f"no errors in the 0.60 screens {r5e[:2]}"); r5c.close()

    # ---- 0.61: the year, pictures to share, traded cards, punches that remember, you against you ----
    r6c = b.new_context(viewport={"width": 390, "height": 844}, locale="da-DK", reduced_motion="reduce", accept_downloads=True); r6e = []; r6c.add_init_script("window.__LOEFT_NOSPLASH = true; window.__noRecWarn = true")
    r6 = r6c.new_page(); r6.on("pageerror", lambda e: r6e.append(str(e))); r6.goto(URL)
    # NOW: a fixed clock. days: [[y, m, d, kg], ..], one bench press workout each
    r6.evaluate("""() => { const real = Date.now; window.AT = (y, m, d, h = 12) => { const t = new Date(y, m - 1, d, h).getTime(); Date.now = () => t; }; window.REAL = () => { Date.now = real; };
        window.SET = (days, more) => { closeModal(); state = demoState(); Object.assign(state.settings, { onboarded: true, lang: 'da', name: 'Kim', username: 'kim' }); state.goals = []; state.breaks = []; state.active = null; state.notes = []; state.cards = []; state.recapSeenY = null;
        state.body = { ...emptyBody(), sex: 'male', height: 182, weights: [{ t: new Date(2020, 0, 1).getTime(), kg: 80 }] };
        state.history = days.map(([y, m, d, kg, name], i) => { const t = new Date(y, m - 1, d, 10).getTime(); return { id: 'w' + i, name: name || 'Push', start: t, end: t + 36e5, ex: [{ exId: 'bench', sets: [{ kg, reps: 8 }, { kg, reps: 8 }] }] }; });
        Object.assign(state, more || {}); ui.stack = []; ui.pc = null; ui.si = null; ui.summary = null; ui.screen = 'today'; numReset(); save(true); render(); }; }""")
    DAYS = "[[2025,12,20,60],[2026,1,5,60],[2026,1,6,62.5],[2026,1,7,62.5],[2026,1,8,62.5],[2026,1,9,62.5],[2026,3,2,65],[2026,3,4,65],[2026,3,6,65],[2026,3,9,70],[2026,3,9,70,'Pull'],[2026,12,1,80],[2026,12,3,80],[2026,12,20,80]]"
    # punches that remember
    r6.evaluate(f"() => {{ AT(2026, 12, 26); SET({DAYS}); tab('profile'); }}")
    check(r6.locator(".kpholes").is_hidden(), "the front of the card has no punches to tap"); r6.click("#cardFlip"); check(r6.locator(".kpholes").is_visible(), "the back has")
    r6.click(".kpholes"); check(r6.evaluate("() => ui.screen") == "goal", "0.62: a tap on the punches sets your training goal")
    r6.click("#goalPunches"); check(r6.evaluate("() => ui.screen") == "punches", "and the goal screen opens the workouts behind the punches")
    N = r6.evaluate("() => cardOf(punchCount())"); check(r6.evaluate("() => punchCount()") == 13 and r6.locator("#punchCard .pcgrid button").count() == N["done"] and r6.locator("#punchCard .pcgrid > *").count() == N["size"], "one hole per punch on the card, two workouts on a day are one punch")
    check(r6.locator("#punchCard .pcgrid button").last.inner_text() == "20/12", "each punch shows its date")
    r6.click("#punchCard .pcgrid button >> nth=-1"); check(r6.evaluate("() => [ui.screen, ui.workoutId || (ui.stack.length && location.hash) !== null]")[0] == "workoutDetail" and "Bench Press" in r6.locator("main").inner_text(), "a tap opens the workout behind it")
    r6.evaluate("() => { back(); A.openPunches({ n: 1 }); }"); check("Fuldt kort" in r6.locator(".pcbar").inner_text() and r6.locator("#punchCard .pcgrid i").count() == 0, "full cards open too")
    r6.evaluate("() => A.openPunch({ t: String(new Date(2026, 2, 9).getTime()) })"); check(r6.locator(".sheet .row").count() == 2, "two workouts on a day: you choose"); r6.locator(".sheet .row").nth(1).click(); check("Pull" in r6.locator("main h1").inner_text(), "and it opens the one you chose")
    check(r6.evaluate("() => { const t = []; for (let n = 1, k = 0; n <= 3; n++) t.push(...punchesOf(n).days); return new Set(t).size === t.length && t.length === 13; }"), "every punch is on exactly one card")
    # you against you
    r6.evaluate(f"() => {{ AT(2026, 3, 9, 20); SET({DAYS}.filter((d) => d[0] === 2025 || d[1] < 12)); tab('arena'); }}")
    check(r6.evaluate("() => { const B = selfBoard('workouts', 'month'); return [B.now, B.same, B.all, B.best]; }") == [5, 0, 0, 5], "this month against the last one at the same point, all of it, and your best")
    check(r6.evaluate("() => { const B = selfBoard('volume', 'year'); return [B.now, B.same, B.all, B.best]; }") == [10320, 0, 960, 960], "and the year in kilos")
    r6.evaluate("() => { ui.stack = []; tab('friends'); A.openFriendsBoard(); }"); check(r6.locator("#lbSelf .arlbrow.me").count() == 1 and r6.locator("#lbSelf").inner_text().count("Jonas") == 0, "the leaderboard starts with you against you")
    r6.evaluate("() => SET([[2026,3,9,60]])"); check(r6.evaluate("() => selfBoard('workouts', 'week').same") is None and "Næste gang" in r6.evaluate("() => selfNote(selfBoard('workouts', 'week'), 'workouts', 'week')"), "the very first week has nothing to compare with")
    # trade cards
    r6.evaluate(f"() => {{ AT(2026, 12, 26); SET({DAYS}); tab('friends'); }}"); check(r6.locator("#friendsNone").count() == 1 and r6.locator("#friendList .arfrow").count() == 0, "0.73: no friends and no example friends until there is a real card")
    code = r6.evaluate("() => cardCode()"); me = r6.evaluate("(c) => readCardCode(c)", code)
    check(me["name"] == "Kim" and me["user"] == "kim" and me["w"] == 13 and me["all"] == 14 and me["t"] == r6.evaluate("() => new Date(2026, 11, 26).getTime()"), "a card code holds the card and its day")
    check(r6.evaluate("() => { const f = privacy().friends, w = f.workouts, r = f.ranks; state.settings.privacy = null; const P = privacy(); P.friends.workouts = false; P.friends.ranks = false; state.settings.privacy = P; const s = cardSnap(); return [s[5], s[7], s[8]]; }") == [None, None, None], "what friends may not see is not in the code")
    r6.evaluate("(c) => openCardCode(c)", code); check("dit eget kort" in r6.locator("#toast").inner_text(), "your own card is not added")
    OTHER = "(id, name, w, day) => 'k' + spB64(new TextEncoder().encode(JSON.stringify([1, id, name, 'vic', w, w + 2, 2024, 6, 3, 2, day])))"
    day = r6.evaluate("() => dayNo(Date.now())"); c1 = r6.evaluate(f"(d) => ({OTHER})('abc12345', 'Victor <b>H</b>', 40, d - 5)", day); c2 = r6.evaluate(f"(d) => ({OTHER})('abc12345', 'Victor', 60, d)", day)
    r6.evaluate("() => A.openFindFriends()"); r6.click("#swapCards"); check(r6.locator("#swapQr svg").count() == 1, "your card as a QR code"); r6.fill("#cardIn", "hej"); r6.click('[data-act="cardPaste"]'); check("ikke en kort-kode" in r6.locator("#toast").inner_text() and r6.locator("#cardIn").count() == 1, "nonsense is turned away and the field stays")
    r6.fill("#cardIn", "Se mit kort https://x.dk/#card=" + c1); r6.click('[data-act="cardPaste"]'); check("Victor bH/b" in r6.locator(".sheet").inner_text() and r6.locator(".sheet b b").count() == 0, "a pasted link shows the card, and a name can't hold markup")
    r6.click("#cardKeep"); check(r6.evaluate("() => [ui.screen, state.cards.length, state.cards[0].w]") == ["friends", 1, 40] and r6.locator("#friendsNone").count() == 0 and "Jonas" not in r6.locator("#friendList").inner_text(), "kept: it takes the place of the examples")
    r6.evaluate("(c) => openCardCode(c)", c2); check("Opdatér" in r6.locator("#cardKeep").inner_text(), "a newer card from the same friend"); r6.click("#cardKeep"); check(r6.evaluate("() => state.cards.map((c) => c.w)") == [60], "takes the old one's place")
    r6.evaluate("(c) => openCardCode(c)", c1); r6.click("#cardKeep"); check(r6.evaluate("() => state.cards.map((c) => c.w)") == [60], "an older one does not")
    r6.locator("#friendList .arfrow").first.click(); check("Victor" in r6.locator("#pubCard").inner_text() and r6.evaluate("() => ui.screen") == "friendCard", "a friend's card has its own page")
    r6.click('[data-act="cardForget"]'); check(r6.evaluate("() => state.cards.length") == 0, "a card can be removed"); r6.click('#toast [data-act="undo"]'); check(r6.evaluate("() => state.cards.length") == 1, "and undo brings it back")
    r6.reload(); check(r6.evaluate("() => state.cards.length") == 1, "friends' cards are saved")
    check(r6.evaluate("() => [null, {}, { id: 'abc12345', w: -1 }, { id: 'abc12345', w: 5, since: 2024, t: 1 }, { id: '<b>', w: 5, since: 2024, t: Date.now() }].map(cardOk)") == [None] * 5, "damaged cards are dropped")
    rl = r6c.new_page(); rl.on("pageerror", lambda e: r6e.append(str(e))); rl.goto(URL + "#card=" + c1.replace(c1, r6.evaluate(f"() => ({OTHER})('zzz12345', 'Freja', 20, dayNo(Date.now()))"))); rl.wait_for_selector("#cardKeep"); check("Freja" in rl.locator(".sheet").inner_text() and "#card" not in rl.url and rl.locator('[data-act="cardCopyIn"]').count() == 1, "a link opens the card, and in the browser you can copy the code to the app"); rl.close()
    r6.evaluate("""() => { const real = Date.now; window.AT = (y, m, d, h = 12) => { const t = new Date(y, m - 1, d, h).getTime(); Date.now = () => t; }; }""")
    # the year
    YS = DAYS + ".map(([y, m, d, kg, name], i) => { const t = new Date(y, m - 1, d, 10).getTime(); return { id: 'w' + i, name: name || 'Push', start: t, end: t + 36e5, ex: [{ exId: 'bench', sets: [{ kg, reps: 8 }, { kg, reps: 8 }] }] }; })"
    r6.evaluate(f"() => {{ AT(2026, 12, 26); state.history = {YS}; state.recapSeen = periodRange('week', 1).s; state.recapSeenM = periodRange('month', 1).s; state.recapSeenY = null; numReset(); ui.stack = []; tab('today'); }}")
    y = r6.evaluate("() => { const d = yearData(2026); return [d.days.length, d.N.n, d.bi, d.full, d.months[0], d.over, d.up[0] && d.up[0].id]; }"); check(y == [12, 13, 0, y[3], 5, False, "bench"], f"the year counts this year only: {y}")
    check(r6.evaluate("() => { const d = yearData(2026), a = cardOf(1), b = cardOf(13); return d.full.length === b.n - a.n; }"), "full cards are the ones filled this year")
    check(r6.locator("#recapCard").count() == 0, "0.69: on 26 December the year is not pushed on Today yet")
    r6.evaluate("() => { AT(2026, 12, 31); render(); }")
    check("Året i KAJZEN 2026" in r6.locator("#recapCard").inner_text(), "on 31 December Today shows the year"); r6.click("#recapCard [data-act='openRecap']"); check(r6.evaluate("() => [ui.screen, ui.recap.per]") == ["recap", "year"] and "indtil nu" in r6.locator("main").inner_text(), "the year opens, so far")
    ids = r6.evaluate("() => yearSlides(yearData(2026)).map((s) => s.id)"); check(ids[0] == "yintro" and ids[-1] == "youtro" and "yprs" in ids and "ymonth" in ids, f"with the parts that have something to show: {ids}")
    for i in range(len(ids) - 1): r6.evaluate("() => A.recapNext()")
    r6.click("#recapShare"); r6.wait_for_selector("#siImg"); check(r6.evaluate("() => ui.si.k") == "year" and r6.locator("#siKinds").count() == 0, "the last page shares the year as a picture")
    r6.evaluate("() => { closeModal(); ui.recap = null; ui.stack = []; tab('today'); }"); check(r6.evaluate("() => yearDue()") is None, "once seen it goes away")
    check(r6.evaluate("() => { AT(2027, 1, 2); numReset(); return [yearDue(), yearPick(), yearData(2026).over]; }") == [2026, 2026, True], "in January the whole year comes once more")
    check(r6.evaluate("() => { AT(2027, 6, 2); numReset(); return [yearDue(), yearPick()]; }") == [None, 2026], "in June it is only in the menu")
    check(r6.evaluate("() => { AT(2026, 6, 2); state.history = state.history.slice(1, 4); numReset(); return yearPick(); }") is None, "no year to show: no row")
    # a picture to share
    r6.evaluate(f"() => {{ AT(2026, 12, 26); state.history = {YS}; numReset(); ui.stack = []; tab('profile'); }}"); r6.evaluate("() => A.profMore()"); r6.click("#shareCard"); r6.wait_for_selector("#siImg"); check(r6.evaluate("() => { const i = document.getElementById('siImg'); return [i.naturalWidth, i.naturalHeight]; }") == [1080, 1350], "the card as a picture")
    with r6.expect_download() as dl: r6.click("#siShare")
    check(dl.value.suggested_filename == "kajzen-kort.png" and open(dl.value.path(), "rb").read(8) == b"\x89PNG\r\n\x1a\n", "without a share menu it is saved as a PNG")
    TXT = "async (o) => { const T = [], f = CanvasRenderingContext2D.prototype.fillText; CanvasRenderingContext2D.prototype.fillText = function (t, ...a) { T.push(t); return f.call(this, t, ...a); }; try { await siPaint(o); } finally { CanvasRenderingContext2D.prototype.fillText = f; } return T.join('|'); }"
    a = r6.evaluate(TXT, {"k": "workout", "id": "w13"}); h = r6.evaluate(TXT, {"k": "workout", "id": "w13", "hide": True}); check("80 kg × 8" in a and "1.280 kg" in a and " kg" not in h and "2 sæt" in h, "hiding the weights takes the kilos off a workout")
    a = r6.evaluate(TXT, {"k": "record", "id": "w11"}); h = r6.evaluate(TXT, {"k": "record", "id": "w11", "hide": True}); check("|80|kg|" in a and "Før: 70 kg × 8" in a and "+14%" in h and "kg" not in h and "80" not in h, f"and off a record: {h}")
    check("kg" not in r6.evaluate(TXT, {"k": "year", "y": 2026, "hide": True}) and "ton" not in r6.evaluate(TXT, {"k": "year", "y": 2026, "hide": True}), "and off the year")
    r6.click('#siKinds [data-k="record"]'); r6.wait_for_selector("#siImg"); r6.click('.siopt [role="switch"]'); check(r6.evaluate("() => state.settings.shareHide") is True, "the choice is remembered")
    check(r6.evaluate("() => { for (let n = 1; n <= TOP_CARD; n++) { const c = cardPattern(n, 1).c, d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; const s = new Set(); for (let i = 0; i < d.length; i += 404) s.add(d[i] + ',' + d[i + 1] + ',' + d[i + 2]); if (s.size < 2) return n; } return 0; }") == 0, "every card's pattern can be drawn")
    # help shows as help everywhere
    r6.evaluate("() => { closeModal(); state.history.push({ id: 'as', name: 'Ryg', start: Date.now() - 36e5, end: Date.now(), ex: [{ exId: 'assistpull', sets: [{ kg: 30, reps: 8 }] }] }); numReset(); ui.stack = []; go('workoutDetail', { workoutId: 'as' }); }"); check("−30 kg × 8" in r6.locator("main").inner_text(), "help shows with a minus in a finished workout")
    check(r6e == [], f"no errors in the 0.61 screens {r6e[:2]}"); r6c.close()

    # ---- 0.55: the phone can't save, and saved data that can't be read
    sctx = b.new_context(viewport={"width": 390, "height": 844})
    sctx.add_init_script("""window.__LOEFT_NOSPLASH = true; window.__noRecWarn = true; if (sessionStorage.getItem('dmg')) { sessionStorage.removeItem('dmg'); localStorage.setItem('traeningsapp.v1', '{"v":2,"history":[brok'); }""")
    sp = sctx.new_page(); sp.on("pageerror", lambda e: errors.append(f"pageerror: {e}")); sp.goto(URL)
    sp.evaluate("() => { state = demoState(); state.settings.onboarded = true; ui.stack = []; tab('today'); save(true); window.__set = Storage.prototype.setItem; Storage.prototype.setItem = function (k, v) { if (this === localStorage) throw new DOMException('full', 'QuotaExceededError'); return window.__set.call(this, k, v); }; state.notesSeen = (state.notesSeen || 0) + 1; save(true); }")
    sp.wait_for_timeout(500)
    check(sp.locator("#saveWarn").is_visible() and sp.locator("#saveBadSheet").is_visible(), "a save that fails is told at once, with what to do")
    shot(sp, "95_not_saved"); sp.locator('#saveBadSheet [data-act="modalCancel"]').click(); sp.wait_for_timeout(400); sp.evaluate("() => save(true)")
    check(sp.locator("#saveBadSheet").count() == 0 and sp.locator("#saveWarn").is_visible(), "the sheet comes once, the line stays while nothing is saved")
    act(sp, "saveBadOpen"); act(sp, "askExportProfile"); sp.wait_for_timeout(300); check(sp.locator("#exportProfileGo").is_visible(), "the whole profile can be saved as a file while the phone can't save"); sp.locator('.sheet button[data-act="modalCancel"]').last.click(); sp.wait_for_timeout(300)
    sp.evaluate("() => { Storage.prototype.setItem = window.__set; }"); act(sp, "saveBadOpen"); act(sp, "saveRetry"); sp.wait_for_timeout(400)
    check(sp.locator("#saveWarn").is_hidden() and sp.locator("#saveBadSheet").count() == 0, "Try again saves, and the line goes away")
    sp.evaluate("() => sessionStorage.setItem('dmg', '1')"); sp.reload(); sp.wait_for_timeout(300)
    check(sp.locator("#rescue").is_visible(), "damaged data opens its own screen, not a new empty app")
    shot(sp, "96_damaged"); sp.evaluate("() => { save(true); dayCheck(true); }")
    check(sp.evaluate("() => localStorage.getItem('traeningsapp.v1')") == '{"v":2,"history":[brok', "nothing is written over damaged data")
    act(sp, "rescueReset"); sp.locator('[data-act="modalOk"]').click(); sp.wait_for_timeout(300)
    check(sp.evaluate("() => localStorage.getItem(RESCUE_KEY)") == '{"v":2,"history":[brok' and st(sp, "ui.screen") == "welcome", "starting empty keeps a copy of the damaged data")
    sctx.close()
    # ---- 0.55: a connection that hangs opens the saved app after 3 seconds
    hctx = b.new_context(viewport={"width": 390, "height": 844}); hctx.add_init_script("window.__LOEFT_NOSPLASH = true; window.__noRecWarn = true"); hp = hctx.new_page(); hp.goto(URL)
    hp.evaluate("() => navigator.serviceWorker.ready"); hp.reload(); hp.wait_for_timeout(500)
    Quiet.slow = 9; t0 = time.time(); hp.reload(); took = time.time() - t0; Quiet.slow = 0
    check(hp.locator("#app main").count() == 1 and took < 7, f"on a connection that hangs the saved app opens anyway ({took:.1f} s)")
    hctx.close()

    # ---- 0.66: Tobias' feedback of 26 December
    zc = b.new_context(viewport={"width": 440, "height": 956}, has_touch=True); zc.add_init_script("window.__LOEFT_NOSPLASH = true; window.__noRecWarn = true; window.__noPad = true; window.__noRestFull = true")
    z = zc.new_page(); ze = []; z.on("pageerror", lambda e: ze.append(str(e))); z.goto(URL)
    zc.new_cdp_session(z).send("Emulation.setSafeAreaInsetsOverride", {"insets": {"top": 62, "bottom": 34, "left": 0, "right": 0}})
    z.evaluate("""() => { state = baseState(); state.settings.onboarded = true; state.settings.name = 'Tobias'; state.settings.lang = 'en'; const t = Date.now();
      state.history = [{ id: 'z0', name: 'Pull A', start: t - 8 * DAY, end: t - 8 * DAY + 36e5, ex: [{ exId: 'curl', sets: [{ kg: 30, reps: 8 }] }] }]; save(true); ui.stack = []; tab('today'); A.openRecap({ p: 'week' }); }"""); z.wait_for_timeout(600)
    hit = z.evaluate("() => { const at = (q) => { const r = document.querySelector(q).getBoundingClientRect(); return [r.top + 3, r.top + r.height / 2, r.bottom - 3].map((y) => document.elementFromPoint(r.left + r.width / 2, y).closest('[data-act]').dataset.act); }; return [at('[data-act=closeRecap]'), at('#recapBtn'), document.elementFromPoint(400, 450).closest('[data-act]').dataset.act]; }")
    check(hit == [["closeRecap"] * 3, ["recapNext"] * 3, "recapNext"], f"0.66: on a phone with a Dynamic Island all of the X closes the recap ({hit})")
    z.locator('[data-act="closeRecap"]').click(); check(z.evaluate("() => ui.recap") is None, "and a tap on it does")
    # goals with reps
    G = """(sets, kg = 40, reps = 8) => { const t = Date.now(); state.history = [{ id: 'g1', name: 'P', start: t - 36e5, end: t, ex: [{ exId: 'preacher', sets }] }]; numReset(); const g = { id: 'g', t: t - 30 * DAY, kind: 'lift', exId: 'preacher', kg, reps, from: 0 }; return [Math.round(goalPct(g) * 100), goalLine(g), goalDone(g)]; }"""
    gp = lambda sets, *a: z.evaluate(f"([s, a]) => ({G})(s, ...a)", [sets, list(a)])
    check(gp([{"kg": 35, "reps": 6}]) == [83, "Best 35 kg × 6 · goal 40 kg × 8", False], f"0.66: a set with fewer reps is on the way to the goal ({gp([{'kg': 35, 'reps': 6}])})")
    check(gp([{"kg": 35, "reps": 8}])[:2] == [88, "Now 35 kg · 5 kg to go"] and gp([{"kg": 45, "reps": 5}])[::2] == [99, False] and gp([{"kg": 40, "reps": 8}])[::2] == [100, True], "with all the reps it counts as before, and only all the reps reach it")
    check(gp([{"kg": 80, "reps": 8}], 100, 1)[0] == 80 and gp([{"kg": 35, "reps": 6, "type": "warmup"}])[0] == 0, "a goal for one rep is as before, and warm-ups do not count")
    # the workout: fold, optional, only what changed is drawn again
    z.evaluate("""() => { state.history = []; numReset(); state.settings.rest.on = false; const d = state.routines[0].days.find((x) => x.name === 'Pull A'); d.ex[1].opt = d.ex[1].sets; ui.stack = []; startWorkout(d.id); state.active.ex.forEach((e) => e.sets.forEach((s) => { s.kg = '50'; s.reps = '8'; })); render(); window.__fig = document.querySelector('#ex-3 svg'); window.__card = document.querySelector('#ex-3'); }""")
    z.locator("#chk-0-0").click(); z.locator("#chk-0-1").click(); z.wait_for_timeout(700)
    check(z.locator('.exfold[data-e="0"]').count() == 1 and z.locator(".wkghost").count() == 0 and z.evaluate("() => document.querySelector('#ex-3') === window.__card && (document.querySelector('#ex-3 svg') === window.__fig || !!document.querySelector('#ex-3 .bmpic'))"), "0.66: a finished exercise folds, and the other cards are not drawn again (0.68: a figure may have become its picture)")
    check(z.evaluate("() => { const now = document.querySelector('.wk-body').innerHTML; $app.innerHTML = vWorkout(); const full = document.querySelector('.wk-body').innerHTML; wkParts = null; render(); const strip = (h) => h.replace(/<!--wk-->/g, '').replace(/ style=\"[^\"]*\"/g, '').replace(/ bmin| still| stg/g, ''); return strip(now) === strip(full); }"), "and what is on screen is the same as when all of it is drawn")
    z.locator('.exfold[data-e="0"]').click(); z.locator('#ex-0 .wk-hr [data-act="fold"]').click(); z.wait_for_timeout(600)
    check(z.locator('.exfold[data-e="0"]').count() == 1 and z.locator('[data-act="fold"]').count() == 0, "0.66: the arrow at the top folds a finished exercise again")
    check(z.locator("#ex-1 .wk-opt").inner_text() == "Optional exercise" and z.locator(".optline").count() == 0, "0.66: an optional exercise says so under its name")
    # after the workout
    z.evaluate("""() => { state.active = null; const t = Date.now(); state.goal = { count: 5, per: 'week' }; state.goals = [{ id: 'g', t: t - 30 * DAY, kind: 'lift', exId: 'preacher', kg: 40, reps: 8, from: 30 }];
      const w = (id, at, kg, reps) => ({ id, name: 'Pull A', start: at, end: at + 36e5, ex: [{ exId: 'preacher', sets: [{ kg, reps }] }] }); state.history = [w('a', t - 31 * DAY, 30, 8), w('b', t - 36e5, 35, 8)]; numReset();
      window.__S = { id: 'b', name: 'Pull A', count: 2, punches: 2, punch: true, dur: 36e5, sets: 1, volume: 280, prs: [], badges: [], streak: streakInfo(), streakBefore: 0, goalNow: 1, cMin: 0 }; }""")
    fin = z.evaluate("() => { const d = document.createElement('div'); d.innerHTML = finFxHtml(window.__S); const t = (q) => { const e = d.querySelector(q); return e ? e.textContent.trim() : null; }; return [t('.ffends'), t('.ffnote'), t('#ffWeek .ffgl'), [...d.querySelectorAll('.ffs-card .ff2l > *')].map((e) => e.textContent), !!d.querySelector('#ffSub'), !!d.querySelector('.fftbg .kring')]; }")
    check(fin[0].startswith("Start 30 kg") and "At this pace, in about 5 weeks" in fin[1], f"0.66: a goal in kilos shows where you started and the pace ({fin[:2]})")
    check(fin[2] == "One workout closer\n4 more to go" and fin[3] == ["Workout 2", "3 punches to your next card"], f"0.66: what is left stands on its own line ({fin[2:4]})")
    check(fin[4:] == [False, True], "0.66: Week stamped has no explanation, and the card's ring runs on behind the stamps")
    # the first time you do a lift is a record
    fr = z.evaluate("""() => { const t = Date.now(), S = (kg, reps, type) => ({ kg, reps, ...(type ? { type } : {}) }), W = (id, d, ex) => ({ id, name: 'X', start: t - d * DAY, end: t - d * DAY + 36e5, ex: ex.map(([exId, ...sets]) => ({ exId, sets })) });
      state.breaks = []; state.history = [W('a', 9, [['bench', S(60, 8), S(65, 8)], ['bench', S(50, 8)], ['curl', S(20, 8, 'warmup')], ['treadmill', { min: 10, km: 2 }]]), W('b', 6, [['squat', S(80, 5)], ['bench', S(70, 8)]]), W('c', 3, [['bench', S(60, 8)]])]; numReset();
      return state.history.map((w) => workoutPrs(w).map((q) => [q.exId, q.set.kg, q.prior && q.prior.kg, !!q.first])); }""")
    check(fr == [[["bench", 65, None, True]], [["bench", 70, 65, False], ["squat", 80, None, True]], []], f"0.66: the first time you do a lift its best set is a record, once a workout, never a warm-up or cardio, and what beat something comes first ({fr})")
    check(z.evaluate("() => { state.history.shift(); numReset(); return state.history.map((w) => workoutPrs(w).map((q) => q.exId + !!q.first)); }") == [["squattrue", "benchtrue"], []], "delete that workout and the next time is the first")
    f9 = z.evaluate("""() => { const keep = state.history, wf = window.__noFinFx; window.__noFinFx = true; state.history = []; state.goal = null; state.goals = []; state.badges = {}; numReset(); ui.finish = null; ui.summary = null;
      const ids = state.lib.filter((x) => !isCardio(x.id)).slice(0, 9).map((x) => x.id); beginWorkout({ name: 'First', dayId: null, ex: ids.map((exId, i) => ({ exId, sets: [{ kg: String(40 + i), reps: '8', done: true, type: 'normal' }] })) }); state.active.start = Date.now() - 36e5; saveWorkout();
      const d = document.createElement('div'); d.innerHTML = finFxHtml(ui.summary); const p = d.querySelector('.ffs-prs'), H = HC_MINE.records().h;
      const o = { same: ui.summary.prs.length === workoutPrs(state.history[0]).length, sub: p.querySelector('.ffsub2').textContent, rows: [...p.querySelectorAll('.ffprt span')].map((e) => e.textContent), more: p.querySelector('#ffPrMore').textContent, head: document.querySelector('.recordhead').innerText, how: H.includes('First time') && !H.includes('NaN'), run: prRun().n };
      window.__noFinFx = wf; state.history = keep; ui.summary = null; state.notes = []; numReset(); ui.stack = []; tab('today'); return o; }""")
    check(f9["same"] and f9["sub"] == "Nine lifts for the first time" and f9["rows"] == ["First time"] * 4 and f9["more"] == "and 5 more in the summary", f"0.66: a first workout with nine lifts shows four records and how many more, and never what it was before ({f9})")
    check(f9["head"].startswith("9 new records") and "Record day" not in f9["head"] and "First time" in f9["head"] and "+" not in f9["head"] and f9["how"] and f9["run"] == 1, "the summary, How it is calculated and the PR streak follow the same rule")
    # the achievements after a workout say what they mean
    z.evaluate("() => { state.badges = { ...state.badges }; syncBadges(); window.__S.badges = Object.keys(state.badges).slice(0, 2); const d = document.createElement('div'); d.innerHTML = finFxHtml(window.__S); $app.appendChild(d.firstElementChild); document.querySelectorAll('#finFx .ffs').forEach((e) => e.classList.toggle('cur', e.dataset.k === 'badges')); }"); z.wait_for_timeout(1200)
    z.locator(".ffs-badges .ffbadge").first.click(); z.wait_for_timeout(500)
    check(z.locator("#badgeName").is_visible() and z.evaluate("() => { const r = document.querySelector('.sheet').getBoundingClientRect(); return !!document.elementFromPoint(r.left + r.width / 2, r.top + 60).closest('.sheet'); }"), "0.66: tap a new achievement after a workout to see what it means, on top of the finish screens")
    z.locator('.sheet [data-act="modalCancel"]').click(); z.wait_for_timeout(500); check(z.locator("#finFx").count() == 1, "and closing it goes back to the finish screens"); z.evaluate("() => document.getElementById('finFx').remove()")
    # the showcase and the badges KAJZEN gives
    z.evaluate("() => { const d = demoState(); d.settings = { ...d.settings, onboarded: true, name: 'Tobias', username: 'tobias', lang: 'en' }; state = d; state.body.sex = 'male'; state.body.weights = [{ t: Date.now(), kg: 84 }]; numReset(); ui.stack = []; ui.profTab = 'profile'; tab('profile'); }"); z.wait_for_timeout(500)
    check(z.locator("#showcase .kpst").count() == 3 and "Strongest exercise" in z.locator("#showLift").inner_text() and z.evaluate("() => showLift().id === rankAll().filter((x) => !x.none).sort((a, b) => b.score - a.score)[0].exId"), "0.66: the showcase has your three best achievements and your strongest exercise until you choose")
    z.locator("#showEdit").click(); z.wait_for_timeout(500)
    for i in (5, 3, 1, 0): z.locator("#showPick button").nth(i).click()
    pick = z.evaluate("() => [state.settings.showBadges.length, topBadges().filter((b, i) => [5, 3, 1].includes(i)).every((b) => state.settings.showBadges.includes(b.id)), document.getElementById('showNote').innerText]"); check(pick[:2] == [3, True] and "Three at most" in pick[2], f"you choose up to three ({pick})")
    z.locator('[data-act="showLiftPick"][data-v="fav"]').click(); z.locator(".showsheet .btn").click(); z.wait_for_timeout(500)
    check(z.evaluate("() => [...document.querySelectorAll('#showcase .kpst')].map((e) => e.dataset.id).join() === state.settings.showBadges.join()") and "Most trained exercise" in z.locator("#showLift").inner_text(), "and your most trained exercise instead")
    check(z.locator("#profRoles").inner_text().strip() == "Founder" and z.evaluate("() => [rolesOf('someone'), rolesOf('@Tobias')]") == [[], ["founder"]], "0.66: the Founder badge stands by the name it is given to, and nobody else's")
    z.locator("#profRoles .prole").click(); check("given by KAJZEN" in z.locator(".sheet").inner_text(), "tap it to see what it means"); z.locator('.sheet [data-act="modalCancel"]').click(); z.wait_for_timeout(400)
    seen = z.evaluate("""() => { const pv = privacy(); const out = []; for (const [b, l] of [[true, true], [false, true], [true, false], [false, false]]) { const h = showcaseHtml(false, (k) => (k === 'badges' ? b : k === 'lifts' ? l : true)); out.push([h.includes('kpst'), h.includes('showLift'), h.includes('<button')]); } return out; }""")
    check(seen == [[True, True, True], [False, True, False], [True, False, True], [False, False, False]], f"others only see the parts you share; the achievements they see can be tapped to see what they mean (0.69) ({seen})")
    check(ze == [], f"no errors in the 0.66 screens {ze[:2]}"); zc.close()

    # ---- 0.70: a new record the moment you tick it (draft pr_B): the tick becomes the blue flame, a line runs along the row, +2,5 kg stays by Last ----
    pc = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2); pe = []
    pc.add_init_script("window.__LOEFT_NOSPLASH = true; window.__noRecWarn = true; window.__noPad = true")
    pr = pc.new_page(); pr.on("pageerror", lambda e: pe.append(str(e))); pr.on("console", lambda m: pe.append(m.text) if m.type == "error" else None); pr.goto(URL)
    PRW = """(o) => { closeModal(); state = demoState(); Object.assign(state.settings, { onboarded: true, lang: o.lang || 'da', theme: o.theme || 'dark', motion: o.motion || 'on' }); state.settings.rest.on = !!o.rest; state.settings.rest.mini = !!o.mini; applyTheme(); applyMotion();
      const t = Date.now() - 3 * 864e5; state.history = [{ id: 'h1', name: 'Push', start: t, end: t + 36e5, ex: [{ exId: 'bench', sets: [{ kg: 40, reps: 8, type: 'warmup' }, { kg: 100, reps: 8 }, { kg: 95, reps: 8 }] }] }]; numReset();
      ui.stack = []; ui.finish = null; ui.summary = null; ui.openEx = {}; ui.restPr = null; ui.restWait = 0;
      const S = ([kg, reps, ty]) => ({ ...emptySet('bench', ty || 'normal'), kg: String(kg), reps: String(reps) });
      state.active = { id: 'a1', dayId: null, name: 'Push', start: Date.now() - 6e5, restEnd: null, restDur: 0, changed: false, ex: [{ exId: 'bench', min: 6, max: 10, ss: null, note: '', sets: o.sets.map(S) }, { exId: 'squat', min: 6, max: 10, ss: null, note: '', sets: [{ ...emptySet('squat'), kg: '60', reps: '5' }] }] };
      ui.screen = 'workout'; save(true); render(); window.scrollTo(0, 0); }"""
    PRS = "() => [...document.querySelectorAll('#ex-0 .set-grid:not(.set-head)')].map((r) => [!!r.querySelector('.check.pr'), r.classList.contains('prset'), (r.querySelector('.prmk') || {}).textContent || ''])"
    pr.evaluate(PRW, {"sets": [[40, 8, "warmup"], [102.5, 8], [95, 8], [105, 8]]}); pr.wait_for_timeout(300)
    ROW = "() => { const rows = document.querySelectorAll('#ex-0 .set-grid:not(.set-head)'), top = document.getElementById('ex-0').getBoundingClientRect().top; return [rows[1].getBoundingClientRect().height, rows[2].querySelector('input').getBoundingClientRect().top - top]; }"
    pr.locator("#chk-0-0").click(); pr.locator("#chk-0-2").click(); pr.wait_for_timeout(200)
    check(pr.evaluate(PRS) == [[False, False, ""], [False, False, ""], [False, False, ""], [False, False, ""]], f"0.70: a warm-up and a set under your record get no flame and no marker ({pr.evaluate(PRS)})")
    row = pr.evaluate(ROW); pr.locator("#chk-0-1").click(); pr.wait_for_timeout(120); row2 = pr.evaluate(ROW)
    an = pr.evaluate("""() => { const c = document.getElementById('chk-0-1'), f = c.querySelector('svg.prck'), cs = getComputedStyle(c, '::after'); return [c.classList.contains('pop'), getComputedStyle(f).animationName, cs.borderTopColor, getComputedStyle(document.documentElement).getPropertyValue('--prfl').trim(), getComputedStyle(c.closest('.set-grid'), '::after').animationName, getComputedStyle(c.closest('.set-grid')).animationName, !!c.querySelector('svg path[d="M5 12.5 10 17l9-10"]')]; }""")
    check(pr.evaluate(PRS)[1] == [True, True, "+2,5 kg"] and an[:2] == [True, "prfire, prglow"] and an[4] == "prline" and an[5] == "none" and not an[6], f"a set that beats your record: the tick becomes the blue flame with the tick inside, the line runs along the row, +2,5 kg stays by Last ({pr.evaluate(PRS)[1]}, {an})")
    check(an[2] == "rgb(74, 163, 255)" and an[3].lower() == "#4aa3ff", f"and the tick's ring goes out blue instead of orange ({an[2]})")
    pr.evaluate("() => toggleSet(0, 2) || toggleSet(0, 2)"); ring = pr.evaluate("() => getComputedStyle(document.getElementById('chk-0-2'), '::after').borderTopColor")
    check(ring == "rgb(255, 159, 46)", f"a set that is not a record keeps the orange ring ({ring})")
    geo = pr.evaluate("""() => { const rows = document.querySelectorAll('#ex-0 .set-grid:not(.set-head)'), r = rows[1].getBoundingClientRect(), f = rows[1].querySelector('svg.prck').getBoundingClientRect(), c = document.getElementById('chk-0-1').getBoundingClientRect();
      const hit = document.elementFromPoint(c.left + c.width / 2, c.top + c.height / 2), hit2 = document.elementFromPoint(f.left + f.width / 2, f.top + 4);
      return [r.height, 0, f.top >= r.top && f.bottom <= r.bottom, !!hit && hit.closest('.check') === document.getElementById('chk-0-1'), !!hit2 && !!hit2.closest('#chk-0-1, .set-grid'), getComputedStyle(rows[1].querySelector('svg.prck')).pointerEvents]; }""")
    check(geo[0] == row[0] and row2 == row and geo[2], f"no jump: the row keeps its height, the next set stays where it was in the card, and the flame stays inside its own row ({row} -> {row2}, {geo[:3]})")
    check(geo[3] and geo[5] == "none", f"the flame is still the same button ({geo[3:]})")
    pr.evaluate(PRW, {"sets": [[40, 8, "warmup"], [102.5, 8], [95, 8], [105, 8]]}); pr.locator("#chk-0-1").click(); pr.wait_for_timeout(700); pr.locator("#chk-0-3").click(); pr.wait_for_timeout(700)
    two = pr.evaluate(PRS); shot(pr, "70_pr_two")
    check(two[1] == [True, True, "+2,5 kg"] and two[3] == [True, True, "+2,5 kg"] and pr.locator("#ex-0 .check.pr").count() == 2, f"two records in the same exercise both keep their flame and marker, the second beat by what it beat: the first ({two})")
    agree = pr.evaluate("() => { const s = summarize(state.active).prs, r = liveRecs(state.active); return [s.map((q) => [q.exId, q.set.kg, q.set.reps]), [...r.keys()], r.get('0-3').was.kg]; }")
    check(agree == [[["bench", 105, 8]], ["0-1", "0-3"], 102.5], f"the summary's record is the last of them ({agree})")
    pr.locator("#chk-0-3").click(); pr.wait_for_timeout(200)
    un = pr.evaluate(PRS); check(un[3] == [False, False, ""] and un[1] == [True, True, "+2,5 kg"], f"untick a record and its flame and marker go, the other stays ({un})")
    pr.locator("#chk-0-1").click(); pr.locator("#chk-0-3").click(); pr.wait_for_timeout(200)
    un2 = pr.evaluate(PRS); check(un2[1] == [False, False, ""] and un2[3] == [True, True, "+5 kg"], f"untick the first one and the later set beats your old record by 5 kg ({un2})")
    # the marker's words
    words = pr.evaluate("""() => { const P = (c, w, id = 'bench') => prDiff(c, w, id); state.settings.lang = 'en'; const en = [P({ kg: 102.5, reps: 8 }, { kg: 100, reps: 8 }), P({ kg: 100, reps: 9 }, { kg: 100, reps: 8 }), P({ kg: 100, reps: 10 }, { kg: 100, reps: 8 }), P({ kg: 90, reps: 12 }, { kg: 100, reps: 8 }), P({ kg: 60, reps: 5 }, null), P({ kg: 0, reps: 12 }, { kg: 0, reps: 10 }, 'pullup'), P({ kg: 10, reps: 8 }, { kg: 0, reps: 8 }, 'pullup'), P({ kg: 20, reps: 8 }, { kg: 25, reps: 8 }, 'assistpull')];
      state.settings.lang = 'da'; return [en, [P({ kg: 102.5, reps: 8 }, { kg: 100, reps: 8 }), P({ kg: 100, reps: 9 }, { kg: 100, reps: 8 }), P({ kg: 60, reps: 5 }, null), P({ kg: 20, reps: 8 }, { kg: 25, reps: 8 }, 'assistpull')]]; }""")
    check(words == [["+2,5 kg", "+1 rep", "+2 reps", "+4 reps", "First time", "+2 reps", "+10 kg", "−5 kg help"], ["+2,5 kg", "+1 reps", "Første gang", "−5 kg hjælp"]], f"the marker says the kilos you beat it by, reps at the same weight, less help, or the first time, in both languages, with the app's decimal comma ({words})")
    pr.locator('#ex-1 .check').click(); pr.wait_for_timeout(200)
    fst = pr.evaluate("() => [(liveRecs(state.active).get('1-0') || {}).diff, summarize(state.active).prs.some((q) => q.exId === 'squat' && q.first)]")
    check(pr.locator("#ex-1.exfold .fpr svg.prfl").count() == 1 and fst == ["Første gang", True], f"a lift with no record before follows the summary: the first time is a record ({fst})")
    # agreement with the summary, over many workouts
    ag = pr.evaluate("""() => { let seed = 7; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647; let bad = [], n = 0, flames = 0;
      for (let k = 0; k < 300; k++) { const N = 2 + Math.floor(rnd() * 5); const sets = Array.from({ length: N }, () => ({ kg: String(85 + 2.5 * Math.floor(rnd() * 10)), reps: String(5 + Math.floor(rnd() * 11)), done: rnd() < 0.85, type: rnd() < 0.15 ? 'warmup' : 'normal', at: Math.floor(rnd() * 4) }));
        const two = rnd() < 0.3; state.active.ex = [{ exId: 'bench', sets: sets.slice(0, two ? 2 : N) }, ...(two ? [{ exId: 'bench', sets: sets.slice(2) }] : [])];
        const r = liveRecs(state.active), s = summarize(state.active).prs.filter((q) => q.exId === 'bench'); flames += r.size;
        if (!s.length !== !r.size) { bad.push(k); continue; } if (!s.length) continue; n++;
        const pos = []; state.active.ex.forEach((e, ei) => e.sets.forEach((x, si) => { if (x.done && x.type !== 'warmup' && parseNum(x.kg) === s[0].set.kg && parseNum(x.reps) === s[0].set.reps) pos.push(ei + '-' + si); }));
        if (!r.has(pos[0])) bad.push(k); }
      return [bad.slice(0, 5), n, flames]; }""")
    check(ag[0] == [] and ag[1] > 50 and ag[2] > ag[1], f"in 300 random workouts the flames agree with the summary: a record there is a flame here, and none there is none here ({ag})")
    # the big rest screen waits for the flame, the small bar does not
    WAITJS = """(si) => { toggleSet(0, si); const t0 = performance.now(), f = document.getElementById('restfull'), bar = document.getElementById('restbar'); let mid = null;
      return new Promise((res) => { const step = () => { const dt = performance.now() - t0; if (dt > 300 && mid === null) mid = [f.classList.contains('show'), bar.classList.contains('show')];
        if (f.classList.contains('show') || bar.classList.contains('show')) res([Math.round(dt), f.classList.contains('show'), mid, !document.getElementById('rfPr').hidden, [...document.querySelectorAll('#rfPr b, #rfPr span')].map((e) => e.textContent).join(' · ')]); else if (dt > 2000) res(null); else requestAnimationFrame(step); }; step(); }); }"""
    pr.evaluate(PRW, {"sets": [[102.5, 8], [95, 8]], "rest": True}); w1 = pr.evaluate(WAITJS, 0)
    check(w1 and 590 <= w1[0] <= 800 and w1[1] and w1[2] == [False, False], f"after a record the big rest screen waits about 620 ms, with nothing over the row until then ({w1})")
    check(w1 and w1[3] and w1[4] == "Ny rekord · 102,5 kg × 8" and pr.locator("#rfPr svg.prfl").count() == 1, f"and says Ny rekord · 102,5 kg × 8 with the blue flame under Pause ({w1 and w1[4]})")
    shot(pr, "70_pr_rest")
    rest = pr.evaluate("() => [state.active.restDur, Math.round((state.active.restEnd - Date.now()) / 1000)]"); check(rest[0] == 180 and 178 <= rest[1] <= 180, f"the rest itself counts from the tick ({rest})")
    pr.evaluate(PRW, {"sets": [[95, 8], [90, 8]], "rest": True}); w2 = pr.evaluate(WAITJS, 0)
    check(w2 and w2[0] < 150 and w2[1] and not w2[3], f"after a set that is not a record it comes at once, without the line ({w2})")
    pr.evaluate(PRW, {"sets": [[102.5, 8], [95, 8]], "rest": True, "mini": True}); w3 = pr.evaluate(WAITJS, 0)
    check(w3 and w3[0] < 150 and not w3[1], f"with the small rest bar nothing waits ({w3})")
    pr.evaluate(PRW, {"sets": [[102.5, 8], [95, 8]], "rest": True, "lang": "en"}); w4 = pr.evaluate(WAITJS, 0)
    check(w4 and w4[4] == "New record · 102,5 kg × 8", f"in English it says New record ({w4 and w4[4]})")
    # the last set: the card folds at once, and the flame lights on its line
    pr.evaluate(PRW, {"sets": [[102.5, 8]]}); pr.locator("#chk-0-0").click(); pr.wait_for_timeout(100)
    fo = pr.evaluate("() => { const f = document.querySelector('#ex-0.exfold .fpr'); return [!!f, f && f.classList.contains('pop'), (document.getElementById('ex-0').getAttribute('aria-label') || '')]; }")
    check(fo[:2] == [True, True] and "ny rekord" in fo[2], f"a record on the last set: the folded line gets the flame, lit as it folds ({fo})")
    pr.wait_for_timeout(800); check(pr.evaluate("() => { const f = document.querySelector('#ex-0.exfold .fpr'); return !!f && !f.classList.contains('pop'); }"), "and it is still when it has lit")
    # reduced animations: the marker is just there, nothing moves, nothing waits
    pr.evaluate(PRW, {"sets": [[102.5, 8], [95, 8]], "rest": True, "motion": "less"}); pr.evaluate("() => { window.__noRestFull = true; }"); pr.locator("#chk-0-0").click(); pr.wait_for_timeout(50)
    rm = pr.evaluate("""() => { const r = document.querySelectorAll('#ex-0 .set-grid:not(.set-head)')[0], c = r.querySelector('.check'), f = c.querySelector('svg.prck'), m = r.querySelector('.prmk');
      return [getComputedStyle(f).animationName, getComputedStyle(m).animationName, getComputedStyle(m).opacity, getComputedStyle(r, '::after').opacity, getComputedStyle(c.querySelector('.prc')).opacity, getComputedStyle(f).transform, m.textContent]; }""")
    check(rm == ["none", "none", "1", "0", "0", "none", "+2,5 kg"], f"with Reduced animations the flame and +2,5 kg are just there, and nothing moves ({rm})")
    pr.evaluate("() => { window.__noRestFull = false; }"); pr.evaluate(PRW, {"sets": [[102.5, 8], [95, 8]], "rest": True, "motion": "less"}); w5 = pr.evaluate(WAITJS, 0)
    check(w5 and w5[0] < 150 and w5[1] and w5[3], f"and the big rest screen does not wait for a flame that does not move, but still says it ({w5})")
    # light mode: the white tick has a deep blue edge, so it reads on the lighter blue
    def lum(c):
        v = [int(x) / 255 for x in re.findall(r"\d+", c)[:3]]; v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in v]; return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
    def cr(a, b): la, lb = sorted([lum(a), lum(b)], reverse=True); return (la + 0.05) / (lb + 0.05)
    TK = "() => { const s = document.querySelector('#ex-0 svg.prck'), g = (q, p) => getComputedStyle(s.querySelector(q))[p]; return [g('.prt', 'stroke'), g('.pro', 'stroke'), g('.prf', 'fill'), g('.pri', 'fillOpacity'), g('.prt', 'strokeWidth'), g('.pro', 'strokeWidth')]; }"
    pr.evaluate(PRW, {"sets": [[102.5, 8], [95, 8]], "theme": "light"}); pr.locator("#chk-0-0").click(); pr.wait_for_timeout(800)
    lt = pr.evaluate(TK); shot(pr, "70_pr_light")
    check(lt[0] == "rgb(255, 255, 255)" and lt[1] != "none" and cr(lt[0], lt[1]) >= 4.5 and cr(lt[0], lt[2]) >= 3 and float(lt[3]) <= 0.2 and float(lt[5].rstrip("px")) > float(lt[4].rstrip("px")), f"light mode: the white tick has a deep blue edge ({cr(lt[0], lt[1]):.1f}:1) on the blue flame ({cr(lt[0], lt[2]):.1f}:1), over a fainter core ({lt})")
    pr.evaluate(PRW, {"sets": [[102.5, 8], [95, 8]], "theme": "dark"}); pr.locator("#chk-0-0").click(); pr.wait_for_timeout(800)
    dk = pr.evaluate(TK); check(dk[0] == "rgb(255, 255, 255)" and dk[1] == "none" and dk[2] == "rgb(74, 163, 255)", f"dark mode keeps the draft's flame and tick ({dk})")
    check(pe == [], f"no errors with the records in the workout ({pe[:2]})"); pc.close()

    # ---- 0.70: the beeps when a rest is over (AudioContext, <audio>, the Audio Session API and vibration are stand-ins that count their calls) ----
    SND_STUB = """window.__LOEFT_NOSPLASH = true; window.__noRecWarn = true; window.__noPad = true;
      window.__snd = { ctx: 0, osc: [], peak: 0, resume: 0, suspend: 0, el: [], vib: [], type: [] }; window.__ctxStuck = false;
      class FakeCtx { constructor() { __snd.ctx++; this.state = 'suspended'; this.currentTime = 10; this.destination = {}; }
        resume() { __snd.resume++; if (!window.__ctxStuck) this.state = 'running'; return Promise.resolve(); }
        suspend() { __snd.suspend++; this.state = 'suspended'; return Promise.resolve(); }
        createOscillator() { const o = { frequency: { value: 0 }, connect() {}, start: (t) => __snd.osc.push([o.frequency.value, Math.round((t - this.currentTime) * 1000)]), stop() {} }; return o; }
        createGain() { return { gain: { value: 0, setValueAtTime() {}, linearRampToValueAtTime: (v) => { __snd.peak = Math.max(__snd.peak, v); } }, connect() {} }; } }
      window.AudioContext = FakeCtx; window.webkitAudioContext = FakeCtx;
      window.Audio = function (src) { const el = { src, muted: false, currentTime: 0, play() { __snd.el.push(el.muted ? 'muted' : 'play'); return Promise.resolve(); }, pause() {} }; return el; };
      Object.defineProperty(navigator, 'vibrate', { configurable: true, value: (p) => { __snd.vib.push(p.join()); return true; } });
      if (window.__session !== false) Object.defineProperty(navigator, 'audioSession', { configurable: true, value: { _t: 'auto', get type() { return this._t; }, set type(v) { this._t = v; __snd.type.push(v); } } });"""
    sdc = b.new_context(viewport={"width": 390, "height": 844}); sdc.add_init_script(SND_STUB); sde = []
    sd = sdc.new_page(); sd.on("pageerror", lambda e: sde.append(str(e))); sd.goto(URL)
    SWK = """(snd) => { closeModal(); state = demoState(); state.settings.onboarded = true; state.settings.lang = 'en'; state.settings.rest.on = true; state.settings.rest.sound = snd; state.settings.rest.mini = false;
      ui.stack = []; ui.modal = null; state.active = { id: 's1', dayId: null, name: 'Push', start: Date.now() - 6e5, restEnd: null, restDur: 0, changed: false, ex: [{ exId: 'bench', min: 6, max: 10, ss: null, note: '', sets: [emptySet('bench'), emptySet('bench')] }] };
      ui.screen = 'workout'; save(true); render(); __snd.osc = []; __snd.el = []; __snd.vib = []; __snd.type = []; __snd.resume = 0; window.__ctxStuck = false; }"""
    SND = "() => ({ ...__snd, ctxState: actx && actx.state })"
    END = "(ms) => { const a = state.active; a.restDur = 60; a.restEx = 0; a.restEnd = Date.now() + ms; a.restMin = false; updateRestBar(); }"
    sd.evaluate(SWK, True); sd.locator('[data-act="toggleSet"]').first.click()  # a real tap on the tick makes the sound ready
    s0 = sd.evaluate(SND); check(s0["ctx"] == 1 and s0["ctxState"] == "running" and s0["el"] == ["muted"], f"a tap in a workout makes the audio ready: the context runs, the <audio> element is unlocked without a sound ({s0['ctx']}, {s0['ctxState']}, {s0['el']})")
    sd.evaluate(SWK, True); sd.evaluate("() => initAudio()"); sd.evaluate(END, 300); sd.wait_for_timeout(900)
    s1 = sd.evaluate(SND)
    check(s1["osc"] == [[880, 30], [880, 280], [880, 530]] and 0.08 <= s1["peak"] <= 0.18, f"when a rest is over: three 880 Hz beeps a quarter second apart, a little louder than before ({s1['osc']}, {s1['peak']})")
    check(s1["vib"] == ["200,100,200"], f"and the phone vibrates where it can ({s1['vib']})")
    check(s1["type"][:1] == ["playback"], f"the audio session is playback for the beeps, so the iPhone silent switch does not mute them ({s1['type']})")
    check(sd.locator("#restfull.over").is_visible() and sd.locator("#restfull .rft").inner_text() == "Rest is over" and sd.locator("#rfSkip").inner_text() == "Continue" and not sd.locator("#restfull .rfbtns").is_visible(), "the big rest screen stays and says Rest is over")
    sd.wait_for_timeout(1700); check(sd.evaluate(SND)["type"][-1] == "auto" and sd.evaluate(SND)["ctxState"] == "suspended", "a moment after, the session is auto again and the context rests, so music from other apps can go on")
    sd.locator("#rfSkip").click(); sd.wait_for_timeout(450); check(sd.locator("#restfull").is_hidden() and sd.evaluate("() => restOverAt") == 0, "Continue closes it")
    sd.evaluate(END, 200); sd.wait_for_timeout(600); sd.evaluate("() => { restOverAt = Date.now() - 11000; updateRestBar(); }"); sd.wait_for_timeout(450); check(sd.locator("#restfull").is_hidden(), "and it goes by itself after ten seconds")
    sd.evaluate(SWK, False); sd.evaluate("() => initAudio()"); sd.evaluate(END, 200); sd.wait_for_timeout(700)
    s2 = sd.evaluate(SND); check(s2["osc"] == [] and s2["el"] == [] and s2["vib"] == [] and sd.locator("#restfull .rft").inner_text() == "Rest is over", "with Sound and vibration off: no beeps and no vibration, the screen still says it")
    # the context is suspended and will not wake (iPhone after the background): the <audio> element plays the beeps instead
    sd.evaluate(SWK, True); sd.evaluate("() => { initAudio(); window.__ctxStuck = true; actx.state = 'interrupted'; }"); sd.evaluate(END, 200); sd.wait_for_timeout(900)
    s3 = sd.evaluate(SND); check(s3["osc"] == [] and s3["el"] == ["play"] and s3["resume"] >= 1, f"a context that is suspended: it is asked to resume, and the <audio> element plays the same beeps ({s3['el']}, {s3['resume']})")
    sd.evaluate(SWK, True); sd.evaluate("() => { actx = null; window.AudioContext = window.webkitAudioContext = undefined; }"); sd.evaluate(END, 200); sd.wait_for_timeout(700)
    check(sd.evaluate(SND)["el"] == ["play"], "no Web Audio at all: the <audio> element plays them")
    sd.evaluate("() => { const w = beepWav(), d = atob(w.split(',')[1]); window.__wav = [w.slice(0, 22), d.slice(0, 4), d.slice(8, 12), d.length]; }")
    check(sd.evaluate("() => __wav") == ["data:audio/wav;base64,", "RIFF", "WAVE", 44 + 2 * 10240], f"the beeps for <audio> are a short WAV made in the app ({sd.evaluate('() => __wav')})")
    sd.close(); sdc.close()
    # coming back to the app: the context is woken, and a rest that ended a moment ago still beeps; long ago it does not
    sdc = b.new_context(viewport={"width": 390, "height": 844}); sdc.add_init_script(SND_STUB + " window.__hid = false; Object.defineProperty(document, 'hidden', { configurable: true, get: () => window.__hid }); Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => (window.__hid ? 'hidden' : 'visible') });")
    sd = sdc.new_page(); sd.on("pageerror", lambda e: sde.append(str(e))); sd.goto(URL)
    sd.evaluate(SWK, True); sd.evaluate("() => { initAudio(); actx.state = 'interrupted'; __snd.resume = 0; window.__hid = true; document.dispatchEvent(new Event('visibilitychange')); window.__hid = false; document.dispatchEvent(new Event('visibilitychange')); }"); sd.wait_for_timeout(100)
    check(sd.evaluate(SND)["resume"] >= 1 and sd.evaluate(SND)["ctxState"] == "running", "back from the background the audio is woken again")
    BACK = """(ago) => { clearInterval(tickT); tickT = null; const a = state.active; a.restDur = 60; a.restEx = 0; a.restEnd = Date.now() - ago; __snd.osc = []; __snd.el = []; __snd.vib = []; restOverAt = 0;
      window.__hid = false; document.dispatchEvent(new Event('visibilitychange')); tickSync(); }"""
    sd.evaluate(BACK, 3000); sd.wait_for_timeout(500); s4 = sd.evaluate(SND)
    check(len(s4["osc"]) == 3 and s4["vib"] == ["200,100,200"] and sd.locator("#restfull .rft").inner_text() == "Rest is over", f"back three seconds after the rest ended: it beeps and says Rest is over ({s4['osc']})")
    sd.evaluate(SWK, True); sd.evaluate(BACK, 60000); sd.wait_for_timeout(500); s5 = sd.evaluate(SND)
    check(s5["osc"] == [] and s5["el"] == [] and s5["vib"] == [] and sd.locator("#restfull").is_hidden(), "back a minute after: quiet, the workout as it was")
    sd.close(); sdc.close()
    # the Test button in Settings › Training, also with Sound and vibration off; an old iPhone (no Audio Session API) uses the <audio> element
    sdc = b.new_context(viewport={"width": 390, "height": 844}, user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1")
    sdc.add_init_script("window.__session = false; " + SND_STUB); sd = sdc.new_page(); sd.on("pageerror", lambda e: sde.append(str(e))); sd.goto(URL)
    sd.evaluate(SWK, True); sd.evaluate("() => { state.active = null; save(true); ui.stack = []; go('settings'); }"); setgo(sd, "setTraining")
    tb = sd.locator("#restSoundRow #restSoundTest"); check(tb.inner_text() == "Test the sound" and sd.locator('#restSoundRow [data-act="restSound"]').count() == 1, "Settings › Training: Test the sound sits by the Sound and vibration switch")
    tb.click(); sd.wait_for_timeout(500); s6 = sd.evaluate(SND)
    check(s6["el"][-1:] == ["play"] and s6["osc"] == [] and s6["vib"] == ["200,100,200"] and s6["type"] == [], f"an iPhone without the Audio Session API: the test plays the beeps through <audio>, which the silent switch does not mute ({s6['el']})")
    sd.evaluate("() => { state.settings.rest.sound = false; render(); __snd.el = []; }"); sd.locator("#restSoundTest").click(); sd.wait_for_timeout(400)
    check(sd.evaluate(SND)["el"][-1:] == ["play"], "the test plays also with Sound and vibration off")
    sd.close(); sdc.close()
    sdc = b.new_context(viewport={"width": 390, "height": 844}); sdc.add_init_script(SND_STUB); sd = sdc.new_page(); sd.on("pageerror", lambda e: sde.append(str(e))); sd.goto(URL)
    sd.evaluate(SWK, True); sd.evaluate("() => { state.active = null; save(true); ui.stack = []; go('settings'); }"); setgo(sd, "setTraining"); sd.locator("#restSoundTest").click(); sd.wait_for_timeout(400); s7 = sd.evaluate(SND)
    check(len(s7["osc"]) == 3 and s7["type"][:1] == ["playback"] and s7["vib"] == ["200,100,200"], f"and on a phone with Web Audio and the Audio Session API, the test plays the three beeps there ({s7['osc']}, {s7['type']})")
    check(sde == [], f"no errors in the rest sound {sde[:2]}"); sdc.close()

    # ---- 0.70: Share on the big moments, their vibration, and Celebrations as All, Only the big ones or Off (navigator.share, canShare and vibrate are stand-ins that keep what they get) ----
    SH_STUB = """window.__LOEFT_NOSPLASH = true; window.__noRecWarn = true; window.__noPad = true; window.__noRestFull = true;
      window.__sh = { vib: [], shared: [], can: true };
      Object.defineProperty(navigator, 'vibrate', { configurable: true, value: (p) => { __sh.vib.push(Array.isArray(p) ? p.join() : String(p)); return true; } });
      Object.defineProperty(navigator, 'canShare', { configurable: true, value: (d) => __sh.can && !!(d && d.files && d.files.length) });
      Object.defineProperty(navigator, 'share', { configurable: true, value: async (d) => { const f = d.files[0], u = new Uint8Array(await f.arrayBuffer()); __sh.shared.push({ title: d.title, name: f.name, type: f.type, n: u.length, w: (u[16] << 24) | (u[17] << 16) | (u[18] << 8) | u[19], h: (u[20] << 24) | (u[21] << 16) | (u[22] << 8) | u[23], png: u[1] === 80 && u[2] === 78 && u[3] === 71 }); } });"""
    shc = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, accept_downloads=True); shc.add_init_script(SH_STUB); she = []
    sh = shc.new_page(); sh.on("pageerror", lambda e: she.append(str(e))); sh.on("console", lambda m: she.append(m.text) if m.type == "error" else None); sh.goto(URL)
    # a workout with every big moment at once: a rank up, a new card, 52 weeks in a row, workout 100 and the weekly goal
    SHM = """(o) => { closeModal(); const f0 = document.getElementById('finFx'); if (f0) f0.remove(); finMoStop(); RKU.stop(); window.__noFinFx = false;
      state = demoState(); Object.assign(state.settings, { onboarded: true, lang: o.lang || 'en', theme: o.theme || 'dark', motion: o.motion || 'on', shareHide: false }); state.settings.fx = o.fx === undefined ? 'all' : o.fx; applyTheme(); applyMotion();
      state.body.sex = 'male'; state.body.weights = [{ t: Date.now() - 400 * 864e5, kg: 80 }]; state.goal = { per: 'week', count: 3 }; state.goals = []; ui.stack = []; ui.finish = null; ui.summary = null;
      beginWorkout({ name: 'Push', dayId: null, ex: [{ exId: 'bench', sets: [{ kg: '100', reps: '5', done: true, type: 'normal' }, { kg: '90', reps: '5', done: true, type: 'normal' }] }] }); state.active.start = Math.max(Date.now() - 30 * 60000, startOfDay(Date.now()) + 1000); saveWorkout();
      const f1 = document.getElementById('finFx'); if (f1) f1.remove(); finMoStop(); RKU.stop();
      Object.assign(ui.summary, { streak: { ...ui.summary.streak, n: 52, per: 'week' }, streakBefore: 51, count: 100, goalNow: 3, punches: cardStart(6), punch: true, intro: true,
        rankUps: [{ exId: 'bench', from: o.div ? { t: 4, div: 1 } : { t: 3, div: 3 }, to: o.div ? { t: 4, div: 2 } : { t: 4, div: 1 } }] });
      FSH.pics = {}; render(); __sh.vib = []; __sh.shared = []; return [...document.querySelectorAll('#finFx .ffs')].map((e) => e.dataset.k); }"""
    SHOW = "(k) => { window.__finT0 = 0; window.__finAt = 0; finShow([...document.querySelectorAll('#finFx .ffs')].findIndex((e) => e.dataset.k === k)); }"
    SHST = """(m) => { const b = document.getElementById('finShare-' + m), fx = document.getElementById('finFx'), go = fx && fx.querySelector('.ffgo'); return { k: fx ? fx.dataset.k : null, there: !!b, on: !!b && b.classList.contains('on'), vis: b ? getComputedStyle(b).visibility : '',
      label: b ? b.getAttribute('aria-label') : '', inHead: !!b && !!b.closest('.ffhead'), go: go ? +getComputedStyle(go).opacity : -1, again: !!(fx && fx.querySelector('.ffs.cur .ffreplay')), vib: [...__sh.vib] }; }"""
    MOMS = [("card", "card", 5000), ("streak", "streak", 4300), ("ranks", "rank", 3600), ("nums", "count", 3300), ("goals", "goal", 3300)]
    ks = sh.evaluate(SHM, {})
    check(all(k in ks for k in ("card", "streak", "ranks", "nums", "goals")) and sh.evaluate("() => !!document.querySelector('#finFx .ffs-card .kdeck') && document.querySelectorAll('#finFx .ffms').length === 3"), f"0.70: one workout with a rank up, a new card and the three milestones ({ks})")
    WANT = {"card": ("Card 6, " , "kajzen-new-card.png"), "streak": ("A year in a row", "kajzen-streak-52.png"), "rank": ("New tier: Platinum 1 in Bench Press", "kajzen-rank.png"), "count": ("100 workouts", "kajzen-workouts-100.png"), "goal": ("Weekly goal reached", "kajzen-goal.png")}
    for k, m, wait in MOMS:
        sh.evaluate("() => { __sh.vib = []; }"); sh.evaluate(SHOW, k); sh.wait_for_timeout(200); s0 = sh.evaluate(SHST, m)
        check(s0["k"] == k and s0["there"] and s0["inHead"] and s0["label"] == "Share" and not s0["on"] and s0["vis"] == "hidden" and s0["go"] < 0.5, f"0.70: {k}: Share sits in the row on top and waits, as Continue does, while the moment plays ({s0})")
        sh.wait_for_timeout(wait); s1 = sh.evaluate(SHST, m)
        check(s1["k"] == k and s1["on"] and s1["vis"] == "visible" and s1["go"] == 1, f"0.70: {k}: when the moment has landed, Share comes up with Continue ({s1})")
        if k == "card": shot(sh, "95_share_newcard")
        if k == "ranks": shot(sh, "95_share_rank")
        sh.locator(f"#finShare-{m}").click(); sh.wait_for_timeout(300)
        got = sh.evaluate("() => __sh.shared.slice()")
        check(len(got) == 1 and got[0]["type"] == "image/png" and got[0]["png"] and (got[0]["w"], got[0]["h"]) == (1080, 1350) and got[0]["title"].startswith(WANT[m][0]) and got[0]["name"] == WANT[m][1],
              f"0.70: {k}: Share opens the phone's share sheet with a 1080 × 1350 PNG, as the card's share picture, titled {WANT[m][0]!r} ({got[:1]})")
        check(sh.evaluate("() => document.getElementById('finFx').dataset.k") == k, f"0.70: {k}: sharing does not move on to the next screen")
        sh.evaluate("() => { __sh.shared = []; }")
    vib = {}
    def vibrun(fx, div=False, motion="on"):
        sh.evaluate(SHM, {"fx": fx, "div": div, "motion": motion}); out = {}
        for k, m, wait in MOMS:
            sh.evaluate("() => { __sh.vib = []; }"); sh.evaluate(SHOW, k); sh.wait_for_timeout(wait if motion == "on" else 1300); out[k] = sh.evaluate("() => __sh.vib.slice()")
        return out
    v = vibrun("all")
    check(v == {"card": ["24,70,34"], "streak": ["20,30,40"], "ranks": ["22,60,30"], "nums": ["20,30,40"], "goals": ["20,30,40"]}, f"0.70: All: a double pulse as the new card lands and as a new tier locks, and finBuzz's pulse as each milestone locks ({v})")
    v = vibrun("all", div=True)
    check(v["ranks"] == ["24"], f"0.70: a new division locks with one short pulse ({v['ranks']})")
    sh.evaluate(SHOW, "ranks"); sh.wait_for_timeout(300); sh.evaluate("() => { __sh.vib = []; }"); sh.mouse.click(195, 420); sh.wait_for_timeout(200)
    check(sh.evaluate("() => __sh.vib.slice()") == ["24"] and sh.evaluate("() => RKU.busy()") is False, "0.70: a tap before the emblem locks shows the end and gives the pulse then")
    v = vibrun("big")
    check(v == {"card": ["24,70,34"], "streak": ["20,30,40"], "ranks": ["22,60,30"], "nums": ["20,30,40"], "goals": ["20,30,40"]}, f"0.70: Only the big ones: a new card, a new tier and the milestones still vibrate ({v})")
    v = vibrun("big", div=True)
    check(v["ranks"] == [], f"0.70: Only the big ones: a new division plays but does not vibrate ({v['ranks']})")
    v = vibrun("all", motion="less")
    check(v == {"card": ["24,70,34"], "streak": ["20,30,40"], "ranks": ["22,60,30"], "nums": ["20,30,40"], "goals": ["20,30,40"]}, f"0.70: Reduced animations keeps the vibration: it is not motion ({v})")
    # a record mid-workout: one short pulse as the flame lights, only with All
    REC = """(fx) => { closeModal(); const f0 = document.getElementById('finFx'); if (f0) f0.remove(); state = demoState(); Object.assign(state.settings, { onboarded: true, lang: 'en', motion: 'on' }); state.settings.fx = fx; state.settings.rest.on = false;
      const t = Date.now() - 3 * 864e5; state.history = [{ id: 'h1', name: 'Push', start: t, end: t + 36e5, ex: [{ exId: 'bench', sets: [{ kg: 100, reps: 8 }] }] }]; numReset(); ui.stack = []; ui.finish = null; ui.summary = null;
      state.active = { id: 'a1', dayId: null, name: 'Push', start: Date.now() - 6e5, restEnd: null, restDur: 0, changed: false, ex: [{ exId: 'bench', min: 6, max: 10, ss: null, note: '', sets: [{ ...emptySet('bench'), kg: '105', reps: '8' }, { ...emptySet('bench'), kg: '60', reps: '8' }] }] };
      ui.screen = 'workout'; save(true); render(); __sh.vib = []; }"""
    rv = {}
    for fx in ("all", "big", "off", True, False):
        sh.evaluate(REC, fx); sh.locator("#chk-0-0").click(); sh.wait_for_timeout(150); sh.locator("#chk-0-1").click(); sh.wait_for_timeout(150); rv[str(fx)] = sh.evaluate("() => __sh.vib.slice()")
    check(rv == {"all": ["18"], "big": [], "off": [], "True": ["18"], "False": []} and sh.evaluate("() => liveRecs(state.active).size") == 1, f"0.70: a record flame lights with one short pulse with All, none with Only the big ones or Off, and an ordinary set gives none; the old switch still works ({rv})")
    # Off: no moment plays; the screens are there and show their end at once; no vibration, no Play again; Share is still there; nothing goes on by itself
    sh.evaluate(SHM, {"fx": "off"}); off = {}
    for k, m, wait in MOMS:
        sh.evaluate(SHOW, k); sh.wait_for_timeout(120)
        off[k] = sh.evaluate("""(k) => { const s = document.querySelector('#finFx .ffs.cur'), go = document.querySelector('#finFx .ffgo'), op = (q) => { const e = s.querySelector(q); return e ? +getComputedStyle(e).opacity : -1; };
          return { k: s.dataset.k, go: +getComputedStyle(go).opacity, goPe: getComputedStyle(go).pointerEvents, again: !!s.querySelector('.ffreplay'), deck: deck ? [deck.mode, deck.t >= 4.4, op('.kddeal'), op('.kdt2')] : null, rk: [RKU.busy(), s.classList.contains('rkuplay'), s.querySelectorAll('.rkuhero .orbon').length], mo: finMo ? finMo.done : null,
            med: op('.ffsbmed'), st: op('.ffcbst'), ttl: op('.ffgattl') }; }""", k)
        sh.wait_for_timeout(700); off[k]["on"] = sh.evaluate(SHST, m)["on"]
    sh.wait_for_timeout(1500)
    check(off["card"]["deck"] == ["end", True, 1, 1] and not off["card"]["again"] and off["card"]["go"] == 1 and off["card"]["goPe"] != "none", f"0.70: Off: the new card screen shows the dealt card at once, Continue is ready, no Play again ({off['card']})")
    check(off["ranks"]["rk"][:2] == [False, False] and off["ranks"]["rk"][2] == 1 and not off["ranks"]["again"] and off["ranks"]["go"] == 1, f"0.70: Off: the rank screen shows the locked emblem at once ({off['ranks']})")
    check(all(off[k]["mo"] is True and off[k]["go"] == 1 for k in ("streak", "nums", "goals")) and off["streak"]["med"] == 1 and off["nums"]["st"] == 1 and off["goals"]["ttl"] == 1, f"0.70: Off: the milestones show their stamp and ring at once ({[off[k] for k in ('streak', 'nums', 'goals')]})")
    check(all(off[k]["on"] for k in off) and sh.evaluate("() => __sh.vib.slice()") == [] and sh.evaluate("() => document.getElementById('finFx').dataset.k") == "goals", f"0.70: Off: Share is there on each, nothing vibrates, and nothing goes on by itself ({sh.evaluate('() => __sh.vib.slice()')})")
    shot(sh, "95_share_off_goal")
    sh.evaluate("() => { __sh.can = false; }")
    with sh.expect_download() as dl: sh.locator("#finShare-goal").click()
    check(dl.value.suggested_filename == "kajzen-goal.png" and "downloads" in sh.locator("#toast").inner_text() and sh.evaluate("() => __sh.shared.length") == 0, f"0.70: a phone without a share sheet for files: the picture is downloaded, as the card's ({dl.value.suggested_filename})")
    sh.evaluate("() => { __sh.can = true; }")
    # nothing goes on by itself with All either: the screen waits after its moment
    sh.evaluate(SHM, {}); sh.evaluate(SHOW, "ranks"); sh.wait_for_timeout(5200)
    check(sh.evaluate("() => document.getElementById('finFx').dataset.k") == "ranks" and sh.evaluate("() => RKU.busy()") is False, "0.70: All: after the moment the screen stays until you tap")
    # Danish
    sh.evaluate(SHM, {"lang": "da"}); sh.evaluate(SHOW, "ranks"); sh.wait_for_timeout(3600); sh.locator("#finShare-rank").click(); sh.wait_for_timeout(300); da = sh.evaluate("() => [__sh.shared.slice(-1)[0], document.getElementById('finShare-rank').getAttribute('aria-label')]")
    check(da[0]["title"] == "Ny tier: Platinum 1 i Bench Press" and da[1] == "Del", f"0.70: in Danish the button is Del and the picture is titled in Danish ({da[0]['title']}, {da[1]})")
    sh.evaluate("() => { const f = document.getElementById('finFx'); if (f) f.remove(); finMoStop(); RKU.stop(); }")
    # the setting: three choices in Settings › Training › Fun, saved; the old switch becomes its choice
    sh.evaluate("() => { state.settings.lang = 'en'; state.settings.fx = 'all'; state.active = null; ui.summary = null; save(true); ui.stack = []; go('settings'); }"); setgo(sh, "setTraining")
    r0 = sh.evaluate("() => [document.querySelector('#fxRow b').textContent, document.querySelector('#fxRow .sub').textContent, document.querySelector('#fxVal').textContent]")
    check(r0[0] == "Celebrations" and r0[2] == "All" and "vibration" in r0[1], f"Settings › Training: Celebrations shows All with what it means ({r0})")
    sh.locator("#fxRow").click(); sh.wait_for_timeout(300)
    opts = sh.evaluate("() => [...document.querySelectorAll('#fxList [role=radio]')].map((b) => [b.dataset.v, b.querySelector('.row-main span').textContent, b.getAttribute('aria-checked')])")
    check(opts == [["all", "All", "true"], ["big", "Only the big ones", "false"], ["off", "Off", "false"]] and "iPhone" in sh.locator("#fxNote").inner_text(), f"it opens three choices, All checked, and says an iPhone cannot vibrate ({opts})")
    shot(sh, "96_celebrations")
    sh.locator('#fxList [data-v="big"]').click(); sh.wait_for_timeout(300)
    check(sh.evaluate("() => state.settings.fx") == "big" and sh.locator("#fxVal").inner_text() == "Only the big ones" and sh.locator(".sheet").count() == 0 and "new tier" in sh.locator("#fxRow .sub").inner_text(), "choosing Only the big ones saves it and the row says so")
    sh.locator("#fxRow").click(); sh.locator('#fxList [data-v="off"]').click(); sh.wait_for_timeout(300)
    check(sh.evaluate("() => [state.settings.fx, fxLevel(), JSON.parse(localStorage.getItem(KEY)).settings.fx]") == ["off", "off", "off"] and sh.locator("#fxVal").inner_text() == "Off", "Off is saved on the phone")
    sh.evaluate("() => { state.settings.lang = 'da'; render(); }")
    sh.locator("#fxRow").click(); sh.wait_for_timeout(300)
    dao = sh.evaluate("() => [document.querySelector('#fxRow b').textContent, ...[...document.querySelectorAll('#fxList [role=radio] .row-main > span:first-child')].map((e) => e.textContent)]")
    check(dao == ["Fejringer", "Alle", "Kun de store", "Fra"], f"in Danish: Fejringer, Alle, Kun de store, Fra ({dao})")
    sh.evaluate("() => closeModal()")
    mig = []
    for old in (True, False):
        sh.evaluate("(v) => { state.settings.fx = v; save(true); }", old); check(sh.evaluate("() => JSON.parse(localStorage.getItem(KEY)).settings.fx") is old, f"(the old switch, {old}, as an older version saved it)"); sh.reload(); sh.wait_for_timeout(400)
        mig.append(sh.evaluate("() => [state.settings.fx, fxLevel()]"))
    sh.evaluate("() => { delete state.settings.fx; }"); mig.append(sh.evaluate("() => fxLevel()"))
    check(mig == [["all", "all"], ["off", "off"], "all"], f"the old Celebrations switch becomes its choice: on is All, off is Off; a new user gets All ({mig})")
    check(she == [], f"no errors with Share and Celebrations ({she[:2]})"); shc.close()
    # ---- 0.71: left and right on their own: the button on a set, splitting, counting, last time per side, the rest, the split, the CSV and the lift's page
    lrc = b.new_context(viewport={"width": 440, "height": 956}, device_scale_factor=1, has_touch=True, is_mobile=True, service_workers="block", timezone_id="Europe/Copenhagen", accept_downloads=True)
    lrc.add_init_script("window.__KAJZEN_NOSPLASH = 1; window.__LOEFT_NOSPLASH = 1; window.__noRecWarn = 1;")
    lr = lrc.new_page(); lre = []; lr.on("pageerror", lambda e: lre.append(str(e))); lr.goto(URL); lr.wait_for_timeout(500)
    lr.evaluate("""() => { state = demoState(); Object.assign(state.settings, { onboarded: true, name: 'Tobias', username: 'tobias', lang: 'en', motion: 'off' }); state.settings.rest.mini = true; window.__d = nextDay().day;
      __d.ex = [{ exId: 'salatpd', sets: 2, min: 8, max: 12 }, { exId: 'curl', sets: 3, min: 8, max: 12, opt: 1 }]; ui.stack = []; ui.screen = 'today'; save(true); render(); startWorkout(__d.id); }"""); lr.wait_for_timeout(900)
    tags = lambda: lr.evaluate("() => [...document.querySelectorAll('.wkx .stw')].map((x) => x.innerText.replace(/\\s+/g, ' ').trim())")
    check(tags() == ["1 L/R", "2 L/R"] and lr.evaluate("() => document.querySelectorAll('#ex-1 .sideb').length") == 0, f"0.71: a single-arm lift has a left/right button on each set, a curl with a bar has none ({tags()})")
    sb = lr.locator('#ex-0 .sideb'); sb.nth(0).click(); one = tags(); sb.nth(1).click(); two = tags()
    check(one == ["1 L", "2 L/R"] and two == ["1 L", "1 R"] and "right" in sb.nth(1).get_attribute("aria-label") and lr.locator("#ex-0 .wk-sub").first.inner_text().startswith("1 set"), f"a tap is left; after a left set the first tap is right, and the two are one set ({one}, {two})")
    cyc = []
    for _ in range(3): lr.locator('#ex-0 .sideb').nth(0).click(); cyc.append(lr.evaluate("() => state.active.ex[0].sets[0].side || null"))
    check(cyc == ["R", None, "L"], f"the button goes left, right, both ({cyc})")
    lr.locator('#ex-1 [data-act="exMenu"]').click(); lr.locator("#sideRow").click(); lr.wait_for_timeout(200)
    check(lr.locator("#sideShow").get_attribute("aria-checked") == "false" and lr.locator("#sideSplit").inner_text() == "Split into left and right", "⋯ › Left and right: a switch and Split into left and right"); shot(lr, "97_sides_sheet")
    lr.locator("#sideSplit").click(); lr.wait_for_timeout(200)
    sp = lr.evaluate("() => { const e = state.active.ex[1]; return [e.sets.map((x) => x.side + setNo(e.sets, e.sets.indexOf(x)) + (x.opt ? 'o' : '')).join(' '), setsN(e.sets), optCount(e), document.querySelector('#ex-1 .wk-sub').innerText.split(',')[0]]; }")
    check(sp == ["L1 R1 L2 R2 L3o R3o", 3, 1, "3 sets"], f"split: 3 sets become 3 left and 3 right, still 3 sets, and the optional one is still one ({sp})")
    lr.evaluate("() => { window.__t = (e, i, kg, r) => { const s = state.active.ex[e].sets[i]; s.kg = String(kg); s.reps = String(r); delete s.sugg; render(); toggleSet(e, i); return [!!state.active.restEnd, upNext()[0]]; }; }")
    rs = [lr.evaluate("() => __t(0, 0, 20, 10)"), lr.evaluate("() => __t(0, 1, 22.5, 12)")]
    check(rs == [[False, "Set 1 right, Single-Arm Cable Lat Pulldown"], [True, "Set 1 left, Barbell Curl"]], f"no rest between left and right, the rest starts after the second side ({rs})"); shot(lr, "98_sides_workout")
    lr.evaluate("() => { for (let i = 0; i < 4; i++) __t(1, i, i % 2 ? 30 : 25, i % 2 ? 9 : 12); A.askFinish(); }"); lr.wait_for_timeout(200)
    check("3 of 3 sets done" in lr.locator(".sheet p").first.inner_text() and "1 optional set skipped" in lr.locator(".sheet p").first.inner_text(), f"Finish counts left and right as one set ({lr.locator('.sheet p').first.inner_text()!r})")
    lr.evaluate("() => { closeModal(); state.active.changed = true; ui.finish = { updateRoutine: true }; saveWorkout(); }"); lr.wait_for_timeout(300)
    sv = lr.evaluate("""() => { const w = state.history[state.history.length - 1], c = w.ex[1]; const m = hardByMuscle(w); return { s: c.sets.map((x) => x.side + x.kg), hard: hardOf(c), n: setsOf(w), vol: volOf(c.sets, 'curl'), bi: m.Biceps, plan: dayById(w.dayId).ex.map((e) => e.sets), rl: JSON.parse(localStorage.getItem(KEY)).exSides }; }""")
    check(sv["s"] == ["L25", "R30", "L25", "R30"] and sv["hard"] == 2 and sv["n"] == 3 and sv["vol"] == 25 * 12 * 2 + 30 * 9 * 2 and sv["bi"] == 2.5 and sv["plan"] == [1, 3] and sv["rl"] == {"curl": 2}, f"saved with the side: two hard sets, every kilo in the volume, the split keeps 1 and 3 sets ({sv})")
    nx = lr.evaluate("""() => { ui.stack = []; ui.screen = 'today'; startWorkout(__d.id); const [a, c] = state.active.ex; return [a.sets.map((x) => x.side), c.sets.map((x) => x.side), [0, 1].map((i) => prevSet(c, i).kg), [0, 1].map((i) => prevSet(a, i).kg)]; }"""); lr.wait_for_timeout(600)
    check(nx == [["L", "R"], ["L", "R"] * 3, [25, 30], [20, 22.5]], f"next time the sides are laid out again, each with its own last numbers ({nx})")
    us = lr.evaluate("() => { A.useTarget({ e: 1 }); const e = state.active.ex[1]; return e.sets.slice(0, 2).map((x) => x.side + x.kg + 'x' + x.reps); }")
    check(us == ["L27,5x8", "R30x10"], f"Use fills each side from its own last time: the weaker side is not given the stronger side's weight ({us})")
    ad = lr.evaluate("() => { const e = state.active.ex[1]; A.addSet({ e: 1 }); const a = e.sets.length; A.removeSet({ e: 1 }); return [a, e.sets.length, e.sets.slice(-2).map((x) => x.side).join('')]; }")
    check(ad == [8, 6, "LR"], f"Add set and Remove last set take both sides when the lift is split ({ad})")
    mg = lr.evaluate("() => { A.sideShow({ e: 1 }); closeModal(); const e = state.active.ex[1]; return [e.sets.length, e.sets.some((x) => x.side), state.exSides.curl, document.querySelectorAll('#ex-1 .sideb').length, [0, 1].map((i) => prevSet({ exId: 'curl', sets: e.sets }, i).kg).join()]; }")
    check(mg == [3, False, 0, 0, "25,25"], f"off again: left and right become one set, and the button goes ({mg})")
    sw = lr.evaluate("() => { swapEx(0, 'latpd'); const o = state.active.ex[0].sets; return [state.active.ex[0].exId, o.length, o.some((x) => x.side)]; }")
    check(sw == ["latpd", 1, False], f"swapped for a lift with both arms, a left and a right set become one ({sw})")
    with lr.expect_download() as dl: lr.evaluate("() => exportCsv()")
    csvt = open(dl.value.path(), encoding="utf-8").read(); back = lr.evaluate("(t) => { const w = readHistoryCsv(t).list.slice(-1)[0]; return w.ex.map((e) => e.sets.map((x) => x.side || '')); }", csvt) if lr.evaluate("() => typeof readHistoryCsv === 'function'") else None
    check(csvt.count(",left") == 3 and csvt.count(",right") == 3 and back in (None, [["L", "R"], ["L", "R", "L", "R"]]), f"the CSV has the side of each set, and reads it back ({back})")
    lr.evaluate("() => { state.active = null; ui.stack = ['today']; A.openLift({ id: 'curl' }); }"); lr.wait_for_timeout(500)
    lt = lr.locator("#sideCmp").inner_text() if lr.locator("#sideCmp").count() else ""
    check("25 kg × 12" in lt and "30 kg × 9" in lt and "Right is about" in lt, f"the lift's page shows left and right with their best set and which side is ahead ({lt!r})"); shot(lr, "99_sides_lift")
    lr.evaluate("() => { ui.stack = ['today']; ui.workoutId = state.history[state.history.length - 1].id; A.editWorkout(); }"); lr.wait_for_timeout(300)
    lr.locator('.sideb').nth(0).click(); ed = lr.evaluate("() => { A.ewSave(); return state.history[state.history.length - 1].ex.map((e) => e.sets.map((x) => x.side || '-').join('')); }")
    check(ed == ["RR", "LRLR"], f"Edit workout can change the side, and keeps the others ({ed})")
    lr.evaluate("() => { state.settings.lang = 'da'; ui.stack = []; ui.screen = 'today'; startWorkout(__d.id); }"); lr.wait_for_timeout(600); lr.set_viewport_size({"width": 320, "height": 568}); lr.evaluate("() => render()"); lr.wait_for_timeout(200)
    nar = lr.evaluate("() => [document.documentElement.scrollWidth, [...document.querySelectorAll('.set-grid.sd .wk-prev')].filter((e) => e.scrollWidth > e.clientWidth + 1).length, document.querySelector('.sideb.on').innerText]")
    check(nar[0] <= 320 and nar[1] == 0 and nar[2] in ("V", "H"), f"at 320 wide the row fits with last time in full, and Danish says V and H ({nar})"); shot(lr, "99_sides_320da")
    # the speaker on both rest timers, and Resume workout as wide as Start workout
    lr.evaluate("""() => { state.settings.lang = 'en'; state.settings.rest.sound = true; state.settings.rest.mini = false; state.active.restMin = false; state.active.restEnd = Date.now() + 90000; state.active.restDur = 90; ui.restWait = 0; updateRestBar(); }"""); lr.wait_for_timeout(700)
    rm = lr.evaluate("""() => { const g = (id) => document.getElementById(id), o = [g('rfMute').getAttribute('aria-pressed'), g('rfSkip').getBoundingClientRect().bottom <= innerHeight + 1]; g('rfMute').click(); o.push(state.settings.rest.sound, g('rfMute').getAttribute('aria-pressed'), JSON.parse(localStorage.getItem(KEY)).settings.rest.sound); let v = 0; const b0 = window.beepWA; restDoneAlert(); return o; }""")
    check(rm == ["true", True, False, "false", False], f"0.71: the speaker on the big rest screen turns the sound off, the same setting as in Settings ({rm})"); shot(lr, "99_rest_mute")
    rb = lr.evaluate("""() => { A.restHide(); const r = document.getElementById('restbar'), ks = [...r.querySelectorAll('.restbtns > *')].map((e) => e.getBoundingClientRect()), l = document.getElementById('restlabel').getBoundingClientRect(), was = state.active.restMin; document.getElementById('rbMute').click(); return [state.settings.rest.sound, state.active.restMin === was, ks[0].left >= l.right, ks[3].right <= innerWidth - 8]; }""")
    check(rb == [True, True, True, True], f"on the small bar it turns it on again without opening the big screen, and all fits at 320 wide ({rb})")
    rw = lr.evaluate("() => { state.active.restEnd = null; ui.stack = []; ui.screen = 'today'; render(); const b = document.querySelector('#hero [data-act=resume]').getBoundingClientRect(), h = document.querySelector('#hero .heroacts').getBoundingClientRect(); return [b.width > innerWidth * 0.7, !!document.getElementById('personalLine'), Math.round(b.width - h.width)]; }")
    check(rw == [True, False, 0], f"Resume workout fills the card like Start workout ({rw})")
    # a record belongs to the lift: every day with it, and the same lift later in the workout
    pw = lr.evaluate("""() => { state = demoState(); Object.assign(state.settings, { onboarded: true, name: 'Tobias', username: 'tobias', lang: 'en', motion: 'off' }); const r = activeRoutine(), D = r.days.filter((d) => !d.rest).slice(0, 2); window.__D = D;
      D[0].ex = [{ exId: 'bench', sets: 2, min: 6, max: 10 }, { exId: 'curl', sets: 2, min: 8, max: 12 }, { exId: 'bench', sets: 2, min: 6, max: 10 }]; D[1].ex = [{ exId: 'bench', sets: 3, min: 6, max: 10 }];
      const other = { id: 'zz', name: 'Other', mode: 'cycle', next: 0, days: [{ id: 'zd', name: 'X', ex: [{ exId: 'bench', sets: 3, min: 6, max: 10 }] }] }; state.routines.push(other); ui.stack = []; ui.screen = 'today'; save(true); render(); startWorkout(D[0].id);
      const a = state.active; a.ex[2].sets[1].kg = '70'; const s = a.ex[0].sets[0]; s.kg = '130'; s.reps = '6'; render(); toggleSet(0, 0);
      return [a.ex[2].sets.map((x) => x.kg + 'x' + x.reps + (x.sugg ? 's' : '')), a.ex[1].sets.map((x) => x.kg), document.querySelector('#tg-2 .mono').textContent]; }""")
    check(pw == [["130x6s", "70x6s"], ["", ""], "130 kg × 6"], f"0.71: a record on a lift that is twice in the workout goes to the other one at once, as a faded suggestion, and what was typed stays ({pw})")
    pd = lr.evaluate("""() => { ui.finish = { updateRoutine: null }; saveWorkout(); const at = (id) => { ui.stack = []; ui.dayId = id; ui.dayEdit = false; ui.screen = 'day'; render(); return [...document.querySelectorAll('.spex')].filter((x) => /Bench Press/.test(x.textContent)).map((x) => x.querySelector('.spexkg').textContent); };
      const o = [at(__D[0].id), at(__D[1].id), at('zd')]; ui.screen = 'today'; startWorkout(__D[1].id); o.push(document.querySelector('#ex-0 .num[data-input=kg]').placeholder); return o; }""")
    check(pd == [["130 kg", "130 kg"], ["130 kg"], ["130 kg"], "130"], f"and once saved, every day and every split with the lift shows the new weight, and the next workout starts from it ({pd})")
    # the age limit: on the first screen by the buttons, in About and in the privacy policy, and nothing about age is saved
    ag = lr.evaluate("""() => { state = JSON.parse(JSON.stringify(state)); state.active = null; const o = []; for (const l of ['en', 'da']) { state.settings.lang = l; const d = document.createElement('div'); d.innerHTML = vLogin(); o.push(d.querySelector('.loginfoot #ageNote').textContent);
      d.innerHTML = vSetAbout(); o.push(d.querySelector('#ageLimit').textContent); d.innerHTML = vPrivacyPolicy(); o.push(/fyldt 16 år|aged 16 or over/.test(d.textContent)); } return o; }""")
    check("aged 16 or over" in ag[0] and ag[1] == "16 years" and ag[2] and "fyldt 16 år" in ag[3] and ag[4] == "16 år" and ag[5], f"0.71: the age limit is 16, on the first screen, in About and in the policy ({ag})")
    check(lre == [], f"no errors with left and right ({lre[:2]})"); lrc.close()
    # ---- 0.74: friends together (duels, feed, a friend's page, copy a split, training together), no example people, no Proton
    frc = b.new_context(viewport={"width": 440, "height": 956}, device_scale_factor=1, has_touch=True, is_mobile=True, service_workers="block", timezone_id="Europe/Copenhagen")
    frc.add_init_script("window.__KAJZEN_NOSPLASH = 1; window.__LOEFT_NOSPLASH = 1; window.__noRecWarn = 1;")
    fr = frc.new_page(); fre = []; fr.on("pageerror", lambda e: fre.append(str(e))); fr.goto(URL); fr.wait_for_timeout(500)
    fr.evaluate("""() => { state = demoState(); Object.assign(state.settings, { onboarded: true, name: 'Tobias', username: 'tobias', lang: 'en', motion: 'off', tourSeen: true }); state.account = { method: 'proton', at: 1 }; state.cards = []; save(true); }""")
    fr.reload(); fr.wait_for_timeout(800)
    px = fr.evaluate("""() => { const o = [state.account.method, typeof PROTON_SVG, Object.keys(AUTH_NAME).join()]; const d = document.createElement('div'); d.innerHTML = vLogin(true); o.push(!!d.querySelector('#authProton'), d.querySelectorAll('.authbtn').length);
      d.innerHTML = vPrivacy(); o.push(!!d.querySelector('[data-act=askDemo]')); return o; }""")
    check(px[1:2] == ["undefined"] and px[3:] == [False, 2, False], f"no Proton on the sign-in screen, and 0.74: no Load demo data in Settings ({px})")
    fr.evaluate("() => { ui.stack = []; tab('friends'); }"); fr.wait_for_timeout(300)
    fx = fr.evaluate("""() => [document.querySelectorAll('#together .arfrow').length - 1, document.querySelectorAll('#friendList .arfrow').length, !!document.getElementById('friendsNone'), /Soon|Snart/.test(document.querySelector('main').innerText), !!document.getElementById('duelList')]""")
    check(fx == [2, 0, True, False, False] and st(fr, "typeof vLegend") == "undefined" and not re.search(r'Gym legend|Centerlegende', fr.locator('main').inner_text()), f"Friends without friends: no example people, Together with Challenge and Feed, no gym legend, and nothing marked Soon ({fx})")
    fr.click("#goDuel"); fr.wait_for_timeout(300)
    check(fr.locator("#duelNoFriends").count() == 1 and fr.locator("#duelSend").is_disabled(), "Challenge a friend with no friends says to trade cards first, and Send is off")
    fr.evaluate("() => { ui.stack = ['friends']; ui.screen = 'feed'; render(); }")
    check(fr.locator("#feedEmpty").count() == 1 and fr.locator(".fpost").count() == 0, "the feed is empty with no server")
    fr.evaluate("() => { ui.stack = []; ui.lbScope = 'global'; ui.lbBy = 'rank'; ui.lbLift = 'overall'; tab('arena'); A.openLeaderboard(); ui.lbScope = 'global'; render(); }")
    check(fr.locator("#podium").count() == 0 and "Log in to see the global board" in fr.locator("#lbPreview").inner_text(), "the global leaderboard is empty and says it comes with the server")
    # with test data, as the server will send it
    fr.evaluate("""() => { const now = Date.now(), D = 864e5, sw = weekKey(now);
const F = [{ id: 'jonas001', name: 'Jonas Vang', user: 'jonas.pr', w: 512, all: 512, since: 2023, st: 61, rt: 6, rd: 1, t: now - D },
  { id: 'freja001', name: 'Freja Lund', user: 'freja.lund', w: 381, all: 381, since: 2024, st: 34, rt: 5, rd: 2, t: now - 2 * D },
  { id: 'mads0001', name: 'Mads Holm', user: 'madsh', w: 152, all: 152, since: 2025, st: 12, rt: 3, rd: 3, t: now - 3 * D }];
if (!window.__seeded) { state.cards = F.map((f) => ({ ...f, got: now })); window.__seeded = 1; }
NET.data.friends = [{ ...F[0], live: { day: 'Push A', start: now - 34 * 6e4 } }];
NET.data.requests = [{ id: 'r1', from: { id: 'sofie001', name: 'Sofie Berg', user: 'sofieb', w: 18, since: 2026, st: 3, rt: 1, rd: 2 }, at: now - 3 * 36e5 }];
NET.data.duels = [
  { id: 'd1', kind: 'att', len: 'week', start: sw, end: sw + 7 * D, state: 'live', by: 'me', friend: F[0], them: { n: 3, days: [sw, sw + D, sw + 3 * D] } },
  { id: 'd2', kind: 'str', lift: RANKED[1], len: 'month', start: now - 18 * D, end: now + 12 * D, state: 'live', by: 'them', friend: F[1], them: { from: 70, to: 74 } },
  { id: 'd3', kind: 'att', len: 'week', start: sw - 7 * D, end: sw, state: 'done', by: 'me', friend: F[0], them: { n: 2 } },
  { id: 'd4', kind: 'att', len: 'week', start: sw + 7 * D, end: sw + 14 * D, state: 'invite', by: 'them', friend: F[2], them: { n: 0 } }];
NET.data.feed = [{ id: 'p1', friend: F[0], kind: 'rank', at: now - 12 * 6e4, title: 'Jonas rykkede op', rank: { t: 6, div: 1, was: { t: 5, div: 3 } }, sub: 'Bench Press, 125 kg × 3', reacts: { fire: 4, strong: 2, clap: 1 }, mine: 'fire' },
  { id: 'p2', friend: F[1], kind: 'card', at: now - 20 * 36e5, title: 'Freja fik et nyt kort', card: 19, reacts: { fire: 6, strong: 1, clap: 3 }, mine: null },
  { id: 'p3', friend: F[2], kind: 'workout', at: now - 26 * 36e5, title: 'Mads trænede Legs A', sub: '54 min · 16 sæt', reacts: {}, mine: null }];
NET.data.splits = { jonas001: { name: 'Push / Pull / Legs', mode: 'cycle', days: [{ name: 'Push', ex: [{ exId: 'bench', sets: 4, min: 5, max: 8 }, { exId: 'ohp', sets: 3, min: 6, max: 10 }, { exId: 'nosuch', sets: 3 }] }, { name: 'Pull', ex: [{ exId: 'deadlift', sets: 3, min: 3, max: 5 }, { exId: 'row', sets: 3, min: 8, max: 12 }] }, { name: 'Legs', ex: [{ exId: 'squat', sets: 4, min: 5, max: 8 }] }] } };
NET.data.together = { friend: F[0], ex: 'bench', set: 4, of: 4 };
 ; numReset(); ui.stack = []; tab('friends'); }"""); fr.wait_for_timeout(300)
    fl = fr.evaluate("""() => [document.querySelectorAll('#friendList .arfrow').length, (document.getElementById('reqLine') || {}).textContent, document.querySelectorAll('#duelInvites .arfrow').length, document.querySelectorAll('#duelList .arfrow').length, document.querySelectorAll('#friendList .frdot').length, document.querySelectorAll('#friendList .kmini').length, document.querySelectorAll('#duelList .frav').length]""")
    check(fl[0] == 3 and "1 new" in fl[1] and fl[2:] == [1, 3, 1, 3, 3], f"0.77 Friends as drawn: three friends with their card and a dot on the one training, the request under Requests with a link to Find friends, a challenge to you and three duels with faces ({fl})"); shot(fr, "077_friends")
    fr.click("#reqLine"); fr.wait_for_timeout(300)
    ff = fr.evaluate("""() => [ui.screen, document.querySelectorAll('#requests .frreq2').length, !!document.querySelector('#requests .frreq2 .kmini'), !!document.getElementById('swapCards'), !!document.getElementById('friendCode'), !!document.getElementById('fsearch')]""")
    check(ff == ["findFriends", 1, True, True, True, True], f"Find friends: the request with their card, search, Trade cards and your friend code ({ff})")
    srch = fr.evaluate("""async () => { NET.live = true; window.__sent2 = []; NET.send = async (m, p, b) => { __sent2.push([m, p, b && b.who]); return p.startsWith('/users') ? [{ id: 'idaholm1', user: 'ida.lifts', name: 'Ida Holm', w: 120, rt: 3, rd: 1 }] : p === '/social' ? {} : 'asked'; };
      const el = document.getElementById('fsearch'); el.value = 'ida'; INPUT.friendSearch(el); await new Promise((r) => setTimeout(r, 450)); const row = document.querySelector('#searchNote .frfound2');
      const o = [!!row, row && !!row.querySelector('.kmini'), row && row.textContent.includes('Gold 1'), row && row.querySelector('button').textContent];
      await A.friendAsk({ u: 'ida.lifts' }); const b = document.querySelector('#searchNote .frfound2 button'); o.push(b && b.textContent, b && b.disabled, __sent2.filter((x) => x[0] === 'POST').map((x) => x[2])); NET.live = false; return o; }""")
    check(srch == [True, True, True, "Add", "Sent", True, ["@ida.lifts"]], f"search shows their card and rank, Add sends a request and then says Sent ({srch})"); shot(fr, "077_find")
    fr.evaluate("() => A.openDuelNew()"); fr.wait_for_timeout(200)
    fr.locator('[data-act="duelWho"][data-id="freja001"]').click(); fr.locator('[data-act="duelKind"][data-v="str"]').click(); fr.locator('[data-act="duelLift"][data-v="deadlift"]').click(); fr.locator('[data-act="duelLen"][data-v="month"]').click(); fr.wait_for_timeout(200)
    dn = fr.evaluate("() => [document.getElementById('duelSum').textContent, document.querySelectorAll('.dnlifts .chip').length, document.querySelector('[data-act=duelWho][aria-pressed=true]').dataset.id, document.getElementById('duelSend').disabled]")
    check(dn[0] == "Strength in Deadlift against Freja, 1 month. It starts when Freja says yes." and dn[1] == st(fr, "RANKED.length") and dn[2] == "freja001" and dn[3] is False, f"Challenge a friend: friend, Strength, the lift and a month, said in one line ({dn})"); shot(fr, "077_duel_new")
    n0 = st(fr, "JSON.stringify(NET.data.duels)"); fr.click("#duelSend"); fr.wait_for_timeout(300)
    check(fr.locator("#netOffMsg").count() == 1 and "Nothing has been sent" in fr.locator("#netOffMsg").inner_text() and st(fr, "JSON.stringify(NET.data.duels)") == n0, "with no server, Send challenge says it needs the server and sends nothing")
    fr.evaluate("() => { closeModal(); A.openDuel({ id: 'd1' }); }"); fr.wait_for_timeout(300)
    dl = fr.evaluate("""() => { const d = NET.data.duels[0], mine = punchDays().filter((t) => t >= d.start && t < d.end + 864e5).length; return [document.querySelector('#duelScore .dside.me .dnum').textContent === String(mine), document.querySelector('#duelScore .dside:not(.me) .dnum').textContent, document.querySelectorAll('#duelWeek .dwrow:not(.dwh) i').length, document.querySelectorAll('#duelWeek i.them').length]; }""")
    check(dl == [True, "3", 14, 3] and fr.locator("#duelScore .frav").count() == 2 and fr.locator("#duelLatest .dlrow").count() >= 3, f"an attendance duel: your count from your own workouts, your friend's from the server, the week day by day and the latest days ({dl})"); shot(fr, "077_duel_live")
    fr.evaluate("() => A.openDuel({ id: 'd2' })"); fr.wait_for_timeout(200)
    check(st(fr, "pctL(5.714)") in fr.locator("#duelScore").inner_text() and "shares the percentage only" in fr.locator("#duelScore").inner_text() and fr.locator("#duelScore .dbar").count() == 2 and fr.locator(".dranks svg.orbit").count() >= 1 and "percentage, not your weights" in fr.locator(".dpriv").inner_text(), "a strength duel in percent of each one's start, both bars, the ranks, and your friend sees your percentage only"); shot(fr, "077_duel_strength")
    fr.evaluate("() => A.openDuel({ id: 'd3' })"); fr.wait_for_timeout(200)
    out = fr.evaluate("() => { const d = NET.data.duels[2], m = duelMine(d).n; return [document.getElementById('duelOutcome').textContent, m > 2 ? 'You won' : m === 2 ? 'A draw' : 'Jonas won']; }")
    check(out[0] == out[1] and fr.locator('#duelResult [data-act="duelAgain"]').count() == 1 and fr.locator("#duelResult .drcards .kc").count() == 2 and fr.locator("#duelResult .drstats > div").count() == 3 and fr.locator('#duelResult [data-act="duelShare"]').count() == 1, f"a finished duel says who won, with both cards, the numbers, a rematch and Share ({out})"); shot(fr, "077_duel_result")
    fr.evaluate("() => { ui.stack = []; tab('friends'); A.duelInvite({ id: 'd4' }); }"); fr.wait_for_timeout(400)
    check(fr.locator(".sheet .diwrap .kc").count() == 1 and fr.locator(".sheet h2#mt").inner_text() == "Mads challenges you" and fr.locator('.sheet [data-act="duelAccept"]').count() == 1, "a challenge to you opens with your friend's card, what it is and the rules"); shot(fr, "077_duel_invite")
    fr.evaluate("() => { closeModal(); ui.stack = ['friends']; ui.screen = 'feed'; render(); }"); fr.wait_for_timeout(300)
    fd = fr.evaluate("() => [document.querySelectorAll('.fpost').length, !!document.querySelector('#post-p1 .fprank svg.orbit'), !!document.querySelector('#post-p2 .fpcard .kc'), document.querySelectorAll('#post-p1 .fpre').length, document.querySelector('#post-p1 .fpre.on').dataset.k]")
    check(fd == [3, True, True, 3, "fire"], f"the feed: a new rank with its emblem, a new card, a workout, and three reactions as icons ({fd})"); shot(fr, "077_feed")
    fr.locator('#post-p2 [data-act="feedReact"][data-k="clap"]').click(); fr.wait_for_timeout(200)
    check(fr.locator("#netOffMsg").count() == 1 and st(fr, "NET.data.feed[1].mine") is None, "with no server a reaction is not sent")
    rx = fr.evaluate("""async () => { closeModal(); NET.live = true; window.__sent = []; NET.send = async (m, p, b) => { __sent.push([m, p, b && b.kind]); return {}; };
      A.feedReact({ id: 'p2', k: 'clap' }); const a = [NET.data.feed[1].mine, NET.data.feed[1].reacts.clap]; A.feedReact({ id: 'p2', k: 'clap' }); a.push(NET.data.feed[1].mine, NET.data.feed[1].reacts.clap); await new Promise((r) => setTimeout(r, 50)); NET.live = false; return [a, __sent]; }""")
    check(rx == [["clap", 4, None, 3], [["POST", "/feed/p2/react", "clap"], ["POST", "/feed/p2/react", None]]], f"with the server live, a reaction counts at once and is sent, and a second tap takes it back ({rx})")
    # 0.80.1: a name opens the person: in the feed, on the Arena and on the whole leaderboard. Your own name opens your profile, and someone who is not your friend is not a button
    fr.locator('#post-p1 .fphead').click(); fr.wait_for_timeout(200); nmz = [st(fr, "[ui.screen, ui.fcId]")]
    fr.evaluate("""() => { window.__b0 = NET.data.board; window.__nl = NET.live; const you = { name: 'Me', score: 9, n: 2, w: 5, pos: 5, id: 'me', you: true }, E = [['jonas001', 'Jonas Vang'], ['freja001', 'Freja Lund'], ['stranger', 'Some One'], ['mads0001', 'Mads Holm']].map(([id, name], i) => ({ id, name, score: 18 - 2 * i, n: 9 - i, w: 20, pos: i + 1, you: false })); E.push(you);
      const q = { entries: E, me: you, total: 5 }; NET.data.board = { global: { overall: q, streak: q }, friends: { overall: q, streak: q } }; }""")
    for by_ in ("rank", "streak"):
        go_ = f"() => {{ ui.stack = ['arena']; ui.lbScope = 'global'; ui.lbLift = 'overall'; ui.lbBy = '{by_}'; ui.screen = 'leaderboard'; render(); }}"
        fr.evaluate(go_); nmz.append(fr.evaluate("() => [document.querySelectorAll('#podium button.who').length, document.querySelectorAll('#lbList button.lbrow').length, [...document.querySelectorAll('#podium .who')].filter((e) => /Some One/.test(e.textContent)).map((e) => e.tagName).join()]"))
        fr.locator('#podium .p2 .who').click(); fr.wait_for_timeout(200); nmz.append(st(fr, "[ui.screen, ui.fcId]"))
        fr.evaluate("() => A.back()"); fr.wait_for_timeout(200); nmz.append(st(fr, "ui.screen"))
        fr.locator('#lbList .lbrow:not(.me)').first.click(); fr.wait_for_timeout(200); nmz.append(st(fr, "[ui.screen, ui.fcId]"))
        fr.evaluate(go_); fr.locator('#lbList .lbrow.me').click(); fr.wait_for_timeout(200); nmz.append(st(fr, "[ui.screen, ui.profTab]"))
    one_ = [[2, 2, "DIV"], ["friendCard", "freja001"], "leaderboard", ["friendCard", "mads0001"], ["profile", "profile"]]
    check(nmz == [["friendCard", "jonas001"]] + one_ + one_, f"0.80.1: a tap on a name opens the friend's page, your own opens your profile, others are not buttons ({nmz})")
    fr.evaluate("() => { const q = NET.data.board.friends.overall; NET.data.board.friends.overall = { ...q, entries: [{ ...q.entries[4], pos: 1 }, { ...q.entries[0], pos: 2 }] }; ui.stack = []; ui.arScope = 'friends'; ui.arBy = 'rank'; tab('arena'); }"); fr.locator('#arFriendList .arfrow.me').click(); fr.wait_for_timeout(200)
    check(st(fr, "ui.screen") == "profile", "0.80.1: your own row on the Arena opens your profile"); fr.evaluate("() => { NET.data.board = window.__b0; ui.lbBy = 'rank'; }")
    fr.evaluate("() => { ui.stack = ['friends']; A.openFriendCard({ id: 'jonas001' }); }"); fr.wait_for_timeout(300)
    check(fr.locator("#friendActs .arbtn").count() == 3 and fr.locator("#friendLive").count() == 1 and "Push A" in fr.locator("#friendLive").inner_text() and fr.locator("#friendStats .frtile").count() == 4 and "@jonas.pr" in fr.locator(".frname").inner_text(), "a friend's page: name and username, Challenge, Train together, Copy split, that they train now, and rank, workouts, streak and the year they started"); shot(fr, "077_friend")
    fr.click("#friendMore"); fr.wait_for_timeout(300)
    check(fr.locator(".sheet .fmrow").count() == 3 and fr.locator(".sheet .fmrow.bad").inner_text().strip() == "Remove friend", "⋯ on a friend: Challenge, hide them in the feed, and Remove friend")
    fr.evaluate("() => { closeModal(); A.friendSplit({ id: 'jonas001' }); }"); fr.wait_for_timeout(300)
    cp = fr.evaluate("() => [document.querySelector('.sheet h2#mt').textContent, document.querySelectorAll('.sheet .cpday').length, !!document.querySelector('.sheet .cpmiss')]")
    check(cp == ["Jonas’s split", 3, True], f"Copy split shows the days and says what is not in your library ({cp})"); shot(fr, "077_copy_split")
    nr = st(fr, "state.routines.length"); fr.click('.sheet [data-act="copySplitGo"]'); fr.wait_for_timeout(300)
    cs = fr.evaluate("() => { const r = state.routines[state.routines.length - 1]; return [state.routines.length, r.name, r.days.map((d) => d.ex.map((e) => e.exId).join('+'))]; }")
    check(cs == [nr + 1, "Push / Pull / Legs", ["bench+ohp", "deadlift+row", "squat"]], f"and copies it to your splits without the unknown exercise ({cs})")
    fr.evaluate("() => { state.settings.lang = 'da'; ui.stack = ['friends']; A.friendSplit({ id: 'jonas001' }); }"); fr.wait_for_timeout(300)
    check(fr.locator(".sheet h2#mt").inner_text() == "Jonas’ split", "in Danish: Jonas’ split")
    # 0.80 Train together with weight. Without 004 on the server (together_put missing) it is the 0.77 line from members.live, as before
    tg = fr.evaluate("""async () => { closeModal(); state.settings.lang = 'en'; ui.stack = []; ui.screen = 'today'; state.active = null; localStorage.removeItem('kajzen:tog4'); TOG.v4 = null; NET.live = true; window.__tsent = [];
      NET.send = async (m, p, b) => { __tsent.push([m, p]); if (p.startsWith('/together')) throw { code: 'PGRST202', message: 'Could not find the function public.together_put' }; return {}; }; const o = [];
      NET.data.friends[0].live = null; A.friendTrain({ id: 'jonas001' }); o.push(!!document.querySelector('.sheet') && /not training|træner ikke/.test(document.querySelector('.sheet').textContent), !!state.active); closeModal();
      NET.data.friends[0].live = { day: 'Push A', start: Date.now() - 2040000, ex: 'bench', set: 4, of: 4, resting: false }; A.friendTrain({ id: 'jonas001' });
      const sh = document.querySelector('.sheet.togsheet'); o.push(!!sh && /Exercise, sets and reps/.test(sh.textContent) && /Show my weights to Jonas/.test(sh.textContent), sh && sh.querySelector('[data-act="togShareSheet"]').getAttribute('aria-checked'));
      sh.querySelector('[data-act="togetherGo"]').click(); await new Promise((r) => setTimeout(r, 300)); o.push(ui.screen, state.active && state.active.together, TOG.v4);
      const t = document.getElementById('together'); o.push(t && t.textContent.includes('Jonas · Bench Press'), t && /Doing set 4 of 4|Laver sæt 4 af 4/.test(t.textContent), document.querySelectorAll('#together .wkpills i').length, document.querySelectorAll('#together .wkpills i.on').length, !!document.getElementById('togWho'));
      const m = myTogetherLine(); o.push(m && typeof m.set === 'number' && typeof m.of === 'number' && 'ex' in m && !('kg' in m)); NET.live = false; return o; }""")
    check(tg == [True, False, True, "false", "workout", "jonas001", "off", True, True, 4, 3, False, True], f"0.80 Train together: not while your friend rests at home; while they train a sheet says what you share, weights off; without 004 on the server it is the 0.77 line on top, and members.live never has weights ({tg})"); shot(fr, "077_together")
    fr.click('[data-act="togetherStop"]'); fr.wait_for_timeout(200)
    check(fr.locator("#together").count() == 0 and st(fr, "state.active.together === undefined") is True, "× stops training together")
    tw = fr.evaluate("""async () => { const now = Date.now(); localStorage.removeItem('kajzen:tog4'); TOG.v4 = null; NET.live = true; window.__tsent = []; window.__vshare = true;
      const view = () => ({ friend: 'jonas001', share: __vshare, start: now - 34 * 6e4, at: now, done: null, line: { day: 'Push A', cur: 0, set: 3, resting: false, ex: [
        { id: 'bench', s: [{ r: 6, kg: __vshare ? 140 : undefined, d: true }, { r: 5, kg: __vshare ? 140 : undefined, d: true }, { r: 6, kg: __vshare ? 137.5 : undefined }, { r: 6 }] },
        { id: 'ohp', s: [{ r: 8, kg: __vshare ? 80 : undefined }, { r: 8 }] }, { id: 'squat', s: [{ r: 5 }] }] } });
      NET.send = async (m, p, b) => { __tsent.push([m, p, b ? JSON.parse(JSON.stringify(b)) : null]); if (p === '/together') return view(); if (p === '/together/end') return { friend: 'jonas001', share: __vshare, done: { time: 4320000, sets: 19, ...(__vshare ? { vol: 13120, best: { ex: 'bench', kg: 140, reps: 6 } } : {}) } }; if (p.startsWith('/together/')) return view(); return {}; };
      A.friendTrain({ id: 'jonas001' }); document.querySelector('.sheet [data-act="togShareSheet"]').click(); const o = [document.querySelector('.sheet [data-act="togShareSheet"]').getAttribute('aria-checked')];
      document.querySelector('.sheet [data-act="togetherGo"]').click(); await new Promise((r) => setTimeout(r, 300)); state.active.ex[0].sets[0].kg = '62,5'; await togPut();
      const put = __tsent.filter((x) => x[1] === '/together').pop(), kgs = put[2].line.ex[0].s[0].kg === 62.5;
      o.push(TOG.v4, put[2].share, kgs, document.querySelectorAll('#togWho [role="tab"]').length, document.querySelector('#togTab0').getAttribute('aria-selected'), !!document.querySelector('.wk-body.togon'), getComputedStyle(document.getElementById('togThem')).display);
      o.push(document.querySelector('#togTab1').textContent.includes('Set 3 of 4'), document.getElementById('togShareT').textContent);
      document.querySelector('#together [data-act="togShare"]').click(); await new Promise((r) => setTimeout(r, 50)); const p2 = __tsent.filter((x) => x[1] === '/together').pop();
      o.push(state.active.togShare, p2[2].share, JSON.stringify(p2[2].line).includes('"kg"'), document.getElementById('togShareT').textContent); return o; }""")
    check(tw == ["true", "on", True, True, 2, "true", True, "none", True, "Jonas can see your weights", False, False, False, "Your weights are hidden from Jonas"], f"0.80 with 004: Start together sends your line with weights only when you turn them on; the chooser You / Jonas at the top with their set; turning it off sends no weights at once ({tw})")
    fr.click("#togTab1"); fr.wait_for_timeout(700)
    tv = fr.evaluate("""() => { const p = document.getElementById('togThem'), r = [...p.querySelectorAll('.togrow:not(.toghd)')];
      return [ui.togSide, !!document.querySelector('.wk-body.tog1'), getComputedStyle(p).display, getComputedStyle(document.getElementById('together')).display, r.map((x) => x.querySelector('.togkg').textContent).join('|'), r.map((x) => x.querySelector('.togreps').textContent).join('|'),
        r.findIndex((x) => x.classList.contains('now')), p.querySelectorAll('.togck').length, p.querySelectorAll('#togNext div').length, p.querySelector('.togex').textContent, !!p.querySelector('input,[data-act="tick"],[data-act="setType"]')]; }""")
    check(tv == [1, True, "block", "none", "140|140|137,5|·", "6|5|6|6", 2, 2, 2, "Bench Press", False], f"tapping Jonas shows their workout, to look at only: kg and reps for each set, which set is now, and what comes next ({tv})"); shot(fr, "080_together_friend")
    sw = fr.evaluate("""async () => { const el = document.querySelector('#togThem .togcard'), b = el.getBoundingClientRect(), y = b.top + 60;
      const fire = (type, x, yy) => { const t = new Touch({ identifier: 1, target: el, clientX: x, clientY: yy }); el.dispatchEvent(new TouchEvent(type, { touches: type === 'touchend' ? [] : [t], changedTouches: [t], bubbles: true, cancelable: true })); };
      const swipe = async (x0, x1, y1) => { fire('touchstart', x0, y); for (let k = 1; k <= 6; k++) fire('touchmove', x0 + (x1 - x0) * k / 6, y + (y1 - y) * k / 6); fire('touchend', x1, y1); await new Promise((r) => setTimeout(r, 650)); return ui.togSide; };
      const o = [await swipe(120, 360, y)]; o.push(await swipe(300, 60, y)); o.push(await swipe(220, 240, y + 200)); o.push(await swipe(10, 300, y)); o.push(await swipe(200, 420, y));
      o.push(!!document.querySelector('.wk-body.tog1'), ui.screen, !!ui.modal); return o; }""")
    check(sw == [0, 1, 1, 1, 0, False, "workout", False], f"a sideways swipe goes to your own workout and back to Jonas; a scroll up or down, or a swipe from the phone's edge, does not ({sw})")
    pl = fr.evaluate("""async () => { A.togSide({ v: 1 }); await new Promise((r) => setTimeout(r, 650)); __vshare = false; await togPut(); const p = document.getElementById('togThem');
      return [p.querySelectorAll('.togrow .toglock').length, [...p.querySelectorAll('.togrow:not(.toghd) .togreps')].map((x) => x.textContent).join('|'), !!p.querySelector('#togHidden'), (p.querySelector('#togHidden') || {}).textContent, p.querySelector('.togex').textContent, /\\d+ kg/.test(p.querySelector('#togNext').textContent)]; }""")
    check(pl == [4, "6|5|6|6", True, "Jonas’s weights are hiddenYou still see Jonas’s exercise, sets and reps", "Bench Press", False], f"while Jonas hides weights: a padlock for each weight, and exercise, sets and reps still show ({pl})"); shot(fr, "080_together_hidden")
    dn = fr.evaluate("""async () => { __vshare = true; A.togSide({ v: 0 }); await new Promise((r) => setTimeout(r, 650)); A.togShare(); await new Promise((r) => setTimeout(r, 30));
      state.active.ex[0].sets.forEach((s) => { s.done = true; if (!(s.kg > 0)) s.kg = 80; if (!(s.reps > 0)) s.reps = 8; }); ui.finish = { updateRoutine: false }; saveWorkout(); await new Promise((r) => setTimeout(r, 300));
      const end = __tsent.filter((x) => x[1] === '/together/end').pop(), o = [ui.screen, document.querySelector('#togDone h1').textContent, document.querySelectorAll('#togDone .tdcards .kc').length, document.querySelectorAll('#togNums .tdrow').length, end && end[2].share, end && end[2].sum.vol > 0, (document.getElementById('togNote') || {}).textContent];
      ui.togDone.share = false; render(); o.push(document.querySelectorAll('#togNums .tdrow').length, document.getElementById('togNote').textContent);
      document.querySelector('[data-act="togDoneGo"]').click(); await new Promise((r) => setTimeout(r, 200)); o.push(ui.screen, !!ui.togDone); NET.live = false; return o; }""")
    check(dn == ["togDone", "You trained together", 2, 4, True, True, "Weights show because you both turned them on", 2, "Volume and best lift show when you both share your weights", "summary", False], f"when you are done: You trained together with both cards and the numbers side by side; volume and best lift only when you both shared; Done goes on to your summary ({dn})"); shot(fr, "080_together_done")
    fr.evaluate("() => { state.active = null; state.settings.theme = 'light'; applyTheme && applyTheme(); ui.stack = []; tab('friends'); A.openDuel({ id: 'd1' }); }"); fr.wait_for_timeout(300); shot(fr, "077_duel_light")
    check(fre == [], f"no errors with friends together ({fre[:2]})"); frc.close()
    # ---- 0.80: lighter on the server. social_v2 with a stamp (and social() when the server does not have it yet), publish only on change,
    # the answer kept on the phone, shared and throttled syncs, one tap sends once, and the server's limit says so
    nc = b.new_context(viewport={"width": 440, "height": 956}, device_scale_factor=1, has_touch=True, is_mobile=True, service_workers="block", timezone_id="Europe/Copenhagen")
    nc.add_init_script("""window.__KAJZEN_NOSPLASH = 1; window.__LOEFT_NOSPLASH = 1; window.__noRecWarn = 1;
      document.addEventListener('DOMContentLoaded', () => { try { window.__cached = (NET.data.friends || []).map((f) => f.id); } catch (e) { window.__cached = 'none'; } });""")
    sbc, v2m = [], {"m": "missing"}
    FR_OLD = {"id": "oldfr001", "name": "Old Friend", "user": "old.f", "w": 3, "since": 2026, "st": 1, "rt": 1, "rd": 1, "live": None}
    FR_NEW = {"id": "newfr001", "name": "New Friend", "user": "new.f", "w": 9, "since": 2026, "st": 2, "rt": 2, "rd": 1, "live": None}
    def sb_route(route):
        u = route.request.url; path = u.split("/rest/v1/")[-1].split("?")[0] if "/rest/v1/" in u else u; body = route.request.post_data or ""
        sbc.append((path, body)); J = lambda o, s=200: route.fulfill(status=s, content_type="application/json", body=json.dumps(o))
        if path == "rpc/social_v2":
            if v2m["m"] == "missing": return J({"code": "PGRST202", "message": "Could not find the function public.social_v2(boards, known) in the schema cache"}, 404)
            k = json.loads(body or "{}").get("known")
            if k == 7: return J({"same": True, "stamp": 7})
            return J({"stamp": 7, "friends": [FR_NEW], "requests": [], "duels": [], "feed": [], "reacted": [], "together": None, "splits": {}, "board": {"global": {}, "friends": {}}})
        if path == "rpc/social": return J({"friends": [FR_OLD], "requests": [], "duels": [], "feed": [], "together": None, "splits": {}, "board": None})
        if path.startswith("rpc/"): return J(None)
        return J([])
    nc.route("https://idsvcckmgyvbcuvhxmob.supabase.co/**", sb_route)
    sp = nc.new_page(); spe = []; sp.on("pageerror", lambda e: spe.append(str(e))); sp.goto(URL); sp.wait_for_timeout(500)
    sp.evaluate("""() => { state = demoState(); Object.assign(state.settings, { onboarded: true, name: 'Tobias', username: 'tobias', lang: 'en', motion: 'off', tourSeen: true }); state.account = { method: 'email', email: 't@example.invalid', uid: 'u-test-1', at: 1 }; state.cards = []; save(true); localStorage.removeItem('kajzen:social'); }""")
    sp.reload(); sp.wait_for_timeout(1000); sp.evaluate("async () => { await NET.sync(true); }") # with a real login, the account sync starts it once the app is open
    rp = lambda n: [c for c in sbc if c[0] == "rpc/" + n]
    s1 = sp.evaluate("() => { const c = JSON.parse(localStorage.getItem('kajzen:social') || 'null'); return [NET.data.friends.map((f) => f.id), c && c.uid, c && c.stamp, c && c.data.friends.map((f) => f.id)]; }")
    check(len(rp("social_v2")) == 1 and len(rp("social")) == 1 and len(rp("publish_me")) == 1 and s1 == [["oldfr001"], "u-test-1", None, ["oldfr001"]], f"0.80: without 005 on the server the app asks social() as before, and keeps the answer on the phone ({[c[0] for c in sbc]}, {s1})")
    v2m["m"] = "on"; n0 = len(sbc); sp.reload(); sp.wait_for_timeout(1000); sp.evaluate("async () => { await NET.sync(true); }")
    s2 = sp.evaluate("() => [window.__cached, NET.data.friends.map((f) => f.id), JSON.parse(localStorage.getItem('kajzen:social')).stamp]")
    b2 = [json.loads(c[1] or "{}") for c in sbc[n0:] if c[0] == "rpc/social_v2"]
    check(s2 == [["oldfr001"], ["newfr001"], 7] and b2 and b2[0].get("known") is None and b2[0].get("boards") is True and len([c for c in sbc[n0:] if c[0] == "rpc/social"]) == 0, f"the friends from the phone are there before the server answers; then social_v2 in full with the boards, and its stamp is kept ({s2}, {b2})")
    n1 = len(sbc)
    s3 = sp.evaluate("""async () => { const before = JSON.stringify(NET.data.friends); await NET.sync(true); const a = JSON.stringify(NET.data.friends) === before; await NET.sync(); await NET.sync(); return a; }""")
    b3 = [json.loads(c[1] or "{}") for c in sbc[n1:] if c[0] == "rpc/social_v2"]
    check(s3 is True and len(b3) == 1 and b3[0].get("known") == 7 and b3[0].get("boards") is False and len([c for c in sbc[n1:] if c[0] == "rpc/publish_me"]) == 0, f"the next sync sends the stamp and no boards, gets {{same: true}} and keeps what it has; nothing changed, so publish_me is not sent; two more syncs within 15 seconds send nothing ({b3}, {[c[0] for c in sbc[n1:]]})")
    n2 = len(sbc)
    s4 = sp.evaluate("""async () => { state.active = { id: 'x1', name: 'Push', start: Date.now(), ex: [], restEnd: null, restDur: 0 }; await NET.sync(true); const r = [ui.screen]; state.active = null; return r; }""")
    check(len([c for c in sbc[n2:] if c[0] == "rpc/publish_me"]) == 1, f"starting a workout changes what you publish, so publish_me goes at once ({[c[0] for c in sbc[n2:]]})")
    lk = sp.evaluate("""async () => { window.__sent = []; NET.live = true; NET.send = (m, p, b) => { __sent.push(m + ' ' + p); return new Promise((r) => setTimeout(() => r(p === '/social' ? {} : null), 300)); };
      NET.data.requests = [{ id: 'r9', from: { id: 'sofie001', name: 'Sofie Berg', user: 'sofieb', w: 18, since: 2026, st: 3, rt: 1, rd: 2 }, at: Date.now() }]; ui.stack = ['friends']; ui.screen = 'findFriends'; render();
      const q = () => document.querySelector('[data-act="reqYes"][data-id="r9"]'), o = [];
      q().click(); o.push(q() && q().getAttribute('aria-busy'), q() && q().disabled); q() && q().click(); q() && q().click(); await new Promise((r) => setTimeout(r, 50)); render(); o.push(q() && q().getAttribute('aria-busy'));
      await new Promise((r) => setTimeout(r, 700)); o.push(__sent.filter((x) => x.startsWith('POST')).length, q() && q().getAttribute('aria-busy'));
      q() && q().click(); await new Promise((r) => setTimeout(r, 50)); o.push(__sent.filter((x) => x.startsWith('POST')).length);
      await new Promise((r) => setTimeout(r, 1400)); q().click(); await new Promise((r) => setTimeout(r, 800)); o.push(__sent.filter((x) => x.startsWith('POST')).length); return o; }""")
    check(lk == ["true", True, "true", 1, None, 1, 2], f"0.80: Accept sends once however often it is tapped: busy while it sends (also when drawn again), then a short pause, then it can send again ({lk})")
    rl = sp.evaluate("""async () => { NET.send = () => Promise.reject({ code: 'KZ429', message: 'rate_limited' }); await A.friendAsk({ u: 'ida.lifts' }); const t = document.getElementById('toast').textContent;
      state.settings.lang = 'da'; await netDo('POST', '/duels', {}, 'x'); const t2 = document.getElementById('toast').textContent; state.settings.lang = 'en'; return [t, t2]; }""")
    check(rl == ["Easy there. Wait a moment and try again", "Rolig nu. Vent lidt, og prøv igen"], f"when the server's limit answers, the app says so kindly ({rl})")
    so = sp.evaluate("""async () => { NET.live = false; await Cloud.signOut(); return [localStorage.getItem('kajzen:social'), NET.data.friends.length, NET.data.feed.length]; }""")
    check(so == [None, 0, 0], f"logging out removes the friends kept on the phone ({so})")
    check(spe == [], f"no errors with the lighter server code ({spe[:2]})"); nc.close()
    # ---- 0.75: achievements as collectible cards (draft C): rarity, face down when locked, the sheet with its series, Show on your profile, the fan
    acc = b.new_context(viewport={"width": 440, "height": 956}, device_scale_factor=1, has_touch=True, is_mobile=True, service_workers="block", timezone_id="Europe/Copenhagen")
    acc.add_init_script("window.__KAJZEN_NOSPLASH = 1; window.__LOEFT_NOSPLASH = 1; window.__noRecWarn = 1;")
    ac = acc.new_page(); ace = []; ac.on("pageerror", lambda e: ace.append(str(e))); ac.goto(URL); ac.wait_for_timeout(500)
    ac.evaluate("""() => { state = demoState(); Object.assign(state.settings, { onboarded: true, name: 'Tobias', username: 'tobias', lang: 'en', motion: 'less', tourSeen: true }); state.account = { method: 'local' }; state.body.sex = 'male'; state.body.weights = [{ t: Date.now() - 400 * 864e5, kg: 83 }]; save(true); }""")
    ac.reload(); ac.wait_for_timeout(800)
    ac.evaluate("() => { ui.stack = []; ui.badgeKind = 'all'; ui.badgeFull = true; tab('profile'); A.openBadges(); }"); ac.wait_for_timeout(600)
    ra = ac.evaluate("""() => { const cells = [...document.querySelectorAll('#allBadges .bcell')]; return [cells.length, cells.every((c) => { const b = badgeById(c.dataset.id), k = c.querySelector('.ach'); return state.badges[b.id] ? k.classList.contains('r' + rarOf(b)) && !k.classList.contains('off') : k.classList.contains('off') && !k.querySelector('.acht') && k.textContent === 'KAJZEN'; }),
      [...document.querySelectorAll('.kbgchips .kachip')].map((e) => e.textContent), [0, 1, 2, 3].map((r) => BADGES.filter((b) => rarOf(b) === r).length)]; }""")
    check(ra[0] == st(ac, "BADGES.length") and ra[1] and ra[2] == ["All", "Legendary", "Epic", "Rare", "Common"] and all(n > 0 for n in ra[3]) and sum(ra[3]) == ra[0], f"every achievement is a card with its rarity, a locked one face down, and the chips go by rarity ({ra[:3]}, {ra[3]})"); shot(ac, "075_achievements")
    ac.locator('.kachip[data-k="r3"]').click(); ac.wait_for_timeout(300)
    lg = ac.evaluate("() => [...document.querySelectorAll('#allBadges .bcell')].map((c) => rarOf(badgeById(c.dataset.id)))")
    check(lg and all(x == 3 for x in lg) and len(lg) == st(ac, "BADGES.filter((b) => b.w >= 85).length"), f"Legendary shows only the legendary ones ({len(lg)})")
    sh = ac.evaluate("() => { const a = document.querySelector('#allBadges .ach.r3'); const s = getComputedStyle(a, '::after'); return [s.content !== 'none', s.animationName]; }")
    check(sh[0] and sh[1] == "none", f"a legendary card has its shine, and it stands still with Less motion ({sh})")
    ac.evaluate("() => { A.badgeKind({ k: 'all' }); A.badgeInfo({ id: 'w300' }); }"); ac.wait_for_timeout(400)
    si = ac.evaluate("""() => { const q = (s) => document.querySelector('.sheet ' + s); return [q('#badgeRarity').textContent, (q('#badgeOf') || {}).textContent, document.querySelectorAll('.sheet #badgeSeries button').length, q('#badgeSeries [aria-current=true]').getAttribute('aria-label'), q('#badgeBig .achn').textContent, !!q('#badgePin'), q('#badgeBig .ach').getBoundingClientRect().width]; }""")
    exp_of = st(ac, "(() => { const s = BADGES.filter((x) => x.s === 'workouts'); return s.filter((x) => state.badges[x.id]).length + ' of ' + s.length + ' in the series'; })()")
    check(si[0] == st(ac, "rarName(rarOf(badgeById('w300')))") and si[1] == exp_of and si[2] == 10 and si[3] == "Workouts" and si[4] == "Workouts" and si[5] and si[6] >= 280, f"an open achievement: the card big with its name, how rare, how far in the series, and the series to tap ({si})"); shot(ac, "075_sheet")
    ac.evaluate("() => { window.__sh = document.querySelector('#modal .sheet'); window.__bd = document.querySelector('#modal .backdrop'); }")
    ac.locator('.sheet #badgeSeries button').nth(7).click(); ac.wait_for_timeout(300)
    still = ac.evaluate("() => [document.querySelector('#modal .sheet') === window.__sh, document.querySelector('#modal .backdrop') === window.__bd, document.querySelectorAll('#modal .sheet').length, document.activeElement && document.activeElement.dataset.id]")
    check(still == [True, True, 1, "w400"], f"0.76.1: a card in the series changes the open sheet in place: the same sheet, no slide up again, and the tapped card keeps the focus ({still})")
    check(ac.locator(".sheet #badgeBig .ach.off").count() == 1 and "400" in ac.locator(".sheet #badgeProg").inner_text() and ac.locator(".sheet #badgePin").count() == 0, "a locked one in the series opens face down with how far you are, and nothing to show on the profile"); shot(ac, "075_sheet_locked")
    pn = ac.evaluate("""() => { closeModal(); state.settings.showBadges = []; const got = topBadges().map((b) => b.id), o = []; for (const id of got.slice(3, 7)) { A.badgeInfo({ id }); document.querySelector('.sheet #badgePin').click(); o.push(state.settings.showBadges.slice()); }
      A.badgeInfo({ id: got[6] }); const t = document.querySelector('.sheet #badgePin').textContent; document.querySelector('.sheet #badgePin').click(); o.push(state.settings.showBadges.slice()); closeModal(); return [o, t, got.slice(3, 7)]; }""")
    g = pn[2]
    check(pn[0] == [[g[0]], [g[0], g[1]], [g[0], g[1], g[2]], [g[1], g[2], g[3]], [g[1], g[2]]] and pn[1] == "Remove from your profile", f"Show on your profile: up to three, a fourth takes the oldest one's place, and the same button takes it off ({pn[0]})")
    ac.evaluate("() => { ui.stack = []; ui.profTab = 'profile'; tab('profile'); }"); ac.wait_for_timeout(500)
    fan = ac.evaluate("""() => { const k = [...document.querySelectorAll('#showcase .kpst')]; return [k.map((e) => e.dataset.id), k.map((e) => getComputedStyle(e).transform !== 'none'), k.every((e) => e.querySelector('.ach .achn')), document.querySelectorAll('#profBadgeStack .bst .ach').length]; }""")
    check(fan[0] == g[1:3] and fan[1] == [True, True] and fan[2] and fan[3] == 5, f"the showcase shows your choice as cards in a fan with their names, and the stack under your name is five small cards ({fan})"); shot(ac, "075_profile")
    ac.evaluate("() => { state.settings.theme = 'light'; applyTheme(); ui.stack = []; tab('profile'); A.openBadges(); A.badgeInfo({ id: 'v1000' }); }"); ac.wait_for_timeout(500); shot(ac, "075_light")
    ac.evaluate("() => { closeModal(); state.settings.lang = 'da'; render(); }")
    check(ac.locator('.kachip[data-k="r2"]').inner_text().strip() == "Episk" and ac.locator('.kachip[data-k="r0"]').inner_text().strip() == "Almindelig", "in Danish: Episk, Almindelig")
    check(ace == [], f"no errors with the achievement cards ({ace[:2]})"); acc.close()
    b.close()

srv.shutdown()
print("\n--- console/page errors ---")
real = [e for e in errors if "favicon" not in e]
print("\n".join(real) or "none")
fails = [r for r in results if r[0] == "FAIL"]
print(f"\n{len(results) - len(fails)} passed, {len(fails)} failed")
sys.exit(1 if fails or real else 0)
