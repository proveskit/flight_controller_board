"""openlinks.py <now.json> <out.json>: every net with more than one piece; links by a spanning tree over the pieces (nearest pads first)."""
import sys, os, json, math, itertools
T = os.environ.get("TOOLS_PLANNER") or os.path.expanduser("~/hub-core-evidence/scratch/s11b/wt/FC_V3.2_Hub_Core/tools/planner"); sys.path.insert(0, T); os.environ.setdefault("SWQ_NETS", "x")
from rv import *
from conn import components
b = Board(sys.argv[1]); out = {}; sh = lambda n: n.split("/")[-1]; tot = 0
for net in sorted(n for n in b.bynet if n):
    cs = [[o for k, o, _ in c if k == "p"] for c in components(b, net)]; cs = [c for c in cs if c]
    if len(cs) < 2: continue
    par = list(range(len(cs)))
    def find(a):
        while par[a] != a: a = par[a]
        return a
    cand = sorted((math.hypot(p["x"] - q["x"], p["y"] - q["y"]), "%s.%s" % (p["ref"], p["pin"]), "%s.%s" % (q["ref"], q["pin"]), i, j, p["x"], p["y"], q["x"], q["y"])
                  for i, j in itertools.combinations(range(len(cs)), 2) for p in cs[i] for q in cs[j])
    legs = []
    for dist, a, c, i, j, x1, y1, x2, y2 in cand:
        if find(i) != find(j): par[find(i)] = find(j); legs.append(dict(a=a, b=c, mm=round(dist, 2), ax=x1, ay=y1, bx=x2, by=y2, na=len(cs[i]), nb=len(cs[j])))
    out[sh(net)] = legs; tot += len(legs)
    print(sh(net), len(cs), "pieces:", "; ".join("%s-%s %.1f" % (l["a"], l["b"], l["mm"]) for l in legs))
json.dump(out, open(sys.argv[2], "w"), indent=0); print("links", tot, "nets", len(out))
