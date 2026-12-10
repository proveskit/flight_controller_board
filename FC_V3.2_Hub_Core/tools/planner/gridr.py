"""gridr.py <board.json> <out.npz>: grid.py's static maps with the REASON of every blocked cell kept (F9 replay): RT<k> / RTM<k> / RV are bit maps
(bits in TB / VB below); T<k>, TM<k>, V are the same booleans grid.py writes (checked equal with the stock margins). RTN<k> (run s10b): the maps of a
0.15 mm line of buses.NARROW_NETS: TM's inside the MCU's area, 0.15 mm to tracks, vias and pads outside it, a pour's 0.2 mm everywhere. Margins are read from cal.py
(F9_CAL=stock | gate)."""
import sys, json, math, numpy as np, shapely
from rv import *
from grid import *
from grid import VR, OWNPADS, P, X0, Y0, X1, Y1, NX, NY, RL, CLR, CT, CVV, RT, RV, RM, WEB, QUIET, sh, is_i2c, is_bus, SWITCHING, court
import cal
import os
HW = float(os.environ.get("F9_HALFW", "0.1")); HX = HW - 0.1 if HW != 0.1 else 0.0      # half the planned line's width: 0.1, or half of cal.WIDE's for the maps of a wider line (mkbase.sh, gate_w.npz)
TB = dict(trk=0, via=1, pad=2, zone=3, edge=4, xtal=5, u13=6, rf=7, gndth=8, hiz=9, finger=10, fuse=11)
VB = dict(trk=0, via=1, pad=2, zone=3, edge=4, xtal=5, u13=6, rf=7, web=8, gndweb=9, pthweb=10, fuse=11, mcu=12)
if __name__ == "__main__":
    C = cal.C; b = Board(sys.argv[1]); d = {}; tb = lambda n: np.uint16(1 << TB[n]); vb = lambda n: np.uint16(1 << VB[n])
    T = [np.zeros((NY, NX), np.uint16) for _ in RL]; TM = [np.zeros((NY, NX), np.uint16) for _ in RL]; TN = [np.zeros((NY, NX), np.uint16) for _ in RL]; V = np.zeros((NY, NX), np.uint16)
    SW = [np.zeros((NY, NX), bool) for _ in RL]; IC = [np.zeros((NY, NX), bool) for _ in RL]; SC = [np.zeros((NY, NX), bool) for _ in RL]; IL = [np.zeros((NY, NX), bool) for _ in RL]
    mcu0 = [poly(z["outline"]) for z in b.zones if z["keepout"] and z["name"] == "mcu_escape"][0]
    CT_, CVV_, CLR_ = C["ct"], C["cvv"], C["clr"]; RT_ = HW + CLR_; RV_ = VR + CLR_; RM_ = 0.075 + C["mcu_pad"]; RM2 = 0.075 + CLR_; RN = 0.075 + C["narrow"]; WEB_ = VR + C["web"]; PADX = C["padx"]
    for t in b.tracks:
        if is_i2c(t["net"]) or t["layer"] not in RL: continue
        k = RL.index(t["layer"]); a, e = (t["x1"], t["y1"]), (t["x2"], t["y2"])
        cal.stamp_seg_sag(T[k], a, e, t["w"] / 2 + HW + CT_, tb("trk")); stamp_seg(V, a, e, t["w"] / 2 + VR + CT_, vb("trk")); cal.stamp_seg_sag(TM[k], a, e, t["w"] / 2 + (0.075 + C["mcu_trk"] if mcu0.contains(seg_geom(t)) else RM2), tb("trk"))
        cal.stamp_seg_sag(TN[k], a, e, t["w"] / 2 + (0.075 + C["mcu_trk"] if mcu0.contains(seg_geom(t)) else RN), tb("trk"))
        if SWITCHING(t["net"]): stamp_seg(SW[k], a, e, t["w"] / 2 + 0.1 + 0.33)
        if is_bus(t["net"]): stamp_seg(IC[k], a, e, t["w"] / 2 + 0.1 + 0.33)
        if "SCL" in sh(t["net"]): stamp_seg(SC[k], a, e, t["w"] / 2 + 0.1 + 0.33)
        if "ILM" in sh(t["net"]): stamp_seg(IL[k], a, e, t["w"] / 2 + 0.1 + 0.33)
    for v in b.vias:
        if is_i2c(v["net"]): continue
        c = (v["x"], v["y"])
        for k in range(3):
            mi_ = mcu0.contains(Point(c).buffer(v["d"] / 2)); cal.stamp_seg_sag(T[k], c, c, v["d"] / 2 + HW + CVV_, tb("via"))
            cal.stamp_seg_sag(TM[k], c, c, v["d"] / 2 + (0.075 + C["mcu_trk"] if mi_ else RM2), tb("via")); cal.stamp_seg_sag(TN[k], c, c, v["d"] / 2 + (0.075 + C["mcu_trk"] if mi_ else RN), tb("via"))
        stamp_seg(V, c, c, v["d"] / 2 + VR + CVV_, vb("via"))
        if sh(v["net"]) != "GND": stamp_seg(V, c, c, v["d"] / 2 + WEB_, vb("web"))
        else: stamp_seg(V, c, c, VR + C["gndweb"] + v["drill"] / 2, vb("gndweb"))
    print("tracks, vias done", flush=True)
    for p in b.pads:
        own = is_i2c(p["net"]) or (p["ref"] == "U18" and p["pin"] in OWNPADS) or (p["ref"] == "U50" and p["pin"] == "6")
        hole = p["pth"] or p["npth"]
        for k, l in enumerate(RL):
            g = pad_geom(p, l) if l in p["layers"] else (Point(p["x"], p["y"]).buffer(max(p["drill"], p.get("drilly", 0)) / 2 + 0.05) if hole else None)
            if g is None: continue
            if not own:
                cal.stamp_exact(T[k], g, RT_ + PADX, tb("pad")); cal.stamp_exact(TM[k], g, (RM_ if mcu0.contains(g) else RM2) + PADX, tb("pad")); cal.stamp_exact(TN[k], g, (RM_ if mcu0.contains(g) else RN) + PADX, tb("pad"))
                if cal.MODE != "stock":      # the pad's corners are round obstacles: the sag margin there
                    from shapely.geometry import MultiPoint
                    vs_ = MultiPoint([q for gg_ in (g.geoms if hasattr(g, "geoms") else [g]) for q in gg_.exterior.coords])
                    stamp_poly(T[k], vs_.buffer(RT_ + PADX + cal.sag(RT_), quad_segs=32), 0.0, tb("pad")); r_ = (RM_ if mcu0.contains(g) else RM2) + PADX; stamp_poly(TM[k], vs_.buffer(r_ + cal.sag(r_), quad_segs=32), 0.0, tb("pad"))
                    r_ = (RM_ if mcu0.contains(g) else RN) + PADX; stamp_poly(TN[k], vs_.buffer(r_ + cal.sag(r_), quad_segs=32), 0.0, tb("pad"))
                ar = cal.arcs(p, l) if (l in p["layers"] and C["padx_round"] > PADX) else None
                if ar is not None: stamp_poly(T[k], ar.buffer(RT_ + C["padx_round"]), 0.0, tb("pad")); stamp_poly(TM[k], ar.buffer((RM_ if mcu0.contains(g) else RM2) + C["padx_round"]), 0.0, tb("pad")); stamp_poly(TN[k], ar.buffer((RM_ if mcu0.contains(g) else RN) + C["padx_round"]), 0.0, tb("pad"))
            if not hole: cal.stamp_exact(V, g, RV_, vb("pad"))
            else: stamp_poly(V, g, WEB_, vb("pthweb"))
    print("pads done", flush=True)
    for z in b.zones:
        if z["keepout"]: continue
        for l, f in z["fill"].items():
            if l in RL and (z["name"].startswith("recipe") or sh(z["net"]) not in ("GND", "+3V3")):
                k = RL.index(l); g = poly(f)
                cal.stamp_exact(T[k], g, RT_ + cal.sag(RT_), tb("zone")); cal.stamp_exact(V, g, RV_, vb("zone")); cal.stamp_exact(TM[k], g, RM2 + cal.sag(RM2), tb("zone")); cal.stamp_exact(TN[k], g, RM2 + cal.sag(RM2), tb("zone"))
                if SWITCHING(z["net"]): stamp_poly(SW[k], g, 0.1 + 0.31)
    print("zones done", flush=True)
    edge = poly(b.d["edge"])
    off = np.zeros((NY, NX), bool); stamp_poly(off, box(X0 - 1, Y0 - 1, X1 + 1, Y1 + 1).difference(edge.buffer(-(C["edge_trk"] + HX))))
    mcu = mcu0
    xt = unary_union([court(b, r).buffer(1.05) for r in ("Y2", "Y3")] + [court(b, r).buffer(0.85) for r in ("C89", "C90", "C91", "C92")])
    xtf = unary_union([court(b, r).buffer(0.62) for r in ("Y2", "Y3", "C89", "C90", "C91", "C92")])
    xt3 = unary_union([court(b, r).buffer(C["xtal_l3"]) for r in ("Y2", "Y3", "C89", "C90", "C91", "C92")])
    rf = []
    for n in b.bynet:
        if sh(n) in ("RF1_ANT", "RF2_ANT"):
            for t in b.bynet[n]["tracks"]: rf.append(LineString([(t["x1"], t["y1"]), (t["x2"], t["y2"])]).buffer(1.0 + 0.3 + 0.1 + HX))
            for p in b.bynet[n]["pads"]: rf.append(Point(p["x"], p["y"]).buffer(1.5))
    rf = unary_union(rf)
    for k in range(3): T[k][off] |= tb("edge"); TM[k][off] |= tb("edge"); TN[k][off] |= tb("edge")
    def both(k, g, grow, name):
        stamp_poly(T[k], g, grow, tb(name)); stamp_poly(TM[k], g, grow, tb(name)); stamp_poly(TN[k], g, grow, tb(name))
    both(0, xtf, 0.0, "xtal"); both(0, court(b, "U13"), 0.13, "u13"); both(1, xt3, 0.0, "xtal")
    for p in b.pads:
        if p["pth"] and sh(p["net"]) == "GND" and p["ref"][:3] not in ("J40", "J41", "J42", "J43"):
            for k in (0, 2):
                x0, y0, x1, y1 = pad_geom(p, RL[k]).bounds; both(k, box(x0 - 0.85, y0 - 0.85, x1 + 0.85, y1 + 0.85), 0.0, "gndth")
    for k in range(3): both(k, rf, 0.0, "rf")
    HIZ_L3 = ("U1", "R32", "R34", "R35", "R33", "D7", "R36", "R31", "C22", "C23")
    HIZ_NETS = ("WDT_DISABLE", "Net-(U1B-+)", "Net-(U1D--)", "Net-(U1C-+)", "Net-(U1D-+)", "Net-(C21-Pad2)", "Net-(C24-Pad2)")
    for r in HIZ_L3:
        x0, y0, x1, y1 = court(b, r).bounds; both(1, box(x0 - C["hiz_box"], y0 - C["hiz_box"], x1 + C["hiz_box"], y1 + C["hiz_box"]), 0.0, "hiz")
    for t in b.tracks:
        if sh(t["net"]) in HIZ_NETS and t["layer"] in RL:
            k = RL.index(t["layer"]); stamp_seg(T[k], (t["x1"], t["y1"]), (t["x2"], t["y2"]), t["w"] / 2 + HW + C["hiz_trk"], tb("hiz")); stamp_seg(TM[k], (t["x1"], t["y1"]), (t["x2"], t["y2"]), t["w"] / 2 + 0.1 + C["hiz_trk"], tb("hiz")); stamp_seg(TN[k], (t["x1"], t["y1"]), (t["x2"], t["y2"]), t["w"] / 2 + 0.1 + C["hiz_trk"], tb("hiz"))
    for p in b.pads:
        if p["ref"] in ("J40", "J41", "J42", "J43") and sh(p["net"]) == "GND":
            for k, l in enumerate(RL):
                if l not in p["layers"] or l == "L3_SIG": continue
                x0, y0, x1, y1 = pad_geom(p, l).bounds; cx, cy = (x0 + x1) / 2, (y0 + y1) / 2; R_ = 1.3
                if x1 - x0 >= y1 - y0: q = box(x1, y0, x1 + R_, y1) if cx < 145.5 else box(x0 - R_, y0, x0, y1)
                else: q = box(x0, y1, x1, y1 + R_) if cy < 145.5 else box(x0, y0 - R_, x1, y0)
                both(k, q, 0.1, "finger")
    stamp_poly(V, box(X0 - 1, Y0 - 1, X1 + 1, Y1 + 1).difference(edge.buffer(-(VR + C["edge_via"]))), 0.0, vb("edge"))
    V[off] |= vb("edge"); stamp_poly(V, xt, 0.0, vb("xtal")); stamp_poly(V, court(b, "U13"), VR + 0.03, vb("u13")); stamp_poly(V, rf, VR, vb("rf"))
    mv = np.zeros((NY, NX), bool); stamp_poly(mv, mcu, 0.05); mi = np.zeros((NY, NX), bool); stamp_poly(mi, mcu.buffer(-0.31)); d["mcuV"] = mv; d["mcuVin"] = mi
    for f in b.fps:
        if f["ref"].startswith("F") and f["ref"][1:].isdigit():
            k = 0 if f["side"] == "F.Cu" else 2
            stamp_poly(T[k], box(*f["bbox"]), 0.1, tb("fuse")); stamp_poly(TN[k], box(*f["bbox"]), 0.1, tb("fuse")); stamp_poly(V, box(*f["bbox"]), VR, vb("fuse"))
    for k in range(3): d["T%d" % k] = T[k] != 0; d["TM%d" % k] = TM[k] != 0; d["RT%d" % k] = T[k]; d["RTM%d" % k] = TM[k]; d["RTN%d" % k] = TN[k]; d["SW%d" % k] = SW[k]; d["IC%d" % k] = IC[k]; d["SC%d" % k] = SC[k]; d["IL%d" % k] = IL[k]
    d["V"] = V != 0; d["RV"] = V; d["mcu"] = np.zeros((NY, NX), bool); stamp_poly(d["mcu"], mcu)
    for r in QUIET:
        m = np.zeros((NY, NX), bool); stamp_poly(m, court(b, r), 1.0); d["q_" + r] = m; d["qk_" + r] = np.array(0 if b.fp[r]["side"] == "F.Cu" else 2)
    for z in b.zones:
        if not z["keepout"] and "L5_PWR" in z["fill"]:
            m = np.zeros((NY, NX), bool); stamp_poly(m, poly(z["fill"]["L5_PWR"]), 0.3); d["l5_" + sh(z["net"])] = m
    np.savez_compressed(sys.argv[2], **d)
