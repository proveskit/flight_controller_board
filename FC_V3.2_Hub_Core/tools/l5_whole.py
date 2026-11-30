"""The count behind "every L5 pour whole": one piece of a net's filled L5 copper must hold all of the net's vias and
through-hole pads. layer_plan.py runs it on the board it has filled, planner/planes.py on the planner's virtual board.
No KiCad object here: holds(i, x, y) says whether piece i of the net's copper contains the point (mm)."""
import math


def count(net, pieces, holds, pts, lone=(), say=print):
    """Print the net's line (and a FAIL line when it is not whole); returns the number of stray and uncovered points.
    pts: the net's vias and through-hole pads; those in lone (test points, resistors: reached by a track) are not asked."""
    held = {}
    out = []
    for q in pts:
        if q in lone:
            continue
        # a through-hole pad sits in its thermal relief: test a ring around it as well as the centre
        probe = [q] + [(q[0] + 1.3 * math.cos(a_), q[1] + 1.3 * math.sin(a_)) for a_ in (0.4, 1.2, 2.0, 2.8, 3.6, 4.4, 5.2, 6.0)]
        k = next((i for i in range(pieces) for x, y in probe if holds(i, x, y)), None)
        if k is None:
            out.append(q)
        else:
            held[k] = held.get(k, 0) + 1
    main = max(held.values()) if held else 0
    stray = sum(held.values()) - main
    say(f"L5 {net}: {pieces} pieces; {len(pts)} vias and through-hole pads, {main} in the main piece, "
        f"{stray} in other pieces, {len(out)} outside the pour" + (": " + " ".join(f"({x:.1f},{y:.1f})" for x, y in out[:8]) if out else ""))
    if stray + len(out):
        say(f"FAIL L5 pour {net}: not whole: {stray} vias and through-hole pads in other pieces, {len(out)} outside the pour")
    return stray + len(out)
