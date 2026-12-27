/* Layout checks for one rendered screen (or the open sheet). Loaded by tests/layout_audit.py.
   window.__layout({ insetTop, insetBottom, tap }) -> [{ k: kind, el: description, m: message }] */
(() => {
  const ROWLIKE = '.setrow,#finReplay,.kawk,.katile,.kains,.krvg,#completeProfile,.arrank,.arfrow,.krvbox,.row,.lrow,.navcard,.acard,.note,.rank-row,.rcard,.mrow2,.quest,.foldhead,.splitopen,.widget,.bcell,.exfold,.lbcardpod,.ddopt,.mitem,.ddhead,.pthumb,.metric,.lbrow,.impcard,.exnote,.cald,[data-act="exHistory"],.tabs button,.pod,.bmtag,.goalrow,.kc,.kflipin,.kclub,.kset,.tgoal,.kfan,.rcmain,.kcc,.wpull,.spirow,.spdrow, .kpst, .kpick button, .ffbadge';
  const LABELS = 'button,a,[role="button"],.chip,.btn,.daychip,.ptagi,.ptag';
  const HEADS = 'h1,h2,h3,.title,.sh,.at,.hero-day,.rank-name,.impname,.ex-name,.lname,.rh,#greeting';
  const desc = (el) => {
    if (!el || el.nodeType !== 1) return String(el);
    let s = el.tagName.toLowerCase();
    if (el.id) s += '#' + el.id;
    const c = typeof el.className === 'string' ? el.className.trim().split(/\s+/).filter((x) => x && !/^(stg|stgbox|ap|still|enter|stgon|anim)$/.test(x)).slice(0, 3) : [];
    if (c.length) s += '.' + c.join('.');
    if (el.dataset && el.dataset.act) s += `[${el.dataset.act}]`;
    const t = (el.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 40);
    return t ? `${s} "${t}"` : s;
  };
  const vis = (el) => { const r = el.getBoundingClientRect(); if (r.width < 0.5 || r.height < 0.5) return false;
    return el.checkVisibility ? el.checkVisibility({ opacityProperty: true, visibilityProperty: true }) : true; };
  const cs = (el) => getComputedStyle(el);
  const clips = (st) => st.overflowX !== 'visible' || st.overflowY !== 'visible';
  const scrolls = (st) => /auto|scroll/.test(st.overflowX) || /auto|scroll/.test(st.overflowY);
  const inFixed = (el) => { for (let e = el; e && e !== document.body; e = e.parentElement) { const p = cs(e).position; if (p === 'fixed' || p === 'sticky') return e; } return null; };
  const textNodes = (root) => { const out = []; const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT); let n;
    while ((n = w.nextNode())) { if (!n.textContent.trim()) continue; const p = n.parentElement; if (!p || p.closest('svg,style,script,.sr,[hidden]') || !vis(p)) continue; out.push(n); } return out; };
  const rectsOf = (n, a = 0, b = null) => { const r = document.createRange(); r.setStart(n, a); r.setEnd(n, b == null ? n.textContent.length : b); return [...r.getClientRects()].filter((x) => x.width > 0.5 && x.height > 0.5); };
  const clipRect = (el, x) => { let l = x.left, t = x.top, r = x.right, b = x.bottom;
    for (let e = el; e && e !== document.body; e = e.parentElement) { const st = getComputedStyle(e); if (st.overflowX === 'visible' && st.overflowY === 'visible') continue; const q = e.getBoundingClientRect();
      if (st.overflowX !== 'visible') { l = Math.max(l, q.left); r = Math.min(r, q.right); } if (st.overflowY !== 'visible') { t = Math.max(t, q.top); b = Math.min(b, q.bottom); } }
    return r - l > 0.5 && b - t > 0.5 ? { left: l, top: t, right: r, bottom: b } : null; };
  const OVERLAY = '.menu,.pmenu,.streaktip,.popshade,.toast';
  const lines = (rs) => { const tops = []; rs.forEach((x) => { if (!tops.some((t) => Math.abs(t - x.top) < 4)) tops.push(x.top); }); return tops.length; };

  window.__layout = async (o = {}) => {
    const out = []; const add = (k, el, m) => out.push({ k, el: typeof el === 'string' ? el : desc(el), m: m || '' });
    const W = document.documentElement.clientWidth, H = innerHeight;
    const sheet = document.querySelector('#modal .backdrop:not(.closing) .sheet');
    const root = sheet || document.getElementById('app');
    const els = [root, ...root.querySelectorAll('*')].filter((el) => !(el instanceof SVGElement) || el.tagName === 'svg');
    const shown = els.filter(vis);
    window.scrollTo(0, 0); if (sheet) sheet.scrollTop = 0;

    // 1. the page never scrolls sideways
    if (document.documentElement.scrollWidth > W + 0.5) add('page-hscroll', 'html', `${document.documentElement.scrollWidth} > ${W}`);

    // 2. nothing pokes out past the screen edge (unless an ancestor clips or scrolls it)
    for (const el of shown) {
      const r = el.getBoundingClientRect(); if (r.right <= W + 0.5 && r.left >= -0.5) continue;
      let clipped = false; for (let e = el.parentElement; e && e !== document.body; e = e.parentElement) { const st = cs(e); if (clips(st)) { const q = e.getBoundingClientRect(); if (q.right <= W + 0.5 && q.left >= -0.5) { clipped = true; break; } } }
      if (!clipped && !(el.parentElement && shown.includes(el.parentElement) && (() => { const q = el.parentElement.getBoundingClientRect(); return q.right > W + 0.5 || q.left < -0.5; })())) add('past-edge', el, `left ${r.left.toFixed(1)} right ${r.right.toFixed(1)} of ${W}`);
    }

    // 3. text that leaves its own pill, chip, card or field (the nearest box with a background or a border)
    const boxOf = (el) => { for (let e = el; e && !e.matches('main,body,#app,.sheet,.screen'); e = e.parentElement) { const st = cs(e); if (st.backgroundColor !== 'rgba(0, 0, 0, 0)' || st.backgroundImage !== 'none' || parseFloat(st.borderLeftWidth) > 0 || parseFloat(st.borderTopWidth) > 0 && parseFloat(st.borderBottomWidth) > 0) return e; } return null; };
    // 4. text: clipped without an ellipsis, words cut in two, button labels on two lines, text under 11 px, text on text
    const tn = textNodes(root); const trects = [];
    for (const n of tn) {
      const p = n.parentElement, rs = rectsOf(n); if (!rs.length) continue;
      if (p.closest('.vh')) continue; // text only for screen readers is hidden on purpose
      const fs = parseFloat(cs(p).fontSize); if (fs < 11) add('small-text', p, fs + 'px');
      // clipped by the nearest ancestor that clips
      for (let e = p; e && e !== document.body; e = e.parentElement) {
        const st = cs(e); if (!clips(st)) continue;
        if (scrolls(st)) break;
        const q = e.getBoundingClientRect(), bl = parseFloat(st.borderLeftWidth) || 0, bt = parseFloat(st.borderTopWidth) || 0;
        const box = { l: q.left + bl, t: q.top + bt, r: q.left + bl + e.clientWidth, b: q.top + bt + e.clientHeight };
        const out_ = rs.some((x) => x.right > box.r + 1 || x.left < box.l - 1 || (st.overflowY !== 'visible' && (x.bottom > box.b + 2 || x.top < box.t - 2)));
        if (out_) {
          let ell = false; for (let f = p; f && f !== e.parentElement; f = f.parentElement) { const s2 = cs(f); if (s2.textOverflow === 'ellipsis' || (s2.webkitLineClamp && s2.webkitLineClamp !== 'none')) ell = true; }
          if (ell) add('ellipsis', p, '“' + n.textContent.trim().slice(0, 60) + '”');
          else if (!e.matches('.cu.counting,.dg,.barfig,.banner,.avatar,.cropbox')) add('text-clipped', p, `by ${desc(e).slice(0, 50)}`);
        }
        break;
      }
      // words cut in two
      const re = /[^\s\-–—/·]{2,}/g; let m;
      while ((m = re.exec(n.textContent))) { if (m[0].length > 20) continue; /* a run with no break in it (a pasted name) has to break somewhere */ const wr = rectsOf(n, m.index, m.index + m[0].length); if (wr.length > 1 && lines(wr) > 1) add(p.closest(HEADS + ',' + LABELS) ? 'midword' : 'midword-text', p, m[0]); }
      // button label on two lines
      const b = p.closest(LABELS); if (b && !p.closest(ROWLIKE) && lines(rs) > 1) add('btn-wrap', b, `${lines(rs)} lines`);
      // for overlap, a glyph box taller than its line (line-height 1 on big numbers) counts only as tall as the line
      const lh = parseFloat(cs(p).lineHeight); const trim = (x) => { if (!(lh > 0) || x.height <= lh) return x; const d = (x.height - lh) / 2; return { left: x.left, right: x.right, top: x.top + d, bottom: x.bottom - d }; };
      if (!inFixed(p) && !p.closest(OVERLAY)) rs.forEach((x) => { const v = clipRect(p, trim(x)); if (v) trects.push([n, v]); });
      // text leaves its box
      const bx = boxOf(p); if (bx && !bx.matches('.banner,.barfig,.bmwrap') && !/text/.test(cs(bx).webkitBackgroundClip || cs(bx).backgroundClip)) { const q = bx.getBoundingClientRect();
        if (rs.map((x) => clipRect(p, x)).filter(Boolean).some((x) => x.right > q.right + 1 || x.left < q.left - 1 || x.bottom > q.bottom + 2 || x.top < q.top - 2)) add('text-outside', p, `of ${desc(bx).slice(0, 50)}`); }
    }
    // svg text size as drawn
    root.querySelectorAll('svg text').forEach((t) => { if (!vis(t)) return; const m = t.getScreenCTM(); const fs = parseFloat(cs(t).fontSize) * (m ? Math.hypot(m.a, m.b) : 1); if (fs < 10.5) add('small-svg-text', t.closest('svg'), `"${t.textContent.trim().slice(0, 20)}" ${fs.toFixed(1)}px`); });
    root.querySelectorAll('svg text').forEach((t) => { if (!vis(t) || inFixed(t) || t.closest(OVERLAY)) return; const r = clipRect(t, t.getBoundingClientRect()); if (r) trects.push([t, r]); });
    for (let i = 0; i < trects.length; i++) for (let j = i + 1; j < trects.length; j++) {
      const [a, x] = trects[i], [b, y] = trects[j]; if (a === b) continue;
      const w = Math.min(x.right, y.right) - Math.max(x.left, y.left), h = Math.min(x.bottom, y.bottom) - Math.max(x.top, y.top);
      if (w > 2 && h > 3) { const ea = a.nodeType === 1 ? a : a.parentElement, eb = b.nodeType === 1 ? b : b.parentElement; add('text-overlap', ea, `with ${desc(eb).slice(0, 60)}`); }
    }

    // 5. side padding: top-level blocks start at 0 (full bleed) or 20 px; in a sheet at its 20 px inset
    const app = sheet || document.getElementById('app'); const ar0 = app.getBoundingClientRect(); const ar = { left: ar0.left + app.clientLeft, right: ar0.left + app.clientLeft + app.clientWidth, width: app.clientWidth };
    const main = sheet || root.querySelector('main') || root;
    const mr = main.getBoundingClientRect();
    const lvl = (box, depth) => [...box.children].forEach((c) => {
      if (!vis(c) || inFixed(c) && inFixed(c) !== inFixed(box)) return; const st = cs(c); if (st.position === 'absolute' || st.position === 'fixed') return;
      const r = c.getBoundingClientRect(), L = r.left - ar.left, R = ar.right - r.right;
      const okL = [0, 20].some((v) => Math.abs(L - v) < 0.6), okR = [0, 20].some((v) => Math.abs(R - v) < 0.6);
      const bs = cs(box); const col = bs.display === 'block' || (bs.display === 'flex' && bs.flexDirection === 'column') || (bs.display === 'grid' && bs.gridTemplateColumns.split(' ').length === 1);
      if (!col) return;
      const centred = (Math.abs(L - R) < 1.5 && r.width < ar.width - 41) || /center/.test(st.alignSelf) || (bs.alignItems === 'center' && /auto|normal/.test(st.alignSelf));
      if (!okL && !centred && !/^inline/.test(st.display)) add('edge', c, `left ${L.toFixed(1)}`);
      const plain = (s) => s.paddingLeft === '0px' && s.borderLeftWidth === '0px' && (s.backgroundColor === 'rgba(0, 0, 0, 0)' || s.backgroundColor === 'transparent') && s.backgroundImage === 'none';
      if (depth < 2 && plain(st) && /^(SECTION|HEADER|DIV|FORM)$/.test(c.tagName)) lvl(c, depth + 1);
    });
    if (main.tagName === 'MAIN' || sheet) lvl(main, 0);

    // 6. the last thing on the screen scrolls clear of the tab bar, the mini bar, the floating pill and the home indicator
    if (!sheet) {
      const se = document.scrollingElement; window.scrollTo(0, se.scrollHeight); await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
      let bottom = 0, last = null;
      root.querySelectorAll('main *').forEach((el) => { if (!vis(el) || inFixed(el) || el.closest('.popshade,.menu,.pmenu')) return; const r = el.getBoundingClientRect(); if (r.bottom > bottom && (el.children.length === 0 || [...el.childNodes].some((c) => c.nodeType === 3 && c.textContent.trim()))) { bottom = r.bottom; last = el; } });
      let top = H - (o.insetBottom || 0); let by = 'home indicator';
      document.querySelectorAll('nav.tabs,#minibar:not([hidden]),#restbar.show,.ppwrap:not(.off)').forEach((f) => { if (!vis(f)) return; const r = f.getBoundingClientRect(); if (r.top < top) { top = r.top; by = desc(f).slice(0, 30); } });
      if (last && bottom > top - 8) add('covered-bottom', last, `bottom ${bottom.toFixed(0)} vs ${by} at ${top.toFixed(0)}`);
      window.scrollTo(0, 0);
    } else {
      const last = [...sheet.children].filter(vis).pop(); sheet.scrollTop = sheet.scrollHeight;
      const r = last && last.getBoundingClientRect(), s = sheet.getBoundingClientRect();
      if (r && r.bottom > s.bottom - (o.insetBottom || 0) - 8) add('covered-bottom', last, `sheet bottom ${r.bottom.toFixed(0)} vs ${(s.bottom - (o.insetBottom || 0)).toFixed(0)}`);
      sheet.scrollTop = 0;
    }
    // the first thing clears the status bar
    if (!sheet && o.insetTop) { const f = [...(root.querySelector('main') || root).children].find((c) => vis(c) && !c.matches('.banner,.ppwrap,.popshade,.wk-top') && !(c.firstElementChild && c.firstElementChild.matches('.banner'))); if (f) { const r = f.getBoundingClientRect(); if (r.top < o.insetTop + 4) add('under-status-bar', f, `top ${r.top.toFixed(0)} < ${o.insetTop}`); } }

    // 7. tap targets: at least 40 × 40 where a finger lands (the element, or the pseudo-element that widens it)
    if (o.tap !== false) {
      const menu = [...root.querySelectorAll('.menu,.pmenu')].find(vis); // a menu is open: only its items can be tapped
      const targets = shown.filter((el) => el.matches('button,a[href],[role="button"],select,input:not([type="hidden"]),textarea') && !el.matches('.popshade,.backdrop,.sheet') && !el.closest('svg') && (!menu || menu.contains(el)));
      for (const el of targets) {
        el.scrollIntoView({ block: 'center', inline: 'nearest' });
        const r = el.getBoundingClientRect(); if (r.width >= 39.5 && r.height >= 39.5) continue;
        const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
        const hit = (x, y) => { if (x < 0 || y < 0 || x > W - 1 || y > H - 1) return true; const h = document.elementFromPoint(x, y); return !!h && (h === el || el.contains(h)); };
        // how far a tap still lands on it, from the centre outwards in each direction (an invisible ::before counts)
        const reach = (dx, dy) => { let d = 0; while (d < 32 && hit(cx + dx * (d + 1), cy + dy * (d + 1))) d++; return d; };
        const spanW = r.width >= 39.5 ? 99 : reach(-1, 0) + reach(1, 0) + 1, spanH = r.height >= 39.5 ? 99 : reach(0, -1) + reach(0, 1) + 1;
        if (spanW < 39 || spanH < 39) add('tap', el, `${r.width.toFixed(0)}×${r.height.toFixed(0)}, reach ${spanW === 99 ? r.width.toFixed(0) : spanW}×${spanH === 99 ? r.height.toFixed(0) : spanH}`);
      }
      window.scrollTo(0, 0); if (sheet) sheet.scrollTop = 0;
    }
    // one finding per element and kind
    const seen = new Set(); return out.filter((f) => { const k = f.k + '|' + f.el + '|' + (f.k === 'midword' || f.k === 'midword-text' ? f.m : ''); if (seen.has(k)) return false; seen.add(k); return true; });
  };
})();
