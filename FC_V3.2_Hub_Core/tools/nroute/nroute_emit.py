"""nroute_emit.py <job folder> [recipe.py board.json]: result.txt of nroute_rs as plan.json (the shape check.py reads), report.json
(one row per leg: the decision table of the run) and, when a second argument is given, the recipe file that
route_recipes.py --sketch --sketch-recipe lays as locked copper (0.15 mm inside the MCU area, cut as emit_cut.py cuts)."""
import sys, os, json, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nroute_rules as R
job = os.path.abspath(sys.argv[1]); P, X0, Y0 = R.GRID["pitch"], R.GRID["x0"], R.GRID["y0"]
xy = lambda i, j: [round(X0 + int(i) * P, 4), round(Y0 + int(j) * P, 4)]
names = json.load(open(os.path.join(job, "names.json")))["names"]
plan = {n: dict(tracks=[], vias=[], open=[]) for n in names}; legs = []; settings = {}; log = []
for line in open(os.path.join(job, "result.txt")):
    t = line.split()
    if t[0] == "set": settings[t[1]] = t[2]
    elif t[0] == "log": log.append(line[4:].strip())
    elif t[0] == "trk":
        pts = [xy(a, c) for a, c in zip(t[5::2], t[6::2])]
        if len(pts) > 1: plan[t[3]]["tracks"].append([int(t[4]), pts])
    elif t[0] == "via": plan[t[3]]["vias"].append(xy(t[4], t[5]))
    elif t[0] == "leg":
        head, num, why = (line.rstrip("\n").split(" | ") + [""])[:3]
        h = head.split(); v = num.split(); pair = h[3] == "pair"
        nets = [h[4], h[7]] if pair else [h[4]]
        legs.append(dict(object=h[1], leg=int(h[2]), kind=h[3], nets=nets, pads=h[5:7] + (h[8:10] if pair else []), closed=v[0] == "1",
                         vias=[int(v[1]), int(v[2])][:len(nets)], length_mm=[float(v[3]), float(v[4])][:len(nets)],
                         side_by_side_mm=float(v[5]) if pair else None, alone_mm=[float(v[6]), float(v[7])] if pair else None,
                         decision="closed in the pre-approved class (one via more, Q9)" if v[8] == "1" else "closed" if v[0] == "1" else "OPEN: " + why.strip()))
links = sum(len(l["nets"]) for l in legs); closed = sum(len(l["nets"]) for l in legs if l["closed"])
rep = dict(links=links, closed=closed, open=links - closed, soft_moves=[], settings=settings, passes=log, legs=legs,
           vias_per_net={n: len(plan[n]["vias"]) for n in names}, length_mm={n: round(sum(math.dist(a, c) for _, pl in plan[n]["tracks"] for a, c in zip(pl, pl[1:])), 2) for n in names})
json.dump(plan, open(os.path.join(job, "plan.json"), "w")); json.dump(rep, open(os.path.join(job, "report.json"), "w"), indent=1)
print("%d of %d links closed, %d vias, %.0f mm; pairs side by side %.1f mm; class-5 legs %d" % (closed, links, sum(rep["vias_per_net"].values()), sum(rep["length_mm"].values()),
      sum(l["side_by_side_mm"] or 0 for l in legs if l["closed"]), sum(1 for l in legs if "pre-approved" in l["decision"])))
if len(sys.argv) > 2:
    # the recipe: drawn copper in the frame of U18, as scratch/s6n/emit.py wrote it (tracks cut at the 0.15 mm region)
    from rv import Board
    from emit_cut import cut, inside
    b = Board(os.path.abspath(sys.argv[3])); full = json.load(open(os.path.join(job, "names.json")))["full"]
    U = b.fp["U18"]; ox, oy = U["x"], U["y"]
    assert abs(U["rot"]) < 1e-6
    rel = lambda q: (round(q[0] - ox, 4), round(q[1] - oy, 4)); LN = ("F", "L3", "B"); items = []; parts = {"U18"}
    for n in names:
        e = plan[n]
        if not (e["tracks"] or e["vias"]): continue
        pads = sorted(b.bynet[full[n]]["pads"], key=lambda p: (p["ref"], p["pin"])); pad = "%s.%s@U18" % (pads[0]["ref"], pads[0]["pin"])
        parts |= {p["ref"] for p in pads}
        for k, pl in e["tracks"]:
            pieces = []
            for a, c in zip(pl, pl[1:]):
                ts = [0.0] + cut(a, c) + [1.0]
                for t0, t1 in zip(ts, ts[1:]):
                    p0 = (a[0] + t0 * (c[0] - a[0]), a[1] + t0 * (c[1] - a[1])); p1 = (a[0] + t1 * (c[0] - a[0]), a[1] + t1 * (c[1] - a[1]))
                    mid = ((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2)
                    w = 0.15 if inside(mid) and inside(p0) and inside(p1) else 0.2
                    if pieces and pieces[-1][0] == w and math.dist(pieces[-1][1][-1], p0) < 1e-9: pieces[-1][1].append(p1)
                    else: pieces.append((w, [p0, p1]))
            items += [("trk", pad, [rel(q) for q in pts], w, LN[k]) for w, pts in pieces]
        items += [("via", pad, rel(v)) for v in e["vias"]]
    placed = {r: (round(b.fp[r]["x"], 4), round(b.fp[r]["y"], 4), round(b.fp[r]["rot"] % 360, 1)) for r in sorted(parts)}
    with open(sys.argv[2], "w") as f:
        f.write('"""recipes_nroute.py: the copper nroute laid (nroute/nroute_emit.py from a result of nroute_rs), in the frame of U18.\n'
                'Generated: lay it again with the router, do not edit. route_recipes.py --sketch --sketch-recipe lays it locked."""\n')
        f.write("PLACED = {\n" + "".join("    %r: %r,\n" % (r, placed[r]) for r in sorted(placed)) + "}\nSKETCH = [\n" + "".join("    %r,\n" % (it,) for it in items) + "]\n")
    print("recipe: %d items, %d vias, %d parts" % (len(items), sum(1 for i in items if i[0] == "via"), len(placed)))
