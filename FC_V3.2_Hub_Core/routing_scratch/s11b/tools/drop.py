"""drop.py <planner work> <off.json>: a what-if base. The named tracks and vias of one net (off.json: net, tracks [layer, x1, y1, x2, y2], vias [x, y]; ends in either
order, matched to 0.002 mm) are taken off base0/now.json, base0/esc.json and basef/now.json; the dump as mkbase.sh left it is kept as base0/now_orig.json (kfill.py's
base). Every listed item must be on the board, once. Prints the links that join the net's pieces again (spanning tree, nearest pads first) and every other open
link of the board. The planner's python, TOOLS_PLANNER set; gridr.py and slots.py after it (base.sh)."""
import sys, os, json, math, itertools, shutil
W = sys.argv[1]; off = json.load(open(sys.argv[2])); net = off["net"]; sh = lambda n: n.split("/")[-1]; near = lambda a, b: abs(a - b) < 0.002
if not os.path.exists(W + "/base0/now_orig.json"): shutil.copy(W + "/base0/now.json", W + "/base0/now_orig.json")
def tmatch(t, o): return t["layer"] == o[0] and ((near(t["x1"], o[1]) and near(t["y1"], o[2]) and near(t["x2"], o[3]) and near(t["y2"], o[4])) or (near(t["x2"], o[1]) and near(t["y2"], o[2]) and near(t["x1"], o[3]) and near(t["y1"], o[4])))
for f in ("base0/now.json", "base0/esc.json", "basef/now.json"):
    d = json.load(open(W + "/" + f)); nt = nv = 0
    for o in off["tracks"]:
        hit = [t for t in d["tracks"] if sh(t["net"]) == net and tmatch(t, o)]; assert len(hit) == 1, (f, o, len(hit)); d["tracks"].remove(hit[0]); nt += 1
    for o in off["vias"]:
        hit = [v for v in d["vias"] if sh(v["net"]) == net and near(v["x"], o[0]) and near(v["y"], o[1])]; assert len(hit) == 1, (f, o, len(hit)); d["vias"].remove(hit[0]); nv += 1
    json.dump(d, open(W + "/" + f, "w")); print("%s: %d tracks, %d vias of %s off" % (f, nt, nv, net))
sys.path.insert(0, os.environ["TOOLS_PLANNER"]); os.environ.setdefault("SWQ_NETS", "x")
from rv import *
from conn import components
b = Board(W + "/base0/now.json"); legs = {}; tot = 0
for n in sorted(x for x in b.bynet if x):
    cs = [[o for k, o, _ in c if k == "p"] for c in components(b, n)]; cs = [c for c in cs if c]
    if len(cs) < 2: continue
    par = list(range(len(cs)))
    def find(a):
        while par[a] != a: a = par[a]
        return a
    cand = sorted((math.hypot(p["x"] - q["x"], p["y"] - q["y"]), "%s.%s" % (p["ref"], p["pin"]), "%s.%s" % (q["ref"], q["pin"]), i, j) for i, j in itertools.combinations(range(len(cs)), 2) for p in cs[i] for q in cs[j])
    legs[sh(n)] = []
    for dist, a, c, i, j in cand:
        if find(i) != find(j): par[find(i)] = find(j); legs[sh(n)].append([a, c, {}]); tot += 1
    print("%s: %d pieces: %s" % (sh(n), len(cs), "; ".join("%s-%s" % (l[0], l[1]) for l in legs[sh(n)])))
json.dump(legs, open(W + "/open_legs.json", "w")); print("open links %d in %d nets" % (tot, len(legs)))
