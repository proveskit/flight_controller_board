"""Route only the critical short nets on F.Cu, after placement: switch nodes (IC SW pins, inductor, bootstrap
capacitor, catch diode), bootstrap nets, and the stub from each rule-step capacitor to the pin it serves
(input capacitors, decoupling, VCAP, crystal load capacitors). Everything else stays unrouted.

KiCad python: route_critical.py <board.kicad_pcb> <netlist.xml>
Every connection is one or two segments, horizontal, vertical or exactly 45 degrees. A connection is laid only
if it keeps the netclass clearance (0.2 mm) plus a margin to every pad and track of another net; otherwise it
is skipped and listed. Runs after place_cardedge.py; rerunning it on a routed board adds nothing twice.
"""
import math
import sys

import pcbnew

sys.path.insert(0, __file__.rsplit("/", 1)[0])
import tiles as T  # noqa: E402
from tilelib import Netlist, mst_length, short  # noqa: E402

PCB, NETLIST = sys.argv[1:3]
CLEAR = 0.2 + 0.01
MAXLEN = 6.0
SWITCH = {"3v3SW": 0.6, "5vSW": 0.6, "Net-(D13-K)": 0.6, "Net-(U10-VBST)": 0.25, "Net-(U12-BST)": 0.25, "Net-(D12-K)": 0.25}
mm, MM = pcbnew.FromMM, pcbnew.ToMM

b = pcbnew.LoadBoard(PCB)
NL = Netlist(NETLIST)
fps = {f.GetReference(): f for f in b.GetFootprints()}
pads = []        # (net, x, y, hw, hh, ref, num) of every pad with copper on F.Cu
for f in b.GetFootprints():
    for p in f.Pads():
        if not p.IsOnLayer(pcbnew.F_Cu):
            continue
        bb = p.GetBoundingBox()
        pads.append((p.GetNetname(), MM(p.GetPosition().x), MM(p.GetPosition().y), MM(bb.GetWidth()) / 2, MM(bb.GetHeight()) / 2,
                     f.GetReference(), p.GetNumber()))
tracks = [(t.GetNetname(), (MM(t.GetStart().x), MM(t.GetStart().y)), (MM(t.GetEnd().x), MM(t.GetEnd().y)), MM(t.GetWidth()))
          for t in b.GetTracks() if t.GetClass() != "PCB_VIA" and t.GetLayer() == pcbnew.F_Cu]
have = {(t[0], round(t[1][0], 3), round(t[1][1], 3), round(t[2][0], 3), round(t[2][1], 3)) for t in tracks}


def seg_point(a, c, p):
    vx, vy = c[0] - a[0], c[1] - a[1]
    L = vx * vx + vy * vy
    t = 0.0 if L == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * vx + (p[1] - a[1]) * vy) / L))
    return math.hypot(a[0] + t * vx - p[0], a[1] + t * vy - p[1])


def seg_seg(a, c, d, e):
    def orient(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    if orient(a, c, d) * orient(a, c, e) < 0 and orient(d, e, a) * orient(d, e, c) < 0:
        return 0.0
    return min(seg_point(a, c, d), seg_point(a, c, e), seg_point(d, e, a), seg_point(d, e, c))


def seg_rect(a, c, x, y, hw, hh):
    """Distance from segment ac to an axis-aligned rectangle."""
    if x - hw <= a[0] <= x + hw and y - hh <= a[1] <= y + hh or x - hw <= c[0] <= x + hw and y - hh <= c[1] <= y + hh:
        return 0.0
    cor = [(x - hw, y - hh), (x + hw, y - hh), (x + hw, y + hh), (x - hw, y + hh)]
    return min(seg_seg(a, c, cor[i], cor[(i + 1) % 4]) for i in range(4))


def clear(a, c, net, w):
    for n, x, y, hw, hh, _, _ in pads:
        if n != net and abs(x - (a[0] + c[0]) / 2) < MAXLEN + hw + 1 and abs(y - (a[1] + c[1]) / 2) < MAXLEN + hh + 1:
            if seg_rect(a, c, x, y, hw, hh) < w / 2 + CLEAR:
                return False
    for n, d, e, tw in tracks:
        if n != net and seg_seg(a, c, d, e) < (w + tw) / 2 + CLEAR:
            return False
    return 100.6 < min(a[0], c[0]) and max(a[0], c[0]) < 190.4 and 100.6 < min(a[1], c[1]) and max(a[1], c[1]) < 190.4


def paths(a, c):
    dx, dy = c[0] - a[0], c[1] - a[1]
    d = min(abs(dx), abs(dy))
    sx, sy = math.copysign(1, dx), math.copysign(1, dy)
    if d < 1e-4 or abs(abs(dx) - abs(dy)) < 1e-4:
        yield [a, c]
        return
    m1 = (a[0] + sx * d, a[1] + sy * d)                 # diagonal first, then straight
    m2 = (c[0] - sx * d, c[1] - sy * d)                 # straight first, then diagonal
    yield [a, m1, c]
    yield [a, m2, c]


def lay(net, a, c, w):
    if math.dist(a, c) > MAXLEN:
        return "too long"
    for path in paths(a, c):
        segs = list(zip(path, path[1:]))
        if all(clear(p, q, net, w) for p, q in segs):
            code = b.GetNetcodeFromNetname(net)
            for p, q in segs:
                key = (net, round(p[0], 3), round(p[1], 3), round(q[0], 3), round(q[1], 3))
                if key in have:
                    continue
                t = pcbnew.PCB_TRACK(b)
                t.SetStart(pcbnew.VECTOR2I(mm(p[0]), mm(p[1])))
                t.SetEnd(pcbnew.VECTOR2I(mm(q[0]), mm(q[1])))
                t.SetWidth(mm(w))
                t.SetLayer(pcbnew.F_Cu)
                t.SetNetCode(code)
                b.Add(t)
                tracks.append((net, p, q, w))
                have.add(key)
            return None
    return "blocked"


done, skipped, length = 0, [], 0.0
jobs = []        # (label, net, a, c, width)
RECIPE = {r for t in T.TILES if t.get("copper") and not t.get("straps") for r in T.members(t)}   # reference-layout tiles carry their own copper
for net in NL.members:
    if short(net) in SWITCH and not any(r in RECIPE for r, _ in NL.members[net]):
        pts = sorted({(x, y) for n, x, y, _, _, _, _ in pads if n == net})
        dim = {(x, y): 2 * min(hw, hh) for n, x, y, hw, hh, _, _ in pads if n == net}
        for a, c in mst_length(pts)[1]:      # no wider than the narrower pad it lands on
            jobs.append((short(net), net, a, c, max(0.2, round(min(SWITCH[short(net)], dim[a] - 0.05, dim[c] - 0.05), 2))))
padpos = {(r, n): (net, x, y, hw, hh) for net, x, y, hw, hh, r, n in pads}
for t in T.TILES:
    if t.get("copper") and not t.get("straps"):          # a reference-layout tile carries its own locked copper (route_recipes.py)
        continue
    for ref, target, opt in t["steps"]:
        if not ref.startswith("C") or not opt.get("rule"):
            continue
        key = tuple(target.split("."))
        if key not in padpos:
            continue
        net = padpos[key][0]
        if short(net) in SWITCH or NL.is_plane(net) and short(net) == "GND":
            continue
        own = [(n, x, y, hw, hh) for (r, _), (n, x, y, hw, hh) in padpos.items() if r == ref and n == net]
        if own:
            w = min(0.4, 2 * min(padpos[key][3], padpos[key][4]), 2 * min(own[0][3], own[0][4]))
            jobs.append((f"{ref}-{target}", net, (own[0][1], own[0][2]), (padpos[key][1], padpos[key][2]), max(0.2, round(w - 0.05, 2))))
for label, net, a, c, w in jobs:
    why = lay(net, a, c, w)
    if why:
        skipped.append(f"{label} ({why})")
    else:
        done += 1
        length += math.dist(a, c)
b.Save(PCB)
print(f"critical routes laid {done} of {len(jobs)} ({length:.0f} mm straight-line); skipped {len(skipped)}: {', '.join(skipped)}")
