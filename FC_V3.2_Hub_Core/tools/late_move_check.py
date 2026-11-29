"""Fail the build when a part moved after placement (tiles.LATE_MOVE) stands where the placement would not have let it.

KiCad python: late_move_check.py <routed board.kicad_pcb>
route_recipes.py --late moves these parts once the power stages are routed, so the gates that run at placement time
(the placer's own boxes, the tile rules, the access check, the silk pass) saw them in their strip. This is the same
ground on the board as it ends, per moved part:
  place      the part is where the table says (the anchor's pose and the offset), to 1 um, and turned as it says;
  edge       its box (courtyard and pads, as the placer sees a part) is EDGE mm or more inside Edge.Cuts;
  courtyard  its courtyard overlaps no courtyard on its side, and no through-hole pad of a part on the other side;
  keep       its pads, grown by the copper clearance, enter no keep box (recipes.py: the room reference copper and the
             escape vias need; the radio module's via columns are such boxes) but those its own tile hangs on the part
             it is placed beside (tiles.LATE_MOVE's anchor): a box of another unit of its tile counts (review C2-4). The distance from its
             courtyard to the nearest keep box is printed, negative when the courtyard reaches into one;
  feed       its box is tile_place.FEED_KEEP mm or more from the centre line of both RF feeds;
  probe      no silk of another part or of the board lies on its pads, and a label of its own (tiles.SILK_LABELS*)
             is within tiles.SILK_REACH mm of it and covers no pad and no other part's courtyard, or is not on the board.
access_check.py (rings and insertion paths of the hand-serviced parts), tile_rule_check.py, rf_feed_check.py and
silk.py --check run on the routed board in route.sh as well. The label search itself (silk.py) is not run again: a
label is part of its footprint and moves with it, and the probe rule holds it to what the search grants a label (on no
pad and in no courtyard but its own part's); a part in tiles.SILK_LABELS must still carry its label (silk.py --check),
one in SILK_LABELS_IF_ROOM that has none is left to the Fab drawing. Exits 1 with one FAIL line per broken rule.
"""
import math
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tiles as T  # noqa: E402
from tilelib import rot, rot_box  # noqa: E402

EDGE = 0.3          # place_cardedge.free(): a part's box stays this far inside the board
CLEAR = 0.2         # copper clearance of the board's signal class
FEED_KEEP = 2.5     # tile_place.FEED_KEEP
FEEDS = ("/RF1_ANT", "/RF2_ANT")

b = pcbnew.LoadBoard(sys.argv[1])
mm, MM = pcbnew.ToMM, pcbnew.FromMM
fps = {f.GetReference(): f for f in b.GetFootprints()}
outline = pcbnew.SHAPE_POLY_SET()
b.GetBoardPolygonOutlines(outline, False)


def bb(x):
    return mm(x.GetLeft()), mm(x.GetTop()), mm(x.GetRight()), mm(x.GetBottom())


def court(f):
    return f.GetCourtyard(pcbnew.B_CrtYd if f.IsFlipped() else pcbnew.F_CrtYd)


def box_of(f):
    c = court(f)
    l, t, r, bt = bb(c.BBox() if c.OutlineCount() else f.GetBoundingBox(False))
    for p in f.Pads():
        q = bb(p.GetBoundingBox())
        l, t, r, bt = min(l, q[0]), min(t, q[1]), max(r, q[2]), max(bt, q[3])
    return l, t, r, bt


def gap(a, c):
    """Distance between two boxes, mm; negative: how far they reach into each other on the axis that separates least."""
    dx, dy = max(a[0] - c[2], c[0] - a[2]), max(a[1] - c[3], c[1] - a[3])
    return math.hypot(max(dx, 0), max(dy, 0)) if max(dx, dy) > 0 else max(dx, dy)


def seg_box(ax, ay, ex, ey, box):
    """Distance from the segment to the box, sampled every 0.05 mm."""
    n = max(1, int(math.hypot(ex - ax, ey - ay) / 0.05))
    pts = ((ax + (ex - ax) * k / n, ay + (ey - ay) * k / n) for k in range(n + 1))
    return min(gap((px, py, px, py), box) for px, py in pts)


# A part that is a member of a tile (its anchor, a step or a rest part) stands inside that tile's own keep boxes where the
# tile draws it: those boxes keep OTHER tiles' parts out of the tile's room. For such a part the boxes its own tile hangs
# on the part it is placed beside are not counted (R169, the RILM of U45 in tile deploy, moved 0.35 mm along its own row:
# the boxes on U45, not those on U46 or U47 of the same tile); its clearance to its tile's copper is the DRC's, and the
# courtyard rule above holds against every part.
OWN = {}        # part -> its tile
for t in T.TILES:
    for r in [t["anchor"]] + [s[0] for s in t.get("steps", ())] + list(t.get("rest", ())):
        OWN[r] = t["name"]
KEEPS = []      # (tile, the part the box hangs on, box on the board)
for t in T.TILES:
    for ref, k in t.get("keep", ()):
        a = fps[ref]
        l, tp, r, bt = rot_box(k, int(round(a.GetOrientationDegrees())) % 360)
        ox, oy = mm(a.GetPosition().x), mm(a.GetPosition().y)
        KEEPS.append((t["name"], ref, (ox + l, oy + tp, ox + r, oy + bt)))
LABELS = {**T.SILK_LABELS, **T.SILK_LABELS_IF_ROOM}
fails = []
for ref in sorted(T.LATE_MOVE):
    u, at, turn = T.late_pose(ref)
    f, a = fps[ref], fps[u]
    if turn is not None and abs((f.GetOrientationDegrees() - a.GetOrientationDegrees() - turn + 180) % 360 - 180) > 0.01:
        fails.append(f"{ref}: turned {f.GetOrientationDegrees():.1f} degrees, the table says {(a.GetOrientationDegrees() + turn) % 360:.1f} ({u} and {turn})")
    x, y = rot(at[0], at[1], int(round(a.GetOrientationDegrees())) % 360)
    want = (round(mm(a.GetPosition().x) + x, 4), round(mm(a.GetPosition().y) + y, 4))
    got = (mm(f.GetPosition().x), mm(f.GetPosition().y))
    if math.hypot(got[0] - want[0], got[1] - want[1]) > 0.001:
        fails.append(f"{ref}: at ({got[0]:.3f}, {got[1]:.3f}), tiles.LATE_MOVE says ({want[0]:.3f}, {want[1]:.3f})")
    box = box_of(f)
    inner = (box[0] - EDGE, box[1] - EDGE, box[2] + EDGE, box[3] + EDGE)
    if not all(outline.Contains(pcbnew.VECTOR2I(MM(px), MM(py))) for px in inner[0::2] for py in inner[1::2]):
        fails.append(f"{ref}: box {tuple(round(v, 2) for v in box)} is less than {EDGE} mm inside Edge.Cuts")
    c, cb, near = court(f), bb(court(f).BBox()), None
    for o in fps.values():
        if o is f:
            continue
        if o.IsFlipped() == f.IsFlipped():
            q = court(o)
            if q.OutlineCount() and gap(cb, bb(q.BBox())) < 0:
                hit = pcbnew.SHAPE_POLY_SET(c)
                hit.BooleanIntersection(q)
                if hit.Area() > 0:
                    fails.append(f"{ref}: courtyard overlaps the courtyard of {o.GetReference()} ({hit.Area() / 1e12:.3f} mm2)")
            if q.OutlineCount():
                d = gap(cb, bb(q.BBox()))
                near = min(near or (d, o.GetReference()), (d, o.GetReference()))
        else:
            for p in o.Pads():
                if p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH) and gap(cb, bb(p.GetBoundingBox())) < 0:
                    fails.append(f"{ref}: courtyard overlaps the through-hole pad {o.GetReference()}.{p.GetNumber()}")
    pads = [bb(p.GetBoundingBox()) for p in f.Pads()]
    grown = [(p[0] - CLEAR, p[1] - CLEAR, p[2] + CLEAR, p[3] + CLEAR) for p in pads]
    kd, kc = [], []
    for name, on, k in KEEPS:
        if OWN.get(ref) == name and on == u:
            continue
        d = min(gap(g, k) for g in grown)
        kd.append((d, name))
        kc.append((gap(cb, k), name))
        if d < 0:
            fails.append(f"{ref}: pad copper with its {CLEAR} mm clearance reaches {-d:.3f} mm into a keep box of tile {name} {tuple(round(v, 2) for v in k)}")
    fd = min((seg_box(mm(t.GetStart().x), mm(t.GetStart().y), mm(t.GetEnd().x), mm(t.GetEnd().y), box), t.GetNetname())
             for t in b.GetTracks() if t.GetNetname() in FEEDS and t.GetClass() != "PCB_VIA")
    if fd[0] < FEED_KEEP:
        fails.append(f"{ref}: {fd[0]:.2f} mm from the RF feed {fd[1]} (parts keep {FEED_KEEP} mm)")
    silk = pcbnew.B_SilkS if f.IsFlipped() else pcbnew.F_SilkS
    texts = [(d, None) for d in b.GetDrawings() if d.GetLayer() == silk]
    texts += [(d, o) for o in fps.values() for d in list(o.GraphicalItems()) + list(o.GetFields()) if d.GetLayer() == silk and (not hasattr(d, "IsVisible") or d.IsVisible())]
    own = 0
    for d, o in texts:
        tb = bb(d.GetBoundingBox())
        mine = hasattr(d, "GetText") and d.GetText() in LABELS.get(ref, ())
        if mine:
            own += 1
            if gap(tb, box) > T.SILK_REACH:
                fails.append(f"{ref}: its label {d.GetText()} is {gap(tb, box):.1f} mm away (reach {T.SILK_REACH} mm): left where the part stood")
            for o2 in fps.values():
                if o2.IsFlipped() != f.IsFlipped():
                    continue
                if o2 is not f and court(o2).OutlineCount() and gap(tb, bb(court(o2).BBox())) < 0:
                    fails.append(f"{ref}: its label {d.GetText()} lies in the courtyard of {o2.GetReference()}")
                if any(gap(tb, bb(p.GetBoundingBox())) < 0 for p in o2.Pads()):
                    fails.append(f"{ref}: its label {d.GetText()} lies on a pad of {o2.GetReference()}")
        elif o is not f and any(gap(tb, p) < 0 for p in pads) and any(d.HitTest(pcbnew.VECTOR2I(MM((p[0] + p[2]) / 2 + sx * (p[2] - p[0]) / 2), MM((p[1] + p[3]) / 2 + sy * (p[3] - p[1]) / 2)), 0)
                                                                       for p in pads for sx in (-0.7, 0, 0.7) for sy in (-0.7, 0, 0.7)):
            fails.append(f"{ref}: silk of {o.GetReference() if o else 'the board'} lies on its pad")
    kd.sort()
    kc.sort()
    print(f"late move {ref}: at ({got[0]:.3f}, {got[1]:.3f}), {f.GetOrientationDegrees():.0f} degrees, beside {u}; nearest courtyard {near[1]} {near[0]:.3f} mm; pads to the nearest keep box "
          f"({kd[0][1]}) {kd[0][0] + CLEAR:.3f} mm, courtyard to it {kc[0][0]:.3f} mm; RF feed {fd[0]:.1f} mm; labels of its own on silk {own}"
          + (f"; a part of tile {OWN[ref]}: that tile's keep boxes on {u} are not counted" if ref in OWN else ""))
for line in fails:
    print("FAIL late move", line)
print(f"late move check: {len(T.LATE_MOVE)} parts, {len(fails)} failures")
sys.exit(1 if fails else 0)
