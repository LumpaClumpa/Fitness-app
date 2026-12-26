"""Layout and typography audit: every screen and sheet at several iPhone sizes (and in Danish), full-page screenshots + automatic checks.

  python3 tests/layout_audit.py OUT_DIR [--only 320,375] [--scenes today,day] [--no-tap] [--no-shots]

Each size runs with the iPhone's safe areas (status bar, home indicator) put in place of env(safe-area-inset-*),
because desktop Chrome has none. Writes OUT_DIR/<size>/<scene>.png, OUT_DIR/findings.json and prints the findings per screen."""
import functools, http.server, json, os, re, sys, threading, time
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
args = sys.argv[1:]
OUT = args[0] if args and not args[0].startswith("--") else "/tmp/layout-audit"
def opt(name):
    return args[args.index(name) + 1] if name in args else None
ONLY = (opt("--only") or "").split(",") if opt("--only") else None
SCENES_ONLY = set(opt("--scenes").split(",")) if opt("--scenes") else None
TAP = "--no-tap" not in args
SHOTS = "--no-shots" not in args

# width, height, safe area top, safe area bottom, language
SIZES = [
    ("320", 320, 568, 20, 0, "en"),    # iPhone SE (1st gen)
    ("375", 375, 667, 20, 0, "en"),    # iPhone SE (2nd/3rd gen)
    ("390", 390, 844, 47, 34, "en"),   # iPhone 13/14
    ("393", 393, 852, 59, 34, "en"),   # iPhone 15/16
    ("430", 430, 932, 59, 34, "en"),   # iPhone Pro Max
    ("320da", 320, 568, 20, 0, "da"),
    ("375da", 375, 667, 20, 0, "da"),
    ("430da", 430, 932, 59, 34, "da"),
    ("440da", 440, 956, 62, 34, "da"),  # iPhone 16 Pro Max
]
LONG = "Cable High Pulley Straight Bar Overhead Triceps Extension"


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=ROOT))
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_address[1]}/index.html"
SRC = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
CHECKS = open(os.path.join(ROOT, "tests", "layout_checks.js"), encoding="utf-8").read()

def with_insets(top, bottom):
    return re.sub(r"env\(safe-area-inset-(top|bottom|left|right)(?:,[^)]*)?\)", lambda m: {"top": f"{top}px", "bottom": f"{bottom}px"}.get(m.group(1), "0px"), SRC)

# ---- the scenes: JS run after a fresh demo state (C = click the n-th match, W = wait ms)
RESET = """
  closeModal(); if (typeof mGhost !== 'undefined' && mGhost) mGhost.done();
  for (const k of Object.keys(ui)) delete ui[k]; Object.assign(ui, JSON.parse(window.__ui0)); ui.greet = 0;
  state = demoState(); Object.assign(state.settings, { onboarded: true, name: 'Tobias', username: 'tobias', country: 'DK', lang: window.__lang });
  state.settings.motion = 'system'; if (typeof applyMotion === 'function') applyMotion(); // screenshots and measurements without motion
  state.goal = { per: 'week', count: 4 }; state.body.sex = 'male'; state.body.height = 183; state.body.weights = [{ t: Date.now() - 200 * DAY, kg: 84 }, { t: Date.now() - 30 * DAY, kg: 82.5 }];
  photos = []; banner = null; avatar = null; ui.stack = []; ui.screen = 'today'; window.scrollTo(0, 0);
"""
HELP = """
  const C = (sel, n = 0) => { const el = document.querySelectorAll(sel)[n]; if (!el) throw new Error('no ' + sel); el.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true })); };
  const W = (ms) => new Promise((r) => setTimeout(r, ms));
  const longEx = () => { if (!exById('longx')) state.lib.push({ id: 'longx', name: '%s', muscle: 'Arms', eq: 'Cable', custom: true }); };
  const img = (w, h, c) => { const cv = document.createElement('canvas'); cv.width = w; cv.height = h; const x = cv.getContext('2d'); const g = x.createLinearGradient(0, 0, w, h); g.addColorStop(0, c || '#556'); g.addColorStop(1, '#223'); x.fillStyle = g; x.fillRect(0, 0, w, h); return cv.toDataURL('image/jpeg', .7); };
  const longNames = () => { state.settings.name = 'Ø'.repeat(30); state.settings.username = 'a'.repeat(21); state.settings.bio = 'W'.repeat(150); state.settings.gym = 'G'.repeat(40); state.settings.city = 'C'.repeat(40);
    state.routines.forEach((r) => { r.name = 'R'.repeat(40); r.days.forEach((d) => { d.name = 'D'.repeat(40); }); }); state.history.forEach((w) => { w.name = 'D'.repeat(40); }); };
  const empty = () => { state = baseState(); Object.assign(state.settings, { onboarded: true, name: 'Tobias', lang: window.__lang }); };
""" % LONG
PPL_DAY = "state.routines[0].days[0].id"
S = [
    # first run
    ("welcome", "state = baseState(); state.settings.lang = window.__lang; ui.screen = 'welcome'; render();"),
    ("welcome_card", "state = baseState(); state.settings.lang = window.__lang; state.account = { method: 'local' }; state.settings.cardIntro = true; ui.nameDraft = 'Tobias'; ui.screen = 'welcome'; render();"),
    ("welcome_card_open", "state = baseState(); state.settings.lang = window.__lang; state.account = { method: 'local' }; state.settings.cardIntro = true; ui.idOpen = true; ui.screen = 'welcome'; render(); ui.idOpen = false;"),
    # tabs
    ("today", "tab('today');"),
    ("today_splitmenu", "tab('today'); C('.splitbtn');"),
    ("today_side", "tab('today'); C('[data-act=openSide]');"),
    ("today_empty", "empty(); tab('today');"),
    ("today_minibar", f"startWorkout(state.routines[0].days[1].id); C('[data-act=minimize]');"),
    ("routines", "tab('routines');"),
    ("routines_daymenu", "tab('routines'); C('[data-act=dayMenu]');"),
    ("routines_empty", "empty(); tab('routines');"),
    ("arena", "tab('arena');"),
    ("arena_empty", "empty(); tab('arena');"),
    ("friends", "tab('friends');"),
    ("profile", "ui.profTab = 'profile'; tab('profile');"),
    ("profile_folds", "state.settings.profOpen = { favs: true, body: true, goal: true }; ui.profTab = 'profile'; tab('profile');"),
    ("profile_empty", "empty(); ui.profTab = 'profile'; tab('profile');"),
    ("progress", "ui.profTab = 'analysis'; tab('profile');"),
    ("progress_empty", "empty(); ui.profTab = 'analysis'; tab('profile');"),
    # profile and arena pages
    ("publicProfile", "tab('profile'); A.viewAs();"),
    ("publicProfile_friend", "tab('profile'); A.viewAs(); ui.viewAs = 'friend'; render();"),
    ("editProfile", "tab('profile'); A.editProfile();"),
    ("name", "tab('profile'); A.editName();"),
    ("goal", "tab('profile'); A.openGoal();"),
    ("body", "tab('profile'); go('body');"),
    ("photo", "photos = [{ id: 'p1', t: Date.now() - 3 * DAY, data: img(600, 800) }]; tab('profile'); go('photo', { photoId: 'p1' });"),
    ("myEx", "longEx(); state.lib.push({ id: 'cx2', name: 'Landmine Press', muscle: 'Shoulders', eq: 'Free weight', custom: true }); tab('profile'); go('myEx');"),
    ("myEx_empty", "tab('profile'); go('myEx');"),
    ("customEx", "tab('profile'); go('myEx'); C('[data-act=newCustom]');"),
    ("workoutDetail", "tab('profile'); go('workoutDetail', { workoutId: state.history[state.history.length - 1].id });"),
    ("editWorkout", "tab('profile'); go('workoutDetail', { workoutId: state.history[state.history.length - 1].id }); A.editWorkout();"),
    ("notes", "tab('today'); go('notes');"),
    ("notes_empty", "state.notes = []; tab('today'); go('notes');"),
    ("leaderboard", "tab('arena'); go('leaderboard');"),
    ("leaderboard_friends", "tab('arena'); A.openFriendsBoard();"),
    ("ranks", "tab('arena'); go('ranks');"),
    ("badges", "tab('arena'); go('badges');"),
    ("sheet_badge", "tab('arena'); go('badges'); C('[data-act=badgeInfo]', 1);"),
    ("recap_0", "tab('arena'); ui.recap = { per: 'month', i: 0 }; go('recap');"),
    ("recap_1", "tab('arena'); ui.recap = { per: 'month', i: 1 }; go('recap');"),
    ("recap_2", "tab('arena'); ui.recap = { per: 'month', i: 2 }; go('recap');"),
    ("recap_3", "tab('arena'); ui.recap = { per: 'month', i: 3 }; go('recap');"),
    ("recap_4", "tab('arena'); ui.recap = { per: 'month', i: 4 }; go('recap');"),
    ("recap_5", "tab('arena'); ui.recap = { per: 'month', i: 5 }; go('recap');"),
    ("recap_6", "tab('arena'); ui.recap = { per: 'month', i: 6 }; go('recap');"),
    ("recap_7", "tab('arena'); ui.recap = { per: 'month', i: 9 }; go('recap');"),
    # analysis
    ("training", "ui.trTab = 'graph'; tab('profile'); go('training');"),
    ("training_menu", "ui.trTab = 'graph'; tab('profile'); go('training'); C('#perChip');"),
    ("training_pill", "ui.trTab = 'graph'; tab('profile'); go('training'); ui.pillOn = true; ui.popMenu = 'trPer'; render();"),
    ("training_history", "ui.trTab = 'history'; tab('profile'); go('training');"),
    ("training_insights", "ui.trTab = 'insights'; tab('profile'); go('training');"),
    ("training_empty", "empty(); ui.trTab = 'graph'; tab('profile'); go('training');"),
    ("sheet_exsort", "ui.trTab = 'graph'; tab('profile'); go('training'); A.exFilter();"),
    ("sheet_calday", "ui.trTab = 'history'; tab('profile'); go('training'); C('[data-act=calDay]', 2);"),
    ("muscles", "tab('profile'); go('muscles');"),
    ("muscles_menu", "tab('profile'); go('muscles'); C('#musPer');"),
    ("muscles_empty", "empty(); tab('profile'); go('muscles');"),
    ("sheet_muscle", "tab('profile'); go('muscles'); C('[data-act=bmGroup]', 4);"),
    ("readiness", "tab('profile'); go('readiness');"),
    ("readiness_empty", "empty(); tab('profile'); go('readiness');"),
    ("bodyProgress", "photos = [{ id: 'p1', t: Date.now() - 90 * DAY, data: img(600, 800) }, { id: 'p2', t: Date.now() - 3 * DAY, data: img(600, 800, '#665') }]; tab('profile'); go('bodyProgress');"),
    ("bodyProgress_menu", "tab('profile'); go('bodyProgress'); C('#bpRange');"),
    ("bodyProgress_empty", "empty(); tab('profile'); go('bodyProgress');"),
    ("review", "tab('profile'); go('review');"),
    ("howCalc", "ui.howOpen = Object.fromEntries(HC_ROWS().map((r) => [r[0], true])); tab('profile'); go('settings'); go('howCalc');"),
    ("howCalc_empty", "empty(); ui.howOpen = Object.fromEntries(HC_ROWS().map((r) => [r[0], true])); tab('profile'); go('settings'); go('howCalc');"),
    ("patterns", "state.history.forEach((w, i) => { w.start += (i % 3 - 1) * 4 * 3600e3 + 1; w.ex.forEach((e) => e.sets.forEach((x) => { if (x.kg) x.kg *= i % 3 === 2 ? 1.05 : 1; })); }); tab('profile'); go('patterns');"),
    ("patterns_one", "tab('profile'); go('patterns');"),
    ("patterns_empty", "empty(); tab('profile'); go('patterns');"),
    ("lift", "tab('profile'); go('lift', { liftId: 'bench' });"),
    ("lift_cardio", "tab('profile'); go('lift', { liftId: 'treadmill' });"),
    ("lift_long", "longEx(); state.history[state.history.length - 1].ex.push({ exId: 'longx', sets: [{ kg: 27.5, reps: 12 }, { kg: 27.5, reps: 11 }] }); tab('profile'); go('lift', { liftId: 'longx' });"),
    # settings
    ("settings", "tab('profile'); go('settings');"),
    ("settings_look", "tab('profile'); go('settings'); go('setLook');"),
    ("settings_lang", "tab('profile'); go('settings'); go('setLang');"),
    ("settings_units", "tab('profile'); go('settings'); go('setUnits');"),
    ("settings_training", "tab('profile'); go('settings'); go('setTraining');"),
    ("settings_notify", "tab('profile'); go('settings'); go('setNotify');"),
    ("settings_data", "tab('profile'); go('settings'); go('setData');"),
    ("settings_setup", "tab('profile'); go('settings'); go('setSetup');"),
    ("settings_privacy", "tab('profile'); go('settings'); go('setPrivacy');"),
    ("settings_about", "tab('profile'); go('settings'); go('setAbout');"),
    ("login_first", "state.settings.onboarded = false; state.settings.onbStep = 0; state.account = null; ui.login = null; ui.stack = []; ui.screen = 'welcome'; render();"),
    ("login_errors", "state.settings.onboarded = false; state.settings.onbStep = 0; state.account = null; ui.login = { mode: 'login', email: 'tobias@', pw: '', show: false, tried: true }; ui.stack = []; ui.screen = 'welcome'; render();"),
    ("settings_account", "state.account = { method: 'email', email: 'tobias.sejer.lind.longname@kajzentrainingclub.com', pending: true }; tab('profile'); go('settings'); go('setAccount');"),
    ("settings_main_account", "state.account = { method: 'email', email: 'tobias.sejer.lind.longname@kajzentrainingclub.com', pending: true }; tab('profile'); go('settings');"),
    ("edit_profile_friends", "tab('profile'); A.editProfile();"),
    ("share_menu", "tab('routines'); A.shareMenu();"),
    ("numpad", "state.active = { id: 'p', start: Date.now() - 60000, restEnd: null, restDur: 0, name: 'Push A', ex: [{ exId: 'bench', min: 8, max: 12, sets: [{ kg: '', reps: '' }, { kg: '', reps: '' }] }] }; ui.stack = []; ui.screen = 'workout'; render(); document.querySelector('input[data-input=kg]').focus();"),
    ("changelog", "tab('profile'); go('settings'); go('setAbout'); go('changelog');"),
    ("profile_goals", "state.goals = [{ id: 'g1', t: Date.now() - 20 * DAY, kind: 'lift', exId: 'bench', kg: 140, reps: 3, from: 100, due: Date.now() + 90 * DAY }, { id: 'g2', t: Date.now() - 20 * DAY, kind: 'body', kg: 78, from: 84 }, { id: 'g3', t: Date.now() - 40 * DAY, kind: 'lift', exId: 'squat', kg: 60, reps: 1, from: 40, hit: Date.now() - 3 * DAY }]; ui.profTab = 'profile'; tab('profile');"),
    ("goal_new_lift", "tab('profile'); A.newGoal(); ui.goalDraft2.exId = 'bench'; render();"),
    ("goal_new_body", "tab('profile'); A.newGoal(); A.goalKind2({ k: 'body' });"),
    ("privacy", "tab('profile'); go('settings'); go('privacy');"),
    ("changelog", "tab('profile'); go('settings'); go('changelog');"),
    ("privacy_policy", "tab('profile'); go('settings'); go('privacyPolicy');"),
    ("rest", "tab('profile'); go('settings'); go('rest');"),
    ("sheet_widgets", "ui.profTab = 'analysis'; tab('profile'); A.editWidgets();"),
    ("sheet_avatar", "tab('profile'); A.avatarMenu();"),
    ("sheet_crop", "tab('profile'); const b = await (await fetch(img(900, 600))).blob(); await setAvatarFile(new File([b], 'me.jpg', { type: 'image/jpeg' }));"),
    ("sheet_avatar_error", "tab('profile'); avatarError(L('That photo couldn’t be opened. It may be damaged or only partly downloaded. ', 'Billedet kunne ikke åbnes. Det er måske beskadiget eller kun delvist hentet. ') + AVATAR_OK());"),
    ("confirm_deleteall", "tab('profile'); go('settings'); A.askDeleteAll();"),
    ("confirm_demo", "tab('profile'); go('settings'); A.askDemo();"),
    ("confirm_redo", "tab('profile'); go('settings'); A.askRedoSetup();"),
    # splits
    ("split", "tab('routines'); go('split', { routineId: state.routines[0].id });"),
    ("split_week", "tab('routines'); go('split', { routineId: state.routines[1].id });"),
    ("split_edit", "tab('routines'); go('split', { routineId: state.routines[0].id }); A.splitEdit();"),
    ("day_edit", f"tab('routines'); go('split', {{ routineId: state.routines[0].id }}); go('day', {{ dayId: {PPL_DAY} }}); A.dayEdit();"),
    ("sheet_scan", "tab('routines'); A.shareMenu(); A.scanSplit();"),
    ("sheet_share", "tab('routines'); go('split', { routineId: state.routines[0].id }); A.shareSplit();"),
    ("sheet_import", "tab('routines'); await readSplitFile(new File(['\\ufeff' + splitCsv(state.routines[0], true)], 'PPL-Arnold-split.csv', { type: 'text/csv' }));"),
    ("sheet_import_error", "tab('routines'); await readSplitFile(new File(['x'], 'split.xlsx', { type: '' }));"),
    ("confirm_deletesplit", "tab('routines'); go('split', { routineId: state.routines[0].id }); A.askDeleteRoutine();"),
    ("day", f"tab('routines'); go('split', {{ routineId: state.routines[0].id }}); go('day', {{ dayId: {PPL_DAY} }});"),
    ("day_long", f"longEx(); state.routines[0].days[0].ex.splice(1, 0, {{ exId: 'longx', sets: 3, min: 10, max: 15 }}); state.routines[0].days[0].ex[0].kg = 0; tab('routines'); go('split', {{ routineId: state.routines[0].id }}); go('day', {{ dayId: {PPL_DAY} }});"),
    ("day_cardio", "tab('routines'); const d = state.routines[0].days.find((x) => x.ex.some((e) => e.exId === 'treadmill')); go('day', { dayId: d.id });"),
    ("sheet_reprange", f"tab('routines'); ui.dayEdit = true; go('day', {{ dayId: {PPL_DAY} }}); C('[data-act=repRange]');"),
    ("picker", f"tab('routines'); ui.dayEdit = true; go('day', {{ dayId: {PPL_DAY} }}); C('[data-act=pickForDay]');"),
    ("picker_multi", f"tab('routines'); ui.dayEdit = true; go('day', {{ dayId: {PPL_DAY} }}); C('[data-act=pickForDay]'); C('.pkrow.sel .pkpick', 2); C('.pkrow.sel .pkpick', 4);"),
    ("picker_near", f"tab('routines'); ui.dayEdit = true; go('day', {{ dayId: {PPL_DAY} }}); C('[data-act=pickForDay]'); ui.q = 'bænpres'; render();"),
    ("split_picked", "tab('routines'); go('split', { routineId: state.routines[0].id }); A.splitEdit(); A.grip({ k: 'days', i: '1' });"),
    ("split_week_edit", "tab('routines'); go('split', { routineId: state.routines[1].id }); A.splitEdit();"),
    ("split_week_picked", "tab('routines'); go('split', { routineId: state.routines[1].id }); A.splitEdit(); A.grip({ k: 'week', i: '0' });"),
    ("day_edit_optional", f"longEx(); const o = state.routines[0].days[0]; o.ex.splice(1, 0, {{ exId: 'longx', sets: 3, min: 10, max: 15, opt: 1 }}); o.ex[0].opt = 3; o.ex[2].sets = 10; o.ex[2].opt = 9; tab('routines'); go('day', {{ dayId: {PPL_DAY} }}); A.dayEdit();"),
    ("day_optional", f"longEx(); const o = state.routines[0].days[0]; o.ex.splice(1, 0, {{ exId: 'longx', sets: 3, min: 10, max: 15, opt: 1 }}); o.ex[0].opt = 3; tab('routines'); go('day', {{ dayId: {PPL_DAY} }});"),
    ("sheet_optional", f"state.routines[0].days[0].ex[0].opt = 1; tab('routines'); ui.dayEdit = true; go('day', {{ dayId: {PPL_DAY} }}); A.optDay({{ k: '0' }});"),
    ("sheet_how", "tab('routines'); A.howTo({ id: 'bulgarian' });"),
    ("sheet_how_cardio", "tab('routines'); A.howTo({ id: 'rower' });"),
    ("split_ready", "tab('routines'); A.newRoutine(); document.activeElement.blur();"),
    ("split_ready_used", "tab('routines'); A.newRoutine(); document.activeElement.blur(); C('[data-act=useReady][data-k=ul]');"),
    ("undo_toast", f"longEx(); tab('routines'); ui.dayEdit = true; go('day', {{ dayId: {PPL_DAY} }}); C('[data-act=removeDayEx]');"),
    ("sheet_import_history", "tab('profile'); go('settings'); go('setData'); await importCsv(new File(['Date,Workout Name,Duration,Exercise Name,Set Order,Weight,Reps,Distance,Seconds\\n2023-01-05 17:02:11,Legs,1h 5m,A very long exercise name that somebody typed (Barbell),1,225,5,0,0\\n2023-01-05 17:02:11,Legs,1h 5m,Squat,2,0,0,0,0'], 'strong.csv'));"),
    ("picker_chip", f"longEx(); tab('routines'); ui.dayEdit = true; go('day', {{ dayId: {PPL_DAY} }}); C('[data-act=pickForDay]'); C('[data-act=muscle][data-m=Triceps]');"),
    # workout
    ("workout", "startWorkout(state.routines[0].days[0].id);"),
    ("workout_long", "longEx(); state.routines[0].days[0].ex.splice(0, 0, { exId: 'longx', sets: 3, min: 10, max: 15 }); state.exNotes = { longx: 'Elbows tucked, slow on the way down, full stretch at the top' }; startWorkout(state.routines[0].days[0].id);"),
    ("workout_rest", "startWorkout(state.routines[0].days[0].id); C('[data-act=toggleSet]');"),
    ("workout_optional", "const o = state.routines[0].days[0].ex; o[0].opt = 1; o[1].opt = 3; startWorkout(state.routines[0].days[0].id); state.active.ex[0].sets[0].done = true; render();"),
    ("patterns_remind", "state.history.forEach((w) => { const d = new Date(w.start), l = w.end - w.start; d.setHours(16, 5, 0, 0); w.start = d.getTime(); w.end = w.start + l; }); state.history = state.history.filter((w) => [1, 3].includes(new Date(w.start).getDay())); save(true); tab('profile'); A.openAn({ s: 'patterns' });"),
    ("workout_follow", "startWorkout(state.routines[0].days[0].id); state.active.ex[0].sets[0].kg = '105'; state.active.ex[0].sets[0].reps = '7'; state.settings.rest.on = false; toggleSet(0, 0);"),
    ("workout_paddone", "startWorkout(state.routines[0].days[0].id); state.settings.numpad = true; window.__noPad = false; document.querySelector('input[data-input=reps]').focus();"),
    ("sheet_swap", "startWorkout(state.routines[0].days[0].id); state.settings.rest.on = false; toggleSet(0, 0); A.swapOpen({ e: '0' });"),
    ("picker_swap", "startWorkout(state.routines[0].days[0].id); A.swapOpen({ e: '0' }); A.swapPick();"),
    ("today_pause", "state.body.weights=[9,6,4,2].map((d,i)=>({t:Date.now()-d*DAY,kg:82.4-i*.3})); state.breaks=[{id:'p',why:'holiday',from:startOfDay(Date.now()-2*DAY),to:startOfDay(Date.now()+6*DAY)},{id:'q',why:'injury',from:startOfDay(Date.now()-90*DAY),to:startOfDay(Date.now()-80*DAY)}]; save(true); tab('today');"),
    ("pause_new", "tab('today'); A.openPause();"),
    ("punches", "tab('profile'); A.openPunches();"),
    ("punches_full", "tab('profile'); A.openPunches({ n: 9 });"),
    ("friends_cards", "const F=(id,name,w)=>({id,name,user:'vic',w,all:w+4,since:2024,st:12,rt:3,rd:2,t:Date.now()-3*DAY,got:1}); state.cards=[F('aaaaaaa1','Victor Holm',140),F('aaaaaaa2','Freja',37)]; tab('friends');"),
    ("friend_card", "const F=(id,name,w)=>({id,name,user:'vic',w,all:w+4,since:2024,st:12,rt:3,rd:2,t:Date.now()-3*DAY,got:1}); state.cards=[F('aaaaaaa1','Victor Holm',140),F('aaaaaaa2','Freja',37)]; tab('friends'); A.openFriendCard({ id: 'aaaaaaa1' });"),
    ("sheet_trade", "tab('friends'); A.swapCards();"),
    ("sheet_cardin", "const F=(id,name,w)=>({id,name,user:'vic',w,all:w+4,since:2024,st:12,rt:3,rd:2,t:Date.now()-3*DAY,got:1}); state.cards=[F('aaaaaaa1','Victor Holm',140),F('aaaaaaa2','Freja',37)]; tab('friends'); ui.cardIn = { f: state.cards[0], code: 'k' }; openSheet(cardInHtml(state.cards[0]), '.sheet .btn');"),
    ("sheet_share", "tab('profile'); A.shareImg({ k: 'record' });"),
    ("year_months", "A.openRecap({ p: 'year' }); ui.recap.i = 4; render();"),
    ("year_end", "A.openRecap({ p: 'year' }); ui.recap.i = 6; render();"),
    ("pause_on", "state.breaks=[{id:'p',why:'holiday',from:startOfDay(Date.now()-2*DAY),to:startOfDay(Date.now()+6*DAY)},{id:'q',why:'injury',from:startOfDay(Date.now()-90*DAY),to:startOfDay(Date.now()-80*DAY)}]; save(true); tab('today'); A.openPause();"),
    ("weights", "state.body.weights=[9,6,4,2].map((d,i)=>({t:Date.now()-d*DAY,kg:82.4-i*.3})); save(true); tab('profile'); go('weights');"),
    ("sheet_weigh", "state.body.weights=[9,6,4,2].map((d,i)=>({t:Date.now()-d*DAY,kg:82.4-i*.3})); save(true); tab('today'); A.weighOpen();"),
    ("split_sets", "go('split', { routineId: state.activeRoutineId }); document.getElementById('planSets').scrollIntoView();"),
    ("workout_assist", "startWorkout(state.routines[0].days[0].id); state.active.ex.unshift({ exId: 'assistpull', min: 6, max: 10, sets: [1, 2].map(() => emptySet('assistpull')) }); state.history.push({ id: 'x', name: 'Pull', start: Date.now() - 4 * DAY, end: Date.now() - 4 * DAY + 36e5, ex: [{ exId: 'assistpull', sets: [{ kg: 35, reps: 10 }] }] }); save(true); render();"),
    ("lift_assist", "state.history.push(...[9, 4].map((d) => ({ id: 'x' + d, name: 'Pull', start: Date.now() - d * DAY, end: Date.now() - d * DAY + 36e5, ex: [{ exId: 'assistpull', sets: [{ kg: 30 + d, reps: 10 }] }] }))); save(true); ui.liftTab = 'graph'; go('lift', { liftId: 'assistpull' });"),
    ("sheet_step", "startWorkout(state.routines[0].days[0].id); state.exStep.bench = 1.25; A.stepOpen({ id: 'bench' });"),
    ("sheet_forgot", "startWorkout(state.routines[0].days[0].id); state.settings.rest.on = false; toggleSet(0, 0); state.active.start -= 30 * 36e5; ui.forgot = null; askForgot();"),
    ("sheet_finish_late", "startWorkout(state.routines[0].days[0].id); state.settings.rest.on = false; toggleSet(0, 0); state.active.start -= 5 * 36e5; state.active.changed = true; A.askFinish();"),
    ("rest_settings", "tab('profile'); go('settings'); go('rest');"),
    ("setTraining2", "tab('profile'); go('settings'); go('setTraining');"),
    ("edit_time", "tab('profile'); A.openWorkout({ id: state.history[state.history.length - 1].id }); A.editWorkout();"),
    ("workout_cardio", "const d = state.routines[0].days.find((x) => x.ex.some((e) => e.exId === 'treadmill')); startWorkout(d.id);"),
    ("sheet_exmenu", "startWorkout(state.routines[0].days[0].id); C('[data-act=exMenu]');"),
    ("sheet_note", "startWorkout(state.routines[0].days[0].id); A.editNote({ e: '0' });"),
    ("sheet_plates", "startWorkout(state.routines[0].days[0].id); A.plateCalc({ e: '0' });"),
    ("sheet_warmup", "startWorkout(state.routines[0].days[0].id); A.warmupCalc({ e: '0' });"),
    ("sheet_history", "startWorkout(state.routines[0].days[0].id); A.exHistory({ e: '0' });"),
    ("sheet_chooseday", "tab('today'); A.chooseDay();"),
    ("sheet_finish", "startWorkout(state.routines[0].days[0].id); C('[data-act=toggleSet]'); state.active.changed = true; A.askFinish();"),
    ("confirm_discard", "startWorkout(state.routines[0].days[0].id); A.askDiscard();"),
    ("summary", "startWorkout(state.routines[0].days[0].id); state.active.ex.forEach((e) => e.sets.forEach((s) => { s.kg = '200'; s.reps = '8'; s.done = true; })); state.active.start -= 3600e3; saveWorkout();"),
    # long names without spaces (user text may break anywhere)
    ("long_today", "longNames(); tab('today');"),
    ("long_routines", "longNames(); tab('routines');"),
    ("long_split", "longNames(); tab('routines'); go('split', { routineId: state.routines[0].id });"),
    ("long_day", f"longNames(); tab('routines'); go('day', {{ dayId: {PPL_DAY} }});"),
    ("long_profile", "longNames(); ui.profTab = 'profile'; tab('profile');"),
    ("long_progress", "longNames(); ui.profTab = 'analysis'; tab('profile');"),
    ("long_public", "longNames(); tab('profile'); A.viewAs();"),
    ("long_workout", "longNames(); startWorkout(state.routines[0].days[0].id);"),
    ("long_arena", "longNames(); tab('arena');"),
    ("long_leaderboard", "longNames(); tab('arena'); go('leaderboard');"),
    ("long_friends", "longNames(); tab('friends');"),
    ("long_editProfile", "longNames(); tab('profile'); A.editProfile();"),
    ("summary_open", "startWorkout(state.routines[0].days[0].id); state.active.ex.forEach((e) => e.sets.forEach((s) => { s.kg = '60'; s.reps = '8'; s.done = true; })); state.active.start -= 3600e3; saveWorkout(); C('[data-act=sumEx]');"),
]

# deliberate exceptions: (kind, scene prefix or '', text in the element description, why)
EXCEPT = [
    ("edge", "", ".ex.card", "the workout logger uses a 12 px gutter so the set grid has room on a 320 px phone"),
    ("edge", "", "#finishArea", "the workout logger uses a 12 px gutter so the set grid has room on a 320 px phone"),
    ("edge", "", "[askFinish]", "the workout logger uses a 12 px gutter so the set grid has room on a 320 px phone"),
    ("edge", "", "[askDiscard]", "the workout logger uses a 12 px gutter so the set grid has room on a 320 px phone"),
    ("btn-wrap", "", "button.spex[howTo]", "an exercise in a day opens its guide; a long name may take two lines"),
    ("btn-wrap", "long_", "", "a 30–40 character name without spaces wraps instead of widening the page"),
]
def deliberate(scene, f):
    return next((why for k, pre, txt, why in EXCEPT if f["k"] == k and scene.startswith(pre) and txt in f["el"]), None)

def run():
    os.makedirs(OUT, exist_ok=True)
    all_findings = {}
    t0 = time.time()
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        for key, w, h, top, bot, lang in SIZES:
            if ONLY and key not in ONLY: continue
            os.makedirs(f"{OUT}/{key}", exist_ok=True)
            ctx = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=2, has_touch=False)
            ctx.add_init_script("window.__LOEFT_NOSPLASH = true")  # the intro is checked in test_app.py
            page = ctx.new_page()
            errs = []
            page.on("pageerror", lambda e: errs.append(str(e)))
            body = with_insets(top, bot)
            page.route("**/index.html", lambda route: route.fulfill(status=200, content_type="text/html; charset=utf-8", body=body))
            page.emulate_media(reduced_motion="reduce")
            page.goto(URL); page.evaluate("localStorage.clear(); sessionStorage.clear()"); page.reload()
            page.evaluate(CHECKS)
            page.evaluate(f"() => {{ window.__lang = '{lang}'; window.__ui0 = JSON.stringify(ui); window.save = () => {{}}; }}")
            for name, js in S:
                if SCENES_ONLY and name not in SCENES_ONLY: continue
                errs.clear()
                try:
                    page.evaluate(f"async () => {{ {RESET} {HELP} {js} }}")
                except Exception as e:
                    all_findings.setdefault(name, {})[key] = [{"k": "setup-error", "el": "", "m": str(e).split("\n")[0][:200]}]
                    print(f"[{key}] {name}: setup error {str(e)[:200]}"); continue
                page.wait_for_timeout(120)
                if SHOTS: page.screenshot(path=f"{OUT}/{key}/{name}.png", full_page=not page.evaluate("!!document.querySelector('#modal .sheet')"), animations="disabled")
                f = page.evaluate("(o) => window.__layout(o)", {"insetTop": top, "insetBottom": bot, "tap": TAP, "why": "--why" in args})
                f += [{"k": "page-error", "el": "", "m": e[:200]} for e in errs]
                all_findings.setdefault(name, {})[key] = f
            ctx.close()
        b.close()
    json.dump(all_findings, open(f"{OUT}/findings.json", "w"), indent=1, ensure_ascii=False)
    # report: per screen, each finding with the sizes it shows at
    INFO = {"ellipsis"}
    total = 0
    for name, per in all_findings.items():
        agg = {}
        for key, fs in per.items():
            for f in fs:
                agg.setdefault((f["k"], f["el"], f["m"] if f["k"] in ("midword", "midword-text", "setup-error", "page-error") else ""), []).append(key)
        rows = [(k, el, m, sz) for (k, el, m), sz in agg.items() if k not in INFO and not deliberate(name, {"k": k, "el": el})]
        if not rows: continue
        print(f"\n== {name}")
        for k, el, m, sz in sorted(rows):
            total += 1
            ex = next((f["m"] for key in sz for f in per[key] if f["k"] == k and f["el"] == el), "")
            print(f"  {k:15} {el[:90]}  {m or ex}  @{','.join(sz)}")
    ex = {}
    for name, per in all_findings.items():
        for fs in per.values():
            for f in fs:
                w = deliberate(name, f)
                if w: ex[w] = ex.get(w, 0) + 1
    if ex: print("\ndeliberate exceptions:\n" + "\n".join(f"  {n:4} × {w}" for w, n in ex.items()))
    print(f"\n{total} findings ({time.time() - t0:.0f} s); ellipsized text: see findings.json")

if __name__ == "__main__":
    run()
    srv.shutdown()
