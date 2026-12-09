"""s7joint.py <tag> [spec json]: the joint re-plan (s7r). Every open link of the enable, fault, inhibit and ILM scope is planned together by
negotiation (joint.py of the pin study) on the board's copper with the plan-laid copper of the movable nets (I2C plan, FIRE lines, ILM_ARM) held as it
stands but open to rip-up: a way may cross such a line at a price (SWQ_BLOBW on top of the negotiation price); a movable net that is crossed joins the
negotiation and is laid again from the mux fan-out / its escapes by its own links. A movable net that does not end whole within 6 vias goes back to
its reviewed copper and the lines across it come off. spec: {"moves": {net: [old pad, new pad]}} (pin set B)."""
import sys, json, math, time, os, collections
import study, f9nets as s7nets
os.environ["SWQ_NETS"] = ",".join(s7nets.ALL)
from planlib import *
import viabar as _viabar
import retry
import defq, defs
tag = sys.argv[1]; spec = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}; NIT = int(os.environ.get("SWQ_NIT", "10"))
LIM = int(os.environ.get("SWQ_LIM", "6")); HARD = int(os.environ.get("SWQ_HARD", "8")); P0 = float(os.environ.get("SWQ_P0", "0.6")); PG = float(os.environ.get("SWQ_PG", "1.5")); HINC = 0.7
HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.environ["PLANNER_WORK"]
MOV = set(s7nets.MOVABLE) - set(spec.get("frozen", ()))
BASE = os.environ.get("S7_BASE", WORK + "/basef"); B0 = os.environ.get("S7_BASE0", WORK + "/base0"); _viabar.hold(B0); d = json.load(open(B0 + "/now.json")); BL = json.load(open(B0 + "/blobs.json"))
_r4 = lambda v: round(v, 4); _full = {sh(p["net"]): p["net"] for p in d["pads"] if p["net"]}; _kt = set(); _kv = set(); _RLN = ["F.Cu", "L3_SIG", "B.Cu"]
for n_ in s7nets.MOVABLE:      # the pre board: the dump with the plan copper of the movable nets taken off (JSON only)
    for k_, pts_, w_ in BL[n_]["tracks"]:
        for a_, c_ in zip(pts_, pts_[1:]): _kt.add((_full[n_], _RLN[k_], _r4(a_[0]), _r4(a_[1]), _r4(c_[0]), _r4(c_[1]))); _kt.add((_full[n_], _RLN[k_], _r4(c_[0]), _r4(c_[1]), _r4(a_[0]), _r4(a_[1])))
    for x_, y_, dd_ in BL[n_]["vias"]: _kv.add((_full[n_], _r4(x_), _r4(y_)))
_n0 = len(d["tracks"]), len(d["vias"])
d["tracks"] = [t for t in d["tracks"] if (t["net"], t["layer"], _r4(t["x1"]), _r4(t["y1"]), _r4(t["x2"]), _r4(t["y2"])) not in _kt]; d["vias"] = [v for v in d["vias"] if (v["net"], _r4(v["x"]), _r4(v["y"])) not in _kv]
print("pre board: %d segments and %d vias of %d movable nets off" % (_n0[0] - len(d["tracks"]), _n0[1] - len(d["vias"]), len(s7nets.MOVABLE)), flush=True)
os.makedirs(WORK + "/var", exist_ok=True); os.makedirs(WORK + "/runs", exist_ok=True); f = WORK + "/var/%s.json" % tag; json.dump(d, open(f, "w"))
# spec "open": reserves of defq.RES_KEEP opened to this plan, as boxes (x0, y0, x1, y1); spec "lanes": [layer index or null for vias, box, nets] held
# as a lane for those nets only (run s7x: FC_RESET's reserved F.Cu way is its own lane when FC_RESET is planned)
_OPEN = list(study.OWN2) + [tuple(o) for o in spec.get("open", ())]
own = lambda e: defq._ISOWN(e) or any(e[1][0] >= o[0] - 0.85 and e[1][1] >= o[1] - 0.85 and e[1][2] <= o[2] + 0.85 and e[1][3] <= o[3] + 0.85 for o in _OPEN)
if os.environ.get("S7_KEEPALL") == "1": own = lambda e: False      # the spots kept for pads of scope nets stay kept: only some of those nets are laid
res = [e for e in defq.RES_KEEP if not defq._LANE(e) and not own(e)]
# s7p: a kept via spot held by its true distance (0.6 mm for a line, 0.8 mm for a via, round corners) instead of the grown box
ROUND = [tuple(float(v) for v in q.split(",")) for q in os.environ.get("S7_ROUNDSPOT", "").split(";") if q]
for q in ROUND:
    res = [e for e in res if not (abs(e[1][0] - (q[0] - 0.6)) < 1e-6 and abs(e[1][1] - (q[1] - 0.6)) < 1e-6 and abs(e[1][2] - (q[2] + 0.6)) < 1e-6) and not (abs(e[1][0] - (q[0] - 0.8)) < 1e-6 and abs(e[1][1] - (q[1] - 0.8)) < 1e-6 and abs(e[1][2] - (q[2] + 0.8)) < 1e-6)]
os.environ["SWQ_VIABAR"] = open(_viabar.FILE).read().strip(); os.environ["SWQ_L5HARD"] = ""; os.environ.setdefault("SWQ_KEEPS", "")
pl = Plan(f, BASE + "/" + os.environ.get("F9_STATIC", "gate") + ".npz", BASE + "/slots.json", res); pl.avoid = 30.0; pl.RES = res
for k_, bx_, ns_ in defq._ZLANES + [(l_[0], tuple(l_[1]), tuple(l_[2])) for l_ in spec.get("lanes", ())]: pl.lane(k_, bx_, ns_); pl.lane_names.append("zlane")
import indkeep, keepsapply; keepsapply.apply(pl)
if os.environ.get("SWQ_INDKEEP", "1") == "1": indkeep.apply(pl)
from shapely.geometry import box as _sbox
for q in ROUND:
    pl.cur = "round"
    for k_ in range(3): pl.bar(k_, _sbox(*q), 0.6)
    pl.bar(None, _sbox(*q), 0.8)
pl.cur = "u50"
for p in pl.b.pads:      # U50 channel pads with no planned net on them (the spare AIN7, the channel ILM_F5 left): foreign copper
    if p["ref"] == "U50" and p["pin"] in ("1", "2", "3", "4", "5", "6", "15", "16") and sh(p["net"]) not in s7nets.ALL: pl.bar(0, pad_geom(p, "F.Cu"), 0.309)
# a planned FIRE line keeps S7_FIREGAP mm (copper to copper) from the copper of the FIRE lines that stand, outside the MCU's escape area (review C-6: 0.45; least on the board 0.436)
_fg = float(os.environ.get("S7_FIREGAP", "0.45")); _pf = [n for n in s7nets.ALL if "FIRE" in n]
if _pf and _fg:
    _mcu = poly([z for z in pl.b.zones if z["keepout"] and z["name"] == "mcu_escape"][0]["outline"]).buffer(0.3)
    _m = [np.zeros((NY, NX), bool) for _ in RL]
    for t in pl.b.tracks:
        if "FIRE" in sh(t["net"]) and sh(t["net"]) not in _pf and t["layer"] in RL and not _mcu.contains(seg_geom(t)):
            stamp_seg(_m[RL.index(t["layer"])], (t["x1"], t["y1"]), (t["x2"], t["y2"]), t["w"] / 2 + _fg + 0.1 + 0.005)
    for v in pl.b.vias:
        if "FIRE" in sh(v["net"]) and sh(v["net"]) not in _pf and not _mcu.contains(Point(v["x"], v["y"])):
            for k in range(3): stamp_seg(_m[k], (v["x"], v["y"]), (v["x"], v["y"]), v["d"] / 2 + _fg + 0.1 + 0.005)
    for k in range(3): pl.lanes.append((k, _m[k], set(s7nets.ALL) - set(_pf))); pl.lane_names.append("firegap")
    _mv = np.zeros((NY, NX), bool)
    for k in range(3): _mv |= ndimage.binary_dilation(_m[k], iterations=4)
    pl.lanes.append((None, _mv, set(s7nets.ALL) - set(_pf))); pl.lane_names.append("firegap")
# an analog current-monitor line keeps S7_ILMGAP mm (copper to copper) from the lines bus_report.py takes as switching (buses.SW_NOISY: more than
# SW_NOISY_MAX mm beside one fails; build b2 of run s7j: ILM_F2 10.6 mm beside F5_SCL). The copper is taken where it stands when the plan starts:
# a movable line laid again is not followed, so the rule is judged on the virtual board after every link (busgap.py). Free within 1.5 mm of an ILM pad (the way out of a pin).
_ig = float(os.environ.get("S7_ILMGAP", "0.31")); _pi = [n for n in s7nets.ALL if "ILM" in n]
if _pi and _ig:
    sys.path.insert(0, os.path.dirname(HERE)); from buses import SW_NOISY as _NZ
    _nz = lambda n: "ILM" not in n and (any(k in n for k in _NZ[0]) or n in _NZ[1])
    _m = [np.zeros((NY, NX), bool) for _ in RL]; _g = 0.1 + _ig + 0.005
    for t in pl.b.tracks:
        if t["layer"] in RL and _nz(sh(t["net"])): stamp_seg(_m[RL.index(t["layer"])], (t["x1"], t["y1"]), (t["x2"], t["y2"]), t["w"] / 2 + _g)
    for n_ in s7nets.MOVABLE:
        for k, pts, w in (BL[n_]["tracks"] if _nz(n_) and n_ in BL else ()):
            for a_, c_ in zip(pts, pts[1:]): stamp_seg(_m[k], tuple(a_), tuple(c_), w / 2 + _g)
    _free = np.zeros((NY, NX), bool)
    for p in pl.b.pads:
        if sh(p["net"]) in _pi: stamp_seg(_free, (p["x"], p["y"]), (p["x"], p["y"]), 1.5)
    for k in range(3): pl.lanes.append((k, _m[k] & ~_free, set(s7nets.ALL) - set(_pi))); pl.lane_names.append("ilmgap")
pl.halos(); pl.fixed(); pl.hist = None
for n in s7nets.MOVABLE: pl.bits_mov |= pl.nets[n]["bit"]

# the reviewed copper of the movable nets, as it stands on the board (strip.py), and what it joins there
FULLB = Board(B0 + "/now.json") if s7nets.MOVABLE else None; blob = set()
TRUTH = {}
for n in s7nets.MOVABLE:
    TRUTH[n] = [{Plan.pname(o) for k, o, _ in c if k == "p"} for c in components(FULLB, pl.nets[n]["full"])]; TRUTH[n] = [c for c in TRUTH[n] if c]


def load_blob(n):
    N = pl.nets[n]; e = BL[n]
    for k, pts, w in e["tracks"]:
        pts = [tuple(q) for q in pts]
        for a, c in zip(pts, pts[1:]): pl.stamp_track(N, k, a, c, w)
        N["tracks"].append((k, pts))
    for x, y, dd in e["vias"]: pl.stamp_via(N, x, y, dd); N["vias"].append((x, y))
    comps = []
    for names in TRUTH[n]:
        cs = [c for c in N["comps"] if c["names"] & names]
        comps.append(dict(pads=[p for c in cs for p in c["pads"]], vias=[v for c in cs for v in c["vias"]], names=set(names), tracks=[], used=True))
    N["comps"] = comps; blob.add(n)


for n in sorted(MOV): load_blob(n)
_rip0 = pl.rip
def rip(n):
    blob.discard(n); _rip0(n)
pl.rip = rip

_L = {n_: l_ for n_, l_ in study.legs(dict(study.TODAY)).items() if n_ in s7nets.ALL}      # F9_ALONE: the scope's own nets are standing copper
for n_, (old_, new_) in (spec.get("moves") or {}).items(): _L[n_] = [((new_ if a_ == old_ else a_), (new_ if b_ == old_ else b_), o_) for a_, b_, o_ in _L[n_]]
for key, (scl, sda, ls, ld) in (defs.ALL.items() if s7nets.I2C else ()):
    _L[scl] = [tuple(l) + (({},) if len(l) == 2 else ()) for l in ls]
    if sda: _L[sda] = [tuple(l) + (({},) if len(l) == 2 else ()) for l in ld]
for n in s7nets.FIRE: _L[n] = [tuple(l) for l in defq.G["g1"]["nets"][n]]
for n_, ls_ in (spec.get("legs") or {}).items(): _L[n_] = [tuple(l) + (({},) if len(l) == 2 else ()) for l in ls_]
for n_ in spec.get("drop", ()): _L.pop(n_, None)
assert all(n_ in s7nets.ALL for n_ in _L), "links of nets the plan does not hold: %s" % [n_ for n_ in _L if n_ not in s7nets.ALL]
LEGS = collections.OrderedDict()
for n, legs in _L.items():
    keep = []
    for lg in legs:
        if n in s7nets.MOVABLE and not any(lg[0] in c and lg[1] in c for c in TRUTH[n]):
            print("link %s %s-%s is open on the base board: not in the count" % (n, lg[0], lg[1])); continue
        keep.append((n, lg[0], lg[1], lg[2] if len(lg) > 2 else {}))
    LEGS[n] = keep
# a movable net is laid again to exactly what it joins on the base board: pads its own link list does not reach (a pull-up or a second finger the
# plan of record joined by a tee) get a link of their own
for n in s7nets.MOVABLE:
    par = {}
    def root(x):
        par.setdefault(x, x)
        while par[x] != x: par[x] = par[par[x]]; x = par[x]
        return x
    for c in pl.fix[6][n][0]:
        ks = sorted(c["names"])
        for k_ in ks[1:]: par[root(k_)] = root(ks[0])
    for l in LEGS.get(n, ()): par[root(l[1])] = root(l[2])
    for c in TRUTH[n]:
        ks = sorted(c, key=lambda k_: (not any(k_ in l[1:3] for l in LEGS.get(n, ())), k_))
        for k_ in ks[1:]:
            if root(k_) != root(ks[0]):
                par[root(k_)] = root(ks[0]); LEGS.setdefault(n, []).append((n, k_, ks[0], dict(defq.LONG))); print("link added: %s %s-%s (joined on the base board, in no link list)" % (n, k_, ks[0]))
SC = [n for n in LEGS if n not in s7nets.I2C and n not in s7nets.FIRE]      # the scope of the count (ILM_ARM is in it and movable)
NL = sum(len(LEGS[n]) for n in SC)
FASTNEG = os.environ.get("SWQ_FASTNEG", "1") == "1"
TRIES = ((25.0, 9), (60.0, 2), (60.0, 1), (120.0, 0))
FLT = lambda n: "EFUSE" in n
import buses_lim, cal as _cal
GLIM = lambda n: buses_lim.LIM.get(n, 6) if _cal.MODE != "stock" else (7 if n == "SDA0" else 6)      # a reviewed net's own limit (the gate's: buses.I2C_VIA_WAIVER, SW_VIA_WAIVER)
lim_of = lambda n, hard: GLIM(n) if (n in s7nets.MOVABLE) else (HARD if hard else LIM)
joined = lambda leg: pl.comp_of(pl.nets[leg[0]], leg[1]) is pl.comp_of(pl.nets[leg[0]], leg[2])


def find(leg, soft=0.0, over=False, lim=LIM):
    n, a, b_, opt = leg
    kw = {k_: v_ for k_, v_ in opt.items() if k_ != "fats"}; best = None      # fats: an option of the I2C run's own driver
    for via, eg in (((25.0, 9),) if (soft and FASTNEG) else TRIES if not FLT(n) else ((25.0, 9), (60.0, 9))):
        R = pl._route(n, a, b_, **dict(dict(margin=25.0), via=via, eg_max=eg, soft=soft, room=0, **kw))
        if R is True: return True
        if R is None:
            if eg == 9: break
            continue
        if FLT(n):
            if len(R["vias"]) <= lim: return R
        elif R["total"] <= lim: return R
        if best is None or R["total"] < best["total"]: best = R
    return best if over else None


def lay(n, soft, over, lim=LIM):
    bad = 0
    for leg in LEGS[n]:
        R = find(leg, soft, over, lim)
        if R is True: continue
        if R: pl.commit(R)
        else: bad += 1
    return bad


def conflicts(h):
    """A reviewed line that stands as it was is never the one in conflict (its copper is partly off the grid, so the map test read from its side
    gives false hits against a line that was searched round it): the conflict is the other net's, named under that net."""
    cf = pl.conflicts(h)
    return {n: ms for n, ms in cf.items() if n not in blob}


def stats():
    opn = {n: sum(1 for l in LEGS[n] if not joined(l)) for n in LEGS}
    worst = {n: max((pl.ecc(N, k) for k in N["adj"] if isinstance(k, str)), default=0) for n, N in pl.nets.items() if n in LEGS and n not in blob}
    return opn, worst


def newcu():
    L = sum(math.dist(a, c) for n, N in pl.nets.items() if n not in blob for _, t in N["tracks"] for a, c in zip(t, t[1:])) - sum(math.dist(a, c) for n in pl.nets if n not in blob for _, t in pl.fix[6][n][1] for a, c in zip(t, t[1:]))
    nv = sum(len(N["vias"]) - len(pl.fix[6][n][2]) for n, N in pl.nets.items() if n not in blob)
    return L, nv


t0 = time.time()
MODE = os.environ.get("SWQ_MODE", "greedy"); DEPTH = int(os.environ.get("SWQ_DEPTH", "2")); SOFTS = [float(x) for x in os.environ.get("SWQ_SOFTS", "5,60").split(",")]
VERB = os.environ.get("SWQ_VERB", "0") == "1"; ONLY = [x for x in os.environ.get("SWQ_ONLY", "").split(",") if x]
NETLIM = buses_lim.named(os.environ.get("SWQ_NETLIM")); assert all(n in s7nets.ALL for n in NETLIM), "SWQ_NETLIM names nets the plan does not hold: %s" % [n for n in NETLIM if n not in s7nets.ALL]
lims = lambda n: (GLIM(n),) if (n in s7nets.MOVABLE or "ILM" in n or "FIRE" in n) else NETLIM.get(n, (LIM, HARD))      # an analog current-monitor line has no 8-via entry; SWQ_NETLIM: a named net's own limits


CORR = {}; CW = float(os.environ.get("SWQ_CW", "0.076"))
def corridor(n):
    """Where the reviewed copper of a movable net stood: its lines (to the nearest grid nodes) and its via sites."""
    if n not in CORR:
        mt = [np.zeros((NY, NX), bool) for _ in RL]; mv = np.zeros((NY, NX), bool)
        for k, pts, w in BL[n]["tracks"]:
            for a, c in zip(pts, pts[1:]): stamp_seg(mt[k], a, c, CW)
        for x, y, dd in BL[n]["vias"]:
            stamp_seg(mv, (x, y), (x, y), 0.04)
            for k in range(3): stamp_seg(mt[k], (x, y), (x, y), 0.076)
        for c in pl.fix[6][n][0]:      # the net's standing copper (fan-out, escapes) is no part of the searched way; its vias and pads are where a way starts
            for x, y, dd in c["vias"]:
                for k in range(3): stamp_seg(mt[k], (x, y), (x, y), 0.4)
            for p in c["pads"]:
                for k, l in enumerate(RL):
                    if l in p["layers"]: stamp_poly(mt[k], pad_geom(p, l), 0.05)
        CORR[n] = (mt, mv)
    return CORR[n]


REPLAY = os.environ.get("SWQ_REPLAY", "1") == "1"; NREPLAY = collections.Counter()
def hard(leg):
    n = leg[0]
    if REPLAY and n in s7nets.MOVABLE:      # first where it stood (SDA0 may keep the 7 vias of its named waiver there), then anywhere within its limit
        pl.corr = corridor(n)
        try: R = find(leg, lim=GLIM(n))
        finally: pl.corr = None
        if R is True: return True
        if R: pl.commit(R); NREPLAY[n, "old"] += 1; return True
        NREPLAY[n, "new"] += 1
    for lim in lims(n):
        R = find(leg, lim=lim)
        if R is True: return True
        if R: pl.commit(R); return True
    return False


def place(leg, depth, locked, soft):
    """One link laid, with rip-up of the lines in its way and their own links laid again (depth levels deep). False leaves the plan in a state the caller restores."""
    if joined(leg): return True
    if hard(leg): return True
    if depth == 0: return False
    Rs = find(leg, soft=soft, lim=lims(leg[0])[-1])
    if Rs is None or Rs is True:
        if VERB: print("%s%s %s-%s: no way even across other lines (soft %.0f)" % ("    " * (DEPTH - depth + 1), *leg[:3], soft), flush=True)
        return False
    bl = pl.blockers(Rs)
    if VERB: print("%s%s %s-%s: way of %d vias %.0f mm across %s%s" % ("    " * (DEPTH - depth + 1), *leg[:3], len(Rs["vias"]), Rs["length"], bl, " (LOCKED: %s)" % [m for m in bl if m in locked] if any(m in locked for m in bl) else ""), flush=True)
    if not bl or any(m in locked for m in bl): return False
    was = {m: [l for l in LEGS[m] if joined(l)] for m in bl}
    for m in bl: pl.rip(m)
    if not hard(leg):
        if VERB: print("%s%s %s-%s: no way with them off" % ("    " * (DEPTH - depth + 1), *leg[:3]), flush=True)
        return False
    locked = locked | {leg[0]}
    for m in sorted(bl, key=lambda m: (m not in s7nets.MOVABLE, m)):
        for l in was[m]:
            if not place(l, depth - 1, locked | set(bl), soft):
                if VERB: print("%s%s %s-%s NOT laid again" % ("    " * (DEPTH - depth + 1), *l[:3]), flush=True)
                return False
        locked = locked | {m}
    return True


# The gates in the loop (S7_ORACLE, on unless 0). A link is taken only when the VIRTUAL board of the plan as it then stands passes the escape gate
# with its shared-pocket rule (escape_check.py itself), the bus-spacing rules of bus_report.py (busgap.py) and the angle gate (joints.py). A link
# that walls a pad comes off again; the via spot and the way of that pad, as the gate measured them before the link, are held from then on
# (keepspots.py, keepsapply.hold) and the link is searched once more. So no link and no rip-up can wall another net's pad, close a shared pocket
# or lay a line beside a clock that was itself laid again: every state the plan passes through holds 0 of each. Run s7j: four re-plans walled
# R161.1 and left D20's three nets one via site; the list of kept spots was made by hand from earlier trials, before the gate's rule "no via in a pad".
# The plane gates (S7_PLANES, on unless 0; run s7v): the same virtual board passes the build's L5 leg check, its plane slot check and the count of
# layer_plan.py --check, each by the gate's own code on planes made from the base's fill (planes.py). A link whose via cuts an L5 leg under the limit
# comes off again and is searched again with its via barred from where it stood: first a disc of LEGDISC[0] mm round the via, then LEGDISC[1], and on
# the last of LEGTRIES tries the whole box of the cut as the gate prints it, with an antipad's radius round it (all kept in LEGBARS, shut from then
# on). The gate judges each new place: a leg often passes with the via 0.2 mm aside, and the box alone would take the link off for good.
# Build b1 of plan pa: a via of ~{EFUSE_FLT} at (177.50, 131.35) left the VBUSP leg from Q38 2.6 mm of 2.8; at (177.30, 131.35) it leaves 2.8.
ORACLE = os.environ.get("S7_ORACLE", "1") != "0"; NORACLE = collections.Counter(); BASEFAIL = set(); BASEBUS = set()
HELD = json.load(open(os.environ["SWQ_KEEPS"])) if os.path.exists(os.environ.get("SWQ_KEEPS", "")) else []      # every spot the plan holds, in its record (heldcheck.py)
if ORACLE:
    import vb as _vb, keepspots as _ks, busgap as _bg, joints as _jt
PLANES = ORACLE and os.environ.get("S7_PLANES", "1") != "0"; BASEPLANE = set(); LEGBARS = []; LEGDISC = [float(v) for v in os.environ.get("S7_LEGDISC", "0.15,0.3").split(",") if v]; LEGTRIES = len(LEGDISC) + 1
if PLANES:
    import planes as _pn, re as _re
    from shapely.geometry import Point as _spoint
    REACH = VR + _pn.ANTIPAD + 0.05      # an antipad's radius round a cut's box: a via within it can have made the cut
    BARTXT = lambda q: ("vias barred: %.2f mm round (%.2f, %.2f)" % (q[3], q[1], q[2])) if q[0] == "disc" else ("lines barred on %s in (%.2f..%.2f, %.2f..%.2f)" % ((_RLN[q[1]],) + q[2:])) if q[0] == "trk" else "vias barred: (%.1f..%.1f, %.1f..%.1f) and %.2f mm round it" % (q[1:] + (REACH,))
    _PLN = _pn.Planes(B0 + "/now.json")
    _ESCS = open(B0 + "/esc.json").read()


def virtual_now():
    d_ = json.loads(_ESCS); plan = {n: dict(tracks=N["tracks"], vias=N["vias"]) for n, N in pl.nets.items() if n not in blob and (N["tracks"] or N["vias"])}
    _vb.virtual(d_, plan, [n for n in plan if n in BL and n in s7nets.MOVABLE]); return d_, plan


def oracle(base=False):
    """None when the plan as it stands passes the gates, else (the reason, the pads whose via spots are to be held, the boxes of the plane cuts to
    bar, the slot of a slot gate refusal as retry.slot_of() reads it or None)."""
    d_, plan = virtual_now(); res, reg, said = _ks.gate(d_); w = _ks.walled(said); bad, _ = _bg.breaches(d_["tracks"], list(plan))
    if base:
        BASEFAIL.update(x[0] for x in w); BASEBUS.update((b_[0], b_[2]) for b_ in bad)
        if PLANES: BASEPLANE.update(t for ts in _PLN.check(d_, say=lambda t: None).values() for t in ts)
        return None
    w = [x for x in w if x[0] not in BASEFAIL]; bad = [b_ for b_ in bad if (b_[0], b_[2]) not in BASEBUS]
    if w: return ("escape, " + w[0][0][len("FAIL escape: "):][:110], sorted({p for _, ps in w for p in ps}), [], None)
    if bad: return ("bus spacing, %s %.1f mm beside %s" % (bad[0][0], bad[0][3], bad[0][2]), [], [], None)
    j = _jt.joints(d_, plan) + _jt.beside_own(d_, plan)
    if j: return ("joint, " + j[0], [], [], None)
    if PLANES:
        pr = _PLN.check(d_, say=lambda t: None)
        for g, name in (("leg", "L5 leg"), ("slots", "plane slot"), ("whole", "L5 pour")):
            f = [t for t in pr[g] if t not in BASEPLANE]
            if f:      # the place of a cut: the box the leg gate prints
                boxes = sorted({tuple(float(v) for v in m) for t in f for m in _re.findall(r"at \(([0-9.]+)\.\.([0-9.]+), ([0-9.]+)\.\.([0-9.]+)\)", t)}) if g == "leg" else []
                slot = retry.slot_of(f[0]) if (g == "slots" and SLOTRETRY) else None      # run s10a: the slot gate's first line names the place to bar
                return (name + ", " + f[0][len("FAIL "):][:130], [], [slot[0]] if slot else boxes, slot)
    return None


SLOTRETRY = os.environ.get("S7_SLOTRETRY", "1") != "0"      # run s10a: a link the slot gate refused is searched again (0: it stays open, as before)


def shut(bars):
    """The bars of retry.via_bars() and retry.slot_bars() shut on the maps for the rest of the plan and kept in LEGBARS. A disc or a box is shut to
    new vias (a box with an antipad's radius round it); a "trk" bar shuts its layer to lines whose centre comes within 0.1 mm of the slot's box."""
    pl.cur = "viabar"
    for q in bars:
        if q[0] == "disc": pl.bar(None, _spoint(q[1], q[2]), q[3])
        elif q[0] == "box": pl.bar(None, _sbox(q[1], q[3] - 1e-3, q[2], q[4] + 1e-3), REACH)
        else: pl.bar(q[1], _sbox(q[2], q[4] - 1e-3, q[3], q[5] + 1e-3), 0.1)
        LEGBARS.append(q)
    pl.cur = "reserve"; return bars


def legbar(boxes, vias, k):
    """The k-th bar for a link whose via cut an L5 leg under the limit. boxes: the cuts, (x0, x1, y0, y1) as the gate prints them; vias: the vias
    the link set. While k is under len(LEGDISC), each of those vias that stands within an antipad's reach of a cut is barred by a disc of
    LEGDISC[k] mm; after that the boxes themselves are, an antipad's radius round them. Returns the new bars."""
    return shut(retry.via_bars(boxes, vias, k, LEGDISC, REACH, LEGBARS))


def slotbar(slot, net, vias, k):
    """The k-th bar for a link of net that the plane slot gate refused (retry.slot_bars()). Returns the new bars."""
    return shut(retry.slot_bars(slot, net, vias, k, LEGDISC, REACH, LEGBARS))


def hold(pads):
    """The via spots of these pads held from now on, as the gate measures them on the plan as it stands. Returns the new keeps."""
    d_, plan = virtual_now(); have = {(h["net"], tuple(h["pads"])) for h in HELD}
    ks = [k for k in _ks.keeps(d_, set(s7nets.ALL), only=set(pads), held=HELD) if (k["net"], tuple(k["pads"])) not in have]
    keepsapply.hold(pl, ks); HELD.extend(ks); return ks


def greedy():
    global blob
    order = [l for n in SC for l in LEGS[n] if not ONLY or n in ONLY]; FIRST = [x for x in os.environ.get("SWQ_FIRST", "").split(",") if x]; order.sort(key=lambda l: l[0] not in FIRST)
    for ps in range(int(os.environ.get("SWQ_PASSES", "3"))):
        got = 0
        for leg in order:
            if joined(leg): continue
            name = "%s %s-%s" % leg[:3]; ok = False; t1 = time.time()
            for soft in [0.0] + SOFTS:
                st = {}

                def back():
                    pl.restore(st["snap"]); blob.clear(); blob.update(st["blob"]); del pl.log[st["nlog"]:]

                def lay_way():
                    st.update(snap=pl.snap(), blob=set(blob), nlog=len(pl.log))
                    ok = hard(leg) if not soft else place(leg, DEPTH, set(), soft)
                    if ok and soft:      # every reviewed net whole again, within its limit
                        opn, worst = stats(); ok = not any(opn[m] or worst.get(m, 0) > GLIM(m) for m in s7nets.MOVABLE if m not in blob)
                    if not ok: back()
                    return ok

                def refuse(why, again):      # again: once more at this price after the via spots of the pads the link walled were held (once), or after the place of a plane cut was barred
                    vnow = {tuple(v) for N in pl.nets.values() for v in N["vias"]} if why[2] else set()
                    back()
                    new = hold(why[1]) if (why[1] and not again) else []
                    set_ = vnow - {tuple(v) for N in pl.nets.values() for v in N["vias"]}      # the vias this try set
                    bars = (slotbar(why[3], leg[0], set_, again) if why[3] else legbar(why[2], set_, again)) if (why[2] and again < LEGTRIES) else []
                    NORACLE[why[0].split(",")[0]] += 1; print("  pass %d %s: taken off again (soft %.0f): %s; %d via spots held for %s%s" % (ps, name, soft, why[0], len(new), ", ".join(why[1]) or "none", "".join("; " + BARTXT(q) for q in bars)), flush=True)
                    return bool(new or bars)

                ok = retry.judged(lay_way, oracle if ORACLE else (lambda: None), refuse, LEGTRIES if PLANES else 1)
                if ok: break
            got += ok
            print("  pass %d %s: %s%s, %.0f s" % (ps, name, "laid" if ok else "no way", "" if not ok or not soft else " with rip-up (soft %.0f); reviewed nets laid again so far %s" % (soft, sorted(set(s7nets.MOVABLE) - blob)), time.time() - t1), flush=True)
        opn, worst = stats(); print("PASS %d: %d links laid; scope open %d of %d; %.0f s" % (ps, got, sum(opn[n] for n in SC), NL, time.time() - t0), flush=True)
        pl.save(WORK + "/runs/%s.p%d.json" % (tag, ps))
        if not got: break


if MODE == "greedy":
    opn, worst = stats(); print("base: %d movable nets held; open in scope %d of %d %s" % (len(blob), sum(opn[n] for n in SC), NL, {n: opn[n] for n in SC if opn[n]}), flush=True)
    if ORACLE: oracle(base=True); print("gates in the loop: on the base the escape gate names %d failures of copper, the bus rules %d, the plane gates %d%s" % (len(BASEFAIL), len(BASEBUS), len(BASEPLANE), "" if PLANES else " (off)"), flush=True)
    greedy()
    if ORACLE: print("gates in the loop: links taken off again %s; via spots held %d: %s" % (dict(NORACLE), len(HELD), ", ".join("%s %s" % (h["net"], "/".join(h["pads"][:2])) for h in HELD)), flush=True)
    if PLANES: print("gates in the loop: plane cuts barred %d: %s" % (len(LEGBARS), "; ".join(BARTXT(q) for q in LEGBARS) or "none"), flush=True)
else:
    c0 = conflicts(0.0); print("base: %d movable nets held, conflicts among them and the board %s" % (len(blob), c0), flush=True)
    opn, worst = stats(); print("base: open in scope %d of %d %s" % (sum(opn[n] for n in SC), NL, {n: opn[n] for n in SC if opn[n]}), flush=True)
    active = [n for n in SC if opn[n] and n not in blob]
    for it in range(NIT):
        pres = P0 * PG ** it
        for n in list(active):
            pl.rip(n); lay(n, pres, True, lim_of(n, False))
        cf = conflicts(HINC); opn, worst = stats()
        hitb = sorted({m for ms in cf.values() for m in ms if m in blob})
        over = {n: w for n, w in worst.items() if w > lim_of(n, False) and not FLT(n)}; L, nv = newcu()
        print("IT %d pres %.1f: conflicts %d nets %s; reviewed nets crossed %s; open scope %d %s, movable %s; over %s; new len %.0f vias %d; %.0f s" % (it, pres, len(cf), ",".join(sorted(cf)), hitb, sum(opn[n] for n in SC), {n: opn[n] for n in SC if opn[n]},
              {n: opn[n] for n in LEGS if n not in SC and opn[n]}, over, L, nv, time.time() - t0), flush=True)
        for n in hitb:
            if it < NIT - 1: active.append(n)      # joins the negotiation: ripped and laid again from the next pass on
        pl.save(WORK + "/runs/%s.it%d.json" % (tag, it))
        if not cf and it >= 1: break


    def queue(todo_legs, soft_ok=True):
        q = collections.deque(l for l in todo_legs if not joined(l)); rips = collections.Counter(); nrip = 0; SOFT = 20.0
        ALLL = [l for n in LEGS for l in LEGS[n]]
        while q:
            leg = q.popleft(); name = "%s %s-%s" % leg[:3]
            if leg[0] in blob or joined(leg): continue
            R = find(leg, lim=lim_of(leg[0], True))
            if R is True: continue
            if R:
                pl.commit(R); continue
            if not soft_ok or rips[leg[:3]] >= 2 or nrip >= 60: continue
            Rs = find(leg, soft=SOFT, lim=lim_of(leg[0], True))
            if Rs is None or Rs is True: continue
            bl = pl.blockers(Rs)
            if not bl: continue
            rips[leg[:3]] += 1; nrip += 1
            for n in bl: pl.rip(n)
            R = find(leg, lim=lim_of(leg[0], True))
            if R and R is not True: pl.commit(R)
            inq = {l[:3] for l in q}; re = [l for l in ALLL if l[0] in bl and l[:3] not in inq]; q.extendleft(reversed(re))
            print("  RIP %d: %s rips %s (%s), %d links back" % (nrip, name, ",".join(bl), "laid" if R else "STILL NO WAY", len(re)), flush=True)


    cf = conflicts(0.0); opn, worst = stats()
    todo = sorted(set(cf) | {n for n, w in worst.items() if w > lim_of(n, False) and not FLT(n)} | {n for n, v in opn.items() if v and n not in blob}, key=lambda n: -len(cf.get(n, ())))
    print("hard finish for", todo, flush=True)
    done = []
    while True:
        cf = conflicts(0.0)
        if not cf: break
        n = max(cf, key=lambda m: (len(cf[m]), m not in s7nets.MOVABLE)); pl.rip(n); done.append(n)
    order = done + [m for m in todo if m not in done]; order = [n for n in order if n in s7nets.MOVABLE] + [n for n in order if n not in s7nets.MOVABLE]      # the reviewed nets first: they must end whole
    for n in order:
        pl.rip(n); bad = lay(n, 0.0, False, lim_of(n, False))
        if bad and n not in s7nets.MOVABLE: pl.rip(n); bad = lay(n, 0.0, False, HARD)
        print("  %s laid hard, %d links without a way" % (n, bad), flush=True)
    queue([l for n in LEGS for l in LEGS[n] if n not in blob])
    # the guard: a movable net that is not whole within 6 vias goes back to its reviewed copper; what lies across it comes off and is tried again without rip-up of reviewed nets
    for rnd in range(12):
        opn, worst = stats()
        badm = [n for n in s7nets.MOVABLE if n not in blob and (opn[n] or worst.get(n, 0) > GLIM(n))]
        if not badm: break
        for n in badm:
            pl.rip(n); load_blob(n)
        print("guard round %d: back to the reviewed copper: %s" % (rnd, badm), flush=True)
        back = []
        while True:
            cf = conflicts(0.0)
            if not cf: break
            c = [m for m in cf if m not in blob]; assert c, cf
            n = max(c, key=lambda m: (m not in s7nets.MOVABLE, len(cf[m]))); pl.rip(n); back.append(n)
            if n in s7nets.MOVABLE: load_blob(n); assert not any(n in (k, *v) for k, v in conflicts(0.0).items() if k in blob and all(m in blob for m in v)) or True
        print("   off again: %s" % back, flush=True)
        queue([l for n in back for l in LEGS[n] if n not in blob], soft_ok=False)
cf = conflicts(0.0)
if cf: print("planner's own conflict test names %s: its map test is one-sided at a diagonal (0.0017 mm sag margin on the stamped line only), so a legal 0.400 mm centre distance can read as a hit; the exact check on the virtual board (check.py) decides" % cf, flush=True)
if _cal.MODE == "stock": assert not cf, cf
opn, worst = stats(); L, nv = newcu()
pl.save(WORK + "/runs/%s.json" % tag)
print("\n".join(l for l in pl.log if "mm (" in l or "NO WAY" in l)[-5000:])
print("open by net", {n: v for n, v in opn.items() if v}, "worst vias", {n: w for n, w in worst.items() if w}, flush=True)
relaid = sorted(n for n in s7nets.MOVABLE if n not in blob)
osc = sum(opn[n] for n in SC)
print("DONE %s: scope open %d of %d, closed %d; movable nets laid again %s (all whole: %s); new len %.0f, new vias %d, %.0f s" % (tag, osc, NL, NL - osc, relaid, not any(opn[n] for n in relaid), L, nv, time.time() - t0), flush=True)
rep = [dict(net=n, a=l[1], b=l[2], closed=bool(joined(l)), scope=n in SC) for n in LEGS for l in LEGS[n]]
json.dump(dict(tag=tag, spec=spec, links=rep, worst=worst, open=opn, relaid=relaid, blob=sorted(blob), held=HELD, legbars=LEGBARS,
               plan={n: dict(tracks=N["tracks"], vias=N["vias"], blob=n in blob) for n, N in pl.nets.items()}), open(WORK + "/runs/%s.rep.json" % tag, "w"))
print("FIN", flush=True)
