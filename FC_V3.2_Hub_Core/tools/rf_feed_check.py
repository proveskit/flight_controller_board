"""Gate for the two RF feeds (/RF1_ANT, /RF2_ANT): they are grounded coplanar lines, so the ground beside them is
part of the line. KiCad python: rf_feed_check.py <board.kicad_pcb>. Exits 1 on any failure.

Measured per feed, outside its two end pads:
  gap      distance from the feed copper edge to the F.Cu ground (pour or ground pad) on each side, sampled every
           0.1 mm (GAP +/- TOL), except where the feed's own pad is the neighbour
  fence    GND vias within FENCE mm of the centre line on each side; largest spacing along the feed (PITCH or less)
  corridor no pad, track or via of another net within CORRIDOR mm of the centre line on any layer the feed is on,
           and none of any net but GND on F.Cu
  L2       the L2 ground under the feed, sampled every 0.1 mm (no void outside the connector's own centre-pin hole)
and the impedance of the geometry as drawn (rfwidth.gcpw_z).
The samples follow the feed from one end to the other (path below), whatever order the board file holds its segments
in: the fence figure is a run length along the line, and counted in file order it changed from build to build."""
import math
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
GAP, TOL, FENCE, PITCH, CORRIDOR, H, ER = 0.2, 0.08, 1.3, 2.0, 1.0, 0.2104, 4.4     # TOL: the fill rounds the outside of a bend to 0.27 mm
b = pcbnew.LoadBoard(sys.argv[1])
mm, MM = pcbnew.ToMM, pcbnew.FromMM


def K_ratio(k):
    kp = math.sqrt(1 - k * k)
    if k <= 0.7071:
        return math.pi / math.log(2 * (1 + math.sqrt(kp)) / (1 - math.sqrt(kp)))
    return math.log(2 * (1 + math.sqrt(k)) / (1 - math.sqrt(k))) / math.pi


def gcpw_z(w, s, h, er):
    k1 = w / (w + 2 * s)
    k3 = math.tanh(math.pi * w / (4 * h)) / math.tanh(math.pi * (w + 2 * s) / (4 * h))
    r1, r3 = K_ratio(k1), K_ratio(k3)
    ee = (1 + er * r3 / r1) / (1 + r3 / r1)
    return 60 * math.pi / math.sqrt(ee) / (r1 + r3)


def fill(layer):
    out = []
    for z in b.Zones():
        if z.GetNetname() == "GND" and z.IsOnLayer(layer) and z.IsFilled() and not z.GetIsRuleArea():
            ps = pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(layer))
            ps.Unfracture()
            out.append(ps)
    return out


top, l2 = fill(pcbnew.F_Cu), fill(pcbnew.In1_Cu)


GPADS = [p for f in b.GetFootprints() for p in f.Pads() if p.GetNetname() == "GND" and p.IsOnLayer(pcbnew.F_Cu)]


def on(sets, x, y):
    q = pcbnew.VECTOR2I(MM(x), MM(y))
    return any(ps.Contains(q) for ps in sets) or (sets is top and any(p.HitTest(q) for p in GPADS))   # a ground pad is ground beside the feed too


def path(segs, pads):
    """The feed's segments as (start, end) points in nm, in order along the line and each turned to run that way: from the
    end that stands on the feed's pad with the least (reference, pad number). None when the segments are not one line
    without a branch."""
    ends = [((t.GetStart().x, t.GetStart().y), (t.GetEnd().x, t.GetEnd().y)) for t in segs]
    count = {}
    for q in (q for e in ends for q in e):
        count[q] = count.get(q, 0) + 1
    tips = [q for q, n in count.items() if n == 1]
    if len(tips) != 2 or any(n > 2 for n in count.values()):
        return None
    first = lambda q: (min([(p.GetParentFootprint().GetReference(), p.GetNumber()) for p in pads if p.HitTest(pcbnew.VECTOR2I(*q))] or [("~", "")]), q)
    at, left, out = min(tips, key=first), list(ends), []
    while left:
        nxt = [e for e in left if at in e]
        if len(nxt) != 1:
            return None
        left.remove(nxt[0])
        far = nxt[0][1] if nxt[0][0] == at else nxt[0][0]
        out.append((at, far))
        at = far
    return out


fails = []
for net in ("/RF1_ANT", "/RF2_ANT"):
    segs = [t for t in b.GetTracks() if t.GetNetname() == net and t.GetClass() != "PCB_VIA"]
    pads = [p for f in b.GetFootprints() for p in f.Pads() if p.GetNetname() == net]
    w = mm(segs[0].GetWidth())
    line = path(segs, pads)
    if line is None:
        fails.append(f"{net}: its {len(segs)} segments are not one line without a branch (nothing else measured)")
        continue
    pts = []          # (x, y, nx, ny): samples along the centre line outside the end pads, with the left normal
    for a, e in line:
        ax, ay, ex, ey = mm(a[0]), mm(a[1]), mm(e[0]), mm(e[1])
        L = math.hypot(ex - ax, ey - ay)
        for k in range(int(L / 0.1) + 1):
            x, y = ax + (ex - ax) * k * 0.1 / L, ay + (ey - ay) * k * 0.1 / L
            if not any(p.HitTest(pcbnew.VECTOR2I(MM(x), MM(y))) for p in pads):
                pts.append((x, y, -(ey - ay) / L, (ex - ax) / L))
    gaps = {1: [], -1: []}
    for x, y, nx, ny in pts:
        for side in (1, -1):
            # beside one of the feed's own pads there is no room for ground on that side: not a sample
            bx_, by_ = x + side * nx * (w / 2 + GAP), y + side * ny * (w / 2 + GAP)
            if any(math.hypot(max(mm(bb.GetLeft()) - bx_, 0, bx_ - mm(bb.GetRight())), max(mm(bb.GetTop()) - by_, 0, by_ - mm(bb.GetBottom()))) < GAP + 0.1
                   for bb in (p.GetBoundingBox() for p in pads)):
                continue
            # nearest pour on this side: along the normal and 30 and 60 degrees either way (the outside of a 45-degree bend)
            g = None
            for d in range(0, 150):
                r = w / 2 + d / 100
                if any(on(top, x + r * (side * nx * math.cos(a_) - side * ny * math.sin(a_)), y + r * (side * ny * math.cos(a_) + side * nx * math.sin(a_)))
                       for a_ in (0.0, 0.5236, -0.5236, 1.0472, -1.0472)):
                    g = d / 100
                    break
            gaps[side].append(g)
    allg = [g for side in gaps for g in gaps[side]]
    bad = sum(1 for g in allg if g is None or abs(g - GAP) > TOL)
    vias = [(mm(t.GetPosition().x), mm(t.GetPosition().y)) for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and t.GetNetname() == "GND"]
    vias += [(mm(p.GetPosition().x), mm(p.GetPosition().y)) for f in b.GetFootprints() for p in f.Pads() if p.GetNetname() == "GND" and p.GetDrillSize().x > 0]
    worst = 0.0
    for side in (1, -1):
        run = 0.0           # length of centre line since the last sample that had a fence via abeam on this side
        for x, y, nx, ny in pts:
            near = any(0 < side * ((vx - x) * nx + (vy - y) * ny) <= FENCE and abs((vx - x) * ny - (vy - y) * nx) <= 0.06 for vx, vy in vias)
            run = 0.0 if near else run + 0.1
            worst = max(worst, run)
    foreign = set()
    for f in b.GetFootprints():
        for p in f.Pads():
            n = p.GetNetname()
            if n in (net, "GND") or not (p.IsOnLayer(pcbnew.F_Cu)):
                continue
            px, py = mm(p.GetPosition().x), mm(p.GetPosition().y)
            if any(math.hypot(px - x, py - y) < CORRIDOR + max(mm(p.GetSize().x), mm(p.GetSize().y)) / 2 for x, y, _, _ in pts):
                foreign.add(f"{f.GetReference()}.{p.GetNumber()} {n}")
    for t in b.GetTracks():
        n = t.GetNetname()
        if n in (net, "GND") or (t.GetClass() != "PCB_VIA" and t.GetLayer() != pcbnew.F_Cu):
            continue
        qs = [t.GetPosition()] if t.GetClass() == "PCB_VIA" else [t.GetStart(), t.GetEnd()]
        if any(math.hypot(mm(q.x) - x, mm(q.y) - y) < CORRIDOR + 0.3 for q in qs for x, y, _, _ in pts):
            foreign.add(f"{t.GetClass()} {n}")
    hole = [(mm(p.GetPosition().x), mm(p.GetPosition().y), mm(p.GetDrillSize().x) / 2 + 0.9) for p in pads if p.GetDrillSize().x > 0]
    void = sum(1 for x, y, _, _ in pts if not on(l2, x, y) and not any(math.hypot(x - hx, y - hy) < r for hx, hy, r in hole))
    gmin, gmax = min(g for g in allg if g is not None), max(g for g in allg if g is not None)
    gmed = sorted(g for g in allg if g is not None)[len(allg) // 2]

    print(f"{net}: width {w:.3f} mm, {len(pts) * 0.1:.1f} mm outside the pads; gap {gmin:.2f} to {gmax:.2f} mm, median {gmed:.2f} ({bad} of {len(allg)} samples off {GAP} +/- {TOL});"
          f" longest run without a fence via abeam {worst:.1f} mm; foreign copper in the corridor {len(foreign)}; L2 void samples {void};"
          f" Z0 as drawn {gcpw_z(w, gmed, H, ER):.1f} ohm (grounded coplanar, h {H}, Er {ER})")
    if bad:
        fails.append(f"{net}: {bad} gap samples off {GAP} +/- {TOL} mm")
    if worst > PITCH:
        fails.append(f"{net}: {worst:.1f} mm of feed without a fence via abeam (limit {PITCH} mm)")
    if foreign:
        fails.append(f"{net}: foreign copper in the corridor: {sorted(foreign)[:6]}")
    if void:
        fails.append(f"{net}: L2 ground missing under {void * 0.1:.1f} mm of the feed")
# the feed ground pours (recipe:radio, GND, F.Cu) stay whole: no pad of another net may reach into a pour's outline,
# where the fill would be notched around it (stage 4 round 2: L4's pad took 0.11 mm2 out of the RF2 pour)
for z in b.Zones():
    if z.GetZoneName() == "recipe:radio" and z.GetNetname() == "GND" and z.IsOnLayer(pcbnew.F_Cu):
        zb = z.GetBoundingBox()
        for f in b.GetFootprints():
            for p in f.Pads():
                if p.GetNetname() in ("GND", "/RF1_ANT", "/RF2_ANT") or not p.IsOnLayer(pcbnew.F_Cu) or not p.GetNetname():
                    continue
                pb = p.GetBoundingBox()
                if pb.GetLeft() < zb.GetRight() and pb.GetRight() > zb.GetLeft() and pb.GetTop() < zb.GetBottom() and pb.GetBottom() > zb.GetTop():
                    fails.append(f"feed ground pour at ({mm(zb.GetCenter().x):.1f}, {mm(zb.GetCenter().y):.1f}): pad {f.GetReference()}.{p.GetNumber()} ({p.GetNetname()}) reaches into it")
for x in fails:
    print("FAIL", x)
print(f"rf feed check: {len(fails)} failures")
sys.exit(1 if fails else 0)
