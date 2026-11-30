"""mkblobs.py <board.kicad_pcb> <full now.json> <pre now.json out> <blobs.json out>: the plan-laid copper of every recipe group (recipes_i2c.I2C and all
recipes_sw.GROUPS) listed per net and taken off a COPY OF THE DUMP (JSON; zone fills stay as dumped). KiCad python, LoadBoard only, nothing saved."""
import sys, os, json
sys.dont_write_bytecode = True
T = os.path.join(os.path.dirname(os.path.abspath(sys.argv[1])), "tools"); sys.path.insert(0, T)
import pcbnew
from tilelib import rot
import recipes_i2c, recipes_sw
b = pcbnew.LoadBoard(sys.argv[1]); mm = pcbnew.ToMM
fps = {f.GetReference(): f for f in b.GetFootprints()}
KI = {"F": 0, "L3": 1, "B": 2}; RL = ["F.Cu", "L3_SIG", "B.Cu"]
def frame(spec):
    spec, _, other = spec.partition("@"); ref, num = spec.split(".")
    pad = next(p for p in fps[ref].Pads() if p.GetNumber() == num); f = fps[other or ref]
    ox, oy, deg = mm(f.GetPosition().x), mm(f.GetPosition().y), int(round(f.GetOrientationDegrees())) % 360
    def to_board(q):
        x, y = rot(q[0], q[1], deg); return round(ox + x, 4), round(oy + y, 4)
    return pad, to_board
items = [("i2c", it) for it in recipes_i2c.I2C] + [(g, it) for g, its in recipes_sw.GROUPS for it in its]
blobs = {}; kt = {}; kv = {}; r4 = lambda v: round(v, 4)
for grp, it in items:
    pad, tb = frame(it[1]); net = pad.GetNetname(); sn = net.split("/")[-1]
    if sn == "GND": continue      # the plan's ground vias stand
    e = blobs.setdefault(sn, dict(tracks=[], vias=[], group=grp, groups=[], items=[]))
    if grp not in e["groups"]: e["groups"].append(grp)
    e["items"].append(repr(it))
    if it[0] == "via":
        q = tb(it[2]); e["vias"].append([q[0], q[1], it[3] if len(it) > 3 else 0.6]); kv[(net, r4(q[0]), r4(q[1]))] = sn
    else:
        pts = [tb(q) for q in it[2]]; lay = it[4] if len(it) > 4 else "F"; e["tracks"].append([KI[lay], [list(q) for q in pts], it[3]])
        for a, c in zip(pts, pts[1:]): kt[(net, RL[KI[lay]], r4(a[0]), r4(a[1]), r4(c[0]), r4(c[1]))] = sn
d = json.load(open(sys.argv[2])); nt = nv = 0; T2 = []; V2 = []
for t in d["tracks"]:
    k = (t["net"], t["layer"], r4(t["x1"]), r4(t["y1"]), r4(t["x2"]), r4(t["y2"])); k2 = (k[0], k[1], k[4], k[5], k[2], k[3])
    if k in kt or k2 in kt: kt.pop(k, None); kt.pop(k2, None); nt += 1
    else: T2.append(t)
for v in d["vias"]:
    k = (v["net"], r4(v["x"]), r4(v["y"]))
    if k in kv: kv.pop(k); nv += 1
    else: V2.append(v)
print("taken off: %d segments, %d vias; not found on the board: %d segments %s, %d vias %s; nets %d" % (nt, nv, len(kt), sorted(set(kt.values())), len(kv), sorted(set(kv.values())), len(blobs)))
for n, e in sorted(blobs.items()): print("  %-18s %-22s %2d lines %2d vias" % (n, ",".join(e["groups"]), len(e["tracks"]), len(e["vias"])))
d["tracks"] = T2; d["vias"] = V2; json.dump(d, open(sys.argv[3], "w")); json.dump(blobs, open(sys.argv[4], "w"))
