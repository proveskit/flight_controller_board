"""Place the V3.2 hub core per the floor plan: fixed parts first, then greedy packing inside each block.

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


def fixed(ref, box):
    placed.append((ref, box))


# --- back: 2S2P holders, long axis along Y, block 84 x 77 (fit-check orientation) ---
for ref, x, rot in zip(["BT11", "BT12", "BT13", "BT14"], HOLDER_X, [90, 90, 270, 90]):
    put(ref, x, CX, rot, back=True)  # BT13 turned 180 so its polarity peg clears the J41 blind-mate
for ref in ["BT11", "BT12", "BT13", "BT14"]:  # every holder pin and post hole is a top keep-out
    for p in fps[ref].Pads():
        bb = p.GetBoundingBox()
        obstacles.append((pcbnew.ToMM(bb.GetLeft()) - 0.8, pcbnew.ToMM(bb.GetTop()) - 0.8,
                          pcbnew.ToMM(bb.GetRight()) + 0.8, pcbnew.ToMM(bb.GetBottom()) + 0.8))
for ref, (x, y) in HOLES.items():
    fixed(ref, put(ref, x, y))

# --- edges: blind-mate at the four XY face centres, Pico-Lock fallback beside each ---
EDGE = [("J41", "N", CX), ("J9", "N", CX + 17.5),       # F1 north
        ("J24", "N", X0 + 14.5),                        # deploy 2, west of J41, above the pin row
        ("J40", "E", CX), ("J6", "E", CX - 17.0),       # F0 east
        ("J43", "S", CX), ("J13", "S", CX + 17.5),      # F3 south
        ("J42", "W", CX), ("J11", "W", CX + 17.0),      # F2 west
        ("J2", "E", CX + 17.5), ("J21", "E", CX + 31.1),  # Z+ face, heater (clear of H4)
        ("J1", "W", Y0 + 19.1), ("J12", "W", Y0 + 32.0),  # Z- face, USB-C (clear of the BT11 post at y 73.1)
        ("J8", "S", X0 + 12.5), ("J29", "S", X0 + 22.0), ("J30", "S", X0 + 31.5),  # inhibit switches + RBF
        ("J15", "S", X0 + 75.5)]
for ref, side, along in EDGE:
    fixed(ref, put_edge(ref, side, along))

# --- modules ---
fixed("U13", put("U13", X0 + 25.4, Y0 + 40.0, 0))     # UHF NW, between holder post rows (posts at y 17.9 / 73.1)
fixed("U30", put("U30", X0 + 65.9, Y0 + 29.4, 90))     # 2.4 GHz NE, horizontal between post rows
fixed("U15", put("U15", X0 + S - 2.4, Y0 + 12.0))       # magnetometer, east strip outside the holder block
fixed("U18", put("U18", X0 + 47.8, Y0 + 47.2, 0))       # MCU centre (LQFP-100 on the U5 branch)
_ant = next(p for p in fps["U13"].Pads() if p.GetNetname() == "/RF1_ANT")
fixed("RF1", put("RF1", pcbnew.ToMM(_ant.GetPosition().x) - 2.23, Y0 + 63.0))
_rx, _ry = pcbnew.ToMM(_ant.GetPosition().x) - 2.23, pcbnew.ToMM(_ant.GetPosition().y)
fixed("RF1_feed", (_rx - 0.8, _ry - 0.8, _rx + 0.8, Y0 + 61.0))  # GCPW corridor: track + 0.2 mm gaps + ground        # MMCX right below the E22 ANT pad (U13.21)
fixed("BT1", put("BT1", X0 + 49.0, Y0 + 62.2, 0))      # RTC CR1220, clear of the south post row
BLOCKS = [  # name, (x0, y0, x1, y1), sheet predicate
    ("mcu", (X0 + 39.0, Y0 + 20.5, X0 + 58.0, Y0 + 61.0), lambda r: sheet[r].startswith("/RP2350")),
    ("pack", (X0 + 36.0, Y0 + 61.0, X0 + 60.0, Y0 + 80.0), lambda r: sheet[r].startswith("/Battery Pack")),
    ("power", (X0 + 8.0, Y0 + 59.5, X0 + 36.5, Y0 + 83.0), lambda r: sheet[r] == "/Power Systems/"),
    ("loads", (X0 + 58.0, Y0 + 38.5, X0 + 79.0, Y0 + 72.0), lambda r: sheet[r].startswith("/Power Systems/Load")),
    ("core", (X0 + 8.0, Y0 + 8.0, X0 + 83.0, Y0 + 21.0), lambda r: True),
    ("spill", (X0 + 8.0, Y0 + 8.0, X0 + 83.0, Y0 + 83.0), lambda r: True),
    ("spill-fine", (X0 + 0.5, Y0 + 0.5, X0 + 90.5, Y0 + 90.5), lambda r: True),
]

for ref, box in placed:
    hits = [o for o in obstacles if not (box[2] <= o[0] or box[0] >= o[2] or box[3] <= o[1] or box[1] >= o[3])]
    if hits:
        for o in hits:
            print(f"FIXED CONFLICT {ref} box {tuple(round(v,1) for v in box)} vs keep-out {tuple(round(v,1) for v in o)}")
    m = 0.3 if ref in ("RF1",) else 0.0  # THT MMCX needs the larger hole-to-pad clearance
    obstacles.append((box[0] - m, box[1] - m, box[2] + m, box[3] + m))


def free(box):
    l, t, r, bt = box
    if l < X0 + 0.3 or t < Y0 + 0.3 or r > X0 + S - 0.3 or bt > Y0 + S - 0.3:
        return False
    return all(r + GAP <= o[0] or l - GAP >= o[2] or bt + GAP <= o[1] or t - GAP >= o[3] for o in obstacles)


fixed_refs = {r for r, _ in placed} | {"BT11", "BT12", "BT13", "BT14"}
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
ant = next(p for p in fps["U13"].Pads() if p.GetNetname() == "/RF1_ANT")
ax, ay = pcbnew.ToMM(ant.GetPosition().x), pcbnew.ToMM(ant.GetPosition().y)
path = [(ax, ay), (ax - 1.23, ay), (ax - 2.23, ay + 1.0), (ax - 2.23, Y0 + 63.0)]  # 45-degree turn, no 90s
for (xa, ya), (xb, yb) in zip(path, path[1:]):
    t = pcbnew.PCB_TRACK(b)
    t.SetStart(pcbnew.VECTOR2I(mm(xa), mm(ya)))
    t.SetEnd(pcbnew.VECTOR2I(mm(xb), mm(yb)))
    t.SetWidth(mm(RF_W))
    t.SetLayer(pcbnew.F_Cu)
    t.SetNet(ant.GetNet())
    b.Add(t)
b.Save(PCB)
print(f"overflow {len(overflow)}: {' '.join(overflow)}")
print(f"top courtyard area {top_area:.0f} mm2 = {100 * top_area / (S * S):.1f}% of {S * S:.0f} mm2")
