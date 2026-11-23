"""Fan-out of the MCU (recipes.MCU_FAN): the table of its escapes as they stand on the board, and their gate.

KiCad python: fanout_report.py <board.kicad_pcb> [--check]
One row per signal pin of buses.FAN that has an escape via: the pins of MCU_FAN and the pins the stage 2 layout
dropped under the package. Columns: pin, net, side, via position and size, the layer the net continues on, group,
destination, and the web the ground planes keep between the via's antipad and the nearest antipad of another net
(GND barrels have none). An antipad is the land plus 0.15 mm inside the mcu_escape rule area (the courtyard) and plus
0.25 mm outside it (FC_V3.2_Hub_Core.kicad_dru, layer_plan.py).
After the table: every web under WEB_LIST between an escape's antipad and another barrel's, with the two nets, in the
ground planes (L2, L4: barrels of every net but GND) and in the +3V3 pour of L5 under the part (every net but +3V3);
the summary's count is the length of that list. Then the USB pair (recipes.mcu_usb_pair): each line's length from its
pad to the end of the drawn pair.
--check exits 1 when an escape of MCU_FAN is not on the board where it was drawn, when a web is not positive, when an
escape of MCU_FAN stands in one hole with a barrel of another net in the filled L2, L4 or L5 plane (read from the
fill, not computed: the zones close a web thinner than about 0.17 mm), when the USB pair's lines differ by more than recipes.USB_PAIR_MAX, or when a pin of the part with a net of its
own has neither an escape via nor any track.
"""
import math
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import recipes as R  # noqa: E402
from buses import FAN  # noqa: E402
from tilelib import rot  # noqa: E402

b = pcbnew.LoadBoard(sys.argv[1])
mm = pcbnew.ToMM
u = b.FindFootprintByReference(FAN)
ox, oy, deg = mm(u.GetPosition().x), mm(u.GetPosition().y), int(round(u.GetOrientationDegrees())) % 360
cy = u.GetCourtyard(pcbnew.F_CrtYd).BBox()
AREA = (mm(cy.GetLeft()), mm(cy.GetTop()), mm(cy.GetRight()), mm(cy.GetBottom()))
PLANE = ("GND", "+3V3")
SIDE = ("west", "south", "east", "north")
WEB_LIST = 0.25      # webs under this are listed


def short(n):
    return n.split("/")[-1]


def antipad(x, y, r):
    inside = AREA[0] + r <= x <= AREA[2] - r and AREA[1] + r <= y <= AREA[3] - r
    return r + (0.15 if inside else 0.25)


barrels = [(mm(t.GetPosition().x), mm(t.GetPosition().y), mm(t.GetWidth(pcbnew.F_Cu)) / 2, t.GetNetname())
           for t in b.GetTracks() if t.GetClass() == "PCB_VIA"]
barrels += [(mm(p.GetPosition().x), mm(p.GetPosition().y), min(mm(p.GetSize().x), mm(p.GetSize().y)) / 2, p.GetNetname())
            for f in b.GetFootprints() for p in f.Pads() if p.GetDrillSize().x > 0]
tracked = {t.GetNetname() for t in b.GetTracks()}


def webs(x, y, r, net, plane="GND"):
    """Webs between this barrel's antipad and every other net's in a plane of the net plane, smallest first."""
    out = []
    for bx, by, br, bn in barrels:
        if bn == net or short(bn) == plane or abs(bx - x) > 2 or abs(by - y) > 2:
            continue
        out.append((math.hypot(bx - x, by - y) - antipad(x, y, r) - antipad(bx, by, br), f"{short(bn)} ({bx:.2f}, {by:.2f})"))
    return sorted(out)


def web(x, y, r, net):
    return (webs(x, y, r, net) or [(99.0, "no barrel of another net within 2 mm")])[0]


HOLES = []      # (layer name, hole outline) of the filled planes near the part
for z in b.Zones():
    for L, name in ((pcbnew.In1_Cu, "L2"), (pcbnew.In3_Cu, "L4"), (pcbnew.In4_Cu, "L5")):
        if z.IsFilled() and not z.GetIsRuleArea() and z.IsOnLayer(L):
            ps = pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(L))
            ps.Unfracture()
            for i in range(ps.OutlineCount()):
                for h in range(ps.HoleCount(i)):
                    c = ps.Hole(i, h)
                    bb = c.BBox()
                    if mm(bb.GetRight()) > AREA[0] - 4 and mm(bb.GetLeft()) < AREA[2] + 4 and mm(bb.GetBottom()) > AREA[1] - 4 and mm(bb.GetTop()) < AREA[3] + 4:
                        HOLES.append((name, [(mm(c.CPoint(q).x), mm(c.CPoint(q).y)) for q in range(c.PointCount())]))


def inside(pts, x, y):
    n = False
    for (ax, ay), (ex, ey) in zip(pts, pts[1:] + pts[:1]):
        if (ay > y) != (ey > y) and x < ax + (ex - ax) * (y - ay) / (ey - ay):
            n = not n
    return n


def shared_holes(x, y, net):
    """Barrels of other nets that stand in the same hole of a filled plane as the barrel at (x, y)."""
    out = []
    for name, c in HOLES:
        if inside(c, x, y):
            out += [(name, f"{short(bn)} ({bx:.2f}, {by:.2f})") for bx, by, br, bn in barrels
                    if bn != net and abs(bx - x) < 4 and abs(by - y) < 4 and inside(c, bx, by)]
    return out


fails, rows, thin = [], [], {}
for p in sorted(u.Pads(), key=lambda q: int(q.GetNumber())):
    k, net = int(p.GetNumber()), p.GetNetname()
    if not net or net.startswith("unconnected") or short(net) in PLANE:
        continue
    side = SIDE[(k - 1) // 25]
    if k in R.MCU_FAN:
        _, at, (vd, _) = R.mcu_fan_points(k)
        x, y = rot(at[0], at[1], deg)
        x, y = ox + x, oy + y
        hit = [q for q in barrels if q[3] == net and math.hypot(q[0] - x, q[1] - y) < 0.01 and abs(2 * q[2] - vd) < 0.01]
        if not hit:
            fails.append(f"pin {k} {short(net)}: no {vd} mm via at ({x:.3f}, {y:.3f})")
            continue
        layer, group, dest = R.MCU_FAN[k][1:]
        vias = [(x, y, vd / 2, "drawn")]
    else:
        (px, py), n, _ = R.lqfp100_geo(k)
        vias = []
        for bx, by, br, bn in barrels:        # the stage 2 escapes: a small via on the pin's own line under the package
            lx, ly = rot(bx - ox, by - oy, -deg)
            if bn == net and br < 0.3 and abs((lx - px) * n[1] - (ly - py) * n[0]) < 0.01 and (lx - px) * n[0] + (ly - py) * n[1] < 0:
                vias.append((bx, by, br, "stage 2"))
        layer, group, dest = "", "", ""
        if not vias:
            if net not in tracked:
                fails.append(f"pin {k} {short(net)}: no escape and no track")
            continue
    for x, y, r, kind in vias:
        w = web(x, y, r, net)
        if w[0] <= 0:
            fails.append(f"pin {k} {short(net)}: the via at ({x:.2f}, {y:.2f}) merges antipads with {w[1]}")
        rows.append((k, short(net), side, f"({x:.3f}, {y:.3f})", f"{2 * r:.1f}", layer, group, dest, f"{w[0]:.2f} to {w[1]}" if w[0] < 99 else w[1], kind))
        me = f"{short(net)} ({x:.2f}, {y:.2f})"
        for plane, name in (("GND", "L2 / L4"), ("+3V3", "L5")):
            for w_, o in webs(x, y, r, net, plane):
                if w_ < WEB_LIST - 1e-9:
                    thin[(name,) + tuple(sorted((me, o)))] = w_
        if kind == "drawn":
            for name, o in shared_holes(x, y, net):
                fails.append(f"pin {k} {short(net)}: the via at ({x:.2f}, {y:.2f}) stands in one hole of the {name} fill with {o}")
print("| pin | net | side | escape via | via | continues on | group | destination | plane web, mm | drawn in |")
print("|---|---|---|---|---|---|---|---|---|---|")
for r_ in rows:
    print("| " + " | ".join(str(v) for v in r_) + " |")
for (name, a_, o_), w_ in sorted(thin.items(), key=lambda kv: (kv[1], kv[0])):
    print(f"plane web {w_:.3f} mm in {name}: {a_} | {o_}")
# the USB pair: pad centre to the end of the drawn lane, the escape stub and the L3 lane
pair = {}
for k in R.USB_PAIR:
    net = u.FindPadByNumber(str(k)).GetNetname()
    pair[short(net)] = sum(mm(t.GetLength()) for t in b.GetTracks() if t.GetNetname() == net and t.GetClass() != "PCB_VIA" and t.IsLocked()) + 0.7
(n1, l1), (n2, l2) = sorted(pair.items())
print(f"USB pair: {n1} {l1:.2f} mm, {n2} {l2:.2f} mm from the pad to the end of the drawn pair, {abs(l1 - l2):.2f} mm apart (limit {R.USB_PAIR_MAX:.1f})")
if abs(l1 - l2) > R.USB_PAIR_MAX + 1e-9:
    fails.append(f"USB pair: {n1} and {n2} differ by {abs(l1 - l2):.2f} mm at the package, over {R.USB_PAIR_MAX:.1f} mm")
print(f"fan-out: {len(rows)} escape vias on {len({r_[0] for r_ in rows})} pins ({sum(1 for r_ in rows if r_[9] == 'drawn')} of MCU_FAN), "
      f"{len(thin)} plane webs under {WEB_LIST} mm (listed above, smallest {min(thin.values(), default=WEB_LIST):.3f} mm); {len(fails)} failures")
for f_ in fails:
    print("FAIL", f_)
sys.exit(1 if fails and "--check" in sys.argv else 0)
