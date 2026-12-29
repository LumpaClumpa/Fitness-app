"""Frame times of the 0.70 moments on a slow phone: Chromium at 390x844, scale 3, with the CPU throttled 6x (CDP).
Usage: python3 tools/perf_moments.py <app dir> [out.json] [rate]
For each moment: the time between frames (requestAnimationFrame) while it plays, median and 95th percentile, dropped frames
(each frame past one 16.7 ms vsync that it missed), and long tasks (PerformanceObserver), the first one too.
Only the frames while the moment plays count (from the tap to its end). PERF_LITE=0 turns off the automatic light version (fxWatch),
so the numbers are the full moment; by default it is on, as on a phone.
Set PERF_ONLY=start,deck to measure only some of them, PERF_RUNS=n to repeat each (the median run is kept)."""
import functools, http.server, json, os, statistics, sys, threading, time
from playwright.sync_api import sync_playwright

APP = sys.argv[1]; OUT = sys.argv[2] if len(sys.argv) > 2 else None; RATE = float(sys.argv[3]) if len(sys.argv) > 3 else 6
PORT = int(os.environ.get("PERF_PORT", "8791")); ONLY = [x for x in os.environ.get("PERF_ONLY", "").split(",") if x]; RUNS = int(os.environ.get("PERF_RUNS", "3"))
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), functools.partial(Q, directory=APP)); threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{PORT}/index.html"

REC = """() => { const P = window.__perf = { fr: [], lt: [], on: true, t0: performance.now() }; let last = performance.now();
  const f = (now) => { if (!P.on) return; P.fr.push([now - P.t0, now - last]); last = now; requestAnimationFrame(f); }; requestAnimationFrame(f);
  try { P.obs = new PerformanceObserver((l) => l.getEntries().forEach((e) => P.lt.push([e.startTime - P.t0, e.duration]))); P.obs.observe({ type: 'longtask' }); } catch (e) {} }"""
STOP = "() => { const P = window.__perf; P.on = false; P.fr = P.fr.filter((x) => x[0] >= P.trig); P.lt = P.lt.filter((x) => x[0] + x[1] >= P.trig); if (P.obs) { P.lt.push(...P.obs.takeRecords().map((e) => [e.startTime - P.t0, e.duration])); P.obs.disconnect(); } return { fr: P.fr, lt: P.lt, lite: window.__fxLite ? Object.keys(window.__fxLite) : [] }; }"

# the state every moment starts from: the demo profile, set up, animations on, nothing else in the way
BASE = """() => { state = demoState(); Object.assign(state.settings, { onboarded: true, name: 'Tobias Sejer Lind', motion: 'on', punch: true, tourSeen: true });
  state.body.sex = 'male'; state.body.weights = [{ t: Date.now() - 400 * DAY, kg: 83 }]; state.active = null; state.goal = null; state.goals = []; save(true); }"""
# P punch days before today, as the tests' __finSet: one workout a day, at 17:00
FINSET = """(P) => { const H = state.history.filter((w) => startOfDay(w.start) < startOfDay(Date.now())); const days = new Set(H.map(punchDay)); let t = startOfDay(H.length ? H[0].start : Date.now()) - DAY;
  while (days.size < P) { const w = JSON.parse(JSON.stringify(H[0] || state.history[0])); w.id = 'fz' + days.size; w.start = t + 17 * 3600000; w.end = w.start + 3600000; H.unshift(w); days.add(punchDay(w)); t -= DAY; }
  const keep = [...days].sort((a, b) => a - b).slice(-P); state.history = H.filter((w) => keep.includes(punchDay(w))).filter((w, i, a) => a.findIndex((x) => punchDay(x) === punchDay(w)) === i); numReset(); save(true); }"""
OPEN = """() => { ui.finish = null; ui.summary = null; window.__noFinFx = false; beginWorkout({ name: 'Legs B', dayId: null, ex: [{ exId: 'bench', sets: [{ kg: '60', reps: '8', done: true, type: 'normal' }, { kg: '60', reps: '8', done: true, type: 'normal' }] }] });
  state.active.start = Math.max(startOfDay(Date.now()) + 1000, Date.now() - 50 * 60000); save(true); ui.stack = []; ui.screen = 'workout'; render(); window.scrollTo(0, 0); A.askFinish(); }"""

TRACE = bool(os.environ.get("PERF_TRACE"))
def trace_sum(raw):  # PERF_TRACE=1: where the renderer's main thread spent its time (complete events, ms, the biggest first)
    ev = json.loads(raw)["traceEvents"]; main = {(e["pid"], e["tid"]) for e in ev if e.get("name") == "thread_name" and e.get("args", {}).get("name") == "CrRendererMain"}
    tot = {}
    for e in ev:
        if (e.get("pid"), e.get("tid")) in main and e.get("ph") == "X" and e.get("dur") and e["name"] in ("UpdateLayoutTree", "Layout", "Paint", "PrePaint", "Layerize", "UpdateLayer", "FunctionCall", "EvaluateScript", "TimerFire", "FireAnimationFrame", "ParseHTML", "HitTest", "Commit", "MajorGC", "MinorGC", "V8.GC_SCAVENGER", "RunMicrotasks", "EventDispatch"):
            tot[e["name"]] = tot.get(e["name"], 0) + e["dur"] / 1000
    out = {k: round(v) for k, v in sorted(tot.items(), key=lambda x: -x[1])[:9]}
    if os.environ.get("PERF_VERBOSE"):
        t0 = min(e["ts"] for e in ev if e.get("ph") == "X" and (e.get("pid"), e.get("tid")) in main)
        out["big"] = [[round((e["ts"] - t0) / 1000), e["name"], round(e["dur"] / 1000), json.dumps(e.get("args", {}))[:160]]
                      for e in ev if (e.get("pid"), e.get("tid")) in main and e.get("ph") == "X" and e.get("dur", 0) > 12000 and e["name"] not in ("ThreadControllerImpl::RunTask", "RunTask")][:40]
    if os.environ.get("PERF_INVAL"):  # PERF_INVAL=a-b: what made style or layout dirty between a and b ms
        t0 = min(e["ts"] for e in ev if e.get("ph") == "X" and (e.get("pid"), e.get("tid")) in main); c = {}
        if os.environ["PERF_INVAL"] == "auto":  # before the biggest style recalc
            big = max((e for e in ev if e.get("name") == "UpdateLayoutTree" and (e.get("pid"), e.get("tid")) in main and (e["ts"] - t0) > 300000), key=lambda e: e.get("dur", 0)); z = (big["ts"] - t0) / 1000 + 1; a = z - 120; out["at"] = [round(a), round(z), round(big["dur"] / 1000)]
        else: a, z = map(int, os.environ["PERF_INVAL"].split("-"))
        for e in ev:
            if "Invalidation" in e.get("name", "") and a <= (e["ts"] - t0) / 1000 <= z:
                d = e.get("args", {}).get("data", {}); k = " | ".join([e["name"][:24], str(d.get("reason") or d.get("changedClass") or d.get("changedAttribute") or d.get("changedId") or d.get("changedPseudo") or ""), str(d.get("nodeName", ""))[:60]]); c[k] = c.get(k, 0) + 1
        out["inval"] = sorted(c.items(), key=lambda x: -x[1])[:25]
    return out

def stats(fr, lt, t_from=0):
    d = [x[1] for x in fr if x[0] >= t_from]  # from the first frame after the tap, which carries the tap's own work
    if not d: return {}
    s = sorted(d); p95 = s[min(len(s) - 1, int(round(0.95 * (len(s) - 1))))]
    drop = sum(max(0, round(x / 16.667) - 1) for x in d)
    return {"frames": len(d), "median": round(statistics.median(d), 1), "p95": round(p95, 1), "max": round(max(d), 1), "dropped": drop,
            "long": len(lt), "long_max": round(max([x[1] for x in lt], default=0), 1), "first_long": round(lt[0][1], 1) if lt else 0}

def run(b, name, prep, trigger, ms, after=None):
    ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=3, reduced_motion="no-preference")
    ctx.add_init_script("window.__LOEFT_NOSPLASH = true; window.__noRecWarn = true; window.__noPad = true;" + (" window.__noFxLite = true;" if os.environ.get("PERF_LITE") == "0" else ""))
    pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(URL); pg.evaluate("localStorage.clear()"); pg.reload(); pg.wait_for_function("typeof demoState === 'function'")
    pg.evaluate(BASE); pg.reload(); pg.wait_for_timeout(600)
    pg.evaluate("() => { applyMotion(); ui.stack = []; tab('today'); }")
    prep(pg); pg.wait_for_timeout(1500)
    cdp = ctx.new_cdp_session(pg); cdp.send("Emulation.setCPUThrottlingRate", {"rate": RATE})
    pg.wait_for_timeout(1200)
    pg.evaluate(REC); pg.wait_for_timeout(150)
    if TRACE: b.start_tracing(page=pg, categories=["devtools.timeline", "disabled-by-default-devtools.timeline"] + (["disabled-by-default-devtools.timeline.invalidationTracking"] if os.environ.get("PERF_INVAL") else []))
    pg.evaluate("() => { window.__perf.trig = performance.now() - window.__perf.t0; }"); trigger(pg); pg.wait_for_timeout(ms + 300)
    r = pg.evaluate(STOP); r["fr"] = [x for x in r["fr"] if x[0] <= pg.evaluate("window.__perf.trig") + ms + 20]  # until the moment has ended
    tr = trace_sum(b.stop_tracing()) if TRACE else None
    extra = after(pg) if after else None
    cdp.send("Emulation.setCPUThrottlingRate", {"rate": 1}); ctx.close()
    st = stats(r["fr"], r["lt"]); st["lite"] = r["lite"]
    if os.environ.get("PERF_VERBOSE"): st["lts"] = [[round(a), round(d)] for a, d in r["lt"]]; st["slow"] = [[round(a), round(d)] for a, d in r["fr"] if d > 40]
    if extra: st["note"] = extra
    if tr: st["main"] = tr
    if errs: st["errors"] = errs[:3]
    return st

def m_start(b):
    def prep(pg): pg.evaluate("""() => { const r = activeRoutine(), i = r.days.findIndex((d) => !d.rest && d.ex.length); r.next = i; r.rest = startOfDay(Date.now());
      state.history = state.history.filter((w) => punchDay(w) !== startOfDay(Date.now())); numReset(); ui.cardBack = false; save(true); ui.stack = []; tab('today'); window.scrollTo(0, 0); }""")
    def trig(pg): pg.evaluate("() => document.querySelector('#hero [data-act=\"start\"]').click()")
    return run(b, "start", prep, trig, 1260)

def m_resume(b):  # Resume workout: the same reader, a bit faster, with the figures made into pictures by then
    def prep(pg):
        pg.evaluate("""() => { const r = activeRoutine(), i = r.days.findIndex((d) => !d.rest && d.ex.length); r.next = i; r.rest = startOfDay(Date.now());
          state.history = state.history.filter((w) => punchDay(w) !== startOfDay(Date.now())); numReset(); ui.cardBack = false; save(true); ui.stack = []; tab('today'); window.scrollTo(0, 0); }""")
        pg.wait_for_timeout(800); pg.evaluate("() => document.querySelector('#hero [data-act=\"start\"]').click()"); pg.wait_for_timeout(4000)
        pg.evaluate("() => { A.minimize(); ui.stack = []; tab('today'); window.scrollTo(0, 0); }")
    def trig(pg): pg.evaluate("() => document.querySelector('#hero [data-act=\"resume\"]').click()")
    return run(b, "resume", prep, trig, 940)

def m_finish(b, grow=False):
    def prep(pg): pg.evaluate(FINSET, 12); pg.evaluate(OPEN)
    def trig(pg):
        pg.evaluate("() => document.querySelector('.sheet [data-act=\"saveWorkout\"]').click()")
    if not grow: return run(b, "finish", prep, trig, 1720)
    def prep2(pg): prep(pg); pg.wait_for_timeout(800); trig(pg); pg.wait_for_timeout(2600)
    def trig2(pg): pg.evaluate("() => document.querySelector('#finFx .ffgo').click()")
    return run(b, "finish_grow", prep2, trig2, 420)

def m_deck(b, P=None):
    def prep(pg):
        n = P or pg.evaluate("() => cardStart(19) - 1"); pg.evaluate(FINSET, n); pg.evaluate(OPEN); pg.wait_for_timeout(800)
        pg.evaluate("() => document.querySelector('.sheet [data-act=\"saveWorkout\"]').click()"); pg.wait_for_timeout(2800)
    def trig(pg): pg.evaluate("() => document.querySelector('#finFx .ffgo').click()")
    return run(b, "deck", prep, trig, 4400, lambda pg: pg.evaluate("() => { const f = document.querySelector('#finFx .kdeck'); return f ? 'n=' + f.dataset.n + ' nodes=' + f.querySelectorAll('*').length : 'no deck'; }"))

def m_rank(b):
    def prep(pg):
        pg.evaluate("""() => { window.__noFinFx = true; state.active = { id: uid(), dayId: null, name: 'Rank bench', start: Date.now() - 40 * 60000, changed: false, ex: [{ exId: 'bench', sets: [{ kg: '190', reps: '3', done: true, type: 'normal' }] }] }; saveWorkout();
          const S = { ...ui.summary, rankUps: [{ exId: 'deadlift', from: { t: 4, div: 1 }, to: { t: 4, div: 2 } }, { exId: 'bench', from: { t: 4, div: 3 }, to: { t: 5, div: 1 } }, { exId: 'squat', from: { t: 3, div: 2 }, to: { t: 3, div: 3 } }] };
          ui.summary = S; const old = document.getElementById('finFx'); const d = document.createElement('div'); d.innerHTML = finFxHtml(S); const fx = d.firstElementChild; if (old) old.replaceWith(fx); else document.body.appendChild(fx); finStart(); }""")
    def trig(pg): pg.evaluate("() => { window.__finT0 = 0; finShow([...document.querySelectorAll('#finFx .ffs')].findIndex((e) => e.dataset.k === 'ranks')); window.__mid = 'dur=' + RKU.dur() + ' rows=' + document.querySelectorAll('.ffs-ranks .rkurow').length; }")
    return run(b, "rank", prep, trig, 3440, lambda pg: pg.evaluate("() => window.__mid"))

def m_mile(b, s=52):
    MS = """(o) => { window.__noFinFx = false; const f0 = document.getElementById('finFx'); if (f0) f0.remove(); finMoStop(); state.active = null; ui.summary = null; ui.finish = null;
      const now = Date.now(), wk = weekKey(now), H = [], add = (t) => H.push({ id: 'ms' + H.length, dayId: null, name: 'Ms', start: t, end: t + 1800000, ex: [{ exId: 'bench', sets: [{ kg: 60, reps: 5 }] }] });
      for (let j = 1; j < o.s; j++) add(wk - j * 7 * DAY + 3 * DAY + 17 * 3600000);
      state.history = H.sort((a, b) => a.start - b.start); state.breaks = []; state.goal = null; state.goals = []; numReset(); syncBadges();
      beginWorkout({ name: 'Ms', dayId: null, ex: [{ exId: 'bench', sets: [{ kg: '60', reps: '5', done: true, type: 'normal' }] }] }); state.active.start = Math.max(Date.now() - 30 * 60000, wk + 60000); saveWorkout(); }"""
    def prep(pg): pg.evaluate(MS, {"s": s})
    def trig(pg): pg.evaluate("() => { window.__finT0 = 0; finShow([...document.querySelectorAll('#finFx .ffs')].findIndex((e) => e.dataset.k === 'streak')); }")
    return run(b, "mile", prep, trig, 2973, lambda pg: pg.evaluate("() => finMo ? 'dur=' + finMo.dur + ' marks=' + document.querySelectorAll('.ffsbmk').length : 'none'"))

def m_flame(b):
    def prep(pg):
        pg.evaluate("""() => { window.__noRestFull = true; ui.finish = null; beginWorkout({ name: 'Push', dayId: null, ex: [{ exId: 'bench', sets: [{ kg: '200', reps: '8', type: 'normal' }, { kg: '60', reps: '8', type: 'normal' }, { kg: '60', reps: '8', type: 'normal' }] }, { exId: 'ohp', sets: [{ kg: '40', reps: '8', type: 'normal' }] }, { exId: 'row', sets: [{ kg: '60', reps: '8', type: 'normal' }] }] });
          save(true); ui.stack = []; ui.screen = 'workout'; render(); window.scrollTo(0, 0); }""")
    def trig(pg): pg.evaluate("() => document.querySelector('[data-act=\"toggleSet\"][data-e=\"0\"][data-s=\"0\"]').click()")
    return run(b, "flame", prep, trig, 620, lambda pg: pg.evaluate("() => 'pr=' + document.querySelectorAll('.check.pr').length"))

MOMENTS = {"start": m_start, "resume": m_resume, "finish": m_finish, "finish_grow": lambda b: m_finish(b, True), "rank": m_rank, "deck": m_deck, "mile": m_mile, "flame": m_flame}
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    out = {}
    for k, f in MOMENTS.items():
        if ONLY and k not in ONLY: continue
        rs = [f(b) for _ in range(RUNS)]; rs = [r for r in rs if r.get("frames")] or rs
        rs.sort(key=lambda r: r.get("p95", 0)); r = rs[len(rs) // 2]; r["p95_runs"] = [x.get("p95") for x in rs]
        out[k] = r; print(k, json.dumps(r), flush=True)
    b.close()
if OUT: json.dump(out, open(OUT, "w"), indent=1)
