"""Contrast audit: every screen and sheet of the layout audit, in dark and in light mode, measures each piece of text
against what is actually behind it and lists any that is too faint to read.
  python3 tests/contrast_audit.py [OUT_DIR] [--scenes a,b]
Rule (WCAG AA): 4.5:1 for normal text, 3:1 for large text (24 px, or 18.7 px bold). Text on photos is skipped.
Uses the scenes of tests/layout_audit.py, so a new screen added there is checked here too."""
import json, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
args = sys.argv[1:]
OUT = args[0] if args and not args[0].startswith("--") else "/tmp/contrast-audit"
ONLY = None
if "--scenes" in args: ONLY = set(args[args.index("--scenes") + 1].split(","))

# borrow the scenes, the reset and the helpers from the layout audit (everything above its run())
src = open(os.path.join(ROOT, "tests", "layout_audit.py"), encoding="utf-8").read()
ns = {"__file__": os.path.join(ROOT, "tests", "layout_audit.py"), "__name__": "layout_audit_scenes"}
sys.argv = [sys.argv[0], OUT]
exec(compile(src.split("\ndef run():")[0], "layout_audit.py", "exec"), ns)
S, RESET, HELP, URL, with_insets = ns["S"], ns["RESET"], ns["HELP"], ns["URL"], ns["with_insets"]
from playwright.sync_api import sync_playwright

MEASURE = r"""
() => {
  const parse = (c) => { const m = c && c.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[\s,\/]+/).filter(Boolean).map(Number); return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1]; };
  const lin = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
  const lum = (c) => 0.2126 * lin(c[0]) + 0.7152 * lin(c[1]) + 0.0722 * lin(c[2]);
  const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  const over = (top, bot) => [0, 1, 2].map((i) => top[i] * top[3] + bot[i] * (1 - top[3])).concat(1);
  const hex = (c) => '#' + c.slice(0, 3).map((v) => Math.round(v).toString(16).padStart(2, '0')).join('');
  const gradStops = (img) => (img.match(/rgba?\([^)]+\)/g) || []).map(parse).filter(Boolean);
  function behind(el) { // the colour under el: every background from the page down, painted in order
    const chain = []; for (let e = el; e && e.nodeType === 1; e = e.parentElement) chain.push(e);
    let bg = parse(getComputedStyle(document.documentElement).backgroundColor); if (!bg || bg[3] === 0) bg = [255, 255, 255, 1];
    let worst = null;
    for (const e of chain.reverse()) {
      const cs = getComputedStyle(e);
      if (e.tagName === 'IMG' || /url\(/.test(cs.backgroundImage)) return { photo: true };
      const c = parse(cs.backgroundColor); if (c && c[3] > 0) { bg = over(c, bg); worst = worst && c[3] < 1 ? worst.map((w) => over(c, w)) : null; } // an opaque fill hides the gradients under it
      if (cs.backgroundImage && cs.backgroundImage !== 'none') {
        // B2 (0.79): a panel is several layers. The rim is a border-box layer under padding-box layers, so text never sits on it:
        // paint only the layers under the text, bottom first; the top layer's stops are the alternatives
        const layers = cs.backgroundImage.split(/,\s*(?=(?:linear|radial|conic|repeating-[a-z]+)-gradient\()/), clips = cs.backgroundClip.split(/,\s*/);
        let use = layers.map((l, i) => ({ l, clip: clips[i % clips.length] || 'border-box' }));
        if (use.some((x) => x.clip !== 'border-box')) use = use.filter((x) => x.clip !== 'border-box');
        let cols = null;
        for (const x of use.reverse()) { const g = gradStops(x.l); if (!g.length) continue; cols = g.map((s0) => over(s0, bg)); bg = cols[0]; }
        if (cols) worst = cols;
      }
    }
    return { bg, alts: worst };
  }
  function opac(el) { let o = 1; for (let e = el; e && e.nodeType === 1; e = e.parentElement) o *= parseFloat(getComputedStyle(e).opacity); return o; }
  function shown(el) {
    const r = el.getBoundingClientRect(); if (r.width < 2 || r.height < 2) return false;
    const cs = getComputedStyle(el); if (cs.visibility !== 'visible' || cs.display === 'none') return false;
    if (el.closest('[inert]') || el.closest('.sidewrap:not(.open)')) return false;
    if (r.bottom < 0 || r.top > innerHeight * 3) return false;
    return opac(el) > 0.05;
  }
  const out = [];
  const name = (el) => (el.id ? '#' + el.id : '') + (el.className && typeof el.className === 'string' ? '.' + el.className.trim().split(/\s+/).slice(0, 2).join('.') : '') || el.tagName.toLowerCase();
  const consider = (el, text, color, sizeEl) => {
    const cs = getComputedStyle(sizeEl); const fs = parseFloat(cs.fontSize); const bold = parseInt(cs.fontWeight) >= 700;
    const need = fs >= 24 || (fs >= 18.66 && bold) ? 3 : 4.5;
    const b = behind(el); if (b.photo) return;
    const fg = color.slice(); fg[3] = (fg[3] ?? 1) * opac(el);
    const bgs = b.alts || [b.bg];
    let worst = 99, wb = null, wf = null;
    for (const bg of bgs) { const f = over(fg, bg); const r = ratio(f, bg); if (r < worst) { worst = r; wb = bg; wf = f; } }
    if (worst < need) out.push({ el: name(el), text: text.slice(0, 40), ratio: +worst.toFixed(2), need, fg: hex(wf), bg: hex(wb), fs, disabled: !!el.closest(':disabled,[aria-disabled="true"]') });
  };
  document.querySelectorAll('body *').forEach((el) => {
    if (el.closest('svg') && el.tagName.toLowerCase() !== 'text') return;
    if (['SCRIPT', 'STYLE'].includes(el.tagName)) return;
    if (el.tagName.toLowerCase() === 'text') { // SVG text: against the shape it sits on, else the page
      if (!shown(el)) return;
      const svgEl = el.ownerSVGElement; const tb = el.getBBox ? el.getBBox() : null;
      let base = null;
      if (svgEl && tb) svgEl.querySelectorAll('rect,circle,polygon,path,ellipse').forEach((sh) => {
        if (sh.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_PRECEDING) return; // only shapes drawn before the text
        let f = getComputedStyle(sh).fill; const u = f.match(/url\("?#([^")]+)"?\)/);
        if (u) { const gr = document.getElementById(u[1]); const st = gr && gr.querySelector('stop'); f = st ? getComputedStyle(st).stopColor : ''; } // a gradient: its first colour
        const c = parse(f); if (!c || c[3] === 0) return;
        let bb; try { bb = sh.getBBox(); } catch (e) { return; }
        if (bb.x <= tb.x + 1 && bb.y <= tb.y + 1 && bb.x + bb.width >= tb.x + tb.width - 1 && bb.y + bb.height >= tb.y + tb.height - 1) base = c.concat().slice(0, 3).concat(c[3] * parseFloat(getComputedStyle(sh).fillOpacity || 1));
      });
      const fill = parse(getComputedStyle(el).fill); if (!fill || !el.textContent.trim()) return;
      fill[3] *= parseFloat(getComputedStyle(el).fillOpacity || 1);
      const fsz = parseFloat(el.getAttribute('font-size') || getComputedStyle(el).fontSize) * (svgEl.getBoundingClientRect().width / (svgEl.viewBox.baseVal && svgEl.viewBox.baseVal.width || svgEl.getBoundingClientRect().width));
      const b = behind(svgEl); if (b.photo) return;
      const bg = base ? over(base, b.bg) : b.bg; const fg = over([...fill.slice(0, 3), fill[3] * opac(svgEl)], bg);
      const need = fsz >= 24 ? 3 : 4.5; const r = ratio(fg, bg);
      if (r < need) out.push({ el: 'svg text', text: el.textContent.trim().slice(0, 40), ratio: +r.toFixed(2), need, fg: hex(fg), bg: hex(bg), fs: +fsz.toFixed(1) });
      return;
    }
    if (el.matches('input:not([type=checkbox]):not([type=radio]):not([type=range]):not([type=file]),textarea') && el.value && shown(el)) { consider(el, el.value, parse(getComputedStyle(el).color), el); return; }
    const own = [...el.childNodes].filter((n) => n.nodeType === 3 && n.textContent.trim()).map((n) => n.textContent.trim()).join(' ');
    if (!own || !shown(el)) return;
    consider(el, own, parse(getComputedStyle(el).color), el);
  });
  return out;
}
"""

def run():
    os.makedirs(OUT, exist_ok=True)
    res = {}
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        for theme in ("dark", "light"):
            ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1)
            ctx.add_init_script("window.__LOEFT_NOSPLASH = true")
            page = ctx.new_page()
            body = with_insets(47, 34)
            page.route("**/index.html", lambda route: route.fulfill(status=200, content_type="text/html; charset=utf-8", body=body))
            page.emulate_media(reduced_motion="reduce")
            page.goto(URL); page.evaluate("localStorage.clear(); sessionStorage.clear()"); page.reload()
            page.evaluate("() => { window.__lang = 'en'; window.__ui0 = JSON.stringify(ui); window.save = () => {}; }")
            for name, js in S:
                if ONLY and name not in ONLY: continue
                try:
                    page.evaluate(f"async () => {{ {RESET} {HELP} state.settings.theme = '{theme}'; applyTheme(); {js} }}")
                except Exception as e:
                    print(f"[{theme}] {name}: setup error {str(e)[:120]}"); continue
                page.wait_for_timeout(150)
                page.evaluate(f"() => {{ state.settings.theme = '{theme}'; applyTheme(); }}")
                for f in page.evaluate(MEASURE):
                    key = (f["el"], f["text"], f["fg"], f["bg"])
                    res.setdefault(key, {"f": f, "where": set()})["where"].add(f"{theme}:{name}")
            ctx.close()
        b.close()
    rows = sorted(res.values(), key=lambda r: r["f"]["ratio"])
    json.dump([{**r["f"], "where": sorted(r["where"])} for r in rows], open(f"{OUT}/contrast.json", "w"), indent=1, ensure_ascii=False)
    for r in rows:
        f = r["f"]; w = sorted(r["where"])
        print(f"{f['ratio']:5.2f}/{f['need']}  {f['fg']} on {f['bg']}  {f['fs']:.0f}px  {f['el'][:40]:40}  “{f['text']}”{'  (disabled)' if f.get('disabled') else ''}  @ {', '.join(w[:4])}{' …+' + str(len(w) - 4) if len(w) > 4 else ''}")
    print(f"\n{len(rows)} faint texts")

if __name__ == "__main__":
    run()
