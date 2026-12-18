"""Generates the anatomical body figure (front and back) used by bodyMapHtml() in index.html.

Run:  python3 tools/body_figure.py            (rewrites the block between BODY-DATA markers in index.html)
Needs: shapely (pip install shapely) for the silhouette and for keeping fibre lines inside their muscle.

Every shape is drawn for the figure's half on the viewer's left (x <= 50) and mirrored at x = 50,
unless it is marked whole (head, neck, midline fascia), which is drawn once.
Kinds: a muscle group name (tappable, coloured by the caller), '' plain muscle, 't' tendon or fascia,
's' skin or bone (head, hands, feet, kneecaps), 'h' hair, 'd' dark detail lines (eyes, finger gaps).
"""
import math, os, re, sys
from shapely.geometry import Polygon, LineString, MultiPolygon
from shapely.ops import unary_union
from shapely import affinity

K = 0.36  # handle length as a share of the segment


def sub(a, b): return (a[0] - b[0], a[1] - b[1])
def add(a, b): return (a[0] + b[0], a[1] + b[1])
def mul(a, k): return (a[0] * k, a[1] * k)
def dist(a, b): return math.hypot(a[0] - b[0], a[1] - b[1])
def unit(v):
    l = math.hypot(v[0], v[1]) or 1.0
    return (v[0] / l, v[1] / l)
def lerp(a, b, t): return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def norm_pts(pts):
    out, corners = [], set()
    for i, p in enumerate(pts):
        out.append((float(p[0]), float(p[1])))
        if len(p) > 2: corners.add(i)
    return out, corners


def spline(pts, closed):
    """Smooth curve through the points; a point given as (x, y, 'c') is a sharp corner. Returns cubic segments."""
    pts, corners = norm_pts(pts)
    n = len(pts)
    tin, tout = [None] * n, [None] * n
    for i in range(n):
        prv = pts[i - 1] if (closed or i > 0) else None
        nxt = pts[(i + 1) % n] if (closed or i < n - 1) else None
        if prv is None: tin[i] = tout[i] = unit(sub(nxt, pts[i]))
        elif nxt is None: tin[i] = tout[i] = unit(sub(pts[i], prv))
        elif i in corners: tin[i], tout[i] = unit(sub(pts[i], prv)), unit(sub(nxt, pts[i]))
        else: tin[i] = tout[i] = unit(sub(nxt, prv))
    segs = []
    for i in range(n if closed else n - 1):
        a, b = pts[i], pts[(i + 1) % n]
        L = dist(a, b)
        segs.append((a, add(a, mul(tout[i], L * K)), sub(b, mul(tin[(i + 1) % n], L * K)), b))
    return segs


def bez(s, t):
    a, b, c, d = s; u = 1 - t
    return (u * u * u * a[0] + 3 * u * u * t * b[0] + 3 * u * t * t * c[0] + t * t * t * d[0],
            u * u * u * a[1] + 3 * u * u * t * b[1] + 3 * u * t * t * c[1] + t * t * t * d[1])


def sample(segs, per=10):
    out = [segs[0][0]]
    for s in segs:
        for j in range(1, per + 1): out.append(bez(s, j / per))
    return out


def resample(poly, n):
    """n points evenly spaced along an open polyline."""
    cum = [0.0]
    for i in range(1, len(poly)): cum.append(cum[-1] + dist(poly[i - 1], poly[i]))
    tot = cum[-1] or 1.0
    out, j = [], 0
    for k in range(n):
        d = tot * k / (n - 1)
        while j < len(cum) - 2 and cum[j + 1] < d: j += 1
        seg = (cum[j + 1] - cum[j]) or 1.0
        out.append(lerp(poly[j], poly[j + 1], (d - cum[j]) / seg))
    return out


def rev(segs): return [(d, c, b, a) for (a, b, c, d) in reversed(segs)]


class Shape:
    def __init__(self, kind, segs, whole=False, fib=None, closed=True, name=''):
        self.kind, self.segs, self.whole, self.closed, self.name = kind, segs, whole, closed, name
        self.fib = fib or []  # list of polylines
        self.fibspec = None

    def poly(self):
        return Polygon(sample(self.segs, 8)).buffer(0)


def blob(kind, pts, whole=False, name=''):
    return Shape(kind, spline(pts, True), whole, name=name)


def line(kind, pts, whole=False):
    s = Shape(kind, spline(pts, False), whole, closed=False)
    return s


def strip(kind, A, B, r0=0.4, r1=0.4, fib=None, whole=False, name=''):
    """A muscle between two borders running from origin to insertion. Fibres run between them."""
    sa, sb = spline(A, False), spline(B, False)
    segs = list(sa)
    a1, b1 = sa[-1][3], sb[-1][3]
    if dist(a1, b1) > 0.05:
        ta, tb = unit(sub(sa[-1][3], sa[-1][2])), unit(sub(sb[-1][3], sb[-1][2]))
        d = dist(a1, b1)
        segs.append((a1, add(a1, mul(ta, r1 * d)), add(b1, mul(tb, r1 * d)), b1))
    segs += rev(sb)
    a0, b0 = sa[0][0], sb[0][0]
    if dist(a0, b0) > 0.05:
        ta, tb = unit(sub(sa[0][1], sa[0][0])), unit(sub(sb[0][1], sb[0][0]))
        d = dist(a0, b0)
        segs.append((b0, sub(b0, mul(tb, r0 * d)), sub(a0, mul(ta, r0 * d)), a0))
    s = Shape(kind, segs, whole, name=name)
    s.guides = (sample(sa, 12), sample(sb, 12))
    if fib is not None: s.fibspec = ('lerp', fib)
    return s


def fib_lerp(A, B, n, t0=0.0, t1=1.0, K_=14):
    a, b = resample(A, 40), resample(B, 40)
    out = []
    for i in range(n):
        s = (i + 1) / (n + 1)
        line_ = [lerp(a[k], b[k], s) for k in range(40)]
        line_ = resample(line_, K_)
        lo, hi = int(round(t0 * (K_ - 1))), int(round(t1 * (K_ - 1)))
        out.append(line_[lo:hi + 1])
    return out


def fib_hatch(poly, angle, spacing, bend=0.0):
    """Parallel fibre lines at angle (degrees, 0 = along +x, 90 = down)."""
    c = poly.centroid
    a = math.radians(angle)
    u = (math.cos(a), math.sin(a)); nrm = (-u[1], u[0])
    minx, miny, maxx, maxy = poly.bounds
    R = math.hypot(maxx - minx, maxy - miny)
    out = []
    k = -R
    while k <= R:
        o = (c.x + nrm[0] * k, c.y + nrm[1] * k)
        pts = []
        for j in range(25):
            t = -R + 2 * R * j / 24
            off = bend * (1 - (t / R) ** 2) * R * 0.15
            pts.append((o[0] + u[0] * t + nrm[0] * off, o[1] + u[1] * t + nrm[1] * off))
        out.append(pts)
        k += spacing
    return out


def fib_pennate(A, B, n, back=0.12):
    """Feather fibres: from a centre line out and down to both borders (rectus femoris)."""
    a, b = resample(A, 60), resample(B, 60)
    c = [lerp(a[k], b[k], 0.5) for k in range(60)]
    out = []
    for i in range(n):
        k = int(3 + (60 - 10) * i / max(1, n - 1))
        k2 = min(59, k + int(back * 60))
        out.append([c[k], a[k2]]); out.append([c[k], b[k2]])
    out.append(c[4:56])
    return out


def clip_fibres(shape, lines, inset=0.32):
    P = shape.poly().buffer(-inset)
    if P.is_empty: return []
    res = []
    for l in lines:
        if len(l) < 2: continue
        g = LineString(l).intersection(P)
        geoms = getattr(g, 'geoms', [g])
        for h in geoms:
            if h.geom_type == 'LineString' and h.length > 0.6:
                res.append(list(h.simplify(0.04).coords))
    return res


# ---------- output: compact relative path data, in tenths so rounding never drifts ----------
def T(v): return int(round(v * 10))


def num(t):
    """A value in tenths as short SVG text: 12 -> 1.2, -5 -> -.5, 30 -> 3."""
    neg, t = t < 0, abs(t)
    s = str(t // 10) if t % 10 == 0 else ('%d.%d' % (t // 10, t % 10)).lstrip('0') if t < 10 else '%d.%d' % (t // 10, t % 10)
    return ('-' if neg else '') + s


def nums(ts):
    """Join numbers the way SVG allows: no space before a minus, or before '.5' when the last number already has a point."""
    out, last = '', ''
    for t in ts:
        v = num(t)
        if out and not v.startswith('-') and not (v.startswith('.') and '.' in last): out += ' '
        out += v; last = v
    return out


def path_d(shape):
    segs = shape.segs
    cx, cy = T(segs[0][0][0]), T(segs[0][0][1])
    d = 'M' + nums([cx, cy])
    for (a, b, c, e) in segs:
        ex, ey = T(e[0]) - cx, T(e[1]) - cy
        if dist(a, b) < 0.06 and dist(c, e) < 0.06:
            d += 'l' + nums([ex, ey])
        else:
            d += 'c' + nums([T(b[0]) - cx, T(b[1]) - cy, T(c[0]) - cx, T(c[1]) - cy, ex, ey])
        cx, cy = cx + ex, cy + ey
    return d + ('z' if shape.closed else '')


def poly_d(lines):
    out = ''
    for l in lines:
        cx, cy = T(l[0][0]), T(l[0][1])
        out += 'M' + nums([cx, cy]) + 'l'
        ds = []
        for p in l[1:]:
            dx, dy = T(p[0]) - cx, T(p[1]) - cy
            if dx == 0 and dy == 0: continue
            ds += [dx, dy]; cx += dx; cy += dy
        out += nums(ds)
    return out


def mirror(g): return affinity.scale(g, -1, 1, origin=(50, 0))


def finish(shapes):
    for s in shapes:
        spec = s.fibspec
        if not spec: continue
        if spec[0] == 'lerp':
            n = spec[1]
            s.fib = clip_fibres(s, fib_lerp(s.guides[0], s.guides[1], n))
        elif spec[0] == 'hatch':
            s.fib = clip_fibres(s, fib_hatch(s.poly(), spec[1], spec[2], spec[3] if len(spec) > 3 else 0))
        elif spec[0] == 'pennate':
            s.fib = clip_fibres(s, fib_pennate(s.guides[0], s.guides[1], spec[1]))
        elif spec[0] == 'guides':  # fibres between two given guide curves
            s.fib = clip_fibres(s, fib_lerp(sample(spline(spec[1], False), 12), sample(spline(spec[2], False), 12), spec[3]))
    return shapes


def hatch(s, angle, spacing, bend=0.0):
    s.fibspec = ('hatch', angle, spacing, bend); return s


def guides(s, A, B, n):
    s.fibspec = ('guides', A, B, n); return s


def pennate(s, n):
    s.fibspec = ('pennate', n); return s


C = 'c'


def mirror_pts(pts):
    """The same points on the other side, in reverse order, for whole shapes."""
    return [(100 - p[0], p[1]) + tuple(p[2:]) for p in reversed(pts)]

# =====================================================================  FRONT
def face(S):
    """Head, hair, ears and a calm, simple face (shared by front and back where it fits)."""
    S.append(blob('s', [(42.6, 13.2), (41.4, 13.7), (40.8, 15.5), (41.1, 17.6), (41.8, 19.0), (42.9, 19.5), (43.3, 16.4)], name='ear'))
    head = [(50, 4.0), (45.4, 4.9), (42.7, 7.8), (41.9, 11.8), (42.1, 15.6), (42.7, 18.6), (43.5, 20.9), (45.0, 23.3), (47.3, 25.1), (50, 25.7)]
    S.append(blob('s', head + mirror_pts(head[1:-1]), whole=True, name='head'))


def front():
    S = []
    # neck, head and face
    S.append(blob('s', [(43.6, 17), (56.4, 17), (56.6, 27), (59.0, 34.0), (41.0, 34.0), (43.4, 27)], whole=True, name='neck'))
    S.append(strip('', [(42.6, 19.4), (43.8, 24.2), (45.4, 29.0), (46.8, 33.8)],
                   [(44.6, 18.8), (46.0, 23.4), (47.9, 28.4), (49.4, 32.8)], r0=0.3, r1=0.25, fib=2, name='sternocleidomastoid'))
    S.append(strip('Back', [(43.6, 24.0), (41.6, 28.2), (37.4, 30.9), (31.8, 32.7), (26.6, 34.2)],
                   [(44.6, 27.4), (43.0, 30.2), (38.8, 32.4), (33.0, 33.9), (27.4, 34.9)], r0=0.5, r1=0.3, fib=2, name='upper trapezius'))
    face(S)
    hair = [(50, 3.3), (45.0, 4.3), (42.2, 7.4), (41.6, 10.6), (42.0, 13.4, C), (43.0, 12.2), (43.3, 10.0), (44.8, 8.8), (47.2, 8.5), (49.0, 8.0)]
    S.append(hatch(blob('h', hair + [(50, 8.4)] + mirror_pts(hair[1:]), whole=True, name='hair'), 100, 0.7, 0.6))
    S.append(blob('k', [(44.0, 13.6), (46.4, 12.9), (48.8, 13.5), (48.6, 14.9), (46.4, 15.4), (44.4, 14.8)], name='eye socket'))
    S.append(blob('k', [(45.3, 14.35), (46.5, 14.0), (47.7, 14.35), (46.5, 14.6)], name='eye'))
    S.append(blob('k', [(48.9, 15.0), (49.4, 15.1), (49.2, 18.0), (48.5, 18.6)], name='nose side'))
    S.append(blob('k', [(47.7, 19.2), (48.7, 18.8), (50, 19.7), (50, 20.5), (48.6, 20.3)], name='under the nose'))
    S.append(line('d', [(47.4, 22.4), (48.7, 22.2), (50.0, 22.4)]))                          # mouth
    S.append(blob('k', [(48.4, 23.1), (50, 22.9), (50, 23.7), (49.0, 23.6)], name='lower lip'))
    # midline: sternum, linea alba and rectus sheath (fascia)
    S.append(blob('', [(27.6, 36.0), (50.6, 34.0), (50.6, 97.0), (44.4, 96.0), (36.6, 87.4), (34.2, 84.6), (34.4, 77.0), (33.4, 70.0), (31.2, 65.4),
                       (29.4, 60.6), (28.6, 55.0), (27.8, 49.0)], name='torso underlay'))
    S.append(blob('t', [(41.6, 54.0), (46.0, 52.6), (48.6, 34.6), (51.4, 34.6), (54.0, 52.6), (58.4, 54.0), (58.6, 62), (58.2, 78), (57.0, 88),
                        (54.6, 94.6), (51.4, 97.2), (48.6, 97.2), (45.4, 94.6), (43.0, 88), (41.8, 78), (41.4, 62)], whole=True, name='sheath'))
    S.append(blob('s', [(46.4, 94.0), (53.6, 94.0), (51.8, 99.4), (48.2, 99.4)], whole=True, name='pubis'))
    # torso side
    S.append(strip('Back', [(27.8, 48.8), (28.4, 53), (28.8, 57), (29.6, 61), (30.8, 64.6), (32.6, 68.0)],
                   [(30.4, 49.6), (30.8, 53.4), (31.2, 57.4), (31.8, 61.2), (32.6, 64.6), (33.4, 67.6)], r0=0.3, r1=0.3, fib=1, name='latissimus'))
    obl = blob('Abs', [(40.4, 55.0), (41.8, 60), (41.6, 68), (41.6, 76), (42.0, 82), (43.0, 86.6), (44.8, 90.8, C), (41.6, 89.0), (38.8, 87.6),
                       (36.2, 86.0), (34.2, 84.6, C), (34.2, 81), (34.6, 77), (34.4, 73), (33.4, 69.4), (32.1, 66.4), (31.0, 64.0, C), (33.6, 61.2), (36.8, 57.6)], name='external oblique')
    S.append(hatch(obl, 58, 1.1))
    for k, (l1, l2, tip) in enumerate([((29.8, 51.2), (30.1, 54.2), (36.4, 56.0)), ((30.2, 54.8), (30.6, 57.8), (36.6, 59.4)),
                                       ((30.7, 58.2), (31.2, 61.0), (36.0, 62.6)), ((31.3, 61.4), (32.0, 64.2), (35.0, 65.0))]):
        mid1 = lerp(l1, tip, 0.5); mid2 = lerp(l2, tip, 0.55)
        mid1 = (mid1[0], mid1[1] - 0.25); mid2 = (mid2[0], mid2[1] + 0.35)
        S.append(guides(blob('', [l1, mid1, (tip[0], tip[1], C), mid2, l2], name='serratus anterior'), [l1, tip], [l2, tip], 2))
    # rectus abdominis: four blocks a side between light tendinous lines
    for (y0, y1) in [(54.2, 61.0), (62.0, 68.9), (69.8, 76.8), (77.7, None)]:
        if y1 is None:
            pts = [(42.6, y0 + 0.4), (45.6, y0 + 0.1), (48.8, y0), (49.3, y0 + 0.6), (49.3, 94.8), (48.4, 95.6), (46.6, 94.0), (44.8, 91.0), (43.2, 86.6), (42.3, 82.0), (42.1, y0 + 1.0)]
        else:
            pts = [(42.6, y0 + 0.4), (45.6, y0 + 0.1), (48.8, y0), (49.3, y0 + 0.5), (49.3, y1 - 0.5), (48.8, y1), (45.6, y1 + 0.2), (42.6, y1 + 0.5), (42.0, y1 - 0.2), (42.0, y0 + 1.0)]
        S.append(hatch(blob('Abs', pts, name='rectus abdominis'), 92, 1.05))
    # upper arm and forearm underlays, then the muscles
    S.append(blob('', [(27.2, 47.0), (28.0, 52.4), (27.8, 57.4), (27.0, 62.4), (26.0, 66.6), (25.8, 70.2), (26.3, 74.4), (26.0, 78.6), (24.8, 83.6), (23.0, 88.6),
                       (21.6, 93.0), (20.8, 98.6), (14.8, 98.6), (14.2, 93.0), (13.0, 88.4), (12.7, 83.6), (12.8, 79.0), (13.6, 74.4), (15.4, 70.2),
                       (16.4, 66.0), (16.8, 61.0), (17.8, 56.0), (20.0, 50.0)], name='arm underlay'))
    S.append(strip('Triceps', [(27.2, 48.4), (28.0, 52.4), (27.8, 57.4), (27.0, 62.4), (26.0, 66.6), (25.4, 70.0)],
                   [(25.6, 49.0), (26.0, 52.4), (25.8, 57.4), (25.0, 62.4), (24.0, 66.6), (23.6, 70.0)], r0=0.3, r1=0.3, fib=1, name='triceps medial'))
    S.append(strip('Biceps', [(18.2, 56.4), (17.0, 60.6), (16.4, 64.6), (16.4, 68.0), (17.4, 70.8), (19.4, 72.4)],
                   [(20.6, 56.6), (19.8, 60.6), (19.8, 64.6), (20.8, 68.2), (22.2, 70.8), (21.6, 72.8)], r0=0.3, r1=0.4, fib=2, name='brachialis'))
    # forearm, palm forward: full bellies near the elbow that taper into tendons at the wrist
    S.append(blob('', [(15.0, 91.6), (17.0, 92.6), (19.6, 92.4), (21.6, 91.4), (21.2, 94.6), (20.6, 98.4), (17.8, 98.8), (15.0, 98.4), (14.8, 94.8)], name='wrist tendons'))
    S.append(line('d', [(17.4, 93.0), (17.6, 97.8)])); S.append(line('d', [(19.4, 93.0), (19.2, 97.8)]))
    S.append(strip('Forearms', [(26.2, 71.0), (26.4, 75.4), (25.7, 80.4), (24.3, 85.6), (22.8, 90.4), (21.8, 93.4)],
                   [(24.6, 72.6), (24.6, 77.6), (23.8, 82.8), (22.6, 87.8), (21.4, 92.6)], r0=0.5, r1=0.3, fib=2, name='flexor carpi ulnaris'))
    S.append(strip('Forearms', [(19.2, 68.0), (18.6, 73.2), (17.9, 78.6), (17.3, 84.0), (17.0, 89.0), (17.6, 94.4)],
                   [(25.0, 72.2), (24.9, 77.4), (24.0, 82.8), (22.6, 87.8), (21.2, 92.6)], r0=0.5, r1=0.3, fib=6, name='flexor mass'))
    S.append(strip('Forearms', [(17.4, 63.4), (15.8, 67.4), (14.2, 71.6), (13.2, 76.0), (12.9, 81.0), (13.3, 86.0), (14.2, 90.8), (15.2, 95.0)],
                   [(19.6, 64.2), (19.8, 68.6), (19.2, 73.2), (18.3, 78.0), (17.5, 83.0), (16.7, 88.0), (16.0, 93.4)], r0=0.5, r1=0.3, fib=4, name='brachioradialis'))
    S.append(strip('Forearms', [(23.6, 70.2), (21.4, 73.2), (19.6, 76.8), (18.2, 80.8)],
                   [(26.0, 72.0), (24.2, 75.8), (21.8, 79.8), (19.0, 83.2)], r0=0.5, r1=0.2, fib=2, name='pronator teres'))
    S.append(strip('Biceps', [(23.0, 47.4), (20.4, 51.6), (18.8, 56.4), (18.2, 61.0), (18.8, 65.0), (20.6, 68.8), (22.6, 71.0)],
                   [(25.4, 47.2), (24.2, 52.0), (23.6, 57.0), (23.4, 62.0), (23.2, 66.4), (22.8, 71.0)], r0=0.3, fib=3, name='biceps long head'))
    S.append(strip('Biceps', [(25.2, 47.2), (24.0, 52.0), (23.4, 57.0), (23.2, 62.0), (23.0, 66.4), (22.8, 71.0)],
                   [(26.8, 48.2), (27.0, 52.0), (26.6, 57.0), (25.8, 62.0), (24.6, 66.4), (23.0, 70.8)], r0=0.3, fib=2, name='biceps short head'))
    S.append(strip('', [(22.2, 70.2), (23.0, 71.6), (24.0, 73.0)], [(23.2, 69.8), (24.4, 71.0), (25.4, 72.2)], r0=0.4, r1=0.6, name='biceps aponeurosis'))
    # hand, palm forward
    hand = [(14.8, 98.2), (14.2, 100.8), (13.0, 103.4), (11.9, 106.0), (11.3, 108.2), (11.6, 109.3), (12.4, 109.0), (13.4, 107.0), (14.2, 105.6, C),
            (14.1, 108.4), (14.2, 111.4), (14.8, 112.7), (15.6, 112.9), (16.1, 112.2, C), (16.4, 113.6), (17.2, 114.3), (18.0, 113.8), (18.3, 112.9, C),
            (18.8, 113.5), (19.5, 113.2), (19.8, 112.2, C), (20.3, 111.9), (21.0, 111.0), (21.3, 109.4), (21.5, 106.0), (21.6, 102.6), (21.0, 99.8), (20.6, 98.2)]
    S.append(blob('s', hand, name='hand'))
    S.append(line('d', [(16.1, 112.0), (16.0, 107.4)])); S.append(line('d', [(18.3, 112.7), (18.1, 107.4)])); S.append(line('d', [(19.8, 112.0), (19.7, 107.8)]))
    S.append(line('d', [(15.0, 101.6), (15.3, 104.0), (16.4, 106.0)]))
    # chest and shoulder
    S.append(strip('Chest', [(48.8, 36.4), (44.0, 38.6), (38.0, 41.1), (32.4, 43.7), (27.2, 46.4)],
                   [(49.3, 53.0), (46.5, 55.2), (42.0, 55.8), (37.0, 54.6), (32.6, 52.0), (29.6, 49.4), (27.4, 47.8)], r0=0.05, r1=0.3, fib=9, name='pectoralis sternal'))
    S.append(strip('Chest', [(34.6, 35.6), (31.6, 38.6), (29.2, 42.2), (27.2, 45.8)],
                   [(48.7, 35.3), (44.0, 37.8), (38.0, 40.3), (32.4, 43.0), (27.2, 45.8)], r0=0.1, fib=4, name='pectoralis clavicular'))
    S.append(strip('s', [(48.4, 33.2), (44.0, 33.4), (38.0, 33.2), (31.6, 34.0), (27.4, 34.8)],
                   [(48.4, 34.4), (44.0, 34.6), (38.0, 34.4), (31.6, 35.1), (27.6, 35.8)], r0=0.5, r1=0.5, name='clavicle'))
    S.append(strip('Shoulders', [(26.4, 34.2), (21.8, 35.4), (18.4, 38.4), (16.4, 42.4), (15.9, 46.6), (16.6, 51.0), (17.9, 55.0), (20.2, 59.4)],
                   [(27.8, 35.0), (24.8, 37.8), (22.6, 42.0), (21.4, 47.0), (21.0, 52.0), (20.6, 56.4), (20.2, 59.4)], r0=0.4, fib=4, name='lateral deltoid'))
    S.append(strip('Shoulders', [(27.8, 35.0), (24.8, 37.8), (22.6, 42.0), (21.4, 47.0), (21.0, 52.0), (20.6, 56.4), (20.2, 59.4)],
                   [(34.2, 35.4), (31.0, 38.4), (28.4, 42.6), (26.4, 47.4), (24.6, 52.0), (22.6, 56.4), (20.2, 59.4)], r0=0.15, fib=4, name='anterior deltoid'))
    # thigh: underlay, hip and inner thigh, then the quadriceps as full, rounded masses
    S.append(blob('', [(31.4, 92.0), (34.6, 85.0), (39.0, 88.8), (46.0, 94.6), (50.4, 97.4), (50.2, 103), (49.8, 109), (49.2, 115), (48.8, 121), (49.2, 126),
                       (48.8, 131), (47.6, 135), (47.4, 141.0), (35.8, 141.0), (34.0, 134.0), (31.4, 129.0), (29.4, 123.0), (28.4, 117.0), (28.2, 111.0),
                       (28.6, 105.0), (29.8, 99.0)], name='thigh underlay'))
    S.append(blob('', [(35.8, 138.0), (47.4, 138.0), (48.8, 143.6), (49.7, 149.4), (49.6, 155.0), (48.8, 160.0), (47.4, 165.0), (46.4, 170.0), (45.6, 175.0),
                       (45.8, 179.6), (39.4, 179.6), (39.0, 175.0), (37.6, 170.0), (35.8, 165.0), (34.4, 160.0), (33.3, 154.6), (33.4, 149.0), (34.4, 144.0)], name='leg underlay'))
    S.append(strip('Glutes & hips', [(34.0, 85.0), (31.8, 89.6), (30.4, 94.6), (29.6, 99.6), (29.2, 104.0)],
                   [(37.4, 87.0), (36.2, 92.0), (34.6, 97.0), (32.6, 101.4), (30.2, 105.6)], r0=0.4, r1=0.2, fib=2, name='tensor fasciae latae'))
    S.append(strip('', [(38.6, 89.4), (39.6, 94.2), (40.4, 98.8), (41.2, 103.0)],
                   [(43.2, 92.8), (43.4, 96.6), (42.4, 100.0), (41.2, 103.0)], r0=0.3, fib=2, name='iliopsoas'))
    S.append(strip('Glutes & hips', [(43.4, 93.6), (42.8, 97.6), (42.4, 101.6)],
                   [(46.2, 95.2), (45.2, 98.8), (42.4, 101.6)], r0=0.3, fib=2, name='pectineus'))
    S.append(strip('Glutes & hips', [(50.2, 97.6), (50.0, 104), (49.6, 110), (49.2, 116), (48.8, 122)],
                   [(48.4, 98.4), (48.0, 104), (47.8, 110), (48.0, 116), (48.4, 122)], r0=0.3, r1=0.5, fib=1, name='gracilis'))
    S.append(strip('Glutes & hips', [(45.0, 95.4), (44.4, 100.0), (44.6, 105.0), (45.8, 111.0)],
                   [(48.8, 97.2), (48.6, 101.4), (48.0, 106.0), (46.8, 111.4)], r0=0.3, fib=3, name='adductor longus'))
    S.append(strip('', [(37.2, 87.4), (39.0, 93.4), (41.6, 99.8), (44.0, 106.6), (46.0, 113.4), (47.6, 120.0), (48.4, 127.0), (48.0, 134.0)],
                   [(39.4, 87.2), (41.4, 92.8), (44.0, 99.0), (46.4, 105.6), (48.4, 112.4), (49.4, 119.4), (49.6, 126.0), (49.0, 134.0)], r0=0.4, r1=0.3, fib=1, name='sartorius'))
    S.append(blob('', [(35.6, 134.6), (38.4, 133.6), (41.4, 134.0), (44.6, 133.8), (47.2, 135.6), (47.6, 139.6), (47.0, 143.4), (45.0, 145.8),
                       (41.6, 146.6), (38.2, 145.8), (36.0, 143.0), (35.2, 138.8)], name='knee'))
    S.append(strip('t', [(29.0, 104.6), (28.4, 110), (28.4, 116), (29.2, 122), (31.0, 128), (33.8, 133.6)],
                   [(29.7, 105.0), (29.1, 110), (29.1, 116), (29.9, 122), (31.6, 128), (34.4, 133.2)], r0=0.3, r1=0.3, name='iliotibial band'))
    S.append(strip('Quads', [(30.6, 99.0), (29.3, 104.0), (28.9, 110.0), (29.1, 116.0), (29.9, 122.0), (31.5, 128.0), (33.7, 133.0), (36.6, 136.6), (38.8, 137.6)],
                   [(35.6, 95.6), (36.2, 102.0), (36.6, 109.0), (37.2, 116.0), (38.2, 123.0), (39.2, 129.0), (39.8, 133.0), (40.0, 136.0)], r0=0.4, r1=0.5, fib=6, name='vastus lateralis'))
    rf = strip('Quads', [(37.6, 92.6), (35.6, 99.6), (34.8, 107.0), (35.0, 114.0), (36.2, 121.0), (38.0, 127.0), (40.2, 131.6), (41.2, 133.0)],
               [(38.8, 92.2), (41.0, 98.6), (43.0, 105.4), (44.2, 112.4), (44.4, 119.0), (43.6, 125.0), (42.6, 130.0), (42.0, 133.0)], r0=0.5, r1=0.4, name='rectus femoris')
    S.append(pennate(rf, 10))
    S.append(strip('Quads', [(45.2, 113.0), (47.4, 118.0), (48.8, 123.4), (49.0, 128.4), (48.0, 132.8), (45.8, 135.8), (43.0, 136.8)],
                   [(44.2, 113.0), (44.4, 118.6), (43.8, 124.0), (42.8, 129.0), (42.2, 133.0), (42.0, 136.0)], r0=0.3, r1=0.3, fib=5, name='vastus medialis'))
    S.append(blob('s', [(39.5, 135.6), (41.6, 134.9), (43.7, 135.6), (44.1, 137.6), (43.3, 139.9), (42.2, 141.4), (41.6, 141.7), (41.0, 141.4), (39.9, 139.9), (39.1, 137.6)], name='patella'))
    S.append(blob('t', [(40.5, 141.4, C), (42.7, 141.4, C), (42.5, 146.4), (40.9, 146.4)], name='patellar tendon'))
    # lower leg: the calves bulge out on both sides of the shin (a diamond), tibialis anterior on the shin
    S.append(strip('Calves', [(47.2, 140.4), (48.6, 144.6), (49.5, 149.6), (49.3, 154.6), (48.2, 159.6), (46.6, 163.6)],
                   [(44.6, 142.2), (44.6, 147.0), (44.8, 152.0), (45.0, 157.0), (45.4, 161.6)], r0=0.4, r1=0.4, fib=3, name='gastrocnemius medial'))
    S.append(strip('Calves', [(48.4, 157.6), (47.4, 162.6), (46.4, 167.0), (45.8, 171.0), (45.6, 174.6)],
                   [(44.8, 158.6), (44.4, 163.0), (44.2, 167.0), (44.4, 171.0), (44.8, 174.4)], r0=0.4, r1=0.5, fib=2, name='soleus medial'))
    S.append(strip('Calves', [(35.8, 141.0), (34.4, 145.0), (33.4, 149.6), (33.4, 154.4), (34.4, 159.0), (35.8, 162.6)],
                   [(37.6, 142.6), (36.6, 146.0), (36.0, 150.0), (36.0, 154.4), (36.6, 158.6), (37.2, 161.6)], r0=0.4, r1=0.4, fib=2, name='gastrocnemius lateral'))
    S.append(strip('Calves', [(34.8, 157.6), (35.9, 163.0), (37.4, 168.0), (38.6, 172.4)],
                   [(36.6, 158.0), (37.4, 163.0), (38.6, 167.6), (39.4, 171.6)], r0=0.4, r1=0.4, fib=1, name='soleus lateral'))
    S.append(strip('', [(37.2, 142.2), (36.4, 147.0), (36.4, 153.0), (37.2, 159.0), (38.4, 165.0), (39.6, 171.0), (40.2, 177.0)],
                   [(38.6, 143.4), (38.2, 148.0), (38.2, 154.0), (38.8, 160.0), (39.8, 166.0), (40.8, 171.6), (41.2, 177.0)], r0=0.3, r1=0.3, fib=1, name='peroneus'))
    S.append(strip('t', [(40.4, 167.0), (41.4, 172.0), (42.4, 176.6), (43.4, 180.0)],
                   [(41.8, 167.0), (42.6, 172.0), (43.4, 176.4), (44.4, 179.8)], r0=0.3, r1=0.3, name='tibialis tendon'))
    S.append(strip('', [(38.6, 143.4), (37.7, 149.0), (37.7, 155.0), (38.5, 161.0), (39.7, 166.4), (40.8, 170.6)],
                   [(42.0, 143.2), (42.6, 149.0), (42.6, 155.0), (42.2, 161.0), (41.9, 166.0), (41.8, 170.4)], r0=0.6, r1=0.2, fib=3, name='tibialis anterior'))
    S.append(strip('s', [(42.6, 146.8), (43.0, 155.0), (42.8, 163.0), (42.9, 171.0), (43.4, 177.4)],
                   [(44.4, 146.4), (44.8, 154.0), (44.8, 162.0), (44.6, 170.0), (44.9, 177.2)], r0=0.5, r1=0.5, name='tibia'))
    foot = [(40.0, 177.6), (42.8, 177.2), (45.4, 177.6), (46.2, 179.2), (46.4, 181.0), (47.0, 183.0), (47.7, 185.2), (48.2, 187.4), (48.1, 189.2), (47.4, 190.2),
            (46.5, 190.5), (45.6, 190.1, C), (45.0, 190.5), (44.2, 190.3, C), (43.6, 190.2), (42.9, 189.9, C), (42.3, 189.8), (41.7, 189.4, C), (41.1, 189.2),
            (40.4, 188.8), (39.6, 188.2), (38.9, 187.2), (38.5, 185.8), (38.7, 183.8), (38.9, 181.6), (38.8, 180.4), (39.4, 179.0)]
    S.append(blob('s', foot, name='foot'))
    for (x, y) in ((45.6, 190.1), (44.2, 190.3), (42.9, 189.9), (41.7, 189.4)):
        S.append(line('d', [(x, y - 0.1), (x + 0.1, y - 1.4)]))
    S.append(line('d', [(41.2, 183.0), (40.4, 186.8)])); S.append(line('d', [(44.2, 182.6), (45.2, 186.6)]))
    return finish(S)


def back():
    S = []
    S.append(blob('s', [(43.6, 17), (56.4, 17), (56.6, 27), (59.0, 34.0), (41.0, 34.0), (43.4, 27)], whole=True, name='neck'))
    face(S)
    hair = [(50, 3.3), (45.0, 4.3), (42.2, 7.4), (41.6, 10.6), (41.8, 13.4), (42.6, 15.6), (43.6, 17.6), (45.4, 19.0), (47.6, 19.8)]
    S.append(hatch(blob('h', hair + [(50, 20.0)] + mirror_pts(hair[1:]), whole=True, name='hair'), 96, 0.7, 0.5))
    # torso underlay, spine and the lower back fascia
    S.append(blob('', [(27.6, 36.0), (50.6, 30.0), (50.6, 92.0), (44.0, 92.0), (36.4, 87.4), (34.2, 84.6), (34.4, 77.0), (33.4, 70.0), (31.2, 65.4),
                       (29.4, 60.6), (28.6, 55.0), (27.8, 49.0)], name='torso underlay'))
    S.append(blob('t', [(49.5, 19.4), (50.5, 19.4), (50.5, 27.0), (51.6, 30.4), (51.7, 33.4), (50.5, 36.6), (50.5, 62.0), (55.2, 72.0), (57.2, 80.0), (57.8, 86.0),
                        (55.8, 91.0), (52.6, 95.6), (50, 97.2), (47.4, 95.6), (44.2, 91.0), (42.2, 86.0), (42.8, 80.0), (44.8, 72.0), (49.5, 62.0), (49.5, 36.6),
                        (48.3, 33.4), (48.4, 30.4), (49.5, 27.0)], whole=True, name='spine and lumbar fascia'))
    S.append(hatch(strip('Back', [(49.0, 58.0), (48.9, 68.0), (48.7, 78.0), (48.7, 86.0), (49.2, 93.0)],
                         [(47.4, 58.0), (45.6, 68.0), (44.6, 78.0), (44.8, 86.0), (47.0, 93.0)], r0=0.6, r1=0.6, name='erector spinae'), 91, 0.9))
    S.append(strip('Abs', [(31.0, 64.0), (32.2, 66.6), (33.4, 69.6), (34.4, 73.0), (34.6, 77.0), (34.2, 81.0), (34.2, 84.8)],
                   [(31.6, 64.0), (32.8, 68.0), (34.2, 72.0), (35.2, 76.0), (36.2, 80.0), (37.6, 84.8)], r0=0.3, r1=0.2, fib=2, name='external oblique'))
    lat = blob('Back', [(27.8, 48.4, C), (31.0, 50.0), (35.0, 51.6), (39.4, 52.6), (43.6, 53.0), (47.8, 54.2, C), (47.0, 58.0), (45.6, 64.0), (44.0, 70.0), (42.4, 76.0),
                        (40.6, 81.0), (38.6, 85.2, C), (37.0, 83.4), (35.8, 79.6), (34.8, 75.0), (33.4, 70.0), (31.8, 65.6), (30.2, 61.0), (29.0, 56.0), (28.4, 52.0)], name='latissimus dorsi')
    S.append(guides(lat, [(47.8, 54.0), (43.6, 52.6), (39.0, 52.0), (34.0, 51.0), (28.0, 48.6)],
                    [(38.8, 85.0), (36.6, 82.0), (34.6, 76.0), (32.6, 69.0), (30.4, 61.0), (29.0, 54.0), (28.0, 48.6)], 12))
    S.append(strip('Back', [(40.6, 50.8), (36.8, 48.8), (32.2, 47.2), (27.8, 46.6)],
                   [(41.2, 53.6), (37.2, 52.8), (32.6, 50.8), (28.0, 48.8)], r0=0.5, r1=0.4, fib=3, name='teres major'))
    S.append(strip('Back', [(42.0, 42.0), (38.0, 40.8), (34.0, 40.2), (30.4, 40.6), (27.6, 41.6)],
                   [(40.6, 51.0), (38.4, 48.8), (35.0, 46.8), (31.0, 45.2), (27.8, 44.6)], r0=0.6, r1=0.3, fib=6, name='infraspinatus and teres minor'))
    trap = blob('Back', [(49.6, 18.6), (47.4, 19.8), (45.6, 22.4), (44.2, 26.0), (40.8, 29.4), (35.0, 32.0), (30.0, 33.6), (26.8, 34.8, C), (29.4, 36.4), (32.6, 37.6),
                         (36.2, 38.8), (39.4, 40.0), (41.8, 41.8), (42.6, 45.0), (43.8, 50.0), (45.4, 56.0), (47.2, 62.0), (49.5, 68.6, C), (49.5, 60.0), (49.5, 46.0),
                         (49.5, 37.0, C), (48.6, 34.8), (48.6, 31.0), (49.6, 27.6, C)], name='trapezius')
    S.append(guides(trap, [(49.4, 19.0), (47.0, 20.6), (45.0, 24.0), (41.8, 28.4), (35.4, 32.0), (27.6, 34.8)],
                    [(49.4, 68.0), (47.4, 61.0), (45.0, 53.0), (43.0, 46.0), (41.6, 41.8)], 13))
    # arm from behind: triceps, elbow, extensors, hand
    S.append(blob('', [(27.2, 47.0), (28.0, 52.4), (27.8, 57.4), (27.0, 62.4), (26.0, 66.6), (25.8, 70.2), (26.3, 74.4), (26.0, 78.6), (24.8, 83.6), (23.0, 88.6),
                       (21.6, 93.0), (20.8, 98.6), (14.8, 98.6), (14.2, 93.0), (13.0, 88.4), (12.7, 83.6), (12.8, 79.0), (13.6, 74.4), (15.4, 70.2),
                       (16.4, 66.0), (16.8, 61.0), (17.8, 56.0), (20.0, 50.0)], name='arm underlay'))
    S.append(strip('Triceps', [(26.2, 62.0), (26.0, 66.0), (25.2, 69.6), (24.0, 72.0)],
                   [(23.8, 63.0), (24.0, 66.6), (23.4, 70.0), (22.6, 72.0)], r0=0.5, r1=0.4, fib=2, name='triceps medial head'))
    S.append(blob('s', [(22.8, 58.4), (24.0, 61.6), (24.6, 65.4), (24.0, 69.0), (22.6, 71.2), (21.2, 71.2), (19.9, 69.0), (19.7, 65.4), (20.4, 61.6), (21.6, 59.0)], name='triceps tendon'))
    S.append(strip('Triceps', [(20.4, 54.0), (18.2, 57.4), (16.8, 61.4), (16.4, 65.4), (17.0, 68.6), (18.6, 70.6)],
                   [(22.8, 54.0), (22.0, 57.6), (20.8, 61.2), (20.2, 64.6), (19.8, 67.6), (19.6, 70.4)], r0=0.4, r1=0.4, fib=3, name='triceps lateral head'))
    S.append(strip('Triceps', [(27.4, 47.0), (28.0, 52.4), (27.8, 57.4), (27.0, 62.0), (26.0, 65.6), (25.0, 68.8)],
                   [(24.8, 46.6), (23.2, 51.8), (22.6, 56.0), (22.8, 59.6), (23.8, 63.0), (24.6, 66.0), (25.0, 68.8)], r0=0.4, fib=3, name='triceps long head'))
    S.append(blob('s', [(21.0, 70.6), (22.4, 70.2), (23.6, 71.0), (23.6, 72.6), (22.4, 73.4), (21.0, 72.8)], name='olecranon'))
    S.append(blob('', [(15.0, 91.6), (17.0, 92.6), (19.6, 92.4), (21.6, 91.4), (21.2, 94.6), (20.6, 98.4), (17.8, 98.8), (15.0, 98.4), (14.8, 94.8)], name='wrist tendons'))
    S.append(line('d', [(17.2, 93.0), (17.0, 97.8)])); S.append(line('d', [(19.4, 93.0), (19.2, 97.8)]))
    S.append(strip('Forearms', [(26.2, 71.0), (26.4, 75.4), (25.7, 80.4), (24.3, 85.6), (22.8, 90.4), (21.8, 93.4)],
                   [(24.4, 72.2), (24.6, 76.6), (23.8, 82.0), (22.6, 87.4), (21.4, 92.8)], r0=0.5, r1=0.3, fib=2, name='flexor carpi ulnaris'))
    S.append(strip('Forearms', [(23.0, 73.0), (22.6, 78.0), (21.8, 83.2), (20.8, 88.2), (20.0, 92.6)],
                   [(24.8, 73.2), (24.6, 78.2), (23.8, 83.4), (22.6, 88.4), (21.4, 92.8)], r0=0.5, r1=0.3, fib=2, name='extensor carpi ulnaris'))
    S.append(strip('Forearms', [(20.2, 70.0), (19.4, 75.4), (18.6, 81.0), (18.0, 86.4), (17.8, 91.8)],
                   [(23.4, 72.4), (23.0, 77.8), (22.2, 83.2), (21.2, 88.2), (20.2, 92.6)], r0=0.5, r1=0.3, fib=4, name='extensor digitorum'))
    S.append(strip('Forearms', [(18.8, 64.4), (18.0, 69.0), (16.8, 73.6), (15.9, 78.4), (15.6, 83.4), (15.8, 88.6), (16.4, 92.8)],
                   [(21.4, 67.8), (21.0, 72.8), (20.2, 78.0), (19.2, 83.0), (18.4, 88.0), (18.0, 92.4)], r0=0.5, r1=0.3, fib=3, name='extensor carpi radialis'))
    S.append(strip('Forearms', [(17.4, 63.4), (15.8, 67.4), (14.2, 71.6), (13.2, 76.0), (12.9, 81.0), (13.3, 86.0), (14.2, 90.8), (15.2, 95.0)],
                   [(18.8, 64.2), (18.2, 68.6), (17.0, 73.2), (16.1, 78.0), (15.7, 83.0), (15.5, 88.0), (15.7, 93.0)], r0=0.5, r1=0.3, fib=2, name='brachioradialis'))
    hand = [(14.8, 98.2), (14.2, 100.8), (13.0, 103.4), (11.9, 106.0), (11.3, 108.2), (11.6, 109.3), (12.4, 109.0), (13.4, 107.0), (14.2, 105.6, C),
            (14.1, 108.4), (14.2, 111.4), (14.8, 112.7), (15.6, 112.9), (16.1, 112.2, C), (16.4, 113.6), (17.2, 114.3), (18.0, 113.8), (18.3, 112.9, C),
            (18.8, 113.5), (19.5, 113.2), (19.8, 112.2, C), (20.3, 111.9), (21.0, 111.0), (21.3, 109.4), (21.5, 106.0), (21.6, 102.6), (21.0, 99.8), (20.6, 98.2)]
    S.append(blob('s', hand, name='hand'))
    S.append(line('d', [(16.1, 112.0), (16.0, 107.4)])); S.append(line('d', [(18.3, 112.7), (18.1, 107.4)])); S.append(line('d', [(19.8, 112.0), (19.7, 107.8)]))
    S.append(line('d', [(14.8, 106.4), (16.0, 106.0), (17.4, 106.4), (18.8, 106.4), (20.4, 105.8)]))
    # shoulder from behind
    S.append(strip('Shoulders', [(26.4, 34.4), (21.8, 35.6), (18.4, 38.6), (16.4, 42.6), (15.9, 46.8), (16.6, 51.2), (17.9, 55.2), (20.2, 59.4)],
                   [(27.2, 35.6), (24.4, 38.6), (22.6, 43.0), (21.4, 48.0), (21.0, 53.0), (20.6, 57.0), (20.2, 59.4)], r0=0.4, fib=4, name='lateral deltoid'))
    S.append(strip('Shoulders', [(27.2, 35.6), (24.4, 38.6), (22.6, 43.0), (21.4, 48.0), (21.0, 53.0), (20.6, 57.0), (20.2, 59.4)],
                   [(36.4, 39.2), (32.8, 41.4), (29.6, 44.4), (27.0, 48.2), (24.6, 52.2), (22.4, 56.2), (20.2, 59.4)], r0=0.1, fib=6, name='posterior deltoid'))
    # hips and the back of the thigh: two full hamstring bellies with a split between them
    S.append(blob('', [(31.4, 92.0), (34.6, 85.0), (39.0, 88.8), (46.0, 94.6), (50.4, 97.4), (50.2, 103), (49.8, 109), (49.2, 115), (48.8, 121), (49.2, 126),
                       (48.8, 131), (47.6, 135), (47.4, 141.0), (35.8, 141.0), (34.0, 134.0), (31.4, 129.0), (29.4, 123.0), (28.4, 117.0), (28.2, 111.0),
                       (28.6, 105.0), (29.8, 99.0)], name='thigh underlay'))
    S.append(blob('', [(35.8, 138.0), (47.4, 138.0), (48.8, 143.6), (49.7, 149.4), (49.6, 155.0), (48.8, 160.0), (47.4, 165.0), (46.4, 170.0), (45.6, 175.0),
                       (45.8, 179.6), (39.4, 179.6), (39.0, 175.0), (37.6, 170.0), (35.8, 165.0), (34.4, 160.0), (33.3, 154.6), (33.4, 149.0), (34.4, 144.0)], name='leg underlay'))
    S.append(strip('t', [(29.0, 104.6), (28.4, 110), (28.4, 116), (29.2, 122), (31.0, 128), (33.8, 133.6)],
                   [(29.7, 105.0), (29.1, 110), (29.1, 116), (29.9, 122), (31.6, 128), (34.4, 133.2)], r0=0.3, r1=0.3, name='iliotibial band'))
    S.append(strip('Quads', [(30.0, 100.4), (29.0, 106.0), (28.9, 112.0), (29.3, 118.0), (30.3, 124.0), (32.0, 129.6)],
                   [(32.6, 103.6), (31.8, 109.0), (31.6, 115.0), (32.0, 121.0), (33.2, 127.0)], r0=0.3, r1=0.4, fib=1, name='vastus lateralis'))
    S.append(strip('Glutes & hips', [(49.9, 101.6), (49.8, 108.0), (49.6, 114.0), (49.2, 119.0)],
                   [(44.8, 104.6), (45.6, 110.0), (47.0, 115.6), (49.2, 119.0)], r0=0.4, fib=3, name='adductor magnus'))
    S.append(strip('Glutes & hips', [(50.0, 104.0), (49.9, 112.0), (49.6, 120.0), (49.0, 128.0), (48.2, 135.0)],
                   [(48.8, 106.0), (48.8, 114.0), (48.6, 122.0), (48.0, 128.0), (47.4, 134.6)], r0=0.3, r1=0.3, fib=1, name='gracilis'))
    S.append(strip('Hamstrings', [(49.4, 112.0), (49.6, 118.0), (49.2, 124.0), (48.4, 130.0), (47.4, 135.6)],
                   [(46.2, 113.0), (45.8, 118.0), (45.6, 124.0), (45.6, 129.6), (45.8, 135.2)], r0=0.4, r1=0.3, fib=2, name='semimembranosus'))
    S.append(strip('Hamstrings', [(46.6, 105.0), (47.4, 110.0), (47.6, 116.0), (47.0, 122.0), (46.2, 128.0), (46.0, 133.6), (46.4, 139.0)],
                   [(42.0, 106.0), (41.8, 111.0), (41.8, 117.0), (42.4, 123.0), (43.4, 128.6), (44.6, 133.6), (45.4, 139.0)], r0=0.4, r1=0.4, fib=4, name='semitendinosus'))
    S.append(strip('Hamstrings', [(34.6, 104.8), (32.4, 110.0), (31.6, 116.0), (32.2, 122.0), (33.6, 127.6), (35.6, 132.6), (37.2, 137.6)],
                   [(41.2, 106.0), (41.0, 111.0), (40.6, 117.0), (40.0, 123.0), (39.0, 128.6), (38.2, 133.6), (37.9, 138.0)], r0=0.4, r1=0.4, fib=6, name='biceps femoris'))
    gmed = blob('Glutes & hips', [(33.6, 84.6), (37.0, 85.0), (40.6, 85.8), (44.4, 87.0), (46.4, 88.6), (41.2, 91.2), (37.2, 94.8), (33.6, 99.6, C), (32.0, 96.4), (31.6, 91.6), (32.4, 87.4)], name='gluteus medius')
    S.append(guides(gmed, [(33.6, 84.8), (32.0, 90.0), (32.6, 97.6)], [(45.6, 88.6), (39.4, 93.0), (33.6, 99.2)], 6))
    gmax = blob('Glutes & hips', [(47.4, 87.2), (49.7, 89.4), (49.9, 95.0), (49.8, 100.4), (49.3, 104.8), (46.8, 107.0), (43.0, 108.2), (39.4, 108.0), (36.2, 106.8),
                                  (34.0, 105.2), (32.8, 103.0), (32.7, 100.6), (33.8, 98.2), (35.4, 95.8), (37.8, 92.8), (40.8, 90.0), (44.2, 88.0)], name='gluteus maximus')
    S.append(guides(gmax, [(48.8, 88.4), (44.2, 88.4), (40.4, 90.6), (36.4, 94.6), (33.2, 99.6)], [(49.4, 104.4), (45.4, 107.6), (39.6, 108.2), (35.0, 106.0), (32.8, 102.0)], 13))
    # calves from behind: two diamond-shaped heads of gastrocnemius, soleus at the sides below, then the Achilles tendon
    S.append(strip('Calves', [(34.2, 150.0), (33.8, 156.0), (34.6, 162.0), (36.6, 167.6), (40.0, 172.8)],
                   [(49.2, 150.0), (49.6, 156.0), (49.0, 162.0), (47.4, 167.6), (44.4, 172.8)], r0=0.3, r1=0.3, fib=7, name='soleus'))
    S.append(strip('Calves', [(38.6, 134.6), (36.4, 139.0), (34.4, 144.0), (33.2, 149.6), (33.4, 155.0), (35.0, 160.0), (37.8, 163.8), (41.6, 165.6)],
                   [(40.9, 134.4), (41.5, 140.0), (41.8, 146.0), (41.9, 152.0), (41.9, 158.0), (41.7, 162.0), (41.6, 165.6)], r0=0.6, fib=5, name='gastrocnemius lateral'))
    S.append(strip('Calves', [(44.6, 134.4), (46.8, 138.8), (48.6, 144.0), (49.6, 149.6), (49.6, 155.6), (48.6, 161.4), (46.4, 166.4), (42.2, 169.0)],
                   [(42.6, 134.2), (42.1, 140.0), (42.0, 146.0), (42.0, 152.0), (42.0, 158.0), (42.0, 163.0), (42.2, 169.0)], r0=0.6, fib=5, name='gastrocnemius medial'))
    S.append(blob('t', [(40.4, 165.2), (42.0, 166.8), (44.2, 167.8), (44.0, 171.6), (43.6, 176.0), (44.0, 181.4), (41.8, 181.6), (41.8, 176.0), (41.4, 171.6)], name='achilles tendon'))
    S.append(blob('s', [(40.6, 178.4), (42.8, 178.0), (45.0, 178.4), (45.9, 180.0), (45.6, 182.4), (46.2, 185.0), (46.2, 187.6), (45.4, 189.8), (43.8, 190.8),
                        (42.2, 190.8), (40.6, 190.0), (39.6, 188.0), (39.4, 185.2), (39.6, 182.6), (39.0, 180.8), (39.6, 179.2)], name='heel'))
    return finish(S)


# =====================================================================  OUTPUT
def silhouette(shapes):
    polys = []
    for s in shapes:
        if not s.closed: continue
        p = s.poly()
        polys.append(p)
        if not s.whole: polys.append(mirror(p))
    u = unary_union([p.buffer(0.32, join_style=1) for p in polys]).buffer(-0.12, join_style=1)
    if isinstance(u, MultiPolygon): u = max(u.geoms, key=lambda g: g.area)
    rings = [u.exterior] + [h for h in u.interiors if Polygon(h).area > 1]
    return ''.join(poly_d([list(r.simplify(0.07).coords)[:-1]]) + 'z' for r in rings)


def js_str(s): return "'" + s + "'"


def emit(views):
    out = ['/* BODY-DATA:START generated by tools/body_figure.py, do not edit by hand */']
    sil = {n: silhouette(sh) for n, sh in views.items()}
    out.append('const BODY_SIL = { ' + ', '.join(f'{n}: {js_str(d)}' for n, d in sil.items()) + ' };')
    out.append('const BODY = {')
    for n, sh in views.items():
        rows = []
        for s in sh:
            d = path_d(s)
            fb = poly_d(s.fib) if s.fib else ''
            row = [js_str(s.kind), js_str(d)]
            if fb or s.whole: row.append(js_str(fb))
            if s.whole: row.append('1')
            rows.append('[' + ', '.join(row) + '],' + (f' // {s.name}' if s.name else ''))
        out.append(f'  {n}: [\n    ' + '\n    '.join(rows) + '\n  ],')
    out.append('};')
    out.append('/* BODY-DATA:END */')
    return '\n'.join(out)


if __name__ == '__main__':
    views = {'front': front(), 'back': back()}
    js = emit(views)
    here = os.path.dirname(os.path.abspath(__file__))
    f = os.path.join(here, '..', 'index.html')
    src = open(f, encoding='utf-8').read()
    a, b = src.index('/* BODY-DATA:START'), src.index('/* BODY-DATA:END */') + len('/* BODY-DATA:END */')
    src = src[:a] + js + src[b:]
    open(f, 'w', encoding='utf-8').write(src)
    data = len(js.encode())
    print('wrote', data, 'bytes;', {n: sum(1 for s in v if s.kind[:1].isupper()) * 2 for n, v in views.items()}, '.bm paths')
