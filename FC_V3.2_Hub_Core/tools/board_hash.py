"""Hash of what a board IS, not of its file: KiCad writes fresh UUIDs and its own item order on every save.

KiCad python: board_hash.py <board.kicad_pcb> [<other.kicad_pcb>]
Prints a hash over every footprint (reference, position, rotation, side), track and via (net, layer, ends, width or
drill), zone (name, net, layer, outline box, priority) and zone fill area to 0.001 mm2, sorted. With two boards it
prints both and exits 1 when they differ, listing the first differences: the reproducibility gate (two from-scratch
builds must give the same board)."""
import hashlib
import sys

import pcbnew


def dump(path):
    b = pcbnew.LoadBoard(path)
    out = []
    for f in b.GetFootprints():
        out.append(("fp", f.GetReference(), f.GetPosition().x, f.GetPosition().y, round(f.GetOrientationDegrees(), 3), f.GetLayer()))
    for t in b.GetTracks():
        a, e = (t.GetStart().x, t.GetStart().y), (t.GetEnd().x, t.GetEnd().y)
        if e < a:
            a, e = e, a
        out.append(("via" if t.GetClass() == "PCB_VIA" else "trk", t.GetNetname(), t.GetLayer(), a, e,
                    t.GetDrill() if t.GetClass() == "PCB_VIA" else t.GetWidth()))
    for z in b.Zones():
        bb = z.GetBoundingBox()
        for layer in z.GetLayerSet().Seq():
            area = 0 if z.GetIsRuleArea() else round(z.GetFilledPolysList(layer).Area() / 1e9)      # 0.001 mm2
            out.append(("zone", z.GetZoneName(), z.GetNetname(), layer, bb.GetLeft(), bb.GetTop(), bb.GetWidth(), bb.GetHeight(),
                        z.GetAssignedPriority(), area))
    return sorted(out, key=repr)


d = [dump(p) for p in sys.argv[1:3]]
for p, x in zip(sys.argv[1:3], d):
    print(hashlib.sha256(repr(x).encode()).hexdigest()[:16], len(x), "items", p)
if len(d) == 2 and d[0] != d[1]:
    only = [("-", i) for i in d[0] if i not in set(d[1])][:6] + [("+", i) for i in d[1] if i not in set(d[0])][:6]
    for s_, i in only:
        print(s_, i)
    print("boards differ")
    sys.exit(1)
