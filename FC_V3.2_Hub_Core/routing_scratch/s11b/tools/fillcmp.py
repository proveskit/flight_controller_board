"""fillcmp.py <board a> <board b>: filled zone area (mm2) and piece count per (net, layer) on both boards, the rows that differ (KiCad python)."""
import sys, collections, pcbnew
def fills(p):
    b = pcbnew.LoadBoard(p); out = collections.defaultdict(lambda: [0.0, 0])
    for z in b.Zones():
        for l in z.GetLayerSet().Seq():
            ps = z.GetFilledPolysList(l); k = (z.GetNetname().split("/")[-1], b.GetLayerName(l)); out[k][0] += ps.Area() / 1e12; out[k][1] += ps.OutlineCount()
    return out
a, b = fills(sys.argv[1]), fills(sys.argv[2])
for k in sorted(set(a) | set(b)):
    if abs(a[k][0] - b[k][0]) > 0.05 or a[k][1] != b[k][1]: print("%-14s %-7s %9.1f mm2 %3d pieces -> %9.1f mm2 %3d pieces (%+.1f)" % (k + (a[k][0], a[k][1], b[k][0], b[k][1], b[k][0] - a[k][0])))
