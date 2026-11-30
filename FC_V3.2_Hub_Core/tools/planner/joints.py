"""joints.py <vb dir>: the angle gate of routing_debt.py on the virtual board (vb.json), for the planned nets: a corner of two lines that turns more
than 45 degrees, an acute angle at a T or star joint, two ends a grid step apart that meet at under 90 degrees, a line that ends on the middle of
another at an angle. Joints on a pad or inside a via land of the net are not counted (the gate's own rules, read off routing_debt.py). Run s7j, build
b2: plan jg8 passed every check of the virtual board and held 62 such joints (links of one net laid beside each other a grid step apart)."""
import sys, json, math, collections
from shapely.geometry import Point
from rv import pad_geom
d = json.load(open(sys.argv[1] + "/vb.json")); plan = json.load(open(sys.argv[1] + "/plan.json")); sh = lambda n: n.split("/")[-1]
C = math.cos(math.radians(89.5)); ends = collections.defaultdict(list); segs = collections.defaultdict(list); acute = []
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
for x in acute[:int(sys.argv[2]) if len(sys.argv) > 2 else 12]: print("FAIL angle " + x)
by = collections.Counter(x.split()[0] for x in acute)
print("angle gate on the virtual board: %d planned nets, %d acute or right-angle joints %s" % (len(plan), len(acute), dict(by) if by else ""))
