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


OUT = {"N": (0, -1), "S": (0, 1), "E": (1, 0), "W": (-1, 0)}


def put_edge(ref, side, along, inset=0.0):
    """Turn the part's mouth (tiles.ACCESS) out through `side`, its outline `inset` mm inside that edge."""
    f = fps[ref]
    mx, my = _T.ACCESS[ref]["mouth"]
    deg = next(d for d in (0, 90, 180, 270) if all(abs(a - b) < 1e-9 for a, b in zip(_rot(mx, my, d), OUT[side])))
    f.SetOrientationDegrees(deg)
    l, t, r, bt = bbox(f)
    w, h = r - l, bt - t
    if side == "N":
        return put(ref, along, Y0 + inset + h / 2, deg)
    if side == "S":
        return put(ref, along, Y0 + S - inset - h / 2, deg)
    if side == "E":
        return put(ref, X0 + S - inset - w / 2, along, deg)
    return put(ref, X0 + inset + w / 2, along, deg)


placed = []
sys.path.insert(0, __file__.rsplit("/", 1)[0])
import tiles as _T  # noqa: E402
from tilelib import rot as _rot, rot_box as _rot_box  # noqa: E402
from slot_geom import geom  # noqa: E402
_g = geom()
NOTCH_W, NOTCH_IN, TIP = _g["notch_w"], _g["notch_in"], _g["tip"]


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
if __import__("os").environ.get("PACK") == "holders":  # comparison run: BH-18650-A6AJ012 holders, 84 x 77 block
    for ref, x, rot in zip(["BT11", "BT12", "BT13", "BT14"], HOLDER_X, [90, 90, 270, 90]):
        put(ref, x, CX, rot, back=True)
else:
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
    fixed(ref, bbox(f), 0.25)  # the tongue's own fingers reach past the notch floor on a shallow slot (HSEC8)

EDGE = [("J9", "N", CX + 17.5), ("J24", "N", X0 + 14.5),
        ("J6", "E", CX - 17.0), ("J13", "S", CX + 17.5), ("J11", "W", CX + 17.0),   # J6 J9 J11 J13 removed 11-19
        ("J2", "E", CX + 17.5), ("J21", "E", CX + 31.1),
        ("J1", "W", Y0 + 17.6), ("J12", "W", Y0 + 30.9),
        ("J8", "S", X0 + 12.5), ("J29", "S", X0 + 22.0), ("J30", "S", X0 + 31.5), ("J15", "S", X0 + 75.5)]
if fps["U13"].GetValue().startswith("LoRa1121"):
    # variant E: face connector J11 leaves the west edge for the north edge gap between J24 and the card-edge
    # notch, so the west strip below the notch holds both LoRa1121F33 MMCX
    # (review finding 10: the face-2 connector J11 takes J1's old west-edge spot beside face 2, and J1, a Z-face
    # connector that can sit on any edge, takes the north gap)
    EDGE = [("J1", "N", X0 + 29.0) if e[0] == "J1" else ("J11", "W", Y0 + 17.6) if e[0] == "J11" else e for e in EDGE]
    # J12 USB-C leaves the west edge: its rear shield legs and pegs sat 2 mm inside BT11; the north strip
    # between the J9 slot and H2 is outside the cradle
    EDGE = [("J12", "N", X0 + 77.0) if e[0] == "J12" else e for e in EDGE]
EDGE = [e for e in EDGE if e[0] in fps]
for ref, side, along in EDGE:
    fixed(ref, put_edge(ref, side, along))

# BT1 CR1220 holder: open end west, 1 mm inside the edge, so the cell slides in from the board edge (it reaches
# the edge when seated). West strip below RF1: the north and south strips are full of connectors, and the
# holder's chamfered end (narrowest, MY-1220-03) stops 0.6 mm short of the BT11 south tab slot.
# Keep-outs follow the drawing, not the bounding box: body 13.2 mm wide, + tabs to +/-9.75 mm, chamfered end.
put_edge("BT1", "W", Y0 + 71.0, inset=1.0)
_o = fps["BT1"].GetPosition()
_ox, _oy, _od = pcbnew.ToMM(_o.x), pcbnew.ToMM(_o.y), fps["BT1"].GetOrientationDegrees()
for _lb in ((-6.6, -5.225, 6.6, 4.0), (-9.95, -2.29, 9.95, 2.29), (-5.1, 4.0, 5.1, 5.5), (-3.7, 5.5, 3.7, 7.0)):
    _bx = _rot_box(_lb, _od)
    _bx = (_ox + _bx[0], _oy + _bx[1], _ox + _bx[2], _oy + _bx[3])
    if _lb[0] == -6.6:
        fixed("BT1", _bx)
    else:
        obstacles.append(_bx)

# --- modules: packed into their floor-plan blocks around the clip pins ---
LR1121 = fps["U13"].GetValue().startswith("LoRa1121")
if not LR1121:
    pack_one("U13", (X0 + 10.4, Y0 + 30.0, X0 + 40.0, Y0 + 71.0), rots=(0,))  # low, so the ANT pad nears the west strip
# Through-hole parts stay off the cell cradle (BT courtyards): they go in the strips around it.
CR_L, CR_R = CX - 40.2, CX + 40.2          # cradle courtyard, 4 x 20.1 mm
CR_T, CR_B = CX - 35.1, CX + 35.1
STRIPS = [(X0 + 0.5, Y0 + 0.5, X0 + S - 0.5, CR_T - 0.2), (X0 + 0.5, CR_B + 0.2, X0 + S - 0.5, Y0 + S - 0.5),
          (X0 + 0.5, Y0 + 0.5, CR_L - 0.2, Y0 + S - 0.5), (CR_R + 0.2, Y0 + 0.5, X0 + S - 0.5, Y0 + S - 0.5)]
RF2_PATH = []
_a2 = None


def feed(pad, conn, sy, quiet=False):
    """Place MMCX `conn` against the west edge, beside `pad` in y direction sy (-1 north, +1 south); return the
    GCPW path (out of the pad, one 45-degree leg, then west into pad 5 between the ground pins) and reserve its
    corridor."""
    px, py = pcbnew.ToMM(pad.GetPosition().x), pcbnew.ToMM(pad.GetPosition().y)
    fps[conn].SetOrientationDegrees(0)
    l, t, r, bt = bbox(fps[conn])
    w, h = r - l, bt - t
    rx = X0 + 0.3 + w / 2 + 0.15
    path = None
    for k in range(40):
        d = 2.23 + 0.25 * k            # pad-to-MMCX y offset; the 45-degree leg is d - 1.23 long in x and y
        ry = py + sy * d
        bx = px - (d - 1.23)
        if bx < rx + w / 2 + 0.6:
            break
        in_strip = rx + w / 2 - 0.2 <= CR_L - 0.2  # pad copper (bbox less its 0.2 mm pad margin) off the cradle
        ring = _T.ACCESS[conn]["ring"]
        if in_strip and free((rx - w / 2 - 0.15, ry - h / 2 - ring, rx + w / 2 + ring, ry + h / 2 + ring)) and free((rx + w / 2 + 0.15, ry - 0.5, bx, ry + 0.5)):
            fixed(conn, put(conn, rx, ry), ring)
            path = [(px, py), (px, py + sy * 1.23), (bx, ry)]
            break
    if path is None:
        if not quiet:
            print(f"NO ROOM for {conn}", "pad", round(px, 2), round(py, 2))
        return []
    c5 = next(p for p in fps[conn].Pads() if p.GetNumber() == "5")
    path.append((pcbnew.ToMM(c5.GetPosition().x), pcbnew.ToMM(c5.GetPosition().y)))
    for (xa, ya), (xb, yb) in zip(path, path[1:]):
        n = max(1, int(max(abs(xb - xa), abs(yb - ya)) / 1.0))
        for k in range(n):
            x0, y0 = xa + (xb - xa) * k / n, ya + (yb - ya) * k / n
            x1, y1 = xa + (xb - xa) * (k + 1) / n, ya + (yb - ya) * (k + 1) / n
            obstacles.append((min(x0, x1) - 0.5, min(y0, y1) - 0.5, max(x0, x1) + 0.5, max(y0, y1) + 0.5))
    return path


def feed_wrap(pad, conn, quiet=False):
    """North pad, MMCX south of it in the west strip: out of the pad 1.23 mm north, west along the module's
    north edge past its end, one 45-degree leg down onto the MMCX centre line, then south into pad 5 between
    the ground pins. Used where the card-edge notch blocks an MMCX north of the pad."""
    px, py = pcbnew.ToMM(pad.GetPosition().x), pcbnew.ToMM(pad.GetPosition().y)
    ml = bbox(fps["U13"])[0]
    fps[conn].SetOrientationDegrees(0)
    l, t, r, bt = bbox(fps[conn])
    w, h = r - l, bt - t
    rx = X0 + 0.3 + w / 2 + 0.15
    yt, k = py - 1.53, 1.0                       # 1.23 mm stub, then a 0.3 mm 45-degree leg onto the run
    if rx + w / 2 - 0.2 > CR_L - 0.2:
        return []
    for j in range(60):
        ry = yt + k + 2.6 + 0.25 * j            # pad 5 below the 45-degree leg, ground pins clear of the run
        box = (rx - w / 2 - 0.15, ry - h / 2 - 0.15, rx + w / 2 + 0.15, ry + h / 2 + 0.15)
        run = (rx + k - 0.5, yt - 0.5, ml, yt + 0.5)
        ring = _T.ACCESS[conn]["ring"]
        ringbox = (rx - w / 2 - 0.15, ry - h / 2 - ring, rx + w / 2 + ring, ry + h / 2 + ring)
        if free(ringbox) and free(run) and box[1] > yt + 0.5:
            fixed(conn, put(conn, rx, ry), ring)
            c5 = next(p for p in fps[conn].Pads() if p.GetNumber() == "5")
            cx5, cy5 = pcbnew.ToMM(c5.GetPosition().x), pcbnew.ToMM(c5.GetPosition().y)
            path = [(px, py), (px, py - 1.23), (px - 0.3, yt), (cx5 + k, yt), (cx5, yt + k), (cx5, cy5)]
            for (xa, ya), (xb, yb) in zip(path[1:], path[2:]):
                obstacles.append((min(xa, xb) - 0.5, min(ya, yb) - 0.5, max(xa, xb) + 0.5, max(ya, yb) + 0.5))
            return path
    if not quiet:
        print(f"NO ROOM for {conn} (wrap)", "pad", round(px, 2), round(py, 2))
    return []


if LR1121:
    # LoRa1121F33: both antenna pads (10 ANT sub-GHz, 9 ANT_2G4) sit 3.78 mm from one short end, on opposite
    # long sides, mirror images of each other. Turn that end west (sub-GHz pad south, 2.4 GHz pad north) and
    # slide the module through its block until each pad reaches its own MMCX in the west strip below the
    # card-edge notch (through-hole parts stay off the cell cradle).
    for _r in (0, 180):
        fps["U13"].SetOrientationDegrees(_r)
        _c = fps["U13"].GetPosition()
        if all(p.GetPosition().x < _c.x for p in fps["U13"].Pads() if p.GetNumber() in ("9", "10")):
            break
    else:
        raise SystemExit("no LoRa1121F33 rotation puts the antenna end west")
    _l, _t, _r_, _b = bbox(fps["U13"])
    _w, _h = _r_ - _l, _b - _t
    BX0, BY0, BX1, BY1 = X0 + 5.2, Y0 + 33.0, X0 + 50.0, Y0 + 84.0
    plen = lambda pth: sum(((xb - xa) ** 2 + (yb - ya) ** 2) ** 0.5 for (xa, ya), (xb, yb) in zip(pth, pth[1:])) if pth else 0  # noqa: E731

    def try_at(x, y):
        """Place U13 at (x, y) and both feeds; return (paths) or undo and return None."""
        n_obs, n_placed = len(obstacles), len(placed)
        fixed("U13", put("U13", x + _w / 2, y + _h / 2, fps["U13"].GetOrientationDegrees()))
        a1 = next(p for p in fps["U13"].Pads() if p.GetNetname() == "/RF1_ANT")
        a2 = next(p for p in fps["U13"].Pads() if p.GetNetname() == "/RF2_ANT")
        p1 = feed(a1, "RF1", 1, quiet=True)
        p2 = (feed(a2, "RF2", -1, quiet=True) or feed_wrap(a2, "RF2", quiet=True)) if p1 else []
        if p1 and p2:
            return p1, p2, a1, a2, (n_obs, n_placed)
        del obstacles[n_obs:], placed[n_placed:]
        return None

    # every module position whose two feeds both land; keep the one with the shortest total feed
    best = None
    _y = BY0
    while _y + _h <= BY1:
        _x = BX0
        while _x + _w <= BX1 and _x <= BX0 + 4.0:  # the feeds need the module near the west side
            if free((_x, _y, _x + _w, _y + _h)):
                got = try_at(_x, _y)
                if got:
                    tot = plen(got[0]) + plen(got[1])
                    if best is None or tot < best[0] - 1e-6:
                        best = (tot, _x, _y)
                    del obstacles[got[4][0]:], placed[got[4][1]:]
            _x += 0.5
        _y += 0.5
    RF_PATH = RF2_PATH = []
    if best:
        RF_PATH, RF2_PATH, _ant, _a2, _ = try_at(best[1], best[2])
    if not RF_PATH:
        print("NO ROOM for U13 with both RF feeds")
else:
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
# U18, the cell thermometers, the coin cell and the magnetometer are tile members now (tile_place.py)
VALLEY_RELIEF = []
for ref in ["J16", "J18", "J4", "TP2", "TP5", "TP6", "TP8"]:      # J3 (1x6 I2C1/UART0 header) removed 2026-11-20
    for strip in STRIPS:
        fps[ref].SetOrientationDegrees(0)
        if pack_one(ref, strip, step=0.25, quiet=True, m=_T.ACCESS.get(ref, {}).get("ring", 0.0)):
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
                # block exactly as wide as the part, so the pin rows sit centred on the valley line (review L12)
                if pack_one(ref, (vx - w / 2, CR_T + 2.0, vx + w / 2 + 0.01, CR_B - 2.0), rots=(rot,), step=0.25, quiet=True,
                            m=_T.ACCESS.get(ref, {}).get("ring", 0.0)):
                    VALLEY_RELIEF.append(ref)
                    done = True
                    break
            if done:
                break
        if not done:
            print(f"NO ROOM (strip or valley) for {ref}")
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

def near_place(ref, tx, ty):
    """Put ref on the free spot nearest (tx, ty), rotations 0/90, square-ring search out to 25 mm."""
    f = fps[ref]
    best = None
    for rot in (0, 90):
        f.SetOrientationDegrees(rot)
        l, t, r, bt = bbox(f)
        w, h = r - l, bt - t
        for ring in range(0, 100):
            d = ring * 0.25
            cands = [(tx, ty)] if ring == 0 else (
                [(tx + k * 0.25, ty - d) for k in range(-ring, ring + 1)] + [(tx + k * 0.25, ty + d) for k in range(-ring, ring + 1)]
                + [(tx - d, ty + k * 0.25) for k in range(-ring + 1, ring)] + [(tx + d, ty + k * 0.25) for k in range(-ring + 1, ring)])
            cands.sort(key=lambda c: (c[0] - tx) ** 2 + (c[1] - ty) ** 2)
            hit = next(((cx, cy) for cx, cy in cands if free((cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2))), None)
            if hit:
                dd = (hit[0] - tx) ** 2 + (hit[1] - ty) ** 2
                if best is None or dd < best[0]:
                    best = (dd, rot, hit)
                break
    if best is None:
        return False
    _, rot, (cx, cy) = best
    put(ref, cx, cy, rot)
    obstacles.append(bbox(f))
    return True


# three top-side fiducials for assembly (review L12), board-only footprints near three corners, on the
# nearest free spot, before the tiles so that they keep their corners
_fid_lib = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints/Fiducial.pretty"
for _n, (_fx, _fy) in enumerate(((X0 + 8.0, Y0 + 8.0), (X0 + S - 8.0, Y0 + 8.0), (X0 + 8.0, Y0 + S - 8.0)), start=1):
    _ref = f"FID{_n}"
    if any(f.GetReference() == _ref for f in b.GetFootprints()):
        continue
    _f = pcbnew.FootprintLoad(_fid_lib, "Fiducial_1mm_Mask2mm")
    _f.SetReference(_ref)
    _f.SetValue("Fiducial")
    _f.SetAttributes(_f.GetAttributes() | pcbnew.FP_BOARD_ONLY | pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
    b.Add(_f)
    fps[_ref] = _f
    remaining.add(_ref)
    if not near_place(_ref, _fx, _fy):
        print(f"NO ROOM for {_ref}")
    remaining.discard(_ref)
# --- subsystem tiles: each floor-planned on its own (gen_tiles.py), tiled here by net pull (tile_place.py) ---
import json  # noqa: E402
import os  # noqa: E402
import tile_place  # noqa: E402
from tilelib import Netlist  # noqa: E402
TILES_DIR = os.path.join(os.path.dirname(os.path.abspath(PCB)), "tiles")
_G = json.load(open(os.path.join(TILES_DIR, "geom.json")))


def _apply(ref, x, y, deg):
    fps[ref].SetOrientationDegrees(deg)
    fps[ref].SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))


_poses, _lost = tile_place.run(fps, _G, Netlist(NETLIST, _T.PLACED_AS), obstacles, [RF_PATH, RF2_PATH], TILES_DIR, _apply)
_tiled = {r for t in _T.TILES for r in _T.members(t)} - set(_lost)
for _r in sorted(_tiled - fixed_refs):
    _m = _T.ACCESS.get(_r, {}).get("ring", 0.0)
    _l, _t, _rr, _b = bbox(fps[_r])
    obstacles.append((_l - _m, _t - _m, _rr + _m, _b + _m))
    remaining.discard(_r)
print(f"tiles placed {len(_poses)}, parts left to the block filler {len(remaining)}: {' '.join(sorted(remaining))}")
for name, (bx0, by0, bx1, by1), pred in BLOCKS:
    group = [r for r in todo if r in remaining and pred(r)]
    group.sort(key=lambda r: (not r.startswith(("U", "IC")), -((bbox(fps[r])[2] - bbox(fps[r])[0]) * (bbox(fps[r])[3] - bbox(fps[r])[1]))))
    for ref in group:
        if ref not in remaining:
            continue          # already placed as part of an IC's family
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
                    m = _T.ACCESS.get(ref, {}).get("ring", 0.0)
                    if free((x - m, y - m, x + w + m, y + h + m)):
                        put(ref, x + w / 2, y + h / 2, rot)
                        l, t, r, bt = bbox(f)
                        obstacles.append((l - m, t - m, r + m, bt + m))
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
RF_W = 0.376  # 50 ohm GCPW, 0.2 mm gap to L1 ground, L2 reference, JLC06161H-7628 (rfwidth.py)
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
for (xa, ya), (xb, yb) in zip(RF2_PATH, RF2_PATH[1:]):
    if abs(xa - xb) + abs(ya - yb) < 1e-6:
        continue
    t = pcbnew.PCB_TRACK(b)
    t.SetStart(pcbnew.VECTOR2I(mm(xa), mm(ya)))
    t.SetEnd(pcbnew.VECTOR2I(mm(xb), mm(yb)))
    t.SetWidth(mm(RF_W))
    t.SetLayer(pcbnew.F_Cu)
    t.SetNet(_a2.GetNet())
    b.Add(t)
FAB_NOTE = ("FAB NOTES (V3.2 hub core)\n"
            "1. Card-edge tongues J40-J43: hard gold fingers, about 30 uin (0.76 um), on BOTH tongue faces,\n"
            "   0.8 mm pitch, bevelled (chamfered) leading edge. ENIG alone is not enough.\n"
            "   Tongues 9.25 +/-0.10 mm wide, reaching 2.00 mm past the 91 mm outline; fingers 0.55 x 2.80 mm from\n"
            "   1.00 mm behind the tip; bevel 30 deg with a 0.45 mm flat on the tongue tips only; no copper in the\n"
            "   first 1.00 mm. Face slots: Samtec HSEC8-110-01-L-DV-A-K-TR (mating card per Samtec Fig 13).\n"
            "   The tip seats 0.47 mm above the slot floor at the nominal 4.5 mm face gap (-0.47 / +1.16 allowed).\n"
            "2. Structure: the frame and face fasteners carry all mechanical load; the edge connectors only\n"
            "   float and conduct.\n"
            "3. ALL vias epoxy filled and capped flat (IPC-4761 type VII): vias sit in SMD pads (U13 pads and underside\n"
            "   GND arrays, capacitor and crystal pads, under U18).\n"
            "   Minimum hole 0.2 mm: 0.5 / 0.2 mm vias (0.15 mm ring), only under U18 (LQFP-100); every other via 0.5 mm or larger with a\n"
            "   0.3 mm hole. Aspect ratio about 7.8 : 1 in the 1.5544 mm stackup. JLC forces the 4-wire Kelvin test and\n"
            "   FR-4 TG155 with this hole class.\n"
            "   TEST: thermal-cycle the first boards and measure the resistance of the single-path signal vias under U18\n"
            "   before and after (list in the handoff notes); the deploy and radio-reset lines have two barrels each.\n"
            "4. U12 / U10 thermal vias are tented both sides (they sit over the cell cradle).\n"
            "5. Order: stackup JLC06161H-7628 (RF feeds 0.376 mm), 4-wire Kelvin test, solvent cleaning,\n"
            "   no JLC conformal coat. BT11-BT14 tabbed cells and J4 are not assembled by JLC.\n"
            "6. J4 shunt removed on flight units (an installed J4 shorts WDT_DISABLE to GND); ATP confirms J4 open.\n"
            "\n"
            "LAYER PLAN (JLC06161H-7628, 1.6 mm, outer 1 oz, inner 0.5 oz)\n"
            "L1 F.Cu   parts, RF GCPW feeds (0.376 mm over L2), switch nodes and input-capacitor loops, fan-out\n"
            "L2 In1.Cu GND, never cut (0.2104 mm prepreg under L1: RF reference and L1 return)\n"
            "L3 In2.Cu signals, stripline between L4 GND (0.2104 mm) and L2 GND (0.40 mm core)\n"
            "L4 In3.Cu GND, never cut (U13 via array, every plane-to-plane via lands here)\n"
            "L5 In4.Cu power pours by region: +3V3 background, VBUSP, RF_VCC, VSOLAR islands (0.40 mm to L4)\n"
            "L6 B.Cu   GND pour (0.2104 mm under L5) plus short signal hops; cell-holder side, no parts")
# layer plan in the board itself: inner-layer names and types (the outer layers keep their KiCad names)
for _lid, _nm, _ty in ((pcbnew.In1_Cu, "L2_GND", pcbnew.LT_POWER), (pcbnew.In2_Cu, "L3_SIG", pcbnew.LT_SIGNAL),
                       (pcbnew.In3_Cu, "L4_GND", pcbnew.LT_POWER), (pcbnew.In4_Cu, "L5_PWR", pcbnew.LT_POWER)):
    b.SetLayerName(_lid, _nm)
    b.SetLayerType(_lid, _ty)
_t = pcbnew.PCB_TEXT(b)
_t.SetText(FAB_NOTE)
_t.SetLayer(pcbnew.Cmts_User)
_t.SetPosition(pcbnew.VECTOR2I(mm(X0 + S + 6), mm(Y0 + 2)))
_t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_LEFT)
_t.SetVertJustify(pcbnew.GR_TEXT_V_ALIGN_TOP)
_t.SetTextSize(pcbnew.VECTOR2I(mm(1.2), mm(1.2)))
_t.SetTextThickness(mm(0.15))
b.Add(_t)
b.Save(PCB)
print(f"overflow {len(overflow)}: {' '.join(overflow)}")
print(f"valley relief: {' '.join(VALLEY_RELIEF)}")
print(f"top courtyard area {top_area:.0f} mm2 = {100 * top_area / (S * S):.1f}% of {S * S:.0f} mm2")
