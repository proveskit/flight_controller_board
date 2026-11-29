"""Floor-plan every subsystem tile on its own, in local coordinates, from tiles.py and the netlist.

KiCad python: gen_tiles.py <board.kicad_pcb> <netlist.xml> <out_dir>
The board is only the source of footprint geometry (any placement state will do). Writes
<out_dir>/<tile>.json for every free tile and <out_dir>/geom.json (footprint geometry for the later stages).
Tiles whose anchor is fixed on the board (module, USB-C) are solved by tile_place.py with the board around
the anchor as context, using solve_tile() from here.

solve_tile places the anchor at the origin, then each step's part on the free spot that minimises
  sum over its pads of weight x distance to the pad it must reach
(the step's target pin, the ground-return pin, else the nearest pad of the same net already in the tile),
plus a penalty for standing closer than asked to a noisy net, plus a charge for growing the tile outline.
"""
import json
import math
import os
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
import tiles as T  # noqa: E402
from tilelib import Netlist, posed, rot, rot_box, short  # noqa: E402

GAP = 0.05      # courtyard-to-courtyard gap inside a tile (courtyards already carry 0.2 mm around the pads)
STEP = 0.25
W_LOCAL, W_RAIL, W_GND, W_3V3 = 1.0, 0.15, 0.3, 0.05
COMPACT = 0.6  # cost per mm a part grows the tile outline


def solve_tile(t, G, NL, context=(), bounds=None):
    """-> dict(parts={ref: [x, y, rot]}, log=[...]) in the anchor's frame. context: boxes (x0, y0, x1, y1)
    already taken around the anchor; bounds: box every part must stay inside."""
    placed, boxes, pads = {}, [], []   # boxes: (x0, y0, x1, y1); pads: (ref, num, net, x, y)
    boxes += [tuple(c) for c in context]
    netw = t.get("netw", {})
    log = []

    def weight(net):
        s = short(net)
        if s in netw:
            return netw[s]
        if s == "GND":
            return W_GND
        if s == "+3V3":
            return W_3V3
        return W_RAIL if NL.is_rail(net) else W_LOCAL

    keeps = []

    def commit(ref, x, y, deg, halo=0.0):
        halo = max(halo, T.ACCESS.get(ref, {}).get("ring", 0.0))   # hand-serviced parts keep their clear ring
        box, pp = posed(G[ref], x, y, deg)
        placed[ref] = [round(x, 3), round(y, 3), deg % 360]
        boxes.append((box[0] - halo, box[1] - halo, box[2] + halo, box[3] + halo))
        pads.extend((ref, n, net, px, py) for n, net, px, py, _, _ in pp)
        for kref, kb in t.get("keep", ()):      # room the reference copper around this part needs (recipes.py)
            if kref == ref:
                kb = rot_box(kb, deg)
                keeps.append(tuple(round(v, 3) for v in (kb[0] + x, kb[1] + y, kb[2] + x, kb[3] + y)))
                if not clear_of_board(keeps[-1]):
                    raise SystemExit(f"tile {t['name']}: no room for the reference copper around {ref}")
                boxes.append(keeps[-1])

    def clear_of_board(box):
        if bounds and (box[0] < bounds[0] or box[1] < bounds[1] or box[2] > bounds[2] or box[3] > bounds[3]):
            return False
        return not any(box[2] > o[0] and box[0] < o[2] and box[3] > o[1] and box[1] < o[3] for o in boxes[:len(context)])

    def fixed_pose(g, at, tnet):
        """Pose of a reference-layout part (recipes.py at=): given outright, or from where one pad must sit."""
        rx, ry, rdeg = placed[at["rel"]]
        if "pose" in at:
            x, y, deg = at["pose"]
        else:
            want = {"E": (1, 0), "W": (-1, 0), "S": (0, 1), "N": (0, -1)}[at["other"]]
            mine = next(p for p in g["pads"] if p["net"] == tnet)
            oth = next(p for p in g["pads"] if p["num"] != mine["num"])
            for deg in (0, 90, 180, 270):
                mx, my = rot(mine["x"], mine["y"], deg)
                ox, oy = rot(oth["x"], oth["y"], deg)
                if (ox - mx) * want[0] + (oy - my) * want[1] > 0.1:
                    break
            x, y = at["xy"][0] - mx, at["xy"][1] - my
        px, py = rot(x, y, rdeg)
        return rx + px, ry + py, (deg + rdeg) % 360

    def pad_xy(spec):
        ref, num = spec.split(".")
        return next((x, y) for r, n, _, x, y in pads if r == ref and n == num)

    maxsize = t.get("maxsize")

    def free(box):
        if bounds and (box[0] < bounds[0] or box[1] < bounds[1] or box[2] > bounds[2] or box[3] > bounds[3]):
            return False
        if maxsize:     # the tile outline may not outgrow the zone it is meant for
            own = boxes[len(context):]
            if max(box[2], max(o[2] for o in own)) - min(box[0], min(o[0] for o in own)) > maxsize[0] or \
                    max(box[3], max(o[3] for o in own)) - min(box[1], min(o[1] for o in own)) > maxsize[1]:
                return False
        for o in boxes:
            if box[2] + GAP > o[0] and box[0] - GAP < o[2] and box[3] + GAP > o[1] and box[1] - GAP < o[3]:
                return False
        return True

    commit(t["anchor"], 0.0, 0.0, 0, t.get("halo", 0.0))
    for ref, target, opt in [(s[0], s[1], s[2]) for s in t["steps"]] + [(r, None, {}) for r in t.get("rest", [])]:
        if ref not in G:
            raise SystemExit(f"tile {t['name']}: {ref} is not on the board")
        g = G[ref]
        w = opt.get("w", 3.0)
        tnet = NL.pinnet.get(tuple(target.split("."))) if target else None
        txy = pad_xy(target) if target else None
        if opt.get("at"):
            x, y, deg = fixed_pose(g, opt["at"], tnet)
            box = posed(g, x, y, deg)[0]
            if not clear_of_board(box):
                raise SystemExit(f"tile {t['name']}: no room for {ref} of the reference layout")
            commit(ref, x, y, deg)
            dist = min(math.hypot(px - txy[0], py - txy[1]) for r, n, net, px, py in pads if r == ref and (net == tnet or not tnet))
            log.append(dict(ref=ref, target=target, mm=round(dist, 2), rule=opt.get("rule", "")))
            continue
        gxy = pad_xy(opt["gnd"]) if opt.get("gnd") else None
        own = [p["num"] for p in g["pads"] if p["net"] == tnet] if tnet else []
        # fixed pulls: (pad number or None for the centre, x, y, weight); dynamic pulls: nets
        pulls = []
        if txy:
            pulls += [(n, txy[0], txy[1], w) for n in own] or [(None, txy[0], txy[1], w)]
        if gxy:
            pulls += [(p["num"], gxy[0], gxy[1], 0.5 * w) for p in g["pads"] if short(p["net"]) == "GND"]
        for also in opt.get("also", []):   # a second pin another pad must reach (an inductor across SW1 and SW2)
            anet, axy = NL.pinnet.get(tuple(also.split("."))), pad_xy(also)
            pulls += [(p["num"], axy[0], axy[1], w) for p in g["pads"] if p["net"] == anet]
        fixed_nums = {p[0] for p in pulls}
        by_net = {}
        for _, _, net, x, y in pads:
            by_net.setdefault(net, []).append((x, y))
        dyn = [(p["num"], by_net[p["net"]], weight(p["net"])) for p in g["pads"]
               if p["num"] not in fixed_nums and not NL.is_nc(p["net"]) and p["net"] in by_net]
        away = [([(x, y) for _, _, net, x, y in pads if short(net) == a], d) for a, d in opt.get("away", [])]
        seeds = [(x, y) for _, x, y, _ in pulls] or [q for _, pts, wt in dyn if wt >= W_LOCAL for q in pts] \
            or [q for _, pts, _ in dyn for q in pts][:8] or [(0.0, 0.0)]
        own_boxes = boxes[len(context):]
        cx0 = sum(b[0] + b[2] for b in own_boxes) / (2 * len(own_boxes))
        cy0 = sum(b[1] + b[3] for b in own_boxes) / (2 * len(own_boxes))
        tb = (min(b[0] for b in own_boxes), min(b[1] for b in own_boxes), max(b[2] for b in own_boxes), max(b[3] for b in own_boxes))
        best = None
        radius = 7.0
        while best is None and radius < 60:
            seen = set()
            for sx, sy in seeds:
                k = int(radius / STEP)
                for i in range(-k, k + 1):
                    for j in range(-k, k + 1):
                        seen.add((round((round(sx / STEP) + i) * STEP, 3), round((round(sy / STEP) + j) * STEP, 3)))
            for deg in (0, 90, 180, 270):
                box0, pp0 = posed(g, 0.0, 0.0, deg)
                # footprint origin such that the body centre lands on the grid point
                ox, oy = -(box0[0] + box0[2]) / 2, -(box0[1] + box0[3]) / 2
                padmap = {n: (px + ox, py + oy) for n, _, px, py, _, _ in pp0}
                ring = T.ACCESS.get(ref, {}).get("ring", 0.0)
                hw, hh = (box0[2] - box0[0]) / 2 + ring, (box0[3] - box0[1]) / 2 + ring
                lim = opt.get("max")
                own_xy = [padmap[n] for n, _, _, _ in pulls[:len(own) or 1] if n is not None] if lim and txy else []
                cand = seen
                if own_xy:     # a hard limit needs a finer grid than STEP near its pin
                    R_ = lim + max(hw, hh) + 0.5
                    k = int(R_ / 0.05)
                    cand = {(round(txy[0] + i * 0.05, 3), round(txy[1] + j * 0.05, 3)) for i in range(-k, k + 1) for j in range(-k, k + 1)}
                for cx, cy in cand:
                    # a datasheet limit (tiles.py max=) is a hard constraint: the pad on the target's net must land
                    # within max mm of the target pin
                    if own_xy and min(math.hypot(cx + px - txy[0], cy + py - txy[1]) for px, py in own_xy) > lim:
                        continue
                    # keep the tile compact: charge every mm the part pushes the tile outline outward
                    grow = max(0.0, tb[0] - (cx - hw)) + max(0.0, cx + hw - tb[2]) + max(0.0, tb[1] - (cy - hh)) + max(0.0, cy + hh - tb[3])
                    cost = 0.02 * math.hypot(cx - cx0, cy - cy0) + COMPACT * grow
                    for n, x, y, wt in pulls:
                        px, py = padmap[n] if n is not None else (0.0, 0.0)
                        cost += wt * math.hypot(cx + px - x, cy + py - y)
                    if best is not None and cost >= best[0]:
                        continue
                    for n, pts, wt in dyn:
                        px, py = cx + padmap[n][0], cy + padmap[n][1]
                        cost += wt * min(math.hypot(px - x, py - y) for x, y in pts)
                    for pts, d in away:
                        if pts:
                            near = min(math.hypot(cx - x, cy - y) for x, y in pts)
                            if near < d:
                                cost += 20.0 * (d - near)
                    if best is not None and cost >= best[0]:
                        continue
                    if free((cx - hw, cy - hh, cx + hw, cy + hh)) and all(
                            free((kb[0] + cx + ox, kb[1] + cy + oy, kb[2] + cx + ox, kb[3] + cy + oy))
                            for kb in (rot_box(k_, deg) for kr, k_ in t.get("keep", ()) if kr == ref)):
                        best = (cost, cx + ox, cy + oy, deg)   # room for the part and for the reference copper it carries

            radius *= 2
        if best is None:
            raise SystemExit(f"tile {t['name']}: no room for {ref}")
        commit(ref, best[1], best[2], best[3])
        if target:
            dist = min((math.hypot(x - txy[0], y - txy[1]) for r, n, net, x, y in pads if r == ref and (net == tnet or not own)),
                       default=None)
            log.append(dict(ref=ref, target=target, mm=round(dist, 2), rule=opt.get("rule", "")))
    return dict(parts=placed, log=log, keep=keeps)


def describe(t, sol, G, NL):
    """Tile record: parts with local boxes and pads, the bounding box, and the nets that leave the tile with
    the tile edge they leave on (the edge nearest the tile's pads on that net)."""
    parts, allpads = {}, []
    inside = set(sol["parts"])
    for ref, (x, y, deg) in sol["parts"].items():
        box, pp = posed(G[ref], x, y, deg)
        parts[ref] = dict(x=x, y=y, rot=deg, box=[round(v, 3) for v in box],
                          pads=[[n, net, round(px, 3), round(py, 3), hw, hh] for n, net, px, py, hw, hh in pp])
        allpads += [(net, px, py) for _, net, px, py, _, _ in pp]
    outer = [p["box"] for p in parts.values()] + list(sol.get("keep", []))
    x0, y0 = min(o[0] for o in outer), min(o[1] for o in outer)
    x1, y1 = max(o[2] for o in outer), max(o[3] for o in outer)
    exits = []
    for net in sorted({n for n, _, _ in allpads}):
        if NL.is_nc(net) or NL.is_plane(net):
            continue
        outside = sorted({r for r, _ in NL.members[net] if r not in inside})
        if not outside:
            continue
        pts = [(x, y) for n, x, y in allpads if n == net]
        cx, cy = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
        edge = min((("W", cx - x0), ("E", x1 - cx), ("N", cy - y0), ("S", y1 - cy)), key=lambda e: e[1])[0]
        exits.append(dict(net=net, edge=edge, at=[round(cx, 2), round(cy, 2)], to=outside,
                          pins=sorted(f"{r}.{p}" for r, p in NL.members[net] if r in inside)))
    return dict(name=t["name"], subsystem=t["subsystem"], anchor=t["anchor"], fixed=bool(t.get("fixed")),
                kind=t.get("kind"), source=t["source"], keep=[list(k) for k in sol.get("keep", [])], bbox=[round(v, 3) for v in (x0, y0, x1, y1)],
                size=[round(x1 - x0, 2), round(y1 - y0, 2)], parts=parts, exits=exits, rules=sol["log"])


def write_tile(out_dir, rec):
    json.dump(rec, open(os.path.join(out_dir, rec["name"] + ".json"), "w"), indent=1, sort_keys=True)


if __name__ == "__main__":
    import pcbnew
    from tilelib import footprint_geom
    board, netlist, out = sys.argv[1:4]
    os.makedirs(out, exist_ok=True)
    b = pcbnew.LoadBoard(board)
    NL = Netlist(netlist, T.PLACED_AS)
    G = {f.GetReference(): footprint_geom(f) for f in b.GetFootprints()}
    for ref, g in G.items():      # the pads of a net the placement record knew on other pins carry the net it knew (tiles.PLACED_AS)
        for p in g["pads"]:
            p["net"] = NL.as_placed.get((ref, p["num"]), p["net"])
    left = T.check(G)
    if left:
        raise SystemExit(f"parts in no tile: {' '.join(left)}")
    json.dump(G, open(os.path.join(out, "geom.json"), "w"), sort_keys=True)
    for t in T.TILES:
        if t.get("fixed"):
            continue
        rec = describe(t, solve_tile(t, G, NL), G, NL)
        write_tile(out, rec)
        print(f"tile {t['name']:10s} {len(rec['parts']):3d} parts  {rec['size'][0]:5.1f} x {rec['size'][1]:5.1f} mm  exits {len(rec['exits'])}")
