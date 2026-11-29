"""Tile the subsystem floor plans (tiles/<name>.json) onto the board. Called by place_cardedge.py once the fixed
items are down (edge connectors, notches, cradle slots, holes, module, feeds, through-hole strips).

For every tile, in tiles.py order, every pose (1 mm grid, four rotations, refined to 0.25 mm) inside the
tile's region is scored and the cheapest collision-free one is taken:
  cost = sum over the tile's exit nets of weight x distance from the tile's pads on that net to the nearest
         pad of the net already on the board (power-path nets weigh 3, so the high-current chain stays short)
       + a penalty when an inductor comes near an RF feed, a crystal or the magnetometer.
Rotating a tile turns its exit pins toward the neighbours they connect to. Parts of different tiles keep a
routing channel of CHANNEL mm. After the first pass every tile is lifted and re-placed against the full board
(PASSES times), which lets early tiles follow the ones placed after them.
Tiles with a fixed anchor (module, USB-C) are solved here, with the board around the anchor as context.
"""
import math
import os

import tiles as T
from gen_tiles import describe, solve_tile, write_tile
from tilelib import posed, rot, rot_box, short

X0, Y0, S = 100.0, 100.0, 91.0
CHANNEL = 0.25
PASSES = 2
CONTACT = 1.0     # cost credit per mm of tile side that sits against a neighbour
SLACK = 40.0      # how much net-pull cost a pose may give up for a better fit
CELL = 2.0
FEED_KEEP = 2.5   # parts keep 2.5 mm off the RF feeds: ground strip, via fence, and the 30 dBm 2.4 GHz line (Review 2 L9)
POWER = {"VBUSP", "VSOLAR", "VSOLAR_INH", "V_SOLAR_SENSE", "PACK_RAW", "PACK_LS", "PACK-", "B-", "BM", "C11P", "C12P",
         "C13P", "C14P", "Dir_Chrg_In", "VBATT_SENSE", "INHIB_MID", "INHIB_B", "INHIB_MID2", "RF_VCC",
         "High Power Interstage", "PAYLOAD_BATT", "Heater Output", "DEPLOY1", "DEPLOY2", "VBUS", "SOL_M1", "SOL_M2"}
W_POWER = 3.0
KEEP = {"feed": 10.0, "xtal": 10.0, "mag": 20.0}   # inductor centre to victim, mm
KEEP_I = 10.0     # high-current part (power switch, pass FET, fuse, shunt) to the magnetometer, mm
HIGH_I = ("U45", "U46", "U47", "U48", "U49", "U10", "U12", "U37", "Q1", "Q2", "Q3", "Q37", "Q38", "Q41", "Q4", "Q39", "Q40", "Q5", "Q6",
          "F1", "F2", "F3", "F4", "F5", "R108", "R109", "D15")   # D15: USB VBUS current, kept off the magnetometer
W_KEEP = 6.0
W_KEEP_T = 40.0  # a thermometer next to an e-fuse reads the wrong heat: worth a long trace
FULL = (X0 + 0.6, Y0 + 0.6, X0 + S - 0.6, Y0 + S - 0.6)


class Board:
    def __init__(self, G, NL):
        self.G, self.NL = G, NL
        self.hash = {}      # (i, j) -> [(box, owner)]
        self.pads = {}      # owner -> {net: [(x, y)]}
        self.emit = {}      # owner -> [(x, y)] inductor centres
        self.victim = {}    # owner -> [(kind, x, y)]

    def add_box(self, owner, box):
        for i in range(int(box[0] // CELL), int(box[2] // CELL) + 1):
            for j in range(int(box[1] // CELL), int(box[3] // CELL) + 1):
                self.hash.setdefault((i, j), []).append((box, owner))

    def remove(self, owner):
        for k in list(self.hash):
            self.hash[k] = [e for e in self.hash[k] if e[1] != owner]
        for d in (self.pads, self.emit, self.victim):
            d.pop(owner, None)

    def hits(self, box, margin):
        l, t, r, b = box[0] - margin, box[1] - margin, box[2] + margin, box[3] + margin
        for i in range(int(l // CELL), int(r // CELL) + 1):
            for j in range(int(t // CELL), int(b // CELL) + 1):
                for o, _ in self.hash.get((i, j), ()):
                    if r > o[0] and l < o[2] and b > o[1] and t < o[3]:
                        return True
        return False

    def targets(self, net, skip):
        return [p for o, nets in self.pads.items() if o != skip for p in nets.get(net, ())]


def grow(box, m):
    return (box[0] - m, box[1] - m, box[2] + m, box[3] + m)


def tile_views(rec):
    """Per rotation: part boxes, exit points, inductor centres, victim points, bounding box (tile frame)."""
    views = {}
    for deg in (0, 90, 180, 270):
        boxes = {r: rot_box(grow(p["box"], T.ACCESS.get(r, {}).get("ring", 0.0)), deg) for r, p in rec["parts"].items()}
        boxes.update({f"keep#{i}": rot_box(k, deg) for i, k in enumerate(rec.get("keep", []))})   # reference copper
        exits = [(e["net"], rot(e["at"][0], e["at"][1], deg)) for e in rec["exits"]]
        cen = {r: ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2) for r, b in boxes.items()}
        emit = [(cen[r][0], cen[r][1], "L") for r in boxes if r.startswith("L")] + [(cen[r][0], cen[r][1], "I") for r in boxes if r in HIGH_I] \
            + [(cen[r][0], cen[r][1], "H") for r in boxes if r in T.HOT]
        vict = [("xtal", *cen[r]) for r in boxes if r.startswith("Y")] + [("mag", *cen[r]) for r in boxes if r == "U15"] \
            + [("temp", *cen[r]) for r in boxes if r in T.TEMP]
        bb = (min(b[0] for b in boxes.values()), min(b[1] for b in boxes.values()),
              max(b[2] for b in boxes.values()), max(b[3] for b in boxes.values()))
        views[deg] = dict(boxes=boxes, exits=exits, emit=emit, victim=vict, bbox=bb)
    return views


def keep_mm(ek, kind):
    """Keep-away between an emitter (L inductor, I high-current part, H hot e-fuse) and a victim, mm."""
    if kind == "temp":       # an e-fuse, an inductor or a fuse beside a thermometer heats it (stage 4 review: TH1 at L4, U34 at F4)
        return T.KEEP_T if ek == "H" else 8.0 if ek == "L" else 6.0 if ek == "I" else 0.0
    return KEEP[kind] if ek == "L" else KEEP_I if kind == "mag" and ek == "I" else 0.0


def pose_cost(board, name, view, x, y, tg):
    c = 0.0
    for net, (ex, ey) in view["exits"]:
        pts = tg.get(net)
        if pts:
            px, py = x + ex, y + ey
            c += (W_POWER if short(net) in POWER else 1.0) * min(math.hypot(px - tx, py - ty) for tx, ty in pts)
    for ex, ey, ek in view["emit"]:
        for o, vs in board.victim.items():
            if o != name:
                for kind, vx, vy in vs:
                    keep = keep_mm(ek, kind)
                    d = math.hypot(x + ex - vx, y + ey - vy)
                    if d < keep:
                        c += (W_KEEP_T if kind == "temp" else W_KEEP) * (keep - d)
    for kind, vx, vy in view["victim"]:
        for o, es in board.emit.items():
            if o != name:
                for ex, ey, ek in es:
                    keep = keep_mm(ek, kind)
                    d = math.hypot(x + vx - ex, y + vy - ey)
                    if d < keep:
                        c += (W_KEEP_T if kind == "temp" else W_KEEP) * (keep - d)
    return c


def feasible(board, view, x, y, region):
    bb = view["bbox"]
    if x + bb[0] < region[0] or y + bb[1] < region[1] or x + bb[2] > region[2] or y + bb[3] > region[3]:
        return False
    return not any(board.hits((b[0] + x, b[1] + y, b[2] + x, b[3] + y), CHANNEL) for b in view["boxes"].values())


def contact(board, view, x, y):
    """Length of tile outline with an obstacle right beside it. Among the cheapest free poses the placer prefers
    the ones that sit against something (a neighbour tile, a connector, the module), CONTACT per mm, so tiles
    pack instead of fragmenting the free area."""
    bb = view["bbox"]
    l, t_, r, b_ = bb[0] + x, bb[1] + y, bb[2] + x, bb[3] + y
    d = CHANNEL + 0.9
    got = 0.0
    for strip, length in (((l - d, t_, l - CHANNEL - 0.05, b_), b_ - t_), ((r + CHANNEL + 0.05, t_, r + d, b_), b_ - t_),
                          ((l, t_ - d, r, t_ - CHANNEL - 0.05), r - l), ((l, b_ + CHANNEL + 0.05, r, b_ + d), r - l)):
        if board.hits(strip, 0.0) or strip[0] < FULL[0] or strip[1] < FULL[1] or strip[2] > FULL[2] or strip[3] > FULL[3]:
            got += length
    return got


def best_pose(board, name, rec, views, region, fixed_rot=None):
    tg = {net: board.targets(net, name) for net in {e["net"] for e in rec["exits"]}}
    cands = []
    if fixed_rot is None:
        fixed_rot = next((t["rot"] for t in T.TILES if t["name"] == name and "rot" in t), None)   # tiles.py rot=: the tile's only allowed rotation
    for deg, view in views.items():
        if fixed_rot is not None and deg != fixed_rot:
            continue
        bb = view["bbox"]
        # 1 mm steps; 0.25 mm along an axis on which the region is less than 1 mm larger than the tile (a drawn tile held
        # to its pocket: the 1 mm grid may hold no pose at all)
        sx = 1.0 if region[2] - region[0] - (bb[2] - bb[0]) >= 1.0 else 0.25
        sy = 1.0 if region[3] - region[1] - (bb[3] - bb[1]) >= 1.0 else 0.25
        x = math.ceil((region[0] - bb[0]) / sx) * sx
        while x + bb[2] <= region[2]:
            y = math.ceil((region[1] - bb[1]) / sy) * sy
            while y + bb[3] <= region[3]:
                cands.append((pose_cost(board, name, view, x, y, tg), deg, x, y))
                y += sy
            x += sx
    cands.sort()
    if not cands:
        return None, None
    ideal = cands[0]
    tops = []
    for c, deg, x, y in cands:
        if tops and c > tops[0][4] + SLACK:
            break
        if feasible(board, views[deg], x, y, region):
            tops.append((c - CONTACT * contact(board, views[deg], x, y), deg, x, y, c))
            if len(tops) == 80:
                break
    tops.sort()
    if not tops and os.environ.get("TILE_DEBUG"):
        print("DEBUG no pose", name, len(cands))
    best = None
    for _, deg, x, y, _ in tops[:3]:
        for i in range(-3, 4):
            for j in range(-3, 4):
                fx, fy = x + 0.25 * i, y + 0.25 * j
                if best is not None and (i, j) != (0, 0) and not feasible(board, views[deg], fx, fy, region):
                    continue
                fc = pose_cost(board, name, views[deg], fx, fy, tg) - CONTACT * contact(board, views[deg], fx, fy)
                if (best is None or fc < best[0]) and feasible(board, views[deg], fx, fy, region):
                    best = (fc, deg, fx, fy)
    return best, ideal


def local_context(board, ax, ay, adeg, own_box=None, reach=200.0):
    """Board obstacles within reach of (ax, ay), in the frame of an anchor at that pose, grown so that the
    tile solver's own gap adds up to the routing channel."""
    ctx, seen = [], set()
    m = CHANNEL - 0.05
    for cell in board.hash.values():
        for o, _ in cell:
            if o in seen or abs((o[0] + o[2]) / 2 - ax) > reach or abs((o[1] + o[3]) / 2 - ay) > reach:
                continue
            seen.add(o)
            if own_box and o[0] >= own_box[0] - 0.3 and o[1] >= own_box[1] - 0.3 and o[2] <= own_box[2] + 0.3 and o[3] <= own_box[3] + 0.3:
                continue      # the anchor's own keep-out
            ctx.append(rot_box((o[0] - m - ax, o[1] - m - ay, o[2] + m - ax, o[3] + m - ay), -adeg))
    return ctx




def solve_in_place(board, t, G, NL, ax, ay, adeg, own_box=None):
    """Run the tile's rule steps around an anchor at a board pose, with the board as context."""
    ctx = local_context(board, ax, ay, adeg, own_box)
    fx = rot_box((FULL[0] - ax, FULL[1] - ay, FULL[2] - ax, FULL[3] - ay), -adeg)
    return describe(t, solve_tile(t, G, NL, context=ctx, bounds=fx), G, NL)


def adapt(board, name, t, G, NL, ideal, region, room=1.0, plan=None):
    """A tile whose floor-planned shape finds no free pose keeps its rules but gives up its shape: the anchor
    takes the free spot nearest the tile's best pose, and the steps are solved again there against the board.
    Returns (record, x, y, deg) or None."""
    _, deg0, x0, y0 = ideal
    # start from the emptiest window near the ideal pose that could hold the tile's parts, not from the ideal
    # pose itself (which is taken, or the tile would have fitted)
    area = sum((p["box"][2] - p["box"][0]) * (p["box"][3] - p["box"][1]) for r in T.members(t) for p in [G[r]])
    side = math.sqrt(1.6 * area)
    win = None
    gx = region[0] + side / 2
    while gx <= region[2] - side / 2:
        gy = region[1] + side / 2
        while gy <= region[3] - side / 2:
            n = 6
            occ = sum(board.hits((gx - side / 2 + (i + 0.5) * side / n - 0.3, gy - side / 2 + (j + 0.5) * side / n - 0.3,
                                  gx - side / 2 + (i + 0.5) * side / n + 0.3, gy - side / 2 + (j + 0.5) * side / n + 0.3), 0.0)
                      for i in range(n) for j in range(n)) / (n * n)
            score = math.hypot(gx - x0, gy - y0) + 80.0 * max(0.0, occ - 0.25)
            if win is None or score < win[0]:
                win = (score, gx, gy)
            gy += 2.0
        gx += 2.0
    if win:
        x0, y0 = win[1], win[2]
    cands = []
    for deg in (deg0, (deg0 + 90) % 360, (deg0 + 180) % 360, (deg0 + 270) % 360):
        box0 = posed(G[t["anchor"]], 0.0, 0.0, deg)[0]
        h = t.get("halo", 0.0) + room + T.ACCESS.get(t["anchor"], {}).get("ring", 0.0)   # room for its first ring of parts
        st = 0.5 if room else 0.25
        for ring in range(0, int(100 / st)):
            r = ring * st
            pts = [(0.0, 0.0)] if ring == 0 else [(i * st, s_ * r) for i in range(-ring, ring + 1) for s_ in (-1, 1)] + \
                [(s_ * r, i * st) for i in range(-ring + 1, ring) for s_ in (-1, 1)]
            pts.sort(key=lambda q: q[0] * q[0] + q[1] * q[1])
            hit = None
            for dx, dy in pts:
                bx = (box0[0] + x0 + dx - h, box0[1] + y0 + dy - h, box0[2] + x0 + dx + h, box0[3] + y0 + dy + h)
                if bx[0] < region[0] or bx[1] < region[1] or bx[2] > region[2] or bx[3] > region[3]:
                    continue
                if not board.hits(bx, CHANNEL):
                    hit = (math.hypot(dx, dy), deg, x0 + dx, y0 + dy)
                    break
            if hit:
                # up to three free anchor spots per rotation, at least 3 mm apart, nearest first
                if all(math.hypot(hit[2] - c[2], hit[3] - c[3]) >= 3.0 for c in cands if c[1] == deg):
                    cands.append(hit)
                if sum(1 for c in cands if c[1] == deg) >= 3:
                    break
    if not cands:
        print(f"adapt {name}: no free spot for the anchor (room {room}, channel {CHANNEL})")
        return None
    # Every rotation's nearest free anchor spot is solved; the pose that keeps the tile's cited datasheet rules
    # closest to their floor-planned distances wins (Review 2 L1/L14: the nearest spot alone put the charger
    # inductor on the far side of U37).
    cited = {(s_[0], s_[1]) for s_ in t["steps"] if s_[2].get("rule")}
    best = None
    for dist, deg, x, y in sorted(cands)[:12]:
        try:
            rec = solve_in_place(board, t, G, NL, x, y, deg)
        except SystemExit:
            continue
        miss = 0.0
        for r in rec.get("rules", []):
            fp = (plan or {}).get((r["ref"], r["target"]))
            if fp is not None:
                miss += (3.0 if (r["ref"], r["target"]) in cited else 1.0) * max(0.0, r["mm"] - fp - 0.5)
        score = miss + 0.1 * dist
        if best is None or score < best[0]:
            best = (score, rec, x, y, deg)
    if best is None:
        print(f"adapt {name}: no solvable pose")
        return None
    return best[1], best[2], best[3], best[4]


def commit(board, name, rec, view, deg, x, y):
    for b in view["boxes"].values():
        board.add_box(name, (b[0] + x, b[1] + y, b[2] + x, b[3] + y))
    nets = {}
    for p in rec["parts"].values():
        for _, net, px, py, _, _ in p["pads"]:
            if net:
                rx, ry = rot(px, py, deg)
                nets.setdefault(net, []).append((x + rx, y + ry))
    board.pads[name] = nets
    board.emit[name] = [(x + ex, y + ey, ek) for ex, ey, ek in view["emit"]]
    board.victim[name] = [(k, x + vx, y + vy) for k, vx, vy in view["victim"]]


def run(fps, G, NL, obstacles, feed_paths, tiles_dir, apply):
    """fps: placed pcbnew footprints by ref; obstacles: boxes already taken (board mm); feed_paths: lists of
    (x, y); apply(ref, x, y, deg) moves a footprint origin. Returns ({tile: (x, y, deg)}, [unplaced refs])."""
    import json
    import pcbnew
    board = Board(G, NL)
    for i, o in enumerate(obstacles):
        board.add_box("fixed", tuple(o))
    fixed_pads = {}
    for ref in T.FIXED:
        f = fps.get(ref)
        if f is None:
            continue
        for p in f.Pads():
            name = NL.as_placed.get((ref, p.GetNumber()), p.GetNetname())
            if name:
                fixed_pads.setdefault(name, []).append((pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)))
    board.pads["fixed"] = fixed_pads
    feed_pts = []
    for path in feed_paths:
        for (xa, ya), (xb, yb) in zip(path, path[1:]):
            n = max(1, int(math.hypot(xb - xa, yb - ya)))
            feed_pts += [("feed", xa + (xb - xa) * k / n, ya + (yb - ya) * k / n) for k in range(n + 1)]
            for k in range(n):     # parts keep 1.2 mm off the feeds (room for the ground strip and its vias)
                x0, y0, x1, y1 = xa + (xb - xa) * k / n, ya + (yb - ya) * k / n, xa + (xb - xa) * (k + 1) / n, ya + (yb - ya) * (k + 1) / n
                board.add_box("fixed", (min(x0, x1) - FEED_KEEP, min(y0, y1) - FEED_KEEP, max(x0, x1) + FEED_KEEP, max(y0, y1) + FEED_KEEP))
    board.victim["fixed"] = feed_pts
    cell_x = {r: pcbnew.ToMM(fps[r].GetPosition().x) for r in ("BT11", "BT12", "BT13", "BT14") if r in fps}

    poses, recs, viewsof, regions, failed, ideals = {}, {}, {}, {}, [], {}
    full = FULL
    adapted = {}
    for t in T.TILES:
        name = t["name"]
        if t.get("fixed"):
            # solve around the fixed anchor: board obstacles within reach, in the anchor's frame
            a = fps[t["anchor"]]
            ax, ay, adeg = pcbnew.ToMM(a.GetPosition().x), pcbnew.ToMM(a.GetPosition().y), int(round(a.GetOrientationDegrees())) % 360
            abox = posed(G[t["anchor"]], ax, ay, adeg)[0]
            rec = solve_in_place(board, t, G, NL, ax, ay, adeg, abox)
            write_tile(tiles_dir, rec)
            view = tile_views(rec)[adeg]
            for ref, p in rec["parts"].items():
                if ref != t["anchor"]:
                    px, py = rot(p["x"], p["y"], adeg)
                    apply(ref, ax + px, ay + py, (p["rot"] + adeg) % 360)
            commit(board, name, rec, dict(view, boxes={r: b for r, b in view["boxes"].items() if r != t["anchor"]}), adeg, ax, ay)
            poses[name] = (ax, ay, adeg)
            continue
        rec = json.load(open(os.path.join(tiles_dir, name + ".json")))
        recs[name], viewsof[name] = rec, tile_views(rec)
        reg = full
        if t.get("region"):
            r = t["region"]
            reg = (X0 + r[0], Y0 + r[1], X0 + r[2], Y0 + r[3])
        if t.get("over"):
            cx = cell_x[t["over"]]
            reg = (cx - 4.0, Y0 + 14.0, cx + 4.0, Y0 + 77.0)
        regions[name] = reg
        got, ideals[name] = best_pose(board, name, rec, viewsof[name], reg)
        if got is None and t.get("copper") and reg != full:
            # a reference-layout tile keeps its shape: when its zone is full it takes the best pose on the whole board
            got, _ = best_pose(board, name, rec, viewsof[name], full)
            if got:
                regions[name] = full
                print(f"OUT OF ZONE tile {name}: its zone is full, placed by net pull on the whole board")
        if got is None:
            res = None
            if ideals[name]:
                plan = {(r_["ref"], r_["target"]): r_["mm"] for r_ in rec.get("rules", [])}
                res = adapt(board, name, t, G, NL, ideals[name], reg, plan=plan) or adapt(board, name, t, G, NL, ideals[name], reg, room=0.0, plan=plan)
                if res is None:      # last resort: give up the routing channel around this tile's parts
                    global CHANNEL
                    keep, CHANNEL = CHANNEL, 0.05
                    res = adapt(board, name, t, G, NL, ideals[name], reg, room=0.0, plan=plan)
                    CHANNEL = keep
                    if res:
                        print(f"TIGHT tile {name}: placed without the {keep} mm channel")
            if res is None:
                failed.append(name)
                print(f"NO ROOM for tile {name}")
                continue
            arec, x, y, deg = res
            commit(board, name, arec, tile_views(arec)[deg], deg, x, y)
            for ref, p in arec["parts"].items():
                px, py = rot(p["x"], p["y"], deg)
                apply(ref, x + px, y + py, (p["rot"] + deg) % 360)
            adapted[name] = dict(x=round(x - X0, 3), y=round(y - Y0, 3), rot=deg, size=arec["size"], rules=arec["rules"])
            del recs[name]
            print(f"ADAPTED tile {name}: shape re-solved on the board at ({x - X0:.1f}, {y - Y0:.1f}) rot {deg}, {arec['size'][0]} x {arec['size'][1]} mm")
            continue
        commit(board, name, rec, viewsof[name][got[1]], got[1], got[2], got[3])
        poses[name] = (got[2], got[3], got[1])
        print(f"tile {name:10s} at ({got[2] - X0:5.1f}, {got[3] - Y0:5.1f}) rot {got[1]:3d} cost {got[0]:7.1f}")
    for n in range(PASSES):
        moved = 0
        for name in sorted(recs, key=lambda k: -recs[k]["size"][0] * recs[k]["size"][1]):
            if name not in poses or name in failed:
                continue
            x, y, deg = poses[name]
            board.remove(name)
            tg = {net: board.targets(net, name) for net in {e["net"] for e in recs[name]["exits"]}}
            now = pose_cost(board, name, viewsof[name][deg], x, y, tg) - CONTACT * contact(board, viewsof[name][deg], x, y)
            got, _ = best_pose(board, name, recs[name], viewsof[name], regions[name])
            if got and got[0] < now - 0.5:
                x, y, deg = got[2], got[3], got[1]
                moved += 1
            commit(board, name, recs[name], viewsof[name][deg], deg, x, y)
            poses[name] = (x, y, deg)
        print(f"refine pass {n + 1}: {moved} tiles moved")
    for name, rec in recs.items():
        if name in poses:
            x, y, deg = poses[name]
            for ref, p in rec["parts"].items():
                px, py = rot(p["x"], p["y"], deg)
                apply(ref, x + px, y + py, (p["rot"] + deg) % 360)
    lost = [r for n in failed for r in recs[n]["parts"]]
    json.dump(dict(placed={n: dict(x=round(p[0] - X0, 3), y=round(p[1] - Y0, 3), rot=p[2]) for n, p in sorted(poses.items())},
                   adapted=adapted, unplaced=failed),
              open(os.path.join(tiles_dir, "floorplan.json"), "w"), indent=1, sort_keys=True)
    return poses, lost
