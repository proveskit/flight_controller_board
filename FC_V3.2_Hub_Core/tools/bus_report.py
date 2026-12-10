"""Per-bus measures of the routed signal buses (buses.py), and their gate.

KiCad python: bus_report.py <board.kicad_pcb> [--check]
Per net: whether it is whole (every pad in one piece), routed length per layer, vias on the board and on the copper
path from the MCU's pad to each of its other pads (the most over those pads: every via counts, the drawn escape and
landing included; a via on a branch that no pad-to-pad path takes does not), the length it runs beside
another net (copper closer than PARALLEL_GAP, within 25 degrees of parallel, on one layer; summed over the net, so
an upper bound of its longest single run) and which net that is most, the length that does not lie over solid ground
(F.Cu over L2, L3 between L2 and L4; the net's own via antipads left out), and for B.Cu the L5 pours under it.
Per bus: the spread of routed length among its data lines, and the length the clock runs beside a net of another bus.
Differential pairs (buses.PAIRS): per line the length, the part that runs coupled at the pair's gap, the most copper
it has alone at one place (branches included; track copper inside a pad of the net is the pad and is left out), the
vias; the stubs (a track end in no pad, via or track of the net, a via one track reaches, a tee whose branch
buses.PAIRS does not name) and each named branch's length from its pad's edge; a named stub waiver (buses.PAIRS
stubs: one branch per line to the pads it names, each within its bound, the two matched, tapped at one place); whether
every via of one line has one of the other beside it. A pair in buses.PAIR_OPEN is listed while it is not whole.
Pair chains (buses.PAIR_CHAINS): per plug orientation the skew pad to pad, overall (MCU pad to connector pad) and per
section, the vias on that path and the length a line runs alone as one place through the series part; each against
its limit or the bound of its buses.PAIR_WAIVER entry.
--check exits 1 when a bus net is not whole (the nets of buses.LEFT_OPEN excepted: they are listed with the reason),
holds more vias on a pad-to-pad path than its bus allows (or than buses.VIA_WAIVER allows that net: each waiver is
printed with its reason, and one that is no longer needed fails too), or a clock runs beside another bus's net for
more than CLOCK_PARALLEL_MAX. route.sh runs it once the mcubus stage has run.
I2C buses (buses.I2C): per net the most vias on the copper path between pads of any two parts, the length it runs
side by side with the other line of its bus (printed only: the lines need not pair in this run), the length it runs
beside a fast or switching line (buses.I2C_FAST) closer than I2C_FAST_GAP, and an estimate of the net's capacitance
(routed length times I2C_PF_MM plus I2C_PF_PIN per device pin; resistors and connectors are not device pins) and of
its rise time with the fitted pull-up. --check fails on a net that is not whole (buses.I2C_OPEN and buses.SW_OPEN excepted, each by the pads it names: any other break fails), over
I2C_VIAS vias (but for the named waivers of I2C_VIA_WAIVER, each gated by its bound and its pad pair), beside a fast line for more than I2C_FAST_MAX, closer to its
partner than the gap's lower bound, inside a lane kept for later nets (I2C_RESERVED), or over I2C_PF_MAX.
Double escapes (review I, F5): each net of buses.DOUBLE_ESCAPE keeps two escape barrels at its MCU pad, joined on the pad's layer and again
off it; --check fails when a barrel or the second join is gone, and when a line hangs on one barrel without a named reason.
Connectivity cross-check (review G, G2 / G3): the via walk joins a track by its ends only, so every net it walked is held against KiCad's
own connectivity (the board's CONNECTIVITY_DATA): both must join the same pads, piece for piece, twin pads of one pin whose copper overlaps
taken as one land. --check fails on a difference and prints the net, the pads and both sources.
Nets of buses.SW_WHOLE (review T, T3): copper of an earlier stage that a group of recipes_sw.py lays again and that the walk cannot read (PACK-: a pour
over several pads). Each is held whole by KiCad's connectivity and to the count of vias its entry names: --check fails on a break, on more vias and on fewer.
"""
import math
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from buses import BUSES, BUS_OF, FAN, LEFT_OPEN, VIA_WAIVER, PARALLEL_GAP, CLOCK_PARALLEL_MAX, PAIRS, PAIR_OPEN, PAIR_CHAINS, PAIR_WAIVER  # noqa: E402
from buses import DOUBLE_ESCAPE, SW, SW_WHOLE, SW_OPEN, SW_VIAS, SW_VIAS_MOST, SW_VIA_WAIVER, SW_CHAIN, SW_LOAD, SW_LOAD_QUIET, SW_NOISY, SW_NOISY_GAP, SW_NOISY_MAX  # noqa: E402
from buses import NARROW_NETS, NARROW_WIDTH, NARROW_RULE, NARROW_ZONE  # noqa: E402
from buses import I2C, I2C_OPEN, I2C_VIAS, I2C_VIA_WAIVER, I2C_PAIR_GAP, I2C_FAST, I2C_FAST_GAP, I2C_FAST_MAX, I2C_PF_MM, I2C_PF_PIN, I2C_PF_MAX, I2C_PULLUP, I2C_RESERVED, reserved_hits  # noqa: E402

b = pcbnew.LoadBoard(sys.argv[1])
mm, MM = pcbnew.ToMM, pcbnew.FromMM
STEP = 0.1
ANTIPAD = 0.6       # a net's own via opens the planes this far round its centre: not counted as missing ground
LAYER = {pcbnew.F_Cu: "F", pcbnew.In2_Cu: "L3", pcbnew.B_Cu: "B"}
short = {}
pads, segs, vias = {}, {}, {}
for f in b.GetFootprints():
    for p in f.Pads():
        if p.GetNetname():
            pads.setdefault(p.GetNetname().split("/")[-1], []).append(p)
grid = {}      # (layer, 1 mm square) -> [(net, a, e, half width)]
for t in b.GetTracks():
    n = t.GetNetname().split("/")[-1]
    if t.GetClass() == "PCB_VIA":
        vias.setdefault(n, []).append((mm(t.GetPosition().x), mm(t.GetPosition().y), mm(t.GetWidth(pcbnew.F_Cu)) / 2))
        continue
    a, e = (mm(t.GetStart().x), mm(t.GetStart().y)), (mm(t.GetEnd().x), mm(t.GetEnd().y))
    sg = (n, a, e, mm(t.GetWidth()) / 2, t.GetLayer())
    segs.setdefault(n, []).append(sg)
    for i in range(int(min(a[0], e[0]) - 1), int(max(a[0], e[0]) + 1) + 1):
        for j in range(int(min(a[1], e[1]) - 1), int(max(a[1], e[1]) + 1) + 1):
            grid.setdefault((t.GetLayer(), i, j), []).append(sg)
fills = {}
for z in b.Zones():
    if z.IsFilled() and not z.GetIsRuleArea():
        for L in (pcbnew.In1_Cu, pcbnew.In3_Cu, pcbnew.In4_Cu):
            if z.IsOnLayer(L):
                fills.setdefault(L, []).append((z.GetNetname().split("/")[-1], z.GetFilledPolysList(L)))
conn = b.GetConnectivity()


def pdist(q, a, e):
    dx, dy = e[0] - a[0], e[1] - a[1]
    L = dx * dx + dy * dy
    u = 0.0 if L == 0 else max(0.0, min(1.0, ((q[0] - a[0]) * dx + (q[1] - a[1]) * dy) / L))
    return math.hypot(q[0] - a[0] - u * dx, q[1] - a[1] - u * dy)


def over(L, q, net=None):
    v = pcbnew.VECTOR2I(MM(q[0]), MM(q[1]))
    return [n for n, ps in fills.get(L, ()) if (net is None or n == net) and ps.Contains(v)]


GRAPH = {}      # net -> (pads, nodes, adj): every net path_vias has walked; reach_check() holds each against KiCad's connectivity


def copper_graph(n):
    """The copper of one net as path_vias walks it: (pads, nodes, adj), the pad on buses.FAN first. Pieces are joined where a track END lies on a
    track of its layer, in a via's land or in a pad of its layer, and where a via's centre lies in a pad. A join made only by the middle of a
    track (over a pad, over a via, across another track) is NOT seen here: reach_check() fails the gate when that leaves a pad out."""
    if n in GRAPH:
        return GRAPH[n]
    ps = sorted(pads.get(n, ()), key=lambda p: (p.GetParentFootprint().GetReference() != FAN, p.GetParentFootprint().GetReference(), p.GetNumber()))
    nodes = [("pad", p) for p in ps] + [("via", v) for v in vias.get(n, [])] + [("seg", s_) for s_ in segs.get(n, [])]
    adj = {i: set() for i in range(len(nodes))}

    def link(i, j):
        adj[i].add(j)
        adj[j].add(i)

    for i, (ki, a) in enumerate(nodes):
        for j, (kj, o) in enumerate(nodes):
            if j <= i:
                continue
            if ki == "pad" and kj == "via":
                hit = a.HitTest(pcbnew.VECTOR2I(MM(o[0]), MM(o[1])))
            elif ki == "pad" and kj == "seg":
                hit = a.IsOnLayer(o[4]) and any(a.HitTest(pcbnew.VECTOR2I(MM(q[0]), MM(q[1]))) for q in o[1:3])
            elif ki == "via" and kj == "seg":
                hit = any(math.dist(q, a[:2]) < a[2] for q in o[1:3])
            elif ki == "seg" and kj == "seg":
                hit = a[4] == o[4] and (any(pdist(q, o[1], o[2]) < o[3] + 1e-4 for q in a[1:3]) or any(pdist(q, a[1], a[2]) < a[3] + 1e-4 for q in o[1:3]))
            else:
                hit = False
            if hit:
                link(i, j)
    GRAPH[n] = ps, nodes, adj
    return GRAPH[n]


def path_vias(n, every=False):
    """Vias on the copper path from the net's pad on buses.FAN (its first pad if it has none there) to each other pad
    it reaches: (most, "pad count, pad count"). Pieces touch as copper_graph() joins them. Pads the copper does not reach yet are left out.
    every=True: the most over every pair of pads of two parts, and the pair that holds it: (most, "pad to pad")."""
    ps, nodes, adj = copper_graph(n)

    def from_pad(root):
        cost, todo = {root: 0}, [root]
        while todo:      # the copper of a net is a tree or close to one: relax until nothing changes
            i = todo.pop()
            for j in adj[i]:
                c = cost[i] + (nodes[j][0] == "via")
                if c < cost.get(j, 99):
                    cost[j] = c
                    todo.append(j)
        return cost

    if every == "chain":      # the tree that joins all parts with the fewest vias: its dearest edge, and the most from the first pad
        name = lambda p: f"{p.GetParentFootprint().GetReference()}.{p.GetNumber()}"
        ref = lambda p: p.GetParentFootprint().GetReference()
        costs = [from_pad(r) for r in range(len(ps))]
        edges = sorted((costs[r][i], r, i) for r in range(len(ps)) for i in range(r + 1, len(ps)) if i in costs[r] and ref(ps[i]) != ref(ps[r]))
        grp = {r: ref(ps[r]) for r in range(len(ps))}
        worst = (0, "no two parts joined")
        for c, r, i in edges:
            if grp[r] != grp[i]:
                old = grp[i]
                grp = {k: (grp[r] if g == old else g) for k, g in grp.items()}
                if c >= worst[0]:
                    worst = (c, f"{name(ps[r])} to {name(ps[i])}")
        far = max(((costs[0][i], name(ps[i])) for i in costs[0] if 0 < i < len(ps)), default=(0, "none"))
        return worst[0], worst[1], f"{far[0]} from {name(ps[0])} to {far[1]}"
    if every:
        name = lambda p: f"{p.GetParentFootprint().GetReference()}.{p.GetNumber()}"
        worst = (0, "no two parts joined")
        for r in range(len(ps)):
            cost = from_pad(r)
            for i in range(r + 1, len(ps)):
                if i in cost and ps[i].GetParentFootprint().GetReference() != ps[r].GetParentFootprint().GetReference() and cost[i] > worst[0]:
                    worst = (cost[i], f"{name(ps[r])} to {name(ps[i])}")
        return worst
    cost = from_pad(0)
    far = [(cost[i], f"{p.GetParentFootprint().GetReference()}.{p.GetNumber()}") for i, (k, p) in enumerate(nodes) if k == "pad" and i in cost and i > 0]
    return max((c for c, _ in far), default=0), ", ".join(f"{r} {c}" for c, r in far) or "no other pad reached"


def reach_check():
    """Every net path_vias has walked (GRAPH), held against KiCad's own connectivity: the pads the walk joins must be the pads KiCad joins,
    piece for piece. -> (failures, nets, twin lands). The unit is the LAND: pads of one pin of one part whose copper overlaps on a layer are one
    land in both sources (twin pads: two rectangles that draw one L-shaped land; the walk enters such a land by one of them and has no pad to
    pad join). Pads of one pin that do not touch (a card edge finger front and back) stay lands of their own."""
    fails, twins = [], []
    for n, (ps, nodes, adj) in sorted(GRAPH.items()):
        cu = [[L for L in b.GetEnabledLayers().CuStack() if p.IsOnLayer(L)] for p in ps]
        ref = [(p.GetParentFootprint().GetReference(), p.GetNumber()) for p in ps]

        def pieces(joins, size):      # union-find: [root of each item]
            up = list(range(size))

            def find(i):
                while up[i] != i:
                    up[i] = up[up[i]]
                    i = up[i]
                return i
            for i, j in joins:
                up[find(i)] = find(j)
            return [find(i) for i in range(size)]

        twin = [(i, j) for i in range(len(ps)) for j in range(i + 1, len(ps)) if ref[i] == ref[j]
                and any(ps[i].GetEffectiveShape(L).Collide(ps[j].GetEffectiveShape(L), 0) for L in cu[i] if L in cu[j])]
        land = pieces(twin, len(ps))
        many = {r for r in ref if len({land[i] for i in range(len(ps)) if ref[i] == r}) > 1}
        name = {}
        for i, p in enumerate(ps):      # a land's name: ref.pin, with its layer and place when the pin holds more than one land
            if land[i] not in name:
                name[land[i]] = "%s.%s" % ref[i] + (" (%s %.2f, %.2f)" % ("*" if len(cu[i]) > 1 else b.GetLayerName(cu[i][0]), mm(p.GetPosition().x), mm(p.GetPosition().y)) if ref[i] in many else "")
        twins += sorted({"%s.%s" % ref[i] for i, _ in twin})
        at = {p.m_Uuid.AsString(): i for i, p in enumerate(ps)}
        walk = pieces([(i, j) for i in adj for j in adj[i]] + twin, len(nodes))
        kicad = pieces([(i, at[o.m_Uuid.AsString()]) for i, p in enumerate(ps) for o in conn.GetConnectedItems(p) if o.GetClass() == "PAD" and o.m_Uuid.AsString() in at] + twin, len(ps))
        isl = lambda root: {frozenset(name[land[i]] for i in range(len(ps)) if root[i] == r) for r in set(root[:len(ps)])}
        w, k = isl(walk), isl(kicad)
        if w != k:
            txt = lambda s: " | ".join(sorted(", ".join(sorted(i)) for i in s))
            fails.append(f"connectivity {n}: the copper walk of path_vias and KiCad's connectivity join different pads; in pieces that differ: {', '.join(sorted(set().union(*(w ^ k))))}; "
                         f"the walk (track ends only): {txt(w - k)}; KiCad (pcbnew connectivity): {txt(k - w)}. A pad joined only by the middle of a track is not counted by the via gate")
    return fails, len(GRAPH), sorted(set(twins))


def pad_islands(n):
    """The pads of one net in connected pieces: [set of ref.pin@layer]. Pads at one place on one layer set are one pad."""
    def name(p):
        ls = [l for l in (pcbnew.F_Cu, pcbnew.B_Cu) if p.IsOnLayer(l)]
        return f"{p.GetParentFootprint().GetReference()}.{p.GetNumber()}@{'*' if len(ls) != 1 else b.GetLayerName(ls[0])}"
    left, out = {p.m_Uuid.AsString(): p for p in pads.get(n, [])}, []
    while left:
        u, p = next(iter(left.items()))
        grp = {u} | {o.m_Uuid.AsString() for o in conn.GetConnectedItems(p) if o.GetClass() == "PAD"}
        out.append({name(left[g]) for g in grp if g in left})
        for g in grp:
            left.pop(g, None)
    return out


def open_txt(named):
    return ", ".join(x if isinstance(x, str) else "(" + " ".join(x) + ")" for x in named)


def open_pads(n, named, table):
    """A net that is listed open (buses.I2C_OPEN, buses.SW_OPEN): (its loose pads, pieces, the failure or None). An entry names a pad
    that must stand alone, or a tuple of pads that must be one piece by themselves (a laid part of a chain not yet joined to the rest).
    Every other pad of the net must be in ONE piece, so a break anywhere else fails."""
    isl = [frozenset(i) for i in pad_islands(n)]
    want = {frozenset((x,) if isinstance(x, str) else x) for x in named}
    rest = [i for i in isl if i not in want]
    loose = sorted(p for i in isl if i in want for p in i)
    if len(rest) != 1 or want - set(isl):
        return loose, len(isl), f"{n} is open at other pads than {table} names: pieces " + " | ".join(", ".join(sorted(i)) for i in sorted(isl, key=len, reverse=True)[1:]) + f"; named {open_txt(named)}"
    return loose, len(isl), None


def measure(n, gap=PARALLEL_GAP):
    """One net: dict of its measures. gap: copper closer than this counts as beside."""
    out = dict(net=n, length={k: 0.0 for k in LAYER.values()}, vias=len(vias.get(n, ())), beside={}, off_ground=0.0, l5=set(), l5_cross=0)
    out["path"], out["path_to"] = path_vias(n)
    ps = pads.get(n, [])
    out["whole"] = bool(ps) and len({o.m_Uuid.AsString() for o in conn.GetConnectedItems(ps[0]) if o.GetClass() == "PAD"} |
                                    {ps[0].m_Uuid.AsString()}) >= len({(p.GetPosition().x, p.GetPosition().y, p.GetLayerSet().FmtHex()) for p in ps})
    for _, a, e, hw, L in segs.get(n, ()):
        ln = math.dist(a, e)
        out["length"][LAYER.get(L, "?")] = out["length"].get(LAYER.get(L, "?"), 0.0) + ln
        k = max(1, int(round(ln / STEP)))
        under = None
        for s in range(k + 1):
            q = (a[0] + (e[0] - a[0]) * s / k, a[1] + (e[1] - a[1]) * s / k)
            near = set()
            for o in grid.get((L, int(q[0]), int(q[1])), ()):
                if o[0] != n and pdist(q, o[1], o[2]) - o[3] - hw < gap - 1e-6:
                    lo = math.dist(o[1], o[2])
                    if ln > 1e-6 and lo > 1e-6 and abs(((e[0] - a[0]) * (o[2][0] - o[1][0]) + (e[1] - a[1]) * (o[2][1] - o[1][1])) / (ln * lo)) > 0.9:
                        near.add(o[0])
            for o in near:
                out["beside"][o] = out["beside"].get(o, 0.0) + ln / k
            if any(math.dist(q, v_[:2]) < ANTIPAD for v_ in vias.get(n, ())):
                continue
            if L == pcbnew.F_Cu and "GND" not in over(pcbnew.In1_Cu, q):
                out["off_ground"] += ln / k
            if L == pcbnew.In2_Cu and not ("GND" in over(pcbnew.In1_Cu, q) and "GND" in over(pcbnew.In3_Cu, q)):
                out["off_ground"] += ln / k
            if L == pcbnew.B_Cu:
                now = tuple(sorted(over(pcbnew.In4_Cu, q)))
                out["l5"].update(now)
                if under is not None and now != under:
                    out["l5_cross"] += 1
                under = now
    return out


def pair_measure(na, nb, gap, tol):
    """Two nets as a pair: per net the length, what of it runs coupled (on the other net's layer, parallel to it,
    edge to edge within gap + tol), the gaps met on the coupled part, and the most copper it has alone at one place:
    the uncoupled pieces that touch (end to end, in a via's land or on a pad) are one place, branches included."""
    out = {}
    for n, o_ in ((na, nb), (nb, na)):
        tot = cpl = 0.0
        gaps, pieces, at = [], [], {}      # pieces: uncoupled length each; at: junction -> pieces that end there
        up = {}

        def find(i):
            while up.get(i, i) != i:
                i = up[i]
            return i

        def junction(q, L):
            for i, v in enumerate(vias.get(n, ())):
                if math.dist(q, v[:2]) < v[2]:
                    return ("via", i)
            for p in pads.get(n, ()):
                if p.IsOnLayer(L) and p.HitTest(pcbnew.VECTOR2I(MM(q[0]), MM(q[1]))):
                    return ("pad", p.m_Uuid.AsString())
            return ("end", L, round(q[0], 3), round(q[1], 3))

        for _, a0, e0, hw, L in segs.get(n, ()):
            tot += math.dist(a0, e0)
            cut = clear_of_pads(n, L, a0, e0)
            if cut is None:
                continue
            a, e = cut
            ln = math.dist(a, e)
            k = max(1, int(round(ln / STEP)))
            cur = None
            for s in range(k):
                q = (a[0] + (e[0] - a[0]) * (s + 0.5) / k, a[1] + (e[1] - a[1]) * (s + 0.5) / k)
                g = gap_to(q, a, e, hw, L, (o_,))
                if g <= gap + tol + 1e-6:
                    cpl += ln / k
                    gaps.append(g)
                    cur = None
                    continue
                if cur is None:
                    cur = len(pieces)
                    pieces.append(0.0)
                    if s == 0:
                        at.setdefault(junction(a0, L), []).append(cur)
                pieces[cur] += ln / k
                if s == k - 1:
                    at.setdefault(junction(e0, L), []).append(cur)
        for group in at.values():
            for i in group[1:]:
                up[find(i)] = find(group[0])
        place = {}
        for i, x in enumerate(pieces):
            place[find(i)] = place.get(find(i), 0.0) + x
        out[n] = dict(length=tot, coupled=cpl, gap=(min(gaps), max(gaps)) if gaps else None, alone=max(place.values(), default=0.0), in_pads=tot - cpl - sum(pieces))
    return out


def in_pad(n, L, q):
    """q lies in a pad of net n on layer L: track copper there is the pad, not track."""
    v = pcbnew.VECTOR2I(MM(q[0]), MM(q[1]))
    return any(p.IsOnLayer(L) and p.HitTest(v) for p in pads.get(n, ()))


def clear_of_pads(n, L, a, e):
    """The piece of the track a-e of net n that lies outside the net's pads: (a', e'), each end moved out of the pad it
    stands in (to 1 um), or None when the whole track lies in a pad."""
    def out(p, q):
        if not in_pad(n, L, p):
            return p
        if in_pad(n, L, q) and in_pad(n, L, ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)):
            return None
        lo, hi = 0.0, 1.0      # lo in the pad, hi outside it (or the far end)
        if in_pad(n, L, q):
            hi = 0.5
        for _ in range(24):
            t = (lo + hi) / 2
            if in_pad(n, L, (p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t)):
                lo = t
            else:
                hi = t
        return (p[0] + (q[0] - p[0]) * hi, p[1] + (q[1] - p[1]) * hi)
    a2, e2 = out(a, e), out(e, a)
    if a2 is None or e2 is None or math.dist(a, a2) + math.dist(e, e2) >= math.dist(a, e):
        return None
    return a2, e2


def gap_to(q, a, e, hw, L, nets):
    """Edge-to-edge gap at q on the track a-e to the nearest track of nets that runs parallel to it on its layer (99.0: none)."""
    ln = math.dist(a, e)
    return min((pdist(q, o[1], o[2]) - o[3] - hw for n in nets for o in segs.get(n, ()) if o[4] == L and
                abs(((e[0] - a[0]) * (o[2][0] - o[1][0]) + (e[1] - a[1]) * (o[2][1] - o[1][1])) / (ln * math.dist(o[1], o[2]) or 1)) > 0.9), default=99.0)


def pad_name(p):
    return f"{p.GetParentFootprint().GetReference()}.{p.GetNumber()}"


def net_graph(n):
    """The copper of one net as points and edges. A point is a track end, (layer, x, y). An edge is a piece of track
    between two points (a track that another one ends on is cut there, so a tee is a point), or a hop between two
    points in one pad or one via land, as long as the straight line between them. Returns (edges, place): edges as
    (p, q, mm, half width or None for a hop), place[p] the pad names and via numbers p lies in (points that share one
    are one place on the board)."""
    sg = segs.get(n, [])
    ends = [(s_[4],) + q for s_ in sg for q in s_[1:3]]
    edges, place = [], {}
    for _, a, e, hw, L in sg:
        cut = [q[1:] for q in ends if q[0] == L and pdist(q[1:], a, e) < hw + 1e-4 and math.dist(q[1:], a) > 1e-3 and math.dist(q[1:], e) > 1e-3]
        line = [a] + sorted(set(cut), key=lambda q: math.dist(q, a)) + [e]
        edges += [((L,) + p, (L,) + q, math.dist(p, q), hw) for p, q in zip(line, line[1:])]
    for p in {x for ed in edges for x in ed[:2]}:
        v = pcbnew.VECTOR2I(MM(p[1]), MM(p[2]))
        place[p] = {("via", i) for i, o in enumerate(vias.get(n, ())) if math.dist(p[1:], o[:2]) < o[2]} | \
                   {("pad", pad_name(o)) for o in pads.get(n, ()) if o.IsOnLayer(p[0]) and o.HitTest(v)}
    pts = sorted(place)
    edges += [(p, q, math.dist(p[1:], q[1:]), None) for i, p in enumerate(pts) for q in pts[i + 1:] if place[p] & place[q]]
    return edges, place


def pad_path(n, start, end):
    """Shortest copper path of net n from pad start to pad end (names): (mm, vias, pieces, first point, last point), or
    None when the copper does not join them. The length runs from the track end in the one pad to the track end in
    the other; a pad or a via land crossed on the way counts as the straight line between the track ends in it.
    pieces: (p, q, mm, half width or None for such a crossing) in order."""
    edges, place = net_graph(n)
    adj = {}
    for p, q, ln, hw in edges:
        adj.setdefault(p, []).append((q, ln, hw))
        adj.setdefault(q, []).append((p, ln, hw))
    cost = {p: 0.0 for p in place if ("pad", start) in place[p]}
    prev, todo = {}, list(cost)
    while todo:
        p = todo.pop()
        for q, ln, hw in adj.get(p, ()):
            if cost[p] + ln < cost.get(q, 1e9) - 1e-9:
                cost[q], prev[q] = cost[p] + ln, (p, ln, hw)
                todo.append(q)
    there = [p for p in cost if ("pad", end) in place[p]]
    if not there:
        return None
    q = last = min(there, key=cost.get)
    pieces = []
    while q in prev:
        p, ln, hw = prev[q]
        pieces.append((p, q, ln, hw))
        q = p
    pieces.reverse()
    return cost[last], sum(1 for p, q_, _, hw in pieces if hw is None and p[0] != q_[0]), pieces, q, last


def stubs(n, branches, branch_max, waived=None):
    """The no-stub rule on one net of a pair: (failures, {branch pad: mm}, {branch pad: where it leaves the line}).
    Every end of the copper is a pad (a track end in no pad, via or track of the net is a stub, and so is a via that
    joins fewer than two tracks), and the copper less the branches named in buses.PAIRS (branches: pad -> reason, at
    most branch_max; waived: pad -> bound, the pads of a named stub waiver) is one line without a tee. A branch is
    measured from its pad's edge back to where it leaves the line: track copper inside a pad of the net is the pad."""
    waived = waived or {}
    edges, place = net_graph(n)
    up = {}

    def find(i):
        while up.get(i, i) != i:
            i = up[i]
        return i

    for p, tags in place.items():
        for t in tags:
            up[find(p)] = find(t)
    for i, o in enumerate(vias.get(n, ())):      # a via in a pad is that pad
        for p in pads.get(n, ()):
            if p.HitTest(pcbnew.VECTOR2I(MM(o[0]), MM(o[1]))):
                up[find(("via", i))] = find(("pad", pad_name(p)))
    arms = {}      # place -> [(place, mm)]
    for p, q, ln, hw in edges:
        if hw is not None and find(p) != find(q):
            cut = clear_of_pads(n, p[0], p[1:], q[1:])
            ln = math.dist(*cut) if cut else 0.0
            arms.setdefault(find(p), []).append((find(q), ln))
            arms.setdefault(find(q), []).append((find(p), ln))
    is_pad = {find(("pad", pad_name(p))) for p in pads.get(n, ())}
    xy = {find(p): p for p in sorted(place, reverse=True)}
    is_via = {find(("via", i)): o for i, o in enumerate(vias.get(n, ()))}

    def where(c):
        return f"({is_via[c][0]:.2f}, {is_via[c][1]:.2f})" if c in is_via else f"({xy[c][1]:.2f}, {xy[c][2]:.2f}) on {b.GetLayerName(xy[c][0])}"

    fails, got, tee = [], {}, {}
    for c in sorted(set(arms) | set(is_via), key=str):
        if len(arms.get(c, ())) < 2 and c not in is_pad:
            fails.append(f"{n} has a via at {where(c)} that joins fewer than two tracks ({len(arms.get(c, ()))}): a stub" if c in is_via
                         else f"{n} has a track end at {where(c)} that lies in no pad, via or track of the net: a stub")
    for r in sorted(set(branches) | set(waived)):
        c = find(("pad", r))
        if c not in is_pad or not arms.get(c):
            continue
        if len(arms[c]) != 1:
            fails.append(f"{n}: {r} is named as a branch in buses.PAIRS but the line runs on through it: the entry no longer holds")
            continue
        got[r], first = 0.0, True
        while len(arms[c]) == 1 and (first or c not in is_pad):
            o, ln = arms[c].pop()
            arms[o].remove((c, ln))
            got[r] += ln
            c, first = o, False
        tee[r] = (is_via[c][:2] if c in is_via else xy[c][1:], where(c))
        if r in waived and got[r] > waived[r] + 1e-6:
            fails.append(f"{n}: the stub to {r} is {got[r]:.2f} mm, over the bound {waived[r]} of its waiver")
        if r not in waived and got[r] > branch_max + 1e-6:
            fails.append(f"{n}: the branch to {r} is {got[r]:.2f} mm, over the {branch_max} a branch to a pad may be")
    fails += [f"{n} has a tee at {where(c)} ({len(a)} tracks meet): a branch that buses.PAIRS does not name" for c, a in sorted(arms.items(), key=str) if len(a) > 2]
    return fails, got, tee


def chain_measure(c, plug):
    """One pair chain (buses.PAIR_CHAINS) for one plug orientation: per line the pad-to-pad lengths of its sections,
    the length MCU pad to connector pad (the part between the two nets crossed as the straight line between the track
    ends in its pads), the vias on that path, and the length it runs away from the other line as one place through
    the series part, pad crossings included. None when a line is not joined."""
    out = {}
    for name, ln in c["lines"].items():
        other = [x for k, o in c["lines"].items() if k != name for x in (o["a"][0], o["b"][0])]
        a = pad_path(*ln["a"])
        end = ln["b"][2].format(plug)
        bb, m1, m2 = pad_path(ln["b"][0], ln["b"][1], end), pad_path(ln["b"][0], ln["b"][1], ln["mid"]), pad_path(ln["b"][0], ln["mid"], end)
        if not (a and bb and m1 and m2):
            return None
        body = math.dist(a[4][1:], bb[3][1:])
        runs = []      # (mm, coupled) along the line; the series part is one uncoupled entry
        for part in (a[2], [(a[4], bb[3], body, None)], bb[2]):
            for p, q, d, hw in part:
                k = max(1, int(round(d / STEP)))
                runs += [(d / k, hw is not None and gap_to(tuple(p[1 + i] + (q[1 + i] - p[1 + i]) * (s + 0.5) / k for i in (0, 1)), p[1:], q[1:], hw, p[0], other) <= c["gap"] + c["tol"] + 1e-6)
                         for s in range(k)]
        at = sum(max(1, int(round(d / STEP))) for _, _, d, _ in a[2])      # the series part's entry
        lo = hi = at
        while lo > 0 and not runs[lo - 1][1]:
            lo -= 1
        while hi + 1 < len(runs) and not runs[hi + 1][1]:
            hi += 1
        out[name] = {"MCU to R": a[0], "R to U36": m1[0], "U36 to J12": m2[0], "R to J12": bb[0], "body": body, "overall": a[0] + body + bb[0],
                     "vias": a[1] + bb[1], "alone": sum(x for x, _ in runs[lo:hi + 1])}
    return out


check = "--check" in sys.argv
bad, used = [], set()
for bus, v in BUSES.items():
    rows = [measure(n) for n in v["nets"] if n in pads]
    if all(r["net"] in LEFT_OPEN and not r["whole"] for r in rows):
        print(f"bus {bus}: left open ({len(rows)} nets): {LEFT_OPEN[rows[0]['net']]}")
        continue
    data = [sum(r["length"].values()) for r in rows if r["net"] in v["data"]]
    clk = next((r for r in rows if r["net"] == v["clock"]), None)
    foreign = {o: d for o, d in (clk["beside"] if clk else {}).items() if o in BUS_OF and BUS_OF[o] != bus}
    worst = max(foreign.items(), key=lambda kv: kv[1], default=("none", 0.0))
    print(f"bus {bus}: {len(rows)} nets, {sum(sum(r['length'].values()) for r in rows):.1f} mm, {sum(r['vias'] for r in rows)} vias (limit {v['vias']} per net, pad to pad)"
          + (f"; data length spread {max(data) - min(data):.1f} mm ({min(data):.1f} to {max(data):.1f})" if len(data) > 1 else "")
          + (f"; clock {v['clock']} beside another bus's net {worst[1]:.1f} mm ({worst[0]})" if clk else ""))
    for r in rows:
        w = max(r["beside"].items(), key=lambda kv: kv[1], default=("none", 0.0))
        print(f"  {r['net']}: {'whole' if r['whole'] else 'OPEN'}, {sum(r['length'].values()):.1f} mm (" + " ".join(f"{k} {x:.1f}" for k, x in r["length"].items() if x > 0)
              + f"), {r['path']} vias pad to pad ({r['path_to']}; {r['vias']} on the net), beside {w[0]} {w[1]:.1f} mm, not over solid ground {r['off_ground']:.1f} mm"
              + (f", L5 under B.Cu: {' '.join(sorted(r['l5'])) or 'none'} ({r['l5_cross']} edges crossed)" if r["length"]["B"] > 0 else ""))
        if not r["whole"] and r["net"] in LEFT_OPEN:
            print(f"    left open: {LEFT_OPEN[r['net']]}")
        elif not r["whole"]:
            bad.append(f"{r['net']} is not whole")
        lim = v["vias"]
        if r["net"] in VIA_WAIVER:
            lim, why = VIA_WAIVER[r["net"]]
            used.add(r["net"])
            print(f"    waiver: {r['net']} may hold {lim} vias pad to pad (bus {bus}: {v['vias']}): {why}")
            if r["path"] <= v["vias"] and r["whole"]:
                bad.append(f"{r['net']} holds {r['path']} vias pad to pad, within the {v['vias']} of bus {bus}: its waiver is not needed")
        if r["path"] > lim:
            bad.append(f"{r['net']} holds {r['path']} vias pad to pad ({r['path_to']}), over the {lim} it may")
    if worst[1] > CLOCK_PARALLEL_MAX:
        bad.append(f"clock {v['clock']} runs beside {worst[0]} for {worst[1]:.1f} mm, over {CLOCK_PARALLEL_MAX:.0f} mm")
bad += [f"waiver for {n_}, which is no net of a bus on this board" for n_ in sorted(set(VIA_WAIVER) - used)]
for name, v in PAIRS.items():
    na, nb = v["nets"]
    if na not in pads or nb not in pads:
        continue
    pm = pair_measure(na, nb, v["gap"], v["tol"])
    rows = {n: measure(n) for n in (na, nb)}
    left = v.get("open_pads", {})
    for n in (na, nb):      # whole without the pads the pair leaves open; one of those that is joined is a branch
        name_of = {p.m_Uuid.AsString(): f"{p.GetParentFootprint().GetReference()}.{p.GetNumber()}" for p in pads[n]}
        seed = next(p for p in pads[n] if name_of[p.m_Uuid.AsString()] not in left)
        on = {o.m_Uuid.AsString() for o in conn.GetConnectedItems(seed) if o.GetClass() == "PAD"} | {seed.m_Uuid.AsString()}
        rows[n]["whole"] = all(u in on for u, r in name_of.items() if r not in left)
        rows[n]["branch"] = sorted(r for u, r in name_of.items() if r in left and u in on)
    whole = all(r["whole"] for r in rows.values())
    print(f"pair {name}: {'whole' if whole else 'OPEN'}, gap {v['gap']} mm, {abs(pm[na]['length'] - pm[nb]['length']):.2f} mm between the lines' copper in all "
          f"(not the skew: that is measured pad to pad, below)")
    for n in (na, nb):
        m, r = pm[n], rows[n]
        print(f"  {n}: {m['length']:.1f} mm (" + " ".join(f"{k} {x:.1f}" for k, x in r["length"].items() if x > 0) + f"), coupled {m['coupled']:.1f} mm"
              + (f" at {m['gap'][0]:.3f} to {m['gap'][1]:.3f} mm" if m["gap"] else "") + f", alone {m['length'] - m['coupled']:.1f} mm (most at one place {m['alone']:.1f}), "
              f"{r['path']} vias pad to pad ({r['vias']} on the net), not over solid ground {r['off_ground']:.1f} mm")
    for r, why in sorted(left.items()):
        print(f"    pad left open: {r}: {why}")
    named = v.get("stubs", {})
    bound_of = {r: w["bound"] for w in named.values() for r in w["pads"]}
    stub_len, stub_tee = {}, {}
    for n in (na, nb):
        st, got, tee = stubs(n, v.get("branches", {}), v.get("branch_max", 0.0), bound_of)
        bad += [f"pair {name}: {x}" for x in st]
        for r, d in sorted(got.items()):
            if r in bound_of:
                stub_len[r], stub_tee[r] = (n, d), tee[r]
            else:
                print(f"    branch to a pad: {n} to {r} {d:.2f} mm (limit {v['branch_max']}): {v['branches'][r]}")
        if whole:
            bad += [f"pair {name}: {r} is named as a branch of {n} in buses.PAIRS and is no end of its copper: the entry no longer holds"
                    for r in sorted(v.get("branches", {})) if r in {pad_name(p) for p in pads[n]} and r not in got and not any(r in x for x in st)]
        far = [min((math.dist(o[:2], x[:2]) for x in vias.get(nb if n == na else na, ())), default=99.0) for o in vias.get(n, ())]
        if max(far, default=0.0) > v["via_pair"]:
            o = vias[n][far.index(max(far))]
            bad.append(f"pair {name}: {n}'s via at ({o[0]:.2f}, {o[1]:.2f}) has no via of the other line within {v['via_pair']} mm: the lines do not change layer together")
    for k, w in sorted(named.items()):      # a named stub waiver: one branch per line, tapped at one place, matched
        if any(r not in stub_len for r in w["pads"]):
            bad.append(f"pair {name}: stub waiver {k} names {' and '.join(r for r in w['pads'] if r not in stub_len)}, which no branch of the pair ends in: the waiver no longer holds")
            continue
        (ra, rb) = w["pads"]
        diff, apart = abs(stub_len[ra][1] - stub_len[rb][1]), math.dist(stub_tee[ra][0], stub_tee[rb][0])
        print(f"    stub waiver {k}: " + ", ".join(f"{stub_len[r][0]} to {r} {stub_len[r][1]:.2f} mm from the tee at {stub_tee[r][1]}" for r in w["pads"])
              + f" (bound {w['bound']}); the two differ by {diff:.2f} mm (limit {w['match']}); tees {apart:.2f} mm apart (limit {v['via_pair']}): {w['why']}")
        if diff > w["match"] + 1e-6:
            bad.append(f"pair {name}: the two lines of the stub {k} differ by {diff:.2f} mm, over {w['match']}")
        if apart > v["via_pair"] + 1e-6:
            bad.append(f"pair {name}: the stub {k} leaves the two lines {apart:.2f} mm apart, over {v['via_pair']}: not one tap")
    for n in (na, nb):
        for r in rows[n]["branch"]:
            bad.append(f"pair {name}: {r} is joined to {n}: a branch off the pair; its open_pads entry no longer holds")
    if not whole and name in PAIR_OPEN:
        print(f"    left open: {PAIR_OPEN[name]}")
        continue
    if whole and name in PAIR_OPEN:
        bad.append(f"pair {name} is whole: its PAIR_OPEN entry is not needed")
    if not whole:
        bad.append(f"pair {name} is not whole")
    if rows[na]["vias"] != rows[nb]["vias"]:
        bad.append(f"pair {name}: {na} holds {rows[na]['vias']} vias and {nb} {rows[nb]['vias']}: the lines do not change layer together")
    for n in (na, nb):
        if rows[n]["path"] > v["vias"]:
            bad.append(f"pair {name}: {n} holds {rows[n]['path']} vias pad to pad, over {v['vias']}")
        if pm[n]["alone"] > v["alone"] + 1e-6:
            bad.append(f"pair {name}: {n} has {pm[n]['alone']:.1f} mm away from the other line at one place, over {v['alone']}")
        if pm[n]["gap"] and pm[n]["gap"][0] < v["gap"] - v["tol"] - 1e-6:
            bad.append(f"pair {name}: {n} comes within {pm[n]['gap'][0]:.3f} mm of the other line, under {v['gap']}")
waived = set()


def held(key, got, limit, what):
    """One measure against its limit, or against the bound of its buses.PAIR_WAIVER entry: prints the waiver, fails on
    a board worse than the bound and on a waiver the board does not need."""
    w = PAIR_WAIVER.get(key)
    if w:
        waived.add(key)
        print(f"    waiver: {what} {round(got, 2):g}, over the rule's {limit} (bound {w[0]}): {w[1]}")
        if got <= limit + 1e-6:
            bad.append(f"{what} is {round(got, 2):g}, within the rule's {limit}: its waiver is not needed")
    if got > (w[0] if w else limit) + 1e-6:
        bad.append(f"{what} is {round(got, 2):g}, over {'the waiver bound ' + str(w[0]) if w else limit}")


for name, c in PAIR_CHAINS.items():
    (ka, kb) = c["lines"]
    for plug, why in c["plugs"].items():
        cm = chain_measure(c, plug)
        if cm is None:
            print(f"pair chain {name}, plug {plug}: not joined pad to pad")
            if not any(p in PAIR_OPEN for p in c["pairs"]):
                bad.append(f"pair chain {name}, plug {plug}: a line is not joined from the MCU's pad to the connector's")
            continue
        d = {k: abs(cm[ka][k] - cm[kb][k]) for k in cm[ka]}
        print(f"pair chain {name}, plug {plug} ({why}): skew pad to pad overall {d['overall']:.2f} mm (limit {c['skew']}); "
              + ", ".join(f"{k} {d[k]:.2f}" for k in ("MCU to R", "R to J12")) + f" (limit {c['skew']} per section); printed only: "
              + ", ".join(f"{k} {d[k]:.2f}" for k in ("R to U36", "U36 to J12")))
        for k in (ka, kb):
            m = cm[k]
            print(f"  {k}: {m['overall']:.2f} mm MCU pad to connector pad (" + ", ".join(f"{s} {m[s]:.2f}" for s in ("MCU to R", "body", "R to U36", "U36 to J12", "R to J12"))
                  + f"), {m['vias']} vias, alone as one place through the series part and the ESD part {m['alone']:.2f} mm (pad crossings and the part's body counted)")
        if d["overall"] > c["skew"] + 1e-6:
            bad.append(f"pair chain {name}, plug {plug}: the lines differ by {d['overall']:.2f} mm from the MCU's pad to the connector's pad, over {c['skew']}")
        for s in ("MCU to R", "R to J12"):
            held((name, "skew", f"{s}, plug {plug}"), d[s], c["skew"], f"pair chain {name}, plug {plug}: skew {s}")
        for k in (ka, kb):
            held((name, "alone", k), cm[k]["alone"], c["alone"], f"pair chain {name}, plug {plug}: {k} away from the other line as one place through the series part, mm")
            held((name, "vias", k), cm[k]["vias"], c["vias"], f"pair chain {name}, plug {plug}: {k} vias from the MCU's pad to the connector's pad")
bad += [f"waiver {k} names no measure of a pair chain on this board" for k in sorted(set(PAIR_WAIVER) - waived)]
# I2C buses (buses.I2C): per net the vias between any two parts, what it runs beside its partner (printed only) and
# beside a fast or switching line, the lanes kept for later nets; per net an estimate of its capacitance and rise time
fast = lambda o: any(k in o for k in I2C_FAST[0]) or o in I2C_FAST[1]
i2c_names = {n for v in I2C.values() for n in v["nets"]}
res_hits = {}
_i2c_trk, _i2c_via = [], []
for t in b.GetTracks():
    n = t.GetNetname().split("/")[-1]
    if n not in i2c_names:
        continue
    if t.Type() == pcbnew.PCB_VIA_T:
        p = t.GetPosition()
        _i2c_via.append((n, mm(p.x), mm(p.y), mm(t.GetWidth(pcbnew.F_Cu))))
    else:
        s, e = t.GetStart(), t.GetEnd()
        _i2c_trk.append((n, {pcbnew.In2_Cu: "L3", pcbnew.F_Cu: "F", pcbnew.B_Cu: "B"}.get(t.GetLayer()), (mm(s.x), mm(s.y)), (mm(e.x), mm(e.y)), mm(t.GetWidth())))
for n, what, kind, deep in reserved_hits(_i2c_trk, _i2c_via):
    res_hits.setdefault((n, what), []).append((kind, deep))
for (n, what), hs in sorted(res_hits.items()):
    bad.append(f"{n} has {len(hs)} items whose copper reaches into a lane kept for later nets ({what}): " + ", ".join(f"{k} {d_:.3f} mm in" for k, d_ in hs[:4]))
print(f"i2c reserved lanes: {len(I2C_RESERVED)} boxes (copper tested, not centre lines), {sum(len(h) for h in res_hits.values())} I2C items inside")
for name, v in I2C.items():
    nets = [n for n in v["nets"] if n in pads]
    rows = {n: measure(n, I2C_FAST_GAP) for n in nets}
    pm = pair_measure(nets[0], nets[1], I2C_PAIR_GAP[1], 0.0) if len(nets) == 2 else {}
    length = sum(sum(r["length"].values()) for r in rows.values())
    pins = {n: sum(1 for p in pads[n] if not p.GetParentFootprint().GetReference().startswith(("R", "J", "TP"))) for n in nets}
    pf = {n: sum(rows[n]["length"].values()) * I2C_PF_MM + pins[n] * I2C_PF_PIN for n in nets}
    print(f"i2c {name}: {len(nets)} nets, {length:.1f} mm, {sum(r['vias'] for r in rows.values())} vias (limit {I2C_VIAS} between any two parts; named waivers on this bus: {', '.join(n_ for n_ in nets if n_ in I2C_VIA_WAIVER) or 'none'})")
    for n in nets:
        r = rows[n]
        most, where = path_vias(n, every=True)
        sw = {o: d for o, d in r["beside"].items() if fast(o)}
        w = max(r["beside"].items(), key=lambda kv: kv[1], default=("none", 0.0))
        ws = max(sw.items(), key=lambda kv: kv[1], default=("none", 0.0))
        rise = 0.8473 * I2C_PULLUP * pf[n] * 1e-3
        print(f"  {n}: {'whole' if r['whole'] else 'OPEN'}, {sum(r['length'].values()):.1f} mm (" + " ".join(f"{k} {x:.1f}" for k, x in r["length"].items() if x > 0)
              + f"), {most} vias at most between two parts ({where}; {r['vias']} on the net)"
              + (f", beside its partner {pm[n]['coupled']:.1f} mm (printed only)" if pm else "")
              + f", beside {w[0]} {w[1]:.1f} mm, beside a fast line {ws[1]:.1f} mm ({ws[0]}; limit {I2C_FAST_MAX:g} at under {I2C_FAST_GAP}), not over solid ground {r['off_ground']:.1f} mm, "
              f"{pins[n]} device pins, {pf[n]:.0f} pF estimate, rise {rise:.0f} ns estimate with {I2C_PULLUP / 1000:g} k (300 ns: {'ok' if rise <= 300 else 'OVER'}, 1000 ns: {'ok' if rise <= 1000 else 'OVER'})"
              + (f", L5 under B.Cu: {' '.join(sorted(r['l5'])) or 'none'}" if r["length"]["B"] > 0 else ""))
        if not r["whole"] and n in I2C_OPEN:
            named, why = I2C_OPEN[n]
            loose, pieces, fail = open_pads(n, named, "I2C_OPEN")
            print(f"    left open: {', '.join(loose)} ({pieces} pieces; named open: {open_txt(named)}): {why}")
            if fail:
                bad.append(fail)
        elif not r["whole"]:
            bad.append(f"{n} is not whole")
        elif n in I2C_OPEN:
            bad.append(f"{n} is whole: its I2C_OPEN entry is not needed")
        if n in I2C_VIA_WAIVER:
            w_bound, w_pads, w_why = I2C_VIA_WAIVER[n]
            print(f"    via waiver: {most} vias between {where} (bound {w_bound}, named pair {' to '.join(w_pads)}): {w_why}")
            if most <= I2C_VIAS:
                bad.append(f"{n} holds {most} vias at most: its I2C_VIA_WAIVER entry is not needed")
            elif most > w_bound:
                bad.append(f"{n} holds {most} vias between two parts ({where}), over the {w_bound} its waiver allows")
            elif sorted(where.split(" to ")) != sorted(w_pads):
                bad.append(f"{n} holds {most} vias between {where}: its waiver names {' to '.join(w_pads)}")
        elif most > I2C_VIAS:
            bad.append(f"{n} holds {most} vias between two parts ({where}), over the {I2C_VIAS} it may")
        if ws[1] > I2C_FAST_MAX:
            bad.append(f"{n} runs beside the fast line {ws[0]} for {ws[1]:.1f} mm at under {I2C_FAST_GAP} mm, over {I2C_FAST_MAX:.0f} mm")
        if pm and pm[n]["gap"] and pm[n]["gap"][0] < I2C_PAIR_GAP[0] - 0.005:
            bad.append(f"{n} comes within {pm[n]['gap'][0]:.3f} mm of its partner, under {I2C_PAIR_GAP[0]}")
        if pf[n] > I2C_PF_MAX:
            bad.append(f"{n}: capacitance estimate {pf[n]:.0f} pF, over {I2C_PF_MAX}")
bad += [f"I2C_VIA_WAIVER names {n_}: no I2C net of buses.I2C" for n_ in sorted(I2C_VIA_WAIVER) if not any(n_ in v_["nets"] for v_ in I2C.values())]
# switch control and fault lines (buses.SW): per net whole, the vias between any two parts (per link of the chain for a
# shared line), what it runs beside, and for an ILM line the length beside a switching or clocked line
noisy = lambda o: "ILM" not in o and (any(k in o for k in SW_NOISY[0]) or o in SW_NOISY[1])
for name, v in SW.items():
    nets = [n for n in v["nets"] if n in pads]
    rows = {n: measure(n, SW_NOISY_GAP) for n in nets}
    print(f"sw {name}: {len(nets)} nets, {sum(sum(r['length'].values()) for r in rows.values()):.1f} mm, {sum(r['vias'] for r in rows.values())} vias "
          f"(limit {SW_VIAS} between any two parts, {SW_VIAS_MOST} at most with a named entry of SW_VIA_WAIVER, the MCU's escape vias counted; per link of the chain for {', '.join(SW_CHAIN)})")
    for n in nets:
        r = rows[n]
        if n in SW_CHAIN:
            most, where, far = path_vias(n, every="chain")
            vtxt = f"{most} vias at most on a link of the chain ({where}; {far}; {r['vias']} on the net)"
        else:
            most, where = path_vias(n, every=True)
            vtxt = f"{most} vias at most between two parts ({where}; {r['vias']} on the net{'' if most <= 4 else '; over the 4 preferred'})"
        bes = sorted(r["beside"].items(), key=lambda kv: -kv[1])
        nz = max(((o, d) for o, d in bes if noisy(o)), key=lambda kv: kv[1], default=("none", 0.0))
        print(f"  {n}: {'whole' if r['whole'] else 'OPEN'}, {sum(r['length'].values()):.1f} mm (" + " ".join(f"{k} {x:.1f}" for k, x in r["length"].items() if x > 0) + f"), {vtxt}, beside at under {SW_NOISY_GAP}: "
              + (", ".join(f"{o} {d:.1f} mm" for o, d in bes[:6] if d >= 0.5) or "nothing for 0.5 mm or more")
              + (f"; beside a switching line {nz[1]:.1f} mm ({nz[0]}; limit {SW_NOISY_MAX:g})" if "ILM" in n else "")
              + f", not over solid ground {r['off_ground']:.1f} mm" + (f", L5 under B.Cu: {' '.join(sorted(r['l5'])) or 'none'}" if r["length"]["B"] > 0 else ""))
        if not r["whole"] and n in SW_OPEN:
            named, why = SW_OPEN[n]
            loose, pieces, fail = open_pads(n, named, "SW_OPEN")
            print(f"    left open: {', '.join(loose)} ({pieces} pieces; named open: {open_txt(named)}): {why}")
            if fail:
                bad.append(fail)
        elif not r["whole"]:
            bad.append(f"{n} is not whole")
        elif n in SW_OPEN:
            bad.append(f"{n} is whole: its SW_OPEN entry is not needed")
        limit = SW_VIAS
        if n in SW_VIA_WAIVER:      # a named, bounded waiver per net: never over SW_VIAS_MOST, and needed
            w_bound, w_laid, w_why = SW_VIA_WAIVER[n]
            print(f"    via waiver {n}: {most} vias (bound {w_bound}, {w_laid} when laid; limit {SW_VIAS} without it): {w_why}")
            if w_bound > SW_VIAS_MOST:
                bad.append(f"SW_VIA_WAIVER gives {n} a bound of {w_bound} vias, over the {SW_VIAS_MOST} a named waiver may hold")
            elif most <= SW_VIAS:
                bad.append(f"{n} holds {most} vias at most: its SW_VIA_WAIVER entry is not needed")
            else:
                limit = w_bound
        if most > limit:
            bad.append(f"{n} holds {most} vias {'on a link of its chain' if n in SW_CHAIN else 'between two parts'} ({where}), over the {limit} it may"
                       + (" by its SW_VIA_WAIVER entry" if limit != SW_VIAS else ""))
        if SW_LOAD(n):      # a load-switching enable beside an ILM line or an I2C clock
            lq = max(((o, d) for o, d in bes if any(k in o for k in SW_LOAD_QUIET)), key=lambda kv: kv[1], default=("none", 0.0))
            print(f"    load enable {n}: beside an ILM line or an I2C clock at under {SW_NOISY_GAP} mm: {lq[1]:.1f} mm ({lq[0]}; limit {SW_NOISY_MAX:g})")
            if lq[1] > SW_NOISY_MAX:
                bad.append(f"{n} (a load-switching enable) runs beside {lq[0]} for {lq[1]:.1f} mm at under {SW_NOISY_GAP} mm, over {SW_NOISY_MAX:.0f} mm")
        if "ILM" in n and nz[1] > SW_NOISY_MAX:
            bad.append(f"{n} (analog) runs beside the switching line {nz[0]} for {nz[1]:.1f} mm at under {SW_NOISY_GAP} mm, over {SW_NOISY_MAX:.0f} mm")
bad += [f"SW_VIA_WAIVER names {n_}: no net of a group in buses.SW" for n_ in sorted(SW_VIA_WAIVER) if not any(n_ in v_["nets"] for v_ in SW.values())]
# nets a group of recipes_sw.py lays copper of that are in no group of buses.SW, because the via walk cannot read their earlier copper (buses.SW_WHOLE):
# held whole by KiCad's own connectivity, and to the count of vias their entry names (review T, T3)
for n, (most, why) in SW_WHOLE.items():
    r = measure(n, SW_NOISY_GAP)
    GRAPH.pop(n, None)      # the walk reads track ends only and such a net holds pours: it is not held against KiCad's connectivity below
    print(f"sw whole {n}: {'whole' if r['whole'] else 'OPEN'}, {sum(r['length'].values()):.1f} mm (" + " ".join(f"{k} {x:.1f}" for k, x in r["length"].items() if x > 0) + f"), {r['vias']} vias on the net (its entry names {most}), beside at under {SW_NOISY_GAP}: "
          + (", ".join(f"{o} {d:.1f} mm" for o, d in sorted(r["beside"].items(), key=lambda kv: -kv[1])[:6] if d >= 0.5) or "nothing for 0.5 mm or more") + f", not over solid ground {r['off_ground']:.1f} mm: {why}")
    if not r["whole"]:
        bad.append(f"{n} is not whole")
    if r["vias"] > most:
        bad.append(f"{n} holds {r['vias']} vias, over the {most} its SW_WHOLE entry names")
    if r["vias"] < most:
        bad.append(f"{n} holds {r['vias']} vias: its SW_WHOLE entry names {most}, write the count the board holds")
    if any(n in v_["nets"] for v_ in SW.values()):
        bad.append(f"SW_WHOLE names {n}: a net of a group in buses.SW is held by that group")


def double_escape(n):
    """(barrels, the barrels the line hangs on, failures) of a net of buses.DOUBLE_ESCAPE at its pad on buses.FAN. A barrel is a via the pad's
    copper reaches on the pad's own layer without passing another via. The pad keeps two, joined a second time by copper off the pad's layer
    (the strap), so a crack between the two joined layers does not open the line. Measured beside it: the barrels the line hangs on, that is
    each one without which the pad no longer reaches every pad and every piece of copper on the other layers (the line leaves that barrel
    beyond the strap). buses.DOUBLE_ESCAPE names the nets where that is so, with the reason; one that is not named fails, and so does a
    named one that no longer hangs on a barrel."""
    ps, nodes, adj = copper_graph(n)
    if not ps or ps[0].GetParentFootprint().GetReference() != FAN:
        return [], [], [f"double escape {n}: the net has no pad on {FAN}"]
    name = f"{FAN}.{ps[0].GetNumber()}"
    top = lambda i: nodes[i][0] == "pad" or (nodes[i][0] == "seg" and ps[0].IsOnLayer(nodes[i][1][4]))

    def reached(start, skip=lambda j: False, stop=lambda j: False):
        seen, todo = {start}, [start]
        while todo:
            i = todo.pop()
            for j in adj[i]:
                if j not in seen and not skip(j):
                    seen.add(j)
                    if not stop(j):
                        todo.append(j)
        return seen
    barrels = sorted(i for i in reached(0, stop=lambda j: not top(j)) if nodes[i][0] == "via")
    at = lambda i: "(%.2f, %.2f)" % nodes[i][1][:2]
    strapped = [v for v in barrels if any(o != v and o in reached(v, skip=top) for o in barrels)]      # joined to another barrel off the pad's layer
    fails, hangs = [], []
    if len(strapped) < 2:
        fails.append(f"double escape {n}: {name} holds {len(barrels)} escape barrel{'s' * (len(barrels) != 1)} ({', '.join(map(at, barrels)) or 'none'}), {len(strapped)} of them joined "
                     f"a second time off the pad's layer: under the 2 of buses.DOUBLE_ESCAPE (tolerance to one cracked via)")
    else:
        far = lambda seen: {i for i in seen if nodes[i][0] == "pad" or (nodes[i][0] == "seg" and not top(i))}
        whole = far(reached(0))
        hangs = [v for v in barrels if whole - far(reached(0, skip=lambda j, v=v: j == v))]
        if hangs and not DOUBLE_ESCAPE[n]:
            fails.append(f"double escape {n}: the line hangs on the barrel at {', '.join(map(at, hangs))} (without it {name} no longer reaches all its copper) "
                         f"and no reason in buses.DOUBLE_ESCAPE names that")
        if DOUBLE_ESCAPE[n] and not hangs:
            fails.append(f"double escape {n}: the reason in buses.DOUBLE_ESCAPE is not needed (either barrel alone carries the line)")
    return [at(v) for v in barrels], [at(v) for v in hangs], fails


for n in DOUBLE_ESCAPE:
    barrels, hangs, fails = double_escape(n)
    print(f"double escape {n}: {len(barrels)} barrels at its {FAN} pad ({', '.join(barrels) or 'none'}), {len(vias.get(n, []))} vias on the net"
          + ("" if fails else f", the line hangs on the one at {', '.join(hangs)}: {DOUBLE_ESCAPE[n]}" if hangs else ", either barrel alone carries the line"))
    bad += fails
def narrow_check():
    """Run s10b: the .kicad_dru beside the board names exactly buses.NARROW_NETS in each rule whose name begins with NARROW_RULE (there are two:
    width and clearance), and no track of those nets is narrower than NARROW_WIDTH. Returns (rules, nets named, FAIL lines)."""
    import re as _re
    dru = os.path.splitext(sys.argv[1])[0] + ".kicad_dru"; text = open(dru).read() if os.path.exists(dru) else ""; out = []
    sn = lambda n: n.split("/")[-1]
    blocks = [m for m in _re.finditer(r'\(rule "([^"]*)"(.*?)\n(?=\(rule |#|\Z)', text, _re.S) if m.group(1).startswith(NARROW_RULE)]
    want = sorted(NARROW_NETS)
    if len(blocks) != 2: out.append(f"narrow rule: {dru} holds {len(blocks)} rules named '{NARROW_RULE}...', not 2 (width, clearance)")
    for m in blocks:
        got = sorted({sn(x) for x in _re.findall(r"NetName == '([^']*)'", m.group(2))})
        if got != want: out.append(f"narrow rule '{m.group(1)}': names {', '.join(sorted(set(got) - set(want))) or 'none'} beyond buses.NARROW_NETS and lacks {', '.join(sorted(set(want) - set(got))) or 'none'}")
        # review W, W1: without the zone clause the 0.15 mm gap reaches the pours (10 zone layers fill differently, B.Cu ground +80 mm2)
        cond = _re.search(r'\(condition "([^"]*)"\)', m.group(2))
        if "(constraint clearance" in m.group(2) and not (cond and cond.group(1).startswith(NARROW_ZONE + " && (") and cond.group(1).endswith(")")):
            out.append(f"narrow rule '{m.group(1)}': its condition does not begin with \"{NARROW_ZONE} && (\": a pour would lose its own clearance")
    for t in b.GetTracks():
        if t.GetClass() != "PCB_VIA" and sn(t.GetNetname()) in NARROW_NETS and pcbnew.ToMM(t.GetWidth()) < NARROW_WIDTH - 1e-6:
            out.append(f"narrow rule: a {pcbnew.ToMM(t.GetWidth()):.3f} mm track of {sn(t.GetNetname())} at ({pcbnew.ToMM(t.GetStart().x):.2f}, {pcbnew.ToMM(t.GetStart().y):.2f}), under {NARROW_WIDTH}")
    return len(blocks), len(want), out


nr_rules, nr_nets, nr_bad = narrow_check()
print(f"narrow rule: {nr_rules} rules of the .kicad_dru name the {nr_nets} nets of buses.NARROW_NETS" + ("" if not nr_bad else ", with differences"))
bad += nr_bad
reach_bad, reach_nets, reach_twins = reach_check()
print(f"connectivity: {reach_nets} nets walked for their vias, {reach_nets - len(reach_bad)} join the same pads as KiCad's connectivity, piece for piece"
      f" (twin pads taken as one land: {', '.join(reach_twins) or 'none'})")
bad += reach_bad
for l in bad:
    print("FAIL", l)
print(f"bus check: {len(BUSES)} buses, {len(PAIRS)} pairs, {len(I2C)} I2C buses, {len(SW)} switch control groups, {len(DOUBLE_ESCAPE)} double escapes, {len(bad)} failures")
sys.exit(1 if bad and check else 0)
