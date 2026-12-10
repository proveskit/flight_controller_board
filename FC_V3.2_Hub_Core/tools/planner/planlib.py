"""planlib.py: the I2C planner. Routes connections of the I2C nets on the static maps of grid.py with the search of
astar.c, one after the other; each laid connection is an obstacle for the other nets. A plan is what it returns:
per net the polylines per layer and the vias, in board coordinates on the 0.05 mm grid."""
import sys, os, json, math, ctypes, time, numpy as np, shapely
from scipy import ndimage
from rv import *
from conn import components
from grid import VR, P, X0, Y0, NX, NY, XS, YS, RL, stamp_seg, stamp_poly, win, sh, is_i2c, QUIET
HERE = os.path.dirname(os.path.abspath(__file__))
LIB = ctypes.CDLL(os.path.join(os.environ["PLANNER_WORK"], "astar.dylib"))      # built by mkbase.sh from astar.c
LIB.search.restype = ctypes.c_long
u8p, f32p, u16p, i32p = (np.ctypeslib.ndpointer(t, flags="C_CONTIGUOUS") for t in (np.uint8, np.float32, np.uint16, np.int32))
LIB.search.argtypes = [ctypes.c_int, ctypes.c_int, u8p, f32p, u8p, f32p, u16p, u8p, i32p, ctypes.c_int, f32p, ctypes.c_float, ctypes.c_float, ctypes.c_int,
                       ctypes.c_float, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_long, i32p, ctypes.c_long, ctypes.POINTER(ctypes.c_float)]
MCU_IN = (153.7, 152.2, 170.8, 169.3)      # inside it a track is 0.15 mm wide (rule area mcu_escape, 0.225 mm inside its edge)
ix = lambda x: int(round((x - X0) / P)); iy = lambda y: int(round((y - Y0) / P))
gx = lambda i: round(X0 + i * P, 4); gy = lambda j: round(Y0 + j * P, 4)
ongrid = lambda v, o: abs((v - o) / P - round((v - o) / P)) < 1e-6
EXITS = {"U3": (0.0, 0.0), "U32": (0.0, 0.4), "U33": (0.0, 0.4), "U34": (0.0, 0.4), "U35": (0.0, 0.4), "U16": (0.0, 0.0)}      # lanes held out of a part's pads: (toward its centre, away from it), mm
LOADSW = lambda n: ("FACE" in n and "ENABLE" in n) or n in ("PAYLOAD_PWR_ENABLE", "ENABLE_Heater")
DX = (1, 1, 0, -1, -1, -1, 0, 1); DY = (0, 1, 1, 1, 0, -1, -1, -1)
RNAMES = ("reserve", "fid", "xtal", "viabar", "indcourt", "swnode", "hizvia", "keepspot", "keepway", "keepbox", "u50", "round", "firegap", "held"); RBIT = {n: np.uint32(1 << i) for i, n in enumerate(RNAMES)}
import cal as _cal
WEB = VR + _cal.C["web"]      # a via's centre to another barrel's land edge, at cal.py's reading
import viabar as _viabar
CALX = _cal.STOCKX if _cal.MODE == "stock" else _cal.GATEX
import f9nets as _f9
GF_T = np.uint16(sum(1 << i for n, i in dict(trk=0, via=1, pad=2, zone=3, edge=4, xtal=5, u13=6, rf=7, gndth=8, hiz=9, finger=10, fuse=11).items() if "T:" + n in CALX["gf"]))
GF_V = np.uint32(sum(1 << i for n, i in dict(trk=0, via=1, pad=2, zone=3, edge=4, xtal=5, u13=6, rf=7, web=8, gndweb=9, pthweb=10, fuse=11, mcu=12).items() if "V:" + n in CALX["gf"]))
GF_R = np.uint32(sum(int(RBIT[n]) for n in RNAMES if "R:" + n in CALX["gf"]))


class Plan:
    def __init__(self, board_json, static, slots, reserve=(), exits=0.5):
        self.b = Board(board_json); S = np.load(static)
        self.T = [S["T%d" % k] for k in range(3)]; self.TM = [S["TM%d" % k] for k in range(3)]; self.V = S["V"].copy() | (S["mcuV"] if os.environ.get("SWQ_MCUVIA", "1") == "0" else (S["mcuV"] & ~S["mcuVin"])); self.RT = [S["RT%d" % k] for k in range(3)]; self.RTM = [S["RTM%d" % k] for k in range(3)]; self.RTN = [S["RTN%d" % k] for k in range(3)]; self.RTW = [np.load(static.replace(".npz", "_w.npz"))["RT%d" % k] for k in range(3)] if _cal.WIDE else None; self.RV = S["RV"].astype(np.uint32) | ((S["mcuV"] & ~S["mcuVin"]).astype(np.uint32) << 12); self.relax = set(); self.relT = np.uint16(0); self.relV = np.uint32(0); self.relR = np.uint32(0); self.minrun = CALX["minrun"]; self.cur = "reserve"; self.SW = [S["SW%d" % k] for k in range(3)]; self.IC = [S["IC%d" % k] for k in range(3)]; self.SC = [S["SC%d" % k] for k in range(3)]; self.IL = [S["IL%d" % k] for k in range(3)] if "IL0" in S.files else None
        self.quiet = {r: (S["q_" + r], int(S["qk_" + r])) for r in QUIET}
        self.l5 = {k[3:]: S[k] for k in S.files if k.startswith("l5_")}
        assert not os.environ.get("SWQ_L5HARD", "VBUSP,RF_VCC"), "F9: L5HARD not carried"      # no new via in these L5 pours (l5_leg_check.py)
        self.slots = json.load(open(slots))
        self.inner = np.zeros((NY, NX), bool); self.inner[iy(MCU_IN[1] + 0.3):iy(MCU_IN[3] - 0.3) + 1, ix(MCU_IN[0] + 0.3):ix(MCU_IN[2] - 0.3) + 1] = True
        self.innerw = np.zeros((NY, NX), bool); self.innerw[iy(MCU_IN[1] - 0.2):iy(MCU_IN[3] + 0.2) + 1, ix(MCU_IN[0] - 0.2):ix(MCU_IN[2] + 0.2) + 1] = True      # s9b: shut to a wider line (cal.WIDE): the 0.15 mm region and 0.2 mm round it
        self.occT = [np.zeros((NY, NX), np.uint64) for _ in RL]; self.occV = np.zeros((NY, NX), np.uint64); self.own = [np.zeros((NY, NX), np.uint64) for _ in RL]; self.exitT = [np.zeros((NY, NX), np.uint64) for _ in RL]; self.lane_names = []      # F9: the exit lanes and runways, apart from the copper clearance maps
        self.Vd = np.zeros((NY, NX), np.uint64)      # plane web round every via the plan holds, per net
        self.fix = None      # the maps as they stood before any searched line (set by fixed())
        self.fol = [np.zeros((NY, NX), np.uint64) for _ in RL]      # within the follow distance of a net's new tracks
        self.folV = np.zeros((NY, NX), np.uint64)
        self.resT = [np.zeros((NY, NX), np.uint32) for _ in RL]; self.resV = np.zeros((NY, NX), np.uint32)
        for k, (x0, y0, x1, y1), via in reserve:
            if k is not None: self.resT[k][iy(y0):iy(y1) + 1, ix(x0):ix(x1) + 1] |= RBIT["reserve"]
            if via: self.resV[iy(y0):iy(y1) + 1, ix(x0):ix(x1) + 1] |= RBIT["reserve"]
        for p in self.b.pads:      # fiducials keep 0.6 mm of copper and an open mask round them
            if p["ref"].startswith("FID"):
                for k, l in enumerate(RL):
                    if l in p["layers"]: stamp_poly(self.resT[k], pad_geom(p, l), 1.0, RBIT["fid"]); stamp_poly(self.resV, pad_geom(p, l), 1.2, RBIT["fid"])
        # s6u: the crystal gate's own distances (crystal_keepout_check.py: a via LAND and an F.Cu track EDGE keep 1.0 mm from a crystal's courtyard, 0.8 from a load capacitor's); the static maps hold less
        for r_, kp_ in (("Y2", 1.0), ("Y3", 1.0), ("C89", 0.8), ("C90", 0.8), ("C91", 0.8), ("C92", 0.8)):
            g_ = poly(self.b.fp[r_]["court"]); stamp_poly(self.resV, g_.buffer(kp_ + VR + CALX["xtal"]), 0.0, RBIT["xtal"]); stamp_poly(self.resT[0], g_.buffer(kp_ + 0.1 + CALX["xtal"]), 0.0, RBIT["xtal"])
        # s6u: via bars named for this run (SWQ_VIABAR "x0,y0,x1,y1;..."): places where a via would neck an L5 pour leg (l5_leg_check.py on the trial board)
        _viabar.stamp(self.resV, RBIT["viabar"], ix, iy, os.environ.get("SWQ_VIABAR", ""))
        self.taildir = {}
        self.lanes = []      # s6z: (layer or None for vias, mask, nets that may use it): a reserved lane, shut to every other planned net
        self.nets = {}; self.log = []; self.cls = {}; self.avoid = 8.0; self.bits_ctl = np.uint64(0); self.bits_ilm = np.uint64(0); self.bits_fast = np.uint64(0); self.bits_bus = np.uint64(0); self.bits_scl = np.uint64(0); self.bits_mov = np.uint64(0); self.blobw = float(os.environ.get("SWQ_BLOBW", "20")); self.pair = float(os.environ.get("SWQ_PAIR", "0")); self.pair_r = float(os.environ.get("SWQ_PAIRR", "0.56"))
        full = sorted(n for n in self.b.bynet if n and is_i2c(n))
        for i, n in enumerate(full):
            comps = []; comps_raw = []
            for c in components(self.b, n):
                comps_raw.append(c)
                pads = [o for k, o, _ in c if k == "p"]; vias = [o for k, o, _ in c if k == "v"]; trk = [o for k, o, _ in c if k == "t"]
                comps.append(dict(pads=pads, vias=[(v["x"], v["y"], v["d"]) for v in vias], names={self.pname(p) for p in pads}, tracks=[]))
            N = dict(name=sh(n), full=n, bit=np.uint64(1 << i), comps=comps, tracks=[], vias=[], parts={p["ref"] for p in self.b.bynet[n]["pads"]}, slot=None, adj={}, edge={})
            for c in comps:      # the copper that stands: its pads are one piece, a via hangs off the first pad
                ks = sorted(c["names"])
                for a in ks: N["adj"].setdefault(a, set()).update(x for x in ks if x != a)
                for v in c["vias"]:
                    vk = (gx(ix(v[0])), gy(iy(v[1]))); N["adj"].setdefault(vk, set())
                    if ks: N["adj"][vk].add(ks[0]); N["adj"][ks[0]].add(vk)
            self.nets[sh(n)] = N
            if os.environ.get("SWQ_TAILS", "1") == "1": self.find_tails(N, n, comps_raw)
            c_ = "ilm" if "ILM" in sh(n) else "fast" if ("FIRE" in sh(n) or sh(n) == "ENABLE_Heater") else "flt" if "EFUSE" in sh(n) else "scl" if "SCL" in sh(n) else "bus" if ("SDA" in sh(n) or "MUX_RESET" in sh(n)) else "ctl"
            self.cls[sh(n)] = c_
            if c_ == "ilm": self.bits_ilm |= N["bit"]
            elif c_ in ("fast", "ctl"): self.bits_ctl |= N["bit"]
            if "FIRE" in sh(n): self.bits_fast |= N["bit"]
            if c_ in ("scl", "bus"): self.bits_bus |= N["bit"]      # s7r: the I2C nets are planned nets here, so their copper is on the plan's maps, not the static ones
            if c_ == "scl": self.bits_scl |= N["bit"]
            for t in self.b.bynet[n]["tracks"]:
                if t["layer"] in RL: self.stamp_track(N, RL.index(t["layer"]), (t["x1"], t["y1"]), (t["x2"], t["y2"]), t["w"], new=False)
            for v in self.b.bynet[n]["vias"]: self.stamp_via(N, v["x"], v["y"], v["d"], new=False)
            for p in self.b.bynet[n]["pads"]:
                for k, l in enumerate(RL):
                    if l in p["layers"]:
                        g = pad_geom(p, l); pk_ = CALX["padkeep"]; _cal.stamp_exact(self.occT[k], g, pk_, N["bit"])
                        ar_ = _cal.arcs(p, l) if CALX["padround"] else None
                        if ar_ is not None: stamp_poly(self.occT[k], ar_.buffer(pk_ + CALX["padround"]), 0.0, N["bit"])
                        if not p["pth"] and exits and not (CALX["exits_open_only"] and (sh(n) in _f9.MOVABLE or len(comps) < 2)):      # a lane out of each end of the pad, held against the other nets
                            x0, y0, x1, y1 = g.bounds; cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
                            f_ = self.b.fp[p["ref"]]; ein, eout = EXITS.get(p["ref"], (exits, exits))
                            if x1 - x0 >= y1 - y0: a_, e_ = (x0 - (ein if f_["x"] < cx else eout), cy), (x1 + (ein if f_["x"] > cx else eout), cy)
                            else: a_, e_ = (cx, y0 - (ein if f_["y"] < cy else eout)), (cx, y1 + (ein if f_["y"] > cy else eout))
                            stamp_seg(self.exitT[k], a_, e_, 0.2999, N["bit"])

    def lane(self, k, bx, nets):
        m = np.zeros((NY, NX), bool); x0, y0, x1, y1 = bx; m[iy(y0):iy(y1) + 1, ix(x0):ix(x1) + 1] = True; self.lanes.append((k, m, set(nets)))

    def bar(self, k, g, grow=0.0):
        """s6z: a shape shut to every planned net: tracks on layer k, or vias (k None)."""
        stamp_poly(self.resV if k is None else self.resT[k], g, grow, RBIT[self.cur])

    def find_tails(self, N, n, raw):
        """s6z: the open end of a stub a tile drew out of a pad (no via, no pad, no other track there) is where the net goes on: an anchor
        one grid node beyond the end, straight on (the search starts in the stub's direction; arrives against it or 45 degrees off)."""
        for c, cr in zip(N["comps"], raw):
            trk = [o for k, o, _ in cr if k == "t" and o["layer"] in RL]
            ends = [(t, (t["x1"], t["y1"]), (t["x2"], t["y2"])) for t in trk]; ends = ends + [(t, e, a) for t, a, e in ends]
            for t, far, end in ends:      # end = the candidate open end, far = the other end of its track
                if sum(1 for _, _, e2 in ends if math.dist(e2, end) < 1e-6) != 1: continue
                k = RL.index(t["layer"])
                if any(l == t["layer"] and pad_geom(p, l).buffer(0.01).contains(Point(end)) for p in c["pads"] for l in p["layers"] if l in RL): continue
                if any(math.dist(end, (v[0], v[1])) < v[2] / 2 for v in c["vias"]): continue
                dx, dy = end[0] - far[0], end[1] - far[1]; L = math.hypot(dx, dy)
                if L < 0.3: continue
                ux, uy = round(dx / L * (1 if abs(abs(dx) - abs(dy)) > 1e-6 else math.sqrt(2))), round(dy / L * (1 if abs(abs(dx) - abs(dy)) > 1e-6 else math.sqrt(2)))
                if (ux, uy) not in list(zip(DX, DY)) or abs(dx * uy - dy * ux) > 1e-6: continue
                d = list(zip(DX, DY)).index((ux, uy))
                # the first grid node at or beyond the end on the stub's line
                if ux and uy:
                    if not (ongrid(end[0], X0) and ongrid(end[1], Y0)): continue
                    node = (gx(ix(end[0])), gy(iy(end[1])))
                elif ux:
                    if not ongrid(end[1], Y0): continue
                    node = (gx(int(math.ceil((end[0] - X0) / P - 1e-6)) if ux > 0 else int(math.floor((end[0] - X0) / P + 1e-6))), gy(iy(end[1])))
                else:
                    if not ongrid(end[0], X0): continue
                    node = (gx(ix(end[0])), gy(int(math.ceil((end[1] - Y0) / P - 1e-6)) if uy > 0 else int(math.floor((end[1] - Y0) / P + 1e-6))))
                key = sorted(c["names"])[0] if c["names"] else None
                if key is None: continue
                ex = None if math.dist(node, end) < 1e-6 else (round(end[0], 6), round(end[1], 6))
                if ex: node = (round(node[0] + ux * P * self.minrun, 4), round(node[1] + uy * P * self.minrun, 4))      # an end off the grid: the line goes straight on for the least run before it may turn (no 0.03 mm piece next to a turn)
                c.setdefault("tails", []).append((node[0], node[1], k, d, ex, key))
                self.taildir[(node[0], node[1], k)] = d

    @staticmethod
    def pname(p):
        return "%s.%s%s" % (p["ref"], p["pin"], "" if (p["pth"] or "F.Cu" in p["layers"]) else "b")

    def stamp_track(self, N, k, a, e, w, new=True):
        dg = 0.0017 if (abs(a[0] - e[0]) > 1e-9 and abs(a[1] - e[1]) > 1e-9) else 0.0      # a diagonal is sampled at its nodes only: the margin covers the sag between them
        self._occ(k, a, e, w / 2, 0.1999 + dg, N["bit"], new); stamp_seg(self.occV, a, e, w / 2 + VR + CALX["occv"], N["bit"])
        stamp_seg(self.own[k], a, e, CALX["ownkeep"], N["bit"])
        if new: stamp_seg(self.fol[k], a, e, self.pair_r if (N["bit"] & self.bits_fast) else 0.56, N["bit"])      # s6w: SWQ_PAIRR widens the follow distance of a FIRE line (0.61: the next line keeps 0.45 mm)

    def stamp_via(self, N, x, y, d, new=True):
        for k in range(3): self._occ(k, (x, y), (x, y), d / 2, CALX["occvia"], N["bit"])
        stamp_seg(self.Vd, (x, y), (x, y), d / 2 + WEB, N["bit"])       # every later via keeps the plane web, the net's own too
        if new: stamp_seg(self.folV, (x, y), (x, y), 1.75, N["bit"])

    def _occ(self, k, a, e, half, clr, bit, new=True, T=None, hw=0.1):
        """Where the centre line of another planned net's line may not lie beside this copper: 0.2 mm lines at 0.2 mm; in the MCU's escape area (gate
        calibration: .kicad_dru "MCU escape under U18") a 0.15 mm line may come to 0.15 mm of copper that lies wholly inside the area. A planned
        line is cut at the area's edge exactly as the virtual board and the recipes cut it (emit_cut.cut): the piece inside is 0.15 mm wide."""
        if not CALX["mcu_occ"]:
            stamp_seg(self.occT[k] if T is None else T, a, e, half + hw + clr, bit); return
        from emit_cut import cut, inside
        ts = [0.0] + (cut(a, e) if (new and (a[0] != e[0] or a[1] != e[1])) else []) + [1.0]
        for t0, t1 in zip(ts, ts[1:]):
            p0 = (a[0] + t0 * (e[0] - a[0]), a[1] + t0 * (e[1] - a[1])); p1 = (a[0] + t1 * (e[0] - a[0]), a[1] + t1 * (e[1] - a[1])); mid = ((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2)
            if a[0] == e[0] and a[1] == e[1]: ins = MCU_IN[0] + half <= a[0] <= MCU_IN[2] - half and MCU_IN[1] + half <= a[1] <= MCU_IN[3] - half; h = half      # a via
            else: ins = inside(mid) and inside(p0) and inside(p1); h = (0.075 if (ins and new) else half)
            r = half + hw + clr; i0, i1, j0, j1 = win(min(p0[0], p1[0]) - r, min(p0[1], p1[1]) - r, max(p0[0], p1[0]) + r, max(p0[1], p1[1]) + r)
            if i0 >= i1 or j0 >= j1: continue
            XX, YY = np.meshgrid(XS[i0:i1], YS[j0:j1]); dx, dy = p1[0] - p0[0], p1[1] - p0[1]; L2 = dx * dx + dy * dy
            u = np.zeros_like(XX) if L2 == 0 else np.clip(((XX - p0[0]) * dx + (YY - p0[1]) * dy) / L2, 0, 1)
            dist = np.hypot(XX - p0[0] - u * dx, YY - p0[1] - u * dy)
            u0 = np.zeros_like(XX) if L2 == 0 else ((XX - p0[0]) * dx + (YY - p0[1]) * dy) / L2; sg = np.where((u0 <= 0) | (u0 >= 1), _cal.sag(r), 0.0)      # round ends: the sag margin (cal.sag)
            m = np.where(self.inner[j0:j1, i0:i1], dist < h + 0.075 + ((clr - 0.05) if ins else clr) + sg, dist < r + sg)
            (self.occT[k] if T is None else T)[j0:j1, i0:i1][m] |= bit

    def occ_wide(self, k, N):
        """s9b: where the centre line of a wider line (cal.WIDE) may not lie beside the other planned nets' copper and pads on layer k: the stamps of occT made
        again for its half width. Frozen plans only: the standing copper of a planned net is the base board's."""
        assert not _f9.MOVABLE, "F9_WIDE: a frozen plan only"
        hw = _cal.linew(N["name"]) / 2; T = np.zeros((NY, NX), np.uint64); one = np.uint64(1); dg = lambda a, e: 0.0017 if (abs(a[0] - e[0]) > 1e-9 and abs(a[1] - e[1]) > 1e-9) else 0.0
        for M in self.nets.values():
            if M is N: continue
            for t in self.b.bynet[M["full"]]["tracks"]:
                if t["layer"] == RL[k]: a, e = (t["x1"], t["y1"]), (t["x2"], t["y2"]); self._occ(k, a, e, t["w"] / 2, 0.1999 + dg(a, e), one, False, T, hw)
            for kk, pl in M["tracks"]:
                for a, e in (zip(pl, pl[1:]) if kk == k else ()): self._occ(k, a, e, _cal.linew(M["name"]) / 2, 0.1999 + dg(a, e), one, True, T, hw)
            for x, y, d in [(v["x"], v["y"], v["d"]) for v in self.b.bynet[M["full"]]["vias"]] + [(v[0], v[1], 2 * VR) for v in M["vias"]]: self._occ(k, (x, y), (x, y), d / 2, CALX["occvia"], one, True, T, hw)
            for p in self.b.bynet[M["full"]]["pads"]:
                if RL[k] in p["layers"]:
                    _cal.stamp_exact(T, pad_geom(p, RL[k]), CALX["padkeep"] + hw - 0.1, one); ar_ = _cal.arcs(p, RL[k]) if CALX["padround"] else None
                    if ar_ is not None: stamp_poly(T, ar_.buffer(CALX["padkeep"] + hw - 0.1 + CALX["padround"]), 0.0, one)
        return T != 0

    def comp_of(self, N, pad):
        for c in N["comps"]:
            if pad in c["names"]: return c
        raise KeyError("%s has no pad %s (%s)" % (N["name"], pad, sorted(n for c in N["comps"] for n in c["names"])))

    def slot_mask(self, N):
        if N["slot"] is None:
            m = [np.zeros((NY, NX), bool) for _ in RL]
            for l, pts, nets in self.slots:
                if N["name"] in nets: continue
                g = Polygon(pts).buffer(-0.02)
                for k in {"L2_GND": (0, 1), "L4_GND": (1, 2), "L5_PWR": (2,)}[l]: stamp_poly(m[k], g)
            N["slot"] = m
        return N["slot"]

    def lands(self, N, W):
        """Per layer, where a line of the net may lie on the net's own copper: inside its pads and at its vias (a disc in which two lines 45 degrees
        apart are still closer than the own-copper bar)."""
        if "padland" not in N:
            N["padland"] = [np.zeros((NY, NX), bool) for _ in RL]
            for p in self.b.bynet[N["full"]]["pads"]:
                for k, l in enumerate(RL):
                    if l in p["layers"]: stamp_poly(N["padland"][k], pad_geom(p, l))
            # where a piece shorter than the least run may start or end in a pad: two nodes inside it, so the turn beside it lies in the pad too
            N["shortland"] = [ndimage.binary_erosion(m, structure=np.ones((3, 3), bool), iterations=self.minrun - 1) for m in N["padland"]]
        out = [m[W].copy() for m in N["padland"]]; j0, i0 = W[0].start, W[1].start; ny, nx = out[0].shape; r_ = CALX["ownkeep"] * 1.42
        for x, y in {(v[0], v[1]) for c in N["comps"] for v in c["vias"]} | {(v[0], v[1]) for v in N["vias"]}:
            a0, a1, b0, b1 = max(ix(x - r_) - i0, 0), min(ix(x + r_) - i0 + 1, nx), max(iy(y - r_) - j0, 0), min(iy(y + r_) - j0 + 1, ny)
            if a0 >= a1 or b0 >= b1: continue
            XX, YY = np.meshgrid(XS[i0 + a0:i0 + a1], YS[j0 + b0:j0 + b1]); m = np.hypot(XX - x, YY - y) <= r_
            for o in out: o[b0:b1, a0:a1] |= m
        return out

    def anchors(self, N, c, only=None):
        """[(x, y, layers, exact)] grid nodes a track of the net may start or end on in component c."""
        out = []
        if c.get("ends") and not c.get("used") and not only:      # a drawn escape: the line goes on from its open end, or from a pad
            out = [(x, y, [k], None, vk) for x, y, k, vk in c["ends"]]
        if not only: out += [(x, y, [k], ex, key) for x, y, k, d, ex, key in c.get("tails", ())]
        for p in c["pads"]:
            if only and self.pname(p) not in only: continue
            ks = [k for k, l in enumerate(RL) if l in p["layers"]]
            g = pad_geom(p, p["layers"][0])
            for shrink in (0.1 - 1e-4, 0.05, 0.0):
                gg = g.buffer(-shrink)
                if gg.is_empty: continue
                i0, i1, j0, j1 = win(*gg.bounds); XX, YY = np.meshgrid(XS[i0:i1], YS[j0:j1])
                m = shapely.contains_xy(gg, XX, YY) if shrink else shapely.intersects_xy(gg, XX, YY)
                pts = [(round(float(x), 4), round(float(y), 4)) for x, y in zip(XX[m], YY[m])]
                if p["ref"] in ("J40", "J41", "J42", "J43"):      # a finger is left at its inboard end
                    far = max(math.hypot(x - 145.5, y - 145.5) for x, y in pts) if pts else 0
                    near = min(math.hypot(x - 145.5, y - 145.5) for x, y in pts) if pts else 0
                    pts = [q for q in pts if math.hypot(q[0] - 145.5, q[1] - 145.5) < near + 0.45]
                if pts:
                    out += [(x, y, ks, None, self.pname(p)) for x, y in pts]; break
        for x, y, d in ([] if (only or (c.get("ends") and not c.get("used"))) else c["vias"]):
            q = (gx(ix(x)), gy(iy(y)))
            out.append((q[0], q[1], [0, 1, 2], None if (abs(q[0] - x) < 1e-6 and abs(q[1] - y) < 1e-6) else (x, y), q))
        return out

    def ecc(self, N, key):
        """Most vias on the way from this pad or via to a pad of the net's piece it is in, itself counted when it is a via."""
        isv = lambda k: not isinstance(k, str)
        d = {key: 1 if isv(key) else 0}; todo = [key]
        while todo:
            a = todo.pop()
            for c in N["adj"].get(a, ()):
                w = d[a] + (1 if isv(c) else 0)
                if w < d.get(c, 99): d[c] = w; todo.append(c)
        return max((v for k, v in d.items() if not isv(k)), default=d[key])

    def route(self, net, pa, pb, **kw):
        """Lay one connection, within the via limit between any two parts when a way holds it (the cheapest tried first)."""
        tries = kw.pop("tries", ((12.0, 9), (12.0, 2), (40.0, 2), (12.0, 1), (40.0, 1), (12.0, 0), (40.0, 0), (120.0, 1), (120.0, 0)))
        lim = kw.pop("lim", 4); kw.pop("via", None); best = None; t0 = time.time(); over = kw.pop("over", 15.0)
        for via, eg in tries:
            R = self._route(net, pa, pb, via=via, eg_max=eg, **kw)
            if R is True: return True
            if R is None:
                if eg == 9: break      # no way at all: the other tries only cost more
                continue
            R["score"] = R["length"] + over * max(0, R["total"] - lim)      # a via over the limit is worth this much detour, no more
            if best is None or R["score"] < best["score"] - 1e-6: best = R
            if R["total"] <= lim and R is best: break
        if best is None:
            self.log.append("%s %s-%s%s: NO WAY %.0f s" % (net, pa, pb, kw.get("tag", ""), time.time() - t0)); self.total = 99; return False
        self.commit(best); return True

    def _route(self, net, pa, pb, **kw):
        """s6z: the search's turn rule is not the same read backwards (a turn is a jump of six cells AFTER it), so a leg with no way from a is searched from b."""
        R = self._route1(net, pa, pb, **kw)
        if R is None and os.environ.get("SWQ_REV", "1") == "1":
            R = self._route1(net, pb, pa, **kw)
            if R is not None and R is not True: R["tag"] += " REV"
        return R

    def _route1(self, net, pa, pb, eg_max=9, mate=None, margin=10.0, via=7.0, lc=(1.12, 1.0, 1.3), maxvias=4, only_a=None, only_b=None, lay=(0, 1, 2), extra_block=(), room=1.6, tag="", tees=True, fat=0, fat_end=3.0, fr=0.0, soft=0.0):
        N = self.nets[net]; A, B = self.comp_of(N, pa), self.comp_of(N, pb)
        if A is B:
            self.log.append("%s %s-%s: already joined" % (net, pa, pb)); self.total = 0; return True
        sa, sb = self.anchors(N, A, only_a), self.anchors(N, B, only_b)
        ec = {}
        for q in sa + sb:
            if q[4] not in ec: ec[q[4]] = self.ecc(N, q[4])
        sb_all = sb; sb = [q for q in sb if ec[q[4]] <= eg_max]
        if not sb and not B["tracks"]: return None
        xs = [q[0] for q in sa + sb_all]; ys = [q[1] for q in sa + sb_all]
        i0, i1, j0, j1 = win(min(xs) - margin, min(ys) - margin, max(xs) + margin, max(ys) + margin); nx, ny = i1 - i0, j1 - j0
        W = (slice(j0, j1), slice(i0, i1)); nb = ~N["bit"]
        blocked = np.zeros((3, ny, nx), np.uint8); mult = np.ones((3, ny, nx), np.float32)
        sm = self.slot_mask(N); mbit = self.nets[mate]["bit"] if mate else np.uint64(0)
        ownb = []
        for k in range(3):
            gf = getattr(self, "corr", None) is not None and CALX["grandfather"]
            relT = self.relT | (GF_T if gf else np.uint16(0)); relR = self.relR | (GF_R if gf else np.uint32(0)); relV = self.relV | (GF_V if gf else np.uint32(0))
            if not CALX["ind_all"] and self.cls.get(net) in ("scl", "bus"): relR = relR | RBIT["indcourt"] | RBIT["swnode"]      # fire_keepout_check.py holds FIRE_KEEP_NETS only; an I2C line is held by buses.I2C_FAST (0.31 mm, 5 mm), as a price here
            base = (np.where(self.inner[W], self.RTM[k][W], self.RT[k][W]) & ~relT) != 0
            wide = net in _cal.WIDE      # s9b: a wider line (cal.WIDE) reads the static maps made for its width (mkbase.sh: gate_w.npz), stays out of the 0.15 mm region,
            if wide: base = ((self.RTW[k][W] & ~relT) != 0) | self.innerw[W]      # and keeps its own distance from the other planned nets' copper (occ_wide)
            if net in _cal.NARROW: base = (self.RTN[k][W] & ~relT) != 0      # run s10b: a line of buses.NARROW_NETS, 0.15 mm wide at 0.15 mm (gridr.py TN)
            gf_ = getattr(self, "corr", None) is not None and CALX["grandfather"]
            oth = (self.occT[k][W] & nb) != 0
            fringe = (self.occ_wide(k, N)[W] & ~oth) if wide else None      # s9b: nearer than the wider line may come to another planned net, and not on occT: never crossed at a price
            if "occ" in self.relax: oth[:] = False
            if soft:      # the other nets' searched lines may be crossed at a price: the nets met are ripped up by the caller
                hardo = (self.fix[0][k][W] & nb) != 0; softm = oth & ~hardo; oth = hardo
            if wide and "occ" not in self.relax: oth = oth | fringe
            if "padexit" not in self.relax and not (gf_ and "padexit" in CALX["gf"]): oth = oth | ((self.exitT[k][W] & nb) != 0)      # exit lanes and runways: never crossed at a price
            bl = base | oth | ((self.resT[k][W] & ~relR) != 0)
            if "slot" not in self.relax: bl = bl | sm[k][W]
            for lk, lm, ln in (self.lanes if "lanes" not in self.relax else ()):
                if lk == k and net not in ln: bl = bl | lm[W]
            for r, (m, qk) in (self.quiet.items() if "quiet" not in self.relax else ()):
                if qk == k and r not in N["parts"]: bl = bl | m[W]
            if getattr(self, "corr", None) is not None: bl = bl | ~self.corr[0][k][W]      # s7r: a reviewed line laid again where it stood (the search may use its old copper only)
            if k not in lay: bl[:] = True
            o = (self.own[k][W] & N["bit"]) != 0
            ownb.append(o)
            # ILM lines (analog): dear beside switching copper, SCL lines and the planned control lines; FIRE lines and the
            # heater enable: dear beside I2C copper (buses.I2C_FAST) and the planned ILM lines
            cls = self.cls.get(net)
            if cls == "ilm": mult[k] += self.avoid * (self.SW[k][W] | self.SC[k][W] | ((self.fol[k][W] & self.bits_ctl) != 0))
            elif cls == "fast": mult[k] += self.avoid * (self.IC[k][W] | ((self.fol[k][W] & (self.bits_ilm | self.bits_bus)) != 0))
            elif cls == "scl": mult[k] += self.avoid * (self.SW[k][W] | ((self.fol[k][W] & self.bits_ctl) != 0))
            elif cls == "bus": mult[k] += self.avoid * (((self.fol[k][W] & self.bits_fast) != 0) | (self.SW[k][W] if not CALX["ind_all"] else False))
            if cls == "fast" and self.pair: mult[k] += self.pair * ((self.fol[k][W] & self.bits_fast & ~N["bit"]) != 0)      # s6w (review C-6): a FIRE line is dearer within 0.56 mm (centre lines) of another FIRE line, so two of them spread where the room is free
            elif cls == "ctl": mult[k] += self.avoid * ((self.fol[k][W] & self.bits_ilm) != 0)
            if self.IL is not None and LOADSW(net): mult[k] += self.avoid * (self.IL[k][W] | self.SC[k][W] | ((self.fol[k][W] & self.bits_scl) != 0))      # s6z: FACEn_ENABLE, PAYLOAD_PWR_ENABLE, ENABLE_Heater beside an ILM line or an SCL
            if soft: mult[k] += soft * softm + self.blobw * (softm & (((self.occT[k][W] & ~self.fix[0][k][W]) & self.bits_mov & nb) != 0))      # s7r: a reviewed line is dearer to cross than another open one
            if getattr(self, "hist", None) is not None: mult[k] += self.hist[k][W]
            if getattr(self, "halo", None) is not None: mult[k] += 3.0 * ((self.halo[k][W] & nb) != 0)
            if getattr(self, "des", None) is not None:      # the ways the nets still to come would take alone: dear to cross, shut when their net failed before
                act = np.uint64(self.des_active) & nb
                mult[k] += self.des_w * ((self.des[k][W] & act) != 0)
                hard = np.uint64(self.des_hard) & act
                if hard: bl = bl | (((self.des[k][W] & hard) != 0) & ((self.halo[k][W] & N["bit"]) == 0))
            if room:      # cost of a place where a second line would not fit beside this one
                mult[k] += (room - 1.0) * ndimage.binary_dilation(bl, iterations=8).astype(np.float32) * (0 if mate else 1)
            if mate: mult[k] *= np.where((self.fol[k][W] & mbit) != 0, 0.45, 1.0).astype(np.float32)
            blocked[k] = bl
        if fr:      # F.Cu only within fr of the net's own pads: a pad gets its via close by, the way between is L3 or B.Cu
            fm = N.setdefault("fmask", {})
            if fr not in fm:
                m = np.zeros((NY, NX), bool)
                for p in self.b.bynet[N["full"]]["pads"]: stamp_seg(m, (p["x"], p["y"]), (p["x"], p["y"]), fr)
                fm[fr] = m
            blocked[0] |= (~fm[fr][W]).astype(np.uint8)
        if fat:      # a second line fits on either side of this one, but for the last 3 mm at its ends
            near = np.zeros((ny, nx), bool)
            for x, y, ks, ex, _ in sa + sb_all: near[iy(y) - j0, ix(x) - i0] = True
            near = ndimage.binary_dilation(near, structure=np.ones((3, 3), bool), iterations=int(fat_end / P))
            for k in range(3): blocked[k] |= (ndimage.binary_dilation(blocked[k] != 0, iterations=fat) & ~near).astype(np.uint8)
        for x0, y0, x1, y1, k in extra_block:
            a0, a1, b0, b1 = max(ix(x0) - i0, 0), min(ix(x1) - i0 + 1, nx), max(iy(y0) - j0, 0), min(iy(y1) - j0 + 1, ny)
            if a0 < a1 and b0 < b1: blocked[k, b0:b1, a0:a1] = 1
        foreign = blocked.copy()
        # The net's own copper is no way: a line keeps CALX["ownkeep"] from it (centre to centre) and meets it only on a land (inside a pad of the
        # net, at a via of the net), straight on from the open end of a stub, or at a right-angle T (below). Never beside it, never on top of it.
        land = self.lands(N, W)
        for x, y, ks, ex, _ in sa + sb:
            td = self.taildir.get((x, y, ks[0])) if len(ks) == 1 else None
            if td is None: continue
            ux, uy = DX[td], DY[td]; ex_, ey_ = ex if ex else (x, y); r_ = CALX["ownkeep"] + 0.06
            a0, a1, b0, b1 = max(ix(ex_ - r_) - i0, 0), min(ix(ex_ + r_) - i0 + 1, nx), max(iy(ey_ - r_) - j0, 0), min(iy(ey_ + r_) - j0 + 1, ny)
            if a0 >= a1 or b0 >= b1: continue
            XX, YY = np.meshgrid(XS[i0 + a0:i0 + a1], YS[j0 + b0:j0 + b1])
            land[ks[0]][b0:b1, a0:a1] |= ((XX - ex_) * ux + (YY - ey_) * uy > 1e-6) & (np.hypot(XX - ex_, YY - ey_) < r_)      # ahead of the stub's end
        for k in (range(3) if "own" not in self.relax else ()): blocked[k] |= (ownb[k] & ~land[k]).astype(np.uint8)
        vo = (((self.occV[W] & nb) != 0) if "occV" not in self.relax else np.zeros((ny, nx), bool)) | (((self.Vd[W] != 0) if "vweb" not in self.relax else np.zeros((ny, nx), bool)) if "vwebown" not in self.relax else ((self.Vd[W] & nb) != 0))
        viacost = np.full((ny, nx), via, np.float32)
        if soft:
            vh = ((self.fix[1][W] & nb) != 0) | (self.fix[2][W] != 0) | ((self.Vd[W] & N["bit"]) != 0)
            viacost += (soft * 8.0) * (vo & ~vh) + (self.blobw * 4.0) * ((vo & ~vh) & ((((self.occV[W] & ~self.fix[1][W]) | (self.Vd[W] & ~self.fix[2][W])) & self.bits_mov & nb) != 0)); vo = vh
        if getattr(self, "hist", None) is not None: viacost += 4.0 * self.histV[W]
        viaok = (~(((self.RV[W] & ~relV) != 0) | vo | ((self.resV[W] & ~relR) != 0))).astype(np.uint8)
        for lk, lm, ln in (self.lanes if "lanes" not in self.relax else ()):
            if lk is None and net not in ln: viaok &= (~lm[W]).astype(np.uint8)
        if getattr(self, "corr", None) is not None: viaok &= self.corr[1][W].astype(np.uint8)
        for nm, m in self.l5.items(): viacost += np.where(m[W], 40.0 if nm == "VBUSP" else 1.5, 0.0).astype(np.float32)
        if mate: viacost = np.where((self.folV[W] & mbit) != 0, viacost * 0.35, viacost).astype(np.float32)
        goal = np.zeros((3, ny, nx), np.uint16); starts = []; LAND = 0x200      # astar.c: a piece shorter than the least run is laid only on a land
        def stub_free(x, y, k, td, ex):      # the nodes between a stub's end off the grid and its anchor (find_tails) are free
            return all(not foreign[k, iy(y) - j0 - DY[td] * m, ix(x) - i0 - DX[td] * m] for m in range(1, self.minrun + 1) if (x - DX[td] * P * m - ex[0]) * DX[td] + (y - DY[td] * P * m - ex[1]) * DY[td] > -1e-6)
        short = lambda key, ks, k, x, y: (len(ks) == 3 and not isinstance(key, str)) or (isinstance(key, str) and bool(N["shortland"][k][iy(y), ix(x)]))      # a via of the net, or well inside a pad
        for x, y, ks, ex, key in sa:
            for k in ks:
                if k in lay:
                    td = self.taildir.get((x, y, k)) if len(ks) == 1 else None; a, e = ix(x) - i0, iy(y) - j0
                    if td is not None and ex and not stub_free(x, y, k, td, ex): continue
                    if td is None and short(key, ks, k, x, y): goal[k, e, a] |= LAND
                    blocked[k, e, a] = 0; starts.append((k, a, e, 8 if td is None else td, 0))
        for x, y, ks, ex, key in sb:
            for k in ks:
                if k in lay:
                    td = self.taildir.get((x, y, k)) if len(ks) == 1 else None; a, e = ix(x) - i0, iy(y) - j0
                    if td is not None and ex and not stub_free(x, y, k, td, ex): continue
                    blocked[k, e, a] = 0; goal[k, e, a] |= ((0x1FF | (LAND if short(key, ks, k, x, y) else 0)) if td is None else ((1 << ((td + 4) % 8)) | (1 << ((td + 3) % 8)) | (1 << ((td + 5) % 8))))
        tee = {}
        for k, pl in (B["tracks"] if tees else ()):      # a via onto a line of the piece that is being joined
            ek = N["edge"].get((k, tuple(pl[0]), tuple(pl[-1])))
            if k not in lay or ek is None: continue
            et = max(self.ecc(N, ek[0]), self.ecc(N, ek[1]))
            if et > eg_max: continue
            for a_, c_ in zip(pl, pl[1:]):
                n_ = int(round(max(abs(c_[0] - a_[0]), abs(c_[1] - a_[1])) / P))
                for q in range(9, n_ - 8):
                    x, y = a_[0] + (c_[0] - a_[0]) * q / n_, a_[1] + (c_[1] - a_[1]) * q / n_
                    a, e = ix(x) - i0, iy(y) - j0
                    if 0 <= a < nx and 0 <= e < ny and viaok[e, a]:
                        goal[k, e, a] |= 0x100 | LAND; tee[(k, gx(a + i0), gy(e + j0))] = (pl, et, ek)
        app = np.zeros((3, ny, nx), np.uint8); teeT = {}; TE = max(6, self.minrun)
        for k, pl in (B["tracks"] if tees else ()):      # a T onto a straight line of that piece on its own layer, at a right angle, TE nodes or more from the line's corners
            ek = N["edge"].get((k, tuple(pl[0]), tuple(pl[-1])))
            if k not in lay or ek is None: continue
            et = max(self.ecc(N, ek[0]), self.ecc(N, ek[1]))
            if et > eg_max: continue
            for a_, c_ in zip(pl, pl[1:]):
                n_ = int(round(max(abs(c_[0] - a_[0]), abs(c_[1] - a_[1])) / P))
                if n_ < 2 * TE or not (ongrid(a_[0], X0) and ongrid(a_[1], Y0) and ongrid(c_[0], X0) and ongrid(c_[1], Y0)): continue
                sx, sy = int(round((c_[0] - a_[0]) / P / n_)), int(round((c_[1] - a_[1]) / P / n_))
                dseg = [(DX[d_], DY[d_]) for d_ in range(8)].index((sx, sy)); qs = np.arange(TE, n_ - TE + 1)
                ta, te = ix(a_[0]) - i0 + sx * qs, iy(a_[1]) - j0 + sy * qs
                for p_ in ((dseg + 2) % 8, (dseg + 6) % 8):      # the line arrives going p_: its last nodes lie inside the own-copper bar, open to that direction only
                    K = int(CALX["ownkeep"] / (P * (1.41421356 if DX[p_] and DY[p_] else 1.0)) - 1e-9)
                    ok = (ta - DX[p_] * (K + 1) >= 0) & (ta - DX[p_] * (K + 1) < nx) & (te - DY[p_] * (K + 1) >= 0) & (te - DY[p_] * (K + 1) < ny) & (ta >= 0) & (ta < nx) & (te >= 0) & (te < ny)
                    ta_, te_ = ta[ok], te[ok]; free = foreign[k, te_, ta_] == 0
                    for m in range(1, K + 2): free &= foreign[k, te_ - DY[p_] * m, ta_ - DX[p_] * m] == 0
                    free &= blocked[k, te_ - DY[p_] * (K + 1), ta_ - DX[p_] * (K + 1)] == 0      # the lane is entered at its far end
                    ta_, te_ = ta_[free], te_[free]
                    for m in range(0, K + 1): app[k, te_ - DY[p_] * m, ta_ - DX[p_] * m] |= np.uint8(1 << p_)
                    goal[k, te_, ta_] |= np.uint16(1 << p_)
                    for a, e in zip(ta_.tolist(), te_.tolist()): teeT[(k, gx(a + i0), gy(e + j0))] = (pl, et, ek)
        if not starts or not (goal & 0x1FF).any(): return None
        gj, gi = np.nonzero((goal & 0x1FF).any(axis=0)); gxs = [int(gi.min()), int(gi.max())]; gys = [int(gj.min()), int(gj.max())]
        st = np.array(starts, np.int32).ravel(); out = np.zeros(400000, np.int32); cost = ctypes.c_float(0)
        hmin = float(min(lc)) * (0.45 if mate else 1.0)
        self.dbg = dict(blocked=blocked, viaok=viaok, goal=goal, starts=starts, i0=i0, j0=j0, mult=mult, viacost=viacost, app=app, lc=lc, hmin=hmin, gxs=gxs, gys=gys, nx=nx, ny=ny)
        t0 = time.time()
        n = LIB.search(nx, ny, np.ascontiguousarray(blocked.ravel()), np.ascontiguousarray(mult.ravel()), np.ascontiguousarray(viaok.ravel()), np.ascontiguousarray(viacost.ravel()),
                       np.ascontiguousarray(goal.ravel()), np.ascontiguousarray(app.ravel()), st, len(starts), np.array(lc, np.float32), P, 0.3, self.minrun, hmin, min(gxs), min(gys), max(gxs), max(gys),
                       60000000, out, len(out), ctypes.byref(cost))
        if n <= 0:
            if os.environ.get('SWQ_SAYN'): print('      search %s %s-%s: %s (%.0f s)' % (net, pa, pb, 'POPS LIMIT' if n == -2 else 'space exhausted, no way', time.time() - t0), flush=True)
            return None
        states = out[:n][::-1]
        nodes = []
        for s in states:
            cell = int(s) // 9; i = cell % nx; r = cell // nx; nodes.append((r // ny, gx(i + i0), gy(r % ny + j0)))
        runs, vias, cur = [], [], [nodes[0]]
        for a, c in zip(nodes, nodes[1:]):
            if a[0] != c[0]:
                runs.append(cur); vias.append((a[1], a[2])); cur = [c]
            else: cur.append(c)
        runs.append(cur)
        segs = []; run_of = []
        for ri, r in enumerate(runs):
            pl = [r[0][1:]]
            for q in r[1:]:
                if len(pl) >= 2:
                    (x1, y1), (x2, y2) = pl[-2], pl[-1]
                    if abs((x2 - x1) * (q[2] - y2) - (y2 - y1) * (q[1] - x2)) < 1e-9 and (x2 - x1) * (q[1] - x2) + (y2 - y1) * (q[2] - y2) > 0:
                        pl[-1] = q[1:]; continue
                pl.append(q[1:])
            if len(pl) > 1: segs.append((r[0][0], pl)); run_of.append(ri)
        # exact stubs to anchors that stand off the grid
        ex = {(q[0], q[1]): q[3] for q in sa + sb if q[3]}
        for end in (nodes[0], nodes[-1]):
            e = ex.get((end[1], end[2]))
            if e:
                dx, dy = end[1] - e[0], end[2] - e[1]; m = min(abs(dx), abs(dy))
                mid = (round(e[0] + math.copysign(m, dx), 6), round(e[1] + math.copysign(m, dy), 6))
                pts = [e] + ([mid] if m > 1e-6 and max(abs(dx), abs(dy)) - m > 1e-6 else []) + [(end[1], end[2])]
                if (end[1], end[2], end[0]) in self.taildir:      # s6z: a stub's open end: the searched line starts at the end itself (one line, no 0.03 mm piece)
                    for kk, pl_ in segs:
                        if kk != end[0]: continue
                        at = 0 if (abs(pl_[0][0] - end[1]) < 1e-9 and abs(pl_[0][1] - end[2]) < 1e-9) else -1 if (abs(pl_[-1][0] - end[1]) < 1e-9 and abs(pl_[-1][1] - end[2]) < 1e-9) else None
                        if at is None: continue
                        nb_ = pl_[1] if at == 0 else pl_[-2]
                        col = abs((end[1] - e[0]) * (nb_[1] - end[2]) - (end[2] - e[1]) * (nb_[0] - end[1])) < 1e-9
                        if col: pl_[at] = e
                        elif at == 0: pl_.insert(0, e)
                        else: pl_.append(e)
                        break
                    else: segs.append((end[0], pts))
                    continue
                segs.append((end[0], pts))
        skey = next(q[4] for q in sa if (q[0], q[1]) == (nodes[0][1], nodes[0][2]) and nodes[0][0] in q[2])
        gk = [q[4] for q in sb if (q[0], q[1]) == (nodes[-1][1], nodes[-1][2]) and nodes[-1][0] in q[2]]
        t_ = None if gk else (tee[nodes[-1]] if int(states[-1]) % 9 == 8 else teeT[nodes[-1]])
        flat = bool(t_) and int(states[-1]) % 9 != 8
        total = ec[skey] + len(vias) + (ec[gk[0]] if gk else t_[1])
        length = sum(math.dist(a, c) for _, pl in segs for a, c in zip(pl, pl[1:]))
        return dict(N=N, A=A, B=B, net=net, pa=pa, pb=pb, tag=tag + ((" T" if flat else " TEE") if t_ else ""), flat=flat, segs=segs, run_of=run_of, vias=vias, skey=skey, gkey=gk[0] if gk else None, tee=t_,
                    ends=((nodes[0][1], nodes[0][2], nodes[0][0]), (nodes[-1][1], nodes[-1][2], nodes[-1][0])), q=(nodes[-1][1], nodes[-1][2]), total=total, length=length, cost=cost.value, t=time.time() - t0)

    def commit(self, R):
        N, A, B, segs, vias = R["N"], R["A"], R["B"], R["segs"], R["vias"]
        chain = [R["skey"]] + [tuple(v) for v in vias] + ([R["gkey"]] if R["gkey"] is not None else []) + (["T%.2f,%.2f" % R["q"]] if R["flat"] else [])
        for a in chain: N["adj"].setdefault(a, set())
        for a, c in zip(chain, chain[1:]): N["adj"][a].add(c); N["adj"][c].add(a)
        for (k, pl), ri in zip(segs, R["run_of"]):
            if ri + 1 < len(chain): N["edge"][(k, tuple(pl[0]), tuple(pl[-1]))] = (chain[ri], chain[ri + 1])
        if R["tee"]:      # the line is cut at the via that lands on it
            pl_t, _, (u, w) = R["tee"]; q = R["q"]; tv = chain[-1]
            for i_, (a, c) in enumerate(zip(pl_t, pl_t[1:])):
                if abs((c[0] - a[0]) * (q[1] - a[1]) - (c[1] - a[1]) * (q[0] - a[0])) < 1e-7 and min(a[0], c[0]) - 1e-7 <= q[0] <= max(a[0], c[0]) + 1e-7 and min(a[1], c[1]) - 1e-7 <= q[1] <= max(a[1], c[1]) + 1e-7:
                    p1 = pl_t[:i_ + 1] + [q]; p2 = [q] + pl_t[i_ + 1:]
                    for lst in (N["tracks"], B["tracks"]):
                        for j_, (kk, pp) in enumerate(lst):
                            if pp is pl_t:
                                lst[j_:j_ + 1] = [(kk, p1), (kk, p2)]; kt = kk; break
                    N["edge"].pop((kt, tuple(pl_t[0]), tuple(pl_t[-1])), None)
                    N["edge"][(kt, tuple(p1[0]), tuple(p1[-1]))] = (u, tv); N["edge"][(kt, tuple(p2[0]), tuple(p2[-1]))] = (tv, w)
                    break
            N["adj"][u].discard(w); N["adj"][w].discard(u)
            for x in (u, w): N["adj"][x].add(tv); N["adj"][tv].add(x)
        for k, pl in segs:
            for a, c in zip(pl, pl[1:]): self.stamp_track(N, k, a, c, _cal.linew(N["name"]))
        for x, y in vias: self.stamp_via(N, x, y, 2 * VR)
        N["tracks"] += segs; N["vias"] += vias
        A["used"] = True
        tl = [t for t in A.get("tails", []) + B.get("tails", []) if (t[0], t[1], t[2]) not in R.get("ends", ())]
        if tl or "tails" in A: A["tails"] = tl
        A["pads"] += B["pads"]; A["vias"] += B["vias"] + [(x, y, 2 * VR) for x, y in vias]; A["names"] |= B["names"]; A["tracks"] += B["tracks"] + segs; N["comps"].remove(B)
        self.nvias = len(vias); self.total = R["total"]; self.last_len = R["length"]
        self.log.append("%s %s-%s%s: %.1f mm (%s), %d vias %s, most between parts %d%s, %.0f s" % (R["net"], R["pa"], R["pb"], R["tag"], R["length"], " ".join("%s %.1f" % (("F", "L3", "B")[k], sum(math.dist(a, c) for kk, pl in segs if kk == k for a, c in zip(pl, pl[1:]))) for k in range(3)),
                                                                                    len(vias), " ".join("(%.2f,%.2f)" % tuple(v) for v in vias), R["total"], " OVER" if R["total"] > 4 else "", R["t"]))

    def free(self, N, k, x, y):
        j, i = iy(y), ix(x)
        base = self.TM[k][j, i] if self.inner[j, i] else self.T[k][j, i]
        return not (base or (self.occT[k][j, i] & ~N["bit"]) or self.slot_mask(N)[k][j, i] or self.resT[k][j, i])

    def stub(self, net, pad, k, pts, via=True, exact=False, end=False, trust=False):
        """A drawn piece: a line on layer k from inside the pad through pts, a via at its end. Checked like a searched one."""
        N = self.nets[net]; c = self.comp_of(N, pad); bad = []
        for a, e in zip(pts, pts[1:]):
            n_ = max(1, int(round(max(abs(e[0] - a[0]), abs(e[1] - a[1])) / P)))
            assert abs(abs(e[0] - a[0]) - abs(e[1] - a[1])) < 1e-9 or min(abs(e[0] - a[0]), abs(e[1] - a[1])) < 1e-9, "not 45"
            for q in range(n_ + 1):
                x, y = a[0] + (e[0] - a[0]) * q / n_, a[1] + (e[1] - a[1]) * q / n_
                if not self.free(N, k, x, y) and not any(pad_geom(p, RL[k]) is not None and pad_geom(p, RL[k]).buffer(0.01).contains(Point(x, y)) for p in c["pads"] if RL[k] in p["layers"]): bad.append((round(x, 2), round(y, 2)))
        x, y = pts[-1]
        if via and exact:      # an off-grid via: measured against the real barrels, not the map
            near = [(round(v["x"], 3), round(v["y"], 3)) for v in self.b.vias if math.hypot(v["x"] - x, v["y"] - y) < (1.2999 if sh(v["net"]) != "GND" else 1.0)]
            near += [(vx, vy) for M in self.nets.values() for vx, vy in M["vias"] if math.hypot(vx - x, vy - y) < 1.2999]
            if near: bad.append(("via near", near))
        elif via and (self.V[iy(y), ix(x)] or self.Vd[iy(y), ix(x)] or (self.occV[iy(y), ix(x)] & ~N["bit"]) or self.resV[iy(y), ix(x)]): bad.append(("via", x, y))
        if via and any(not self.free(N, kk, x, y) for kk in range(3) if kk != k): bad.append(("via layer", x, y))
        seg = (k, [tuple(q) for q in pts])
        for a, e in zip(pts, pts[1:]): self.stamp_track(N, k, a, e, _cal.linew(N["name"]))
        N["tracks"].append(seg); c["tracks"].append(seg)
        if via:
            self.stamp_via(N, x, y, 0.6); N["vias"].append((x, y)); c["vias"].append((x, y, 0.6))
            vk = (gx(ix(x)), gy(iy(y)))      # the key a search gives this via (its grid node)
            N["adj"].setdefault(vk, set()).add(pad); N["adj"].setdefault(pad, set()).add(vk); N["edge"][(k, tuple(pts[0]), tuple(pts[-1]))] = (pad, vk)
        if end:      # an inner-layer escape from the via the first point stands on: its far end is where the net goes on
            vk = pad if end == "pad" else (gx(ix(pts[0][0])), gy(iy(pts[0][1])))      # "pad": the piece starts in the pad itself, no via
            c.setdefault("ends", []).append((pts[-1][0], pts[-1][1], k, vk)); N["edge"][(k, tuple(pts[0]), tuple(pts[-1]))] = (vk, vk)
        if trust: bad = []      # hand geometry off the grid, proven by the exact check (check.py), not by the maps
        self.log.append("%s %s stub to (%.2f, %.2f)%s" % (net, pad, x, y, " BLOCKED at %s" % bad[:4] if bad else ""))
        print(self.log[-1], flush=True)

    def halos(self, r=2.0, runway=2.5):
        """A terminal of an I2C net (pad, existing via, open end of a drawn escape) costs the other nets to pass near; the
        way straight on from an open end is held for its net."""
        self.halo = [np.zeros((NY, NX), np.uint64) for _ in RL]
        for N in self.nets.values():
            for c in N["comps"]:
                for p in c["pads"]:
                    for k, l in enumerate(RL):
                        if l in p["layers"] or p["pth"]: stamp_seg(self.halo[k], (p["x"], p["y"]), (p["x"], p["y"]), r, N["bit"])
                for x, y, d in c["vias"]:
                    for k in range(3): stamp_seg(self.halo[k], (x, y), (x, y), r, N["bit"])
                for x, y, k, vk in c.get("ends", ()):
                    stamp_seg(self.halo[k], (x, y), (x, y), r, N["bit"])
        for N in self.nets.values():
            for (k, a, e), _ in list(N["edge"].items()):
                for c in N["comps"]:
                    for x, y, kk, vk in c.get("ends", ()):
                        if kk == k and abs(e[0] - x) < 1e-6 and abs(e[1] - y) < 1e-6:
                            tr = [pl for kk2, pl in N["tracks"] if kk2 == k and abs(pl[-1][0] - x) < 1e-6 and abs(pl[-1][1] - y) < 1e-6][0]
                            dx, dy = tr[-1][0] - tr[-2][0], tr[-1][1] - tr[-2][1]; L = math.hypot(dx, dy)
                            stamp_seg(self.exitT[k], (x, y), (x + dx / L * runway, y + dy / L * runway), 0.2999, N["bit"])

    def fixed(self):
        """Call once the drawn pieces stand: what is on the maps now is never ripped up."""
        import copy
        self.fix = ([a.copy() for a in self.occT], self.occV.copy(), self.Vd.copy(), [a.copy() for a in self.own], [a.copy() for a in self.fol], self.folV.copy(),
                    copy.deepcopy({n: (N["comps"], N["tracks"], N["vias"], N["adj"], N["edge"]) for n, N in self.nets.items()}))

    def rip(self, net):
        """Take every searched line of a net off the plan again."""
        import copy
        N = self.nets[net]; bit = N["bit"]; nb = ~bit; f = self.fix
        for k in range(3):
            self.occT[k] = (self.occT[k] & nb) | (f[0][k] & bit); self.own[k] = (self.own[k] & nb) | (f[3][k] & bit); self.fol[k] = (self.fol[k] & nb) | (f[4][k] & bit)
        self.occV = (self.occV & nb) | (f[1] & bit); self.Vd = (self.Vd & nb) | (f[2] & bit); self.folV = (self.folV & nb) | (f[5] & bit)
        N["comps"], N["tracks"], N["vias"], N["adj"], N["edge"] = copy.deepcopy(f[6][net])

    def blockers(self, R):
        """Names of the nets whose searched lines a found way (soft search) runs into."""
        N = R["N"]; nb = ~N["bit"]; bits = np.uint64(0); f = self.fix
        for k, pl in R["segs"]:
            for a, c in zip(pl, pl[1:]):
                n_ = max(1, int(round(max(abs(c[0] - a[0]), abs(c[1] - a[1])) / P)))
                jj = np.array([iy(a[1] + (c[1] - a[1]) * q / n_) for q in range(n_ + 1)]); ii = np.array([ix(a[0] + (c[0] - a[0]) * q / n_) for q in range(n_ + 1)])
                bits |= np.bitwise_or.reduce((self.occT[k][jj, ii] & ~f[0][k][jj, ii]) & nb)
        for x, y in R["vias"]:
            j, i = iy(y), ix(x)
            bits |= ((self.occV[j, i] & ~f[1][j, i]) | (self.Vd[j, i] & ~f[2][j, i])) & nb
        return [n for n, M in self.nets.items() if int(bits) & int(M["bit"])]

    def conflicts(self, hinc=1.0):
        """Where a net's searched line lies within another net's searched line's clearance: {net: nets met}; the places
        are made dearer for everyone (history cost of a negotiated plan)."""
        f = self.fix; out = {}; marks = [np.zeros((NY, NX), bool) for _ in RL]; markV = np.zeros((NY, NX), bool)
        dyn = [self.occT[k] & ~f[0][k] for k in range(3)]; dynV = (self.occV & ~f[1]) | (self.Vd & ~f[2])
        for n, N in self.nets.items():
            nb = ~N["bit"]; bits = 0; fixt = {(k, tuple(map(tuple, pl))) for k, pl in f[6][n][1]}
            for k, pl in N["tracks"]:
                if (k, tuple(map(tuple, pl))) in fixt: continue
                for a, c in zip(pl, pl[1:]):
                    n_ = max(1, int(round(max(abs(c[0] - a[0]), abs(c[1] - a[1])) / P)))
                    jj = np.array([iy(a[1] + (c[1] - a[1]) * q / n_) for q in range(n_ + 1)]); ii = np.array([ix(a[0] + (c[0] - a[0]) * q / n_) for q in range(n_ + 1)])
                    hit = dyn[k][jj, ii] & nb
                    if hit.any():
                        bits |= int(np.bitwise_or.reduce(hit)); marks[k][jj[hit != 0], ii[hit != 0]] = True
            fv = {(round(v[0], 4), round(v[1], 4)) for v in f[6][n][2]}
            for x, y in N["vias"]:
                if (round(x, 4), round(y, 4)) in fv: continue
                j, i = iy(y), ix(x); hit = int(dynV[j, i] & nb)
                if hit: bits |= hit; markV[j, i] = True
            if bits: out[n] = [m for m, M in self.nets.items() if bits & int(M["bit"])]
        if hinc:
            if getattr(self, "hist", None) is None: self.hist = [np.zeros((NY, NX), np.float32) for _ in RL]; self.histV = np.zeros((NY, NX), np.float32)
            for k in range(3):
                if marks[k].any(): self.hist[k] += hinc * ndimage.binary_dilation(marks[k], iterations=8)
            if markV.any():
                m = ndimage.binary_dilation(markV, iterations=14); self.histV += hinc * m
                for k in range(3): self.hist[k] += 0.5 * hinc * m
        return out

    def snap(self):
        import copy
        return ([a.copy() for a in self.occT], self.occV.copy(), [a.copy() for a in self.own], [a.copy() for a in self.fol], self.folV.copy(), self.Vd.copy(),
                copy.deepcopy({n: (N["comps"], N["tracks"], N["vias"], N["adj"], N["edge"]) for n, N in self.nets.items()}), len(self.log))

    def restore(self, s):
        import copy
        self.occT, self.occV, self.own, self.fol, self.folV, self.Vd = [a.copy() for a in s[0]], s[1].copy(), [a.copy() for a in s[2]], [a.copy() for a in s[3]], s[4].copy(), s[5].copy()
        for n, (c, t, v, ad, ed) in copy.deepcopy(s[6]).items():
            self.nets[n]["comps"], self.nets[n]["tracks"], self.nets[n]["vias"], self.nets[n]["adj"], self.nets[n]["edge"] = c, t, v, ad, ed
        # comps hold the same track lists as the net (cut in place by a tee): deepcopy of the tuple keeps that sharing

    def gnd_vias(self, min_run=20.0, reach=3.0):
        """A ground via within reach of each layer change at the end of a B.Cu run longer than min_run, where one fits
        (stage 6 review A2, m2: B.Cu lies against the L5 power pours, so the return current changes plane there)."""
        occ_any = self.occV != 0
        for k in range(3): occ_any = occ_any | (self.occT[k] != 0)
        self.gnd = []; self.gnd_none = []
        R = int(round(reach / P))
        for n, N in self.nets.items():
            vs = {(round(v[0], 4), round(v[1], 4)) for v in N["vias"]} | {(gx(ix(v[0])), gy(iy(v[1]))) for c in N["comps"] for v in c["vias"]}
            for k, pl in N["tracks"]:
                if k != 2 or sum(math.dist(a, c) for a, c in zip(pl, pl[1:])) < min_run: continue
                for end in (pl[0], pl[-1]):
                    e = (round(end[0], 4), round(end[1], 4))
                    if e not in vs: continue
                    if any(math.dist(e, g) <= reach for g in self.gnd): continue
                    j, i = iy(e[1]), ix(e[0])
                    ok = ~(self.V[j - R:j + R + 1, i - R:i + R + 1] | (self.Vd[j - R:j + R + 1, i - R:i + R + 1] != 0) | occ_any[j - R:j + R + 1, i - R:i + R + 1] | self.resV[j - R:j + R + 1, i - R:i + R + 1])
                    for kk in range(3): ok &= ~(self.T[kk][j - R:j + R + 1, i - R:i + R + 1] | self.resT[kk][j - R:j + R + 1, i - R:i + R + 1])
                    jj, ii = np.nonzero(ok)
                    d = np.hypot(jj - R, ii - R) * P
                    m = (d <= reach) & (d >= 0.9)
                    if not m.any():
                        self.gnd_none.append((n, e)); continue
                    q = np.argmin(np.where(m, d, 99)); g = (gx(i - R + int(ii[q])), gy(j - R + int(jj[q])))
                    self.gnd.append(g); stamp_seg(self.Vd, g, g, 0.3 + WEB, np.uint64(1 << 31)); stamp_seg(occ_any, g, g, 0.3 + 0.3 + 0.21)
        self.log.append("ground vias at the ends of long B.Cu runs: %d laid, %d ends with no place within %.0f mm %s" % (len(self.gnd), len(self.gnd_none), reach, self.gnd_none))
        print(self.log[-1], flush=True)

    def save(self, path):
        json.dump({**({"_gnd": dict(tracks=[], vias=self.gnd, open=[])} if getattr(self, "gnd", None) else {}), **{n: dict(tracks=N["tracks"], vias=N["vias"], open=[sorted(c["names"]) for c in N["comps"]] if len(N["comps"]) > 1 else []) for n, N in self.nets.items()}}, open(path, "w"))
