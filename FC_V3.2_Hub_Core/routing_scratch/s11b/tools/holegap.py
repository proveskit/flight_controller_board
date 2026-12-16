"""holegap.py <board.kicad_pcb> <runs/tag.rep.json> <tools dir>: the hole gap rule of preflight.sh (tools/hole_gap_check.py, min_hole_to_hole of the
project file) on the board's own holes plus the plan's new vias (drill 0.3). KiCad python. Last line HOLEGAP PASS or FAIL."""
import sys, json
sys.path.insert(0, sys.argv[3]); import pcbnew, hole_gap_check as H
bound = H.bound_of(sys.argv[1]); holes = H.holes_of(pcbnew.LoadBoard(sys.argv[1])); n0 = len(holes); rep = json.load(open(sys.argv[2]))
for net, e in rep["plan"].items():
    for v in e["vias"]:
        if any(not h[6] and abs(h[0] - v[0]) < 1e-3 and abs(h[1] - v[1]) < 1e-3 and h[5].startswith("via ") for h in holes[:n0]): continue      # a re-laid net's via where it stood
        holes.append((v[0], v[1], v[0], v[1], 0.15, "plan via %s (%.3f, %.3f)" % (net, v[0], v[1]), False))
bad = [(g, i, j) for g, i, j in H.pairs_under(holes, bound) if g < bound - H.EPS]
for g, i, j in bad: print("FAIL hole gap: %s to %s: %s mm" % (holes[i][5], holes[j][5], H.shown(g)))
new = [(g, i, j) for g, i, j in H.pairs_under(holes, 4 * bound) if max(i, j) >= n0]
print("holes %d + %d plan vias, bound %.3f, pairs under it %d (with a plan via: %d), least gap at a plan via %s" % (n0, len(holes) - n0, bound, len(bad), sum(1 for g, i, j in bad if max(i, j) >= n0), H.shown(min(g for g, i, j in new)) if new else "none within %.2f" % (4 * bound)))
print("HOLEGAP", "FAIL" if bad else "PASS")
