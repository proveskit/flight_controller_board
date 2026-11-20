"""Fail the build when a cited datasheet layout rule got worse on the board than in its floor-planned tile.

KiCad python: tile_rule_check.py <board.kicad_pcb> <tiles_dir>
For every tile step that cites a rule (tools/tiles.py `rule=`), the floor plan (tiles/<name>.json) records the
distance from the part's pad on the target's net to the target pin. The same distance is measured on the board.
A rule fails when the board value exceeds the floor-plan value by more than SLACK mm and by more than RATIO.
"Away" rules (keep a part at least d mm from a net) are checked directly on the board.
Review 2 L14: the on-board re-solve of the charger moved L1 from 3.5 mm to 8.0 mm with no check catching it.
"""
import json
import math
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tiles as T  # noqa: E402

SLACK, RATIO = 1.5, 1.5
b = pcbnew.LoadBoard(sys.argv[1])
TD = sys.argv[2]
mm = pcbnew.ToMM
pads = {}
for f in b.GetFootprints():
    for p in f.Pads():
        pads.setdefault(f.GetReference(), []).append((p.GetNumber(), p.GetNetname(), mm(p.GetPosition().x), mm(p.GetPosition().y)))


def pin(target):
    ref, num = target.split(".")
    return next(((net, x, y) for n, net, x, y in pads.get(ref, []) if n == num), None)


def short(net):
    return net.split("/")[-1]


fails, checked = [], 0
for t in T.TILES:
    path = os.path.join(TD, t["name"] + ".json")
    if not os.path.exists(path):
        continue
    plan = {(r["ref"], r["target"]): r["mm"] for r in json.load(open(path)).get("rules", [])}
    for ref, target, opt in t["steps"]:
        tp = pin(target) if target else None
        if opt.get("rule") and tp and (ref, target) in plan:
            d = min((math.hypot(x - tp[1], y - tp[2]) for _, net, x, y in pads.get(ref, []) if net == tp[0]), default=None)
            if d is None:
                continue
            checked += 1
            fp = plan[(ref, target)]
            slack = opt.get("tol", SLACK)   # tiles.py tol=: a rule whose datasheet gives no distance
            if d > fp + slack and d > fp * RATIO:
                fails.append(f"{t['name']}: {ref} -> {target} {d:.2f} mm on the board, {fp:.2f} mm in the floor plan ({opt['rule']})")
        for net, dmin in opt.get("away", []):
            pts = [(x, y) for r, pl in pads.items() if r != ref for _, n, x, y in pl if short(n) == net]
            mine = [(x, y) for _, _, x, y in pads.get(ref, [])]
            if pts and mine:
                checked += 1
                near = min(math.hypot(a - c, bb - dd) for a, bb in mine for c, dd in pts)
                if near < dmin - 0.5:
                    fails.append(f"{t['name']}: {ref} is {near:.2f} mm from {net}, rule keeps it {dmin} mm away")
# cell thermometers keep KEEP_T from the VBUSP e-fuses (tiles.py)
cen = {r: (sum(p[2] for p in pl) / len(pl), sum(p[3] for p in pl) / len(pl)) for r, pl in pads.items()}
for t_ in T.TEMP:
    for h in T.HOT:
        if t_ in cen and h in cen:
            checked += 1
            d = math.hypot(cen[t_][0] - cen[h][0], cen[t_][1] - cen[h][1])
            if d < T.KEEP_T - 0.5:
                fails.append(f"{t_} is {d:.1f} mm from e-fuse {h}, cell thermometers keep {T.KEEP_T} mm (tiles.py)")
for line in fails:
    print("FAIL rule", line)
print(f"tile rule check: {checked} rules, {len(fails)} failures")
sys.exit(1 if fails else 0)
