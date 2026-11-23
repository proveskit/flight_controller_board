"""Per-bus measures of the routed signal buses (buses.py), and their gate.

KiCad python: bus_report.py <board.kicad_pcb> [--check]
Per net: whether it is whole (every pad in one piece), routed length per layer, vias, the length it runs beside
another net (copper closer than PARALLEL_GAP, within 25 degrees of parallel, on one layer; summed over the net, so
an upper bound of its longest single run) and which net that is most, the length that does not lie over solid ground
(F.Cu over L2, L3 between L2 and L4; the net's own via antipads left out), and for B.Cu the L5 pours under it.
Per bus: the spread of routed length among its data lines, and the length the clock runs beside a net of another bus.
--check exits 1 when a bus net is not whole (the nets of buses.LEFT_OPEN excepted: they are listed with the reason),
holds more vias than its bus allows on top of the ones it had from the tile stages (buses.LOCKED_VIAS), or a clock
runs beside another bus's net for more than CLOCK_PARALLEL_MAX. route.sh runs it once the mcubus stage has run.
"""
import math
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from buses import BUSES, BUS_OF, LEFT_OPEN, LOCKED_VIAS, PARALLEL_GAP, CLOCK_PARALLEL_MAX  # noqa: E402

b = pcbnew.LoadBoard(sys.argv[1])
mm, MM = pcbnew.ToMM, pcbnew.FromMM
STEP = 0.1
ANTIPAD = 0.6       # a net's own via opens the planes this far round its centre: not counted as missing ground
LAYER = {pcbnew.F_Cu: "F", pcbnew.In2_Cu: "L3", pcbnew.B_Cu: "B"}
short = {}
pads, segs, vias, drawn = {}, {}, {}, {}      # drawn: the locked vias of a net (fan-out escapes, bus landings)
for f in b.GetFootprints():
    for p in f.Pads():
        if p.GetNetname():
            pads.setdefault(p.GetNetname().split("/")[-1], []).append(p)
grid = {}      # (layer, 1 mm square) -> [(net, a, e, half width)]
for t in b.GetTracks():
    n = t.GetNetname().split("/")[-1]
    if t.GetClass() == "PCB_VIA":
        vias.setdefault(n, []).append((mm(t.GetPosition().x), mm(t.GetPosition().y)))
        drawn[n] = drawn.get(n, 0) + bool(t.IsLocked())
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


def measure(n):
    """One net: dict of its measures."""
    out = dict(net=n, length={k: 0.0 for k in LAYER.values()}, vias=len(vias.get(n, ())), beside={}, off_ground=0.0, l5=set(), l5_cross=0)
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
            if any(math.dist(q, v_) < ANTIPAD for v_ in vias.get(n, ())):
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


check = "--check" in sys.argv
bad = []
for bus, v in BUSES.items():
    rows = [measure(n) for n in v["nets"] if n in pads]
    if all(r["net"] in LEFT_OPEN and not r["whole"] for r in rows):
        print(f"bus {bus}: left open ({len(rows)} nets): {LEFT_OPEN[rows[0]['net']]}")
        continue
    data = [sum(r["length"].values()) for r in rows if r["net"] in v["data"]]
    clk = next((r for r in rows if r["net"] == v["clock"]), None)
    foreign = {o: d for o, d in (clk["beside"] if clk else {}).items() if o in BUS_OF and BUS_OF[o] != bus}
    worst = max(foreign.items(), key=lambda kv: kv[1], default=("none", 0.0))
    print(f"bus {bus}: {len(rows)} nets, {sum(sum(r['length'].values()) for r in rows):.1f} mm, {sum(r['vias'] for r in rows)} vias (limit {v['vias']} per net)"
          + (f"; data length spread {max(data) - min(data):.1f} mm ({min(data):.1f} to {max(data):.1f})" if len(data) > 1 else "")
          + (f"; clock {v['clock']} beside another bus's net {worst[1]:.1f} mm ({worst[0]})" if clk else ""))
    for r in rows:
        w = max(r["beside"].items(), key=lambda kv: kv[1], default=("none", 0.0))
        print(f"  {r['net']}: {'whole' if r['whole'] else 'OPEN'}, {sum(r['length'].values()):.1f} mm (" + " ".join(f"{k} {x:.1f}" for k, x in r["length"].items() if x > 0)
              + f"), {r['vias']} vias, beside {w[0]} {w[1]:.1f} mm, not over solid ground {r['off_ground']:.1f} mm"
              + (f", L5 under B.Cu: {' '.join(sorted(r['l5'])) or 'none'} ({r['l5_cross']} edges crossed)" if r["length"]["B"] > 0 else ""))
        if not r["whole"] and r["net"] in LEFT_OPEN:
            print(f"    left open: {LEFT_OPEN[r['net']]}")
        elif not r["whole"]:
            bad.append(f"{r['net']} is not whole")
        had = LOCKED_VIAS.get(r["net"], 0) + drawn.get(r["net"], 0)
        if r["vias"] > v["vias"] + had:
            bad.append(f"{r['net']} holds {r['vias']} vias, over the {v['vias']} of bus {bus} and the {had} it had")
    if worst[1] > CLOCK_PARALLEL_MAX:
        bad.append(f"clock {v['clock']} runs beside {worst[0]} for {worst[1]:.1f} mm, over {CLOCK_PARALLEL_MAX:.0f} mm")
for l in bad:
    print("FAIL", l)
print(f"bus check: {len(BUSES)} buses, {len(bad)} failures")
sys.exit(1 if bad and check else 0)
