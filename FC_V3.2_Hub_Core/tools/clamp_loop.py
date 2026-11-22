"""Measure the clamp loop of each output Schottky (recipes.efuse clamp=, recipes.efuse_rpw clamp=) on the board.

KiCad python: clamp_loop.py <board.kicad_pcb>
Per diode: F.Cu copper path cathode pad to the e-fuse OUT pin and anode pad to the e-fuse ground pad (the exposed pad
9 of a TPS2595, GND pin 2 of the TPS25947 U49; pad centre to pad centre along the track centre lines, mm), the GND vias within 2 mm of copper of the anode pad, and the distance
to the output capacitor. Exits 1 when a path is missing or a diode has no GND via of its own.
"""
import heapq
import math
import sys

import pcbnew

# diode, e-fuse, output capacitor, the e-fuse's OUT pin and ground pad
CLAMPS = [("D22", "U46", "C134", "5", "9"), ("D23", "U47", "C135", "5", "9"), ("D24", "U48", "C137", "5", "9"), ("D25", "U49", "C136", "6", "2")]
b = pcbnew.LoadBoard(sys.argv[1])
mm = pcbnew.ToMM


def pad(ref, num):
    return next(p for p in b.FindFootprintByReference(ref).Pads() if p.GetNumber() == num)


def xy(p):
    return (round(mm(p.x), 4), round(mm(p.y), 4))


def box(p):
    bb = p.GetBoundingBox()
    return mm(bb.GetLeft()), mm(bb.GetTop()), mm(bb.GetRight()), mm(bb.GetBottom())


def graph(net, pads):
    """F.Cu tracks of the net as a graph: segments split where another segment or a pad centre lands on them."""
    segs = [(xy(t.GetStart()), xy(t.GetEnd())) for t in b.GetTracks()
            if t.GetClass() == "PCB_TRACK" and t.GetNetname() == net and t.GetLayer() == pcbnew.F_Cu]
    pts = {q for s in segs for q in s} | {xy(p.GetPosition()) for p in pads}
    g = {}

    def link(a, c):
        d = math.hypot(a[0] - c[0], a[1] - c[1])
        g.setdefault(a, []).append((c, d))
        g.setdefault(c, []).append((a, d))
    for a, c in segs:
        ln = math.hypot(c[0] - a[0], c[1] - a[1])
        on = sorted({q for q in pts if ln and abs((q[0] - a[0]) * (c[1] - a[1]) - (q[1] - a[1]) * (c[0] - a[0])) / ln < 0.005
                     and -0.005 <= ((q[0] - a[0]) * (c[0] - a[0]) + (q[1] - a[1]) * (c[1] - a[1])) / ln <= ln + 0.005} | {a, c},
                    key=lambda q: math.hypot(q[0] - a[0], q[1] - a[1]))
        for q0, q1 in zip(on, on[1:]):
            link(q0, q1)
    for p in pads:      # copper that ends anywhere on a pad is joined to the pad centre
        x0, y0, x1, y1 = box(p)
        for q in list(g):
            if x0 <= q[0] <= x1 and y0 <= q[1] <= y1 and q != xy(p.GetPosition()):
                link(q, xy(p.GetPosition()))
    return g


def dist(g, a):
    d, heap = {a: 0.0}, [(0.0, a)]
    while heap:
        da, q = heapq.heappop(heap)
        if da > d.get(q, 1e9):
            continue
        for r, w in g.get(q, ()):
            if da + w < d.get(r, 1e9):
                d[r] = da + w
                heapq.heappush(heap, (da + w, r))
    return d


bad = 0
for dref, u, cout, po, pg in CLAMPS:
    k, a, out, ep, co = pad(dref, "1"), pad(dref, "2"), pad(u, po), pad(u, pg), pad(cout, "1")
    assert k.GetNetname() == out.GetNetname() and a.GetNetname() == "GND", f"{dref} is not cathode on {u} OUT, anode on GND"
    dk = dist(graph(k.GetNetname(), [k, out, co]), xy(k.GetPosition()))
    da = dist(graph("GND", [a, ep]), xy(a.GetPosition()))
    lk, la = dk.get(xy(out.GetPosition())), da.get(xy(ep.GetPosition()))
    vias = [xy(v.GetPosition()) for v in b.GetTracks() if v.GetClass() == "PCB_VIA" and v.GetNetname() == "GND"
            and da.get(xy(v.GetPosition()), 9.0) <= 2.0]
    kb, cb = box(k), box(co)
    gap = math.hypot(max(cb[0] - kb[2], kb[0] - cb[2], 0.0), max(cb[1] - kb[3], kb[1] - cb[3], 0.0))
    cen = math.hypot(*(mm(v) for v in (b.FindFootprintByReference(dref).GetPosition() - b.FindFootprintByReference(cout).GetPosition())))
    print(f"{dref} on {k.GetNetname()}: cathode to {u}.{po} {lk if lk is None else round(lk, 2)} mm, anode to {u}.{pg} {la if la is None else round(la, 2)} mm, "
          f"{len(vias)} GND vias at the anode (copper path {', '.join(f'{da[v]:.2f}' for v in vias)} mm), "
          f"{cout} {cen:.2f} mm centre to centre, {gap:.2f} mm cathode pad to its OUT pad")
    bad += lk is None or la is None or len(vias) < 1
print(f"clamp loop check: {len(CLAMPS)} diodes, {bad} failures")
sys.exit(1 if bad else 0)
