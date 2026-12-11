"""Fail the build when two drilled holes lie closer, edge to edge, than the project's min_hole_to_hole.

KiCad python: hole_gap_check.py <board.kicad_pcb> [--list]
KiCad 10.0.6's own hole-to-hole test reads round drilled holes only: a pad with an oval drill (a milled slot) is
tested against nothing, so a via drilled beside or into a plated slot passes DRC (found 2026-12-10 on 1a843a2: a BM
via whose drill overlapped BT13.2's slot by 0.025 mm, two GND vias 0.024 and 0.145 mm from J12.S1's). This gate reads
every hole of the board as it ends, whoever drew it: vias, and pads with a drill, plated or not, round or oval. A
hole is a line between two centres with an end radius (a round hole has both centres at one place); the gap is the
distance between the two lines less both radii. Every pair is tested, same net too (a fab matter, not a short), two
pads of one footprint too. The bound is min_hole_to_hole of the .kicad_pro beside the board, never a constant here.
Prints one FAIL line per pair under the bound and exits 1; --list prints every pair that holds a slot and lies
under twice the bound.
"""
import json
import math
import os
import sys

import pcbnew

EPS = 1e-6      # mm; board coordinates are whole nanometres


def bound_of(board_path):
    """min_hole_to_hole of the project file beside the board, in mm; a ValueError that says why when it cannot be read."""
    pro = os.path.splitext(board_path)[0] + ".kicad_pro"
    if not os.path.exists(pro):
        raise ValueError(f"no project file {pro} to read min_hole_to_hole from")
    try:
        with open(pro) as fh:
            return float(json.load(fh)["board"]["design_settings"]["rules"]["min_hole_to_hole"])
    except (KeyError, TypeError, ValueError):
        raise ValueError(f"{pro} holds no board.design_settings.rules.min_hole_to_hole")


def holes_of(b):
    """[(x1, y1, x2, y2, r, text, is_slot)] in mm for every via and every pad with a drill."""
    mm = pcbnew.ToMM
    out = []
    for t in b.GetTracks():
        if t.Type() != pcbnew.PCB_VIA_T:
            continue
        c, d = t.GetPosition(), mm(t.GetDrillValue())
        x, y = mm(c.x), mm(c.y)
        out.append((x, y, x, y, d / 2, f"via {t.GetNetname() or '(no net)'} ({x:.3f}, {y:.3f}) drill {d:.3f}", False))
    for f in b.GetFootprints():
        for p in f.Pads():
            d = p.GetDrillSize()
            if d.x <= 0 or d.y <= 0:
                continue
            hole = p.GetEffectiveHoleShape()      # KiCad's own reading of the slot: a line and a width
            g, c = hole.GetSeg(), p.GetPosition()
            slot = d.x != d.y
            kind = f"slot {mm(d.x):.3f} x {mm(d.y):.3f}" if slot else f"drill {mm(d.x):.3f}"
            text = f"pad {f.GetReference()}.{p.GetNumber()} {p.GetNetname() or '(no net)'} ({mm(c.x):.3f}, {mm(c.y):.3f}) {kind}"
            out.append((mm(g.A.x), mm(g.A.y), mm(g.B.x), mm(g.B.y), mm(hole.GetWidth()) / 2, text, slot))
    return out


def _pt_seg(px, py, x1, y1, x2, y2):
    vx, vy = x2 - x1, y2 - y1
    l2 = vx * vx + vy * vy
    t = 0.0 if l2 == 0 else max(0.0, min(1.0, ((px - x1) * vx + (py - y1) * vy) / l2))
    return math.hypot(px - x1 - t * vx, py - y1 - t * vy)


def _cross(ax, ay, bx, by, cx, cy):
    return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)


def seg_dist(s, t):
    """Distance between two lines (x1, y1, x2, y2, ...); 0 when they cross."""
    a1, a2, b1, b2 = (s[0], s[1]), (s[2], s[3]), (t[0], t[1]), (t[2], t[3])
    if a1 != a2 and b1 != b2:
        d1, d2 = _cross(*a1, *a2, *b1), _cross(*a1, *a2, *b2)
        d3, d4 = _cross(*b1, *b2, *a1), _cross(*b1, *b2, *a2)
        if d1 * d2 < 0 and d3 * d4 < 0:
            return 0.0
    return min(_pt_seg(*a1, *b1, *b2), _pt_seg(*a2, *b1, *b2), _pt_seg(*b1, *a1, *a2), _pt_seg(*b2, *a1, *a2))


def pairs_under(holes, reach):
    """[(gap, i, j)] for every pair of holes whose edges lie under reach mm apart, nearest first."""
    cell = max(1.0, reach + 2 * max((h[4] for h in holes), default=0.0))
    grid = {}
    for i, h in enumerate(holes):
        for gx in range(int(math.floor((min(h[0], h[2]) - h[4]) / cell)), int(math.floor((max(h[0], h[2]) + h[4]) / cell)) + 1):
            for gy in range(int(math.floor((min(h[1], h[3]) - h[4]) / cell)), int(math.floor((max(h[1], h[3]) + h[4]) / cell)) + 1):
                grid.setdefault((gx, gy), []).append(i)
    seen, out = set(), []
    for (gx, gy), own in grid.items():
        near = [j for ax in (-1, 0, 1) for ay in (-1, 0, 1) for j in grid.get((gx + ax, gy + ay), ())]
        for i in own:
            for j in near:
                if j <= i or (i, j) in seen:
                    continue
                seen.add((i, j))
                gap = seg_dist(holes[i], holes[j]) - holes[i][4] - holes[j][4]
                if gap < reach - EPS:
                    out.append((gap, i, j))
    return sorted(out)


def shown(gap):
    """A gap to the micron; edges that touch (a nanometre of overlap from a float's rounding) read 0.000, not -0.000."""
    return f"{gap:.3f}".replace("-0.000", "0.000")


def main(argv):
    board = argv[1]
    try:
        bound = bound_of(board)
    except ValueError as why:
        print(f"FAIL hole gap: {why}")
        return 1
    holes = holes_of(pcbnew.LoadBoard(board))
    slots = sum(1 for h in holes if h[6])
    found = pairs_under(holes, 2 * bound if "--list" in argv else bound)
    bad = [p for p in found if p[0] < bound - EPS]
    for gap, i, j in bad:
        what = "the drills overlap" if shown(gap).startswith("-") else "under the bound"
        print(f"FAIL hole gap: {holes[i][5]} to {holes[j][5]}: {shown(gap)} mm, {what} (min_hole_to_hole {bound:.3f})")
    if "--list" in argv:
        for gap, i, j in found:
            if gap >= bound - EPS and (holes[i][6] or holes[j][6]):
                print(f"hole gap near: {holes[i][5]} to {holes[j][5]}: {shown(gap)} mm")
    least = min((p[0] for p in pairs_under(holes, 4 * bound)), default=None)
    print(f"hole gap check: {len(holes)} holes ({slots} slots), bound {bound:.3f} mm from the project file, "
          f"{len(bad)} pairs under it, least gap {'none within ' + format(4 * bound, '.2f') if least is None else shown(least)} mm")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
