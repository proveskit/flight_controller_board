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
it has alone at one place (branches included), the vias; the skew between the two lines. A pair in buses.PAIR_OPEN is listed while it is not whole.
--check exits 1 when a bus net is not whole (the nets of buses.LEFT_OPEN excepted: they are listed with the reason),
holds more vias on a pad-to-pad path than its bus allows (or than buses.VIA_WAIVER allows that net: each waiver is
printed with its reason, and one that is no longer needed fails too), or a clock runs beside another bus's net for
more than CLOCK_PARALLEL_MAX. route.sh runs it once the mcubus stage has run.
"""
import math
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from buses import BUSES, BUS_OF, FAN, LEFT_OPEN, VIA_WAIVER, PARALLEL_GAP, CLOCK_PARALLEL_MAX, PAIRS, PAIR_OPEN  # noqa: E402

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


def path_vias(n):
    """Vias on the copper path from the net's pad on buses.FAN (its first pad if it has none there) to each other pad
    it reaches: (most, "pad count, pad count"). Pieces touch as they do on the board: a track end on a track of its layer, in a via's
    land or in a pad of its layer, a via in a pad. Pads the copper does not reach yet are left out."""
    ps = sorted(pads.get(n, ()), key=lambda p: (p.GetParentFootprint().GetReference() != FAN, p.GetParentFootprint().GetReference(), p.GetNumber()))
    sg, vs = segs.get(n, []), vias.get(n, [])
    nodes = [("pad", p) for p in ps] + [("via", v) for v in vs] + [("seg", s_) for s_ in sg]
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
    cost, todo = {0: 0}, [0]
    while todo:      # the copper of a net is a tree or close to one: relax until nothing changes
        i = todo.pop()
        for j in adj[i]:
            c = cost[i] + (nodes[j][0] == "via")
            if c < cost.get(j, 99):
                cost[j] = c
                todo.append(j)
    far = [(cost[i], f"{p.GetParentFootprint().GetReference()}.{p.GetNumber()}") for i, (k, p) in enumerate(nodes) if k == "pad" and i in cost and i > 0]
    return max((c for c, _ in far), default=0), ", ".join(f"{r} {c}" for c, r in far) or "no other pad reached"


def measure(n):
    """One net: dict of its measures."""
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
                if o[0] != n and pdist(q, o[1], o[2]) - o[3] - hw < PARALLEL_GAP - 1e-6:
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

        for _, a, e, hw, L in segs.get(n, ()):
            ln = math.dist(a, e)
            tot += ln
            k = max(1, int(round(ln / STEP)))
            cur = None
            for s in range(k):
                q = (a[0] + (e[0] - a[0]) * (s + 0.5) / k, a[1] + (e[1] - a[1]) * (s + 0.5) / k)
                g = min((pdist(q, o[1], o[2]) - o[3] - hw for o in segs.get(o_, ()) if o[4] == L and
                         abs(((e[0] - a[0]) * (o[2][0] - o[1][0]) + (e[1] - a[1]) * (o[2][1] - o[1][1])) / (ln * math.dist(o[1], o[2]) or 1)) > 0.9), default=99.0)
                if g <= gap + tol + 1e-6:
                    cpl += ln / k
                    gaps.append(g)
                    cur = None
                    continue
                if cur is None:
                    cur = len(pieces)
                    pieces.append(0.0)
                    if s == 0:
                        at.setdefault(junction(a, L), []).append(cur)
                pieces[cur] += ln / k
                if s == k - 1:
                    at.setdefault(junction(e, L), []).append(cur)
        for group in at.values():
            for i in group[1:]:
                up[find(i)] = find(group[0])
        place = {}
        for i, x in enumerate(pieces):
            place[find(i)] = place.get(find(i), 0.0) + x
        out[n] = dict(length=tot, coupled=cpl, gap=(min(gaps), max(gaps)) if gaps else None, alone=max(place.values(), default=0.0))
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
    skew = abs(pm[na]["length"] - pm[nb]["length"])
    print(f"pair {name}: {'whole' if whole else 'OPEN'}, skew {skew:.2f} mm (limit {v['skew']}), gap {v['gap']} mm")
    for n in (na, nb):
        m, r = pm[n], rows[n]
        print(f"  {n}: {m['length']:.1f} mm (" + " ".join(f"{k} {x:.1f}" for k, x in r["length"].items() if x > 0) + f"), coupled {m['coupled']:.1f} mm"
              + (f" at {m['gap'][0]:.3f} to {m['gap'][1]:.3f} mm" if m["gap"] else "") + f", alone {m['length'] - m['coupled']:.1f} mm (most at one place {m['alone']:.1f}), "
              f"{r['path']} vias pad to pad ({r['vias']} on the net), not over solid ground {r['off_ground']:.1f} mm")
    for r, why in sorted(left.items()):
        print(f"    pad left open: {r}: {why}")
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
    if skew > v["skew"] + 1e-6:
        bad.append(f"pair {name}: the lines differ by {skew:.2f} mm, over {v['skew']}")
    if rows[na]["vias"] != rows[nb]["vias"]:
        bad.append(f"pair {name}: {na} holds {rows[na]['vias']} vias and {nb} {rows[nb]['vias']}: the lines do not change layer together")
    for n in (na, nb):
        if rows[n]["path"] > v["vias"]:
            bad.append(f"pair {name}: {n} holds {rows[n]['path']} vias pad to pad, over {v['vias']}")
        if pm[n]["alone"] > v["alone"] + 1e-6:
            bad.append(f"pair {name}: {n} has {pm[n]['alone']:.1f} mm away from the other line at one place, over {v['alone']}")
        if pm[n]["gap"] and pm[n]["gap"][0] < v["gap"] - v["tol"] - 1e-6:
            bad.append(f"pair {name}: {n} comes within {pm[n]['gap'][0]:.3f} mm of the other line, under {v['gap']}")
for l in bad:
    print("FAIL", l)
print(f"bus check: {len(BUSES)} buses, {len(PAIRS)} pairs, {len(bad)} failures")
sys.exit(1 if bad and check else 0)
