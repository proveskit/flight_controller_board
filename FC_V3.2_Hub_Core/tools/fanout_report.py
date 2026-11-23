"""Fan-out of the MCU (recipes.MCU_FAN): the table of its escapes as they stand on the board, and their gate.

KiCad python: fanout_report.py <board.kicad_pcb> [--check]
One row per signal pin of buses.FAN that has an escape via: the pins of MCU_FAN and the pins the stage 2 layout
dropped under the package. Columns: pin, net, side, via position and size, the layer the net continues on, group,
destination, and the web the ground planes keep between the via's antipad and the nearest antipad of another net
(GND barrels have none). An antipad is the land plus 0.15 mm inside the mcu_escape rule area (the courtyard) and plus
0.25 mm outside it (FC_V3.2_Hub_Core.kicad_dru, layer_plan.py).
--check exits 1 when an escape of MCU_FAN is not on the board where it was drawn, when a web is not positive, or when
a pin of the part with a net of its own has neither an escape via nor any track.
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


def web(x, y, r, net):
    best = (99.0, "")
    for bx, by, br, bn in barrels:
        if bn == net or short(bn) == "GND":
            continue
        w = math.hypot(bx - x, by - y) - antipad(x, y, r) - antipad(bx, by, br)
        if w < best[0]:
            best = (w, f"{short(bn)} ({bx:.2f}, {by:.2f})")
    return best


fails, rows = [], []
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
        rows.append((k, short(net), side, f"({x:.3f}, {y:.3f})", f"{2 * r:.1f}", layer, group, dest, f"{w[0]:.2f} to {w[1]}", kind))
print("| pin | net | side | escape via | via | continues on | group | destination | plane web, mm | drawn in |")
print("|---|---|---|---|---|---|---|---|---|---|")
for r_ in rows:
    print("| " + " | ".join(str(v) for v in r_) + " |")
webs = [float(r_[8].split()[0]) for r_ in rows]
print(f"fan-out: {len(rows)} escape vias on {len({r_[0] for r_ in rows})} pins ({sum(1 for r_ in rows if r_[9] == 'drawn')} of MCU_FAN), "
      f"smallest plane web {min(webs):.2f} mm, {sum(1 for w_ in webs if w_ < 0.2)} under 0.2 mm; {len(fails)} failures")
for f_ in fails:
    print("FAIL", f_)
sys.exit(1 if fails and "--check" in sys.argv else 0)
