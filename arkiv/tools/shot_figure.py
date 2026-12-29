"""Render the body figure for visual checks: python3 tools/shot_figure.py OUTDIR [tag]"""
import sys, os
from playwright.sync_api import sync_playwright
OUT = sys.argv[1]; TAG = sys.argv[2] if len(sys.argv) > 2 else 'r'
os.makedirs(OUT, exist_ok=True)
URL = 'file://' + os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'index.html'))
SETUP = "() => { state = demoState(); state.settings.onboarded = true; ui.screen='profile'; ui.profTab='progress'; ui.period=90; render(); }"
with sync_playwright() as p:
    b = p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--no-sandbox'])
    errs = []
    for (w, h) in [(375, 667), (390, 844), (430, 932)]:
        ctx = b.new_context(viewport={'width': w, 'height': h}, device_scale_factor=2)
        pg = ctx.new_page(); pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
        pg.goto(URL); pg.evaluate(SETUP); pg.wait_for_timeout(300)
        pg.locator('#recovery').screenshot(path=f'{OUT}/{TAG}_rest_{w}.png', animations='disabled')
        pg.locator('#recovery [data-act="bmView"][data-v="up"]').click(); pg.wait_for_timeout(600)
        pg.locator('#recovery').screenshot(path=f'{OUT}/{TAG}_up_{w}.png', animations='disabled')
        ctx.close()
    ctx = b.new_context(viewport={'width': 900, 'height': 1000}, device_scale_factor=2)
    pg = ctx.new_page(); pg.goto(URL); pg.evaluate(SETUP); pg.wait_for_timeout(300)
    # the figure alone, large, on the card colour: rest colours (some muscles tired) and an all-idle version
    pg.evaluate("""() => { const R = recovery(); const f = (m) => (R[m].rec >= 1 ? '#4A4A4F' : mixHex('#6B5A24', '#F2C230', Math.min(1, (1 - R[m].rec) * 1.4)));
      const d = document.createElement('div'); d.id = 'figshot'; d.style = 'position:fixed;inset:0;z-index:99999;background:#1C1C1E;display:flex;gap:0;align-items:flex-start';
      d.innerHTML = '<div style="width:880px">' + bodyMapHtml(f, 'x', 'zz') + '</div>'; document.body.appendChild(d);
      d.querySelector('svg').style.maxWidth = 'none'; }""")
    pg.locator('#zz').screenshot(path=f'{OUT}/{TAG}_zoom.png', animations='disabled')
    for i, nm in enumerate(['front', 'back']):
        pg.evaluate(f"() => {{ const s = document.querySelector('#zz'); s.setAttribute('viewBox', '{i*100 + 4} 0 92 200'); s.style.width = '440px'; }}")
        pg.locator('#zz').screenshot(path=f'{OUT}/{TAG}_{nm}.png', animations='disabled')
    for nm, vb in [('head', '30 0 140 40'), ('torso', '10 30 180 80'), ('legs', '20 120 160 75')]:
        pg.evaluate(f"() => {{ const s = document.querySelector('#zz'); s.setAttribute('viewBox', '{vb}'); s.style.width = '880px'; }}")
        pg.locator('#zz').screenshot(path=f'{OUT}/{TAG}_d_{nm}.png', animations='disabled')
    pg.evaluate("""() => { document.querySelector('#figshot').innerHTML = '<div style="width:880px">' + bodyMapHtml(() => '#E6E6E3', 'x', 'zz') + '</div>'; const s = document.querySelector('#zz'); s.style.maxWidth = 'none'; }""")
    pg.locator('#zz').screenshot(path=f'{OUT}/{TAG}_white.png', animations='disabled')
    pg.evaluate("""() => { document.querySelector('#figshot').innerHTML = '<div style="width:880px">' + bodyMapHtml(() => '#4A4A4F', 'x', 'zz') + '</div>'; const s = document.querySelector('#zz'); s.style.maxWidth = 'none'; }""")
    pg.locator('#zz').screenshot(path=f'{OUT}/{TAG}_idle.png', animations='disabled')
    print('errors:', errs[:5])
    b.close()
