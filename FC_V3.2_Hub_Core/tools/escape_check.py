"""Fail the build when copper walls in a pad that still has an open connection (the escape flood).

python with shapely: escape_check.py <board.json from escape_dump.py> [out.json]
The stage 5 review's escape2.py as a gate (route.sh runs it on the routed board). For every pad-bearing copper
cluster of a net that is not whole (GND left out): on F.Cu, L3 and B.Cu the centre line of a 0.2 mm track may lie
anywhere not within 0.3 mm (0.2 clearance + 0.1) of foreign copper (pads, tracks, vias, drawn pours; the plane pours
named plan:* refill, so they do not count) and 0.6 mm inside the edge. The cluster's own copper is always open. From
the cluster the open region is followed, through its own vias and through-hole pads to the other layers. A new 0.6 mm
via fits where it is 0.5 mm from foreign copper on all three layers and 0.8 mm inside the edge. Inside the mcu_escape
rule area the numbers are 0.15 mm track / 0.15 clearance / 0.5 mm via.
Walled in = no via spot in the reached region and the region does not get 4 mm from the cluster: the pad's open
connection can no longer be routed without moving copper. One FAIL line per walled cluster, exit 1.
Stage 6: the first I2C lay (732d126) walled in five pads of other nets and no gate saw it.
"""
import collections
import json
import sys

from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union
from shapely.strtree import STRtree

RL = ["F.Cu", "L3_SIG", "B.Cu"]
LAYERS = ["F.Cu", "L2_GND", "L3_SIG", "L4_GND", "L5_PWR", "B.Cu"]
WINDOW, FAR = 6.0, 4.0      # mm looked at round a cluster; reach that counts as a way out


def poly(ps):
    out = []
    for o, hs in ps:
        if len(o) >= 3:
            p = Polygon(o, [h for h in hs if len(h) >= 3])
            out.append(p if p.is_valid else p.buffer(0))
    return unary_union(out) if out else Polygon()


def seg_geom(t):
    return LineString([(t["x1"], t["y1"]), (t["x2"], t["y2"])]).buffer(t["w"] / 2, quad_segs=8)


def pad_geom(p, layer):
    return poly(p["poly"][layer if layer in p["poly"] else next(iter(p["poly"]))])


def parts(g):
    return list(g.geoms) if hasattr(g, "geoms") else [g]


def clusters(tracks, vias, pads, zones):
    """The copper of one net in connected pieces: [(kind, object, {layer: shape})] per piece. Its pours join what they touch."""
    items = [("t", t, {t["layer"]: seg_geom(t)}) for t in tracks]
    for v in vias:
        g = Point(v["x"], v["y"]).buffer(v["d"] / 2)
        items.append(("v", v, {l: g for l in LAYERS[LAYERS.index(v["top"]):LAYERS.index(v["bot"]) + 1]}))
    for p in pads:
        gs = {l: pad_geom(p, l) for l in p["layers"]}
        if p["pth"]:
            for l in LAYERS:
                gs.setdefault(l, Point(p["x"], p["y"]).buffer(max(p["drill"], 0.3) / 2 + 0.1))
        if gs:
            items.append(("p", p, gs))
    items += [("z", z, {l: poly([[o, hs]])}) for z in zones for l, f in z["fill"].items() for o, hs in f]
    par = list(range(len(items)))

    def find(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a
    for l in LAYERS:
        idx = [i for i, it in enumerate(items) if l in it[2]]
        gs = [items[i][2][l] for i in idx]
        tree = STRtree(gs) if len(gs) > 1 else None
        for a, g in enumerate(gs if tree else ()):
            for c in tree.query(g):
                if c > a and g.intersects(gs[c]):
                    par[find(idx[a])] = find(idx[c])
    comp = collections.defaultdict(list)
    for i, it in enumerate(items):
        comp[find(i)].append(it)
    return list(comp.values())


def main():
    d = json.load(open(sys.argv[1]))
    edge = poly(d["edge"])
    mcu = [poly(z["outline"]) for z in d["zones"] if z["keepout"] and z["name"] == "mcu_escape"]
    mcu = mcu[0] if mcu else Polygon()
    bynet = collections.defaultdict(lambda: dict(tracks=[], vias=[], pads=[], zones=[]))
    items = {l: [] for l in RL}      # every shape of copper on a signal layer, with its net
    for t in d["tracks"]:
        bynet[t["net"]]["tracks"].append(t)
        if t["layer"] in items:
            items[t["layer"]].append((seg_geom(t), t["net"]))
    for v in d["vias"]:
        bynet[v["net"]]["vias"].append(v)
        for l in RL:
            items[l].append((Point(v["x"], v["y"]).buffer(v["d"] / 2), v["net"]))
    for i, p in enumerate(d["pads"]):
        bynet[p["net"]]["pads"].append(p)
        net = p["net"] or "nc:%d" % i
        for l in RL:
            if l in p["layers"]:
                items[l].append((pad_geom(p, l), net))
            elif p["pth"] or p["npth"]:
                items[l].append((Point(p["x"], p["y"]).buffer(p["drill"] / 2 + (0.1 if p["pth"] else 0.0)), net))
    for z in d["zones"]:
        if z["keepout"]:
            continue
        bynet[z["net"]]["zones"].append(z)
        if z["name"].startswith("plan:"):
            continue
        for l, f in z["fill"].items():
            if l in items:
                items[l].append((poly(f), z["net"]))
    trees = {l: STRtree([g for g, _ in items[l]]) for l in RL}

    def foreign(l, net, win):
        gs = [items[l][i][0] for i in trees[l].query(win) if items[l][i][1] != net]
        return unary_union(gs) if gs else Polygon()

    res = []
    for net in sorted(bynet):
        if not net or net.split("/")[-1] == "GND":
            continue
        e = bynet[net]
        cs = clusters(e["tracks"], e["vias"], e["pads"], e["zones"])
        cs = [c for c in cs if any(k == "p" for k, _, _ in c)]
        if len(cs) < 2:
            continue
        for c in cs:
            own = {l: unary_union([g[l] for _, _, g in c if l in g] or [Polygon()]) for l in RL}
            allown = unary_union(list(own.values()))
            through = any(k == "v" or (k == "p" and o["pth"]) for k, o, _ in c)
            inm = (not mcu.is_empty) and mcu.contains(allown.centroid)
            infl, vr = (0.225, 0.40) if inm else (0.3, 0.5)
            win = box(*allown.bounds).buffer(WINDOW)
            fo = {l: foreign(l, net, win) for l in RL}
            free = {l: win.intersection(edge.buffer(-0.6)).difference(fo[l].buffer(infl)).union(own[l]) for l in RL}
            vsite = win.intersection(edge.buffer(-0.8))
            for l in RL:
                vsite = vsite.difference(fo[l].buffer(vr))
            got = {l: Polygon() for l in RL}
            seen = set()
            todo = [(l, own[l]) for l in RL if not own[l].is_empty]
            while todo:
                l, seed = todo.pop()
                reg = unary_union([g for g in parts(free[l]) if g.intersects(seed)] or [Polygon()])
                if reg.is_empty or reg.difference(got[l]).area < 1e-6:
                    continue
                got[l] = got[l].union(reg)
                if through:
                    for l2 in RL:
                        if l2 != l and l2 not in seen:
                            seen.add(l2)
                            todo.append((l2, own[l2] if not own[l2].is_empty else allown))
            tot = unary_union(list(got.values()))
            vs = tot.intersection(vsite)
            ext = 0.0 if tot.is_empty else max((allown.distance(Point(q)) for g in parts(tot) for q in g.exterior.coords[::3]), default=0.0)
            res.append(dict(net=net.split("/")[-1], pads=sorted(o["ref"] + "." + o["pin"] for k, o, _ in c if k == "p"),
                            x=round(allown.centroid.x, 2), y=round(allown.centroid.y, 2), reach=round(tot.area - allown.area, 2),
                            via=None if vs.is_empty else round(allown.distance(vs), 2), ext=round(ext, 2), mcu=inm))
    if len(sys.argv) > 2:
        json.dump(res, open(sys.argv[2], "w"), indent=0)
    bad = [r for r in res if r["via"] is None and r["ext"] < FAR]
    for r in bad:
        print("FAIL escape: %s [%s] at (%.2f, %.2f) is walled in: no via spot in reach, way out %.2f mm (under %.0f), reach %.2f mm2%s"
              % (", ".join(r["pads"][:4]), r["net"], r["x"], r["y"], r["ext"], FAR, r["reach"], " (mcu area)" if r["mcu"] else ""))
    print("escape check: %d pad clusters with an open connection (GND left out), %d walled in, %d failures" % (len(res), len(bad), len(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
