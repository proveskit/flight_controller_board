"""Fail the build when drawn late copper breaks the crystals' keep-out, which the router holds its own nets to.

KiCad python: crystal_keepout_check.py <routed board.kicad_pcb>
maze_route.py keeps the net stages off the crystals (N_NOGO); the copper a tile names copper_late= is drawn by hand and
laid by route_recipes.py --late, which checks none of it. For every net with late copper, on the board as it ends:
  via    no via land within KEEP mm of the courtyard of a crystal (1.0) or of a load capacitor (0.8);
  F.Cu   no track within the same distance;
  L3     no track under the courtyard.
A breach the owner has accepted is in buses.CRYSTAL_WAIVER as (net, part, kind) -> (bound, reason): the smallest
distance for a via or an F.Cu track, the longest run for L3. The check prints each one, fails when the board is worse
than the bound and fails on a waiver the board no longer needs. Exits 1 with one FAIL line per broken rule.
"""
import collections
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import buses as B  # noqa: E402
import tiles as T  # noqa: E402

KEEP = {"Y2": 1.0, "Y3": 1.0, "C89": 0.8, "C90": 0.8, "C91": 0.8, "C92": 0.8}      # maze_route.N_NOGO holds the same numbers

b = pcbnew.LoadBoard(sys.argv[1])
mm, MM = pcbnew.ToMM, pcbnew.FromMM
fps = {f.GetReference(): f for f in b.GetFootprints()}


def pad_net(spec):
    ref, num = spec.partition("@")[0].split(".")
    return next(p for p in fps[ref].Pads() if p.GetNumber() == num).GetNetname()


LATE = {pad_net(it[1]) for t in T.TILES for it in t.get("copper_late", ())}
found = collections.defaultdict(list)      # (net, part, kind) -> measures
for ref, keep in KEEP.items():
    c = fps[ref].GetCourtyard(pcbnew.F_CrtYd)
    grown = pcbnew.SHAPE_POLY_SET(c)
    grown.Inflate(MM(keep), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, MM(0.005))
    for t in b.GetTracks():
        net = t.GetNetname()
        if net not in LATE:
            continue
        short = net.split("/")[-1]
        if t.GetClass() == "PCB_VIA":
            p, r = t.GetPosition(), t.GetWidth(pcbnew.F_Cu) // 2
            if grown.Collide(p, r):
                d = next(k for k in range(0, 2001) if c.Collide(p, r + MM(k * 0.005)))
                found[(short, ref, "via")].append(round(d * 0.005, 3))
        elif t.GetLayer() == pcbnew.F_Cu:
            seg = pcbnew.SEG(t.GetStart(), t.GetEnd())
            if grown.Collide(seg, t.GetWidth() // 2):
                d = next(k for k in range(0, 2001) if c.Collide(seg, t.GetWidth() // 2 + MM(k * 0.005)))
                found[(short, ref, "F.Cu")].append(round(d * 0.005, 3))
        elif t.GetLayer() == pcbnew.In2_Cu:
            a, e = t.GetStart(), t.GetEnd()
            n = max(1, int(mm(t.GetLength()) / 0.01))
            inside = sum(1 for k in range(n + 1) if c.Contains(pcbnew.VECTOR2I(a.x + (e.x - a.x) * k // n, a.y + (e.y - a.y) * k // n)))
            if inside:
                found[(short, ref, "L3")].append(mm(t.GetLength()) * inside / (n + 1))
fails = []
for key in sorted(set(found) | set(B.CRYSTAL_WAIVER)):
    net, ref, kind = key
    m = found.get(key)
    w = B.CRYSTAL_WAIVER.get(key)
    if not m:
        fails.append(f"waiver for {net} at {ref} ({kind}) is not needed any more: remove it from buses.CRYSTAL_WAIVER")
        continue
    got = round(sum(m), 2) if kind == "L3" else min(m)
    what = f"{got:.2f} mm on L3 under its courtyard" if kind == "L3" else f"{kind} {got:.3f} mm from its courtyard (keep {KEEP[ref]} mm)"
    if w is None:
        fails.append(f"{net} at {ref}: {what}")
    elif (got > w[0] + 0.005) if kind == "L3" else (got < w[0] - 0.005):
        fails.append(f"{net} at {ref}: {what}, worse than the waiver's {w[0]}")
    else:
        print(f"crystal keep-out waived: {net} at {ref}: {what} (bound {w[0]}): {w[1]}")
for line in fails:
    print("FAIL crystal keep-out", line)
print(f"crystal keep-out check: {len(LATE)} nets with late copper, {len(found)} breaches, {len(found) - sum(1 for k in found if k in B.CRYSTAL_WAIVER)} not waived, {len(fails)} failures")
sys.exit(1 if fails else 0)
