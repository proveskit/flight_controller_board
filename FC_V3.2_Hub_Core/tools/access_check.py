"""Fail the build when a part a person plugs, inserts or pulls by hand cannot be reached (tiles.ACCESS).

KiCad python: access_check.py <board.kicad_pcb>
Per part: ring  - the outline grown by `ring` mm touches no other part (top side, plus through-hole pads of
                  back-side parts);
          mouth - the mouth side faces the nearest board edge, the mouth is within tiles.REACH mm of Edge.Cuts,
                  and the strip from the mouth to the edge, as wide as the part, is empty.
Exits 1 and prints one FAIL line per broken rule.
"""
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tiles as T  # noqa: E402
from tilelib import rot  # noqa: E402

b = pcbnew.LoadBoard(sys.argv[1])
fps = {f.GetReference(): f for f in b.GetFootprints()}
outline = pcbnew.SHAPE_POLY_SET()
b.GetBoardPolygonOutlines(outline, False)
MM = pcbnew.ToMM


def box_of(f):
    """Courtyard unioned with every pad (+0.2 mm), as the placer sees the part."""
    c = f.GetCourtyard(pcbnew.B_CrtYd if f.IsFlipped() else pcbnew.F_CrtYd)
    bb = c.BBox() if c.OutlineCount() else f.GetBoundingBox(False)
    l, t, r, bt = MM(bb.GetLeft()), MM(bb.GetTop()), MM(bb.GetRight()), MM(bb.GetBottom())
    for p in f.Pads():
        pb = p.GetBoundingBox()
        l, t = min(l, MM(pb.GetLeft()) - 0.2), min(t, MM(pb.GetTop()) - 0.2)
        r, bt = max(r, MM(pb.GetRight()) + 0.2), max(bt, MM(pb.GetBottom()) + 0.2)
    return (l, t, r, bt)


def obstacles(skip):
    """(ref, box) of everything a hand or plug could hit on the top side."""
    out = []
    for ref, f in fps.items():
        if ref == skip or ref.startswith("FID"):
            continue
        if not f.IsFlipped():
            out.append((ref, box_of(f)))
            continue
        for p in f.Pads():
            if p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH):
                pb = p.GetBoundingBox()
                out.append((f"{ref}.{p.GetNumber()}", (MM(pb.GetLeft()), MM(pb.GetTop()), MM(pb.GetRight()), MM(pb.GetBottom()))))
    return out


def overlap(a, c):
    return a[0] < c[2] - 1e-6 and c[0] < a[2] - 1e-6 and a[1] < c[3] - 1e-6 and c[1] < a[3] - 1e-6


def to_edge(x, y, d, limit=100.0):
    """Distance from (x, y) along d to the first point outside the board outline."""
    s = 0.0
    while s <= limit:
        if not outline.Contains(pcbnew.VECTOR2I(pcbnew.FromMM(x + d[0] * s), pcbnew.FromMM(y + d[1] * s))):
            return s
        s += 0.05
    return float("inf")


def mouth_face(box, d):
    l, t, r, bt = box
    return ((l + r) / 2 + d[0] * (r - l) / 2, (t + bt) / 2 + d[1] * (bt - t) / 2)


fails = []
for ref, a in T.ACCESS.items():
    f = fps.get(ref)
    if f is None:
        fails.append(f"{ref}: not on the board")
        continue
    box = box_of(f)
    others = obstacles(ref)
    note = []
    inner = (box[0] + 0.5, box[1] + 0.5, box[2] - 0.5, box[3] - 0.5)     # courtyards of flush edge parts reach Edge.Cuts
    if not all(outline.Contains(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))) for x in inner[0::2] for y in inner[1::2]):
        fails.append(f"{ref}: outline not on the board")
    if a["ring"]:
        g = (box[0] - a["ring"], box[1] - a["ring"], box[2] + a["ring"], box[3] + a["ring"])
        hit = sorted({r for r, o in others if overlap(g, o)})
        if hit:
            fails.append(f"{ref}: {a['ring']} mm ring touches {' '.join(hit)}")
        note.append(f"ring {a['ring']}")
    if a["mouth"]:
        dists = {d: to_edge(*mouth_face(box, d), d) for d in ((0, -1), (0, 1), (1, 0), (-1, 0))}
        near = min(dists, key=dists.get)
        if a["mouth"] == "any":
            d = near
        else:
            dx, dy = rot(*a["mouth"], f.GetOrientationDegrees())
            d = (round(dx), round(dy))
        dist = dists[d]
        if d != near:
            fails.append(f"{ref}: mouth faces {d}, nearest edge is {near} ({dists[near]:.2f} mm)")
        if dist > T.REACH:
            fails.append(f"{ref}: mouth {dist:.2f} mm from Edge.Cuts (limit {T.REACH})")
        mx, my = mouth_face(box, d)
        ex, ey = mx + d[0] * dist, my + d[1] * dist
        path = ((min(mx, ex), box[1], max(mx, ex), box[3]) if d[0] else (box[0], min(my, ey), box[2], max(my, ey)))
        hit = sorted({r for r, o in others if overlap(path, o)})
        if hit:
            fails.append(f"{ref}: insertion path to the edge blocked by {' '.join(hit)}")
        note.append(f"mouth {'NSEW'[[(0, -1), (0, 1), (1, 0), (-1, 0)].index(d)]} {dist:.2f} mm from edge")
    print(f"access {ref:4s} {a['why']}: {', '.join(note)}")
for line in fails:
    print("FAIL access", line)
print(f"access check: {len(T.ACCESS)} parts, {len(fails)} failures")
sys.exit(1 if fails else 0)
