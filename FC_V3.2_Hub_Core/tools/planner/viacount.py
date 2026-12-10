"""viacount.py <vb dir>: on the virtual board, for every net the plan touches: the most vias on the copper path between pads of two parts (the reading of
bus_report.py path_vias: drawn and standing vias counted, the MCU's escape via too); for the chain ~{EFUSE_FLT} the worst link of the fewest-via tree over
its joined parts. Limits: buses.I2C_VIAS 6, SW_VIAS 6, SW_VIAS_MOST 8 with a named entry (buses.I2C_VIA_WAIVER, SW_VIA_WAIVER)."""
import sys, json, collections, itertools
from shapely.geometry import LineString, Point
from shapely.strtree import STRtree
from rv import poly
d = json.load(open(sys.argv[1] + "/vb.json")); plan = json.load(open(sys.argv[1] + "/plan.json")); sh = lambda n: n.split("/")[-1]; RL = ["F.Cu", "L3_SIG", "B.Cu"]
import os; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import buses      # noqa: E402
ENTRY = {n: w[0] for tab in (buses.I2C_VIA_WAIVER, buses.SW_VIA_WAIVER) for n, w in tab.items()}; bad = 0      # the named via entries, as the bus gate reads them
for n in sorted(plan):
    items = []      # (kind, layers, geometry, part)
    for t in d["tracks"]:
        if sh(t["net"]) == n and t["layer"] in RL: items.append(("t", {t["layer"]}, LineString([(t["x1"], t["y1"]), (t["x2"], t["y2"])]).buffer(t["w"] / 2 - 0.02), None))
    for v in d["vias"]:
        if sh(v["net"]) == n: items.append(("v", set(RL), Point(v["x"], v["y"]).buffer(0.05), None))
    for p in d["pads"]:
        if sh(p["net"]) == n:
            ls = set(RL) if p["pth"] else {l for l in p["layers"] if l in RL}
            k = next(iter(p["poly"])); items.append(("p", ls, poly(p["poly"][k]), p["ref"]))
    tree = STRtree([g for _, _, g, _ in items]); adj = collections.defaultdict(set)
    for i, (k, ls, g, _) in enumerate(items):
        for j in tree.query(g):
            if j > i and (ls & items[j][1]) and g.intersects(items[j][2]): adj[i].add(int(j)); adj[int(j)].add(i)
    pads = [i for i, it in enumerate(items) if it[0] == "p"]; dist = {}
    for s in pads:      # 0-1 search: stepping onto a via costs 1
        dd = {s: 0}; dq = collections.deque([s])
        while dq:
            a = dq.popleft()
            for c in adj[a]:
                w = dd[a] + (1 if items[c][0] == "v" else 0)
                if w < dd.get(c, 99): dd[c] = w; (dq.append if items[c][0] == "v" else dq.appendleft)(c)
        dist[s] = dd
    parts = sorted({items[i][3] for i in pads}); pd = {}
    for a, c in itertools.combinations(pads, 2):
        ra, rc = items[a][3], items[c][3]
        if ra == rc or c not in dist[a]: continue
        key = tuple(sorted((ra, rc))); pd[key] = min(pd.get(key, 99), dist[a][c])
    if not pd: continue
    if n == "~{EFUSE_FLT}":      # chain: the worst link of the fewest-via tree
        par = {p: p for p in parts}
        def root(x):
            while par[x] != x: x = par[x]
            return x
        worst = (0, None)
        for (a, c), w in sorted(pd.items(), key=lambda kv: kv[1]):
            if root(a) != root(c): par[root(a)] = root(c); worst = max(worst, (w, (a, c)))
        most, where, kind = worst[0], worst[1], "worst chain link"
    else:
        where = max(pd, key=pd.get); most, kind = pd[where], "between two parts"
    lim = ENTRY.get(n, 6); st = "ok" if most <= lim else ("NEEDS A NAMED ENTRY (%d, most 8)" % most if most <= 8 and not ("SCL" in n or "SDA" in n or "ILM" in n or "FIRE" in n) else "OVER")
    bad += st != "ok"
    print("%-20s %d vias %s (%s - %s), limit %d: %s" % (n, most, kind, where[0], where[1], lim, st))
print("via count: %d nets, %d over their limit or in need of an entry" % (len(plan), bad))
