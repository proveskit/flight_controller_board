"""Placement cost in one line: minimum-spanning-tree length of every net's pads (plane nets left out), and of the
power-path nets alone. KiCad python: ratsnest_len.py <board.kicad_pcb> [NET ...] (named nets are listed)."""
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tile_place import POWER  # noqa: E402
from tilelib import mst_length, short  # noqa: E402

b = pcbnew.LoadBoard(sys.argv[1])
mm = pcbnew.ToMM
nets = {}
for f in b.GetFootprints():
    for p in f.Pads():
        n = p.GetNetname()
        if n and not n.startswith("unconnected") and short(n) not in ("GND", "+3V3"):
            nets.setdefault(n, []).append((mm(p.GetPosition().x), mm(p.GetPosition().y)))
L = {n: mst_length(sorted(set(pts)))[0] for n, pts in nets.items()}
print(f"ratsnest: all nets {sum(L.values()):.0f} mm, power-path nets {sum(v for n, v in L.items() if short(n) in POWER):.0f} mm, "
      f"longest {', '.join(f'{short(n)} {v:.0f}' for n, v in sorted(L.items(), key=lambda kv: -kv[1])[:8])}")
for n in sys.argv[2:]:
    print(" ", n, [f"{short(k)} {v:.1f}" for k, v in L.items() if short(k) == n])
