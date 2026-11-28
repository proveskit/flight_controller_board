"""The cut of a line at the edge of the 0.15 mm region inside the mcu_escape area (from the first attempt's emit.py)."""
import math
from nroute_rules import MCU_IN
inside = lambda q: MCU_IN[0] - 1e-6 <= q[0] <= MCU_IN[2] + 1e-6 and MCU_IN[1] - 1e-6 <= q[1] <= MCU_IN[3] + 1e-6
def cut(a, e):
    """Parameters where a-e crosses the region's edge."""
    ts = []
    for ax_, lo, hi in ((0, MCU_IN[0], MCU_IN[2]), (1, MCU_IN[1], MCU_IN[3])):
        d = e[ax_] - a[ax_]
        if abs(d) < 1e-9: continue
        for v in (lo, hi):
            t = (v - a[ax_]) / d
            if 1e-6 < t < 1 - 1e-6:
                q = (a[0] + t * (e[0] - a[0]), a[1] + t * (e[1] - a[1]))
                if inside(q): ts.append(t)
    out = []      # no piece shorter than 0.2 mm: the cut moves to the inside end, or 0.2 mm further inside
    L = math.dist(a, e)
    for t in sorted(set(round(t, 9) for t in ts)):
        t_in = 0.0 if inside(a) else 1.0
        if abs(t - t_in) * L < 0.2: continue                      # the whole segment stays 0.2 mm wide
        if abs(t - (1 - t_in)) * L < 0.2:
            t = t + (0.2 / L if t_in == 1.0 else -0.2 / L)
            if abs(t - t_in) * L < 0.2: continue
        out.append(t)
    return out
