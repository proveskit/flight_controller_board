"""Fail the build when copper walls in a pad that still has an open connection (the escape flood).

python with shapely: escape_check.py <board.json from escape_dump.py> [out.json] [the stages the board holds, one argument]
The stage 5 review's escape2.py as a gate (route.sh runs it on the routed board). For every pad-bearing copper
cluster of a net that is not whole (GND left out): on F.Cu, L3 and B.Cu the centre line of a 0.2 mm track may lie
anywhere not within 0.3 mm (0.2 clearance + 0.1) of foreign copper (pads, tracks, vias, drawn pours; the plane pours
named plan:* refill, so they do not count) and 0.6 mm inside the edge. The cluster's own copper is always open. From
the cluster the open region is followed, through its own vias and through-hole pads to the other layers. A new 0.6 mm
via fits where it is 0.5 mm from foreign copper on all three layers and 0.8 mm inside the edge. Inside the mcu_escape
rule area the numbers are 0.15 mm track / 0.15 clearance / 0.5 mm via.
Walled in = the reached region holds no via spot of at least MIN_SPOT mm2 in one piece AND has no way out by another
island of the same net. Islands that reach each other without a via form a group; a group has a way out when one of
its islands holds a via spot, or when it is the whole net (every island joined on the reached copper layers). Pads that
reach only each other inside a closed pocket are walled in together (stage 6 review C2-2: Q41.4 and R136.1 of INH_EN3
shared a closed 7.4 mm2 pocket with a 0.027 mm2 via spot and passed, because each counted the other as its way out).
The pad's open connection can then no longer be routed without moving copper. A long open corridor with no via spot is walled in, however long: the window grows (6, 12, 24 mm) while the region runs out of it (stage 6 review B, F5: the old rule passed any cluster
whose region got 4 mm away, and counted a via spot of any size; ~{EFUSE_FLT} at U40.6 stood in a 12.8 mm2 corridor
with no via spot and passed). GND is checked too, for its islands that hold a pad and no pour (the open card-edge
ground fingers). A via spot also keeps buses.VIA_CLEAR (land to pad) from a card-edge finger of another net (F8).
buses.ESCAPE_NAMED names pads that stand under MIN_SPOT as named open items, each with the spot it may not fall
under and the reason. buses.WALLED_EARLIER lists the pads that earlier, reviewed copper has walled in: each is printed
as a WALLED-EARLIER line (not a pass, and not a failure of this build) and fails when its spot falls under its bound.
Each entry of both lists names the stage whose copper makes it needed: on a board that holds that stage (route.sh
passes the stages on record; a board whose stages are not known is held to every entry) an entry that is not needed
fails, so neither list goes stale. One FAIL line per walled cluster that no list covers, exit 1.
Stage 6: the first I2C lay (732d126) walled in five pads of other nets and no gate saw it.
A via spot counts only where the via's land is clear of every surface-mount pad of the net (no via in a pad: review
C2-1, a sliver on Q11's gate pad passed as a spot; coordinator ruling 2026-11-29 04:27Z, for every pad: R177.1 and
U49.4 passed by a spot on their own pad). A through-hole pad is a via already and takes nothing away.
A pad whose way out is named (maze_route.N_SPOT; read from the source, this python has no pcbnew) is held to that
spot: only the piece of the via region that holds the named centre counts.
Pads of different nets that share a pocket are tested together (stage 6 review I, F1; shared_pockets()): where the via spots of several
open nets lie nearer than a via's land and clearance (SITE_GAP), each net must get a site of its own at the same time, or the gate fails
with one "shared pocket" line that names the pads. Not modelled: the track room a via of one net takes from the others' way to their sites.
A pad in
maze_route.N_PAD_KEEP has no track or via of another net within its distance on its layers (C2-6): one FAIL line each.
"""
import ast
import collections
import json
import os
import sys

from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union
from shapely.strtree import STRtree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from buses import CARD_EDGE, ESCAPE_NAMED, VIA_CLEAR, WALLED_EARLIER  # noqa: E402

RL = ["F.Cu", "L3_SIG", "B.Cu"]
LAYERS = ["F.Cu", "L2_GND", "L3_SIG", "L4_GND", "L5_PWR", "B.Cu"]
WINDOWS = (6.0, 12.0, 24.0)      # mm looked at round a cluster: the next one when the region runs out of the window with no way out found
MIN_SPOT = 0.05   # mm2 a via spot must have in one piece (a 0.22 mm square of freedom for the via's centre)
SITE_GAP = (0.8, 0.65)      # mm between the centres of two vias of different nets: land + clearance (0.6 + 0.2; 0.5 + 0.15 inside the mcu_escape area)
SITE_STEP, SITE_POINTS, SITE_NODES = 0.025, 400, 200000      # the grid the sites are tried on (mm; coarser over SITE_POINTS points a region), the search's budget
REGIONS = None      # a dict here is filled by main() with every cluster's regions: (net, ci) -> dict(own, got, vs, mcu), as measured (planner/keepspots.py holds them)


def routing_tables(*names):
    """The named literal tables of maze_route.py, which only KiCad's python can import."""
    tree = ast.parse(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "maze_route.py")).read())
    found = {t.id: ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name) and t.id in names}
    return [found[n] for n in names]


N_SPOT, N_PAD_KEEP = routing_tables("N_SPOT", "N_PAD_KEEP")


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


def shared_pockets(res, spots):
    """[(the pads, the nets the search gave a via site at the same time)] for every set of open pads of different nets whose via spots cannot
    hold one site each (stage 6 review I, F1: INH_EN3's link left BIAS_BAT, BIAS_SOL and RBF_IN at D20 one 0.25 mm2 site between them, and
    each pad passed alone). A need is a group of islands that reach each other and are not the whole net: it wants one via, anywhere in the
    spots (pieces of MIN_SPOT or more) of its islands. Two needs of different nets compete when their spots lie nearer than SITE_GAP. A need
    whose spots are larger than the discs its competitors can shut (pi SITE_GAP^2 each) always finds a site and is set aside, again and again;
    what is left is searched: one grid point per need, every pair SITE_GAP apart. A search that runs out of budget counts as not shown."""
    need = {}
    for r in res:
        if r["spot"] >= MIN_SPOT and not r["whole"]:
            n = need.setdefault((r["net"], r["group"]), dict(net=r["net"], pads=[], geoms=[], mcu=False))
            n["pads"] += r["pads"]
            n["geoms"] += [g for g in parts(spots[r["net"], r["ci"]]) if g.area >= MIN_SPOT]
            n["mcu"] |= r["mcu"]
    need = [n for _, n in sorted(need.items())]
    for n in need:
        n["geom"] = unary_union(n["geoms"])
    gap = lambda a, b: SITE_GAP[1] if a["mcu"] and b["mcu"] else SITE_GAP[0]
    tree = STRtree([n["geom"] for n in need])
    adj = {i: {int(j) for j in tree.query(n["geom"].buffer(SITE_GAP[0])) if j != i and need[j]["net"] != n["net"] and n["geom"].distance(need[j]["geom"]) < gap(n, need[j])}
           for i, n in enumerate(need)}
    left = set(adj)
    while True:      # set aside every need no choice of its competitors can shut
        free = {i for i in left if need[i]["geom"].area > len(adj[i] & left) * 3.14159265 * SITE_GAP[0] ** 2}
        if not free:
            break
        left -= free
    out, seen = [], set()
    for i in sorted(left):
        if i in seen or not adj[i] & left:
            continue
        comp, todo = [], [i]
        while todo:
            a = todo.pop()
            if a not in seen:
                seen.add(a)
                comp.append(a)
                todo += sorted(adj[a] & left)
        pts = {}
        for a in comp:
            g = need[a]["geom"]
            step = max(SITE_STEP, (g.area / SITE_POINTS) ** 0.5)
            x0, y0, x1, y1 = g.bounds
            grid = [(round(x0 // step * step + ix * step, 4), round(y0 // step * step + iy * step, 4)) for ix in range(int((x1 - x0) / step) + 3) for iy in range(int((y1 - y0) / step) + 3)]
            pts[a] = [q for q in grid if g.covers(Point(q))] or [g.representative_point().coords[0]]
        order = sorted(comp, key=lambda a: (len(pts[a]), a))
        best, nodes = [0], [0]

        def fit(k, chosen):
            best[0] = max(best[0], k)
            if k == len(order):
                return True
            a = order[k]
            for q in pts[a]:
                nodes[0] += 1
                if nodes[0] > SITE_NODES:
                    return False
                if all(b not in adj[a] or (q[0] - c[0]) ** 2 + (q[1] - c[1]) ** 2 >= gap(need[a], need[b]) ** 2 for b, c in chosen) and fit(k + 1, chosen + [(a, q)]):
                    return True
            return False
        if not fit(0, []):
            out.append((["%s [%s]" % (", ".join(sorted(need[a]["pads"])[:4]), need[a]["net"]) for a in sorted(comp, key=lambda a: need[a]["pads"])], best[0]))
    return out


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
    fingers = [(pad_geom(p, l), p["net"]) for p in d["pads"] if p["ref"] in CARD_EDGE for l in p["poly"]]

    def foreign(l, net, win):
        gs = [items[l][i][0] for i in trees[l].query(win) if items[l][i][1] != net]
        return unary_union(gs) if gs else Polygon()

    res = []
    spots = {}      # (net, ci) -> the cluster's via region, for shared_pockets()
    for net in sorted(bynet):
        if not net:
            continue
        gnd = net.split("/")[-1] == "GND"
        e = bynet[net]
        cs = clusters(e["tracks"], e["vias"], e["pads"], e["zones"])
        cs = [c for c in cs if any(k == "p" for k, _, _ in c) or gnd]
        if len(cs) < 2:
            continue
        owns = [{l: unary_union([g[l] for _, _, g in c if l in g] or [Polygon()]) for l in RL} for c in cs]
        for ci, c in enumerate(cs):
            if gnd and (any(k == "z" for k, _, _ in c) or not any(k == "p" for k, _, _ in c)):
                continue      # of GND only the islands with a pad and no pour: the open ground fingers
            own = owns[ci]
            allown = unary_union(list(own.values()))
            through = any(k == "v" or (k == "p" and o["pth"]) for k, o, _ in c)
            inm = (not mcu.is_empty) and mcu.contains(allown.centroid)
            infl, vr = (0.225, 0.40) if inm else (0.3, 0.5)
            for window in WINDOWS:
                win = box(*allown.bounds).buffer(window, join_style=2)
                fo = {l: foreign(l, net, win) for l in RL}
                free = {l: win.intersection(edge.buffer(-0.6)).difference(fo[l].buffer(infl)).union(own[l]) for l in RL}
                vsite = win.intersection(edge.buffer(-0.8))
                for l in RL:
                    vsite = vsite.difference(fo[l].buffer(vr))
                fg = [g for g, n in fingers if n != net and g.intersects(win)]      # a via's land keeps VIA_CLEAR from a finger of another net
                if fg:
                    vsite = vsite.difference(unary_union(fg).buffer(VIA_CLEAR + vr - 0.2))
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
                smd = [g for g in (pad_geom(o, l) for o in e["pads"] if not o["pth"] for l in o["poly"]) if g.intersects(win)]
                if smd:      # no via in a pad: the land (vr less the clearance) off every surface-mount pad of the net
                    vs = vs.difference(unary_union(smd).buffer(vr - (0.15 if inm else 0.2)))
                named = [(o, N_SPOT[o["ref"] + "." + o["pin"]]) for k, o, _ in c if k == "p" and o["ref"] + "." + o["pin"] in N_SPOT]
                for o, (dx, dy, _) in named:      # the named spot: the piece round its centre
                    vs = unary_union([g for g in parts(vs) if g.covers(Point(o["x"] + dx, o["y"] + dy))] or [Polygon()])
                spot = max((g.area for g in parts(vs)), default=0.0)
                reach = {oi for oi, o in enumerate(owns) if oi != ci and any(not got[l].is_empty and not o[l].is_empty and got[l].intersects(o[l]) for l in RL)}
                if spot >= MIN_SPOT or tot.is_empty or tot.distance(win.exterior) > 1e-3:
                    break      # a via spot, or a region that ends inside the window (another island alone is no way out: the group decides below)
            ext = 0.0 if tot.is_empty else max((allown.distance(Point(q)) for g in parts(tot) for q in g.exterior.coords[::3]), default=0.0)
            spots[net.split("/")[-1], ci] = vs
            if REGIONS is not None:
                REGIONS[net.split("/")[-1], ci] = dict(own=own, got=got, vs=vs, mcu=inm)
            res.append(dict(net=net.split("/")[-1], pads=sorted(o["ref"] + "." + o["pin"] for k, o, _ in c if k == "p"),
                            x=round(allown.centroid.x, 2), y=round(allown.centroid.y, 2), reach=round(tot.area - allown.area, 2),
                            via=None if vs.is_empty else round(allown.distance(vs), 2), ext=round(ext, 2), mcu=inm, spot=round(spot, 4), ci=ci, joins=sorted(reach), named=bool(named)))
        # the groups of islands that reach each other: a way out for all when one holds a via spot (a GND island with a pour is one), or the group is the whole net
        mine = [r for r in res if r["net"] == net.split("/")[-1] and "island" not in r]
        par = list(range(len(cs)))

        def find(a):
            while par[a] != a:
                par[a] = par[par[a]]
                a = par[a]
            return a
        for r in mine:
            for oi in r["joins"]:
                par[find(r["ci"])] = find(oi)
        out = {r["ci"]: r["spot"] >= MIN_SPOT for r in mine}
        for r in mine:
            group = [i for i in range(len(cs)) if find(i) == find(r["ci"])]
            r["island"] = len(group) > 1 and (len(group) == len(cs) or any(out.get(i, True) for i in group if i != r["ci"]))
            r["group"], r["whole"] = find(r["ci"]), len(group) == len(cs)
            r["reach_pads"] = sorted(o["ref"] + "." + o["pin"] for i in group if i != r["ci"] for k, o, _ in cs[i] if k == "p")[:6]
    if len(sys.argv) > 2:
        json.dump(res, open(sys.argv[2], "w"), indent=0)
    held = sys.argv[3].split() if len(sys.argv) > 3 and "?" not in sys.argv[3] else None      # None: stages not known, every entry is expected
    lists = (("named", ESCAPE_NAMED), ("WALLED-EARLIER", WALLED_EARLIER))
    bad, used, earlier = [], set(), 0
    for r in res:
        if r["spot"] >= MIN_SPOT or r["island"]:
            continue
        tag, k, w = next(((tag, k, d[k]) for tag, d in lists for k in r["pads"] if k in d), (None, None, None))
        if w and w[0] == r["net"] and r["spot"] >= w[1] - 1e-4:
            used.add(k)
            earlier += tag == "WALLED-EARLIER"
            print("    %s: %s [%s] largest via spot %.4f mm2, under %g (bound %g): %s" % (tag, ", ".join(r["pads"][:4]), r["net"], r["spot"], MIN_SPOT, w[1], w[3]))
            continue
        r["bound"] = w[1] if w and w[0] == r["net"] else None
        bad.append(r)
    stale = sorted((k, name) for name, d in (("ESCAPE_NAMED", ESCAPE_NAMED), ("WALLED_EARLIER", WALLED_EARLIER)) for k in d
                   if k not in used and (held is None or d[k][2] in held) and not any(k in r["pads"] for r in bad))
    for k, name in stale:
        print("FAIL escape: the %s entry %s is not needed (its pad has a via spot of %g mm2 or a way to another island, or is whole)" % (name, k, MIN_SPOT))
    for r in bad:
        print("FAIL escape: %s [%s] at (%.2f, %.2f) is walled in: %s, %s, reach %.2f mm2 to %.2f mm away%s%s"
              % (", ".join(r["pads"][:4]), r["net"], r["x"], r["y"], ("the named via spot (maze_route.N_SPOT) is not free: " if r["named"] else "") + ("no via spot in reach" if r["spot"] == 0 else "largest via spot %.4f mm2 (under %g)" % (r["spot"], MIN_SPOT)),
                 "it reaches only %s, walled in with it" % ", ".join(r["reach_pads"]) if r["reach_pads"] else "no way to another island of the net", r["reach"], r["ext"], " (mcu area)" if r["mcu"] else "", "" if r["bound"] is None else ": worse than the bound %g of its entry" % r["bound"]))
    near = []
    for p in d["pads"]:
        keep = N_PAD_KEEP.get(p["ref"] + "." + p["pin"])
        for l in p["poly"] if keep else ():
            g = pad_geom(p, l)
            for kind, o, og in [("track", t, seg_geom(t)) for t in d["tracks"] if t["layer"] == l and t["net"] != p["net"]] + \
                               [("via", v, Point(v["x"], v["y"]).buffer(v["d"] / 2)) for v in d["vias"] if v["net"] != p["net"]]:
                if g.distance(og) < keep - 1e-4:
                    near.append("FAIL escape: %s.%s keeps %g mm from other nets' copper (maze_route.N_PAD_KEEP): a %s of %s on %s at (%.3f, %.3f) is %.3f mm from it"
                                % (p["ref"], p["pin"], keep, kind, o["net"].split("/")[-1], l, o.get("x1", o.get("x")), o.get("y1", o.get("y")), g.distance(og)))
    print("\n".join(near), end="\n" if near else "")
    shared = shared_pockets(res, spots)
    for pads, sites in shared:
        print("FAIL escape: shared pocket: %s reach via spots that hold no site for each of the %d nets at the same time: a via each, %g mm apart centre to centre (%g inside the mcu area), "
              "is found for %d of them (tried on a %g mm grid). Each passes alone; laid together they do not all close"
              % ("; ".join(pads), len(pads), SITE_GAP[0], SITE_GAP[1], sites, SITE_STEP))
    print("escape check: %d pad clusters with an open connection (%d of them open GND islands), %d walled in and not listed, %d walled in by earlier copper and listed (buses.WALLED_EARLIER), %d failures"
          % (len(res), sum(r["net"] == "GND" for r in res), len(bad), earlier, len(bad) + len(stale) + len(near) + len(shared)))
    return 1 if bad or stale or near or shared else 0


if __name__ == "__main__":
    sys.exit(main())
