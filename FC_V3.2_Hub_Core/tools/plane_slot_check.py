"""Plane slot gate (stage 5 review 2, X3): no track of another net over or under a slot in a plane.

KiCad python: plane_slot_check.py <board.kicad_pcb> [--list]
A slot is a void enclosed by the copper of a plane layer (L2 and L4 ground, the L5 power pours) that holds two or more
barrels (vias, through-hole pads): their antipads have merged, and the return current of a track that crosses it has
to go round. Voids over SLOT_MAX mm2 are plane splits and cut-outs, not slots.
For every slot the tracks on the adjacent signal layers are tested (F.Cu and L3 against L2; L3 and B.Cu against L4;
B.Cu against L5):
  FAIL  the centre line of a track of a net that has no barrel in the slot runs MIN_IN mm or more inside it
  WARN  a track of one of the slot's own nets has OWN_MIN mm or more of centre line inside it and its centre line
        meets the land of none of the slot's barrels: it runs across the slot. (A track that ends on a barrel, or
        straps the row from barrel to barrel, has to lie in the slot; a shorter stretch is a track passing the rim.)
        A via's land is its disc. A through-hole pad's is the pad's copper: a track that ends anywhere on the pad
        ends on the barrel (review Z, Z1: the land was read as the drill's radius, and RX0's line into J18.6, ended
        on that oval pad 0.699 mm from its centre, counted as two crossings).
  graze the body of a foreign track overlaps the slot but its centre line does not (listed with --list, not failed)
Printed per plane: slots, their area, and the same for the slots made by vias alone (no through-hole pad) that hold
a net of the net stages (the three-via rows: the number the reviews track). Exits 1 on any FAIL.

The size of what vias cut out of a plane is bounded too (review O, O1: with a via allowed 0.80 mm from another
barrel, nothing else keeps a row of vias from cutting a plane through). bounds() reads the vias, not the hole they
end up in (review P, P1): a CUT is what the merged antipads of vias take out of a plane, whatever else that void
touches (a through-hole pad's void, the plane's outer edge, the gap between two pours). Each via that does not stand
in the plane's copper has the circle of its antipad (cut_ring()); circles nearer than the zones' least width merge, as
the filler prunes the web between them; what is left of that after the plane's copper is taken off is the cuts. A cut
none of whose vias has copper at its antipad cuts nothing (vias where the layer holds no pour) and is not read. By
the table BOUND:
  FAIL  a slot (one cut, two or more vias) over BOUND["area"] mm2 or BOUND["length"] mm
  FAIL  a row over BOUND["row"] mm: cuts joined through webs narrower than BOUND["neck"] (copper that thin is no
        plane for a return current)
A length is the longest extent in any direction (caliper(); review P, P2: the longer side of a box let a row at 45
degrees run 8.7 mm under a bound of 6.5). A slot or row that stood over a bound when the rule was made is named in
NAMED with its measure: it fails when it grows past that, when the entry is not needed, and when the entry gives more
than the board holds.

The crossing rule reads the same cuts (review Q, Q1). A cut of two or more vias that opens to the plane's outer edge,
to the gap between two pours or to a void over SLOT_MAX is no hole, and no slot held it: a line of another net between
two vias 1.25 mm apart failed in open copper and passed at the plane's edge. judge() takes such a cut as a slot too
(open_cuts(): its outline is the void); a cut that a slot holds is judged once, as that slot. A line of another net
that stood over such a cut when the rule was made is named in NAMED_CROSS with its measure, as in NAMED.

judge(), bounds() and report() read slots, cuts, barrels and tracks in mm and no KiCad object: the planner runs them
on its virtual board (planner/planes.py). A barrel is (x, y, net, "via" or "pth", radius) and, for a through-hole pad,
a sixth item on_pad(x, y): whether the point lies on the pad's copper. A slot is (inside, box, area, barrels): inside(x, y) says whether a point
lies in the void. A cut is (ring, vias): its outline and the vias in it.
"""
import math
import sys

SLOT_MAX = 200.0
MIN_IN = 0.05
OWN_MIN = 0.5
STEP = 0.02
ADJ = {"L2": ("F.Cu", "L3"), "L4": ("L3", "B.Cu"), "L5": ("B.Cu",)}      # plane -> the signal layers next to it
# nets the net stages route (maze_route.py STAGE_NETS): their via rows are the slots a routing change can remove
STAGE = {"VSOLAR", "DEPLOY1", "DEPLOY2", "Heater Output", "PAYLOAD_BATT", "VBUSP", "VSOLAR_INH", "C11P", "C12P", "C13P", "C14P", "BM",
         "VBATT_SENSE", "PACK_LS", "PACK-", "B-", "Dir_Chrg_In", "PACK_RAW", "V_SOLAR_SENSE", "PROT_MID", "INHIB_B", "INHIB_MID",
         "INHIB_MID2", "SOL_M1", "SOL_M2", "PAYLOAD_PWR", "VBUS", "F0_PWR", "F1_PWR", "F2_PWR", "F3_PWR", "F4_PWR", "F5_PWR"}
# PROPOSALS FOR THE OWNER (run s8a; review O, O1), all four in this one table. Each is chosen from the standing board's own planes (010dd67,
# copper hash 8945b19243553f02, KiCad's fill; planner/README.md "Plane bounds" has the distributions and how to print them again).
# The counts in the reasons below are run s8a's, read on the holes of vias alone and with a length by the box. By cuts and caliper (review P) the
# same board holds 37 slots and 82 rows on L2 and on L4, 84 and 78 on L5; the four numbers are unchanged.
BOUND = dict(
    # A slot of vias alone. L2 and L4 hold 36 each: the median 2.17 mm2 and 2.25 mm, nine in ten up to 2.82 mm2 and 2.90 mm (the net stages'
    # three-via rows), the largest 3.95 mm2 and 4.70 mm. L5 holds 60: nine in ten up to 2.82 mm2 and 3.00 mm, then 3.39, 3.68, 3.70, 5.57 and
    # 6.71 mm2. 4.0 mm2 is four lone antipads (0.96 mm2 each) and 4.0 mm four vias at 0.97 mm pitch or less: every ground slot passes by
    # area, the one slot a planner via has made (3.68 mm2 and 3.05 mm on L5, review O) passes, and three standing slots are over and named.
    area=4.0,
    length=4.0,
    # A web under this is no plane between two voids. KiCad's filler leaves none under 0.2 mm, and the standing webs pile up just above
    # that: of the 529 voids of vias alone on L2, 202 have their least web under 0.25 mm, 28 between 0.25 and 0.30, 56 between 0.30 and
    # 0.35. 0.30 mm is one and a half times the filler's least width and lies in that gap; two 0.6 mm vias under 1.40 mm apart leave less.
    neck=0.30,
    # A row of voids joined through such webs. L2 and L4 hold 81 each, L5 70; over 5 mm: 5 and 7; over 6.5 mm: 1 and 1. 6.5 mm is the
    # longest slot the board stands with (6.45 mm on L5): a row with webs in it may be as long as that and no longer. The two rows over it
    # are the columns of the I2C fan-out and are named.
    row=6.5,
)
# (planes, "slot" | "row", a via in it (x, y), mm2 of void, mm long, reason): standing copper over a bound, each with its measure (KiCad's fill of
# the board of copper hash 8945b19243553f02). Every via of every entry stands on f80a39a (the board of review N) and on 010dd67 (review O); none is
# a planner via's work at the 0.80 mm web. The first five were named when the rule was made (run s8a), their lengths then by the box. The other six
# came under the rule in run s8b (review P): three slots that no hole of vias alone held (P1) and three rows whose box was under the bound (P2).
# ONE entry is not standing copper: the L5 slot at (174.85, 163.70), named on the owner's typed ruling of 2026-12-10 21:14Z for RX0's via (run s10e).
# It is his exception for that one via, not a precedent: a plan's slot over a bound fails, and the bound stays 4.0 mm2.
NAMED = (
    (("L2", "L4"), "slot", (115.10, 123.45), 3.96, 4.71, "four +3V3 vias in a column at 1.20 mm pitch, x 115.10, y 121.05 to 124.65: under the area bound, 0.70 mm over "
                                                         "the length bound; no line of another net crosses it (the slot gate)"),
    (("L5",), "slot", (164.45, 140.55), 6.71, 6.56, "six ground vias in a row at 1.05 mm pitch, y 140.55, x 160.25 to 165.50, and ~{CHARGE}'s via at (160.15, 141.55), "
                                                    "in the +3V3 pour: the largest slot in open copper (review O, section 3)"),
    (("L5",), "slot", (131.10, 171.20), 5.58, 5.12, "three ground vias and the vias of BATT_SDA, ~{EFUSE_FLT} and ADC_DECAP, (129.05, 170.03) to (132.35, 172.30), in the "
                                                    "+3V3 pour: the second largest slot in open copper (review O, section 3)"),
    (("L5",), "slot", (150.00, 140.55), 10.59, 10.56, "ten ground vias in a row at 1.05 mm pitch, y 140.55, x 145.80 to 155.25, and ~{CHG_INT}'s via at (155.10, 141.60): the west "
                                                      "part of the same row of ground vias as the entry above, along the +3V3 pour's edge where it faces the VBUSP pour (it "
                                                      "shares 21.1 mm of its outline with the +3V3 pour and 5.9 mm with VBUSP); it opens into the gap between the two pours, so "
                                                      "no hole of vias alone held it (review P, P1)"),
    (("L5",), "slot", (157.75, 133.75), 5.36, 3.39, "the charger's six vias in three columns, two each of SW2, GND and SW1, (156.70, 133.70) to (158.90, 134.65), between the "
                                                    "+3V3 pour (6.2 mm of its outline) and the VBUSP pour (3.1 mm): over the area bound, under the length bound; it opens "
                                                    "into the gap between the two pours (review P, P1)"),
    (("L5",), "slot", (102.40, 147.50), 4.56, 4.86, "two VSOLAR vias, two ground vias and F2_PWR's via, (102.10, 148.00) to (103.18, 145.48), at the west edge of the +3V3 "
                                                    "pour: it opens to the pour's outer edge, so no hole held it (review P, P1)"),
    (("L5",), "slot", (174.85, 163.70), 4.61, 3.76, "THE OWNER'S EXCEPTION (Michael's typed ruling of 2026-12-10 21:14Z; review Y, Y4), the first slot named because of a plan: "
                                                    "every entry above is copper that stood when the rule was made. Four ground vias of the ILM heater driver (D24, U48), "
                                                    "(173.40, 163.14) to (175.50, 164.75), and RX0's via at (174.85, 163.70), which plan r1 of run s10e set so that RX0 reaches "
                                                    "the payload connector (U18.69 to J18.6): box (172.85..176.05, 162.20..165.30), 4.61 mm2 and 3.76 mm by the planner's "
                                                    "planes (KiCad's fill: 4.60 mm2), 0.61 mm2 over the area bound, under the length bound. It lies where the +3V3 pour meets "
                                                    "the VBUSP pour and opens into the gap between them; no B.Cu line crosses it. The board-wide bound stays 4.0 mm2 and no "
                                                    "other slot is named for a plan"),
    (("L2", "L4"), "row", (125.00, 172.45), 8.62, 10.33, "the SDA column of the I2C fan-out (the owner's sketch): nine vias, seven of them at 1.30 mm pitch on x 125.00, "
                                                        "y 167.15 to 176.30, each web 0.2 mm"),
    (("L5",), "row", (123.50, 171.80), 5.75, 7.66, "the SCL column of the I2C fan-out (the owner's sketch): five vias at 1.30 mm pitch on x 123.50 and a ground via, "
                                                   "y 167.90 to 174.45, each web 0.2 mm"),
    (("L2", "L4"), "row", (177.70, 123.70), 7.67, 8.20, "eight vias on a diagonal, (175.25, 124.90) to (180.50, 120.14): F5_SCL, ~{EFUSE_FLT}, three VSOLAR vias at 1.30 mm pitch "
                                                       "on x 177.70, FACE5_ENABLE, SDA0 and +3V3; 6.35 mm by its box, 0.15 mm under the bound, until a length was "
                                                       "read by caliper (review P, P2)"),
    (("L5",), "row", (177.70, 123.70), 6.71, 6.95, "the same diagonal in the +3V3 pour, without the +3V3 via: seven vias, (175.25, 124.90) to (179.80, 121.25); 5.65 mm by its "
                                                   "box (review P, P2)"),
    (("L5",), "row", (152.75, 173.24), 7.53, 7.06, "eight vias in five cuts in the +3V3 pour, (150.60, 170.62) to (155.47, 174.02): four ground vias, two of PACK_RAW, "
                                                   "SPI0_SCK and BATT_SCL; 6.18 mm by its box (review P, P2)"),
)
# (plane, signal layer, net, a via in the cut (x, y), mm of centre line in the cut, reason): standing lines of another net over or under a cut that
# no hole holds, each with its measure (KiCad's fill of the board of copper hash 8945b19243553f02). The crossing rule read holes alone until run
# s8c (review Q, Q1), so nothing judged them. An entry holds the net's whole centre line in that cut on that layer: it fails when that grows past
# the measure, when the entry is not needed, and when the entry gives more than the board holds.
NAMED_CROSS = (
    ("L5", "B.Cu", "F2_SCL", (102.40, 147.50), 0.35, "F2_SCL's 0.2 mm line on B.Cu, (102.54, 145.69) to (103.60, 146.75), runs 0.34 mm over the named slot of two VSOLAR vias, two "
                                                    "ground vias and F2_PWR's via at the west edge of the +3V3 pour, by the FACE2 connector; the slot opens to the pour's edge, "
                                                    "so the crossing rule, which read holes, did not judge it; it stood at f80a39a and at 010dd67 (review Q, section 2); its "
                                                    "return goes 4.9 mm round the slot at most (review Q, section 3). FOR THE OWNER: keep it or lay F2_SCL again"),
)
ANTIPAD = 0.25          # clearance of the plane zones (layer_plan.py): the filler leaves a via of another net a hole of its land radius + this
GROW = 0.006            # KiCad draws that hole as a polygon outside the circle, 0.005 mm at most, and adds 0.0005 mm to a clearance
CLOSE = 0.105           # two antipads merge when the web between them is under the zones' least width (0.2 mm): half of it, and 0.005 mm
TOUCH = 0.01            # a via has copper at its antipad when copper stands this near the circle
NAMED_SLACK = 0.05      # an entry may give this much more than the board holds (the planner's planes read an area within 0.01 mm2 of KiCad's)
CROSS_SLACK = 0.05      # the same for an entry of NAMED_CROSS, in mm (a centre line is sampled every STEP mm)
_WEB = {}               # (ring, ring) -> their distance: the planner's loop asks for the same pairs at every link


def short(n):
    return n.split("/")[-1]


def cut_ring(q, sides=48):
    """The circle that holds the antipad of the via q (a barrel) in a plane of another net, as a polygon drawn outside it."""
    r = (q[4] + ANTIPAD + GROW) / math.cos(math.pi / sides)
    return [(q[0] + r * math.cos(2 * math.pi * i / sides), q[1] + r * math.sin(2 * math.pi * i / sides)) for i in range(sides)]


def cuts(fill, barrels):
    """The cuts of one plane for bounds(), [(ring, vias)], from its copper (a SHAPE_POLY_SET). planner/planes.py makes the same from its virtual planes."""
    import pcbnew
    mm, MM = pcbnew.ToMM, pcbnew.FromMM
    at = lambda q: pcbnew.VECTOR2I(MM(q[0]), MM(q[1]))
    vias = [q for q in barrels if q[3] == "via" and not fill.Contains(at(q))]
    u = pcbnew.SHAPE_POLY_SET()
    for q in vias:
        u.NewOutline()
        for x, y in cut_ring(q):
            u.Append(MM(x), MM(y))
    u.Simplify()
    u.Inflate(MM(CLOSE), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, MM(0.002))
    u.Deflate(MM(CLOSE), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, MM(0.002))
    u.BooleanSubtract(fill)
    out = []
    for i in range(u.OutlineCount()):
        ring = [(mm(u.Outline(i).CPoint(k).x), mm(u.Outline(i).CPoint(k).y)) for k in range(u.Outline(i).PointCount())]
        box = _box(ring)
        inb = [q for q in vias if box[0] <= q[0] <= box[2] and box[1] <= q[1] <= box[3] and u.Contains(at(q), i)]
        if any(math.sqrt(fill.SquaredDistance(at(q))) <= MM(q[4] + ANTIPAD + GROW + TOUCH) for q in inb):
            out.append((ring, inb))
    return out


def slots(b, layer, barrels):
    """(slots, cuts) of one plane layer of a board (a pcbnew layer id): the slots for judge() (the voids of SLOT_MAX mm2 or
    less that hold two or more barrels), and the cuts for bounds()."""
    import pcbnew
    mm, MM = pcbnew.ToMM, pcbnew.FromMM
    fill = pcbnew.SHAPE_POLY_SET()
    for z in b.Zones():
        if not z.GetIsRuleArea() and z.IsOnLayer(layer) and z.IsFilled():
            fill.BooleanAdd(pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(layer)))      # the sum comes back with its holes as holes
    out = []
    for i in range(fill.OutlineCount()):
        for h in range(fill.HoleCount(i)):
            ring = fill.Hole(i, h)
            void = pcbnew.SHAPE_POLY_SET()
            void.NewOutline()
            for q in range(ring.PointCount()):
                void.Append(ring.CPoint(q).x, ring.CPoint(q).y)
            void.BooleanSubtract(fill)          # a pour that stands inside the hole is not void
            bx = void.BBox()
            box = (mm(bx.GetLeft()), mm(bx.GetTop()), mm(bx.GetRight()), mm(bx.GetBottom()))
            area = void.Area() / 1e12
            if area > SLOT_MAX:
                continue
            inb = [q for q in barrels if box[0] <= q[0] <= box[2] and box[1] <= q[1] <= box[3] and void.Contains(pcbnew.VECTOR2I(MM(q[0]), MM(q[1])))]
            if len(inb) >= 2:
                out.append((lambda x, y, v=void: v.Contains(pcbnew.VECTOR2I(MM(x), MM(y))), box, area, inb))
    return sorted(out, key=lambda s: (s[1], s[2])), cuts(fill, barrels)


def inside_len(inside, a, e, off=0.0):
    """mm of the line a-e (moved off mm to its left) that lies in the void."""
    L = math.dist(a, e)
    if L < 1e-9:
        return 0.0
    ux, uy = (e[0] - a[0]) / L, (e[1] - a[1]) / L
    n = max(1, int(L / STEP))
    hit = sum(1 for k in range(n + 1) if inside(a[0] + ux * L * k / n - uy * off, a[1] + uy * L * k / n + ux * off))
    return hit * L / (n + 1)


def seg_dist(a, e, q):
    L2 = (e[0] - a[0]) ** 2 + (e[1] - a[1]) ** 2
    u = 0.0 if L2 == 0 else max(0.0, min(1.0, ((q[0] - a[0]) * (e[0] - a[0]) + (q[1] - a[1]) * (e[1] - a[1])) / L2))
    return math.hypot(q[0] - a[0] - u * (e[0] - a[0]), q[1] - a[1] - u * (e[1] - a[1]))


def in_ring(ring):
    """inside(x, y) of a cut's outline."""
    edges = [(a, e) for a, e in zip(ring, ring[1:] + ring[:1]) if a[1] != e[1]]

    def inside(x, y):
        return sum(1 for a, e in edges if (a[1] <= y < e[1] or e[1] <= y < a[1]) and a[0] + (y - a[1]) * (e[0] - a[0]) / (e[1] - a[1]) > x) % 2 == 1
    return inside


def open_cuts(ss, cuts):
    """The cuts of two or more vias that none of the slots ss holds (they open to the plane's edge, a gap between pours or a void over SLOT_MAX),
    as slots for judge(). A cut whose vias all stand in one slot is that slot's void or a part of it."""
    held = [{q[:2] for q in s[3]} for s in ss]
    return [(in_ring(ring), _box(ring), _area(ring), vias) for ring, vias in cuts if len(vias) >= 2 and not any(all(q[:2] in h for q in vias) for h in held)]


def judge(plane, ss, tracks, cuts=(), named=None):
    """One plane's slots ss, and its cuts that no slot holds, against the tracks next to it. tracks: {layer name: [(start, end, width, net)]}.
    named: the entries of NAMED_CROSS (the table's when None). Returns dict(slots, rows, fails, warns, grazes, open, named, stale): open is the
    cuts judged as slots, named the standing crossings an entry holds [(entry, mm)], stale the FAIL lines of entries that are not needed."""
    fails, warns, grazes, kept, stale = [], [], [], [], []
    named = [e for e in (NAMED_CROSS if named is None else named) if e[0] == plane]
    rows = [s for s in ss if all(q[3] == "via" for q in s[3]) and {short(q[2]) for q in s[3]} & STAGE]
    extra = open_cuts(ss, cuts)
    over = {}       # named entry -> [mm of its net's centre line in its cut, the lines' texts]
    for k, (void, box, area, inb) in enumerate(list(ss) + extra):
        nets = {q[2] for q in inb}
        is_cut = k >= len(ss)
        where = f"{plane} slot ({box[0]:.2f}..{box[2]:.2f}, {box[1]:.2f}..{box[3]:.2f}) [{','.join(sorted(short(n) for n in nets))}]"
        what = "the slot (a cut of merged antipads that no hole holds)" if is_cut else "the slot"
        for al in ADJ[plane]:
            for a, e, w, net in tracks.get(al, ()):
                r = w / 2
                if max(a[0], e[0]) + r < box[0] or min(a[0], e[0]) - r > box[2] or max(a[1], e[1]) + r < box[1] or min(a[1], e[1]) - r > box[3]:
                    continue
                cl = inside_len(void, a, e)
                text = f"{where}: {al} {short(net)} {w:.2f} mm track ({a[0]:.2f},{a[1]:.2f})-({e[0]:.2f},{e[1]:.2f}), centre line {cl:.2f} mm in {what}"
                if net not in nets:
                    if cl >= MIN_IN:
                        ent = next((n for n in named if is_cut and n[1] == al and n[2] == short(net) and any(math.hypot(q[0] - n[3][0], q[1] - n[3][1]) < 0.01 for q in inb)), None)
                        if ent is None:
                            fails.append(text)
                        else:
                            got = over.setdefault(ent, [0.0, []])
                            got[0] += cl
                            got[1].append(text)
                    elif cl > 0 or inside_len(void, a, e, r) > 0 or inside_len(void, a, e, -r) > 0:
                        grazes.append(text)
                elif cl >= OWN_MIN and not any(q[2] == net and (seg_dist(a, e, q[:2]) <= q[4] + 0.01 or (len(q) > 5 and (q[5](*a) or q[5](*e)))) for q in inb):
                    warns.append(text)
    for ent in named:
        name = f"the NAMED_CROSS entry of plane_slot_check.py for {ent[2]} on {ent[1]} over the cut at ({ent[3][0]:.2f}, {ent[3][1]:.2f}) on {plane}"
        if ent not in over:
            stale.append(f"plane slot crossing: {name} is not needed (no such line in such a cut)")
            continue
        mm_in, texts = over[ent]
        if mm_in > ent[4] + 1e-9:
            fails += [f"{t}, {mm_in:.2f} mm of the net in all, over its named measure of {ent[4]:g} mm" for t in texts]
        elif ent[4] > mm_in + CROSS_SLACK:
            fails.append(f"plane slot crossing: {name} gives {ent[4]:g} mm, more than the board holds ({mm_in:.2f} mm)")
        else:
            kept.append((ent, mm_in))
    return dict(slots=ss, rows=rows, fails=fails, warns=warns, grazes=grazes, open=extra, named=kept, stale=stale)


def _box(ring):
    return min(x for x, _ in ring), min(y for _, y in ring), max(x for x, _ in ring), max(y for _, y in ring)


def _area(ring):
    return abs(sum(a[0] * e[1] - e[0] * a[1] for a, e in zip(ring, ring[1:] + ring[:1]))) / 2


def caliper(pts):
    """The longest extent of a set of points in any direction: the largest distance between two corners of their hull."""
    pts = sorted(set(pts))

    def half(ps):
        h = []
        for p in ps:
            while len(h) >= 2 and (h[-1][0] - h[-2][0]) * (p[1] - h[-2][1]) - (h[-1][1] - h[-2][1]) * (p[0] - h[-2][0]) <= 0:
                h.pop()
            h.append(p)
        return h[:-1]
    hull = half(pts) + half(pts[::-1]) if len(pts) > 2 else pts
    return max((math.dist(a, e) for i, a in enumerate(hull) for e in hull[i + 1:]), default=0.0)


def web(ra, rb):
    """mm of copper between two cuts of one plane: the least distance between their outlines (they do not cross, so it lies at a corner of one)."""
    key = (ra, rb)
    if key not in _WEB:
        if len(_WEB) > 400000:
            _WEB.clear()
        _WEB[key] = min(seg_dist(a, e, q) for one, other in ((ra, rb), (rb, ra)) for q in one for a, e in zip(other, other[1:] + other[:1]))
    return _WEB[key]


def bounds(plane, cuts, bound=None, named=None):
    """The size bounds on one plane's cuts [(ring, vias)]: dict(slots, rows, fails, stale). slots and rows: (box, mm2, mm long by caliper(),
    vias, cuts in it, named entry or None), every slot (a cut of two or more vias) and every row of two or more cuts."""
    B = BOUND if bound is None else bound
    named = [e for e in (NAMED if named is None else named) if plane in e[0]]
    vs = sorted(((_box(r), tuple(map(tuple, r)), inb) for r, inb in cuts if inb), key=lambda v: v[0])
    par = list(range(len(vs)))

    def find(i):
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i
    for i, (bi, ri, _) in enumerate(vs):
        for j in range(i + 1, len(vs)):
            bj, rj, _ = vs[j]
            if bj[0] >= bi[2] + B["neck"]:
                break
            if bj[1] < bi[3] + B["neck"] and bi[1] < bj[3] + B["neck"] and web(ri, rj) < B["neck"] - 1e-9:
                par[find(j)] = find(i)
    groups = {}
    for i in range(len(vs)):
        groups.setdefault(find(i), []).append(i)

    def item(ids):
        bx = [vs[i][0] for i in ids]
        box = (min(q[0] for q in bx), min(q[1] for q in bx), max(q[2] for q in bx), max(q[3] for q in bx))
        return [box, sum(_area(list(vs[i][1])) for i in ids), caliper([p for i in ids for p in vs[i][1]]), [q for i in ids for q in vs[i][2]], len(ids), None]
    found = {"slot": [item([i]) for i in range(len(vs)) if len(vs[i][2]) >= 2], "row": [item(ids) for ids in groups.values() if len(ids) >= 2]}
    over = {"slot": lambda it: it[1] > B["area"] + 1e-9 or it[2] > B["length"] + 1e-9, "row": lambda it: it[2] > B["row"] + 1e-9}
    text = {"slot": lambda it: f"{len(it[3])} vias whose antipads merge into one cut of {it[1]:.2f} mm2, {it[2]:.2f} mm long (bounds {B['area']:g} mm2, {B['length']:g} mm)",
            "row": lambda it: f"a row of {len(it[3])} vias in {it[4]} cuts joined through webs under {B['neck']:g} mm, {it[2]:.2f} mm long (bound {B['row']:g} mm), {it[1]:.2f} mm2 of void"}
    fails, stale = [], []
    for e in named:
        planes, kind, at, e_area, e_len, why = e
        it = next((it for it in found[kind] if any(math.hypot(q[0] - at[0], q[1] - at[1]) < 0.01 for q in it[3])), None)
        name = f"the NAMED entry of plane_slot_check.py for the {kind} at ({at[0]:.2f}, {at[1]:.2f}) on {plane}"
        if it is None or not over[kind](it):
            stale.append(f"plane slot bounds: {name} is not needed ({'no such ' + kind if it is None else text[kind](it)})")
            continue
        it[5] = e
        if it[1] > e_area + 1e-9 or it[2] > e_len + 1e-9:
            fails.append(f"{plane} slot{' row' if kind == 'row' else ''} ({it[0][0]:.2f}..{it[0][2]:.2f}, {it[0][1]:.2f}..{it[0][3]:.2f}) [{','.join(sorted({short(q[2]) for q in it[3]}))}]: {text[kind](it)}, "
                         f"over its named measure of {e_area:g} mm2 and {e_len:g} mm")
        elif e_area > it[1] + NAMED_SLACK or e_len > it[2] + NAMED_SLACK:
            fails.append(f"plane slot bounds: {name} gives {e_area:g} mm2 and {e_len:g} mm, more than the board holds ({it[1]:.2f} mm2, {it[2]:.2f} mm)")
    for kind in ("slot", "row"):
        for it in found[kind]:
            if it[5] is None and over[kind](it):
                fails.append(f"{plane} slot{' row' if kind == 'row' else ''} ({it[0][0]:.2f}..{it[0][2]:.2f}, {it[0][1]:.2f}..{it[0][3]:.2f}) [{','.join(sorted({short(q[2]) for q in it[3]}))}]: {text[kind](it)}")
    return dict(slots=found["slot"], rows=found["row"], fails=fails, stale=stale, bound=B)


def check(b):
    import pcbnew
    mm = pcbnew.ToMM
    ids = {"L2": pcbnew.In1_Cu, "L4": pcbnew.In3_Cu, "L5": pcbnew.In4_Cu, "F.Cu": pcbnew.F_Cu, "L3": pcbnew.In2_Cu, "B.Cu": pcbnew.B_Cu}
    name = {i: n for n, i in ids.items()}
    barrels = [(mm(t.GetPosition().x), mm(t.GetPosition().y), t.GetNetname(), "via", mm(t.GetWidth(pcbnew.F_Cu)) / 2)
               for t in b.GetTracks() if t.GetClass() == "PCB_VIA"]
    barrels += [(mm(p.GetPosition().x), mm(p.GetPosition().y), p.GetNetname(), "pth", mm(p.GetDrillSize().x) / 2,
                 lambda x, y, p=p: p.HitTest(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))))
                for f in b.GetFootprints() for p in f.Pads() if p.GetDrillSize().x > 0]
    tracks = {}
    for t in b.GetTracks():
        if t.GetClass() != "PCB_VIA" and t.GetLayer() in name:
            tracks.setdefault(name[t.GetLayer()], []).append(((mm(t.GetStart().x), mm(t.GetStart().y)), (mm(t.GetEnd().x), mm(t.GetEnd().y)), mm(t.GetWidth()), t.GetNetname()))
    res = {}
    for plane in ADJ:
        ss, cs = slots(b, ids[plane], barrels)
        res[plane] = dict(judge(plane, ss, tracks, cs), bounds=bounds(plane, cs))
    return res


def report(res, list_=False, say=print):
    """Print the gate's lines for {plane: judge()}; returns the number of failures."""
    bad = 0
    for plane, r in res.items():
        say(f"plane slots {plane}: {len(r['slots'])} slots, {sum(s[2] for s in r['slots']):.1f} mm2; via rows of the net stages "
            f"{len(r['rows'])}, {sum(s[2] for s in r['rows']):.1f} mm2; foreign crossings {len(r['fails'])}, own-net crossings {len(r['warns'])}, grazes {len(r['grazes'])}")
        for t in r["fails"] + r.get("stale", []):
            say("FAIL " + t)
        for t in r["warns"]:
            say("WARN " + t)
        if r.get("open") or r.get("named"):
            say(f"plane slot crossings {plane}: {len(r['open'])} cuts of two or more vias that no hole holds are judged as slots; {len(r['named'])} standing crossings named")
        if list_:
            for ent, mm_in in r.get("named", ()):
                say(f"  named crossing {ent[2]} on {ent[1]} over the cut at ({ent[3][0]:.2f}, {ent[3][1]:.2f}): {mm_in:.2f} mm of centre line (named {ent[4]:g} mm)")
            for t in r["grazes"]:
                say("graze " + t)
            for void, box, area, inb in r["rows"]:
                say(f"  row slot ({box[0]:.2f}..{box[2]:.2f}, {box[1]:.2f}..{box[3]:.2f}) {area:.2f} mm2, {len(inb)} vias {','.join(sorted({short(q[2]) for q in inb}))} at "
                    + " ".join(f"({q[0]:.2f},{q[1]:.2f})" for q in inb))
        bad += len(r["fails"]) + len(r.get("stale", []))
        bd = r.get("bounds")
        if bd:
            B, big = bd["bound"], lambda its, k: max((it[k] for it in its), default=0.0)
            say(f"plane slot bounds {plane}: {len(bd['slots'])} slots of merged antipads, the largest {big(bd['slots'], 1):.2f} mm2, the longest {big(bd['slots'], 2):.2f} mm (bounds {B['area']:g} mm2, {B['length']:g} mm; "
                f"{sum(1 for it in bd['slots'] if it[5])} named); {len(bd['rows'])} rows through webs under {B['neck']:g} mm, the longest {big(bd['rows'], 2):.2f} mm (bound {B['row']:g} mm; {sum(1 for it in bd['rows'] if it[5])} named)")
            for t in bd["fails"] + bd["stale"]:
                say("FAIL " + t)
            if list_:
                for kind, its in (("slot", bd["slots"]), ("row", bd["rows"])):
                    for it in its:
                        if it[5]:
                            say(f"  named {kind} ({it[0][0]:.2f}..{it[0][2]:.2f}, {it[0][1]:.2f}..{it[0][3]:.2f}) {it[1]:.2f} mm2, {it[2]:.2f} mm long, {len(it[3])} vias in {it[4]} cuts (named {it[5][3]:g} mm2, {it[5][4]:g} mm)")
            bad += len(bd["fails"]) + len(bd["stale"])
    say(f"plane slot check: {bad} failures, {sum(len(r['warns']) for r in res.values())} own-net crossings")
    return bad


if __name__ == "__main__":
    import pcbnew
    sys.exit(1 if report(check(pcbnew.LoadBoard(sys.argv[1])), "--list" in sys.argv) else 0)
