"""gndfinger.py <tag> <out tag>: one ground via for each card-edge ground finger that stands alone (a GND pad of buses.CARD_EDGE whose F.Cu copper
joins no other GND copper), and the F.Cu line from the finger to it. Reads runs/<tag>.rep.json and the virtual board vb/<tag>/vb.json (vcheck.sh
first), writes runs/<out tag>.rep.json: the plan of <tag> with the net GND added (the lines and vias) and "gndf" (per finger: pad, place, line, via;
or open, with the reason). vcheck.sh <out tag> then judges the whole. emit_recipes.py does not write the net GND: on the board of run s7z no
finger has a site (README, "Ground fingers"), so the writer waits for the first plan that holds one.
A via site is on the 0.05 mm grid and holds what gndv.py's sites hold, read for a ground via: the static via map of the base (basef/gate.npz) for the
reasons that hold for every net (board edge, crystal, radio module, RF corridor, through-hole pads, fuses, the MCU's area; the map's line, via, pad
and pour reasons count ground copper as another net's, so those are read off the board here); land 0.21 mm from every pad and from other nets' lines
and lands on the signal layers; centre 0.75 mm from another net's barrel (cal.py gndweb, the bar the map holds between a ground barrel and any new
via; a ground via is whole in the ground planes, and plane_slot_check.py judges its L5 antipad on the virtual board); 0.9 mm from a ground barrel;
land 0.5 mm from other nets' pours on the signal layers; centre 1.0 mm from the VBUSP and RF_VCC pours of L5 (so no leg box moves); outside
viabar.txt, the MCU's escape area and the contact area of every card-edge part; land buses.VIA_CLEAR from a finger of another net (via_keepout_check.py rule 3).
The line is 0.2 mm wide on F.Cu, from the finger's centre: H / V / 45 degree pieces, 45 degree turns only, 0.15 mm or more between two turns and
before the via; it leaves the finger inwards (no line in the contact area of a card-edge part: its fingers' box out to the tongue's tip and
sides, but on the finger it starts from); its copper keeps 0.2025 mm from other nets' copper and pours on F.Cu (true distance to a line, a land or a pad's outline) and cal.py's edge_trk from the board's edge. The nearest site by line length wins (ties: fewer
turns, then the lower node). A finger with no site within REACH of line stays open and is named. Running it twice gives the same file."""
import sys, os, json, math, heapq
from shapely.geometry import Point, LineString, box
from shapely.ops import unary_union
from shapely.strtree import STRtree

VR, GAP, TW, STEP, RUN = 0.3, 0.21, 0.2, 0.05, 3
REACH = float(os.environ.get("GNDF_REACH", 5.0))      # the longest line from a finger to its via, mm
TGAP = 0.2025      # line to other nets' copper: DRC's 0.2 mm and the sag of a line tested at its nodes past a round end (cal.sag: 2.1 um at most)
PADIN = 0.006      # a rounded pad's outline polygon lies up to this far inside its true shape (cal.py padx_round)
SIG = ("F.Cu", "L3_SIG", "B.Cu"); sh = lambda n: n.split("/")[-1]
ANYNET = sum(1 << b for b in (4, 5, 6, 7, 10, 11, 12))      # gridr.py VB: edge, xtal, u13, rf, pthweb, fuse, mcu
DIRS = ((1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1))


def off(g, other, least):
    """Is other least or more away from g? (Nothing is near an empty shape: shapely's distance to one is not a number.)"""
    return g.is_empty or g.distance(other) >= least


class World:
    """What a site and a line are judged against, from a board dump d (vb.json). shut(x, y): the static via map's reasons that hold for every
    net; gndweb: a ground via's land edge to another net's hole (cal.py)."""
    def __init__(self, d, shut, gndweb, bars=(), card_edge=(), via_clear=0.3, edge_trk=0.62):
        from rv import poly, pad_geom, seg_geom
        self.shut, self.gndweb, self.via_clear = shut, gndweb, via_clear
        foreign = []; fcu = []; fingers = []      # fcu: (shape, the copper's reach round it): a line's centre line, a via's centre, a pad's or pour's outline
        for t in d["tracks"]:
            if t["layer"] in SIG and sh(t["net"]) != "GND":
                foreign.append(seg_geom(t))
                if t["layer"] == "F.Cu": fcu.append((LineString([(t["x1"], t["y1"]), (t["x2"], t["y2"])]), t["w"] / 2))
        for p in d["pads"]:
            for l in SIG:
                g = pad_geom(p, l) if (l in p["layers"] or p["pth"] or p["npth"]) else None
                if g is None and (p["pth"] or p["npth"]): g = poly(next(iter(p["poly"].values())))
                if g is None or g.is_empty: continue
                foreign.append(g)
                if l == "F.Cu" and sh(p["net"]) != "GND": fcu.append((g, PADIN))
                if p["ref"] in card_edge and sh(p["net"]) != "GND": fingers.append(g)
        for v in d["vias"]:
            if sh(v["net"]) != "GND": foreign.append(Point(v["x"], v["y"]).buffer(v["d"] / 2)); fcu.append((Point(v["x"], v["y"]), v["d"] / 2))
        zs = [z for z in d["zones"] if not z["keepout"]]
        self.pours = unary_union([poly(z["outline"]) for z in zs if sh(z["net"]) != "GND" and set(z["layers"]) & set(SIG)])
        fp = unary_union([poly(z["outline"]) for z in zs if sh(z["net"]) != "GND" and "F.Cu" in z["layers"]])
        if not fp.is_empty: fcu.append((fp, 0.0))
        self.l5 = unary_union([poly(z["outline"]) for z in zs if sh(z["net"]) in ("VBUSP", "RF_VCC") and "L5_PWR" in z["layers"]])
        self.mcu = unary_union([poly(z["outline"]) for z in d["zones"] if z["keepout"] and z["name"] == "mcu_escape"])
        self.bars = unary_union([box(*q) for q in bars]); self.fing = unary_union(fingers)
        self.inside = poly(d["edge"]).buffer(-edge_trk)      # where a line's centre may run: the board less cal.py's edge_trk (slots and tongues too)
        mid = poly(d["edge"]).centroid; zone = []      # the contact area of each card-edge part: its fingers' box, out to the tongue's tip and sides
        for ref in card_edge:
            gs = [pad_geom(p, "F.Cu") for p in d["pads"] if p["ref"] == ref and "F.Cu" in p["layers"]]
            if not gs: continue
            x0, y0, x1, y1 = unary_union(gs).bounds; a, b_, c_, e_ = gs[0].bounds; far = 3.0
            if (c_ - a) > (e_ - b_): zone.append(box(x0 - far, y0 - far, x1, y1 + far) if mid.x > x1 else box(x0, y0 - far, x1 + far, y1 + far))      # fingers lie along x
            else: zone.append(box(x0 - far, y0 - far, x1 + far, y1) if mid.y > y1 else box(x0 - far, y0, x1 + far, y1 + far))
        self.contact = unary_union(zone)
        self.foreign, self.fcu = foreign, fcu; self.tree = STRtree(foreign) if foreign else None; self.ftree = STRtree([g for g, r in fcu]) if fcu else None
        self.barrels = [(v["x"], v["y"], v["drill"] / 2, sh(v["net"]) == "GND") for v in d["vias"]]

    def via_ok(self, x, y):
        if self.shut(x, y): return False
        c = Point(x, y); land = c.buffer(VR)
        if any(math.hypot(x - bx, y - by) < (0.9 if g else VR + self.gndweb + r) for bx, by, r, g in self.barrels): return False
        if self.tree is not None and any(self.foreign[q].distance(land) < GAP for q in self.tree.query(land.buffer(GAP))): return False
        if not off(self.fing, land, self.via_clear + 1e-3): return False
        return off(self.pours, land, 0.5) and off(self.l5, c, 1.0) and not self.bars.intersects(land) and not self.mcu.intersects(land) and not self.contact.intersects(land)

    def line_at(self, x, y, home=None):
        """May a line's centre stand at (x, y)? home: the finger the line starts from (the only place it may stand in a contact area)."""
        c = Point(x, y); r = TW / 2 + TGAP
        if self.contact.intersects(c) and not (home is not None and home.covers(c)): return False
        if self.ftree is not None and any(self.fcu[q][0].distance(c) - self.fcu[q][1] < r for q in self.ftree.query(c.buffer(r + 1.0))): return False
        return off(self.mcu, c, TW / 2) and self.inside.contains(c)


def pick(w, c, home=None):
    """The shortest F.Cu line from the finger's centre c (its pad: home) to a via site that holds in the world w, or None. A search over the 0.05 mm grid; a state
    is (node, heading, nodes run since the last turn, capped at RUN); a turn is 45 degrees and needs RUN nodes run, and so does the via."""
    xy = lambda i, j: (round(c[0] + i * STEP, 4), round(c[1] + j * STEP, 4)); n0 = int(round(REACH / STEP)); R2 = math.sqrt(2)
    best = {(0, 0, k, RUN): (0.0, 0) for k in range(8)}; prev = {}; line = {}; site = {}
    heap = [(0.0, 0, 0, 0, k, RUN) for k in range(8)]
    while heap:
        cost, turns, i, j, k, run = heapq.heappop(heap); st = (i, j, k, run)
        if best[st] != (cost, turns): continue
        if run >= RUN and (i or j):
            if (i, j) not in site: site[i, j] = w.via_ok(*xy(i, j))
            if site[i, j]:
                pts = [xy(i, j)]
                while st in prev:
                    p = prev[st]
                    if p[2] != st[2]: pts.append(xy(p[0], p[1]))
                    st = p
                if pts[-1] != xy(0, 0): pts.append(xy(0, 0))
                return dict(len=round(cost * STEP, 3), line=[list(q) for q in reversed(pts)], via=list(xy(i, j)))
        for dk in (0, -1, 1):
            if dk and run < RUN: continue
            k2 = (k + dk) % 8; i2, j2 = i + DIRS[k2][0], j + DIRS[k2][1]; c2 = round(cost + (R2 if k2 % 2 else 1.0), 9)
            if max(abs(i2), abs(j2)) > n0 or c2 * STEP > REACH: continue
            if (i2, j2) not in line: line[i2, j2] = w.line_at(*xy(i2, j2), home)
            if not line[i2, j2]: continue
            s2 = (i2, j2, k2, 1 if dk else min(run + 1, RUN)); key = (c2, turns + (1 if dk else 0))
            if best.get(s2, (9e9, 0)) <= key: continue
            best[s2] = key; prev[s2] = st; heapq.heappush(heap, key + s2)
    return None


def alone(d, card_edge):
    """The ground fingers that stand alone on d: F.Cu pads of card_edge parts on GND that touch no GND line, via or pour."""
    from rv import poly, pad_geom, seg_geom
    gnd = [seg_geom(t) for t in d["tracks"] if sh(t["net"]) == "GND" and t["layer"] == "F.Cu"] + [Point(v["x"], v["y"]).buffer(v["d"] / 2) for v in d["vias"] if sh(v["net"]) == "GND"]
    for z in d["zones"]:
        if not z["keepout"] and sh(z["net"]) == "GND" and "F.Cu" in (z.get("fill") or {}): gnd.append(poly(z["fill"]["F.Cu"]))
    g = unary_union(gnd); out = []
    for p in sorted(d["pads"], key=lambda p: (p["ref"], p["pin"], p["x"], p["y"])):
        if p["ref"] in card_edge and sh(p["net"]) == "GND" and "F.Cu" in p["layers"] and not pad_geom(p, "F.Cu").intersects(g):
            out.append(dict(pad="%s.%s" % (p["ref"], p["pin"]), at=[p["x"], p["y"]], home=pad_geom(p, "F.Cu")))
    return out


def main():
    import numpy as np
    from grid import P, X0, Y0, NX, NY
    import viabar, cal
    HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE)); import buses
    WORK = os.environ["PLANNER_WORK"]; tag, out = sys.argv[1], sys.argv[2]
    viabar.hold(WORK + "/base0")      # before anything is read: the sites keep out of leg boxes measured on this copper, or none is found
    rep = json.load(open("%s/runs/%s.rep.json" % (WORK, tag))); d = json.load(open("%s/vb/%s/vb.json" % (WORK, tag)))
    assert "GND" not in rep["plan"] or rep["plan"]["GND"]["blob"], "the plan %s holds ground copper already" % tag
    S = np.load(WORK + "/basef/gate.npz"); V = (S["RV"] & ANYNET) != 0; V |= S["mcuV"]

    def shut(x, y):
        j, i = int(round((y - Y0) / P)), int(round((x - X0) / P))
        return not (0 <= j < NY and 0 <= i < NX) or bool(V[j, i])
    w = World(d, shut, cal.C["gndweb"], viabar.boxes(), buses.CARD_EDGE, buses.VIA_CLEAR, cal.C["edge_trk"])
    fingers = alone(d, buses.CARD_EDGE); tracks = []; vias = []
    for f in fingers:
        got = pick(w, f["at"], f.pop("home"))
        if got is None: f["open"] = "no via site within %.1f mm of line from the finger" % REACH; print("OPEN %s (%.2f, %.2f): %s" % (f["pad"], f["at"][0], f["at"][1], f["open"])); continue
        f.update(got); tracks.append([0, got["line"]]); vias.append(got["via"])
        w.barrels.append((got["via"][0], got["via"][1], 0.15, True))
        print("%s (%.2f, %.2f): via (%.2f, %.2f), line %.2f mm, %d pieces" % (f["pad"], f["at"][0], f["at"][1], got["via"][0], got["via"][1], got["len"], len(got["line"]) - 1))
    rep["plan"]["GND"] = dict(tracks=tracks, vias=vias, blob=False); rep["gndf"] = fingers; rep["tag"] = out
    json.dump(rep, open("%s/runs/%s.rep.json" % (WORK, out), "w"))
    print("ground fingers: %d alone, %d given a via, %d open; runs/%s.rep.json" % (len(fingers), len(vias), len(fingers) - len(vias), out))


if __name__ == "__main__":
    main()
