"""Fail the build when copper of another net breaks the crystals' keep-out.

KiCad python: crystal_keepout_check.py <routed board.kicad_pcb>
maze_route.py keeps the net stages' top-layer copper and vias off the crystals (N_NOGO) and leaves L3 under them
open; drawn copper (tiles copper= and copper_late=) is checked by nobody else. So this reads the board as it ends:
every net but the ones on the pads of the crystals and their load capacitors (their own circuit, and its ground),
whichever stage or recipe laid it, and tracks and vias of no net (stage 6 review A4, U7):
  via    no via land within KEEP mm of the courtyard of a crystal (1.0) or of a load capacitor (0.8);
  F.Cu   no track within the same distance;
  L3     no track under the courtyard.
B.Cu under a courtyard is printed and never fails: both ground planes and the L5 pours lie between.
A breach the owner has accepted is in buses.CRYSTAL_WAIVER as (net, part, kind) -> (bound, reason) or (bound, reason,
count): the smallest distance for a via or an F.Cu track, the longest run for L3, and how many vias or track
segments of that net may be there (1 when not given). The check prints each one, fails when the board is worse than
the bound, fails when there are more items than the count (a second breach no worse than the first is still a
second breach), and fails on a waiver the board no longer needs. Exits 1 with one FAIL line per broken rule.
"""
import collections
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import buses as B  # noqa: E402

KEEP = {"Y2": 1.0, "Y3": 1.0, "C89": 0.8, "C90": 0.8, "C91": 0.8, "C92": 0.8}      # maze_route.N_NOGO holds the same numbers

b = pcbnew.LoadBoard(sys.argv[1])
mm, MM = pcbnew.ToMM, pcbnew.FromMM
fps = {f.GetReference(): f for f in b.GetFootprints()}
OWN = {p.GetNetname() for ref in KEEP for p in fps[ref].Pads()}
found = collections.defaultdict(list)      # (net, part, kind) -> measures, one per via or track segment
under_b = collections.defaultdict(float)   # (net, part) -> mm on B.Cu under the courtyard
nets = set()


def run_under(c, t):
    a, e = t.GetStart(), t.GetEnd()
    n = max(1, int(mm(t.GetLength()) / 0.01))
    inside = sum(1 for k in range(n + 1) if c.Contains(pcbnew.VECTOR2I(a.x + (e.x - a.x) * k // n, a.y + (e.y - a.y) * k // n)))
    return mm(t.GetLength()) * inside / (n + 1)


for ref, keep in KEEP.items():
    c = fps[ref].GetCourtyard(pcbnew.F_CrtYd)
    grown = pcbnew.SHAPE_POLY_SET(c)
    grown.Inflate(MM(keep), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, MM(0.005))
    for t in b.GetTracks():
        net = t.GetNetname()
        if net in OWN and net:
            continue
        nets.add(net)
        short = net.split("/")[-1] or "copper of no net"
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
            run = run_under(c, t)
            if run > 0:
                found[(short, ref, "L3")].append(run)
        elif t.GetLayer() == pcbnew.B_Cu:
            run = run_under(c, t)
            if run > 0:
                under_b[(short, ref)] += run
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
    count = w[2] if w and len(w) > 2 else 1
    if w is None:
        fails.append(f"{net} at {ref}: {what}" + (f" ({len(m)} items)" if kind != "L3" and len(m) > 1 else ""))
    elif (got > w[0] + 0.005) if kind == "L3" else (got < w[0] - 0.005):
        fails.append(f"{net} at {ref}: {what}, worse than the waiver's {w[0]}")
    elif kind != "L3" and len(m) > count:
        fails.append(f"{net} at {ref}: {len(m)} items ({kind}) inside the keep-out, the waiver covers {count}: {what} is the nearest")
    elif kind != "L3" and len(m) < count:
        fails.append(f"{net} at {ref}: {len(m)} items ({kind}) inside the keep-out, the waiver names {count}: lower the count in buses.CRYSTAL_WAIVER")
    else:
        print(f"crystal keep-out waived: {net} at {ref}: {what} (bound {w[0]}" + (f", {len(m)} items" if kind != "L3" and count > 1 else "") + f"): {w[1]}")
for (net, ref), run in sorted(under_b.items()):
    print(f"crystal keep-out note: {net} runs {run:.2f} mm on B.Cu under {ref} (not a breach)")
for line in fails:
    print("FAIL crystal keep-out", line)
print(f"crystal keep-out check: {len(nets)} nets checked ({len(OWN)} of the crystals' own left out), {len(found)} breaches, "
      f"{len(found) - sum(1 for k in found if k in B.CRYSTAL_WAIVER)} not waived, {len(fails)} failures")
sys.exit(1 if fails else 0)
