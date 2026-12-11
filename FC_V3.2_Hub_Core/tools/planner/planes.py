"""planes.py <virtual board dir>: the build's plane gates on the planner's VIRTUAL board, each by the gate's own code or rule:
  L5 legs        tools/l5_leg_check.py judge(): the minimum cut of each L5 pour between its source and its loads (limit MIN_CUT)
  plane slots    tools/plane_slot_check.py judge() and report(): no track of another net over or under a slot of merged antipads, nor over
                 or under a cut of two or more vias that no hole holds (review Q, Q1)
                 and bounds(): no slot or row of merged via antipads over the size bounds of its table BOUND
  L5 pours whole tools/l5_whole.py count(), the count of layer_plan.py --check: one piece holds all of a net's vias and drilled pads
  MCU fan-out    the two plane rules of tools/fanout_report.py --check, in its words: no escape via of the MCU merges its antipad with a
                 barrel of another net (the gate's computed web), and no drawn escape of recipes.MCU_FAN stands in one hole of the L2, L4 or L5
                 fill with a barrel of another net (run s10b, review V, V6: plan a3 of run s10a passed every other check and failed this gate in
                 its preflight). The escapes are the gate's own table on the base board (base0/fan.log, written by mkbase.sh)
The gates read filled zones, and the virtual board has none. Its planes are the base board's own fill (dump.py "rings": the filled polygons of
L2, L4 and L5 with their holes, as the gates read them) less what KiCad's filler would take out for the plan: round every new via that is not
of the zone's net, a circle of the via's land radius + ANTIPAD (the plane zones' clearance; 0.55 mm for a 0.6 mm via, measured on the base's
own fill), drawn outside the true circle as KiCad does; then, within reach of those circles only, copper narrower than the zone's least width
(0.2 mm) goes, as the filler's own pruning takes it. The plan lays no line on a plane layer, so a line cuts nothing. A zone no new via touches
keeps the base's polygons to the last digit, so the base reads exactly what the gates read on the board. Where the plan takes a via off
(a reviewed net laid again), its antipad is filled back, less the antipads of the standing vias round it; where the base's void round such a
via holds anything else (a drilled pad, a pour's edge, another pour) the shape the filler would give is not known and the antipad stays open:
there the virtual plane holds less copper than the build's, never more. The first line printed counts them.
How near this comes (run s7v, plans pa and pb on Package 2, against KiCad's filler run on the same vias by kfill.py): the L5 leg lines and the
pours' counts are the build's to the letter; the slots are the same slots, each area within 0.01 mm2, but for a slot that holds an antipad left
open. Where two antipads merge through a web the filler prunes, the void's edge on the web stands within 0.011 mm of KiCad's; the slot gate
samples a line every 0.02 mm against a limit of 0.05 mm, so a line that runs along such a web can read 0.04 here and 0.06 there. kfill.py
settles such a case with the filler itself.
Prints the gates' own lines; exit 1 when one fails. vcheck.sh and the gates in the planner's loop (f9joint.py) run it.
"""
import sys, os, json, math, re
import shapely
from shapely.geometry import Polygon, Point
from shapely.ops import unary_union
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
import l5_leg_check as LEG, plane_slot_check as SLOT, l5_whole as WHOLE      # noqa: E402
from buses import FAN      # noqa: E402
ANTIPAD = 0.25      # clearance of the plane zones (layer_plan.py; maze_route.SLOT_CLR): antipad radius = land radius + this
MARGIN = 0.0005     # what the filler adds to a clearance
ARC = 24            # sides of an antipad circle
PRUNE = 0.001       # the filler prunes copper narrower than the zone's least width less twice this
PLANE = {"L2": "L2_GND", "L4": "L4_GND", "L5": "L5_PWR"}; SIG = {"F.Cu": "F.Cu", "L3": "L3_SIG", "B.Cu": "B.Cu"}
L5_NETS = ("+3V3", "RF_VCC", "VBUSP")      # layer_plan.L5_NETS
sh = lambda n: n.split("/")[-1]; r4 = lambda v: round(v, 4)
polys = lambda g: [q for q in getattr(g, "geoms", [g]) if q.geom_type == "Polygon" and not q.is_empty]
FAN_ROW = re.compile(r"^\| (\d+) \| (\S+) \| \w+ \| \(([0-9.]+), ([0-9.]+)\) \| ([0-9.]+) \|.*\| (drawn|stage 2) \|$")
FAN_NAME = {"L2_GND": "L2", "L4_GND": "L4", "L5_PWR": "L5"}      # fanout_report.py's names of the plane layers
FAN_NEAR = 4.0      # fanout_report.py: a barrel more than this from a drawn escape in x or y is not looked at for a shared hole
FAN_WEBNEAR = 2.0   # nor more than this for the web
FAN_BBOX = 0.05     # KiCad's BBox() of U18's courtyard stands this much outside the dumped outline on every side (153.475 against 153.525, measured)
FAN_IN, FAN_OUT = 0.15, 0.25      # fanout_report.antipad(): land + 0.15 mm inside the part's courtyard box, + 0.25 outside


def escapes(fan_log):
    """[(pin, net, x, y, via diameter, drawn)]: the escape vias of the MCU in fanout_report.py's table; drawn: one of recipes.MCU_FAN."""
    out = []
    for t in open(fan_log):
        m = FAN_ROW.match(t.strip())
        if m: out.append((int(m.group(1)), m.group(2), float(m.group(3)), float(m.group(4)), float(m.group(5)), m.group(6) == "drawn"))
    return out


def antipad(v):
    """The hole KiCad's filler leaves round a via in a plane of another net: 24 sides round a circle of the land radius + ANTIPAD + MARGIN,
    corners at 7.5 degrees and every 15 from there (read off the base's own fill: every lone antipad of a 0.6 mm via there has this shape)."""
    r = (v["d"] / 2 + ANTIPAD + MARGIN) / math.cos(math.pi / ARC)
    return Polygon([(v["x"] + r * math.cos((2 * i + 1) * math.pi / ARC), v["y"] + r * math.sin((2 * i + 1) * math.pi / ARC)) for i in range(ARC)])


class Planes:
    """The plane fills of a base board (dump.py JSON), and the three gates on a virtual board made from it."""

    def __init__(self, now, cuts=None, escs=None):
        d = json.load(open(now)) if isinstance(now, str) else now; self.cuts = cuts; self.legs = {}      # cuts: the L5 feeds (tiles.L5_FEED when None)
        if escs is None and isinstance(now, str):      # the drawn escapes beside the base dump; mkbase.sh writes them
            fan = os.path.join(os.path.dirname(now), "fan.log")
            assert os.path.exists(fan), "no %s (the fan-out gate's table of the base): run mkbase.sh again" % fan
            escs = escapes(fan)
        self.escs = escs or []      # escapes(); none on a made-up board that names none
        u = [f for f in d.get("fps", []) if f["ref"] == FAN]      # the courtyard's box, as fanout_report.py reads it (BBox of F.CrtYd)
        self.fan_area = None if not u else tuple(v + g for v, g in zip(unary_union([Polygon(r[0], r[1:]) for r in (json.loads(u[0]["court"]) if isinstance(u[0]["court"], str) else u[0]["court"])]).bounds, (-FAN_BBOX, -FAN_BBOX, FAN_BBOX, FAN_BBOX)))
        self.zones = sorted(((z["name"], sh(z["net"]), l, z["minw"], rs) for z in d["zones"] if not z["keepout"] for l, rs in z.get("rings", {}).items()), key=lambda z: z[0])
        assert self.zones, "no plane fills in the base dump: run mkbase.sh again (dump.py writes them as 'rings')"
        self.geom = {}      # (zone name, layer) -> the base fill as a shapely geometry, made when a new via first cuts it
        self.pads = d["pads"]; self.vias0 = d["vias"]; self.base_vias = {(sh(v["net"]), r4(v["x"]), r4(v["y"])) for v in d["vias"]}; self.memo = {}

    def fills(self, new, gone, stay):
        """[(zone name, net, layer, [polygon as [outline, hole, ...]])]: the base fills with the antipads of the vias taken off (gone)
        filled back where that is known, and the antipads of the new vias cut out. stay: the base vias that stand. Sets self.kept."""
        out = []; self.kept = 0
        for name, net, l, minw, rs in self.zones:
            cut = [antipad(v) for v in new if sh(v["net"]) != net]; back = [v for v in gone if sh(v["net"]) != net]
            if cut or back:
                k = (name, l)
                if k not in self.geom: self.geom[k] = unary_union([Polygon(r[0], r[1:]) for r in rs])
                g = self.geom[k]; cut = [a for a in cut if a.intersects(g)]; add = []
                for v in back:
                    D = antipad(v).buffer(0.01); near = D.buffer(0.3)
                    if near.disjoint(g): continue      # not in this pour
                    # copper comes back only where the base's void round the via is its own antipad and those of other standing vias: by a drilled
                    # pad, a pour's edge or another pour the shape the filler would give is not known, and the antipad stays open
                    others = [antipad(o) for o in stay if sh(o["net"]) != net and math.hypot(o["x"] - v["x"], o["y"] - v["y"]) < 3.0]
                    if near.difference(g).difference(unary_union([D] + [o.buffer(0.01) for o in others])).area > 1e-4: self.kept += 1; continue
                    add.append(D.difference(unary_union(others)) if others else D)
                if add: g = g.union(unary_union(add))
                if cut: g = g.difference(unary_union(cut))
            if (cut or back) and (cut or add):
                A = unary_union(cut + add); loc = g.intersection(A.buffer(6 * minw))
                thin = loc.difference(loc.buffer(-(minw / 2 - PRUNE)).buffer(minw / 2 - PRUNE)).intersection(A.buffer(3 * minw))      # the filler's least width, where the plan changed the plane
                if not thin.is_empty: g = g.difference(thin.buffer(1e-6))
                rs = [[list(q.exterior.coords)[:-1]] + [list(i.coords)[:-1] for i in q.interiors] for q in polys(g)]
            out.append((name, net, l, rs))
        return out

    @staticmethod
    def on_pad(p):
        """on_pad(x, y) of a through-hole pad for plane_slot_check.judge(): the point lies on the pad's copper (the dump's outline; a pad with none has no such point, and its land is the drill's radius as before)."""
        g = unary_union([Polygon(o, [h for h in hs if len(h) >= 3]).buffer(0) for o, hs in next(iter(p.get("poly", {}).values()), ()) if len(o) >= 3])
        return lambda x, y: bool(shapely.intersects_xy(g, x, y))

    def slots(self, fills, layer, barrels):
        """(slots, cuts) of one plane as plane_slot_check.slots() makes them on a board: the holes of the layer's copper of 200 mm2 or less that
        hold two or more barrels, and for the size bounds the cuts (plane_slot_check.cuts(): what the merged antipads of vias take out of the plane)."""
        fill = unary_union([Polygon(r[0], r[1:]) for name, net, l, rs in fills if l == layer for r in rs]); ps = polys(fill)
        tree = shapely.STRtree(ps); pts = shapely.STRtree([Point(q[0], q[1]) for q in barrels]); out = []; cuts = []
        for p in ps:
            for h in p.interiors:
                void = Polygon(h); isl = [ps[i] for i in tree.query(void) if ps[i] is not p]      # a pour that stands inside the hole is not void
                if isl: void = void.difference(unary_union(isl))
                if void.is_empty or void.area > SLOT.SLOT_MAX: continue
                inb = [barrels[i] for i in sorted(pts.query(void)) if shapely.intersects_xy(void, barrels[i][0], barrels[i][1])]
                if len(inb) >= 2:
                    shapely.prepare(void); out.append((lambda x, y, v=void: bool(shapely.intersects_xy(v, x, y)), void.bounds, void.area, inb))
        shapely.prepare(fill); vias = [q for q in barrels if q[3] == "via" and not shapely.intersects_xy(fill, q[0], q[1])]; vt = shapely.STRtree([Point(q[0], q[1]) for q in vias])
        merged = unary_union([Polygon(SLOT.cut_ring(q)) for q in vias]).buffer(SLOT.CLOSE, 8).buffer(-SLOT.CLOSE, 8)
        for c in polys(merged.difference(fill)):
            inb = [vias[i] for i in sorted(vt.query(c)) if shapely.intersects_xy(c, vias[i][0], vias[i][1])]
            if any(fill.distance(Point(q[0], q[1])) <= q[4] + SLOT.ANTIPAD + SLOT.GROW + SLOT.TOUCH for q in inb): cuts.append((list(c.exterior.coords)[:-1], inb))
        return sorted(out, key=lambda s: (s[1], s[2])), cuts

    def check(self, d, list_=False, say=print, only=None):
        """The plane gates on the virtual board d (its vias and tracks; pads and fills from the base). Returns {gate: [its FAIL lines]} and
        says every line the gates print. only: a subset of ("leg", "slots", "whole", "fanout")."""
        vk = lambda v: (sh(v["net"]), r4(v["x"]), r4(v["y"])); have = {vk(v) for v in d["vias"]}
        new = [v for v in d["vias"] if vk(v) not in self.base_vias]; gone = [v for v in self.vias0 if vk(v) not in have]; stay = [v for v in self.vias0 if vk(v) in have]
        key = (tuple(sorted(vk(v) + (v["d"],) for v in new)), tuple(sorted(vk(v) for v in gone)))
        if self.memo.get("key") != key: self.memo = dict(key=key, fills=self.fills(new, gone, stay), kept=self.kept)      # the planes and their barrels change only with the vias put on and taken off
        M = self.memo; fills = M["fills"]; res = {}; want = lambda g: only is None or g in only
        say("virtual planes: %d new vias cut their antipads (land radius + %.2f mm); %d vias taken off, the antipads of %d stay open in a pour" % (len(new), ANTIPAD, len(gone), M["kept"]))
        vias = [(v["x"], v["y"], sh(v["net"])) for v in d["vias"]]; drilled = [(p["x"], p["y"], sh(p["net"])) for p in self.pads if p["drill"] > 0]
        if want("leg"):
            if "leg" not in M:      # the cut follows from the copper of the fed pours alone: measured once for each state of them
                pour = lambda net: [r for name, n, l, rs in fills if l == PLANE["L5"] and n == net for poly in rs for r in poly]
                k = hash(tuple(tuple(map(tuple, r)) for net in (self.cuts or LEG.CUTS) for r in pour(net)))
                if k not in self.legs:
                    lines = []
                    LEG.judge(pour, lambda net, ref: [(p["x"], p["y"]) for p in self.pads if p["ref"] == ref and sh(p["net"]) == net],
                              lambda net: [(x, y) for x, y, n in vias + drilled if n == net], cuts=self.cuts, list_=True, say=lines.append)
                    self.legs[k] = lines
                M["leg"] = self.legs[k]
            for t in M["leg"]:
                if list_ or t.startswith("FAIL") or "(limit" in t or t.startswith("L5 leg check"): say(t)
            res["leg"] = [t for t in M["leg"] if t.startswith("FAIL")]
        if want("whole"):
            if "whole" not in M:
                ends = {}; lines = []
                for t in d["tracks"]:
                    for x, y in ((t["x1"], t["y1"]), (t["x2"], t["y2"])): ends.setdefault((t["net"], round(x, 2), round(y, 2)), set()).add(t["layer"])
                for net in L5_NETS:      # a net's ways into L5 as layer_plan.py lists them: its drilled pads, and its vias with tracks on fewer than two layers
                    pts = [(p["x"], p["y"]) for p in self.pads if sh(p["net"]) == net and p["drill"] > 0]
                    lone = {(p["x"], p["y"]) for p in self.pads if sh(p["net"]) == net and p["ref"].startswith(("TP", "R"))}
                    pts += [(v["x"], v["y"]) for v in d["vias"] if sh(v["net"]) == net and len(ends.get((v["net"], round(v["x"], 2), round(v["y"], 2)), ())) < 2]
                    u = polys(unary_union([Polygon(r[0], r[1:]) for name, n, l, rs in fills if l == PLANE["L5"] and n == net for r in rs]))
                    for q in u: shapely.prepare(q)
                    WHOLE.count(net, len(u), lambda i, x, y: bool(shapely.intersects_xy(u[i], x, y)), pts, lone, say=lines.append)
                M["whole"] = lines
            for t in M["whole"]: say(t)
            res["whole"] = [t for t in M["whole"] if t.startswith("FAIL")]
        if want("slots"):
            if "slots" not in M:
                barrels = [(v["x"], v["y"], v["net"], "via", v["d"] / 2) for v in d["vias"]] + [(p["x"], p["y"], p["net"], "pth", p["drill"] / 2, self.on_pad(p)) for p in self.pads if p["drill"] > 0]
                M["slots"] = {plane: self.slots(fills, PLANE[plane], barrels) for plane in SLOT.ADJ}
            tracks = {}
            for t in d["tracks"]:
                for k, l in SIG.items():
                    if t["layer"] == l: tracks.setdefault(k, []).append(((t["x1"], t["y1"]), (t["x2"], t["y2"]), t["w"], t["net"]))
            if "bounds" not in M: M["bounds"] = {plane: SLOT.bounds(plane, M["slots"][plane][1]) for plane in SLOT.ADJ}
            lines = []; SLOT.report({plane: dict(SLOT.judge(plane, M["slots"][plane][0], tracks, M["slots"][plane][1]), bounds=M["bounds"][plane]) for plane in SLOT.ADJ}, list_, say=lines.append)
            for t in lines: say(t)
            res["slots"] = [t for t in lines if t.startswith("FAIL") and "is not needed" not in t]      # an entry a plan makes needless is the emitter's to take out
        if want("fanout"):
            if "fanout" not in M: M["fanout"] = self.fanout(fills, [(v["x"], v["y"], v["d"] / 2, sh(v["net"])) for v in d["vias"]] + [(p["x"], p["y"], p.get("sx", p["drill"]) / 2, sh(p["net"])) for p in self.pads if p["drill"] > 0]) if self.escs else []
            for t in M["fanout"]: say(t)
            res["fanout"] = list(M["fanout"])
        return res

    def fanout(self, fills, barrels):
        """fanout_report.py's plane rules, a FAIL line each in the gate's own words. barrels: (x, y, radius, net), every via and drilled pad."""
        A = self.fan_area
        ap = lambda x, y, r: r + (FAN_IN if A and A[0] + r <= x <= A[2] - r and A[1] + r <= y <= A[3] - r else FAN_OUT)
        out = []
        for pin, net, x, y, vd, drawn in self.escs:
            w = sorted((math.hypot(bx - x, by - y) - ap(x, y, vd / 2) - ap(bx, by, br), bn, bx, by) for bx, by, br, bn in barrels
                       if bn != net and bn != "GND" and abs(bx - x) <= FAN_WEBNEAR and abs(by - y) <= FAN_WEBNEAR)
            if w and w[0][0] <= 0: out.append("FAIL pin %d %s: the via at (%.2f, %.2f) merges antipads with %s (%.2f, %.2f)" % ((pin, net, x, y) + w[0][1:]))
        drawn = [e for e in self.escs if e[5]]
        if not drawn: return out
        x0 = min(e[2] for e in drawn) - FAN_NEAR; x1 = max(e[2] for e in drawn) + FAN_NEAR; y0 = min(e[3] for e in drawn) - FAN_NEAR; y1 = max(e[3] for e in drawn) + FAN_NEAR
        holes = [(FAN_NAME[l], Polygon(h)) for name, zn, l, rs in fills if l in FAN_NAME for r in rs for h in r[1:] if any(x0 <= p[0] <= x1 and y0 <= p[1] <= y1 for p in h)]
        tree = shapely.STRtree([h for _, h in holes])
        for pin, net, x, y, vd, _ in drawn:
            near = [(bx, by, bn) for bx, by, br, bn in barrels if bn != net and abs(bx - x) < FAN_NEAR and abs(by - y) < FAN_NEAR]
            for i in sorted(tree.query(Point(x, y))):
                name, hole = holes[i]
                if shapely.intersects_xy(hole, x, y):
                    out += ["FAIL pin %d %s: the via at (%.2f, %.2f) stands in one hole of the %s fill with %s (%.2f, %.2f)" % (pin, net, x, y, name, bn, bx, by)
                            for bx, by, bn in near if shapely.intersects_xy(hole, bx, by)]
        return out

if __name__ == "__main__":
    # planes.py <dir with vb.json> [--list]: the base is $PLANNER_WORK/base0/now.json; or planes.py <base now.json> <board json> [--list]
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    base, board = (os.environ["PLANNER_WORK"] + "/base0/now.json", a[0] + "/vb.json") if len(a) == 1 else a[:2]
    res = Planes(base).check(json.load(open(board)), "--list" in sys.argv)
    n = {g: len(v) for g, v in res.items()}
    print("virtual planes: L5 leg %d FAIL, L5 pours whole %d FAIL, plane slots %d FAIL, MCU fan-out %d FAIL" % (n["leg"], n["whole"], n["slots"], n["fanout"]))
    sys.exit(1 if sum(n.values()) else 0)
