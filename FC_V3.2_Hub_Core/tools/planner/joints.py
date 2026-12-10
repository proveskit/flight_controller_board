"""joints.py <vb dir> [lines to print]: the angle gate of routing_debt.py on the virtual board (vb.json), for the planned nets: a corner of two lines
that turns more than 45 degrees, an acute angle at a T or star joint, two ends a grid step apart that meet at under 90 degrees, a line that ends on
the middle of another at an angle, an end that meets no end, pad or via of its net and whose copper touches another line of it off a T on that
line's centre line (the overlap rule, reviews X3 and Y1). Joints on a pad or inside a via land of the net are not counted (the gate's own rules, read off routing_debt.py).
The acceptance of the search's own-copper rule (planlib.py): a plan holds 0. Run s7j, build b2: plan jg8 passed every other check of the virtual
board and held 62 (links of one net laid on top of each other with their ends a grid step apart; 0.03 to 0.1 mm pieces next to a turn).
Also counted, apart from the gate's figure: lines of one planned net that lie on top of or against each other along their length (beside_own). Exit 1 on any."""
import sys, json, math, collections
from shapely.geometry import Point
from rv import pad_geom
C = math.cos(math.radians(89.5)); sh = lambda n: n.split("/")[-1]


def joints(d, plan):
    """["net layer what at (x,y)"] for the tracks of the planned nets on a board dump d."""
    ends = collections.defaultdict(list); segs = collections.defaultdict(list); acute = []
    for t in d["tracks"]:
        n = sh(t["net"]); a, e = (t["x1"], t["y1"]), (t["x2"], t["y2"])
        if n not in plan or math.dist(a, e) < 1e-4: continue
        segs[(n, t["layer"])].append((a, e, t["w"]))
        for p, q in ((a, e), (e, a)): ends[(n, t["layer"], round(p[0], 3), round(p[1], 3))].append((q[0] - p[0], q[1] - p[1]))
    vias = collections.defaultdict(list); pads = collections.defaultdict(list)
    for v in d["vias"]: vias[sh(v["net"])].append((v["x"], v["y"], v["d"] / 2))
    for p in d["pads"]: pads[sh(p["net"])].append(p)
    on_via = lambda n, x, y: any(math.hypot(x - vx, y - vy) <= r - 0.1 for vx, vy, r in vias[n])
    on_pad = lambda n, l, x, y: any(l in p["layers"] and pad_geom(p, l).covers(Point(x, y)) for p in pads[n])
    cos = lambda u, v: (u[0] * v[0] + u[1] * v[1]) / (math.hypot(*u) * math.hypot(*v) + 1e-12)
    for (n, l, x, y), vs in ends.items():
        if on_pad(n, l, x, y) or on_via(n, x, y): continue
        lim = math.cos(math.radians(134.5)) if len(vs) == 2 else C
        for i in range(len(vs)):
            for j in range(i + 1, len(vs)):
                if cos(vs[i], vs[j]) > lim: acute.append("%s %s at (%.2f,%.2f)" % (n, l, x, y))
    for (n, l), sg in segs.items():
        for a, e, _ in sg:
            for p, q in ((a, e), (e, a)):
                if on_pad(n, l, *p) or on_via(n, *p): continue
                for c, f, w in sg:
                    if (c, f) == (a, e): continue
                    near = min(math.dist(p, c), math.dist(p, f))
                    if near < w / 2 + 0.02:
                        if 0.005 < near <= 0.15:
                            h0, h1 = (c, f) if math.dist(p, c) < math.dist(p, f) else (f, c)
                            if cos((q[0] - p[0], q[1] - p[1]), (h1[0] - h0[0], h1[1] - h0[1])) > C: acute.append("%s %s acute joint of near ends at (%.2f,%.2f)" % (n, l, p[0], p[1]))
                        continue
                    L = math.dist(c, f); u = ((p[0] - c[0]) * (f[0] - c[0]) + (p[1] - c[1]) * (f[1] - c[1])) / (L * L); off = abs((p[0] - c[0]) * (f[1] - c[1]) - (p[1] - c[1]) * (f[0] - c[0])) / L
                    if 0 < u < 1 and off < 0.02 and C < abs(cos((q[0] - p[0], q[1] - p[1]), (f[0] - c[0], f[1] - c[1]))) < 0.999: acute.append("%s %s mid-span join at (%.2f,%.2f)" % (n, l, p[0], p[1]))
    for (n, l), sg in segs.items():          # routing_debt.py's overlap rule (reviews X3, Y1): an end that meets no end, pad or via and touches own copper off a T
        for a, e, wo in sg:
            for p in (a, e):
                if len(ends[(n, l, round(p[0], 3), round(p[1], 3))]) != 1 or on_via(n, *p) or on_pad(n, l, *p): continue
                inside = on_line = False
                for c, f, w in sg:
                    if (c, f) == (a, e): continue
                    L2 = (f[0] - c[0]) ** 2 + (f[1] - c[1]) ** 2; u = ((p[0] - c[0]) * (f[0] - c[0]) + (p[1] - c[1]) * (f[1] - c[1])) / L2; k = min(1.0, max(0.0, u))
                    if math.dist(p, (c[0] + k * (f[0] - c[0]), c[1] + k * (f[1] - c[1]))) < (w + wo) / 2 - 1e-6:
                        inside = True; on_line |= 0 < u < 1 and abs((p[0] - c[0]) * (f[1] - c[1]) - (p[1] - c[1]) * (f[0] - c[0])) / math.sqrt(L2) < 0.02
                if inside and not on_line: acute.append("%s %s end joined only by overlap at (%.3f,%.3f)" % (n, l, p[0], p[1]))
    return acute


def beside_own(d, plan):
    """["net layer ..."] for every pair of lines of one planned net that run on top of or against each other (copper touching, within 26 degrees of
    the same direction) for more than 0.1 mm of the one's length inside the other's span. The angle gate sees such a pair only where their ends lie
    near each other; the search's rule is that a link meets its own net's copper at a via, a pad, a stub's end or a right-angle T, and nowhere else."""
    segs = collections.defaultdict(list); out = []
    for t in d["tracks"]:
        a, e = (t["x1"], t["y1"]), (t["x2"], t["y2"])
        if sh(t["net"]) in plan and math.dist(a, e) > 1e-4: segs[(sh(t["net"]), t["layer"])].append((a, e, t["w"]))
    for (n, l), sg in segs.items():
        for i, (a, e, w) in enumerate(sg):
            La = math.dist(a, e); k = max(1, int(round(La / 0.025)))
            for c, f, w2 in sg[i + 1:]:
                Lc = math.dist(c, f)
                if abs(((e[0] - a[0]) * (f[0] - c[0]) + (e[1] - a[1]) * (f[1] - c[1])) / (La * Lc)) <= 0.9: continue
                if min(max(a[0], e[0]), max(c[0], f[0])) - max(min(a[0], e[0]), min(c[0], f[0])) < -0.3 or min(max(a[1], e[1]), max(c[1], f[1])) - max(min(a[1], e[1]), min(c[1], f[1])) < -0.3: continue
                run = 0.0
                for s in range(k + 1):
                    q = (a[0] + (e[0] - a[0]) * s / k, a[1] + (e[1] - a[1]) * s / k)
                    u = ((q[0] - c[0]) * (f[0] - c[0]) + (q[1] - c[1]) * (f[1] - c[1])) / (Lc * Lc); off = abs((q[0] - c[0]) * (f[1] - c[1]) - (q[1] - c[1]) * (f[0] - c[0])) / Lc
                    if 1e-6 < u < 1 - 1e-6 and off < (w + w2) / 2 - 1e-6: run += La / k
                if run > 0.1: out.append("%s %s (%.2f,%.2f)-(%.2f,%.2f) lies %.2f mm on or against (%.2f,%.2f)-(%.2f,%.2f)" % (n, l, *a, *e, run, *c, *f))
    return out


if __name__ == "__main__":
    d = json.load(open(sys.argv[1] + "/vb.json")); plan = json.load(open(sys.argv[1] + "/plan.json")); acute = joints(d, plan); own = beside_own(d, plan)
    for x in own[:int(sys.argv[2]) if len(sys.argv) > 2 else 6]: print("FAIL own copper " + x)
    print("own copper on the virtual board: %d pairs of lines of one net on top of or against each other %s" % (len(own), dict(collections.Counter(x.split()[0] for x in own)) if own else ""))
    for x in acute[:int(sys.argv[2]) if len(sys.argv) > 2 else 12]: print("FAIL angle " + x)
    by = collections.Counter(x.split()[0] for x in acute)
    print("angle gate on the virtual board: %d planned nets, %d acute or right-angle joints %s" % (len(plan), len(acute), dict(by) if by else "")); sys.exit(1 if acute or own else 0)
