"""Grid maze router for what the reference layouts leave open (layer plan F).

KiCad python: maze_route.py <board.kicad_pcb> <stage> [--dry]     (MAZE_ONLY=text routes only the nets holding it)
The locked reference copper (recipes.py, laid by route_recipes.py) is taken as given: its tracks, vias and pours are
obstacles to other nets and part of their own net's tree. For the stage's tiles (STAGES):
  - GND pads, and rail pads over their own L5 pour, drop a via to the plane (shortest legal stub)
  - every other connection is routed to the net's tree; a pad that already carries reference copper is continued
    from that copper's free ends and vias, never from partway along a lane
  - signals go first on 0.2 mm, the wide joins of plane-net pads standing off their pour last
Obstacles live on a 0.025 mm map of where a 0.2 mm track centreline may go (other copper inflated by the 0.2 mm
clearance + half a track + 0.0125 mm rounding). Each search walks a 0.1 mm lattice anchored on its start, so a track
leaves a fine-pitch pad exactly on its centreline. Moves are 0/45/90 degrees and a turn is 45 degrees at most (no
90-degree corners). Tracks go on F.Cu, In2.Cu (L3) and B.Cu (L6, costed up for short hops); L2/L4 GND and L5 power
carry no tracks. Vias 0.6 / 0.3 mm keep 0.25 mm hole spacing and stay out of SMD pads (IC thermal pads excepted).
The RF feeds keep 1 mm of extra air on F.Cu. 0.5 mm to the board edge. Wide nets (WIDE) fall back to 0.2 mm when
the wide track cannot get in. Failures are listed by net and pad.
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
SHADOW = 0.5         # extra cost per step inside the 0.25 mm margin of a track of the same net
TURN = 0.05
WIDE = {"VBUSP": 0.8, "VSOLAR": 0.8, "VSOLAR_INH": 0.8, "V_SOLAR_SENSE": 0.8, "RF_VCC": 0.8, "3v3SW": 0.8, "5vSW": 0.8,
        "Heater Output": 0.8, "DEPLOY1": 0.8, "DEPLOY2": 0.8, "PAYLOAD_BATT": 0.8, "ARM_RAIL": 0.8, "+3V3": 0.5,
        "PACK_RAW": 0.8, "CHG_SYS": 0.8, "PMID": 0.8, "SW1": 0.8, "SW2": 0.8, "PAYLOAD_PWR": 0.4,
        "F0_PWR": 0.4, "F1_PWR": 0.4, "F2_PWR": 0.4, "F3_PWR": 0.4, "F4_PWR": 0.4, "F5_PWR": 0.4}
VIA_SEP = 1.3        # vias of two different non-GND nets: their plane antipads must not merge into a slot (review B #2, #6)
NECK_OUT = 0.35      # a wide track leaves a narrow pad on a 0.2 mm stub this far past the pad end, then widens
STAGES = {"power": ["buck3v3", "buck5v", "charger", "deploy", "heater", "paybatt", "fsw0", "fsw1", "fsw2", "fsw3", "fsw4",
                    "fsw5", "fswp"],
          "mcu": ["mcu", "mcu_aux", "psram", "sdnand"],
          "radio": ["radio"],
          "sensors": ["i2cmux", "imu", "mag", "tmp_bt11", "tmp_bt12", "tmp_bt13", "tmp_bt14", "ntc_bt11", "rtc", "coin", "qwiic", "ilmadc"]}
# Stages that route named nets across the whole board (connector stage): net short name -> track width, mm. The 2 A
# outputs and the battery path run at 1.5 mm (stage 1 review: F.Cu or 1.5 mm and wider) and change layer on three
# vias (MULTI_VIA); face power and USB at 0.5 mm; VSOLAR collects six faces at 0.8 mm.
STAGE_NETS = {"outputs": {"VSOLAR": 0.8, "VSOLAR_INH": 1.5, "DEPLOY1": 1.5, "DEPLOY2": 1.5, "Heater Output": 1.5, "PAYLOAD_BATT": 1.5,
                          "PACK_RAW": 1.5, "B-": 1.5, "PACK-": 1.5, "Dir_Chrg_In": 1.0, "PAYLOAD_PWR": 0.5, "VBUS": 0.5,
                          "F0_PWR": 0.5, "F1_PWR": 0.5, "F2_PWR": 0.5, "F3_PWR": 0.5, "F4_PWR": 0.5, "F5_PWR": 0.5}}
MULTI_VIA = {"VSOLAR_INH", "DEPLOY1", "DEPLOY2", "Heater Output", "PAYLOAD_BATT", "PACK_RAW", "B-", "PACK-"}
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
tk = [array("i", [0]) * N for _ in LAYERS]     # tracks only, grown 0.25 mm: a new track of the same net pays to run in here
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


def add_hole(x, y, r, c=0):
    holes.setdefault((int(x // 2), int(y // 2)), []).append((x, y, r, c))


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
            add_hole(mm(p.GetPosition().x), mm(p.GetPosition().y), mm(p.GetDrillSize().x) / 2, c)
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
    rs = r + 0.25
    f = seg_dist(a, e, rs)
    for k, x, y in cells((min(a[0], e[0]) - rs, min(a[1], e[1]) - rs, max(a[0], e[0]) + rs, max(a[1], e[1]) + rs), 0.0):
        if f(x, y) <= 0:
            tk[li][k] = c
    paint(li, c, seg_dist(a, e, r), (min(a[0], e[0]) - r, min(a[1], e[1]) - r, max(a[0], e[0]) + r, max(a[1], e[1]) + r), extra=extra)


def paint_via(c, x, y):
    for li in range(len(LAYERS)):
        r = VIA_D / 2
        paint(li, c, lambda px, py: math.hypot(px - x, py - y) - r, (x - r, y - r, x + r, y + r))
    add_hole(x, y, VIA_DR / 2, c)


items = {}       # net code -> [("pad", ref, pad) | ("trk", li, a, e, w) | ("via", x, y) | ("zone", li, fill)]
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

# --- reference pours (route_recipes.py zones): copper of their net, and one item that joins what stands in them ---
zone_cells = {}      # item id -> {(li, cell)} cells well inside the fill, where a track may end


def raster(ps):
    """Cell indices inside a polygon set (even-odd scanline at the map pitch)."""
    rings = []
    for i in range(ps.OutlineCount()):
        for ring in [ps.Outline(i)] + [ps.Hole(i, k) for k in range(ps.HoleCount(i))]:
            rings.append([(mm(ring.CPoint(q).x), mm(ring.CPoint(q).y)) for q in range(ring.PointCount())])
    if not rings:
        return
    y0 = min(y for r_ in rings for _, y in r_)
    y1 = max(y for r_ in rings for _, y in r_)
    for j in range(max(0, int((y0 - Y0) / R)), min(NY - 1, int((y1 - Y0) / R) + 1) + 1):
        y = Y0 + j * R
        xs = sorted(a[0] + (y - a[1]) * (e[0] - a[0]) / (e[1] - a[1]) for r_ in rings for a, e in zip(r_, r_[1:] + r_[:1])
                    if (a[1] <= y < e[1]) or (e[1] <= y < a[1]))
        for xa, xb in zip(xs[0::2], xs[1::2]):
            for i in range(max(0, int((xa - X0) / R) + 1), min(NX - 1, int((xb - X0) / R)) + 1):
                yield j * NX + i


for z in b.Zones():
    if not z.GetZoneName().startswith("recipe:") or z.GetLayer() not in LAYERS or not z.IsFilled():
        continue
    li = LAYERS.index(z.GetLayer())
    c = ncode(z.GetNetname())
    ps = z.GetFilledPolysList(z.GetLayer())
    big, small = pcbnew.SHAPE_POLY_SET(ps), pcbnew.SHAPE_POLY_SET(ps)
    big.Inflate(MM(INF), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, MM(0.01))
    small.Deflate(MM(0.15), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, MM(0.01))
    for k in raster(big):
        v = cl[li][k]
        cl[li][k] = c if v in (0, c) else -1
    for k in raster(ps):
        cu[li][k] = c
    items.setdefault(c, []).append(("zone", li, ps))
    zone_cells[id(ps)] = {(li, k) for k in raster(small)}

# --- L5 pours for plane drops: a via reaches its net's pour where the fill, pulled back 0.25 mm, covers it ---
L5, L5_WIDE = {}, {}
for z in b.Zones():
    if z.GetLayer() == pcbnew.In4_Cu and z.GetZoneName().startswith("plan:") and z.IsFilled():
        for store, pull in ((L5, 0.1), (L5_WIDE, 0.6)):
            ps = pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(pcbnew.In4_Cu))
            ps.Unfracture()      # a filled polygon carries zero-width slits to its holes; deflating one cuts false gaps through vias in a row
            ps.Deflate(MM(pull), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, MM(0.01))
            store.setdefault(z.GetNetname(), []).append(ps)
PLANES = {"GND"} | set(L5)
_on = {}


def on_plane(n, x, y, new=False):
    """An existing via is on its pour where the fill covers it. A new via is only dropped where 0.6 mm of pour
    surrounds it, so it never lands on a sliver between other nets' antipads."""
    if n == "GND":
        return True
    k = (n, round(x, 3), round(y, 3), new)
    if k not in _on:
        q = pcbnew.VECTOR2I(MM(x), MM(y))
        _on[k] = any(ps.Contains(q) for ps in (L5_WIDE if new else L5).get(n, ()))
    return _on[k]


def ring(r, k=16):
    return [(r * math.cos(2 * math.pi * q / k), r * math.sin(2 * math.pi * q / k)) for q in range(k)]


RINGS = {}


def ok_at(li, x, y, c, w):
    o = cl[li]
    k = K(x, y)
    if k < 0:
        return False
    if o[k] not in (0, c):
        # its own copper is always walkable at 0.2 mm: reference lanes run 0.2 mm apart, inside each other's margin
        return cu[li][k] == c and w <= 0.2 + 1e-9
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


GNDC = None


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
            for hx, hy, hr, hc in holes.get((ax, ay), ()):
                dd = math.hypot(hx - x, hy - y)
                if dd < hr + VIA_DR / 2 + HOLE_CLR:
                    return False
                if hc != c and hc > 0 and c != GNDC and hc != GNDC and dd < VIA_SEP:
                    return False
    return True


def search(c, ox, oy, starts, goal, h, w, box, layers=(0, 1, 2), max_nodes=1500000, want_via=False, d0=8):
    """A* on the lattice (ox + i*G, oy + j*G). starts: [li]. goal(li, x, y). Returns [(li, x, y)] or None."""
    def P(i, j):
        return ox + i * G, oy + j * G
    i0, j0, i1, j1 = box
    best, prev, q = {}, {}, []
    for li in starts:
        if w > 0.2 + 1e-9 and not ok_at(li, ox, oy, c, w):
            continue              # a wide track cannot start on this pad: the caller retries at 0.2 mm
        s = (li, 0, 0, d0)      # d0: the direction the copper being continued arrives in (8 = free)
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
            if os.environ.get("MAZE_ONLY"):
                print("  search gave up at", n, "nodes")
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
            # beside or on a track of its own net: join it at an end, do not shadow it (not counted in the first 0.8 mm,
            # where two tracks leave one via or pad side by side and the cost would only buy a dogleg)
            if tk[li][K(nx_, ny_)] == c and (nx_ - ox) ** 2 + (ny_ - oy) ** 2 > 0.64:
                ng += SHADOW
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
            if STAGE in STAGE_NETS and name_of[c].split("/")[-1] in MULTI_VIA:      # only in a net stage: earlier stages stay as they were
                # a 2 A net changes layer on three vias: two more along the run it continues on, 0.9 and 1.8 mm on,
                # with the track of the layer it leaves carried over them
                lj, extra = path[k + 1][0], []
                for step in (9, 18):
                    m2 = k + 1 + step
                    if m2 < len(path) and all(q[0] == lj for q in path[k + 1:m2 + 1]) and via_ok(path[m2][1], path[m2][2], c):
                        extra.append(m2)
                for m2 in extra:
                    add_via(c, path[m2][1], path[m2][2])
                if extra:
                    lay(c, [(li, q[1], q[2]) for q in path[k + 1:extra[-1] + 1]], w)
            k += 1
            continue
        m = k + 1
        d = (round((path[m][1] - x) / G), round((path[m][2] - y) / G))
        while m + 1 < len(path) and path[m + 1][0] == li and (round((path[m + 1][1] - path[m][1]) / G), round((path[m + 1][2] - path[m][2]) / G)) == d:
            m += 1
        a, e = (x, y), (path[m][1], path[m][2])
        qa, qe = pcbnew.VECTOR2I(MM(a[0]), MM(a[1])), pcbnew.VECTOR2I(MM(e[0]), MM(e[1]))
        if any(it[0] == "pad" and it[2].IsOnLayer(LAYERS[li]) and it[2].HitTest(qa) and it[2].HitTest(qe) for it in items[c]):
            k = m           # both ends in one pad: the segment adds nothing but a stub that can stick out of the pad
            continue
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
    if a[0] == "zone" or bb_[0] == "zone":
        if a[0] != "zone":
            a, bb_ = bb_, a
        if bb_[0] == "zone":
            return False

        def in_zone(x, y):
            return a[2].Contains(pcbnew.VECTOR2I(MM(x), MM(y)), -1, MM(0.02))
        if bb_[0] == "pad":       # a pad the pour only overlaps is joined too: test the pad's middle and its four sides
            pb_ = bb_[2].GetBoundingBox()
            cx_, cy_, hw_, hh_ = mm(pb_.GetCenter().x), mm(pb_.GetCenter().y), mm(pb_.GetWidth()) / 2 - 0.08, mm(pb_.GetHeight()) / 2 - 0.08
            return bb_[2].IsOnLayer(LAYERS[a[1]]) and any(in_zone(cx_ + dx * hw_, cy_ + dy * hh_)
                                                           for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)))
        if bb_[0] == "via":
            return in_zone(bb_[1], bb_[2])
        return bb_[1] == a[1] and (in_zone(*bb_[2]) or in_zone(*bb_[3]))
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
        elif it[0] == "zone":
            out |= zone_cells[id(it[2])]
        elif it[0] == "via":
            out |= {(li, k) for li in range(len(LAYERS)) for k, x, y in cells((it[1], it[2], it[1], it[2]), VIA_D / 2)
                    if math.hypot(x - it[1], y - it[2]) <= VIA_D / 2}
        # a track is never a target itself: a search ends on a pad, a via or a pour, and a track is lengthened from
        # its own free end (connect), so no joint lands partway along a track or a grid step beside its end
    return out


def pad_layers(p):
    return [li for li, L in enumerate(LAYERS) if p.IsOnLayer(L)]


def drop(c, p, w, start=None):
    """Shortest legal stub from pad p (on F.Cu) to a via that lands on this net's plane."""
    ox, oy = start or (mm(p.GetPosition().x), mm(p.GetPosition().y))
    n = name_of[c]
    S = int(3.0 / G)
    path = search(c, ox, oy, [0], lambda li, x, y: via_ok(x, y, c) and on_plane(n, x, y, new=True), lambda x, y: 0.0, w,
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


def neck_out(c, ref, p):
    """A 0.2 mm stub straight out of pad p along its long axis to NECK_OUT past its end; returns the end or None."""
    f = b.FindFootprintByReference(ref)
    cx, cy = mm(p.GetPosition().x), mm(p.GetPosition().y)
    pb = p.GetBoundingBox()
    hw, hh = mm(pb.GetWidth()) / 2, mm(pb.GetHeight()) / 2
    fx, fy = mm(f.GetPosition().x), mm(f.GetPosition().y)
    if hw >= hh:
        d, L = ((1.0 if cx >= fx else -1.0), 0.0), hw + NECK_OUT
    else:
        d, L = (0.0, (1.0 if cy >= fy else -1.0)), hh + NECK_OUT
    e = (cx + d[0] * L, cy + d[1] * L)
    for li in pad_layers(p)[:1]:
        n = int(L / R) + 1
        if all(ok_at(li, cx + (e[0] - cx) * q / n, cy + (e[1] - cy) * q / n, c, 0.2) for q in range(n + 1)):
            tr = pcbnew.PCB_TRACK(b)
            tr.SetStart(pcbnew.VECTOR2I(MM(cx), MM(cy)))
            tr.SetEnd(pcbnew.VECTOR2I(MM(e[0]), MM(e[1])))
            tr.SetWidth(MM(0.2))
            tr.SetLayer(LAYERS[li])
            tr.SetNet(b.FindNet(name_of[c]))
            new_items.append(tr)
            paint_track(li, c, (cx, cy), e, 0.2)
            items[c].append(("trk", li, (cx, cy), e, 0.2))
            return e
    return None


def connect(c, idx, tree, w, start=None):
    p = items[c][idx][2]
    ox, oy = start or (mm(p.GetPosition().x), mm(p.GetPosition().y))
    gc = goal_cells(c, tree)
    if os.environ.get("MAZE_ONLY"):
        print(f"  connect {items[c][idx][1]}.{p.GetNumber()} at ({ox:.2f},{oy:.2f}) to {len(tree)} items, {len(gc)} goal cells: "
              + " ".join(f"{items[c][v][0]}" + (f":{items[c][v][1]}" if items[c][v][0] == "pad" else "") for v in sorted(tree)[:8]))
    if not gc:
        return False
    pts = []
    for li, k in list(gc)[:: max(1, len(gc) // 16)]:
        pts.append((X0 + (k % NX) * R, Y0 + (k // NX) * R))
    xs, ys = [x for x, _ in pts] + [ox], [y for _, y in pts] + [oy]
    if start is None:        # the search may start from the pad's own copper (a lane end, a via): the window holds those too
        for it in (items[c][v] for v in tree_of(c, idx)):
            for q in ([(it[1], it[2])] if it[0] == "via" else [it[2], it[3]] if it[0] == "trk" else []):
                xs.append(q[0])
                ys.append(q[1])
    m = 4.0
    box = (int((min(xs) - m - ox) / G), int((min(ys) - m - oy) / G), int((max(xs) + m - ox) / G) + 1, int((max(ys) + m - oy) / G) + 1)

    def h(x, y):
        return min(max(abs(x - a), abs(y - q)) + 0.41421 * min(abs(x - a), abs(y - q)) for a, q in pts)

    if start is None and len(tree_of(c, idx)) == 1:
        # a bare pad: the tree is continued toward it from the tree's own free track ends and vias, so the joint lands
        # exactly on an end (a search arriving from the pad stops a grid step short of it)
        pad_cells = goal_cells(c, {idx})
        px_, py_ = mm(p.GetPosition().x), mm(p.GetPosition().y)
        outs_t = []
        for v in tree:
            it = items[c][v]
            if it[0] == "via":
                outs_t.append((it[1], it[2], (1, 2, 0), 8))
            elif it[0] == "trk":
                for q, o_ in ((it[2], it[3]), (it[3], it[2])):
                    if not any((o2[0] == "via" and math.hypot(o2[1] - q[0], o2[2] - q[1]) < 0.31) or
                               (o2[0] == "trk" and o2 is not it and o2[1] == it[1] and min(math.dist(q, o2[2]), math.dist(q, o2[3])) < 0.02) or
                               (o2[0] == "pad" and o2[2].HitTest(pcbnew.VECTOR2I(MM(q[0]), MM(q[1]))))
                               for o2 in (items[c][v2] for v2 in tree)):
                        outs_t.append((q[0], q[1], (it[1],), round(math.atan2(q[1] - o_[1], q[0] - o_[0]) / (math.pi / 4)) % 8))
        for sx, sy, sl, d_ in sorted(set(outs_t), key=lambda o_: math.hypot(o_[0] - px_, o_[1] - py_))[:4]:
            if math.hypot(sx - px_, sy - py_) > 12.0:
                break
            vb = (int((min(sx, px_) - 3.0 - sx) / G), int((min(sy, py_) - 3.0 - sy) / G), int((max(sx, px_) + 3.0 - sx) / G) + 1, int((max(sy, py_) + 3.0 - sy) / G) + 1)
            path = search(c, sx, sy, list(sl), lambda li, x, y: (li, K(x, y)) in pad_cells,
                          lambda x, y: max(abs(x - px_), abs(y - py_)) + 0.41421 * min(abs(x - px_), abs(y - py_)), 0.2, vb, d0=d_, max_nodes=200000)
            if path:
                lay(c, path, 0.2)
                return True
    if start is None:
        # a pad that already carries copper (reference lanes, vias) is continued from that copper's ends and vias,
        # never from the pad: leaving a lane partway along would make a mid-span joint
        outs = []
        comp = tree_of(c, idx)
        for v in comp:
            it = items[c][v]
            if it[0] == "via":
                outs.append((it[1], it[2], (1, 2, 0), 8))
            elif it[0] == "trk":
                for q, o_ in ((it[2], it[3]), (it[3], it[2])):
                    free_end = not any(
                        (o2[0] == "via" and math.hypot(o2[1] - q[0], o2[2] - q[1]) < 0.31) or
                        (o2[0] == "trk" and o2 is not it and o2[1] == it[1] and min(math.dist(q, o2[2]), math.dist(q, o2[3])) < 0.02) or
                        (o2[0] == "pad" and o2[2].HitTest(pcbnew.VECTOR2I(MM(q[0]), MM(q[1]))))
                        for o2 in (items[c][v2] for v2 in comp))
                    if free_end:
                        # leave a track end within 45 degrees of the way the track runs into it
                        ang = round(math.atan2(q[1] - o_[1], q[0] - o_[0]) / (math.pi / 4)) % 8
                        outs.append((q[0], q[1], (it[1],), ang))
            elif it[0] == "pad" and len(comp) > 1 and not any(
                    o2[0] == "trk" and any(it[2].HitTest(pcbnew.VECTOR2I(MM(q[0]), MM(q[1]))) for q in (o2[2], o2[3]))
                    for o2 in (items[c][v2] for v2 in comp)):
                pc_ = it[2].GetPosition()      # a pad on a pour, with no lane of its own, is a fair place to leave from
                outs.append((mm(pc_.x), mm(pc_.y), tuple(pad_layers(it[2])), 8))
        if outs:
            for sx, sy, sl, d_ in sorted(set(outs), key=lambda o_: h(o_[0], o_[1])):
                vb = (int((min(xs) - m - sx) / G), int((min(ys) - m - sy) / G), int((max(xs) + m - sx) / G) + 1, int((max(ys) + m - sy) / G) + 1)
                for ww in ([w, 0.2] if w > 0.2 else [w]):
                    path = search(c, sx, sy, list(sl), lambda li, x, y: (li, K(x, y)) in gc, h, ww, vb, d0=d_)
                    if path:
                        lay(c, path, ww)
                        return True
            if len(comp) > 1 and any(items[c][v][0] != "pad" for v in comp):
                return False
    for ww in ([w, 0.2] if w > 0.2 else [w]):
        path = search(c, ox, oy, [0] if start else pad_layers(p), lambda li, x, y: (li, K(x, y)) in gc, h, ww, box)
        if path:
            lay(c, path, ww)
            return True
        if ww > 0.2 and start is None and not ok_at(pad_layers(p)[0], ox, oy, c, ww):
            mark = (len(new_items), len(items[c]), len(necks))
            e = neck_out(c, items[c][idx][1], p)          # neck only at the pad, then the full width
            if e:
                path = search(c, e[0], e[1], pad_layers(p)[:1], lambda li, x, y: (li, K(x, y)) in gc, h, ww,
                              (int((min(xs) - m - e[0]) / G), int((min(ys) - m - e[1]) / G), int((max(xs) + m - e[0]) / G) + 1, int((max(ys) + m - e[1]) / G) + 1))
                if path:
                    lay(c, path, ww)
                    return True
                rollback(c, mark)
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
GNDC = ncode("GND")
STEPS = [(ref, target, opt) for t in T.TILES if t["name"] in STAGES.get(STAGE, ()) for ref, target, opt in t["steps"]]
HOT = ("input", "vin", "regn", "vbus", "pmid", "sys", "bat ", "bulk", "output capacitor", "bypass", "1 uf", "0.1 uf")


def pad_of(ref, num):
    return next(q for q in b.FindFootprintByReference(ref).Pads() if q.GetNumber() == num)


def strap(ref, gnd_pin):
    """F.Cu strap from a part's pad to the IC pin its rule names, on that pin's net: the GND return of a capacitor
    (TPS2595 p34, LT8610 Fig 4) and, for a decoupling capacitor, its supply pad to the supply pin, so pin and
    capacitor are joined by copper and share one plane via instead of meeting only through the planes."""
    pr, pn = gnd_pin.split(".")
    gp = pad_of(pr, pn)
    c = ncode(gp.GetNetname())
    tgt = next((i for i, it in enumerate(items.get(c, ())) if it[0] == "pad" and it[1] == pr and it[2].GetNumber() == pn), None)
    src = [i for i, it in enumerate(items[c]) if it[0] == "pad" and it[1] == ref]
    gp = items[c][tgt][2] if tgt is not None else gp
    if tgt is None or not src:
        return False
    tree = tree_of(c, tgt)
    if src[0] in tree:
        return True
    p = items[c][src[0]][2]
    gc = goal_cells(c, {tgt})
    ox, oy = mm(p.GetPosition().x), mm(p.GetPosition().y)
    gx, gy = mm(gp.GetPosition().x), mm(gp.GetPosition().y)
    if math.dist((ox, oy), (gx, gy)) > 4.0:
        if os.environ.get("MAZE_STRAP"):
            print(f"  strap {ref} to {gnd_pin}: {math.dist((ox, oy), (gx, gy)):.2f} mm apart, over the 4 mm limit")
        return False
    m = 1.5
    box = (int((min(ox, gx) - m - ox) / G), int((min(oy, gy) - m - oy) / G), int((max(ox, gx) + m - ox) / G) + 1, int((max(oy, gy) + m - oy) / G) + 1)
    for ww in (0.3, 0.2):
        path = search(c, ox, oy, [0], lambda li, x, y: (li, K(x, y)) in gc, lambda x, y: math.hypot(x - gx, y - gy), ww, box, layers=(0,), max_nodes=20000)
        if path:
            lay(c, path, ww)
            return True
    if os.environ.get("MAZE_STRAP"):
        print(f"  strap {ref} to {gnd_pin}: no F.Cu path ({math.dist((ox, oy), (gx, gy)):.2f} mm apart)")
    return False


if STAGE in STAGE_NETS:      # a net stage: every part that carries one of its nets, wherever it stands
    nets = sorted({p.GetNetname() for f in b.GetFootprints() for p in f.Pads() if p.GetNetname().split("/")[-1] in STAGE_NETS[STAGE]})
    members = {f.GetReference() for f in b.GetFootprints() for p in f.Pads() if p.GetNetname() in nets}
    WIDE.update(STAGE_NETS[STAGE])
else:
    members = {r for t in T.TILES if t["name"] in STAGES[STAGE] for r in T.members(t)}
    nets = sorted({p.GetNetname() for r in members for p in b.FindFootprintByReference(r).Pads() if p.GetNetname()})
done, failed = 0, []
straps = 0
RECIPE = {r for t in T.TILES if t.get("copper") for r in T.members(t)}
for ref, target, opt in STEPS:           # GND straps first, where no reference layout (recipes.py) already drew them
    if ref not in RECIPE and opt.get("gnd") and any(q.GetNetname() == "GND" for q in b.FindFootprintByReference(ref).Pads()):
        straps += strap(ref, opt["gnd"])
    if ref not in RECIPE and ref[0] == "C" and opt.get("gnd") and target and "." in target:     # decoupling: supply pad to the supply pin
        straps += strap(ref, target)
hot = {ref for ref, target, opt in STEPS if opt.get("gnd") and any(k in opt.get("rule", "").lower() for k in HOT)}
for n in nets:
    if n.startswith("unconnected") or n not in PLANES:
        continue
    c = ncode(n)
    w = 0.4 if n == "GND" else WIDE.get(n, 0.3)
    for ref, p in sorted(pads_by_net.get(n, []), key=lambda rp: rp[0][0] != "C"):     # capacitors first: the shared plane via lands at the capacitor
        if ref not in members or p.GetDrillSize().x > 0 or not p.IsOnLayer(pcbnew.F_Cu):
            continue
        if not on_plane(n, mm(p.GetPosition().x), mm(p.GetPosition().y), new=True):
            continue
        if any(q.GetDrillSize().x > 0 and q.GetNetname() == n and p.HitTest(q.GetPosition()) for q in p.GetParentFootprint().Pads()):
            continue                        # the footprint's own via-in-pad holes already tie this pad to the plane
        idx = next(i for i, it in enumerate(items[c]) if it[0] == "pad" and it[2] is p)
        nv = sum(1 for v in tree_of(c, idx) if items[c][v][0] == "via")
        want = 2 if (n == "GND" and (ref in hot or ref.startswith("U"))) else 1
        if nv >= want:
            continue
        if nv == 1:                         # a second via for a hot-loop capacitor or IC ground (review B #4)
            if drop(c, p, 0.3):
                done += 1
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
OWNER = {r: t["name"] for t in T.TILES for r in T.members(t)}


def route_group(n, c, w, idxs):
    global done
    if len(idxs) < 2 and n not in PLANES:
        return
    # the root is the biggest pad (a passive), so fine-pitch pads are always the search start
    idxs = sorted(idxs, key=lambda i: -items[c][i][2].GetBoundingBox().GetArea())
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


ONLY = os.environ.get("MAZE_ONLY")        # debug: route only the nets whose name holds this text
# signals first, on 0.2 mm; the wide joins of plane-net pads that stand off their pour go last, around them
for n in sorted(nets, key=lambda n_: (n_ in PLANES, n_.split("/")[-1] in WIDE, n_)):
    if n == "GND" or n.startswith("unconnected") or (ONLY and ONLY not in n):
        continue
    # a net that leaves the stage is joined among its in-stage pads here and finished with its own stage
    c = ncode(n)
    w = WIDE.get(n.split("/")[-1], 0.2)
    allidx = [i for i, it in enumerate(items[c]) if it[0] == "pad" and it[1] in members]
    leaves = any(r not in members for r, _ in pads_by_net.get(n, []))
    if n not in PLANES and n.split("/")[-1] not in WIDE:
        # a signal is only joined among pads that share a tile (EN pull-down, RILM, pull-ups, crystal and its
        # capacitors); what runs from tile to tile is bulk routing. A bus that visits four tiles or more (the shared
        # fault line, I2C) is left whole for the bulk-signal stage.
        if len({OWNER.get(r) for r, _ in pads_by_net.get(n, [])}) >= 4:
            continue
        groups = {}
        for i in allidx:
            groups.setdefault(OWNER.get(items[c][i][1]), []).append(i)
        groups = [g for g in groups.values() if len(g) >= 2]
    else:
        groups = [allidx]
    for idxs in groups:
        route_group(n, c, w, idxs)


print(f"stage {STAGE}: {done} connections routed, {straps} GND straps, {len(failed)} failed, {len(necks)} neck-downs: {' '.join(necks)}")
for f_ in failed:
    print("FAIL", f_)
if not DRY:
    for it in new_items:
        b.Add(it)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.Save(PCB)
print(f"{'would add' if DRY else 'added'} {sum(1 for it in new_items if it.GetClass() != 'PCB_VIA')} segments, "
      f"{sum(1 for it in new_items if it.GetClass() == 'PCB_VIA')} vias")
