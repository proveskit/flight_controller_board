"""grid.py <board.json> <out.npz>: static planning maps for the I2C planner on a 0.05 mm grid over the board.
Per signal layer (F.Cu, L3, B.Cu): T = where the centre line of a 0.2 mm track of an I2C net may NOT lie (foreign copper
within CLR + 0.1, no-go areas, plane slots handled per net in plan), V = where a 0.6 / 0.3 via centre may not lie.
Copper of the I2C nets themselves is left out (the planner holds it per net)."""
import sys, json, math, numpy as np, shapely
from rv import *
import os as _os
VR = float(_os.environ.get("SWQ_VIAR", "0.3"))      # pin study: land radius of a NEW via (0.3 = the 0.6 / 0.3 via, 0.25 = the 0.5 / 0.2 via)
OWNPADS = set(x for x in _os.environ.get("SWQ_OWNPADS", "").split(",") if x)      # pin study: U18 pins left off the track maps (the plan bars the unused ones)
P = 0.05; X0, Y0, X1, Y1 = 99.0, 96.0, 195.0, 193.0
NX = int(round((X1 - X0) / P)) + 1; NY = int(round((Y1 - Y0) / P)) + 1
XS = X0 + np.arange(NX) * P; YS = Y0 + np.arange(NY) * P
RL = ["F.Cu", "L3_SIG", "B.Cu"]
CLR = 0.2030                     # clearance kept to pads and pours (rule 0.2); the self-check measures the real gap
CT, CVV = 0.2030, 0.2040          # to a track body (parallel lines sit at exactly 0.2), to a via land
RT = 0.1 + CLR                   # track centre line to foreign copper
RV = VR + CLR                   # via centre to foreign copper
RM = 0.075 + 0.1525              # 0.15 mm track centre line inside the mcu_escape area (0.15 mm clearance there)
WEB = VR + 2 * 0.25 + 0.1999      # a 0.6 via centre to another barrel's land edge (antipad land + 0.25 each, web 0.19)
QUIET = ("U7", "U15", "IC3", "U32", "U33", "U34", "U35", "TH1")
sh = lambda n: n.split("/")[-1]
import os
PLANNED = set(os.environ.get("SWQ_NETS", "").split(","))      # the nets planned in this run (short names); the name is_i2c is kept for planlib
is_i2c = lambda n: sh(n) in PLANNED
is_bus = lambda n: any(k in sh(n) for k in ("SCL", "SDA"))
SWITCHING = lambda n: any(k in sh(n) for k in ("FIRE", "ENABLE", "PWM", "VSOLAR", "SW1", "SW2", "3v3SW", "5vSW", "BURN", "Heater", "BST", "SDRV", "SPI0_SCK", "OSPI", "INH_EN")) or sh(n) in ("SW",)


def win(x0, y0, x1, y1):
    i0 = max(0, int(math.floor((x0 - X0) / P))); i1 = min(NX, int(math.ceil((x1 - X0) / P)) + 1)
    j0 = max(0, int(math.floor((y0 - Y0) / P))); j1 = min(NY, int(math.ceil((y1 - Y0) / P)) + 1)
    return i0, i1, j0, j1


def stamp_seg(M, a, e, r, val=True):
    """cells within r of segment a-e"""
    i0, i1, j0, j1 = win(min(a[0], e[0]) - r, min(a[1], e[1]) - r, max(a[0], e[0]) + r, max(a[1], e[1]) + r)
    if i0 >= i1 or j0 >= j1: return
    XX, YY = np.meshgrid(XS[i0:i1], YS[j0:j1])
    dx, dy = e[0] - a[0], e[1] - a[1]; L2 = dx * dx + dy * dy
    u = np.zeros_like(XX) if L2 == 0 else np.clip(((XX - a[0]) * dx + (YY - a[1]) * dy) / L2, 0, 1)
    m = np.hypot(XX - a[0] - u * dx, YY - a[1] - u * dy) < r
    if M.dtype == bool: M[j0:j1, i0:i1] |= m
    else: M[j0:j1, i0:i1][m] |= val


def stamp_poly(M, g, grow=0.0, val=True):
    if g is None or g.is_empty: return
    gg = g.buffer(grow) if grow else g
    for p in (gg.geoms if hasattr(gg, "geoms") else [gg]):
        if p.geom_type != "Polygon" or p.is_empty: continue
        i0, i1, j0, j1 = win(*p.bounds)
        if i0 >= i1 or j0 >= j1: continue
        XX, YY = np.meshgrid(XS[i0:i1], YS[j0:j1])
        m = shapely.contains_xy(p, XX, YY)
        if M.dtype == bool: M[j0:j1, i0:i1] |= m
        else: M[j0:j1, i0:i1][m] |= val


def court(b, r):
    return poly(b.fp[r]["court"])


def slots(b):
    """Merged-antipad voids of L2, L4 and the L5 pours: [(plane, polygon, nets with a barrel inside)]."""
    bar = [(Point(v["x"], v["y"]), sh(v["net"])) for v in b.vias] + [(Point(p["x"], p["y"]), sh(p["net"])) for p in b.pads if p["pth"] or p["npth"]]
    tree = shapely.STRtree([q for q, _ in bar]); out = []
    for z in b.zones:
        if z["keepout"]: continue
        for l in ("L2_GND", "L4_GND", "L5_PWR"):
            if l not in z["fill"]: continue
            for o, hs in z["fill"][l]:
                for h in hs:
                    if len(h) < 3: continue
                    hp = Polygon(h)
                    if not hp.is_valid: hp = hp.buffer(0)
                    if hp.area > 200.0: continue
                    ins = [bar[i][1] for i in tree.query(hp) if hp.contains(bar[i][0])]
                    if len(ins) >= 2: out.append((l, hp, sorted(set(ins))))
    return out


if __name__ == "__main__":
    b = Board(sys.argv[1]); d = {}
    T = [np.zeros((NY, NX), bool) for _ in RL]; TM = [np.zeros((NY, NX), bool) for _ in RL]; V = np.zeros((NY, NX), bool); SW = [np.zeros((NY, NX), bool) for _ in RL]; IC = [np.zeros((NY, NX), bool) for _ in RL]; SC = [np.zeros((NY, NX), bool) for _ in RL]; IL = [np.zeros((NY, NX), bool) for _ in RL]
    mcu0 = [poly(z["outline"]) for z in b.zones if z["keepout"] and z["name"] == "mcu_escape"][0]
    # the 0.15 mm clearance holds only between two items that both lie wholly inside the rule area (.kicad_dru):
    # copper that crosses its edge keeps 0.2 mm to a 0.15 mm line too
    RM2 = 0.075 + CLR
    for t in b.tracks:
        if is_i2c(t["net"]) or t["layer"] not in RL: continue
        k = RL.index(t["layer"]); a, e = (t["x1"], t["y1"]), (t["x2"], t["y2"])
        stamp_seg(T[k], a, e, t["w"] / 2 + 0.1 + CT); stamp_seg(V, a, e, t["w"] / 2 + VR + CT); stamp_seg(TM[k], a, e, t["w"] / 2 + (0.075 + 0.1530 if mcu0.contains(seg_geom(t)) else RM2))
        if SWITCHING(t["net"]): stamp_seg(SW[k], a, e, t["w"] / 2 + 0.1 + 0.33)
        if is_bus(t["net"]): stamp_seg(IC[k], a, e, t["w"] / 2 + 0.1 + 0.33)
        if "SCL" in sh(t["net"]): stamp_seg(SC[k], a, e, t["w"] / 2 + 0.1 + 0.33)
        if "ILM" in sh(t["net"]): stamp_seg(IL[k], a, e, t["w"] / 2 + 0.1 + 0.33)
    for v in b.vias:
        if is_i2c(v["net"]): continue
        c = (v["x"], v["y"])
        for k in range(3): stamp_seg(T[k], c, c, v["d"] / 2 + 0.1 + CVV); stamp_seg(TM[k], c, c, v["d"] / 2 + (0.075 + 0.1530 if mcu0.contains(Point(c).buffer(v["d"] / 2)) else RM2))
        stamp_seg(V, c, c, max(v["d"] / 2 + VR + CVV, v["d"] / 2 + WEB if sh(v["net"]) != "GND" else VR + 0.25 + v["drill"] / 2 + 0.05))
    print("tracks, vias done", flush=True)
    for p in b.pads:
        own = is_i2c(p["net"]) or (p["ref"] == "U18" and p["pin"] in OWNPADS) or (p["ref"] == "U50" and p["pin"] == "6")      # U50.6 (AIN7, spare): the plan bars it when unused
        hole = p["pth"] or p["npth"]
        for k, l in enumerate(RL):
            g = pad_geom(p, l) if l in p["layers"] else (Point(p["x"], p["y"]).buffer(max(p["drill"], p.get("drilly", 0)) / 2 + 0.05) if hole else None)
            if g is None: continue
            # a pad's outline is a polygon drawn inside its true shape (up to 0.005 mm short on a round pad): 0.006 more
            if not own: stamp_poly(T[k], g, RT + 0.006); stamp_poly(TM[k], g, (RM if mcu0.contains(g) else RM2) + 0.006)
            stamp_poly(V, g, RV if not hole else WEB)      # a via never stands in or against a pad, its own net's included
    print("pads done", flush=True)
    for z in b.zones:
        if z["keepout"]: continue
        for l, f in z["fill"].items():
            if l in RL and (z["name"].startswith("recipe") or sh(z["net"]) not in ("GND", "+3V3")):
                k = RL.index(l); g = poly(f)
                stamp_poly(T[k], g, RT); stamp_poly(V, g, RV); stamp_poly(TM[k], g, RM2)
                if SWITCHING(z["net"]): stamp_poly(SW[k], g, 0.1 + 0.31)
    print("zones done", flush=True)
    edge = poly(b.d["edge"])
    off = np.zeros((NY, NX), bool); stamp_poly(off, box(X0 - 1, Y0 - 1, X1 + 1, Y1 + 1).difference(edge.buffer(-0.62)))
    mcu = [poly(z["outline"]) for z in b.zones if z["keepout"] and z["name"] == "mcu_escape"][0]
    xt = unary_union([court(b, r).buffer(1.05) for r in ("Y2", "Y3")] + [court(b, r).buffer(0.85) for r in ("C89", "C90", "C91", "C92")])
    xtf = unary_union([court(b, r).buffer(0.62) for r in ("Y2", "Y3", "C89", "C90", "C91", "C92")])
    xt3 = unary_union([court(b, r).buffer(0.12) for r in ("Y2", "Y3", "C89", "C90", "C91", "C92")])
    rf = []
    for n in b.bynet:
        if sh(n) in ("RF1_ANT", "RF2_ANT"):
            for t in b.bynet[n]["tracks"]: rf.append(LineString([(t["x1"], t["y1"]), (t["x2"], t["y2"])]).buffer(1.0 + 0.3 + 0.1))
            for p in b.bynet[n]["pads"]: rf.append(Point(p["x"], p["y"]).buffer(1.5))
    rf = unary_union(rf)
    ng = [off.copy() for _ in RL]
    stamp_poly(ng[0], xtf); stamp_poly(ng[0], court(b, "U13"), 0.13); stamp_poly(ng[1], xt3)      # no track body inside U13's courtyard
    # through-hole ground pads: the pour's thermal spokes stay whole (gap 0.3 + neck 0.2 + clearance 0.2 + half a track; DRC starved_thermal)
    for p in b.pads:
        if p["pth"] and sh(p["net"]) == "GND" and p["ref"][:3] not in ("J40", "J41", "J42", "J43"):
            for k in (0, 2):
                x0, y0, x1, y1 = pad_geom(p, RL[k]).bounds; stamp_poly(ng[k], box(x0 - 0.85, y0 - 0.85, x1 + 0.85, y1 + 0.85))
    for k in range(3): stamp_poly(ng[k], rf)
    # watchdog: no L3 track of another net under its high-impedance nodes (tiles.py hiz l3, courtyards grown 0.5 mm:
    # tile_rule_check.py tests the centre line), and 0.3 mm from the tracks of those nets (track_keep)
    HIZ_L3 = ("U1", "R32", "R34", "R35", "R33", "D7", "R36", "R31", "C22", "C23")
    HIZ_NETS = ("WDT_DISABLE", "Net-(U1B-+)", "Net-(U1D--)", "Net-(U1C-+)", "Net-(U1D-+)", "Net-(C21-Pad2)", "Net-(C24-Pad2)")
    for r in HIZ_L3:      # a square box, as the gate tests it
        x0, y0, x1, y1 = court(b, r).bounds; stamp_poly(ng[1], box(x0 - 0.58, y0 - 0.58, x1 + 0.58, y1 + 0.58))
    for t in b.tracks:
        if sh(t["net"]) in HIZ_NETS and t["layer"] in RL: stamp_seg(ng[RL.index(t["layer"])], (t["x1"], t["y1"]), (t["x2"], t["y2"]), t["w"] / 2 + 0.1 + 0.31)
    # card-edge ground fingers: the thermal spoke at a finger's inboard end stays whole (a track across it starves the relief: DRC starved_thermal)
    for p in b.pads:
        if p["ref"] in ("J40", "J41", "J42", "J43") and sh(p["net"]) == "GND":
            for k, l in enumerate(RL):
                if l not in p["layers"] or l == "L3_SIG": continue
                x0, y0, x1, y1 = pad_geom(p, l).bounds; cx, cy = (x0 + x1) / 2, (y0 + y1) / 2; R_ = 1.3
                if x1 - x0 >= y1 - y0: q = box(x1, y0, x1 + R_, y1) if cx < 145.5 else box(x0 - R_, y0, x0, y1)
                else: q = box(x0, y1, x1, y1 + R_) if cy < 145.5 else box(x0, y0 - R_, x1, y0)
                stamp_poly(ng[k], q, 0.1)
    for k in range(3): T[k] |= ng[k]; TM[k] |= ng[k]
    stamp_poly(V, box(X0 - 1, Y0 - 1, X1 + 1, Y1 + 1).difference(edge.buffer(-(VR + 0.53))))      # a via land keeps 0.5 mm to the board edge (0.3 + 0.5 + margin)
    V |= off; stamp_poly(V, xt); stamp_poly(V, court(b, "U13"), VR + 0.03); stamp_poly(V, rf, VR)
    # the MCU's courtyard: only a 0.5 / 0.2 via may stand in it, wholly inside (s6q: kept as its own map, the plan decides)
    mv = np.zeros((NY, NX), bool); stamp_poly(mv, mcu, 0.05); mi = np.zeros((NY, NX), bool); stamp_poly(mi, mcu.buffer(-0.31)); d["mcuV"] = mv; d["mcuVin"] = mi
    # fuses: nothing between the pads
    for f in b.fps:
        if f["ref"].startswith("F") and f["ref"][1:].isdigit():
            k = 0 if f["side"] == "F.Cu" else 2
            stamp_poly(T[k], box(*f["bbox"]), 0.1); stamp_poly(V, box(*f["bbox"]), VR)
    for k in range(3): d["T%d" % k] = T[k]; d["TM%d" % k] = TM[k]; d["SW%d" % k] = SW[k]; d["IC%d" % k] = IC[k]; d["SC%d" % k] = SC[k]; d["IL%d" % k] = IL[k]
    d["V"] = V; d["mcu"] = np.zeros((NY, NX), bool); stamp_poly(d["mcu"], mcu)
    for r in QUIET:
        m = np.zeros((NY, NX), bool); stamp_poly(m, court(b, r), 1.0); d["q_" + r] = m; d["qk_" + r] = np.array(0 if b.fp[r]["side"] == "F.Cu" else 2)
    for z in b.zones:
        if not z["keepout"] and "L5_PWR" in z["fill"]:
            m = np.zeros((NY, NX), bool); stamp_poly(m, poly(z["fill"]["L5_PWR"]), 0.3); d["l5_" + sh(z["net"])] = m
    np.savez_compressed(sys.argv[2], **d)
