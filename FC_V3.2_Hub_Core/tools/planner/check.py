"""check.py <plan.json> [kept|moved]: geometric self-check of a plan against the real board copper (shapely, exact shapes,
not the planner's maps). Prints the minima and every breach. A plan is lines and vias in board mm, not copper."""
import sys, os, json, math, collections, shapely
from rv import *
from shapely.strtree import STRtree
from defq import G as GRP
from emit_cut import cut
from cal import linew, NARROW
plan = json.load(open(sys.argv[1])); res = sys.argv[2]; BASE = os.environ.get("SWQ_BASE", "base_" + res)
b = Board(BASE + "/now.json"); RL = ["F.Cu", "L3_SIG", "B.Cu"]; sh = lambda n: n.split("/")[-1]
MCU_IN = (153.7, 152.2, 170.8, 169.3); ins = lambda q: MCU_IN[0] - 1e-6 <= q[0] <= MCU_IN[2] + 1e-6 and MCU_IN[1] - 1e-6 <= q[1] <= MCU_IN[3] + 1e-6
nets = {n: e for n, e in plan.items() if not n.startswith("_")}
MCU = [poly(z["outline"]) for z in b.zones if z["keepout"] and z["name"] == "mcu_escape"][0]
# board copper per layer: (geometry, net)
cu = {k: [] for k in range(3)}
for t in b.tracks:
    if t["layer"] in RL: cu[RL.index(t["layer"])].append((seg_geom(t), sh(t["net"]), MCU.contains(seg_geom(t)), False))
for v in b.vias:
    for k in range(3): cu[k].append((Point(v["x"], v["y"]).buffer(v["d"] / 2, quad_segs=16), sh(v["net"]), MCU.contains(Point(v["x"], v["y"]).buffer(v["d"] / 2)), False))
for p in b.pads:
    for k, l in enumerate(RL):
        if l in p["layers"]: cu[k].append((pad_geom(p, l), sh(p["net"]), MCU.contains(pad_geom(p, l)), False))
for z in b.zones:
    if z["keepout"]: continue
    for l, f in z["fill"].items():
        if l in RL and (z["name"].startswith("recipe") or sh(z["net"]) not in ("GND", "+3V3")): cu[RL.index(l)].append((poly(f), sh(z["net"]), False, True))
tree = {k: STRtree([g for g, _, _, _ in cu[k]]) for k in range(3)}
bar = [(v["x"], v["y"], v["drill"], v["d"], sh(v["net"])) for v in b.vias] + [(p["x"], p["y"], max(p["drill"], p.get("drilly", 0)), max(pad_geom(p, p["layers"][0]).bounds[2] - pad_geom(p, p["layers"][0]).bounds[0], 0.0), sh(p["net"])) for p in b.pads if (p["pth"] or p["npth"]) and abs(p["drill"] - (p.get("drilly") or p["drill"])) < 1e-6]
G = {n: {k: [] for k in range(3)} for n in nets}; bad = []; ang = 0; nseg = 0; joints = 0
for n, e in nets.items():
    for k, pl in e["tracks"]:
        for a, c in zip(pl, pl[1:]):
            nseg += 1; dx, dy = abs(c[0] - a[0]), abs(c[1] - a[1])
            if not (dx < 1e-6 or dy < 1e-6 or abs(dx - dy) < 1e-6): ang += 1; bad.append(("off 45", n, a, c))
            ts = [0.0] + cut(a, c) + [1.0]
            for t0, t1 in zip(ts, ts[1:]):
                p0 = (a[0] + t0 * (c[0] - a[0]), a[1] + t0 * (c[1] - a[1])); p1 = (a[0] + t1 * (c[0] - a[0]), a[1] + t1 * (c[1] - a[1])); mid = ((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2)
                w = 0.15 if ins(mid) and ins(p0) and ins(p1) else linew(n)
                G[n][k].append((LineString([p0, p1]).buffer(w / 2, quad_segs=16), tuple(p0), tuple(p1)))
        for a, c, d in zip(pl, pl[1:], pl[2:]):
            v1 = (c[0] - a[0], c[1] - a[1]); v2 = (d[0] - c[0], d[1] - c[1])
            cs = (v1[0] * v2[0] + v1[1] * v2[1]) / (math.hypot(*v1) * math.hypot(*v2) + 1e-12)
            if cs < 0.7 - 1e-6: joints += 1; bad.append(("joint sharper than 45 deg turn", n, c))
    for x, y in e["vias"]:
        for k in range(3): G[n][k].append((Point(x, y).buffer(0.3, quad_segs=16), (x, y), (x, y)))
mn = dict(board=(9, None), plan=(9, None), mcu=(9, None))
for n in nets:
    for k in range(3):
        for g, a, c in G[n][k]:
            for i in tree[k].query(g.buffer(0.45)):
                og, on, oin, oz = cu[k][i]
                if on == n: continue
                inm = oin and MCU.contains(g)
                d = g.distance(og); key = "mcu" if inm else "board"
                if d < mn[key][0]: mn[key] = (d, (n, on, RL[k], a))
                if d < (0.15 if inm or (n in NARROW and not oz) else 0.2) - 1e-6: bad.append(("gap %.3f to %s" % (d, on), n, RL[k], a, c))      # run s10b: a line of buses.NARROW_NETS to copper that is not a pour, 0.15 mm (.kicad_dru)
names = sorted(nets)
for i, n in enumerate(names):
    for m in names[i + 1:]:
        for k in range(3):
            if not G[n][k] or not G[m][k]: continue
            tm = STRtree([g for g, _, _ in G[m][k]])
            for g, a, c in G[n][k]:
                for j in tm.query(g.buffer(0.45)):
                    d = g.distance(G[m][k][j][0])
                    if d < mn["plan"][0]: mn["plan"] = (d, (n, m, RL[k], a))
                    if d < (0.15 if MCU.contains(g) and MCU.contains(G[m][k][j][0]) else 0.2) - 2e-4: bad.append(("gap %.3f to planned %s" % (d, m), n, RL[k], a, c))
# vias: hole to hole, every other net's barrel. The plane web (antipad = land + 0.25 on the planes) is printed, not judged: DRC asks 0.2 mm of copper
# (the gap check above), and what a thin or missing web does to a plane is planes.py's to judge (the slot and leg gates; run s7z)
hh = web = (9, None); pv = [(x, y, n) for n, e in nets.items() for x, y in e["vias"]] + [(x, y, "GND") for x, y in plan.get("_gnd", {}).get("vias", [])]
for i, (x, y, n) in enumerate(pv):
    for X, Y, dr, d, on in bar + [(q[0], q[1], 0.3, 0.6, q[2]) for q in pv[i + 1:]]:
        if on == n: continue
        dist = math.hypot(X - x, Y - y)
        if dist > 3: continue
        h = dist - 0.15 - dr / 2
        if h < hh[0]: hh = (h, (n, on, x, y))
        if h < 0.25 - 1e-4: bad.append(("hole to hole %.3f to %s" % (h, on), n, (x, y)))
        if on != "GND" and n != "GND":
            w = dist - 0.55 - (max(d, dr) / 2 + 0.25)
            if w < web[0]: web = (w, (n, on, x, y))
# keep-outs
court = lambda r: poly(b.fp[r]["court"])
xv = unary_union([court(r).buffer(1.0) for r in ("Y2", "Y3")] + [court(r).buffer(0.8) for r in ("C89", "C90", "C91", "C92")])
x3 = unary_union([court(r) for r in ("Y2", "Y3", "C89", "C90", "C91", "C92")]); xf = x3.buffer(0.5)
rf = []
for nn in b.bynet:
    if sh(nn) in ("RF1_ANT", "RF2_ANT"):
        for t in b.bynet[nn]["tracks"]: rf.append(LineString([(t["x1"], t["y1"]), (t["x2"], t["y2"])]).buffer(1.3))
rf = unary_union(rf); u13 = court("U13")
slots = json.load(open(BASE + "/slots.json")); SL = {"L2_GND": (0, 1), "L4_GND": (1, 2), "L5_PWR": (2,)}
# a reserve the plan's own spec opened (f9joint.py "open"; vb.py writes open.json) is a lane kept for a net this plan lays: no breach (run s7x, FC_RESET's F.Cu way)
_of = os.path.join(os.path.dirname(os.path.abspath(sys.argv[1])), "open.json"); _open = json.load(open(_of)) if os.path.exists(_of) else []
reserve = [r for r in GRP[res]["reserve"] if not any(r[1][0] >= o[0] - 0.85 and r[1][1] >= o[1] - 0.85 and r[1][2] <= o[2] + 0.85 and r[1][3] <= o[3] + 0.85 for o in _open)]
ko = collections.Counter()
for n, e in nets.items():
    for x, y in e["vias"]:
        q = Point(x, y)
        if xv.contains(q): ko["via near crystal"] += 1; bad.append(("via near crystal", n, (x, y)))
        if rf.buffer(0.3).contains(q) or u13.contains(q): ko["via in RF / U13"] += 1; bad.append(("via in RF / U13", n, (x, y)))
        for k, (x0, y0, x1, y1), via in reserve:
            if via and x0 <= x <= x1 and y0 <= y <= y1: ko["via in a reserved place"] += 1; bad.append(("via in reserve", n, (x, y)))
    for k in range(3):
        for g, a, c in G[n][k]:
            if a == c: continue
            if k == 1 and g.intersects(x3): ko["L3 under crystal"] += 1; bad.append(("L3 under crystal", n, a))
            if k == 0 and g.intersects(xf): ko["F.Cu by crystal"] += 1; bad.append(("F.Cu within 0.5 of crystal", n, a))
            if g.intersects(rf): ko["RF corridor"] += 1; bad.append(("RF corridor", n, a))
            if k == 0 and g.intersects(u13): ko["U13 courtyard"] += 1; bad.append(("U13", n, a))
            for l, pts, sn in slots:
                if k in SL[l] and n not in sn and LineString([a, c]).intersects(Polygon(pts).buffer(-0.02)): ko["over a plane slot"] += 1; bad.append(("over slot of %s %s" % (l, sn), n, a))
            for kk, (x0, y0, x1, y1), via in reserve:
                if kk == k and LineString([a, c]).intersects(box(x0, y0, x1, y1)): ko["track in a reserved lane"] += 1; bad.append(("track in reserve", n, a))
print("segments %d, vias %d, nets %d" % (nseg, len(pv), len(nets)))
print("min gap to board copper (outside the MCU rule area) %.4f %s" % mn["board"])
print("min gap inside the MCU rule area (0.15 rule) %.4f %s" % mn["mcu"])
print("min gap between planned nets %.4f %s" % mn["plan"])
print("min hole to hole %.4f %s" % hh); print("min plane web %.4f %s" % web)
print("off H / V / 45 segments %d, joints sharper than a 45 degree turn %d" % (ang, joints)); print("keep-outs", dict(ko))
print("BREACHES %d" % len(bad))
for x in bad[:int(sys.argv[3]) if len(sys.argv) > 3 else 12]: print("  ", x)
