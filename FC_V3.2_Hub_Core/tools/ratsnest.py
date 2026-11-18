"""Routing estimate for a placed board: ratsnest length (sum of the minimum spanning tree of every net over
its pad centres), estimated crossings (pairs of ratsnest edges of different nets that intersect), and a
channel-density map (ratsnest length per 5 mm cell).

KiCad python: ratsnest.py <board.kicad_pcb> [out.json]
GND and +3V3 are reported apart: they go on planes, so the signal figure leaves them out.
"""
import json
import sys

import pcbnew

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from tilelib import PLANES, mst_length, short  # noqa: E402

X0, Y0, S, CELL = 100.0, 100.0, 91.0, 5.0


def cross(a, b, c, d):
    """Proper intersection of segments ab and cd (shared end points do not count)."""
    def o(p, q, r):
        v = (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
        return (v > 1e-9) - (v < -1e-9)
    return o(a, b, c) * o(a, b, d) < 0 and o(c, d, a) * o(c, d, b) < 0


def measure(board):
    nets = {}
    for f in board.GetFootprints():
        for p in f.Pads():
            n = p.GetNetname()
            if n and not n.startswith("unconnected-"):
                pos = p.GetPosition()
                nets.setdefault(n, set()).add((round(pcbnew.ToMM(pos.x), 3), round(pcbnew.ToMM(pos.y), 3)))
    per, edges = {}, []
    for n, pts in sorted(nets.items()):
        length, e = mst_length(sorted(pts))
        per[n] = length
        if short(n) not in PLANES:
            edges += [(n, a, b) for a, b in e]
    sig = sum(v for n, v in per.items() if short(n) not in PLANES)
    crossings = 0
    edges.sort(key=lambda e: min(e[1][0], e[2][0]))
    for i, (n1, a, b) in enumerate(edges):
        hi = max(a[0], b[0])
        for n2, c, d in edges[i + 1:]:
            if min(c[0], d[0]) > hi:
                break
            if n1 != n2 and cross(a, b, c, d):
                crossings += 1
    ncell = int(S / CELL) + 1
    dens = [[0.0] * ncell for _ in range(ncell)]
    for _, a, b in edges:      # spread each edge's length over the cells it passes (sampled every 0.5 mm)
        length = ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5
        k = max(1, int(length / 0.5))
        for j in range(k):
            t = (j + 0.5) / k
            cx, cy = int((a[0] + (b[0] - a[0]) * t - X0) / CELL), int((a[1] + (b[1] - a[1]) * t - Y0) / CELL)
            if 0 <= cx < ncell and 0 <= cy < ncell:
                dens[cy][cx] += length / k
    return dict(signal_mm=round(sig, 1), planes_mm={short(n): round(v, 1) for n, v in per.items() if short(n) in PLANES},
                crossings=crossings, nets=len(per), edges=len(edges),
                longest=sorted(((round(v, 1), n) for n, v in per.items() if short(n) not in PLANES), reverse=True)[:12],
                density=[[round(v, 1) for v in row] for row in dens], cell_mm=CELL,
                edge_list=[(n, a, b) for n, a, b in edges])


if __name__ == "__main__":
    m = measure(pcbnew.LoadBoard(sys.argv[1]))
    if len(sys.argv) > 2:
        json.dump(m, open(sys.argv[2], "w"))
    peak = max(max(r) for r in m["density"])
    print(f"ratsnest {m['signal_mm']:.0f} mm over {m['nets'] - len(m['planes_mm'])} signal nets ({m['edges']} edges), "
          f"crossings {m['crossings']}, peak density {peak:.0f} mm per {m['cell_mm']:.0f} mm cell; planes {m['planes_mm']}")
    print("longest:", ", ".join(f"{short(n)} {v:.0f}" for v, n in m["longest"]))
