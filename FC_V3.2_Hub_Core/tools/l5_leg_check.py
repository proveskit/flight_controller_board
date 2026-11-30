"""Gate: no L5 power pour is necked between its source and a heavy load (stage 5 review 3, M1).

KiCad python: l5_leg_check.py <board.kicad_pcb> [--list]
layer_plan.py joins the islands of VBUSP and RF_VCC by legs 4.0 mm wide (0.5 oz copper). Every via and through-hole
pad of another net that stands in a leg cuts an antipad out of it; a row of them across a leg is a neck. For each
pour in CUTS the filled copper is taken on a 0.1 mm grid and the minimum cut between the source's vias and each
load's vias is computed (maximum flow, four neighbours, one unit per cell edge: mm of copper a line separating the
two must cross; a neck that runs diagonally reads up to 1.41 times wide, as in the review's own measure). The gate
fails when a cut is under MIN_CUT. The legs as planned have 2.9 mm at their narrowest (one barrel of another net in
the 4.0 mm, where the leg has to pass a through-hole row), so MIN_CUT is that less 0.1 mm for the grid. The router's
leg rule (maze_route.py L5_LEG_MIN) keeps the net stages' vias from going below it; this gate holds every stage to
it, the bulk stage included. Sources and loads are tiles.L5_FEED; its third list is measured and printed, not gated.

The measure (grid, feeds, cells, min_cut, judge) reads rings and points in mm and no KiCad object: the planner runs the
same judge() on its virtual board (planner/planes.py). Only board() below reads a board.
"""
import math
import os
import sys
from collections import deque

MIN_CUT = 2.8
H = 0.1
REACH = 4.0          # vias of the pour within this of a part's pads on the net are that part's feed
CAP = 80             # a cut is not followed beyond this many units (8 mm): wide enough
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tiles as T  # noqa: E402

CUTS = T.L5_FEED      # pour -> (source part, gated loads, measured only)


def grid(rings):
    """A pour's filled copper on the grid: (x0, y0, nx, ny, bytearray). rings: every outline and hole of its fill, mm."""
    if not rings:
        return None
    x0, y0 = min(x for r in rings for x, _ in r), min(y for r in rings for _, y in r)
    x1, y1 = max(x for r in rings for x, _ in r), max(y for r in rings for _, y in r)
    nx, ny = int((x1 - x0) / H) + 2, int((y1 - y0) / H) + 2
    m = bytearray(nx * ny)
    for j in range(ny):
        y = y0 + (j + 0.5) * H
        xs = sorted(a[0] + (y - a[1]) * (e[0] - a[0]) / (e[1] - a[1]) for r in rings for a, e in zip(r, r[1:] + r[:1])
                    if (a[1] <= y < e[1]) or (e[1] <= y < a[1]))
        for xa, xb in zip(xs[0::2], xs[1::2]):
            ia, ib = max(0, math.ceil((xa - x0) / H - 0.5)), min(nx - 1, math.floor((xb - x0) / H - 0.5))
            if ib >= ia:
                m[j * nx + ia:j * nx + ib + 1] = b"\x01" * (ib - ia + 1)
    return x0, y0, nx, ny, m


def feeds(mine, pts, g):
    """The pour's vias and through-hole pads at a part: those of pts (every via and drilled pad of the net) within REACH
    of the part's pads on the net, mine (the nearest two at least)."""
    if not mine:
        return []
    pts = sorted({q for q in pts if cells([q], g)}, key=lambda q: (min(math.dist(q, p) for p in mine), q))
    return [q for n_, q in enumerate(pts) if n_ < 2 or min(math.dist(q, p) for p in mine) <= REACH]


def cells(pts, g, r=0.45):
    x0, y0, nx, ny, m = g
    out = set()
    for x, y in pts:
        for j in range(max(0, int((y - r - y0) / H)), min(ny, int((y + r - y0) / H) + 2)):
            for i in range(max(0, int((x - r - x0) / H)), min(nx, int((x + r - x0) / H) + 2)):
                if m[j * nx + i] and (x0 + (i + 0.5) * H - x) ** 2 + (y0 + (j + 0.5) * H - y) ** 2 <= r * r:
                    out.add(j * nx + i)
    return out


def min_cut(g, src, dst):
    """Maximum flow from the cells src to the cells dst over the pour (unit capacity per shared cell edge), capped at
    CAP, and the box of the saturated edges that separate them. Dinic on the grid; flow per directed edge in f."""
    x0, y0, nx, ny, m = g
    n = nx * ny
    OFF = (1, -1, nx, -nx)
    f = [bytearray(n) for _ in OFF]      # f[d][u] = 1: one unit flows from u along OFF[d]
    REV = (1, 0, 3, 2)
    src, dst = set(src), set(dst)
    if src & dst:
        return CAP, None

    def res(u, d):
        """Residual capacity of the edge u -> u + OFF[d] (capacity 1 each way: an undirected unit edge)."""
        v = u + OFF[d]
        if v < 0 or v >= n or not m[v] or (d < 2 and v // nx != u // nx):
            return 0
        return 1 - f[d][u] + f[REV[d]][v]
    flow = 0
    while flow < CAP:
        level = {u: 0 for u in src}
        q = deque(src)
        hit = False
        while q:
            u = q.popleft()
            if u in dst:
                hit = True
                continue
            for d in range(4):
                v = u + OFF[d]
                if v not in level and res(u, d) > 0:
                    level[v] = level[u] + 1
                    q.append(v)
        if not hit:
            xs = [(u % nx, u // nx) for u in level for d in range(4) if 0 <= u + OFF[d] < n and m[u + OFF[d]] and u + OFF[d] not in level
                  and not (d < 2 and (u + OFF[d]) // nx != u // nx)]
            box = (x0 + min(i for i, _ in xs) * H, y0 + min(j for _, j in xs) * H, x0 + (max(i for i, _ in xs) + 1) * H, y0 + (max(j for _, j in xs) + 1) * H) if xs else None
            return flow, box
        it = {}
        for s in sorted(src):
            while flow < CAP:
                path, u = [], s
                while u not in dst:      # depth-first along the level graph, dead ends pruned
                    d = it.get(u, 0)
                    while d < 4 and not (res(u, d) > 0 and level.get(u + OFF[d], -1) == level[u] + 1):
                        d += 1
                    it[u] = d
                    if d == 4:
                        if not path:
                            break
                        level[u] = -9
                        u, _ = path.pop()
                        continue
                    path.append((u, d))
                    u = u + OFF[d]
                if u not in dst:
                    break
                for u, d in path:
                    v = u + OFF[d]
                    if f[REV[d]][v]:
                        f[REV[d]][v] = 0
                    else:
                        f[d][u] = 1
                flow += 1
    return flow, None


def judge(pour, pads_at, pts_of, cuts=None, list_=False, say=print):
    """The gate on one board, real or virtual; returns the number of failures. pour(net): the rings of the net's filled
    L5 copper; pads_at(net, ref): the part's pads on the net; pts_of(net): the net's vias and drilled pads."""
    bad = 0
    for net, (source, loads, info) in (CUTS if cuts is None else cuts).items():
        g = grid(pour(net))
        if g is None:
            say(f"FAIL L5 leg {net}: no filled pour")
            bad += 1
            continue
        pts_net = pts_of(net)
        src = feeds(pads_at(net, source), pts_net, g)
        worst = None
        for ref in loads + info:
            pts = feeds(pads_at(net, ref), pts_net, g)
            if not src or not pts:
                say(f"FAIL L5 leg {net}: no via of the pour at {source if not src else ref}")
                bad += ref in loads or not src
                continue
            flow, box = min_cut(g, cells(src, g), cells(pts, g))
            w = flow * H
            gated = ref in loads
            if gated:
                worst = w if worst is None else min(worst, w)
            fail = gated and w < MIN_CUT - 1e-9
            bad += fail
            if list_ or fail:
                where = f" at ({box[0]:.1f}..{box[2]:.1f}, {box[1]:.1f}..{box[3]:.1f})" if box else ""
                say(f"{'FAIL ' if fail else ''}L5 leg {net} {source} -> {ref}{'' if gated else ' (not gated)'}: minimum cut "
                    f"{'%.1f mm or more' % w if flow >= CAP else '%.1f mm' % w}{where}")
        say(f"L5 leg {net}: minimum cut {source} to {len(loads)} loads {worst:.1f} mm (limit {MIN_CUT})" if worst is not None else f"L5 leg {net}: not measured")
    say(f"L5 leg check: {bad} failures")
    return bad


def short(n):
    return n.split("/")[-1]


def board(path):
    """(pour, pads_at, pts_of) of a board file, for judge()."""
    import pcbnew
    mm = pcbnew.ToMM
    b = pcbnew.LoadBoard(path)

    def pour(net):
        rings = []
        for z in sorted(b.Zones(), key=lambda z_: z_.GetZoneName()):
            if z.GetLayer() == pcbnew.In4_Cu and short(z.GetNetname()) == net and z.IsFilled() and not z.GetIsRuleArea():
                ps = pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(pcbnew.In4_Cu))
                ps.Unfracture()
                for i in range(ps.OutlineCount()):
                    for ring in [ps.Outline(i)] + [ps.Hole(i, k) for k in range(ps.HoleCount(i))]:
                        rings.append([(mm(ring.CPoint(q).x), mm(ring.CPoint(q).y)) for q in range(ring.PointCount())])
        return rings

    def pads_at(net, ref):
        f = b.FindFootprintByReference(ref)
        return [(mm(p.GetPosition().x), mm(p.GetPosition().y)) for p in f.Pads() if short(p.GetNetname()) == net] if f else []

    def pts_of(net):
        return [(mm(t.GetPosition().x), mm(t.GetPosition().y)) for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and short(t.GetNetname()) == net] + \
            [(mm(p.GetPosition().x), mm(p.GetPosition().y)) for f_ in b.GetFootprints() for p in f_.Pads() if p.GetDrillSize().x > 0 and short(p.GetNetname()) == net]
    return pour, pads_at, pts_of


if __name__ == "__main__":
    sys.exit(1 if judge(*board(sys.argv[1]), list_="--list" in sys.argv) else 0)
