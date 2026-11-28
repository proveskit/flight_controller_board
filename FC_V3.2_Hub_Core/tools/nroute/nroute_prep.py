"""nroute_prep.py <base folder> <job folder>: the board dump (now.json, static.npz, slots.json: dump.py, grid.py,
slots.py) and the rule table (nroute_rules.py) as the job of nroute_rs: per-net block maps and job.txt.
Needs numpy and shapely (set NROUTE_PY to such a python). The map logic is that of the s6n planner's set-up
(scratch/s6n/planlib.py Plan.__init__ / _route), which a real DRC run checked."""
import sys, os, json, math, numpy as np, shapely
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rv import *
from conn import components
from grid import P, X0, Y0, NX, NY, XS, YS, RL, stamp_seg, stamp_poly, win, sh, QUIET, WEB
import nroute_rules as R

base, job = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
os.makedirs(job, exist_ok=True)
b = Board(os.path.join(base, "now.json")); S = np.load(os.path.join(base, "static.npz")); slots = json.load(open(os.path.join(base, "slots.json")))
ix = lambda x: int(round((x - X0) / P)); iy = lambda y: int(round((y - Y0) / P))
gx = lambda i: round(X0 + i * P, 4); gy = lambda j: round(Y0 + j * P, 4)
names = [n for g in R.GROUPS.values() for n in g[1]]
assert len(names) <= 32 and len(set(names)) == len(names)
full = {sh(n): n for n in b.bynet if n}
BIT = {n: np.uint32(1 << i) for i, n in enumerate(names)}; ALL = np.uint32(0xFFFFFFFF)
MI = R.MCU_IN
inner = np.zeros((NY, NX), bool); inner[iy(MI[1] + 0.3):iy(MI[3] - 0.3) + 1, ix(MI[0] + 0.3):ix(MI[2] - 0.3) + 1] = True
pname = lambda p: "%s.%s%s" % (p["ref"], p["pin"], "" if (p["pth"] or "F.Cu" in p["layers"]) else "b")

# claims of the nets' copper that stands on the board (pads, drawn escapes): blocks for every other net
occT = [np.zeros((NY, NX), np.uint32) for _ in RL]; occV = np.zeros((NY, NX), np.uint32); Vd = np.zeros((NY, NX), bool)
resT = [np.zeros((NY, NX), bool) for _ in RL]; resV = np.zeros((NY, NX), bool)
for k, (x0, y0, x1, y1), via in R.RES_FIRE + R.RES_INH:
    if k is not None: resT[k][iy(y0):iy(y1) + 1, ix(x0):ix(x1) + 1] = True
    if via: resV[iy(y0):iy(y1) + 1, ix(x0):ix(x1) + 1] = True
for p in b.pads:      # fiducials keep 0.6 mm of copper and an open mask round them
    if p["ref"].startswith("FID"):
        for k, l in enumerate(RL):
            if l in p["layers"]: stamp_poly(resT[k], pad_geom(p, l), 1.0); stamp_poly(resV, pad_geom(p, l), 1.2)
for ref in R.NO_F_UNDER:      # the body between the pad rows
    pads = [p for p in b.pads if p["ref"] == ref]
    long_ = max(max(pad_geom(p, "F.Cu").bounds[2] - pad_geom(p, "F.Cu").bounds[0], pad_geom(p, "F.Cu").bounds[3] - pad_geom(p, "F.Cu").bounds[1]) for p in pads)
    stamp_poly(resT[0], shapely.MultiPoint([(p["x"], p["y"]) for p in pads]).convex_hull.buffer(-(long_ / 2 + 0.15)))
lines = ["grid %d %d" % (NX, NY)]
for k, v in sorted({**{k: v for k, v in R.COSTS.items() if not isinstance(v, dict) and k not in ("beside_switching", "via_cost_multidrop", "multidrop_parts")}, **R.NEGOTIATION}.items()): lines.append("set %s %s" % (k, v))
pr = R.CLASSES["i2c"]["pair"]
lines += ["set alone_max %s" % pr["alone_max"], "set merge_r %d" % round(pr["merge_r"] / P), "set via5 %d" % R.CLASSES["i2c"]["via5"]["limit"], "set via5_per_group %d" % R.CLASSES["i2c"]["via5"]["per_group"]]
cls_of = {n: g[0] for g in R.GROUPS.values() for n in g[1]}
PADS = {}
body = []
for i, n in enumerate(names):
    N = full[n]; bit = BIT[n]
    lines.append("net %d %s %d" % (i, n, R.CLASSES[cls_of[n]]["maxv"]))
    PADS[n] = {}
    for c_i, c in enumerate(components(b, N)):
        pads = [o for k, o, _ in c if k == "p"]; vias = [o for k, o, _ in c if k == "v"]
        body.append("node %d %d %d" % (i, c_i, 1 if pads else 0))
        for p in pads:
            PADS[n][pname(p)] = (p["ref"], p["x"], p["y"])
            body.append("pad %d %d %s %d %d" % (i, c_i, pname(p), ix(p["x"]), iy(p["y"])))
            ks = [k for k, l in enumerate(RL) if l in p["layers"]]
            g = pad_geom(p, p["layers"][0])
            for shrink in (0.1 - 1e-4, 0.05, 0.0):
                gg = g.buffer(-shrink)
                if gg.is_empty: continue
                i0, i1, j0, j1 = win(*gg.bounds); XX, YY = np.meshgrid(XS[i0:i1], YS[j0:j1])
                m = shapely.contains_xy(gg, XX, YY) if shrink else shapely.intersects_xy(gg, XX, YY)
                pts = [(round(float(x), 4), round(float(y), 4)) for x, y in zip(XX[m], YY[m])]
                if p["ref"] in ("J40", "J41", "J42", "J43"):      # a finger is left at its inboard end
                    near = min(math.hypot(x - 145.5, y - 145.5) for x, y in pts) if pts else 0
                    pts = [q for q in pts if math.hypot(q[0] - 145.5, q[1] - 145.5) < near + 0.45]
                # a line may start only where its own body keeps the clearance to the neighbours (a pad stands
                # closer to the next pad than a track may): the cells the static map leaves free, on every layer of the pad
                free = [q for q in pts if not any((S["TM%d" % k] if inner[iy(q[1]), ix(q[0])] else S["T%d" % k])[iy(q[1]), ix(q[0])] for k in ks)]
                if free:
                    body += ["anchor %d %d %d %d %d 0" % (i, c_i, sum(1 << k for k in ks), ix(x), iy(y)) for x, y in sorted(free)]; break
            else:
                print("NO ANCHOR", n, pname(p))
        for v in vias:
            body.append("anchor %d %d 7 %d %d 1" % (i, c_i, ix(v["x"]), iy(v["y"])))
    for t in b.bynet[N]["tracks"]:
        if t["layer"] in RL:
            k = RL.index(t["layer"]); a, e = (t["x1"], t["y1"]), (t["x2"], t["y2"])
            stamp_seg(occT[k], a, e, t["w"] / 2 + 0.1 + 0.1999 + 0.0017, bit); stamp_seg(occV, a, e, t["w"] / 2 + 0.3 + 0.203, bit)
    for v in b.bynet[N]["vias"]:
        for k in range(3): stamp_seg(occT[k], (v["x"], v["y"]), (v["x"], v["y"]), v["d"] / 2 + 0.1 + 0.203, bit)
        stamp_seg(Vd, (v["x"], v["y"]), (v["x"], v["y"]), v["d"] / 2 + WEB)
    for p in b.bynet[N]["pads"]:
        for k, l in enumerate(RL):
            if l in p["layers"]:
                g = pad_geom(p, l); stamp_poly(occT[k], g, 0.3025, bit)
                if not p["pth"]:      # a lane out of each end of the pad, held against the other nets
                    x0, y0, x1, y1 = g.bounds; cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
                    f_ = b.fp[p["ref"]]; ein, eout = R.EXITS.get(p["ref"], (0.5, 0.5))
                    if x1 - x0 >= y1 - y0: a_, e_ = (x0 - (ein if f_["x"] < cx else eout), cy), (x1 + (ein if f_["x"] > cx else eout), cy)
                    else: a_, e_ = (cx, y0 - (ein if f_["y"] < cy else eout)), (cx, y1 + (ein if f_["y"] > cy else eout))
                    stamp_seg(occT[k], a_, e_, 0.2999, bit)
lines += body
# the block maps: one bit per net
for k in range(3):
    common = np.where(inner, S["TM%d" % k], S["T%d" % k]) | resT[k]
    sb = np.where(common, ALL, np.uint32(0)).astype(np.uint32)
    for n in names:
        bit = BIT[n]; m = (occT[k] & ~bit) != 0
        parts = {p["ref"] for p in b.bynet[full[n]]["pads"]}
        for r in QUIET:
            if int(S["qk_" + r]) == k and r not in parts: m |= S["q_" + r]
        sm = np.zeros((NY, NX), bool)
        for l, pts, nets in slots:
            if n in nets or k not in {"L2_GND": (0, 1), "L4_GND": (1, 2), "L5_PWR": (2,)}[l]: continue
            stamp_poly(sm, Polygon(pts).buffer(-0.02))
        sb[m | sm] |= bit
    sb.tofile(os.path.join(job, "sb%d.bin" % k))
    (1.0 + R.COSTS["beside_switching"] * S["SW%d" % k]).astype(np.float32).tofile(os.path.join(job, "mult%d.bin" % k))
sv = np.where(S["V"] | resV | Vd, ALL, np.uint32(0)).astype(np.uint32)
for n in names: sv[(occV & ~BIT[n]) != 0] |= BIT[n]
sv.tofile(os.path.join(job, "sv.bin"))
viac = np.zeros((NY, NX), np.float32)
for key in S.files:
    if key.startswith("l5_"): viac += np.where(S[key], R.COSTS["l5_via"].get(key[3:], R.COSTS["l5_via"]["other"]), 0.0).astype(np.float32)
viac.tofile(os.path.join(job, "viac.bin"))
# objects
n_pair = n_single = 0
for gname, (cls, nets, la, lb) in R.GROUPS.items():
    split = os.environ.get("NROUTE_PAIRS", "1") == "0"      # the comparison run: no pairs, every net its own object
    if not split: lines.append("obj %s" % gname)
    multi = max(len({p["ref"] for p in b.bynet[full[n]]["pads"]}) for n in nets) > R.COSTS["multidrop_parts"]
    if multi and not split: lines.append("objvia %s" % R.COSTS["via_cost_multidrop"])
    olines = {n: [] for n in nets}
    for i in range(max(len(la), len(lb))):
        A = la[i] if i < len(la) else None; B = lb[i] if i < len(lb) else None
        def mg(L, n=None):      # the search margin round a leg's ends: wide for a leg that crosses the board
            n = n or nets[0]
            far = math.dist(PADS[n][L[0]][1:], PADS[n][L[1]][1:]) > R.FAR
            return int(round((L[2] if len(L) > 2 else R.LONG if far else R.STD) / P))
        for L, n in ((A, nets[0]), (B, nets[-1])):
            if L: assert L[0] in PADS[n] and L[1] in PADS[n], (n, L)
        same = A and B and R.CLASSES[cls]["pair"] and os.environ.get("NROUTE_PAIRS", "1") != "0" and PADS[nets[0]][A[0]][0] == PADS[nets[1]][B[0]][0] and PADS[nets[0]][A[1]][0] == PADS[nets[1]][B[1]][0]
        if same:      # a shared run exists only when the two ends stand apart: a hop between two pads of one place is two single lines
            mid = lambda e: ((PADS[nets[0]][A[e]][1] + PADS[nets[1]][B[e]][1]) / 2, (PADS[nets[0]][A[e]][2] + PADS[nets[1]][B[e]][2]) / 2)
            same = math.dist(mid(0), mid(1)) > 2 * R.CLASSES[cls]["pair"]["merge_r"] + 1.0
        if same:
            lines.append("pair %d %s %s %d %s %s %d" % (names.index(nets[0]), A[0], A[1], names.index(nets[1]), B[0], B[1], mg(A))); n_pair += 1
        else:
            for L, n in ((A, nets[0]), (B, nets[-1])):
                if L: (olines[n] if split else lines).append("single %d %s %s %d" % (names.index(n), L[0], L[1], mg(L, n))); n_single += 1
    if split:
        for n in nets: lines += ["obj %s" % n] + (["objvia %s" % R.COSTS["via_cost_multidrop"]] if multi else []) + olines[n]
open(os.path.join(job, "job.txt"), "w").write("\n".join(lines) + "\n")
json.dump(dict(names=names, full={n: full[n] for n in names}), open(os.path.join(job, "names.json"), "w"))
print("job: %d nets, %d pair legs, %d single legs (%d links), %d objects" % (len(names), n_pair, n_single, 2 * n_pair + n_single, len(R.GROUPS)))
