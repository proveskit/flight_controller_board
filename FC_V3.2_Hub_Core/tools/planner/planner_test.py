"""planner_test.py: the planner's checks and its search on small made-up boards (no KiCad, no base). Python with numpy and shapely (HUBCORE_PLANNER_PY);
gates_test.py runs it as one of its cases. Each case names the defect it must catch (run s7j, builds b2 and b3; the four re-plans that walled R161.1).
Exit 1 when a case fails."""
import sys, os, json, ctypes, subprocess, tempfile, shutil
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


def planes(base_vias=(), holes=()):
    zones = [dict(name="plan:L5 VBUSP 1", net="VBUSP", keepout=False, minw=0.2, rings={"L5_PWR": [[dumb] + [list(PL.antipad(v).exterior.coords)[:-1] for v in holes]]}),
             dict(name="plan:L2 GND", net="GND", keepout=False, minw=0.2, rings={"L2_GND": [[[(0, 0), (40, 0), (40, 20), (0, 20)]]]})]
    return PL.Planes(dict(zones=zones, pads=pads, vias=feed + list(base_vias)), cuts={"VBUSP": ("S", ("LD",), ())})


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
pa_list = ";".join(open(VB.FILE).read().strip().split(";")[:10])
case("via bars: with plan pa's ten boxes alone the same place is open (the list run s7w planned with)", len(VB.boxes()) == 41 and len(VB.boxes(pa_list)) == 10 and not shut(177.50, 131.35, pa_list))
case("via bars: a box shuts its edge nodes and nothing a node outside", shut(110.0, 110.0, "110,110,111,111") and shut(111.0, 111.0, "110,110,111,111") and not shut(111.05, 111.0, "110,110,111,111") and not shut(110.0, 109.95, "110,110,111,111"))

# the search (astar.c): a piece shorter than the least run only on a land
work = tempfile.mkdtemp(prefix="planner_test_")
try:
    lib = os.path.join(work, "astar.dylib"); subprocess.check_call(["cc", "-O2", "-shared", "-o", lib, os.path.join(HERE, "astar.c")])
    L = ctypes.CDLL(lib); L.search.restype = ctypes.c_long
    u8, f32, u16, i32 = (np.ctypeslib.ndpointer(t, flags="C_CONTIGUOUS") for t in (np.uint8, np.float32, np.uint16, np.int32))
    L.search.argtypes = [ctypes.c_int, ctypes.c_int, u8, f32, u8, f32, u16, u8, i32, ctypes.c_int, f32, ctypes.c_float, ctypes.c_float, ctypes.c_int, ctypes.c_float, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_long, i32, ctypes.c_long, ctypes.POINTER(ctypes.c_float)]
    NX = NY = 40; MINRUN = 3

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
finally: shutil.rmtree(work, ignore_errors=True)
print("planner_test: %d cases, %d failed%s" % (NCASE[0], len(FAILED), (": " + "; ".join(FAILED)) if FAILED else ""))
sys.exit(1 if FAILED else 0)
