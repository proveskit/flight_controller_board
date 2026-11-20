"""Grid maze router for the hub core (layer plan F). Freerouting is not installed on this machine.

KiCad python: maze_route.py <board.kicad_pcb> <stage> [--dry]
For the stage's tiles (STAGES):
  - GND pads, and rail pads inside their own L5 pour, drop a via to the plane (shortest legal stub)
  - every other connection is routed from a pad to the net's tree (the copper already joined to its first pad)
Obstacles live on a 0.025 mm map of where a 0.2 mm track centreline may go (other copper inflated by the 0.2 mm
clearance + half a track + 0.0125 mm rounding). Each search walks a 0.1 mm lattice anchored on the source pad's
centre, so a track leaves a fine-pitch pad exactly on its centreline. Moves are 0/45/90 degrees and a turn is
45 degrees at most (no 90-degree corners). Tracks go on F.Cu, In2.Cu (L3) and B.Cu (L6, costed up for short hops);
L2/L4 GND and L5 power carry no tracks. Vias 0.6 / 0.3 mm keep 0.25 mm hole spacing and stay out of SMD pads
(IC thermal pads excepted). The RF feeds keep 1 mm of extra air on F.Cu. 0.5 mm to the board edge.
Wide nets (WIDE) fall back to 0.2 mm when the wide track cannot get in. Failures are listed by net and pad.
"""
import heapq
import math
import os
import sys
from array import array

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tiles as T  # noqa: E402

R = 0.025                          # obstacle map pitch
G = 0.1                            # search lattice pitch
CLR = 0.2 + R / 2
INF = CLR + 0.1                    # inflation for a 0.2 mm track centreline
EDGE = 0.5 + R / 2 + 0.1
VIA_D, VIA_DR, HOLE_CLR = 0.6, 0.3, 0.25
RF_EXTRA = 1.0
LAYERS = [pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu]
LCOST = [1.0, 1.15, 2.5]
VIA_COST = 1.6
TURN = 0.05
WIDE = {"VBUSP": 0.5, "VSOLAR": 0.5, "VSOLAR_INH": 0.5, "V_SOLAR_SENSE": 0.5, "RF_VCC": 0.5, "3v3SW": 0.6, "5vSW": 0.6,
        "Heater Output": 0.4, "DEPLOY1": 0.4, "DEPLOY2": 0.4, "PAYLOAD_BATT": 0.4, "ARM_RAIL": 0.4, "+3V3": 0.4,
        "PACK_RAW": 0.5, "CHG_SYS": 0.5, "PMID": 0.5, "SW1": 0.6, "SW2": 0.6, "PAYLOAD_PWR": 0.3,
        "F0_PWR": 0.3, "F1_PWR": 0.3, "F2_PWR": 0.3, "F3_PWR": 0.3, "F4_PWR": 0.3, "F5_PWR": 0.3}
STAGES = {"power": ["buck3v3", "buck5v", "charger", "deploy", "heater", "paybatt", "fsw0", "fsw1", "fsw2", "fsw3", "fsw4",
                    "fsw5", "fswp"]}
DIRS = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]

PCB, STAGE = sys.argv[1], sys.argv[2]
DRY = "--dry" in sys.argv
b = pcbnew.LoadBoard(PCB)
mm, MM = pcbnew.ToMM, pcbnew.FromMM
bb = b.GetBoardEdgesBoundingBox()
X0, Y0 = mm(bb.GetLeft()) - 1, mm(bb.GetTop()) - 1
NX, NY = int((mm(bb.GetWidth()) + 2) / R) + 1, int((mm(bb.GetHeight()) + 2) / R) + 1
N = NX * NY
code, name_of = {}, {}


def ncode(n):
    if n not in code:
        code[n] = len(code) + 1
        name_of[code[n]] = n
    return code[n]


cl = [array("i", [0]) * N for _ in LAYERS]     # centreline map: 0 free, net code, -1 blocked
cu = [array("i", [0]) * N for _ in LAYERS]     # exact copper owner
padf = [bytearray(N) for _ in LAYERS]          # non-thermal SMD pad copper: no via here
ovr = [bytearray(N) for _ in LAYERS]           # pad centreline cells forced over a neighbour's inflation: 0.2 mm only
holes = {}


def K(x, y):
    i, j = int(round((x - X0) / R)), int(round((y - Y0) / R))
    return j * NX + i if 0 <= i < NX and 0 <= j < NY else -1


def cells(box, infl):
    i0, j0 = max(0, int((box[0] - infl - X0) / R)), max(0, int((box[1] - infl - Y0) / R))
    i1, j1 = min(NX - 1, int((box[2] + infl - X0) / R) + 1), min(NY - 1, int((box[3] + infl - Y0) / R) + 1)
    for j in range(j0, j1 + 1):
        y = Y0 + j * R
        row = j * NX
        for i in range(i0, i1 + 1):
            yield row + i, X0 + i * R, y


def paint(li, c, dist, box, copper=True, extra=0.0):
    o = cl[li]
    for k, x, y in cells(box, INF + extra):
        d = dist(x, y)
        if d <= INF + extra:
            v = o[k]
            if v == 0:
                o[k] = c
            elif v != c:
                o[k] = -1
            if copper and d <= 0:
                cu[li][k] = c


def rect_dist(cx, cy, hw, hh):
    return lambda x, y: math.hypot(max(abs(x - cx) - hw, 0), max(abs(y - cy) - hh, 0))


def seg_dist(a, e, r):
    ax, ay = a
    dx, dy = e[0] - ax, e[1] - ay
    L = dx * dx + dy * dy

    def f(x, y):
        u = 0.0 if L == 0 else max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / L))
        return math.hypot(x - ax - u * dx, y - ay - u * dy) - r
    return f


def add_hole(x, y, r):
    holes.setdefault((int(x // 2), int(y // 2)), []).append((x, y, r))


# --- outside the outline and within 0.5 mm of Edge.Cuts: blocked ---
outl = pcbnew.SHAPE_POLY_SET()
b.GetBoardPolygonOutlines(outl, True)
edges = []
for n in range(outl.OutlineCount()):
    ch = outl.Outline(n)
    pts = [(mm(ch.CPoint(q).x), mm(ch.CPoint(q).y)) for q in range(ch.PointCount())]
    edges += list(zip(pts, pts[1:] + pts[:1]))
for j in range(NY):
    y = Y0 + j * R
    xs = sorted(a[0] + (y - a[1]) * (e[0] - a[0]) / (e[1] - a[1]) for a, e in edges if (a[1] <= y < e[1]) or (e[1] <= y < a[1]))
    ins = bytearray(NX)
    for x0, x1 in zip(xs[0::2], xs[1::2]):
        ins[max(0, int((x0 - X0) / R) + 1):min(NX, int((x1 - X0) / R) + 1)] = b"\x01" * max(0, min(NX, int((x1 - X0) / R) + 1) - max(0, int((x0 - X0) / R) + 1))
    row = j * NX
    for i in range(NX):
        if not ins[i]:
            for o in cl:
                o[row + i] = -1
for a, e in edges:
    f = seg_dist(a, e, 0)
    for k, x, y in cells((min(a[0], e[0]), min(a[1], e[1]), max(a[0], e[0]), max(a[1], e[1])), EDGE):
        if f(x, y) <= EDGE:
            for o in cl:
                o[k] = -1

# --- pads ---
pads_by_net = {}
allpads = []
for f in b.GetFootprints():
    for p in f.Pads():
        n = p.GetNetname()
        c = ncode(n) if n else -1
        pb = p.GetBoundingBox()
        cx, cy = mm(pb.GetCenter().x), mm(pb.GetCenter().y)      # custom pads: the anchor is not the centre
        hw, hh = mm(pb.GetWidth()) / 2, mm(pb.GetHeight()) / 2
        allpads.append((f.GetReference(), p, c, cx, cy, hw, hh))
        if p.GetDrillSize().x > 0:
            add_hole(mm(p.GetPosition().x), mm(p.GetPosition().y), mm(p.GetDrillSize().x) / 2)
        for li, L in enumerate(LAYERS):
            if p.IsOnLayer(L):
                paint(li, c, rect_dist(cx, cy, hw, hh), (cx - hw, cy - hh, cx + hw, cy + hh))
        if n:
            pads_by_net.setdefault(n, []).append((f.GetReference(), p))
# a pad's own centreline region (pad shrunk by half a track; along its long axis it reaches 0.1 mm past the end)
# overrides its neighbours' inflation, so a track can always leave a fine-pitch pad along its centreline
for ref, p, c, cx, cy, hw, hh in allpads:
    if c <= 0:
        continue
    ep = p.GetDrillSize().x == 0 and 4 * hw * hh >= 1.0 and ref[:1] in "UQI"
    sw, sh = max(hw - 0.1, 0.0), max(hh - 0.1, 0.0)
    if hw >= hh:
        sw += 0.1
    else:
        sh += 0.1
    for li, L in enumerate(LAYERS):
        if not p.IsOnLayer(L):
            continue
        for k, x, y in cells((cx - hw, cy - hh, cx + hw, cy + hh), 0.1):
            if abs(x - cx) <= sw + R / 2 and abs(y - cy) <= sh + R / 2:
                if cl[li][k] not in (0, c):
                    ovr[li][k] = 1
                cl[li][k] = c
            if p.GetDrillSize().x == 0 and not ep and abs(x - cx) <= hw and abs(y - cy) <= hh:
                padf[li][k] = 1


def paint_track(li, c, a, e, w, extra=0.0):
    r = w / 2
    paint(li, c, seg_dist(a, e, r), (min(a[0], e[0]) - r, min(a[1], e[1]) - r, max(a[0], e[0]) + r, max(a[1], e[1]) + r), extra=extra)


def paint_via(c, x, y):
    for li in range(len(LAYERS)):
        r = VIA_D / 2
        paint(li, c, lambda px, py: math.hypot(px - x, py - y) - r, (x - r, y - r, x + r, y + r))
    add_hole(x, y, VIA_DR / 2)


items = {}       # net code -> [("pad", ref, pad) | ("trk", li, a, e) | ("via", x, y)]
for ref, p, c, *_ in allpads:
    if c > 0:
        items.setdefault(c, []).append(("pad", ref, p))
for t in b.GetTracks():
    n = t.GetNetname()
    c = ncode(n) if n else -1
    if t.GetClass() == "PCB_VIA":
        x, y = mm(t.GetPosition().x), mm(t.GetPosition().y)
        paint_via(c, x, y)
        items.setdefault(c, []).append(("via", x, y))
        continue
    if t.GetLayer() not in LAYERS:
        continue
    li = LAYERS.index(t.GetLayer())
    a, e = (mm(t.GetStart().x), mm(t.GetStart().y)), (mm(t.GetEnd().x), mm(t.GetEnd().y))
    paint_track(li, c, a, e, mm(t.GetWidth()), RF_EXTRA if "_ANT" in n and li == 0 else 0.0)
    items.setdefault(c, []).append(("trk", li, a, e, mm(t.GetWidth())))

# --- L5 pours for plane drops ---
L5 = []
for z in b.Zones():
    if z.GetLayer() == pcbnew.In4_Cu and z.GetZoneName().startswith("plan:"):
        zb = z.GetBoundingBox()
        L5.append((z.GetNetname(), (mm(zb.GetLeft()), mm(zb.GetTop()), mm(zb.GetRight()), mm(zb.GetBottom())), z.GetAssignedPriority()))
PLANES = {"GND"} | {n for n, _, _ in L5}


def plane_at(x, y):
    best = None
    for n, (x0, y0, x1, y1), pr in L5:
        if x0 + 0.4 <= x <= x1 - 0.4 and y0 + 0.4 <= y <= y1 - 0.4 and (best is None or pr > best[1]):
            best = (n, pr)
    return best[0] if best else None


def on_plane(n, x, y):
    return n == "GND" or plane_at(x, y) == n


def ring(r, k=16):
    return [(r * math.cos(2 * math.pi * q / k), r * math.sin(2 * math.pi * q / k)) for q in range(k)]


RINGS = {}


def ok_at(li, x, y, c, w):
    o = cl[li]
    k = K(x, y)
    if k < 0 or o[k] not in (0, c):
        return False
    if w > 0.2 + 1e-9:
        r = (w - 0.2) / 2
        if ovr[li][k]:
            return False
        for dx, dy in RINGS.setdefault(w, ring(r) + ring(r / 2, 8)):
            kk = K(x + dx, y + dy)
            if kk < 0 or o[kk] not in (0, c) or ovr[li][kk]:
                return False
    return True


VRING = [(0, 0)] + ring(0.1, 8) + ring(0.2, 16)
PRING = [(0, 0)] + ring(0.15, 8) + ring(0.3, 16)


def via_ok(x, y, c):
    for li in range(len(LAYERS)):
        for dx, dy in VRING:
            kk = K(x + dx, y + dy)
            if kk < 0 or cl[li][kk] not in (0, c) or ovr[li][kk]:
                return False
        for dx, dy in PRING:
            kk = K(x + dx, y + dy)
            if kk < 0 or padf[li][kk]:
                return False
    gx, gy = int(x // 2), int(y // 2)
    for ax in (gx - 1, gx, gx + 1):
        for ay in (gy - 1, gy, gy + 1):
            for hx, hy, hr in holes.get((ax, ay), ()):
                if math.hypot(hx - x, hy - y) < hr + VIA_DR / 2 + HOLE_CLR:
                    return False
    return True


def search(c, ox, oy, starts, goal, h, w, box, layers=(0, 1, 2), max_nodes=300000, want_via=False):
    """A* on the lattice (ox + i*G, oy + j*G). starts: [li]. goal(li, x, y). Returns [(li, x, y)] or None."""
    def P(i, j):
        return ox + i * G, oy + j * G
    i0, j0, i1, j1 = box
    best, prev, q = {}, {}, []
    for li in starts:
        if w > 0.2 + 1e-9 and not ok_at(li, ox, oy, c, w):
            continue              # a wide track cannot start on this pad: the caller retries at 0.2 mm
        s = (li, 0, 0, 8)
        best[s] = 0.0
        heapq.heappush(q, (h(ox, oy), 0.0, s, None))
    n = 0
    while q:
        f, g, s, p = heapq.heappop(q)
        if g > best.get(s, 1e18) + 1e-9 or s in prev:
            continue
        prev[s] = p
        li, i, j, d = s
        x, y = P(i, j)
        if goal(li, x, y):
            path, t = [], s
            while t is not None:
                path.append((t[0],) + P(t[1], t[2]))
                t = prev[t]
            return path[::-1]
        n += 1
        if n > max_nodes:
            return None
        for k in (range(8) if d == 8 else ((d + 7) % 8, d, (d + 1) % 8)):
            di, dj = DIRS[k]
            ii, jj = i + di, j + dj
            if not (i0 <= ii <= i1 and j0 <= jj <= j1):
                continue
            nx_, ny_ = P(ii, jj)
            if not ok_at(li, nx_, ny_, c, w):
                continue
            ng = g + (1.41421 if k % 2 else 1.0) * G * LCOST[li] + (TURN if d not in (8, k) else 0.0)
            t = (li, ii, jj, k)
            if ng < best.get(t, 1e18):
                best[t] = ng
                heapq.heappush(q, (ng + h(nx_, ny_), ng, t, s))
        if len(layers) > 1 and via_ok(x, y, c):
            for lj in layers:
                if lj != li:
                    t = (lj, i, j, 8)
                    ng = g + VIA_COST
                    if ng < best.get(t, 1e18):
                        best[t] = ng
                        heapq.heappush(q, (ng + h(x, y), ng, t, s))
    return None


new_items = []


def add_via(c, x, y):
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
    v.SetWidth(MM(VIA_D))
    v.SetDrill(MM(VIA_DR))
    v.SetNet(b.FindNet(name_of[c]))
    new_items.append(v)
    paint_via(c, x, y)
    items[c].append(("via", x, y))


def lay(c, path, w):
    k = 0
    while k < len(path) - 1:
        li, x, y = path[k]
        if path[k + 1][0] != li:
            add_via(c, x, y)
            k += 1
            continue
        m = k + 1
        d = (round((path[m][1] - x) / G), round((path[m][2] - y) / G))
        while m + 1 < len(path) and path[m + 1][0] == li and (round((path[m + 1][1] - path[m][1]) / G), round((path[m + 1][2] - path[m][2]) / G)) == d:
            m += 1
        a, e = (x, y), (path[m][1], path[m][2])
        tr = pcbnew.PCB_TRACK(b)
        tr.SetStart(pcbnew.VECTOR2I(MM(a[0]), MM(a[1])))
        tr.SetEnd(pcbnew.VECTOR2I(MM(e[0]), MM(e[1])))
        tr.SetWidth(MM(w))
        tr.SetLayer(LAYERS[li])
        tr.SetNet(b.FindNet(name_of[c]))
        new_items.append(tr)
        paint_track(li, c, a, e, w)
        items[c].append(("trk", li, a, e, w))
        k = m


def touch(a, bb_):
    """Do two items of one net touch?"""
    def pt_in(it, x, y, li=None):
        if it[0] == "pad":
            p = it[2]
            return (li is None or p.IsOnLayer(LAYERS[li])) and p.HitTest(pcbnew.VECTOR2I(MM(x), MM(y)))
        if it[0] == "via":
            return math.hypot(it[1] - x, it[2] - y) <= VIA_D / 2
        return (li is None or li == it[1]) and seg_dist(it[2], it[3], it[4] / 2)(x, y) <= 1e-6
    if a[0] == "pad" and bb_[0] == "pad":
        return False
    if a[0] == "pad" or (a[0] == "via" and bb_[0] == "trk"):
        a, bb_ = bb_, a
    if a[0] == "trk":
        return pt_in(bb_, *a[2], a[1]) or pt_in(bb_, *a[3], a[1]) or (bb_[0] == "trk" and bb_[1] == a[1] and (pt_in(a, *bb_[2], a[1]) or pt_in(a, *bb_[3], a[1])))
    return pt_in(bb_, a[1], a[2])          # via against via or pad


def tree_of(c, root):
    """Items joined to root (an item index), through copper and, for plane nets, through plane vias."""
    its = items[c]
    n = name_of[c]
    plane = n in PLANES
    seen, todo = {root}, [root]
    while todo:
        u = todo.pop()
        for v in range(len(its)):
            if v in seen:
                continue
            if touch(its[u], its[v]) or (plane and its[u][0] == "via" and its[v][0] == "via" and on_plane(n, its[u][1], its[u][2])
                                          and on_plane(n, its[v][1], its[v][2])):
                seen.add(v)
                todo.append(v)
    return seen


def goal_cells(c, tree):
    out = set()
    for v in tree:
        it = items[c][v]
        if it[0] == "pad":
            p = it[2]
            pb = p.GetBoundingBox()
            box = (mm(pb.GetLeft()), mm(pb.GetTop()), mm(pb.GetRight()), mm(pb.GetBottom()))
            for li, L in enumerate(LAYERS):
                if p.IsOnLayer(L):
                    out |= {(li, k) for k, x, y in cells(box, 0) if p.HitTest(pcbnew.VECTOR2I(MM(x), MM(y)))}
        elif it[0] == "via":
            out |= {(li, k) for li in range(len(LAYERS)) for k, x, y in cells((it[1], it[2], it[1], it[2]), VIA_D / 2)
                    if math.hypot(x - it[1], y - it[2]) <= VIA_D / 2}
        else:
            f = seg_dist(it[2], it[3], it[4] / 2)
            a, e = it[2], it[3]
            out |= {(it[1], k) for k, x, y in cells((min(a[0], e[0]), min(a[1], e[1]), max(a[0], e[0]), max(a[1], e[1])), it[4] / 2)
                    if f(x, y) <= 0}
    return out


def pad_layers(p):
    return [li for li, L in enumerate(LAYERS) if p.IsOnLayer(L)]


def drop(c, p, w, start=None):
    """Shortest legal stub from pad p (on F.Cu) to a via that lands on this net's plane."""
    ox, oy = start or (mm(p.GetPosition().x), mm(p.GetPosition().y))
    n = name_of[c]
    S = int(3.0 / G)
    path = search(c, ox, oy, [0], lambda li, x, y: via_ok(x, y, c) and on_plane(n, x, y), lambda x, y: 0.0, w,
                  (-S, -S, S, S), layers=(0,), max_nodes=40000)
    if path is None:
        return False
    lay(c, path, w)
    add_via(c, path[-1][1], path[-1][2])
    return True


# --- neck-down escape (fine-pitch parts, DRU rule "fine-pitch escape"): 0.127 mm track at 0.1 mm clearance inside
# the courtyard, straight out of the pad along its long axis, used only where a 0.2 mm route cannot get out
NECK_W, NECK_CLR = 0.127, 0.1 + 0.005


def fine_parts():
    out = {}
    for f in b.GetFootprints():
        ps = [(mm(q.GetPosition().x), mm(q.GetPosition().y)) for q in f.Pads() if q.GetDrillSize().x == 0]
        if len(ps) >= 6 and min(math.dist(a, e) for i, a in enumerate(ps) for e in ps[i + 1:] if math.dist(a, e) > 0.01) <= 0.51:
            out[f.GetReference()] = f
    return out


FINE = fine_parts()
OTHER = [(c, cx, cy, hw, hh, p) for ref, p, c, cx, cy, hw, hh in allpads]


def neck_clear(c, a, e, li):
    """Exact clearance of a NECK_W segment a-e on layer li to every other net's pad, track and via."""
    f = seg_dist(a, e, NECK_W / 2)
    lo, hi = (min(a[0], e[0]) - 1, min(a[1], e[1]) - 1), (max(a[0], e[0]) + 1, max(a[1], e[1]) + 1)
    for oc, cx, cy, hw, hh, p in OTHER:
        if oc == c or not p.IsOnLayer(LAYERS[li]) or not (lo[0] < cx < hi[0] and lo[1] < cy < hi[1]):
            continue
        # distance from the segment to the pad rectangle: sample the segment finely
        for s_ in range(41):
            x, y = a[0] + (e[0] - a[0]) * s_ / 40, a[1] + (e[1] - a[1]) * s_ / 40
            if rect_dist(cx, cy, hw, hh)(x, y) - NECK_W / 2 < NECK_CLR:
                return False
    for oc, its in items.items():
        if oc == c:
            continue
        for it in its:
            if it[0] == "trk" and it[1] == li:
                for s_ in range(41):
                    x, y = a[0] + (e[0] - a[0]) * s_ / 40, a[1] + (e[1] - a[1]) * s_ / 40
                    if seg_dist(it[2], it[3], it[4] / 2)(x, y) - NECK_W / 2 < NECK_CLR:
                        return False
            elif it[0] == "via" and f(it[1], it[2]) - VIA_D / 2 < NECK_CLR:
                return False
    return True


necks = []


def escape(c, ref, p):
    """Lay a neck-down from pad p out past its footprint's courtyard; return the end point or None."""
    f = FINE.get(ref)
    if f is None or not p.IsOnLayer(pcbnew.F_Cu):
        return None
    cx, cy = mm(p.GetPosition().x), mm(p.GetPosition().y)
    fx, fy = mm(f.GetPosition().x), mm(f.GetPosition().y)
    pb = p.GetBoundingBox()
    if pb.GetWidth() >= pb.GetHeight():
        d = (1.0 if cx >= fx else -1.0, 0.0)
    else:
        d = (0.0, 1.0 if cy >= fy else -1.0)
    cy_ = f.GetCourtyard(pcbnew.F_CrtYd).BBox() if f.GetCourtyard(pcbnew.F_CrtYd).OutlineCount() else f.GetBoundingBox(False)
    edge = (mm(cy_.GetRight()) - cx if d[0] > 0 else cx - mm(cy_.GetLeft())) if d[0] else \
           (mm(cy_.GetBottom()) - cy if d[1] > 0 else cy - mm(cy_.GetTop()))
    for extra in (0.15, 0.3, 0.5, 0.8, 1.2):
        e = (cx + d[0] * (edge + extra), cy + d[1] * (edge + extra))
        if os.environ.get("MAZE_DEBUG"):
            print("escape", ref, p.GetNumber(), d, round(edge, 2), extra, ok_at(0, e[0], e[1], c, 0.2), neck_clear(c, (cx, cy), e, 0))
        if ok_at(0, e[0], e[1], c, 0.2) and neck_clear(c, (cx, cy), e, 0):
            tr = pcbnew.PCB_TRACK(b)
            tr.SetStart(pcbnew.VECTOR2I(MM(cx), MM(cy)))
            tr.SetEnd(pcbnew.VECTOR2I(MM(e[0]), MM(e[1])))
            tr.SetWidth(MM(NECK_W))
            tr.SetLayer(pcbnew.F_Cu)
            tr.SetNet(b.FindNet(name_of[c]))
            new_items.append(tr)
            paint_track(0, c, (cx, cy), e, NECK_W)
            items[c].append(("trk", 0, (cx, cy), e, NECK_W))
            necks.append(f"{name_of[c].split('/')[-1]} {ref}.{p.GetNumber()}")
            return e
    return None


def connect(c, idx, tree, w, start=None):
    p = items[c][idx][2]
    ox, oy = start or (mm(p.GetPosition().x), mm(p.GetPosition().y))
    gc = goal_cells(c, tree)
    if not gc:
        return False
    pts = []
    for li, k in list(gc)[:: max(1, len(gc) // 16)]:
        pts.append((X0 + (k % NX) * R, Y0 + (k // NX) * R))
    xs, ys = [x for x, _ in pts] + [ox], [y for _, y in pts] + [oy]
    m = 4.0
    box = (int((min(xs) - m - ox) / G), int((min(ys) - m - oy) / G), int((max(xs) + m - ox) / G) + 1, int((max(ys) + m - oy) / G) + 1)

    def h(x, y):
        return min(max(abs(x - a), abs(y - q)) + 0.41421 * min(abs(x - a), abs(y - q)) for a, q in pts)

    for ww in ([w, 0.2] if w > 0.2 else [w]):
        path = search(c, ox, oy, [0] if start else pad_layers(p), lambda li, x, y: (li, K(x, y)) in gc, h, ww, box)
        if path:
            lay(c, path, ww)
            return True
    if start is None:
        mark = (len(new_items), len(items[c]), len(necks))
        e = escape(c, items[c][idx][1], p)
        if e:
            if connect(c, idx, tree_of(c, next(iter(tree))), w, start=e):
                return True
            rollback(c, mark)
    return False


def rollback(c, mark):
    """Drop items laid since mark (the obstacle map keeps them: conservative)."""
    del new_items[mark[0]:]
    del items[c][mark[1]:]
    del necks[mark[2]:]


if os.environ.get("MAZE_MAP"):           # debug: ASCII centreline map around REF.PAD on F.Cu
    ref, num = os.environ["MAZE_MAP"].split(".")
    p = next(q for q in b.FindFootprintByReference(ref).Pads() if q.GetNumber() == num)
    c = ncode(p.GetNetname())
    px, py = mm(p.GetPosition().x), mm(p.GetPosition().y)
    for j in range(-40, 41, 2):
        print("".join("@" if (i, j) == (0, 0) else "." if cl[0][K(px + i * R, py + j * R)] == 0 else "o" if cl[0][K(px + i * R, py + j * R)] == c
                      else "#" for i in range(-60, 61, 2)))
    sys.exit(0)
# --- the stage ---
members = {r for t in T.TILES if t["name"] in STAGES[STAGE] for r in T.members(t)}
nets = sorted({p.GetNetname() for r in members for p in b.FindFootprintByReference(r).Pads() if p.GetNetname()})
done, failed = 0, []
for n in nets:
    if n.startswith("unconnected") or n not in PLANES:
        continue
    c = ncode(n)
    w = 0.4 if n == "GND" else WIDE.get(n, 0.3)
    for ref, p in pads_by_net.get(n, []):
        if ref not in members or p.GetDrillSize().x > 0 or not p.IsOnLayer(pcbnew.F_Cu):
            continue
        if not on_plane(n, mm(p.GetPosition().x), mm(p.GetPosition().y)):
            continue
        idx = next(i for i, it in enumerate(items[c]) if it[0] == "pad" and it[2] is p)
        if any(items[c][v][0] == "via" for v in tree_of(c, idx)):
            continue
        if drop(c, p, w) or (w > 0.2 and drop(c, p, 0.2)):
            done += 1
            continue
        mark = (len(new_items), len(items[c]), len(necks))
        if (e := escape(c, ref, p)) and drop(c, p, 0.2, start=e):
            done += 1
            continue
        rollback(c, mark)
        vias = [i for i, it in enumerate(items[c]) if it[0] == "via" and on_plane(n, it[1], it[2])]
        if vias and connect(c, idx, tree_of(c, vias[0]), 0.2):     # join copper that already reaches the plane
            done += 1
        else:
            failed.append(f"{n} {ref}.{p.GetNumber()} (plane drop)")
for n in nets:
    if n == "GND" or n.startswith("unconnected"):
        continue
    if n not in PLANES and n.split("/")[-1] not in WIDE and any(r not in members for r, _ in pads_by_net.get(n, [])):
        continue                   # a signal that leaves the stage is routed with its own stage
    c = ncode(n)
    w = WIDE.get(n.split("/")[-1], 0.2)
    idxs = [i for i, it in enumerate(items[c]) if it[0] == "pad" and it[1] in members]
    if len(idxs) < 2 and n not in PLANES:
        continue
    # the root is the biggest pad (a passive), so fine-pitch pads are always the search start
    idxs.sort(key=lambda i: -items[c][i][2].GetBoundingBox().GetArea())
    root = idxs[0]
    if n in PLANES:
        vias = [i for i, it in enumerate(items[c]) if it[0] == "via" and on_plane(n, it[1], it[2])]
        root = vias[0] if vias else root
    for i in sorted(idxs, key=lambda i: math.dist((mm(items[c][i][2].GetPosition().x), mm(items[c][i][2].GetPosition().y)),
                                                   (mm(items[c][idxs[0]][2].GetPosition().x), mm(items[c][idxs[0]][2].GetPosition().y)))):
        tree = tree_of(c, root)
        if i in tree:
            continue
        if connect(c, i, tree, w):
            done += 1
        else:
            failed.append(f"{n.split('/')[-1]} {items[c][i][1]}.{items[c][i][2].GetNumber()}")
print(f"stage {STAGE}: {done} connections routed, {len(failed)} failed, {len(necks)} neck-downs: {' '.join(necks)}")
for f_ in failed:
    print("FAIL", f_)
if not DRY:
    for it in new_items:
        b.Add(it)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.Save(PCB)
print(f"{'would add' if DRY else 'added'} {sum(1 for it in new_items if it.GetClass() != 'PCB_VIA')} segments, "
      f"{sum(1 for it in new_items if it.GetClass() == 'PCB_VIA')} vias")
