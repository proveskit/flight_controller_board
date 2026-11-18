"""Pull each regulator's, crystal's and radio's support parts next to the pins they serve (review finding L6).

For every anchor IC, its satellites are the 2-pin parts (R, C, L, D, Y, FB) that share a local net with it
(a net with at most MAX_NET members, so rails like +3V3 or GND do not count), plus any EXTRA parts listed
here (the U13 RF_VCC bulk caps, the crystal load caps through the crystal). Each satellite moves to the
free top-side spot nearest the anchor pin it shares a net with, searching outward in a square spiral, never
onto another courtyard, an RF feed corridor, the edge strips' through-hole parts or off the board.
Run with KiCad's python after place_cardedge.py:  cluster_satellites.py <board.kicad_pcb> <netlist.xml>
"""
import math
import sys
import xml.etree.ElementTree as ET

import pcbnew

PCB, NETLIST = sys.argv[1:3]
mm = pcbnew.FromMM
X0, Y0, S = 100.0, 100.0, 91.0
GAP = 0.25
MAX_NET = 6
ANCHORS = ["U12", "U10", "IC6", "U18", "U13", "U6", "U25"]
EXTRA = {"U13": {"C8": "1", "C11": "1", "C14": "1"}}   # ref -> anchor pin it should sit by
TWO_PIN = ("R", "C", "L", "D", "Y", "FB")

b = pcbnew.LoadBoard(PCB)
fps = {f.GetReference(): f for f in b.GetFootprints()}
nl = ET.parse(NETLIST)
members = {}
for n in nl.iter("net"):
    members[n.get("name")] = [(d.get("ref"), d.get("pin")) for d in n.iter("node")]


def bbox(f):
    c = f.GetCourtyard(pcbnew.B_CrtYd if f.IsFlipped() else pcbnew.F_CrtYd)
    bb = c.BBox() if c.OutlineCount() else f.GetBoundingBox(False)
    l, t, r, bt = bb.GetLeft(), bb.GetTop(), bb.GetRight(), bb.GetBottom()
    for p in f.Pads():
        pb = p.GetBoundingBox()
        l, t, r, bt = min(l, pb.GetLeft() - mm(0.2)), min(t, pb.GetTop() - mm(0.2)), max(r, pb.GetRight() + mm(0.2)), max(bt, pb.GetBottom() + mm(0.2))
    return [pcbnew.ToMM(v) for v in (l, t, r, bt)]


def pad_pos(ref, pin):
    p = next(q for q in fps[ref].Pads() if q.GetNumber() == pin)
    return pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)


obst = {r: bbox(f) for r, f in fps.items() if not f.IsFlipped()}
for f in b.GetFootprints():  # back-side through-hole pads (cell tab slots) come through the top
    if f.IsFlipped():
        for p in f.Pads():
            if p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH):
                pb = p.GetBoundingBox()
                obst[f"{f.GetReference()}.{p.GetNumber()}.{len(obst)}"] = [pcbnew.ToMM(pb.GetLeft()) - 0.5, pcbnew.ToMM(pb.GetTop()) - 0.5,
                                                                           pcbnew.ToMM(pb.GetRight()) + 0.5, pcbnew.ToMM(pb.GetBottom()) + 0.5]
for z in b.Zones():
    pass
# card-edge notches (Edge.Cuts) at the four edge midpoints, 0.5 mm copper-to-edge
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from slot_geom import geom  # noqa: E402
_g = geom()
_c, _nw, _ni = X0 + S / 2, _g["notch_w"] / 2 + 0.5, _g["notch_in"] - 0.5
for _k, _box in enumerate(((_c - _nw, Y0, _c + _nw, _c - _ni), (_c - _nw, _c + _ni, _c + _nw, Y0 + S),
                           (X0, _c - _nw, _c - _ni, _c + _nw), (_c + _ni, _c - _nw, X0 + S, _c + _nw))):
    obst[f"notch{_k}"] = list(_box)
for t in b.GetTracks():  # RF feeds: keep 1 mm clear
    s_, e_ = t.GetStart(), t.GetEnd()
    xs, ys = sorted([pcbnew.ToMM(s_.x), pcbnew.ToMM(e_.x)]), sorted([pcbnew.ToMM(s_.y), pcbnew.ToMM(e_.y)])
    obst[f"track{len(obst)}"] = [xs[0] - 1.0, ys[0] - 1.0, xs[1] + 1.0, ys[1] + 1.0]


def free(box, skip):
    l, t, r, bt = box
    if l < X0 + 0.5 or t < Y0 + 0.5 or r > X0 + S - 0.5 or bt > Y0 + S - 0.5:
        return False
    return all(r + GAP <= o[0] or l - GAP >= o[2] or bt + GAP <= o[1] or t - GAP >= o[3] for k, o in obst.items() if k != skip)


def move_near(ref, tx, ty):
    f = fps[ref]
    best = None
    for rot in (0, 90):
        f.SetOrientationDegrees(rot)
        l, t, r, bt = bbox(f)
        w, h = r - l, bt - t
        cx0, cy0 = (l + r) / 2, (t + bt) / 2
        for ring in range(0, 120):
            d = ring * 0.25
            cands = [(tx + dx, ty + dy) for dx, dy in
                     ([(0, 0)] if ring == 0 else
                      [(x * 0.25, -d) for x in range(-ring, ring + 1)] + [(x * 0.25, d) for x in range(-ring, ring + 1)] +
                      [(-d, y * 0.25) for y in range(-ring + 1, ring)] + [(d, y * 0.25) for y in range(-ring + 1, ring)])]
            cands.sort(key=lambda c: math.hypot(c[0] - tx, c[1] - ty))
            hit = next(((cx, cy) for cx, cy in cands if free((cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2), ref)), None)
            if hit:
                dist = math.hypot(hit[0] - tx, hit[1] - ty)
                if best is None or dist < best[0]:
                    best = (dist, rot, hit, cx0, cy0, w, h)
                break
    if best is None:
        return None
    dist, rot, (cx, cy), _, _, w, h = best
    f.SetOrientationDegrees(rot)
    l, t, r, bt = bbox(f)
    p = f.GetPosition()
    f.SetPosition(pcbnew.VECTOR2I(p.x + mm(cx - (l + r) / 2), p.y + mm(cy - (t + bt) / 2)))
    obst[ref] = bbox(f)
    return dist


def satellites(anchor):
    out = {}
    for name, nodes in members.items():
        apins = [p for r, p in nodes if r == anchor]
        if not apins or len(nodes) > MAX_NET or name.endswith("GND"):
            continue
        for r, p in nodes:
            if r != anchor and r.startswith(TWO_PIN) and not r.startswith(("BT", "RF")) and r in fps and not fps[r].IsFlipped():
                out.setdefault(r, apins[0])
    for r, pin in EXTRA.get(anchor, {}).items():
        out[r] = pin
    return out


report = []
claimed = set()
for a in ANCHORS:
    if a not in fps:
        continue
    sats = satellites(a)
    # crystals pull their own load caps along
    for y in [r for r in sats if r.startswith("Y")]:
        for name, nodes in members.items():
            if any(r == y for r, _ in nodes) and len(nodes) <= MAX_NET:
                for r, _ in nodes:
                    if r.startswith("C") and r not in sats:
                        sats[r] = sats[y]
    order = sorted(sats, key=lambda r: (not r.startswith(("Y", "L")), r))
    for r in order:
        if r in claimed:
            continue
        tx, ty = pad_pos(a, sats[r])
        near = lambda: min(math.dist(pad_pos(r, q.GetNumber()), (tx, ty)) for q in fps[r].Pads())  # noqa: E731
        before = near()
        f = fps[r]
        keep = (f.GetPosition(), f.GetOrientationDegrees(), obst.get(r))
        d = near() if move_near(r, tx, ty) is not None else None
        if d is None or d >= before:          # never move a part farther from its pin
            f.SetOrientationDegrees(keep[1])
            f.SetPosition(keep[0])
            obst[r] = keep[2]
            d = None if d is None else before
        claimed.add(r)
        report.append((a, r, sats[r], before, d))
b.Save(PCB)
for a, r, pin, before, d in report:
    print(f"{a}.{pin:<4} {r:6s} {before:6.1f} mm -> {'NO ROOM' if d is None else f'{d:5.1f} mm'}")
