"""planner_test.py: the planner's checks and its search on small made-up boards (no KiCad, no base). Python with numpy and shapely (HUBCORE_PLANNER_PY);
gates_test.py runs it as one of its cases. Each case names the defect it must catch (run s7j, builds b2 and b3; the four re-plans that walled R161.1).
Exit 1 when a case fails."""
import sys, os, json, math, ctypes, subprocess, tempfile, shutil
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
os.environ.setdefault("PLANNER_WORK", tempfile.gettempdir())
import joints as J, busgap as G, heldcheck as H
from shapely.geometry import Polygon, Point, box
FAILED = []; NCASE = [0]


def case(name, ok, detail=""):
    NCASE[0] += 1
    print("%s %s%s" % ("ok   " if ok else "FAIL ", name, "" if ok else ": " + str(detail)[:300]))
    if not ok: FAILED.append(name)


def trk(net, pts, layer="F.Cu", w=0.2):
    return [dict(net=net, layer=layer, x1=a[0], y1=a[1], x2=e[0], y2=e[1], w=w) for a, e in zip(pts, pts[1:])]


def angle(tracks, vias=()):
    return J.joints(dict(tracks=tracks, vias=[dict(net="N", x=x, y=y, d=0.6) for x, y in vias], pads=[]), {"N": 1})


# the angle gate on the virtual board (joints.py)
trunk = trk("N", [(0, 0), (5, 0)]) + trk("N", [(5, 0), (10, 0)])
case("joints: a line with 45 degree turns and a right-angle T passes", angle(trunk + trk("N", [(5, 0), (5, 2), (6, 3), (9, 3)])) == [])
own = lambda tracks: J.beside_own(dict(tracks=tracks), {"N": 1})
case("joints: a link laid a grid step beside its own net's line, end to end, fails the angle gate", len(angle(trk("N", [(0, 0), (10, 0)]) + trk("N", [(0.05, 0.05), (9.95, 0.05)]))) > 0)
case("own copper: a link a grid step beside its own net's line fails wherever its ends lie", len(own(trk("N", [(0, 0), (10, 0)]) + trk("N", [(2, 0.05), (8, 0.05)]))) == 1)
case("own copper: a link on top of its own net's line fails", len(own(trk("N", [(0, 0), (10, 0)]) + trk("N", [(3, 0), (7, 0)]))) == 1)
case("own copper: lines 0.3 mm apart, a line in two pieces, a 45 degree corner and a T pass", own(trunk + trk("N", [(2, 0.3), (8, 0.3)]) + trk("N", [(10, 0), (12, 2)]) + trk("N", [(5, 0), (5, -3)])) == [])
case("joints: a link laid on top of its own net's line, its end a grid step short, fails", len(angle(trk("N", [(0, 0), (10, 0), (11, 1)]) + trk("N", [(0, 0), (9.95, 0), (10.95, 1)]))) > 0)
case("joints: a 0.05 mm piece next to a turn fails", len(angle(trk("N", [(0, 0), (5, 0), (5.05, 0.05), (5.05, 3)]))) > 0)
case("joints: a turn 0.03 mm after a stub's end fails", len(angle(trk("N", [(0, 0), (5, 0)]) + trk("N", [(5, 0), (5.03, 0), (6, 0.97)]))) > 0)
case("joints: a 0.15 mm piece next to a turn passes", angle(trk("N", [(0, 0), (5, 0), (5.15, 0.15), (5.15, 3)])) == [])
case("joints: a T at 45 degrees fails", len(angle(trunk + trk("N", [(5, 0), (7, 2)]))) > 0)
run25 = trk("N", [(0, 0), (10, 0)], w=0.25)
case("joints: an end 0.24 mm off its own net's 0.25 mm line (copper touching, no end, pad or via there) fails; at 0.26 mm and as a T on the centre line it passes (review Y, Y1)",
     len(angle(run25 + trk("N", [(3, 2), (3, 0.24)], w=0.25))) == 1 and angle(run25 + trk("N", [(3, 2), (3, 0.26)], w=0.25)) == [] and angle(run25 + trk("N", [(3, 2), (3, 0)], w=0.25)) == [], angle(run25 + trk("N", [(3, 2), (3, 0.24)], w=0.25)))
case("joints: lines that meet at a via are not judged", angle(trk("N", [(0, 0), (5, 0)]) + trk("N", [(5, 0), (7, 2)]) + trk("N", [(5, 0), (7, 0.0001)]), vias=[(5, 0)]) == [])

# the bus-spacing rules on the virtual board (busgap.py; the tables are tools/buses.py)
scl = trk("F5_SCL", [(0, 0), (20, 0)], "L3_SIG")
beside = lambda net, mm, gap, other=scl, planned=("ILM_F2", "FACE9_ENABLE"): [b[:3] for b in G.breaches(other + trk(net, [(1, 0.2 + gap), (1 + mm, 0.2 + gap)], "L3_SIG"), planned)[0]]
case("bus spacing: an ILM line 10.6 mm beside F5_SCL at 0.2 mm fails (build b2)", beside("ILM_F2", 10.6, 0.2) == [("ILM_F2", "an analog ILM line beside a switching line", "F5_SCL")], beside("ILM_F2", 10.6, 0.2))
case("bus spacing: 5.6 mm beside it fails, 4.4 mm passes", len(beside("ILM_F2", 5.6, 0.2)) == 1 and beside("ILM_F2", 4.4, 0.2) == [])
case("bus spacing: 10.6 mm beside it at 0.35 mm passes", beside("ILM_F2", 10.6, 0.35) == [])
case("bus spacing: the same lines on two layers pass", G.breaches(scl + trk("ILM_F2", [(1, 0.4), (12, 0.4)], "B.Cu"), ("ILM_F2",))[0] == [])
case("bus spacing: an ILM line that crosses SCL at a right angle passes", G.breaches(scl + trk("ILM_F2", [(5, -6), (5, 6)], "L3_SIG"), ("ILM_F2",))[0] == [])
for fastnet in ("USB_DP", "SDMMC1_CK", "SPI0_MOSI", "FIRE_DEPLOY1_A", "SW1"):
    got = G.breaches(trk(fastnet, [(0, 0), (20, 0)]) + trk("SCL0", [(1, 0.4), (9, 0.4)]))[0]
    case("bus spacing: SCL0 8 mm beside %s fails" % fastnet, [b[:3] for b in got] == [("SCL0", "an I2C line beside a fast line", fastnet)], got)
got = G.breaches(trk("ILM_F5", [(0, 0), (20, 0)]) + trk("FACE4_ENABLE", [(1, 0.4), (9, 0.4)]))[0]
case("bus spacing: a load enable 8 mm beside an ILM line fails (both rules name it)", sorted(b[0] for b in got) == ["FACE4_ENABLE", "ILM_F5"], got)
# ILM_F1: ILM_F2 is in the tables since run s7u
case("bus spacing: a planned net the tables do not hold yet is judged", beside("ILM_F1", 10.6, 0.2, planned=()) == [] and len(beside("ILM_F1", 10.6, 0.2, planned=("ILM_F1",))) == 1)

# the held via spots on the virtual board (heldcheck.py)
keep = dict(net="BIAS_SOL", pads=["R161.1"], core=[list(q) for q in box(10, 10, 10.3, 10.3).exterior.coords], way=[[10.15, 9.0], [10.15, 10.0]], wayk=0, mcu=False)
taken = lambda tracks=(), vias=(): [(t[1], t[2]) for t in H.taken({"BATT_SCL": dict(tracks=list(tracks), vias=list(vias))}, [keep])]
case("held spots: a via 0.45 mm from a held core fails (the re-plans that walled R161.1)", taken(vias=[(9.25, 10.15)]) == [("BATT_SCL", "core")])
case("held spots: a line 0.45 mm from a held core fails on any layer", taken(tracks=[(2, [(5, 10.85), (15, 10.85)])]) == [("BATT_SCL", "core")])
case("held spots: a line across the held way on its layer fails", taken(tracks=[(0, [(5, 9.3), (15, 9.3)])]) == [("BATT_SCL", "way")])
case("held spots: the same line on another layer passes", taken(tracks=[(1, [(5, 9.3), (15, 9.3)])]) == [])
case("held spots: a via 0.55 mm and a line 0.65 mm from the core pass", taken(tracks=[(0, [(5, 11.05), (15, 11.05)])], vias=[(9.15, 10.15)]) == [])
case("held spots: a via 0.499 mm from the core passes (the gate's own reading: a 32-sided circle), 0.49 mm fails", taken(vias=[(9.201, 10.15)]) == [] and taken(vias=[(9.21, 10.15)]) == [("BATT_SCL", "core")])
case("held spots: the net's own copper is not judged", H.taken({"BIAS_SOL": dict(tracks=[(0, [(10.15, 9.0), (10.15, 10.15)])], vias=[(10.15, 10.15)])}, [keep]) == [])

# the way to a held spot (keepspots.way_in) follows the gate's region through a neck thinner than the grid
import keepspots as K
region = box(0, 0, 1, 1).union(box(1, 0.49, 2, 0.51)).union(box(2, 0, 3, 1))
w = K.way_in(region, box(0, 0, 0.2, 1), box(2.6, 0.2, 2.9, 0.8))
case("kept way: found through a 0.02 mm neck, and inside the region", w is not None and all(region.distance(Point(q)) <= K.NECK + 1e-9 for q in w), w)
case("kept way: a core that touches the copper needs none", K.way_in(region, box(0, 0, 0.2, 1), box(0.22, 0.2, 0.5, 0.8)) == [] and len(K.way_in(region, box(0, 0, 0.2, 1), box(0.26, 0.2, 0.5, 0.8))) < 3)
case("kept way: none through a wall", K.way_in(box(0, 0, 1, 1).union(box(2, 0, 3, 1)), box(0, 0, 0.2, 1), box(2.6, 0.2, 2.9, 0.8)) is None)

# the build's plane gates on virtual planes (planes.py runs l5_leg_check.judge, plane_slot_check.judge and l5_whole.count). Build b1 of plan pa: a
# via of ~{EFUSE_FLT} in the VBUSP leg from Q38 left 2.6 mm of the 2.8 the leg gate asks, and the virtual board had no such check
import planes as PL
dumb = [(0, 0), (10, 0), (10, 2.8), (30, 2.8), (30, 0), (40, 0), (40, 10), (30, 10), (30, 7.2), (10, 7.2), (10, 10), (0, 10)]      # two islands and a leg 4.4 mm wide
via = lambda net, x, y: dict(net=net, x=x, y=y, d=0.6, drill=0.3)
feed = [via("VBUSP", 4, 5), via("VBUSP", 6, 5), via("VBUSP", 34, 5), via("VBUSP", 36, 5)]
pads = [dict(ref="S", net="VBUSP", x=5, y=5, drill=0.0), dict(ref="LD", net="VBUSP", x=35, y=5, drill=0.0)]


def planes(base_vias=(), holes=(), l2holes=(), drilled=(), escs=None):
    zones = [dict(name="plan:L5 VBUSP 1", net="VBUSP", keepout=False, minw=0.2, rings={"L5_PWR": [[dumb] + [list(PL.antipad(v).exterior.coords)[:-1] for v in holes]]}),
             dict(name="plan:L2 GND", net="GND", keepout=False, minw=0.2, rings={"L2_GND": [[[(0, 0), (40, 0), (40, 20), (0, 20)]] + list(l2holes)]})]
    return PL.Planes(dict(zones=zones, pads=pads + [dict(ref="J", net="P", x=x, y=y, drill=1.0) for x, y in drilled], vias=feed + list(base_vias)), cuts={"VBUSP": ("S", ("LD",), ())}, escs=escs)


def pgate(P, vias, tracks=()):
    said = []; res = P.check(dict(vias=feed + list(vias), tracks=list(tracks)), say=said.append); return res, said


cutmm = lambda res: [float(t.split("minimum cut ")[1].split(" mm")[0]) for t in res["leg"]]
res, said = pgate(planes(), [])
case("planes: a 4.4 mm leg with no via in it passes the L5 leg gate at 4.4 mm", res["leg"] == [] and any("to 1 loads 4.4 mm" in t for t in said), said)
res, said = pgate(planes(), [via("X", 20, 5)])
case("planes: one new via in the leg leaves 3.2 mm or more and passes", res["leg"] == [] and any("to 1 loads 3.%d mm" % k in t for t in said for k in (2, 3)), said)
res, said = pgate(planes(), [via("X", 20, 4.0), via("Y", 20, 6.0)])
case("planes: two new vias across the leg fail it, by name, under 2.8 mm (build b1's neck)", len(res["leg"]) == 1 and res["leg"][0].startswith("FAIL L5 leg VBUSP S -> LD: minimum cut") and cutmm(res)[0] < 2.8, said)
res, said = pgate(planes(), [via("X", 20, 9.0), via("Y", 21, 9.5)])
case("planes: the same two vias beside the leg change nothing", res["leg"] == [] and any("to 1 loads 4.4 mm" in t for t in said), said)
res, said = pgate(planes(), [via("VBUSP", 20, 4.0), via("VBUSP", 20, 6.0)])
case("planes: vias of the pour's own net cut no antipad", res["leg"] == [] and any("to 1 loads 4.4 mm" in t for t in said), said)
old = [via("X", 20, 4.0), via("Y", 20, 6.0)]; P_ = planes(old, old)
res, said = pgate(P_, old)
case("planes: a base whose fill holds the two antipads reads the same failure", len(res["leg"]) == 1 and cutmm(res)[0] < 2.8, said)
res, said = pgate(P_, old[:1])
case("planes: one of them taken off, its antipad is filled back and the leg passes", res["leg"] == [] and "1 vias taken off, the antipads of 0 stay open" in said[0], said)
res, said = pgate(planes(), [via("X", 20, y) for y in (2.6, 3.6, 4.6, 5.6, 6.6, 7.4)])
case("planes: a row of vias through the leg leaves the pour in two pieces (the count of layer_plan.py --check)", any(t.startswith("FAIL L5 pour VBUSP: not whole") for t in res["whole"]), said)
over = trk("Z", [(20.6, 13), (20.6, 17)]); web = lambda dx: [via("X", 20, 15), via("Y", 20 + dx, 15)]
res, said = pgate(planes(), web(1.2), over)
case("planes: two new antipads 0.1 mm apart merge (the filler prunes the web) and a line of a third net over the slot fails the slot gate", len(res["slots"]) == 1 and "L2 slot" in res["slots"][0] and " Z " in res["slots"][0], said)
res, said = pgate(planes(), web(1.5), over)
case("planes: 0.4 mm apart the web stands, no slot, and the same line passes", res["slots"] == [], said)
res, said = pgate(planes(), web(1.2), trk("X", [(20.0, 15), (21.2, 15)]))
case("planes: a line of the slot's own net from barrel to barrel passes", res["slots"] == [], said)

# the size of what vias cut out of a plane (plane_slot_check.bounds(), the table BOUND; review O, O1). With a via allowed 0.80 mm from another
# barrel a row of them could cut L2 or L4 through wherever no line of another net crossed: the slot gate read crossings only
from shapely.ops import unary_union as _uu
BD = PL.SLOT.BOUND; ANTI = 1.101; real_named = PL.SLOT.NAMED; PL.SLOT.NAMED = (); real_cross = PL.SLOT.NAMED_CROSS; PL.SLOT.NAMED_CROSS = ()
vrow = lambda n, pitch, x0=8.0: [via("N%d" % k, x0 + k * pitch, 15.0) for k in range(n)]
n_slot = int((BD["length"] - ANTI) / 0.9) + 2; n_row = int((BD["row"] - ANTI) / 1.35) + 3      # vias in a line that are over the length bounds (a row by a pitch at least)
res, said = pgate(planes(), vrow(3, 0.9))
case("plane bounds: three new vias 0.9 mm apart merge into a slot under the bounds and pass", res["slots"] == [] and any("1 slots of merged antipads" in t for t in said), said)
res, said = pgate(planes(), vrow(n_slot, 0.9))
case("plane bounds: %d new vias 0.9 mm apart, no line near them, fail by the slot's length (a row that cuts the ground plane; nothing judged it)" % n_slot,
     len(res["slots"]) == 1 and res["slots"][0].startswith("FAIL L2 slot (") and "%d vias whose antipads merge into one cut" % n_slot in res["slots"][0], said)
res, said = pgate(planes(), [via("N%d" % k, 8.0 + 0.9 * (k % 3), 15.0 + 0.9 * (k // 3)) for k in range(9)])
case("plane bounds: nine new vias in a block 0.9 mm apart fail by the slot's area, its length under the bound", len(res["slots"]) == 1 and "9 vias whose antipads merge into one cut" in res["slots"][0] and 2 * 0.9 + ANTI < BD["length"], said)
res, said = pgate(planes(), vrow(n_row, 1.35))
case("plane bounds: %d new vias 1.35 mm apart (webs of 0.25 mm) fail as a row, and no slot is counted" % n_row,
     len(res["slots"]) == 1 and res["slots"][0].startswith("FAIL L2 slot row (") and "a row of %d vias in %d cuts" % (n_row, n_row) in res["slots"][0] and any("0 slots of merged antipads" in t for t in said), said)
res, said = pgate(planes(), vrow(n_row, 1.45))
case("plane bounds: the same vias 1.45 mm apart (webs of 0.35 mm) are no row and pass", res["slots"] == [] and any("0 rows through webs" in t for t in said), said)
res, said = pgate(planes(), vrow(n_row - 2, 1.35))
case("plane bounds: two vias fewer at 1.35 mm are a row under the bound and pass", res["slots"] == [] and any("1 rows through webs" in t for t in said), said)
old = vrow(n_slot, 0.9); hole = [list(_uu([PL.antipad(v) for v in old]).exterior.coords)[:-1]]; area0 = _uu([PL.antipad(v) for v in old]).area; len0 = PL.SLOT.caliper(hole[0])
entry = lambda a, l, at=(8.9, 15.0): ((("L2",), "slot", at, round(a + 0.005, 2), round(l + 0.005, 2), "a test's standing slot"),)
res, said = pgate(planes(old, l2holes=hole), old)
case("plane bounds: a slot over the bound that stands on the base fails without a named entry", len(res["slots"]) == 1 and "%d vias whose antipads merge" % n_slot in res["slots"][0], said)
PL.SLOT.NAMED = entry(area0, len0)
res, said = pgate(planes(old, l2holes=hole), old)
case("plane bounds: named with its measure it passes", res["slots"] == [] and any("; 1 named); " in t for t in said), said)
res, said = pgate(planes(old, l2holes=hole), old + [via("NEW", 8.0 + n_slot * 0.9, 15.0)])
case("plane bounds: one new via that makes the named slot longer fails it over its named measure", len(res["slots"]) == 1 and "%d vias whose antipads merge" % (n_slot + 1) in res["slots"][0] and "over its named measure" in res["slots"][0], said)
res, said = pgate(planes(old, l2holes=hole), old + [via("NEW", 20.0, 15.0)])
case("plane bounds: a new via away from the named slot changes nothing", res["slots"] == [], said)
PL.SLOT.NAMED = entry(area0 + 0.5, len0)
res, said = pgate(planes(old, l2holes=hole), old)
case("plane bounds: an entry that gives 0.5 mm2 more than the board holds fails", len(res["slots"]) == 1 and "more than the board holds" in res["slots"][0], said)
PL.SLOT.NAMED = entry(area0, len0)
res, said = pgate(planes(), vrow(3, 0.9))
case("plane bounds: an entry for a slot within the bounds is not needed: printed as a failure of the gate, not a reason to take a link off",
     res["slots"] == [] and sum("is not needed" in t and t.startswith("FAIL plane slot bounds") for t in said) == 1 and "plane slot check: 1 failures" in said[-1], said)
# review P, P1: the bounds read the holes of vias alone, so a row that opened to the plane's outer edge (no hole at all) or merged into the void of a
# through-hole pad was judged by nothing: 8 vias cut 6.85 mm into L2, L4 and +3V3 from the edge and 39 vias cut 31.3 mm, and both passed
PL.SLOT.NAMED = ()
res, said = pgate(planes(), [via("N%d" % k, 0.70 + 0.8 * k, 15.0) for k in range(n_slot + 2)])
case("plane bounds: %d new vias 0.8 mm apart, the first 0.70 mm from the plane's outer edge, fail as a slot (their cut opens to the edge: no hole holds them)" % (n_slot + 2),
     len(res["slots"]) == 1 and res["slots"][0].startswith("FAIL L2 slot (") and "%d vias whose antipads merge into one cut" % (n_slot + 2) in res["slots"][0], said)
pthvoid = [[(20.0, 13.0), (30.0, 13.0), (30.0, 14.3), (20.0, 14.3)]]; beside = [via("N%d" % k, 21.0 + 1.35 * k, 14.95) for k in range(n_row)]
res, said = pgate(planes(l2holes=pthvoid, drilled=[(25.0, 13.65)]), beside)
case("plane bounds: %d new vias 1.35 mm apart beside the void of a through-hole pad, each antipad merged into it, fail as a row (review P's six vias at (173.00, 177.40))" % n_row,
     len(res["slots"]) == 1 and res["slots"][0].startswith("FAIL L2 slot row (") and "a row of %d vias in %d cuts" % (n_row, n_row) in res["slots"][0], said)
res, said = pgate(planes(l2holes=pthvoid, drilled=[(25.0, 13.65)]), [via("N%d" % k, 21.0 + 0.9 * k, 14.95) for k in range(n_slot)])
case("plane bounds: %d new vias 0.9 mm apart beside that void fail as a slot" % n_slot,
     len(res["slots"]) == 1 and res["slots"][0].startswith("FAIL L2 slot (") and "%d vias whose antipads merge into one cut" % n_slot in res["slots"][0], said)
res, said = pgate(planes(l2holes=pthvoid, drilled=[(25.0, 13.65)]), [])
case("plane bounds: the void of a through-hole pad alone is no cut", res["slots"] == [] and any(t.startswith("plane slot bounds L2: 0 slots of merged antipads") and "; 0 rows" in t for t in said), said)
res, said = pgate(planes(), [via("N%d" % k, 14.0 + 0.9 * k, 1.2) for k in range(3)])      # L5 holds no pour there: its copper begins 1.05 mm beyond the antipads
case("plane bounds: three vias where a layer holds no pour are a slot on the plane they cut (L2) and nothing on the layer they do not cut (L5)",
     res["slots"] == [] and any(t.startswith("plane slot bounds L2: 1 slots of merged antipads") for t in said) and any(t.startswith("plane slot bounds L5: 0 slots of merged antipads") and "; 0 rows" in t for t in said), said)
# review P, P2: a length was the longer side of a box, so a row at 45 degrees could run 8.7 mm under the bound of 6.5
s45 = 2 ** -0.5; diag = lambda n, pitch: [via("N%d" % k, 8.0 + k * pitch * s45, 12.0 + k * pitch * s45) for k in range(n)]
n45 = next(n for n in range(2, 40) if (n - 1) * 1.35 + ANTI > BD["row"]) + 1      # one via more than the fewest at 1.35 mm that are over the row bound end to end
res, said = pgate(planes(), diag(n45, 1.35))
boxside = (n45 - 1) * 1.35 * s45 + ANTI
case("plane bounds: %d new vias 1.35 mm apart on a diagonal fail as a row by their length end to end (the longer side of their box, %.2f mm, is under the bound)" % (n45, boxside),
     boxside < BD["row"] and len(res["slots"]) == 1 and res["slots"][0].startswith("FAIL L2 slot row (") and "a row of %d vias in %d cuts" % (n45, n45) in res["slots"][0]
     and "%.2f mm long" % ((n45 - 1) * 1.35 + ANTI) in res["slots"][0], said)
n45s = next(n for n in range(2, 40) if (n - 1) * 1.0 + ANTI > BD["length"]); res, said = pgate(planes(), diag(n45s, 1.0))
area45 = float(res["slots"][0].split("one cut of ")[1].split(" mm2")[0]) if len(res["slots"]) == 1 and "one cut of " in res["slots"][0] else 99.0
case("plane bounds: %d new vias 1.0 mm apart on a diagonal fail as a slot by its length end to end alone (its area and the longer side of its box are under the bounds)" % n45s,
     len(res["slots"]) == 1 and res["slots"][0].startswith("FAIL L2 slot (") and area45 < BD["area"] and (n45s - 1) * s45 + ANTI < BD["length"], said)
sq5 = [(0.0, 0.0), (3.0, 0.0), (3.0, 4.0), (0.0, 4.0)]
case("caliper: a 3 x 4 rectangle is 5 long (its diagonal), a point 0, and a point inside the hull changes nothing",
     abs(PL.SLOT.caliper(sq5) - 5.0) < 1e-9 and PL.SLOT.caliper([(1.0, 1.0)]) == 0.0 and abs(PL.SLOT.caliper(sq5 + [(1.5, 2.0), (1.0, 3.0)]) - 5.0) < 1e-9)
# review P, P5: no case held the length bound (the "length" case's five vias are over the area too), nor the growth of a named item in length alone
n_len = next(n for n in range(2, 40) if (n - 1) * 1.0 + ANTI > BD["length"]); res, said = pgate(planes(), vrow(n_len, 1.0))
area_len = float(res["slots"][0].split("one cut of ")[1].split(" mm2")[0]) if len(res["slots"]) == 1 and "one cut of " in res["slots"][0] else 99.0
case("plane bounds: %d new vias 1.0 mm apart in a line fail by the slot's length alone (its area is under the bound)" % n_len,
     len(res["slots"]) == 1 and res["slots"][0].startswith("FAIL L2 slot (") and "%d vias whose antipads merge into one cut" % n_len in res["slots"][0] and area_len < BD["area"], said)
oblong = lambda w, h: ([(10.0, 10.0), (10.0 + w, 10.0), (10.0 + w, 10.0 + h), (10.0, 10.0 + h)], [(10.3, 10.3, "A", "via", 0.3), (10.0 + w - 0.3, 10.0 + h - 0.3, "B", "via", 0.3)])
big = (1.2, BD["length"] + 1.0); longer = (1.0, BD["length"] + 1.5)      # the second holds less area than the first and is 0.5 mm longer
name_of = lambda w, h: ((("L2",), "slot", (10.3, 10.3), round(w * h + 0.005, 2), round(math.hypot(w, h) + 0.005, 2), "a test's standing slot"),)
r_same = PL.SLOT.bounds("L2", [oblong(*big)], named=name_of(*big)); r_long = PL.SLOT.bounds("L2", [oblong(*longer)], named=name_of(*big))
case("plane bounds: a named slot that grows in length alone (its area no larger than named) fails over its named measure",
     r_same["fails"] == [] and r_same["stale"] == [] and longer[0] * longer[1] < big[0] * big[1] and len(r_long["fails"]) == 1 and "over its named measure" in r_long["fails"][0], (r_same["fails"], r_long["fails"]))
# review Q, Q3: no case held the closing of antipads through a web the filler prunes (cuts(): CLOSE): with it off, vias 1.2 mm apart are a row
# of single cuts, and a row may be 6.5 mm long where a slot may be 4.0
n_close = next(n for n in range(2, 40) if (n - 1) * 1.2 + ANTI > BD["length"]); res, said = pgate(planes(), vrow(n_close, 1.2))
case("plane bounds: %d new vias 1.2 mm apart, their antipads 0.1 mm from each other, are one cut (the filler prunes the webs) and fail as a slot by its length; as a row of %d cuts they would pass" % (n_close, n_close),
     (n_close - 1) * 1.2 + ANTI < BD["row"] and len(res["slots"]) == 1 and res["slots"][0].startswith("FAIL L2 slot (") and "%d vias whose antipads merge into one cut" % n_close in res["slots"][0], said)
# review Q, Q1: the crossing rule read holes while the bounds read cuts. Two vias 1.25 mm apart with a line of another net between them failed in
# open copper and passed where their cut opens to the plane's outer edge or to a pour's edge (no hole holds it)
mm_in = lambda t: float(t.split("centre line ")[1].split(" mm")[0])
pair = lambda x, y: [via("X", x, y), via("Y", x + 1.25, y)]; thru = lambda x, y, layer="F.Cu", net="Z", dx=0.625: trk(net, [(x + dx, y - 2), (x + dx, y + 2)], layer)
res_o, said = pgate(planes(), pair(20.0, 15.0), thru(20.0, 15.0)); res_e, said_e = pgate(planes(), pair(0.70, 15.0), thru(0.70, 15.0))
case("plane crossing: a line of a third net between two new vias 1.25 mm apart fails in open copper, once (their cut is the hole: judged as that slot alone)",
     len(res_o["slots"]) == 1 and res_o["slots"][0].startswith("FAIL L2 slot (") and " Z " in res_o["slots"][0] and res_o["slots"][0].endswith("in the slot"), said)
case("plane crossing: the same pair and line with the first via 0.70 mm from the plane's outer edge fail the same way, by the same length of line (their cut opens to the edge: no hole holds it)",
     len(res_e["slots"]) == 1 and res_e["slots"][0].startswith("FAIL L2 slot (") and " Z " in res_e["slots"][0] and "a cut of merged antipads that no hole holds" in res_e["slots"][0]
     and len(res_o["slots"]) == 1 and abs(mm_in(res_e["slots"][0]) - mm_in(res_o["slots"][0])) < 0.021, (res_e["slots"], res_o["slots"], said_e[-6:]))
res, said = pgate(planes(), pair(20.0, 3.5), thru(20.0, 3.5, "B.Cu"))      # the L5 pour's leg begins at y 2.8
case("plane crossing: the same at the edge of an L5 pour, the line on B.Cu, fails on L5", any(t.startswith("FAIL L5 slot (") and " Z " in t and "no hole holds" in t for t in res["slots"]), said)
res, said = pgate(planes(), [via("X", 0.70, 15.0), via("Y", 2.20, 15.0)], thru(0.70, 15.0, dx=0.75))
case("plane crossing: with the two vias 1.5 mm apart at that edge the web stands (two cuts of one via) and the line passes", res["slots"] == [], said)
res, said = pgate(planes(), pair(0.70, 15.0), trk("X", [(0.70, 15.0), (1.95, 15.0)]))
case("plane crossing: a line of the cut's own net from barrel to barrel at that edge passes", res["slots"] == [] and not any(t.startswith("WARN") for t in said), said)
mm_e = mm_in(res_e["slots"][0]) if len(res_e["slots"]) == 1 else 9.0
cross = lambda mm, at=(0.70, 15.0), layer="F.Cu": (("L2", layer, "Z", at, round(mm + 0.005, 2), "a test's standing line"),)
PL.SLOT.NAMED_CROSS = cross(mm_e); res, said = pgate(planes(), pair(0.70, 15.0), thru(0.70, 15.0))
case("plane crossing: a standing line over a cut that no hole holds, named with its measure, passes and is counted", res["slots"] == [] and any("; 1 standing crossings named" in t for t in said) and "plane slot check: 0 failures" in said[-1], said)
res, said = pgate(planes(), pair(0.70, 15.0), thru(0.70, 15.0) + thru(0.70, 15.0, dx=0.60))
case("plane crossing: a second line of the named net over that cut fails both lines over the named measure", len(res["slots"]) == 2 and all("over its named measure" in t and " Z " in t for t in res["slots"]), said)
res, said = pgate(planes(), pair(0.70, 15.0), thru(0.70, 15.0, net="W"))
case("plane crossing: a line of another net than the named one over that cut fails, and the entry is then not needed", len(res["slots"]) == 1 and " W " in res["slots"][0] and sum("is not needed" in t for t in said) == 1, said)
PL.SLOT.NAMED_CROSS = cross(mm_e, layer="L3"); res, said = pgate(planes(), pair(0.70, 15.0), thru(0.70, 15.0))
case("plane crossing: an entry for another layer names nothing", len(res["slots"]) == 1 and " Z " in res["slots"][0], said)
PL.SLOT.NAMED_CROSS = cross(mm_e + 0.5); res, said = pgate(planes(), pair(0.70, 15.0), thru(0.70, 15.0))
case("plane crossing: an entry that gives 0.5 mm more than the board holds fails", len(res["slots"]) == 1 and "NAMED_CROSS entry" in res["slots"][0] and "more than the board holds" in res["slots"][0], said)
PL.SLOT.NAMED_CROSS = cross(mm_e); res, said = pgate(planes(), pair(0.70, 15.0), [])
case("plane crossing: an entry with no line over its cut is not needed: printed as a failure of the gate, not a reason to take a link off",
     res["slots"] == [] and sum("is not needed" in t and t.startswith("FAIL plane slot crossing") for t in said) == 1 and "plane slot check: 1 failures" in said[-1], said)
PL.SLOT.NAMED_CROSS = cross(mm_in(res_o["slots"][0]) if len(res_o["slots"]) == 1 else 9.0, at=(20.0, 15.0)); res, said = pgate(planes(), pair(20.0, 15.0), thru(20.0, 15.0))
case("plane crossing: an entry names a line over a cut that no hole holds alone: over a hole the line fails with the entry too", len(res["slots"]) == 1 and res["slots"][0].endswith("in the slot"), said)
PL.SLOT.NAMED = real_named; PL.SLOT.NAMED_CROSS = real_cross
r_cross = [PL.SLOT.judge(pl_, [], {}) for pl_ in PL.SLOT.ADJ]
case("plane crossing: on a plane without its voids every entry of NAMED_CROSS is not needed (%d entries), and each names a plane, a layer next to it, a net, a via, a measure and a reason" % len(real_cross),
     sum(len(r["stale"]) for r in r_cross) == len(real_cross) and all(len(e) == 6 and e[1] in PL.SLOT.ADJ[e[0]] and e[4] >= PL.SLOT.MIN_IN and len(e[5]) > 20 for e in real_cross), r_cross)
r_real = [PL.SLOT.bounds(pl_, []) for pl_ in PL.SLOT.ADJ]
case("plane bounds: on a plane without its voids every entry of NAMED is not needed (%d entries, each plane it names)" % len(real_named),
     sum(len(r["stale"]) for r in r_real) == sum(len(e[0]) for e in real_named) and all(len(e) == 6 and e[1] in ("slot", "row") and len(e[5]) > 20 for e in real_named), r_real)

# run s10a, the slot retry (retry.py; item J3 of the open-links study scope3): a link the plane slot gate refused came off and stayed open. Now the
# place the gate names is barred and the link is searched again, and the gate judges the new way like the first. The cases drive retry.judged(),
# the function f9joint.py takes every link by, with the slot gate itself (planes.py on made-up planes) as the judge and a search that offers
# its ways in a fixed order and leaves out the barred ones
import retry as RT
from shapely.geometry import LineString as _LS
PL.SLOT.NAMED = (); PL.SLOT.NAMED_CROSS = ()
res, said = pgate(planes(), pair(20.0, 15.0), thru(20.0, 15.0)); s_x = RT.slot_of(res["slots"][0]) if len(res["slots"]) == 1 else None
res_b, said = pgate(planes(), vrow(n_slot, 0.9)); res_r, said = pgate(planes(), vrow(n_row, 1.35)); res_l5, said = pgate(planes(), pair(20.0, 3.5), thru(20.0, 3.5, "B.Cu", net="~{N}"))
s_b = RT.slot_of(res_b["slots"][0]) if len(res_b["slots"]) == 1 else None; s_r = RT.slot_of(res_r["slots"][0]) if len(res_r["slots"]) == 1 else None
s_5 = [RT.slot_of(t) for t in res_l5["slots"] if t.startswith("FAIL L5 slot (")]
case("slot retry: the slot gate's own FAIL lines give the place to bar: the slot's box with the layer and net of the line across it (F.Cu, and B.Cu over an L5 cut), a slot over a size bound its box alone; a row over its length gives none",
     s_x is not None and s_x[1] == (0, "Z") and s_x[0][0] < 20.0 and s_x[0][1] > 21.25 and s_x[0][2] < 15.0 < s_x[0][3] and s_b is not None and s_b[1] is None and s_b[0][1] - s_b[0][0] > BD["length"]
     and len(res_r["slots"]) == 1 and res_r["slots"][0].startswith("FAIL L2 slot row (") and s_r is None and len(s_5) == 1 and s_5[0][1] == (2, "~{N}"), (res["slots"], res_b["slots"], res_r["slots"], res_l5["slots"]))
case("slot retry: a FAIL line that names no slot's box (an entry that gives more than the board holds, a leg, another gate) gives no place and so no bar",
     RT.slot_of("FAIL plane slot bounds: the entry of a test gives 4.5 mm2 and 4 mm, more than the board holds (3.95 mm2, 4.00 mm)") is None
     and RT.slot_of("FAIL L5 leg VBUSP S -> LD: minimum cut 2.6 mm at (175.4..179.4, 131.6..132.8)") is None and RT.slot_of("FAIL escape: Q3.4 is walled in") is None)
_REACH = 0.3 + PL.ANTIPAD + 0.05; _DISCS = (0.15, 0.3)
case("slot retry: the bars. The link's own line across: its layer is shut to lines in the slot's box, once. Another net's line across or a size bound: the link's vias within an antipad's reach of the box "
     "are barred by a disc of 0.15 mm, then 0.3 mm, then the box is; a via out of reach is not barred and the box is taken at once",
     RT.slot_bars(((1.0, 2.0, 3.0, 4.0), (0, "Z")), "Z", [(1.5, 3.5)], 0, _DISCS, _REACH) == [("trk", 0, 1.0, 2.0, 3.0, 4.0)]
     and RT.slot_bars(((1.0, 2.0, 3.0, 4.0), (0, "Z")), "Z", [], 1, _DISCS, _REACH, have=[("trk", 0, 1.0, 2.0, 3.0, 4.0)]) == []
     and RT.slot_bars(((1.0, 2.0, 3.0, 4.0), (0, "Z")), "X", [(1.5, 3.5), (9.0, 9.0)], 0, _DISCS, _REACH) == [("disc", 1.5, 3.5, 0.15)]
     and RT.slot_bars(((1.0, 2.0, 3.0, 4.0), None), "X", [(1.5, 3.5)], 1, _DISCS, _REACH) == [("disc", 1.5, 3.5, 0.3)]
     and RT.slot_bars(((1.0, 2.0, 3.0, 4.0), None), "X", [(1.5, 3.5)], 2, _DISCS, _REACH) == [("box", 1.0, 2.0, 3.0, 4.0)]
     and RT.slot_bars(((1.0, 2.0, 3.0, 4.0), None), "X", [(9.0, 9.0)], 0, _DISCS, _REACH) == [("box", 1.0, 2.0, 3.0, 4.0)]
     and RT.via_bars([(1.0, 2.0, 3.0, 4.0)], [(1.5, 3.5)], 0, _DISCS, _REACH) == [("disc", 1.5, 3.5, 0.15)])


def drive(net, ways, standing_vias=(), standing_tracks=(), env={}, tries=3, gate="slots", P=None):
    """One link of net taken by retry.judged() as f9joint.py takes it, with f9joint.py's own pieces: the setting retry.on(env), the place to bar
    retry.place() and the bars retry.bars(). ways: the search's ways in its order of choice, each (vias [(x, y)], lines [(layer index, a, e)]); the
    search lays the first one no bar shuts. The judge is one plane gate (gate) on the plan as it stands. Returns (taken, the ways laid, the
    gate's verdict on each, the bars set, the link's copper left on the plan)."""
    state = dict(vias=[], tracks=[]); bars = []; laid = []; verdicts = []; lname = ("F.Cu", "L3_SIG", "B.Cu")

    def barred(w):
        for x, y in w[0]:
            if any((q[0] == "disc" and math.hypot(x - q[1], y - q[2]) <= q[3] + 1e-9) or (q[0] == "box" and q[1] - _REACH <= x <= q[2] + _REACH and q[3] - _REACH <= y <= q[4] + _REACH) for q in bars): return True
        return any(q[0] == "trk" and q[1] == k and _LS([a_, e_]).intersects(box(q[2], q[4], q[3], q[5]).buffer(0.1)) for k, a_, e_ in w[1] for q in bars)

    def lay():
        w = next((w for w in ways if not barred(w)), None)
        if w is None: return False
        state["vias"] = [via(net, x, y) for x, y in w[0]]; state["tracks"] = [t for k, a_, e_ in w[1] for t in trk(net, [a_, e_], lname[k])]; laid.append(w); return True

    def judge():
        r_, _ = pgate(P or planes(), list(standing_vias) + state["vias"], list(standing_tracks) + state["tracks"]); verdicts.append(list(r_[gate]))
        return (("FAIL text", []) + RT.place(gate, r_[gate], RT.on(env))) if r_[gate] else None

    def refuse(why, again):
        set_ = [(v["x"], v["y"]) for v in state["vias"]]; state["vias"] = []; state["tracks"] = []
        new = RT.bars(why, net, set_, again, tries, _DISCS, _REACH, bars)
        bars.extend(new); return bool(new)

    return RT.judged(lay, judge, refuse, tries), laid, verdicts, bars, state


Yv = [via("Y", 21.2, 15.0)]; Zl = trk("Z", [(20.6, 13), (20.6, 17)])
via_ways = [([(20.0, 15.0)], []), ([(19.9, 15.0)], []), ([(19.7, 15.0)], [])]      # 1.2, 1.3 and 1.5 mm from the standing via of Y: the web stands from 1.301 mm (0.2 mm of copper)
took, laid, verdicts, bars, state = drive("X", via_ways, Yv, Zl)
case("slot retry: a link whose via merges with a standing via under another net's line is refused, its via is barred 0.15 mm round where it stood, and the next way (1.5 mm off the standing via) is judged and taken",
     took and [w[0][0] for w in laid] == [(20.0, 15.0), (19.7, 15.0)] and len(verdicts) == 2 and len(verdicts[0]) == 1 and " Z " in verdicts[0][0] and verdicts[1] == [] and bars == [("disc", 20.0, 15.0, 0.15)]
     and [(v["x"], v["y"]) for v in state["vias"]] == [(19.7, 15.0)], (took, laid, verdicts, bars))
took0, laid0, verdicts0, bars0, state0 = drive("X", via_ways, Yv, Zl, env={"S7_SLOTRETRY": "0"})
case("slot retry: with the retry off (S7_SLOTRETRY=0, the loop as it was) the same link is refused once and stays open with no bar set",
     not took0 and len(laid0) == 1 and len(verdicts0) == 1 and bars0 == [] and state0["vias"] == [], (took0, laid0, verdicts0, bars0))
Wv = Yv + [via("W", 18.8, 15.0)]; Zl2 = Zl + trk("Z", [(19.4, 13), (19.4, 17)])
wall_ways = [([(20.0, 15.0)], []), ([(19.8, 15.0)], []), ([(20.3, 15.0)], []), ([(19.6, 15.0)], [])]      # every site between the two standing vias merges with one of them under a line of Z
took, laid, verdicts, bars, state = drive("X", wall_ways, Wv, Zl2)
case("slot retry: where every way the search finds merges with a standing via under another net's line, each way laid is judged, the gate refuses each, and the link ends open with none of its copper on the plan "
     "(a retried way is not taken on trust)",
     not took and len(laid) >= 3 and len(verdicts) == len(laid) and all(len(v) >= 1 for v in verdicts) and state["vias"] == [] and state["tracks"] == [] and any(q[0] == "box" for q in bars), (took, laid, verdicts, bars))
slot2 = [via("Y", 21.2, 15.0), via("V", 20.0, 15.0)]      # a standing slot of two vias, under the bounds, no line across it
line_ways = [([], [(0, (20.6, 13.0), (20.6, 17.0))]), ([], [(1, (20.6, 13.0), (20.6, 17.0))]), ([], [(0, (23.0, 13.0), (23.0, 17.0))])]      # across the slot on F.Cu, across it on L3, round it on F.Cu
took, laid, verdicts, bars, state = drive("X", line_ways, slot2)
case("slot retry: a link whose own line runs across a standing slot is refused and F.Cu is shut to lines in the slot's box; the next way crosses the slot on L3 and the gate refuses that too (the bar was one layer's, "
     "the judgment is the gate's); the third way, round the slot, is taken",
     took and [w[1][0][0] for w in laid] == [0, 1, 0] and laid[-1][1][0][1] == (23.0, 13.0) and len(verdicts) == 3 and "F.Cu X " in verdicts[0][0] and "L3 X " in verdicts[1][0] and verdicts[2] == []
     and [q[:2] for q in bars] == [("trk", 0), ("trk", 1)], (took, laid, verdicts, bars))
calls = []
took = RT.judged(lambda: calls.append("lay") or True, lambda: calls.append("judge") or ("a gate's reason",), lambda why, again: calls.append("refuse %d" % again) or True, 2)
case("slot retry: judged() lays at most 1 + tries ways, judges every one, and gives False when the gates named the last one too, whatever refuse() answers",
     took is False and calls == ["lay", "judge", "refuse 0", "lay", "judge", "refuse 1", "lay", "judge", "refuse 2"], calls)
calls = []
took = RT.judged(lambda: calls.append("lay") or len(calls) < 3, lambda: calls.append("judge") or ("a gate's reason",), lambda why, again: calls.append("refuse") or True, 5)
case("slot retry: when the search finds no way after a refusal the link is open, and nothing is judged that was not laid", took is False and calls == ["lay", "judge", "refuse", "lay"], calls)
case("slot retry: the setting. retry.on() is the one reading of S7_SLOTRETRY: on when it is unset or anything but 0, off at 0 (review V, V5: the default turned off in f9joint.py passed every case)",
     RT.on({}) is True and RT.on({"S7_SLOTRETRY": "1"}) is True and RT.on({"S7_SLOTRETRY": "0"}) is False, [RT.on({}), RT.on({"S7_SLOTRETRY": "0"})])
import ast as _ast
_f9 = _ast.parse(open(os.path.join(HERE, "f9joint.py")).read()); _fn = {n.name: n for n in _ast.walk(_f9) if isinstance(n, _ast.FunctionDef)}
_calls = lambda node: {_ast.unparse(c.func) for c in _ast.walk(node) if isinstance(c, _ast.Call)}
_set = [_ast.unparse(n.value) for n in _f9.body if isinstance(n, _ast.Assign) and any(isinstance(t, _ast.Name) and t.id == "SLOTRETRY" for t in n.targets)]
case("slot retry: f9joint.py takes its setting, its place to bar and its bars from retry.py, the pieces the cases above drive: SLOTRETRY is retry.on(os.environ) and set once, "
     "oracle() asks retry.place(), refuse() asks retry.bars() and judged() takes every link; the file reads S7_SLOTRETRY nowhere else (review V, V5)",
     _set == ["retry.on(os.environ)"] and "retry.place" in _calls(_fn["oracle"]) and "retry.bars" in _calls(_fn["refuse"]) and "retry.judged" in _calls(_fn["greedy"])
     and "S7_SLOTRETRY\"" not in open(os.path.join(HERE, "f9joint.py")).read().replace("S7_SLOTRETRY=0", ""), (_set, sorted(_calls(_fn["oracle"]))[:12]))
PL.SLOT.NAMED = real_named; PL.SLOT.NAMED_CROSS = real_cross

# run s10b, review V, V6: the MCU fan-out gate (fanout_report.py --check) was outside the loop and outside vcheck.sh, and plan a3 of run s10a set two vias
# that failed it in the build's preflight. planes.py now holds its two plane rules; the loop bars a box round the escape a link's via merged with.
_esc = via("E", 20.0, 15.0); _escs = [(94, "E", 20.0, 15.0, 0.6, True)]
_PF = lambda: planes([_esc], l2holes=[list(PL.antipad(_esc).exterior.coords)[:-1]], escs=_escs)
r9, s9 = pgate(_PF(), [_esc, via("X", 20.9, 15.0)]); r9b, _ = pgate(_PF(), [_esc, via("X", 21.5, 15.0)]); r9c, _ = pgate(_PF(), [_esc, via("GND", 20.9, 15.0)]); r9d, _ = pgate(_PF(), [_esc])
case("fan-out: a plan's via 0.9 mm from a drawn escape of another net merges antipads with it (the gate's web, 0.3 + 0.25 a side) and stands in one hole of the L2 fill with it, in the gate's own words; "
     "1.5 mm off it passes; a ground via is no barrel in a ground plane's web; the escape alone passes",
     r9["fanout"] == ["FAIL pin 94 E: the via at (20.00, 15.00) merges antipads with X (20.90, 15.00)", "FAIL pin 94 E: the via at (20.00, 15.00) stands in one hole of the L2 fill with X (20.90, 15.00)"]
     and r9b["fanout"] == [] and not any("merges" in t for t in r9c["fanout"]) and r9d["fanout"] == [], (r9["fanout"], r9b["fanout"], r9c["fanout"]))
case("fan-out: the place to bar is a box round the escape, 0.7 mm a side (1.30 mm with an antipad's reach); other gates' lines give no escape box",
     RT.place("fanout", r9["fanout"], True) == ([(19.3, 20.7, 14.3, 15.7)], None) and RT.place("whole", ["FAIL L5 pour"], True) == ([], None), RT.place("fanout", r9["fanout"], True))
fan_ways = [([(20.9, 15.0)], []), ([(21.05, 15.0)], []), ([(21.1, 15.0)], []), ([(21.5, 15.0)], [])]
took, laid, verdicts, bars, state = drive("X", fan_ways, [_esc], gate="fanout", P=_PF())
case("fan-out: a link whose via merges with a drawn escape is refused, its via barred 0.15 mm round where it stood; the next way the bar leaves (1.1 mm off the escape, a web of 0) is judged and refused too, "
     "and the next after its 0.3 mm bar (1.5 mm off the escape) is taken",
     took and [w[0][0] for w in laid] == [(20.9, 15.0), (21.1, 15.0), (21.5, 15.0)] and [len(v) > 0 for v in verdicts] == [True, True, False] and bars == [("disc", 20.9, 15.0, 0.15), ("disc", 21.1, 15.0, 0.3)], (took, laid, bars))
# review W, W3: a ground via is no barrel in a plane's web, but it cuts a hole in an L5 pour like any other net's, so it may stand in one hole with a
# drawn escape there (the mutant that left GND barrels out of the hole rule passed 10 of KiCad's failing probes and every case)
_e5 = via("E", 35.0, 8.0); _P5 = lambda: planes([_e5], holes=[_e5], escs=[(95, "E", 35.0, 8.0, 0.6, True)])
r10, _ = pgate(_P5(), [_e5, via("GND", 35.9, 8.0)]); r10b, _ = pgate(_P5(), [_e5, via("GND", 37.5, 8.0)])
case("fan-out: a ground via 0.9 mm from a drawn escape in an L5 pour stands in one hole of the L5 fill with it, in the gate's own words, and merges no web; 2.5 mm off it passes",
     r10["fanout"] == ["FAIL pin 95 E: the via at (35.00, 8.00) stands in one hole of the L5 fill with GND (35.90, 8.00)"] and r10b["fanout"] == [], (r10["fanout"], r10b["fanout"]))
# review W, W3: fanout_report.antipad() grows a land by 0.15 mm inside the MCU courtyard's box and by 0.25 outside; the swapped mutant passed every case
def _pcourt(escs, base):
    P = planes(base, escs=escs); P.fan_area = (14.0, 11.0, 26.0, 19.0); return P
_merge = lambda res: [t for t in res["fanout"] if "merges" in t]
_ei, _eo = via("E", 20.0, 15.0), via("E", 32.0, 15.0)
r11i, _ = pgate(_pcourt([(96, "E", 20.0, 15.0, 0.6, True)], [_ei]), [_ei, via("X", 21.0, 15.0)])
r11o, _ = pgate(_pcourt([(97, "E", 32.0, 15.0, 0.6, True)], [_eo]), [_eo, via("X", 33.0, 15.0)])
case("fan-out: two 0.6 mm vias 1.0 mm apart inside the MCU courtyard's box keep a web (0.3 + 0.15 a side) and merge 1.0 mm apart outside it (0.3 + 0.25 a side)",
     _merge(r11i) == [] and _merge(r11o) == ["FAIL pin 97 E: the via at (32.00, 15.00) merges antipads with X (33.00, 15.00)"], (_merge(r11i), _merge(r11o)))
# review W, W2: vcheck.sh read VIRTUAL BOARD PASS with via-limit OVER lines (plan n1 of run s10b: FC_RESET 10 vias, RX0 9); its verdict is verdict.sh
_vd = tempfile.mkdtemp()
try:
    def _verdict(viacount):
        logs = dict(esc="escape check: 0 walled\n", bus="bus: 0\n", held="held: 0\n", check="BREACHES 0\n", via="via: 0\n", fire="fire: 0\n",
                    joints="0 acute joints, 0 pairs on own copper\n", planes="virtual planes: L5 leg 0 FAIL, L5 pours whole 0 FAIL, plane slots 0 FAIL, MCU fan-out 0 FAIL\n", viacount=viacount)
        for k, t in logs.items(): open(os.path.join(_vd, k + ".log"), "w").write(t)
        r = subprocess.run(["sh", os.path.join(HERE, "verdict.sh"), _vd], capture_output=True, text=True); return r.returncode, r.stdout
    ok_ = _verdict("TX0                  3 vias between two parts (U18 - J18), limit 6: ok\nvia count: 1 nets, 0 over their limit or in need of an entry\n")
    over = _verdict("FC_RESET             10 vias between two parts (R1 - SW2), limit 6: OVER\nvia count: 1 nets, 1 over their limit or in need of an entry\n")
    entry = _verdict("INH_EN1              8 vias between two parts (Q7 - Q9), limit 6: NEEDS A NAMED ENTRY (8, most 8)\nvia count: 1 nets, 1 over their limit or in need of an entry\n")
    none_ = _verdict("")
    case("vcheck verdict: a via count OVER its limit fails the virtual board (review W, W2), a count that needs a named entry stays a note, a clean count passes, an unread count fails",
         ok_[0] == 0 and "VIRTUAL BOARD PASS" in ok_[1] and over[0] == 1 and "VIRTUAL BOARD FAIL" in over[1] and "via counts over their limit 1" in over[1]
         and entry[0] == 0 and "VIRTUAL BOARD PASS" in entry[1] and none_[0] == 1 and "via counts over their limit unread" in none_[1], (ok_, over, entry, none_))
finally: shutil.rmtree(_vd, ignore_errors=True)
import buses_lim as BLM


def stops(text):
    try: BLM.named(text); return False
    except AssertionError: return True


case("via limits by net (SWQ_NETLIM): 'A=6:8,~{B}=4' gives A 6 then 8 and ~{B} 4, nothing gives no net; a limit over the 8 a named entry may hold, limits that fall and a net without a limit stop the plan",
     BLM.named("A=6:8,~{B}=4") == {"A": (6, 8), "~{B}": (4,)} and BLM.named("") == {} and BLM.named(None) == {} and BLM.MOST == 8 and stops("A=6:9") and stops("A=8:6") and stops("A=") and stops("=6"))

# the via bars (viabar.py, viabar.txt): the VBUSP neck on L5 reads 2.8 mm of 2.8, and the loop steps a via 0.15 mm off a failure (review L, L1)
import viabar as VB
vix = lambda x: int(round((x - 100.0) / 0.05)); viy = lambda y: int(round((y - 100.0) / 0.05))


def shut(x, y, text=None):
    m = np.zeros((1200, 2000), np.uint32); VB.stamp(m, np.uint32(8), vix, viy, text); return bool(m[viy(y), vix(x)])


ring = [(177.50 + dx * 0.05, 131.20 + dy * 0.05) for dx in range(-3, 4) for dy in range(-3, 4)]      # every node within 0.15 mm of the standing via of ~{EFUSE_FLT}
cutbox = [(175.4 + i * 0.05, 131.3 + j * 0.05) for i in range(81) for j in range(31)]                 # the leg's minimum cut as the 0.05 mm reading gives it
case("via bars: viabar.txt shuts build b1's via place (177.50, 131.35) and every node within 0.15 mm of the standing via (177.50, 131.20)", shut(177.50, 131.35) and all(shut(x, y) for x, y in ring))
case("via bars: every node of the VBUSP leg's minimum cut (175.4..179.4, 131.3..132.8) is shut", all(shut(x, y) for x, y in cutbox), [q for q in cutbox if not shut(*q)][:5])
case("via bars: a node east of the neck (181.50, 131.20) and one north of it (177.50, 127.50) stay open", not shut(181.50, 131.20) and not shut(177.50, 127.50))
# plan pa's ten boxes (run s7u), in viabar.txt until run s7z: hand-drawn, wider than any measure
pa_list = "125,122.5,140,127.82;125,128.4,140,136;133.1,122,140,136;125,127.82,129.48,128.4;130.58,127.98,133.1,128.4;130.53,127.82,131.72,127.97;131.88,127.82,133.02,127.97;133.03,127.82,133.07,127.92;150,117.6,158,123.5;147.9,107.4,148.6,108.5"
case("via bars: with plan pa's ten boxes alone the same place is open (the list run s7w planned with)", len(VB.boxes(pa_list)) == 10 and not shut(177.50, 131.35, pa_list))
free = [(156.50, 118.50), (148.25, 108.00), (137.00, 124.00)]      # run s7z: places plan pa's boxes shut where one more via takes no leg under the limit (legprobe.py)
case("via bars: viabar.txt is the measured leg boxes alone: none of plan pa's ten boxes is in it, and three places they shut for no leg's sake are open",
     VB.PLAN_PA == 0 and not set(VB.boxes(pa_list)) & set(VB.boxes()) and all(shut(x, y, pa_list) for x, y in free) and not any(shut(x, y) for x, y in free), [q for q in free if shut(*q)])
m2 = [(180.60, 152.75), (182.70, 152.75), (181.50, 157.50), (182.00, 155.00)]      # review M, M2: one more via at each leaves the leg Q38 to U48 1.7, 1.9, 2.0 and 2.6 mm
u48cut = [(179.4 + i * 0.05, 152.7 + j * 0.05) for i in range(81) for j in range(3)]      # that leg's minimum cut as the gate prints it, HS2_G's via in it
case("via bars: viabar.txt shuts review M's four places in the VBUSP leg from Q38 to U48 and every node of that leg's minimum cut (179.4..183.4, 152.7..152.8)",
     all(shut(x, y) for x, y in m2 + u48cut), [q for q in m2 + u48cut if not shut(*q)][:5])
case("via bars: plan pa's ten boxes alone leave those four places open", not any(shut(x, y, pa_list) for x, y in m2))
strays = [(107.70, 128.40), (123.55, 132.15), (132.15, 136.60), (143.10, 127.65), (151.55, 135.70)]      # run s7y: failing nodes between passing points of the 0.25 mm grid
case("via bars: viabar.txt shuts five failing nodes that the 0.25 mm grid's boxes leave open (lines one node wide, found by legprobe.py nodes and outside)", all(shut(x, y) for x, y in strays), [q for q in strays if not shut(*q)])
case("via bars: a box shuts its edge nodes and nothing a node outside", shut(110.0, 110.0, "110,110,111,111") and shut(111.0, 111.0, "110,110,111,111") and not shut(111.05, 111.0, "110,110,111,111") and not shut(110.0, 109.95, "110,110,111,111"))

# the plane web (run s7z): a via keeps DRC's 0.2 mm of copper from another barrel's land, not the 1.30 mm of two antipads and a web; what a merged
# antipad does to a plane is the slot and leg gates' to judge (planes.py, the cases above)
import cal as CAL
case("web: the static map's web bar is its via clearance bar (cal.py: both DRC's 0.2 mm of copper), and the stock reading stays 1.30 mm for a replay",
     CAL.GATE["web"] == CAL.GATE["cvv"] and abs(0.3 + 0.3 + CAL.STOCK["web"] - 1.2999) < 1e-9)

# the ground fingers (gndfinger.py, run s7z): a card-edge ground finger that stands alone gets a via and an F.Cu line to it, or stays open by name
import gndfinger as GF
from shapely.geometry import LineString as _LS


def gfboard(tracks=(), fingers=((10.0, "GND"),)):
    """A 30 x 20 mm board with fingers of J1 lying along x at x 8.6..11.4 (the board's middle lies east, so the tongue's tip is west)."""
    rect = lambda x0, y0, x1, y1: [[[[x0, y0], [x1, y0], [x1, y1], [x0, y1]], []]]
    pads = [dict(ref="J1", pin=str(k), net=n, x=10.0, y=y, layers=["F.Cu"], pth=False, npth=False, drill=0.0, poly={"F.Cu": rect(8.6, y - 0.275, 11.4, y + 0.275)}) for k, (y, n) in enumerate(fingers)]
    pads.append(dict(ref="C1", pin="1", net="X", x=28.0, y=10.0, layers=["F.Cu"], pth=False, npth=False, drill=0.0, poly={"F.Cu": rect(27.8, 9.8, 28.2, 10.2)}))
    return dict(pads=pads, tracks=[dict(net="X", layer="F.Cu", w=0.2, x1=a[0], y1=a[1], x2=b[0], y2=b[1]) for a, b in tracks], vias=[], zones=[], edge=rect(0.0, 0.0, 30.0, 20.0))


def gfpick(d):
    w = GF.World(d, lambda x, y: False, 0.3, (), ("J1",), 0.3, 0.62); f = GF.alone(d, ("J1",))[0]
    return GF.pick(w, f["at"], f["home"]), w


def gfturns(line):
    out = []
    for a, b, c in zip(line, line[1:], line[2:]):
        out.append(abs((math.degrees(math.atan2(c[1] - b[1], c[0] - b[0]) - math.atan2(b[1] - a[1], b[0] - a[0])) + 180) % 360 - 180))
    return out


got, w = gfpick(gfboard())
case("ground finger: on a clear board the via stands straight in from the finger, its land 0.21 mm off the finger's end, one piece of line",
     got is not None and got["via"] == [11.95, 10.0] and got["line"] == [[10.0, 10.0], [11.95, 10.0]], got)
wall = [((12.2, 4.0), (12.2, 10.6))]      # another net's line across the way in, open to the south (higher y) of y 10.6
got, w = gfpick(gfboard(wall))
case("ground finger: past a wall of another net the line turns by 45 degrees only, runs 0.15 mm or more between turns, and its copper keeps 0.2 mm",
     got is not None and len(got["line"]) > 2 and all(abs(t - 45) < 1e-6 for t in gfturns(got["line"])) and all(math.dist(a, b) >= 0.15 - 1e-9 for a, b in zip(got["line"][1:], got["line"][2:]))
     and _LS(got["line"]).buffer(0.1).distance(_LS(wall[0]).buffer(0.1)) >= 0.2 and Point(*got["via"]).buffer(0.3).distance(_LS(wall[0]).buffer(0.1)) >= 0.2, got)
box_ = [((12.0, 7.0), (12.0, 13.0)), ((12.0, 7.0), (5.0, 7.0)), ((12.0, 13.0), (5.0, 13.0))]      # walled on every side but the tongue's tip
got, w = gfpick(gfboard(box_))
case("ground finger: walled in but for the way round the tongue's tip, the finger stays open (no line in the contact area; sites stand beyond the wall)",
     got is None and w.via_ok(14.0, 10.0) and w.line_at(7.0, 10.0, None) is False and w.line_at(9.0, 10.0, GF.alone(gfboard(box_), ("J1",))[0]["home"]), got)
got, w = gfpick(gfboard((), ((10.0, "GND"), (10.8, "X"))))
case("ground finger: the via's land keeps buses.VIA_CLEAR from a finger of another net",
     got is not None and Point(*got["via"]).buffer(0.3).distance(box(8.6, 10.525, 11.4, 11.075)) >= 0.3 and not w.via_ok(11.95, 10.5), got)
got, w = gfpick(gfboard()); d2 = gfboard(); d2["tracks"].append(dict(net="GND", layer="F.Cu", w=0.3, x1=10.0, y1=10.0, x2=13.0, y2=10.0))
case("ground finger: a finger that touches ground copper is not alone", len(GF.alone(gfboard(), ("J1",))) == 1 and GF.alone(d2, ("J1",)) == [])

# the leg probe (legprobe.py): review M, M2. The probe of run s7x read one leg at one hand-named place, and the second leg (Q38 to U48) stayed open
# to a via that leaves it 1.7 mm. Run s7y: a 0.25 mm grid cannot see the lines one node wide along which a leg at the limit fails
import legprobe as LP


def legboard(outline, parts, standing):
    return dict(zones=[dict(name="plan:L5 VBUSP 1", net="VBUSP", keepout=False, minw=0.2, rings={"L5_PWR": [[outline] + [list(PL.antipad(v).exterior.coords)[:-1] for v in standing]]})],
                pads=[dict(ref=r, net="VBUSP", x=x, y=y, drill=0.0) for r, x, y in parts], vias=[via("VBUSP", x + dx, y) for r, x, y in parts for dx in (-0.5, 0.5)] + list(standing), tracks=[])


# a source island, a leg east and a leg north, each 4.4 mm wide; a standing via of another net in the north leg alone leaves 3.3 mm there
fork = [(0, 0), (5, 0), (5, 0.8), (9, 0.8), (9, 0), (14, 0), (14, 6), (9, 6), (9, 5.2), (5, 5.2), (5, 6), (4.7, 6), (4.7, 10), (5, 10), (5, 15), (0, 15), (0, 10), (0.3, 10), (0.3, 6), (0, 6)]
fnow = legboard(fork, (("S", 2.5, 3), ("E", 11.5, 3), ("N", 2.5, 12.5)), [via("X", 3.4, 8.0)]); ffeed = {"VBUSP": ("S", ("E", "N"), ())}
fast = LP.measure(fnow, feed=ffeed); slow = LP.measure(fnow, gate=True, feed=ffeed)
spots = [(1.4, 8.0), (1.45, 8.05), (7.0, 3.0), (7.0, 1.2), (3.4, 9.0), (2.5, 1.0), (20.0, 3.0), (4.8, 8.0)]
got = {q: fast(*q) for q in spots}; own = {q: slow(*q) for q in spots}
case("leg probe: the cut by gridflow.c is the gate's own min_cut on the gate's own grid at every spot, leg by leg, and for four vias at once",
     got == own and fast.base == slow.base and fast.at(spots[:4]) == slow.at(spots[:4]) and PL.LEG.min_cut is LP.GATE[1] and PL.LEG.grid is LP.GATE[0], [(q, got[q], own[q]) for q in spots if got[q] != own[q]])
# review N, N1: that board has 44 edges and one antipad changes 48, so fast_grid never rastered a row by itself there (it does so when a quarter of
# the edges or fewer change), and three broken variants of the solver and the raster passed every case. A pour with nine standing vias (236 edges):
far = [(x + 50.0, y) for x, y in fork]; std9 = [via("X", 53.4, 8.0)] + [via("Y%d" % k, 50.0 + x, y) for k, (x, y) in enumerate(((1, 1), (4, 1), (1, 5), (4, 5), (10, 1.5), (13, 1.5), (10, 4.5), (13, 4.5)))]
f9 = legboard(far, (("S", 52.5, 3), ("E", 61.5, 3), ("N", 52.5, 12.5)), std9); P9 = PL.Planes(f9, cuts={"VBUSP": ("S", ("E", "N"), ())})
pour9 = lambda q: [r for name, net, l, rs in P9.fills([via("PROBE", *q)], [], f9["vias"]) for poly_ in rs for r in poly_]
spots9 = [(50.0 + x, y) for x, y in ((1.4, 8.0), (2.45, 8.05), (7.0, 3.0), (7.0, 1.2), (7.35, 4.15), (2.5, 9.3), (4.25, 7.1), (0.9, 6.5), (8.0, 2.05), (6.1, 4.95), (2.0, 2.0), (12.0, 3.65))]
rw0 = LP.ROWWISE[0]; off9 = []
for q in spots9:
    a9, b9 = LP.fast_grid(pour9(q)), LP.GATE[0](pour9(q))
    if tuple(a9[:4]) != tuple(b9[:4]) or bytes(a9[4]) != bytes(b9[4]): off9.append((q, sum(x != y for x, y in zip(a9[4], b9[4]))))
case("leg probe: on a pour of 236 edges fast_grid rasters the rows of the changed edges by itself (11 of 12 vias, 12 rows or more each) and gives the gate's own grid cell for cell",
     off9 == [] and LP.ROWWISE[0] - rw0 >= 11 * 12, (LP.ROWWISE[0] - rw0, off9))
fast9 = LP.measure(f9, feed={"VBUSP": ("S", ("E", "N"), ())}); slow9 = LP.measure(f9, gate=True, feed={"VBUSP": ("S", ("E", "N"), ())}); rw0 = LP.ROWWISE[0]
got9 = {q: fast9(*q) for q in spots9}; rw9 = LP.ROWWISE[0] - rw0; own9 = {q: slow9(*q) for q in spots9}
case("leg probe: on that pour the measure by the row-wise grid and gridflow.c is the gate's own at every spot, leg by leg",
     got9 == own9 and fast9.base == slow9.base and rw9 >= 11 * 12, (rw9, [(q, got9[q], own9[q]) for q in spots9 if got9[q] != own9[q]]))
# gridflow.c against the gate's solver on seeded random pours: most need a unit taken back along an edge (a flow that never cancels is short on them)
import random as _rnd
_r = _rnd.Random(7); keep_known = dict(LP.KNOWN); short_ = []; nflow = 0
for k in range(120):
    nx_ = ny_ = 12; m_ = bytearray(1 if _r.random() < 0.72 else 0 for _ in range(nx_ * ny_)); g_ = (1000.0 + k, 0.0, nx_, ny_, m_)
    src_ = [j * nx_ for j in range(ny_) if m_[j * nx_]]; dst_ = [j * nx_ + nx_ - 1 for j in range(ny_) if m_[j * nx_ + nx_ - 1]]
    if not src_ or not dst_: continue
    want_ = LP.GATE[1](g_, src_, dst_)[0]; nflow += want_ > 0
    if LP.flow_cut(g_, src_, dst_)[0] != want_: short_.append((k, LP.flow_cut(g_, src_, dst_)[0], want_))
LP.KNOWN.clear(); LP.KNOWN.update(keep_known)
case("leg probe: gridflow.c gives the gate's own min_cut on 120 seeded random pours (40 or more with a flow)", short_ == [] and nflow >= 40, (nflow, short_[:4]))


def fill_window(now_, feed_, x0, y0, x1, y1, path):
    """fill() over one window of a board (all else shut): (the nodes its file gives as failing, the nodes that fail one by one)."""
    quiet_ = sys.stdout; sys.stdout = open(os.devnull, "w")
    try: LP.fill(now_, path, feed=feed_, bars=[(-99, -99, 999, y0 - 0.01), (-99, y1 + 0.01, 999, 999), (-99, -99, x0 - 0.01, 999), (x1 + 0.01, -99, 999, 999)])
    finally: sys.stdout = quiet_
    f_ = LP.measure(now_, feed=feed_); nodes_ = [(round(i * 0.05, 2), round(j * 0.05, 2)) for i in range(int(round(x0 / 0.05)), int(round(x1 / 0.05)) + 1) for j in range(int(round(y0 / 0.05)), int(round(y1 / 0.05)) + 1)]
    return {q for q, rs in LP.rows_of([path]).items() if any(r[1] for r in rs)}, {q for q in nodes_ if any(r[2] for r in f_(*q))}, f_
case("leg probe: a via beside the standing one fails the north leg and not the east one; one in the east leg, which holds no via, passes both",
     got[(1.4, 8.0)][0][2] == 1 and got[(1.4, 8.0)][0][3]["N"] < 2.8 <= got[(1.4, 8.0)][0][3]["E"] and got[(7.0, 3.0)][0][2] == 0 and min(got[(7.0, 3.0)][0][3].values()) >= 2.8, got)
case("leg probe: a via that reaches no fed pour is no row", got[(20.0, 3.0)] == [], got[(20.0, 3.0)])
# one leg 4.0 mm wide with a standing via: one more via leaves it at the limit or under it, with its place
neck = [(0, 0), (5, 0), (5, 3), (4.5, 3), (4.5, 6), (5, 6), (5, 9), (0, 9), (0, 6), (0.5, 6), (0.5, 3), (0, 3)]
nnow = legboard(neck, (("S", 2.5, 1.5), ("N", 2.5, 7.5)), [via("X", 3.4, 4.5)]); nfeed = {"VBUSP": ("S", ("N",), ())}
work = tempfile.mkdtemp(prefix="planner_test_")
try:
    quiet = sys.stdout; sys.stdout = open(os.devnull, "w")
    try:
        LP.probe(nnow, work + "/c.tsv", 0.25, feed=nfeed); coarse = [tuple(map(float, q.split(","))) for q in LP.boxes([work + "/c.tsv"]).split(";") if q]
        n_open, n_block, n_single, n_bad = LP.fill(nnow, work + "/f.tsv", feed=nfeed, bars=coarse)
    finally: sys.stdout = quiet
    fine = [tuple(map(float, q.split(","))) for q in LP.boxes([work + "/f.tsv"], 0.02, 0.05).split(";") if q]
    lg = {(net, load): (c, n, nb) for net, load, (c, x, y), n, nb in LP.legs([work + "/c.tsv"], coarse)}; nfast = LP.measure(nnow, feed=nfeed)
    case("leg probe: the grid over the pour's own bounds finds the leg's failures with no place named, and its boxes shut every failing point of the grid",
         lg[("VBUSP", "N")][1] > 0 and lg[("VBUSP", "N")][0] < 2.8 and all(LP.inbox(x, y, coarse) for (x, y), rs in LP.rows_of([work + "/c.tsv"]).items() if any(r[1] for r in rs)), lg)
    case("leg probe: the 0.25 mm grid's boxes leave failing nodes open (lines one node wide), and fill finds them", n_bad > 0 and len(fine) > 0 and n_block > 0, (n_open, n_block, n_single, n_bad))
    nodes = [(round(i * 0.05, 2), round(j * 0.05, 2)) for i in range(-12, 113) for j in range(-12, 193)]; open_ = [q for q in nodes if not LP.inbox(q[0], q[1], coarse + fine)]
    miss = [q for q in open_[::5] if any(r[2] for r in nfast(*q))]
    case("leg probe: with fill's boxes no open node takes the leg under the limit (every 5th open node of the board, one by one)", miss == [] and len(open_) > 1000, miss[:5])
    case("leg probe: fill's boxes shut failing nodes alone (each box is a run of them, 0.02 mm round it)", all(any(r[2] for r in nfast(round(x0 + 0.02, 2), round(y0 + 0.02, 2))) and any(r[2] for r in nfast(round(x1 - 0.02, 2), round(y1 - 0.02, 2))) for x0, y0, x1, y1 in fine))
    # review N, N1: two broken variants of fill passed every case: a block judged by its first node alone, and a block by a feed judged at once
    in_file, alone_, _f = fill_window(nnow, nfeed, 3.5, 2.6, 4.2, 3.2, work + "/w1.tsv")
    blocks_ = {(round(x - (int(round(x / 0.05)) % 2) * 0.05, 2), round(y - (int(round(y / 0.05)) % 2) * 0.05, 2)) for x, y in alone_}
    case("leg probe: over a window at the edge of the failing places fill gives every node that fails alone and no other (some of them in blocks whose first node passes)",
         in_file == alone_ and len(alone_) > 20 and any(q not in alone_ for q in blocks_), (len(in_file), len(alone_), sorted(alone_ - in_file)[:4]))
    # the load's via A (1.5, 7.5) stands in the neck: four antipads on it take all its cells, the gate then feeds the load from the via by the source and the block
    # passes, while one via beside A leaves a leg of 1.6 to 2.1 mm
    tall = [(0, 0), (5, 0), (5, 3), (4.5, 3), (4.5, 9), (5, 9), (5, 12), (0, 12), (0, 9), (0.5, 9), (0.5, 3), (0, 3)]; tx = via("X", 3.4, 7.5)
    tnow = dict(zones=[dict(name="plan:L5 VBUSP 1", net="VBUSP", keepout=False, minw=0.2, rings={"L5_PWR": [[tall, list(PL.antipad(tx).exterior.coords)[:-1]]]})],
                pads=[dict(ref="S", net="VBUSP", x=2.5, y=1.5, drill=0.0), dict(ref="N", net="VBUSP", x=2.5, y=10.5, drill=0.0)],
                vias=[via("VBUSP", 2.0, 1.5), via("VBUSP", 3.0, 1.5), via("VBUSP", 2.5, 10.5), via("VBUSP", 1.5, 7.5), via("VBUSP", 2.5, 0.6), tx], tracks=[])
    in_file, alone_, tf = fill_window(tnow, nfeed, 1.2, 7.2, 1.8, 7.8, work + "/w2.tsv")
    at_once = tf.at([(1.6, 7.4), (1.65, 7.4), (1.6, 7.45), (1.65, 7.45)])
    case("leg probe: by a feed's via fill reads the nodes one by one: a block of four vias on the load's via passes at once (the feed moves) and three of its nodes fail alone; fill gives them",
         in_file == alone_ and not any(r[2] for r in at_once) and {(1.6, 7.4), (1.65, 7.4), (1.65, 7.45)} <= in_file and tf.by_feed(1.6, 7.4), (len(in_file), len(alone_), sorted(alone_ - in_file)[:4], at_once))
finally: shutil.rmtree(work, ignore_errors=True)

# the search (astar.c): a piece shorter than the least run only on a land
work = tempfile.mkdtemp(prefix="planner_test_")
try:
    lib = os.path.join(work, "astar.dylib"); subprocess.check_call(["cc", "-O2", "-shared", "-o", lib, os.path.join(HERE, "astar.c")])
    L = ctypes.CDLL(lib); L.search.restype = ctypes.c_long
    u8, f32, u16, i32 = (np.ctypeslib.ndpointer(t, flags="C_CONTIGUOUS") for t in (np.uint8, np.float32, np.uint16, np.int32))
    L.search.argtypes = [ctypes.c_int, ctypes.c_int, u8, f32, u8, f32, u16, u8, i32, ctypes.c_int, f32, ctypes.c_float, ctypes.c_float, ctypes.c_int, ctypes.c_float, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_long, i32, ctypes.c_long, ctypes.POINTER(ctypes.c_float)]
    NX = NY = 40; MINRUN = 3
    os.environ["PLANNER_WORK"] = work      # planlib loads the search from there
    import planlib as PLB

    class _Maps: pass
    _m = _Maps(); _m.Vd = np.zeros((PLB.NY, PLB.NX), np.uint64); _m.folV = np.zeros((PLB.NY, PLB.NX), np.uint64); _m._occ = lambda *a: None
    PLB.Plan.stamp_via(_m, {"bit": np.uint64(1)}, 150.0, 150.0, 0.6)
    _vd = lambda x, y: bool(_m.Vd[int(round((y - PLB.Y0) / PLB.P)), int(round((x - PLB.X0) / PLB.P))])
    case("web: a via of the plan shuts later vias under 0.80 mm from its centre and none at 0.80 or beyond (0.75 shut; 0.80, 0.85 and 1.25 open)",
         _vd(150.75, 150.0) and _vd(150.5, 150.55) and not _vd(150.80, 150.0) and not _vd(150.85, 150.0) and not _vd(151.25, 150.0), [_vd(150.0 + k, 150.0) for k in (0.75, 0.80, 0.85, 1.25)])

    # review O, O7: check.py printed the least plane web and judged it no more, and no case said so: the check of f80a39a (a web under 0.2 mm is a
    # breach) passed every case. A plan's via 0.85 mm from a standing via of another net: DRC's 0.25 mm of copper, no web between the antipads
    sq = lambda x0, y0, x1, y1: [[[[x0, y0], [x1, y0], [x1, y1], [x0, y1]], []]]
    os.makedirs(work + "/chk"); cnow = dict(tracks=[], vias=[dict(net="A", x=10.0, y=10.0, d=0.6, drill=0.3, top="F.Cu", bot="B.Cu")], pads=[],
                                            zones=[dict(name="mcu_escape", keepout=True, net="", layers=["F.Cu"], outline=sq(60, 60, 70, 70), fill={})],
                                            fps=[dict(ref=r, court=sq(80 + 3 * k, 80, 81 + 3 * k, 81)) for k, r in enumerate(("Y2", "Y3", "C89", "C90", "C91", "C92", "U13"))])
    json.dump(cnow, open(work + "/chk/now.json", "w")); json.dump([], open(work + "/chk/slots.json", "w")); json.dump({"B": dict(tracks=[], vias=[[10.85, 10.0]])}, open(work + "/chk/plan.json", "w"))
    r = subprocess.run([sys.executable, "-B", os.path.join(HERE, "check.py"), work + "/chk/plan.json", "g1", "40"], capture_output=True, text=True, env=dict(os.environ, SWQ_BASE=work + "/chk", SWQ_NETS="x"))
    case("check.py: a plan's via 0.85 mm from another net's via is no breach (0.25 mm of copper, hole to hole 0.55 mm); the web of -0.25 mm is printed and not judged",
         r.returncode == 0 and "\nBREACHES 0\n" in r.stdout and "min plane web -0.2500 " in r.stdout and "min hole to hole 0.5500 " in r.stdout, (r.stdout + r.stderr)[-400:])
    json.dump({"B": dict(tracks=[], vias=[[10.75, 10.0]])}, open(work + "/chk/plan.json", "w"))
    r = subprocess.run([sys.executable, "-B", os.path.join(HERE, "check.py"), work + "/chk/plan.json", "g1", "40"], capture_output=True, text=True, env=dict(os.environ, SWQ_BASE=work + "/chk", SWQ_NETS="x"))
    case("check.py: the same via 0.75 mm away is a breach on each of the three layers (0.15 mm of copper)", "\nBREACHES 3\n" in r.stdout and "gap 0.150 to A" in r.stdout, (r.stdout + r.stderr)[-400:])

    # run s10b (Michael's ruling 12-10): a line of buses.NARROW_NETS is 0.15 mm wide and may come to 0.15 mm of copper that is not a pour; every other
    # planned line keeps 0.2 mm. A board via of net A at (10, 10); a pour of net Z (a recipe zone) at (20..30, 0..5); lines 0.17 mm from each
    import cal as _cal
    _nn = sorted(_cal.NARROW)[0]; _wn = next(n for n in ("B", "Q", "W") if n not in _cal.NARROW)
    os.makedirs(work + "/chk2"); cnow2 = json.loads(json.dumps(cnow)); cnow2["zones"].append(dict(name="recipe z", keepout=False, net="Z", layers=["F.Cu"], outline=sq(20, 0, 30, 5), fill={"F.Cu": sq(20, 0, 30, 5)}))
    json.dump(cnow2, open(work + "/chk2/now.json", "w")); json.dump([], open(work + "/chk2/slots.json", "w"))
    def chk2(net, y, x0=8.0, x1=12.0):
        json.dump({net: dict(tracks=[[0, [[x0, y], [x1, y]]]], vias=[])}, open(work + "/chk2/plan.json", "w"))
        r_ = subprocess.run([sys.executable, "-B", os.path.join(HERE, "check.py"), work + "/chk2/plan.json", "g1", "40"], capture_output=True, text=True, env=dict(os.environ, SWQ_BASE=work + "/chk2", SWQ_NETS="x"))
        return r_.stdout + r_.stderr
    o_n = chk2(_nn, 10.0 + 0.3 + 0.075 + 0.17); o_w = chk2(_wn, 10.0 + 0.3 + 0.1 + 0.17); o_z = chk2(_nn, 5.0 + 0.075 + 0.17, 21.0, 29.0); o_n2 = chk2(_nn, 10.0 + 0.3 + 0.075 + 0.14)
    case("narrow rule: a line of a named open net is 0.15 mm wide and passes 0.17 mm from a via of another net; a line of any other net there is a breach (0.2 mm); "
         "the narrow line 0.17 mm from a pour is a breach (a pour keeps its own clearance), and 0.14 mm from the via is one",
         _cal.linew(_nn) == 0.15 and _cal.linew(_wn) == 0.2 and "\nBREACHES 0\n" in o_n and "\nBREACHES 1\n" in o_w and "gap 0.170 to A" in o_w
         and "\nBREACHES 1\n" in o_z and "gap 0.170 to Z" in o_z and "\nBREACHES 1\n" in o_n2 and "gap 0.140 to A" in o_n2, (o_n[-200:], o_w[-200:], o_z[-200:], o_n2[-200:]))

    # review N, N3: nothing tied viabar.txt to the copper its boxes were measured on. The list names the hash, mkbase.sh writes the base's, and a
    # plan on other copper stops before it reads the base
    os.makedirs(work + "/base0"); stale_env = dict(os.environ, PLANNER_WORK=work)

    def planner(copper_):
        if copper_ is None:
            if os.path.exists(work + "/base0/copper.txt"): os.remove(work + "/base0/copper.txt")
        else: open(work + "/base0/copper.txt", "w").write(copper_ + "\n")
        return subprocess.run([sys.executable, "-B", os.path.join(HERE, "f9joint.py"), "t", "{}"], capture_output=True, text=True, env=stale_env)
    r = planner("0123456789abcdef")
    case("viabar: the planner stops with one FAIL line when the base is other copper than the list's, and names both hashes",
         r.returncode == 1 and [t for t in r.stderr.splitlines() if t.startswith("FAIL")] == ["FAIL viabar: the leg boxes of viabar.txt were measured on copper %s and the base is copper 0123456789abcdef: "
                                                                                             "measure them again on this board (README, 'Leg boxes') before a plan" % VB.copper()], (r.stdout + r.stderr)[-400:])
    r = planner(None)
    case("viabar: a base without its copper hash stops the planner too", r.returncode == 1 and "FAIL viabar: the base " in r.stderr and "run mkbase.sh again" in r.stderr, (r.stdout + r.stderr)[-300:])
    r = planner(VB.copper())
    case("viabar: on the list's own copper the planner goes on to read the base", "FAIL viabar" not in r.stderr and "now.json" in r.stderr, (r.stdout + r.stderr)[-300:])
    open(work + "/base0/copper.txt", "w").write("0123456789abcdef\n")
    case("viabar: the list names its copper in its first line (16 hex digits), a list without the line is stale on any base, and the line holds no box",
         VB.copper() is not None and len(VB.copper()) == 16 and int(VB.copper(), 16) >= 0 and VB.stale(work + "/base0", "1,1,2,2") is not None and "names no copper" in VB.stale(work + "/base0", "1,1,2,2")
         and VB.stale(work + "/base0", "# copper 0123456789abcdef\n1,1,2,2") is None and VB.boxes("# copper 0123456789abcdef\n1,1,2,2;3,3,4,4\n") == [(1.0, 1.0, 2.0, 2.0), (3.0, 3.0, 4.0, 4.0)])

    # review P, P5: gndv.py and gndfinger.py hold the list too (their sites keep out of the leg boxes), and no case said so
    for script, args in (("gndv.py", ["t"]), ("gndfinger.py", ["t", "u"])):
        open(work + "/base0/copper.txt", "w").write("0123456789abcdef\n")
        r = subprocess.run([sys.executable, "-B", os.path.join(HERE, script)] + args, capture_output=True, text=True, env=stale_env)
        open(work + "/base0/copper.txt", "w").write(VB.copper() + "\n")
        r2 = subprocess.run([sys.executable, "-B", os.path.join(HERE, script)] + args, capture_output=True, text=True, env=stale_env)
        case("viabar: %s stops with the one FAIL line when the base is other copper than the list's, before it reads the plan; on the list's own copper it goes on to read the plan" % script,
             r.returncode == 1 and [t for t in r.stderr.splitlines() if t.startswith("FAIL")] == ["FAIL viabar: the leg boxes of viabar.txt were measured on copper %s and the base is copper 0123456789abcdef: "
                                                                                                 "measure them again on this board (README, 'Leg boxes') before a plan" % VB.copper()]
             and "t.rep.json" not in r.stderr and "FAIL viabar" not in r2.stderr and "t.rep.json" in r2.stderr, (r.stderr[-300:], r2.stderr[-200:]))
    open(work + "/base0/copper.txt", "w").write("0123456789abcdef\n")

    # review P, P6: legprobe.py read viabar.txt with no check, so pass 2 (fill) could read the nodes the OLD list leaves open, and `viabar.py write`
    # then named the result for the new copper (it stamped any boxes file). Every measure names its copper now, and the list is held where it is read
    lp_cli = lambda *a: subprocess.run([sys.executable, "-B", os.path.join(HERE, "legprobe.py")] + list(a), capture_output=True, text=True, env=stale_env)
    stale_line = "FAIL viabar: the leg boxes of viabar.txt were measured on copper %s and the base is copper 0123456789abcdef: measure them again on this board (README, 'Leg boxes') before a plan" % VB.copper()
    for cmd in (("fill", work + "/base0/now.json", work + "/x.tsv"), ("outside", work + "/base0/now.json", "0.2"), ("nodes", work + "/base0/now.json", "0.5", "5")):
        open(work + "/base0/copper.txt", "w").write("0123456789abcdef\n"); r = lp_cli(*cmd)
        open(work + "/base0/copper.txt", "w").write(VB.copper() + "\n"); r2 = lp_cli(*cmd)
        case("leg probe: `%s` stops with the one FAIL line when viabar.txt is of other copper than the base, before it reads the board; on the list's own copper it goes on to read the board" % cmd[0],
             r.returncode == 1 and [t for t in r.stderr.splitlines() if t.startswith("FAIL")] == [stale_line] and "now.json" not in r.stderr and "FAIL" not in r2.stderr and "now.json" in r2.stderr, (r.stderr[-300:], r2.stderr[-200:]))
    os.remove(work + "/base0/copper.txt"); r = lp_cli("probe", work + "/base0/now.json", work + "/x.tsv", "0.25")
    case("leg probe: `probe` on a base without its copper hash stops with one FAIL line", r.returncode == 1 and r.stderr.strip().startswith("FAIL legprobe: no copper.txt beside ") and "run mkbase.sh again" in r.stderr, r.stderr[-300:])
    open(work + "/base0/copper.txt", "w").write("0123456789abcdef\n"); json.dump(nnow, open(work + "/base0/now.json", "w"))
    quiet = sys.stdout; sys.stdout = open(os.devnull, "w")
    try: LP.probe(work + "/base0/now.json", work + "/p0.tsv", 0.25, feed=nfeed)
    finally: sys.stdout = quiet
    open(work + "/p1.tsv", "w").write("# copper fedcba9876543210\n" + "".join(open(work + "/p0.tsv").readlines()[1:]))
    open(work + "/p2.tsv", "w").write("".join(open(work + "/p0.tsv").readlines()[1:]))
    r = lp_cli("boxes", work + "/p0.tsv"); r2 = lp_cli("boxes", work + "/p0.tsv", work + "/p1.tsv")
    case("leg probe: a probe file names the copper of its base in its first line, the rows read the same with it, `boxes` prints it before the boxes, and `boxes` over files of two coppers stops",
         open(work + "/p0.tsv").readline() == "# copper 0123456789abcdef\n" and len(LP.rows_of([work + "/p0.tsv"])) > 100 and LP.rows_of([work + "/p0.tsv"]) == LP.rows_of([work + "/p2.tsv"]) and r.returncode == 0
         and r.stdout == "# copper 0123456789abcdef\n" + LP.boxes([work + "/p0.tsv"]) + "\n" and r2.returncode == 1 and r2.stderr.startswith("FAIL legprobe: the files were measured on more than one copper"), (r.stdout[:80], r2.stderr[-200:]))
    # review Q, Q3: no case held `fill`'s first line (without it `write` refuses pass 2's boxes: it failed safe, and nothing said so)
    quiet = sys.stdout; sys.stdout = open(os.devnull, "w")
    try: LP.fill(work + "/base0/now.json", work + "/f0.tsv", feed=nfeed, bars=coarse)
    finally: sys.stdout = quiet
    rf = lp_cli("boxes", work + "/f0.tsv", "0.02", "0.05")
    case("leg probe: `fill` names the copper of its base in its file's first line as `probe` does, and `boxes` carries it",
         open(work + "/f0.tsv").readline() == "# copper 0123456789abcdef\n" and len(LP.rows_of([work + "/f0.tsv"])) > 0 and rf.returncode == 0 and rf.stdout.startswith("# copper 0123456789abcdef\n")
         and rf.stdout == "# copper 0123456789abcdef\n" + LP.boxes([work + "/f0.tsv"], 0.02, 0.05) + "\n", (open(work + "/f0.tsv").readline(), rf.stdout[:60], rf.stderr[-200:]))
    # review Q, Q4: `check` and `legs` read probe files with no look at their copper, and two files of two coppers joined into one were stamped
    # for the first one's (a later "# copper" line read as a comment)
    r_ck = lp_cli("check", work + "/base0/now.json", "3", work + "/p1.tsv"); r_ck0 = lp_cli("check", work + "/base0/now.json", "3", work + "/p2.tsv")
    import io
    quiet = sys.stdout; sys.stdout = ck_out = io.StringIO()
    try: ck_off = LP.check(work + "/base0/now.json", 3, [work + "/p0.tsv"], feed=nfeed)
    finally: sys.stdout = quiet
    case("leg probe: `check` stops with one FAIL line on a file of other copper than the base and on a file that names none, before it measures; on the base's own copper it measures",
         r_ck.returncode == 1 and r_ck.stderr.strip() == "FAIL legprobe: the files were measured on copper fedcba9876543210 and the base is copper 0123456789abcdef: %s/p1.tsv" % work and "CHECKDONE" not in r_ck.stdout
         and r_ck0.returncode == 1 and "were measured on no copper they name and the base is copper 0123456789abcdef" in r_ck0.stderr and "CHECKDONE" not in r_ck0.stdout
         and ck_off == 0 and "CHECKDONE 3 points by the gate's own grid and solver, 0 differ" in ck_out.getvalue(), (r_ck.stderr[-200:], r_ck0.stderr[-200:], ck_out.getvalue()[-100:]))
    open(work + "/p3.tsv", "w").write("# copper %s\n" % VB.copper() + "".join(open(work + "/p0.tsv").readlines()[1:]))
    r_lg = lp_cli("legs", work + "/p0.tsv"); r_lg0 = lp_cli("legs", work + "/p2.tsv"); r_lgok = lp_cli("legs", work + "/p3.tsv")
    case("leg probe: `legs` stops with one FAIL line on files of other copper than viabar.txt's and on files that name none; on the list's own copper it counts",
         r_lg.returncode == 1 and r_lg.stderr.strip() == "FAIL legprobe: the files were measured on copper 0123456789abcdef and viabar.txt is copper %s: %s/p0.tsv" % (VB.copper(), work) and r_lg.stdout == ""
         and r_lg0.returncode == 1 and "were measured on no copper they name" in r_lg0.stderr and r_lgok.returncode == 0 and "all -> legs: least cut with one more via" in r_lgok.stdout, (r_lg.stderr[-200:], r_lg0.stderr[-200:], r_lgok.stdout[-100:], r_lgok.stderr[-200:]))
    open(work + "/pj.tsv", "w").write(open(work + "/p0.tsv").read() + open(work + "/p1.tsv").read()); open(work + "/pjs.tsv", "w").write(open(work + "/p0.tsv").read() * 2)
    r_j = [lp_cli(*c) for c in (("boxes", work + "/pj.tsv"), ("check", work + "/base0/now.json", "3", work + "/pj.tsv"), ("legs", work + "/pj.tsv"), ("boxes", work + "/pjs.tsv"))]; n_p0 = len(open(work + "/p0.tsv").readlines())
    case("leg probe: two probe files joined into one (a second '# copper' line, of another copper or of the same) stop `boxes`, `check` and `legs` with one FAIL line that names the line",
         all(q.returncode == 1 and q.stdout == "" and q.stderr.strip().startswith("FAIL legprobe: %s names a copper again in line %d (files joined by hand?)" % (work + ("/pjs.tsv" if k == 3 else "/pj.tsv"), n_p0 + 1)) for k, q in enumerate(r_j)), [q.stderr[-200:] for q in r_j])
    os.makedirs(work + "/vbcopy"); shutil.copy(os.path.join(HERE, "viabar.py"), work + "/vbcopy/viabar.py"); open(work + "/vbcopy/viabar.txt", "w").write("# copper 1111111111111111\n1,1,2,2\n")
    vb_write = lambda *fs: subprocess.run([sys.executable, "-B", work + "/vbcopy/viabar.py", "write", work + "/base0"] + list(fs), capture_output=True, text=True)
    open(work + "/ok.box", "w").write(r.stdout); open(work + "/other.box", "w").write("# copper fedcba9876543210\n3,3,4,4\n"); open(work + "/bare.box", "w").write("5,5,6,6\n")
    r_other = vb_write(work + "/ok.box", work + "/other.box"); r_bare = vb_write(work + "/bare.box"); kept = open(work + "/vbcopy/viabar.txt").read(); r_ok = vb_write(work + "/ok.box", work + "/ok.box")
    case("viabar: `write` names the list for the base's copper only when every boxes file was measured on it: boxes of other copper and boxes that name none are refused and the list stays as it was",
         r_other.returncode == 1 and r_other.stderr.startswith("FAIL viabar: the boxes of %s/other.box were measured on copper fedcba9876543210 and the base is copper 0123456789abcdef" % work)
         and r_bare.returncode == 1 and "were measured on no copper they name" in r_bare.stderr and kept == "# copper 1111111111111111\n1,1,2,2\n" and r_ok.returncode == 0
         and open(work + "/vbcopy/viabar.txt").read() == "# copper 0123456789abcdef\n" + ";".join([LP.boxes([work + "/p0.tsv"])] * 2) + "\n", (r_other.stderr[-200:], r_bare.stderr[-200:], r_ok.stderr[-200:]))
    open(work + "/vbcopy/viabar.txt", "w").write("# copper 1111111111111111\n1,1,2,2\n"); open(work + "/join.box", "w").write(open(work + "/ok.box").read() + open(work + "/other.box").read())
    r_join = vb_write(work + "/join.box")
    case("viabar: `write` refuses two boxes files joined into one, this copper's first (review Q, Q4: it was written, the second file's boxes named for the base's copper)",
         r_join.returncode == 1 and r_join.stderr.strip() == "FAIL viabar: the boxes of %s/join.box name a copper again in line 3 (files joined by hand?): nothing written" % work
         and open(work + "/vbcopy/viabar.txt").read() == "# copper 1111111111111111\n1,1,2,2\n", r_join.stderr[-200:])

    # the planner's python: one rule (env.sh), and one line when it is not there. The default named a venv that a disk cleanup had removed (review N, N4)
    nopy = dict(os.environ, PLANNER_WORK=work + "/nopy", HUBCORE_PLANNER_PY=work + "/no/python3")
    r = subprocess.run(["sh", os.path.join(HERE, "plan.sh"), "t", "frozen"], capture_output=True, text=True, env=nopy)
    case("planner python: a planner script stops with one FAIL line when its python is not there, before it makes its work folder",
         r.returncode == 1 and r.stdout.strip() == "FAIL planner python: no python at %s/no/python3 (set HUBCORE_PLANNER_PY to one with numpy, scipy and shapely)" % work and not os.path.exists(work + "/nopy"), (r.stdout + r.stderr)[-300:])
    r = subprocess.run([sys.executable, "-B", os.path.join(os.path.dirname(HERE), "gates_test.py"), "none.kicad_pcb", "none.kicad_pcb"], capture_output=True, text=True, env=nopy)
    case("planner python: gates_test.py stops with one FAIL line before its first case",
         r.returncode == 1 and r.stdout.strip() == "FAIL gates_test: no python at %s/no/python3 (set HUBCORE_PLANNER_PY to one with numpy, scipy and shapely); no case ran" % work, (r.stdout + r.stderr)[-300:])

    # review P, P7: a python that is there and holds no numpy passed the check: plan.sh then exited 1 with nothing printed, mkbase.sh after its dumps
    os.makedirs(work + "/bare"); open(work + "/bare/python3", "w").write("#!/bin/sh\nexit 1\n"); os.chmod(work + "/bare/python3", 0o755)      # imports nothing
    barepy = dict(os.environ, PLANNER_WORK=work + "/nopy2", HUBCORE_PLANNER_PY=work + "/bare/python3")
    r = subprocess.run(["sh", os.path.join(HERE, "plan.sh"), "t", "frozen"], capture_output=True, text=True, env=barepy)
    case("planner python: a planner script stops with one FAIL line when its python cannot import numpy, scipy and shapely, before it makes its work folder",
         r.returncode == 1 and r.stdout.strip() == "FAIL planner python: %s/bare/python3 cannot import numpy, scipy and shapely (set HUBCORE_PLANNER_PY to a python that holds all three)" % work
         and not os.path.exists(work + "/nopy2"), (r.stdout + r.stderr)[-300:])
    r = subprocess.run([sys.executable, "-B", os.path.join(os.path.dirname(HERE), "gates_test.py"), "none.kicad_pcb", "none.kicad_pcb"], capture_output=True, text=True, env=barepy)
    case("planner python: gates_test.py stops with one FAIL line before its first case when that python cannot import them",
         r.returncode == 1 and r.stdout.strip() == "FAIL gates_test: %s/bare/python3 cannot import numpy, scipy and shapely (set HUBCORE_PLANNER_PY to a python that holds all three); no case ran" % work, (r.stdout + r.stderr)[-300:])
    r = subprocess.run(["sh", os.path.join(HERE, "plan.sh"), "t", "frozen"], capture_output=True, text=True, env=dict(os.environ, PLANNER_WORK=work + "/nopy3", HUBCORE_PLANNER_PY=sys.executable, HUBCORE_SHAPELY_PY=work + "/bare/python3"))
    case("planner python: the gates' python (HUBCORE_SHAPELY_PY) is held to shapely the same way",
         r.returncode == 1 and r.stdout.strip() == "FAIL planner python: %s/bare/python3 cannot import shapely (HUBCORE_SHAPELY_PY: the python of the gates)" % work and not os.path.exists(work + "/nopy3"), (r.stdout + r.stderr)[-300:])

    def search(start, goals, blocked=(), app=()):
        """Runs of the way found on layer 0: [(direction, cells)], None when there is none. start (i, j, d); goals {(i, j): bits}."""
        bl = np.zeros((3, NY, NX), np.uint8); bl[1:] = 1; goal = np.zeros((3, NY, NX), np.uint16); ap = np.zeros((3, NY, NX), np.uint8)
        for i, j in blocked: bl[0, j, i] = 1
        for (i, j), bits in app: ap[0, j, i] |= bits
        for (i, j), bits in goals.items(): goal[0, j, i] = bits
        gi = [i for (i, j), b in goals.items() if b & 0x1FF]; gj = [j for (i, j), b in goals.items() if b & 0x1FF]
        out = np.zeros(4000, np.int32); cost = ctypes.c_float(0)
        n = L.search(NX, NY, bl.ravel(), np.ones(3 * NY * NX, np.float32), np.zeros(NY * NX, np.uint8), np.ones(NY * NX, np.float32), goal.ravel(), ap.ravel(), np.array([0, start[0], start[1], start[2], 0], np.int32), 1,
                     np.ones(3, np.float32), 0.05, 0.3, MINRUN, 1.0, min(gi), min(gj), max(gi), max(gj), 2000000, out, len(out), ctypes.byref(cost))
        if n <= 0: return None
        st = [(int(s) // 9 % NX, int(s) // 9 // NX % NY, int(s) % 9) for s in out[:n][::-1]]; runs = []
        for (i0, j0, _), (i1, j1, d) in zip(st, st[1:]):
            c = max(abs(i1 - i0), abs(j1 - j0))
            if runs and runs[-1][0] == d: runs[-1] = (d, runs[-1][1] + c)
            else: runs.append((d, c))
        return runs

    r = search((5, 5, 0), {(13, 6): 0x1FF | 0x200})
    case("search: a goal on a land may end a turn's jump (last piece 1 node)", r is not None and r[-1][1] == 1, r)
    r = search((5, 5, 0), {(13, 6): 0x1FF})
    case("search: a goal off a land is reached by a full run or not at all (no short piece next to a turn)", r is None or all(c >= MINRUN for _, c in r[1:]), r)
    r = search((5, 5, 0), {(16, 8): 0x1FF})
    case("search: every run after a turn holds the least run", r is not None and all(c >= MINRUN for _, c in r[1:]), r)
    r = search((5, 5, 0), {(9, 8): 0x1FF})      # one node east, then a turn: the way a link took off BATT_SDA's stub at (125.60, 175.65), a 0.07 mm piece
    case("search: straight on from a stub's end the line holds the least run before it turns", r is None or r[0][1] >= MINRUN, r)
    r = search((5, 5, 8), {(6, 9): 0x1FF | 0x200})
    case("search: a start with no direction off a land lays the least run first", r is not None and r[0][1] >= MINRUN, r)
    r = search((5, 5, 8), {(6, 9): 0x1FF | 0x200, (5, 5): 0x200})
    case("search: the same start on a land may turn after one node", r is not None and r[0][1] == 1, r)
    wall = [(i, j) for i in range(0, NX) for j in (9, 10, 11)]      # the net's own line with its bar, the T node at (20, 10)
    lane = [((20, 9), 1 << 2), ((20, 10), 1 << 2)]
    r = search((5, 5, 0), {(20, 10): 1 << 2}, wall, lane)
    case("search: a T is reached down its lane at a right angle, by a full run", r is not None and r[-1][0] == 2 and r[-1][1] >= MINRUN, r)
    r = search((5, 5, 0), {(20, 10): 1 << 2}, wall)
    case("search: without the lane the own-copper bar holds (no way onto the line)", r is None, r)

    # run s9b: a net laid wider than 0.2 mm (F9_WIDE, cal.py). check.py and the virtual board read its width: a 0.25 mm line 0.62 mm (centre) from a
    # 0.6 mm via of another net leaves 0.195 mm, a 0.2 mm line 0.22 mm
    wenv = lambda **kv: dict(os.environ, SWQ_BASE=work + "/chk", SWQ_NETS="x", **kv)
    json.dump({"B": dict(tracks=[[0, [[5.0, 10.62], [15.0, 10.62]]]], vias=[])}, open(work + "/chk/plan.json", "w"))
    r = subprocess.run([sys.executable, "-B", os.path.join(HERE, "check.py"), work + "/chk/plan.json", "g1", "40"], capture_output=True, text=True, env=wenv())
    r2 = subprocess.run([sys.executable, "-B", os.path.join(HERE, "check.py"), work + "/chk/plan.json", "g1", "40"], capture_output=True, text=True, env=wenv(F9_WIDE="B=0.25"))
    case("wide: check.py reads a 0.2 mm line 0.62 mm from a via as no breach and the same line of a 0.25 mm net as one (gap 0.195)",
         "\nBREACHES 0\n" in r.stdout and "\nBREACHES 1\n" in r2.stdout and "gap 0.195 to A" in r2.stdout, (r.stdout + r2.stdout + r2.stderr)[-400:])
    cw = lambda v: subprocess.run([sys.executable, "-B", "-c", "import cal; print(cal.linew('B'), cal.linew('C'))"], capture_output=True, text=True, cwd=HERE, env=dict(os.environ, F9_WIDE=v))
    case("wide: cal.linew gives the named net its width and every other net 0.2; a width of 0.3 mm or more, or two widths, stop",
         cw("B=0.25").stdout.split() == ["0.25", "0.2"] and cw("").stdout.split() == ["0.2", "0.2"] and cw("B=0.35").returncode != 0 and cw("B=0.25,C=0.22").returncode != 0, cw("B=0.25").stdout + cw("B=0.35").stderr[-200:])
    os.makedirs(work + "/wvb/base0"); json.dump({}, open(work + "/wvb/base0/blobs.json", "w")); shutil.copy(lib, work + "/wvb/astar.dylib")
    vbw = lambda v: subprocess.run([sys.executable, "-B", "-c", "import vb\nd = dict(pads=[dict(net='/s/B')], tracks=[dict(net='x', layer='F.Cu', w=0.2, x1=0, y1=0, x2=1, y2=0, arc=False)], "
                                    "vias=[dict(net='x', x=0, y=0, d=0.6, drill=0.3, top='F.Cu', bot='B.Cu')])\nvb.virtual(d, {'B': dict(tracks=[(0, [(1, 1), (5, 1)])], vias=[])}, [])\nprint(d['tracks'][-1]['w'])"],
                                   capture_output=True, text=True, cwd=HERE, env=dict(os.environ, PLANNER_WORK=work + "/wvb", SWQ_NETS="B", F9_WIDE=v))
    case("wide: the virtual board holds the line at its width (0.25), and at 0.2 without the setting", vbw("B=0.25").stdout.strip() == "0.25" and vbw("").stdout.strip() == "0.2", vbw("B=0.25").stdout + vbw("B=0.25").stderr[-300:])
finally: shutil.rmtree(work, ignore_errors=True)
print("planner_test: %d cases, %d failed%s" % (NCASE[0], len(FAILED), (": " + "; ".join(FAILED)) if FAILED else ""))
sys.exit(1 if FAILED else 0)
