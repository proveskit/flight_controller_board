"""slots.py <board.json> <out.json>: merged-antipad voids (two or more barrels) of L2, L4 and the L5 pours."""
import sys, json, shapely
from rv import *
b = Board(sys.argv[1]); sh = lambda n: n.split("/")[-1]
bar = [(Point(v["x"], v["y"]), sh(v["net"])) for v in b.vias] + [(Point(p["x"], p["y"]), sh(p["net"])) for p in b.pads if p["pth"] or p["npth"]]
tree = shapely.STRtree([q for q, _ in bar]); out = []
edge = poly(b.d["edge"])
for l in ("L2_GND", "L4_GND", "L5_PWR"):
    fills = [poly(z["fill"][l]).buffer(0) for z in b.zones if not z["keepout"] and l in z["fill"]]
    for f in fills:
        hull = Polygon(f.exterior) if f.geom_type == "Polygon" else unary_union([Polygon(g.exterior) for g in f.geoms])
        void = hull.difference(f.buffer(0.002))
        for hp in (void.geoms if hasattr(void, "geoms") else [void]):
            if hp.is_empty or hp.area > 200.0 or hp.area < 1.0: continue
            ins = [bar[i][1] for i in tree.query(hp) if hp.contains(bar[i][0])]
            if len(ins) >= 2: out.append((l, list(hp.exterior.coords), sorted(set(ins))))
    print(l, sum(1 for o in out if o[0] == l))
json.dump(out, open(sys.argv[2], "w"))
