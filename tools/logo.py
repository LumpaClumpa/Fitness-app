"""Draws the KAJZEN Training Club logo: the app icons and the paths of the intro in index.html.

Run: python3 tools/logo.py .            writes icons/*.png and puts the mark into the intro of index.html
Needs fontTools, Playwright + Chromium and the font Inter Display Black (the letters are saved as paths, so the app needs no font).
"""
import random
import re
import sys
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.boundsPen import BoundsPen
from fontTools.ttLib import TTFont

FONT = "/usr/share/fonts/opentype/inter/InterDisplay-Black.otf"
BIG, SMALL = "KAJZEN", "TRAINING CLUB"
TRACK_BIG, TRACK_SMALL = 0, 450        # letter spacing in font units; tighter than 0 and K, A and J touch
CAP = 1490                             # height of a capital letter in font units

font = TTFont(FONT)
glyphs, cmap, widths = font.getGlyphSet(), font.getBestCmap(), font["hmtx"]


def line(text, width, track):
    """The letters of one line, set so the ink is exactly `width` wide: [(x, path)], scale."""
    pos, x, lo, hi = [], 0, None, 0
    for ch in text:
        g = cmap[ord(ch)]
        b = BoundsPen(glyphs); glyphs[g].draw(b)
        if b.bounds:
            lo = x + b.bounds[0] if lo is None else lo
            hi = x + b.bounds[2]
            p = SVGPathPen(glyphs); glyphs[g].draw(p)
            pos.append((x, p.getCommands()))
        x += widths[g][0] + track
    s = width / (hi - lo)
    return [((px - lo) * s, d) for px, d in pos], s


def mark(width, small_share, gap):
    """Both lines as (big, small, height). gap is the space between them, as a share of the big letters' height."""
    big, bs = line(BIG, width, TRACK_BIG)
    small, ss = line(SMALL, width * small_share, TRACK_SMALL)
    bh, sh = CAP * bs, CAP * ss
    left = width * (1 - small_share) / 2
    height = bh + gap * bh + sh
    path = lambda x, y, s, d: f'<path transform="translate({x:.1f} {y:.1f}) scale({s:.5f} -{s:.5f})" d="{d}"/>'
    return ([path(x, bh, bs, d) for x, d in big], [path(left + x, height, ss, d) for x, d in small], bh, height)


def icon(size, share):
    big, small, _, h = mark(1000, 0.80, 0.42)
    k = size * share / 1000
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}"><rect width="100%" height="100%" fill="#000"/>'
            f'<g fill="#fff" transform="translate({size * (1 - share) / 2:.2f} {(size - h * k) / 2:.2f}) scale({k:.5f})">{"".join(big + small)}</g></svg>')


def intro():
    big, small, bh, h = mark(1000, 0.80, 0.55)
    floor = bh + 20
    rnd = random.Random(7)
    dust = "".join(
        f'<circle class="spl-d" cx="{int(40 + i * 920 / 35 + rnd.uniform(-12, 12))}" cy="{floor:.0f}" r="{rnd.uniform(6, 14):.1f}" '
        f'style="--dx:{rnd.randint(-190, 190)}px;--dy:{-rnd.randint(55, 260)}px;--t:{rnd.uniform(0, .08):.2f}s"/>' for i in range(36))
    wrap = lambda cls, ps: "".join(f'<g class="{cls}" style="--i:{i}">{p}</g>' for i, p in enumerate(ps))
    return (f'<svg class="spl-mark" viewBox="0 0 1000 {h:.0f}" aria-hidden="true"><clipPath id="splClip"><rect x="-20" y="-60" width="1040" height="{floor + 60:.1f}"/></clipPath>'
            f'<rect class="spl-floor" x="0" y="{floor:.0f}" width="1000" height="8" rx="4"/><g class="spl-big" clip-path="url(#splClip)">{wrap("spl-l", big)}</g>'
            f'<g class="spl-dust">{dust}</g><g class="spl-small">{wrap("spl-s", small)}</g></svg>')


def main(root):
    from playwright.sync_api import sync_playwright
    from PIL import Image
    icons = {"icon-512.png": (512, .78), "icon-192.png": (192, .78), "apple-touch-icon.png": (180, .78), "icon-maskable-512.png": (512, .62)}
    with sync_playwright() as p:
        b = p.chromium.launch()
        for name, (size, share) in icons.items():
            pg = b.new_page(viewport={"width": size, "height": size})
            pg.set_content(f'<body style="margin:0">{icon(size, share)}</body>')
            out = root / "icons" / name
            pg.screenshot(path=str(out)); Image.open(out).convert("RGB").save(out)
        b.close()
    f = root / "index.html"; html = f.read_text(encoding="utf8")
    html, n = re.subn(r'<svg class="spl-mark".*?</svg>', lambda m: intro(), html, count=1, flags=re.S)
    assert n == 1, "the intro's mark was not found in index.html"
    f.write_text(html, encoding="utf8")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "."))
