"""Distance from each support part to the IC pin it serves (family.py), for a placed board.
KiCad python: measure_families.py <board.kicad_pcb> <netlist.xml>  -> per-kind median and count under 5 mm"""
import math
import statistics
import sys

import pcbnew

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from family import families  # noqa: E402

b = pcbnew.LoadBoard(sys.argv[1])
fps = {f.GetReference(): f for f in b.GetFootprints()}
ics = sorted((r for r in fps if r.startswith(("U", "IC")) and not fps[r].IsFlipped()),
             key=lambda r: -fps[r].GetBoundingBox(False).GetArea())
fam = families(sys.argv[2], ics)
rows = []
for ic, parts in fam.items():
    for part, pin in parts:
        if part not in fps:
            continue
        pp = next(p for p in fps[ic].Pads() if p.GetNumber() == pin).GetPosition()
        d = min(math.dist((pcbnew.ToMM(pp.x), pcbnew.ToMM(pp.y)), (pcbnew.ToMM(q.GetPosition().x), pcbnew.ToMM(q.GetPosition().y))) for q in fps[part].Pads())
        kind = "decap" if part.startswith("C") and any(n.GetNetname() == "GND" for n in fps[part].Pads()) else "support"
        rows.append((kind, ic, part, d))
for kind in ("support", "decap"):
    ds = [r[3] for r in rows if r[0] == kind]
    print(f"{kind:8s} n={len(ds):3d} median {statistics.median(ds):5.1f} mm  under 5 mm {sum(d < 5 for d in ds):3d}  under 10 mm {sum(d < 10 for d in ds):3d}")
for ic in ("U12", "U10", "IC6", "U18", "U13", "U6"):
    ds = sorted((round(r[3], 1), r[2]) for r in rows if r[1] == ic)
    print(ic, ds[:12])
