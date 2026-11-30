"""Connectivity per net from geometry: components of (tracks, vias, pads, zone fills). conn.py [board.json]"""
import sys, pickle
from rv import *
from shapely.strtree import STRtree


def components(b, net):
    e = b.bynet[net]
    items = []      # (kind, obj, {layer: geom})
    for t in e["tracks"]:
        items.append(("t", t, {t["layer"]: seg_geom(t)}))
    for v in e["vias"]:
        g = Point(v["x"], v["y"]).buffer(v["d"] / 2)
        items.append(("v", v, {l: g for l in via_layers(v)}))
    for p in e["pads"]:
        gs = {}
        for l in p["layers"]:
            gs[l] = pad_geom(p, l)
        if p["pth"]:
            for l in LAYERS:
                gs.setdefault(l, Point(p["x"], p["y"]).buffer(max(p["drill"], 0.3) / 2 + 0.1))
        if gs:
            items.append(("p", p, gs))
    for z in e["zones"]:
        for l, f in z["fill"].items():
            for o, hs in f:
                g = poly([[o, hs]])
                items.append(("z", z, {l: g}))
    par = list(range(len(items)))

    def find(a):
        while par[a] != a:
            par[a] = par[par[a]]; a = par[a]
        return a
    for l in LAYERS:
        idx = [i for i, it in enumerate(items) if l in it[2]]
        if len(idx) < 2:
            continue
        gs = [items[i][2][l] for i in idx]
        tree = STRtree(gs)
        for a, g in enumerate(gs):
            for c in tree.query(g):
                if c > a and g.intersects(gs[c]):
                    ra, rc = find(idx[a]), find(idx[c])
                    if ra != rc:
                        par[ra] = rc
    comp = collections.defaultdict(list)
    for i, it in enumerate(items):
        comp[find(i)].append(it)
    return list(comp.values())


if __name__ == "__main__":
    b = Board(sys.argv[1] if len(sys.argv) > 1 else "now.json")
    tot = 0; res = {}
    for net in sorted(b.bynet):
        if not net:
            continue
        cs = components(b, net)
        cs = [c for c in cs if any(k == "p" for k, _, _ in c)] + [c for c in cs if not any(k == "p" for k, _, _ in c)]
        npad = sum(1 for c in cs if any(k == "p" for k, _, _ in c))
        res[net] = cs
        if len(cs) > 1:
            tot += len(cs) - 1
            if len(sys.argv) > 2:
                print("%-40s %d comps (%d with pads)" % (net.split("/")[-1], len(cs), npad), [sorted(set(o["ref"] + "." + o["pin"] for k, o, _ in c if k == "p"))[:6] for c in cs][:8])
    print("open links (components - 1 summed):", tot, " nets not whole:", sum(1 for c in res.values() if len(c) > 1))
