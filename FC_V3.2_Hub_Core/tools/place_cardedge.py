"""Card-edge variant: place the V3.2 hub core per the floor plan: fixed parts first, then greedy packing inside each block.

KiCad python: place.py <board.kicad_pcb> <netlist.xml>
Board origin (100,100), 91 x 91 mm, north = smaller y. Holders on the back, everything else on top.
Prints overflow parts (could not fit their block) and the top-side fill.
"""
import sys
import xml.etree.ElementTree as ET

import pcbnew

PCB, NETLIST = sys.argv[1:3]
mm = pcbnew.FromMM
X0, Y0, S = 100.0, 100.0, 91.0
CX = X0 + S / 2
GAP = 0.0
STEP = 0.25

b = pcbnew.LoadBoard(PCB)
fps = {f.GetReference(): f for f in b.GetFootprints()}
sheet = {c.get("ref"): c.find("sheetpath").get("names") for c in ET.parse(NETLIST).iter("comp")}

HOLDER_X = [CX - 31.5, CX - 10.5, CX + 10.5, CX + 31.5]
PIN_Y = [CX - 35.725, CX + 35.725]
HOLES = {"H1": (X0 + 4, Y0 + 4), "H2": (X0 + S - 4, Y0 + 4), "H3": (X0 + 4, Y0 + S - 4), "H4": (X0 + S - 4, Y0 + S - 4)}

# keep-outs on top: holder THT pins (pads 2.5 x 3.5 plus 1 mm), mounting holes are footprints
obstacles = []


def bbox(f):
    """Courtyard bbox unioned with every pad, so footprints with a short courtyard still keep clear."""
    c = f.GetCourtyard(pcbnew.F_CrtYd if not f.IsFlipped() else pcbnew.B_CrtYd)
    bb = c.BBox() if c.OutlineCount() else f.GetBoundingBox(False)
    l, t, r, b_ = bb.GetLeft(), bb.GetTop(), bb.GetRight(), bb.GetBottom()
    for p in f.Pads():
        pb = p.GetBoundingBox()
        l, t, r, b_ = min(l, pb.GetLeft() - mm(0.2)), min(t, pb.GetTop() - mm(0.2)), max(r, pb.GetRight() + mm(0.2)), max(b_, pb.GetBottom() + mm(0.2))
    return (pcbnew.ToMM(l), pcbnew.ToMM(t), pcbnew.ToMM(r), pcbnew.ToMM(b_))


def put(ref, x, y, rot=0, back=False):
    """Move so the courtyard centre lands on (x, y)."""
    f = fps[ref]
    if back and not f.IsFlipped():
        f.Flip(f.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    f.SetOrientationDegrees(rot)
    l, t, r, bt = bbox(f)
    p = f.GetPosition()
    f.SetPosition(pcbnew.VECTOR2I(p.x + mm(x - (l + r) / 2), p.y + mm(y - (t + bt) / 2)))
    return bbox(f)


def put_edge(ref, side, along, rot_map={"N": 180, "S": 0, "E": 90, "W": 270}):
    """Edge parts whose mating side is the footprint's local -y (face connectors, Pico-Lock)."""
    f = fps[ref]
    f.SetOrientationDegrees(rot_map[side])
    l, t, r, bt = bbox(f)
    w, h = r - l, bt - t
    if side == "N":
        return put(ref, along, Y0 + h / 2, rot_map[side])
    if side == "S":
        return put(ref, along, Y0 + S - h / 2, rot_map[side])
    if side == "E":
        return put(ref, X0 + S - w / 2, along, rot_map[side])
    return put(ref, X0 + w / 2, along, rot_map[side])


placed = []
H_SLOT = float(__import__("os").environ.get("ED08_H", "11.8"))  # ED08 body height off the face
FACE_GAP = 4.5
NOTCH_W = 17.5            # ED08 body 16.45 + 1.05
INSERT = 7.0              # nominal card insertion past the slot mouth (slot depth 9.0)
MOUTH = S / 2 + FACE_GAP - H_SLOT          # slot mouth, from the board centre
NOTCH_IN = MOUTH - 0.5                      # notch bottom, 0.5 mm clear of the mouth
TIP = MOUTH + INSERT                        # tongue tip, from the board centre


def free(box):
    l, t, r, bt = box
    if l < X0 + 0.3 or t < Y0 + 0.3 or r > X0 + S - 0.3 or bt > Y0 + S - 0.3:
        return False
    return all(r + GAP <= o[0] or l - GAP >= o[2] or bt + GAP <= o[1] or t - GAP >= o[3] for o in obstacles)


def fixed(ref, box, m=0.0):
    hits = [o for o in obstacles if not (box[2] <= o[0] or box[0] >= o[2] or box[3] <= o[1] or box[1] >= o[3])]
    for o in hits:
        print(f"FIXED CONFLICT {ref} box {tuple(round(v, 1) for v in box)} vs keep-out {tuple(round(v, 1) for v in o)}")
    placed.append((ref, box))
    obstacles.append((box[0] - m, box[1] - m, box[2] + m, box[3] + m))


def pack_one(ref, block, rots=(0, 90, 180, 270), step=0.5, m=0.0, quiet=False):
    f = fps[ref]
    bx0, by0, bx1, by1 = block
    for rot in rots:
        f.SetOrientationDegrees(rot)
        l, t, r, bt = bbox(f)
        w, h = r - l, bt - t
        y = by0
        while y + h <= by1:
            x = bx0
            while x + w <= bx1:
                if free((x - m, y - m, x + w + m, y + h + m)):
                    fixed(ref, put(ref, x + w / 2, y + h / 2, rot), m)
                    return True
                x += step
            y += step
    if not quiet:
        print(f"NO ROOM for {ref}")
    return False


# --- back: 2S2P pre-tabbed cells in a 2216 cradle, axes along Y, 20.1 mm pitch (cradle 81.9 x 70.2) ---
# BT13/BT14 turned 180: their - tabs land on the south row next to the + tabs of BT11/BT12, so the
# BM series link (F1/F2 to the upper pair) and both parallel links are short runs in core copper.
for ref, x, rot in zip(["BT11", "BT12", "BT13", "BT14"], [CX - 30.15, CX - 10.05, CX + 10.05, CX + 30.15], [0, 0, 180, 180]):
    put(ref, x, CX, rot, back=True)
for ref in ["BT11", "BT12", "BT13", "BT14"]:  # every tab slot is a top keep-out
    for p in fps[ref].Pads():
        bb = p.GetBoundingBox()
        obstacles.append((pcbnew.ToMM(bb.GetLeft()) - 0.5, pcbnew.ToMM(bb.GetTop()) - 0.5,
                          pcbnew.ToMM(bb.GetRight()) + 0.5, pcbnew.ToMM(bb.GetBottom()) + 0.5))
for ref, (x, y) in HOLES.items():
    fixed(ref, put(ref, x, y))

# --- card-edge tongues at the four edge midpoints; the notch around each is a keep-out ---
SIDES = {"J41": (0, -1), "J40": (1, 0), "J43": (0, 1), "J42": (-1, 0)}  # outward direction per face
for ref, (ox, oy) in SIDES.items():
    f = fps[ref]
    for rot in (0, 90, 180, 270):
        f.SetOrientationDegrees(rot)
        f.SetPosition(pcbnew.VECTOR2I(0, 0))
        cx = sum(p.GetPosition().x for p in f.Pads()) / len(list(f.Pads()))
        cy = sum(p.GetPosition().y for p in f.Pads()) / len(list(f.Pads()))
        if (round(cx / max(abs(cx), abs(cy), 1)), round(cy / max(abs(cx), abs(cy), 1))) == (-ox, -oy):
            break
    f.SetPosition(pcbnew.VECTOR2I(mm(CX + ox * TIP), mm(CX + oy * TIP)))
    nb = (CX + min(ox * NOTCH_IN, ox * S / 2) if ox else CX - NOTCH_W / 2,
          CX + min(oy * NOTCH_IN, oy * S / 2) if oy else CX - NOTCH_W / 2,
          CX + max(ox * NOTCH_IN, ox * S / 2) if ox else CX + NOTCH_W / 2,
          CX + max(oy * NOTCH_IN, oy * S / 2) if oy else CX + NOTCH_W / 2)
    fixed(ref + "_notch", (nb[0] - 0.5, nb[1] - 0.5, nb[2] + 0.5, nb[3] + 0.5))  # 0.5 mm copper-to-edge

EDGE = [("J9", "N", CX + 17.5), ("J24", "N", X0 + 14.5),
        ("J6", "E", CX - 17.0), ("J13", "S", CX + 17.5), ("J11", "W", CX + 17.0),
        ("J2", "E", CX + 17.5), ("J21", "E", CX + 31.1),
        ("J1", "W", Y0 + 17.6), ("J12", "W", Y0 + 30.9),
        ("J8", "S", X0 + 12.5), ("J29", "S", X0 + 22.0), ("J30", "S", X0 + 31.5), ("J15", "S", X0 + 75.5)]
for ref, side, along in EDGE:
    fixed(ref, put_edge(ref, side, along))

# --- modules: packed into their floor-plan blocks around the clip pins ---
fixed("U15", put("U15", X0 + S - 2.4, Y0 + 12.0))
pack_one("U13", (X0 + 10.4, Y0 + 30.0, X0 + 40.0, Y0 + 71.0), rots=(0,))  # low, so the ANT pad nears the west strip
# Through-hole parts stay off the cell cradle (BT courtyards): they go in the strips around it.
CR_L, CR_R = CX - 40.2, CX + 40.2          # cradle courtyard, 4 x 20.1 mm
CR_T, CR_B = CX - 35.1, CX + 35.1
STRIPS = [(X0 + 0.5, Y0 + 0.5, X0 + S - 0.5, CR_T - 0.2), (X0 + 0.5, CR_B + 0.2, X0 + S - 0.5, Y0 + S - 0.5),
          (X0 + 0.5, Y0 + 0.5, CR_L - 0.2, Y0 + S - 0.5), (CR_R + 0.2, Y0 + 0.5, X0 + S - 0.5, Y0 + S - 0.5)]
_ant = next(p for p in fps["U13"].Pads() if p.GetNetname() == "/RF1_ANT")
ax, ay = pcbnew.ToMM(_ant.GetPosition().x), pcbnew.ToMM(_ant.GetPosition().y)
fx = ax - 2.23                      # feed column, 2.23 mm outboard of the ANT pad
rx = X0 + 0.3 + 2.1 + 0.15         # MMCX hugging the west edge: pads stay 0.6 mm off the cradle
fps["RF1"].SetOrientationDegrees(0)
l, t, r, bt = bbox(fps["RF1"])
w, h = r - l, bt - t
rx = X0 + 0.3 + w / 2 + 0.15       # recomputed from the real pad envelope
for ry in [ay + 4 + 0.25 * k for k in range(140)]:
    path = [(ax, ay), (ax - 1.23, ay), (fx, ay + 1.0), (fx, ry - 1.0), (fx - 1.0, ry), (rx, ry)]
    segs = [(min(xa, xb) - 0.5, min(ya, yb) - 0.5, max(xa, xb) + 0.5, max(ya, yb) + 0.5) for (xa, ya), (xb, yb) in zip(path[2:], path[3:])]
    box_ = (rx - w / 2 - 0.15, ry - h / 2 - 0.15, rx + w / 2 + 0.15, ry + h / 2 + 0.15)
    if free(box_) and all(free(sg) for sg in segs[:1]):
        fixed("RF1", put("RF1", rx, ry), 0.15)
        break
else:
    print("NO ROOM for RF1", "ant", round(ax, 2), round(ay, 2), "fx", round(fx, 2), "rx", round(rx, 2),
          [o for o in obstacles if not (rx + 2.4 <= o[0] or rx - 2.4 >= o[2] or ay + 20 <= o[1] or ay + 8 >= o[3])][:6])
_rf5 = next(p for p in fps["RF1"].Pads() if p.GetNumber() == "5")
bx_, by_ = pcbnew.ToMM(_rf5.GetPosition().x), pcbnew.ToMM(_rf5.GetPosition().y)
RF_PATH = [(ax, ay), (ax - 1.23, ay), (fx, ay + 1.0), (fx, by_ - 1.0), (fx - 1.0, by_), (bx_, by_)]  # last run horizontal, between the MMCX ground pins
for (xa, ya), (xb, yb) in zip(RF_PATH, RF_PATH[1:]):
    n = max(1, int(max(abs(xb - xa), abs(yb - ya)) / 1.0))
    for k in range(n):  # thin boxes along each segment, so the diagonal does not block a whole rectangle
        x0, y0 = xa + (xb - xa) * k / n, ya + (yb - ya) * k / n
        x1, y1 = xa + (xb - xa) * (k + 1) / n, ya + (yb - ya) * (k + 1) / n
        obstacles.append((min(x0, x1) - 0.5, min(y0, y1) - 0.5, max(x0, x1) + 0.5, max(y0, y1) + 0.5))
pack_one("U30", (X0 + 40.0, Y0 + 8.0, X0 + 83.0, Y0 + 45.0))
pack_one("U18", (X0 + 30.0, Y0 + 30.0, X0 + 62.0, Y0 + 62.0), rots=(0,))
VALLEY_RELIEF = []
for ref in ["J16", "J18", "J3", "J4", "TP2", "TP5", "TP6", "TP8"]:
    for strip in STRIPS:
        fps[ref].SetOrientationDegrees(0)
        if pack_one(ref, strip, step=0.25, quiet=True):
            break
    else:
        # No strip room: sit the pin rows over a valley between two cells (pins clear the cell bodies there)
        # and give the cradle wall a relief pocket. These are the only through-hole parts allowed over the cradle.
        done = False
        for vx in (CX - 20.1, CX + 20.1, CX):
            for rot in (90, 270, 0):
                fps[ref].SetOrientationDegrees(rot)
                l, t, r, bt = bbox(fps[ref])
                w = r - l
                if w > 8.6 + 1.0:
                    continue
                if pack_one(ref, (vx - w / 2 - 0.25, CR_T + 2.0, vx + w / 2 + 0.25, CR_B - 2.0), rots=(rot,), step=0.25, quiet=True):
                    VALLEY_RELIEF.append(ref)
                    done = True
                    break
            if done:
                break
        if not done:
            print(f"NO ROOM (strip or valley) for {ref}")
pack_one("BT1", (X0 + 8.0, Y0 + 8.0, X0 + 83.0, Y0 + 83.0))
BLOCKS = [  # name, (x0, y0, x1, y1), sheet predicate
    ("mcu", (X0 + 30.0, Y0 + 20.5, X0 + 62.0, Y0 + 62.0), lambda r: sheet[r].startswith("/RP2350")),
    ("pack", (X0 + 30.0, Y0 + 58.0, X0 + 62.0, Y0 + 83.0), lambda r: sheet[r].startswith("/Battery Pack")),
    ("power", (X0 + 8.0, Y0 + 50.0, X0 + 36.5, Y0 + 83.0), lambda r: sheet[r] == "/Power Systems/"),
    ("loads", (X0 + 58.0, Y0 + 38.5, X0 + 83.0, Y0 + 83.0), lambda r: sheet[r].startswith("/Power Systems/Load")),
    ("core", (X0 + 8.0, Y0 + 8.0, X0 + 83.0, Y0 + 30.0), lambda r: True),
    ("spill", (X0 + 8.0, Y0 + 8.0, X0 + 83.0, Y0 + 83.0), lambda r: True),
    ("spill-fine", (X0 + 0.6, Y0 + 0.6, X0 + 90.4, Y0 + 90.4), lambda r: True),
]

fixed_refs = {r for r, _ in placed} | {"BT11", "BT12", "BT13", "BT14", "J40", "J41", "J42", "J43"}
todo = [r for r in fps if r not in fixed_refs]
overflow = []
remaining = set(todo)
for name, (bx0, by0, bx1, by1), pred in BLOCKS:
    group = [r for r in todo if r in remaining and pred(r)]
    group.sort(key=lambda r: -((bbox(fps[r])[2] - bbox(fps[r])[0]) * (bbox(fps[r])[3] - bbox(fps[r])[1])))
    for ref in group:
        f = fps[ref]
        done = False
        for rot in (0, 90):
            f.SetOrientationDegrees(rot)
            l, t, r, bt = bbox(f)
            w, h = r - l, bt - t
            step = 0.1 if name == "spill-fine" else STEP
            y = by0
            while y + h <= by1 and not done:
                x = bx0
                while x + w <= bx1:
                    box = (x, y, x + w, y + h)
                    if free(box):
                        put(ref, x + w / 2, y + h / 2, rot)
                        obstacles.append(bbox(f))
                        done = True
                        break
                    x += step
                y += step
            if done:
                break
        if done:
            remaining.discard(ref)
    if name == "spill-fine":
        overflow = sorted(remaining)

for i, ref in enumerate(overflow):  # park outside the board, east
    put(ref, X0 + S + 8 + (i % 6) * 8, Y0 + 5 + (i // 6) * 8)

top_area = sum((bb[2] - bb[0]) * (bb[3] - bb[1]) for r, f in fps.items()
               if not f.IsFlipped() and r not in overflow for bb in [bbox(f)])
RF_W = 0.342392  # V5e GCPW width, 0.2 mm gap; same L1-L2 dielectric on JLC06161H-7628
for (xa, ya), (xb, yb) in zip(RF_PATH, RF_PATH[1:]):
    if abs(xa - xb) + abs(ya - yb) < 1e-6:
        continue
    t = pcbnew.PCB_TRACK(b)
    t.SetStart(pcbnew.VECTOR2I(mm(xa), mm(ya)))
    t.SetEnd(pcbnew.VECTOR2I(mm(xb), mm(yb)))
    t.SetWidth(mm(RF_W))
    t.SetLayer(pcbnew.F_Cu)
    t.SetNet(_ant.GetNet())
    b.Add(t)
b.Save(PCB)
print(f"overflow {len(overflow)}: {' '.join(overflow)}")
print(f"valley relief: {' '.join(VALLEY_RELIEF)}")
print(f"top courtyard area {top_area:.0f} mm2 = {100 * top_area / (S * S):.1f}% of {S * S:.0f} mm2")
