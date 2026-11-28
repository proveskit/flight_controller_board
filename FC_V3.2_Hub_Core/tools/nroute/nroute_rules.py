"""nroute_rules.py: the rule table of the negotiated router (nroute_rs). Data only: a new group is routed by adding
rows here, not by writing a planner. HARD rows are limits the search cannot break (its state space and block maps);
COST rows are what it may trade. Owner's decisions of design rounds 1 and 2 (Q1 to Q11) are named where they bind."""
GRID = dict(pitch=0.05, x0=99.0, y0=96.0, x1=195.0, y1=193.0)
MCU_IN = (153.7, 152.2, 170.8, 169.3)      # inside it a track is 0.15 mm wide (rule area mcu_escape)

# HARD (Q1): vias between two parts of a net, pairs side by side, clearance (in the maps of grid.py), H / V / 45 (the
# moves of the search), keep-aways (maps). alone_max: the longest way one line of a pair may run without the other at
# an end, where the two pads do not stand side by side (the USB pair holds 4.0 by the same measure).
CLASSES = {
    "i2c": dict(maxv=4, pair=dict(gap=0.2, alone_max=5.0, merge_r=2.5),
                via5=dict(limit=5, per_group=2)),      # Q9: pre-approved, applied and listed
    "ctl": dict(maxv=4, pair=None, via5=dict(limit=5, per_group=0)),
}
# COST (Q1): length per layer (F.Cu, L3, B.Cu), a via, a 45 degree turn, running beside a switching line, a via in an
# L5 pour. minrun: cells of 0.05 mm a line runs straight after a turn; 2 (was 6) lets a pair's line jog the 0.1 mm
# between the pair's 0.4 mm pitch and a part's 0.5 / 0.65 mm pins inside the 5 mm it may run alone (run x2).
COSTS = dict(lc_f=1.12, lc_l3=1.0, lc_b=1.3, via_cost=7.0, turn=0.3, minrun=2, fat_minrun=10, beside_switching=2.5,
             l5_via=dict(VBUSP=40.0, other=1.5), end_w=2.0,
             via_cost_multidrop=20.0, multidrop_parts=3)      # a net of more than 3 parts keeps its vias for the parts still to join
# The negotiation (Q4: every setting is written into the result): price of a foreign claim in pass 0, its growth per
# pass, the history added to a clashing cell, the most passes before what still clashes is laid with blocks, the most
# states one search may settle (a search that runs out counts as no way), the weight of the distance left, the vias
# a drop (one part joining a bus of several) is first tried with (a preference: it is tried without it after), and
# vbound: prune states that can no longer end within the via limit (a 0-1 sweep from the goal; exact, never loses a way).
NEGOTIATION = dict(pen0=0.5, grow=1.5, h_inc=0.3, max_pass=4, max_pops=4000000, hw=1.1, drop_vias=1, vbound=1,
                   own_near=0.5)      # a cell beside the net's own copper (a second line alongside it): see nroute_rs cell()

# Lock tiers (Q2). HARD never moves. SOFT may be re-laid at a cost and is listed in the run report; this version
# keeps SOFT copper where it is (soft moves: 0) and only records the tier.
LOCK = dict(
    HARD=("reference tiles", "RF feeds and fences", "power loops and L5 pours", "hand-drawn copper", "MCU escape"),
    SOFT=("stage 5 / 6 signal and power runs outside a reference tile",),
)
# Lanes kept for what is routed later: (layer index or None, box in board mm, vias kept out too). From s6n defs.py.
RES_FIRE = [
    (1, (140.0, 141.0, 156.0, 144.8), True),      # FIRE_DEPLOY1_A / 1_B / 2_B + ILM_ARM: L3 lanes y 141.2 to 144.6
    (1, (153.3, 141.0, 155.6, 152.0), True),      # the door at x 153.4 to 155.5
    (None, (145.5, 141.8, 153.0, 147.5), True),   # the north pocket's via sites
]
KEEP_PADS = [((170.5, 129.0, 172.3, 130.7), "Q11.1 INH_EN3"), ((126.9, 180.0, 128.5, 181.7), "R176.1 / U40.2 FACE2_ENABLE"),
             ((135.9, 174.2, 137.3, 175.8), "U50.2 / U50.3 ILM_F3 / ILM_F4"), ((133.9, 177.0, 135.6, 178.1), "U50.15 / U50.16 ILM_F0 / ILM_F1")]
RES_INH = ([(1, (112.0, 184.5, 188.0, 185.5), True)]                                                      # INH_EN1 / INH_EN2
           + [(0, (154.3, 100.4, 171.0, 101.3), True), (0, (154.3, 100.4, 155.3, 105.3), True)]           # FC_RESET's F.Cu way
           + [(k, bx, True) for bx, _ in KEEP_PADS for k in (0, 1, 2)])
# No searched F.Cu line under these parts' bodies. Empty: the second I2C attempt kept the mux U3 free this way (a call
# for that run, not one of the owner's hard limits); here it walled 3 mux pads in, their only way out being inward.
NO_F_UNDER = ()
# Lanes held out of a part's pads against the other nets: (toward its centre, away from it), mm; others 0.5 / 0.5.
EXITS = {"U3": (0.0, 0.0), "U32": (0.0, 0.4), "U33": (0.0, 0.4), "U34": (0.0, 0.4), "U35": (0.0, 0.4), "U16": (0.0, 0.0)}

LONG, M4, STD, FAR = 25.0, 4.0, 10.0, 15.0      # search margin round a leg's ends, mm: LONG when the ends are more than FAR apart
# Groups (the rip-up unit): class, the nets (clock first), the legs per net as (pad, pad, margin). Leg i of the two
# nets is laid as ONE pair when both join the same two parts; otherwise each is a single line. From s6n defs.ALL.
# A single leg starts at its first pad and may end on any line of its second pad's piece: a pull-up names its own pad
# first, so it can tee onto the bus wherever the bus passes it. Leg order is the via budget's order: the hop whose via is forced (front to back finger: 1) first, then the pair, which
# can trade length for vias, then the pull-up drops, which tee onto the pair's line wherever it passes them (a pull-up
# laid first ran up to 85 mm with 4 vias and left the pair no budget nor room: run p4). F2's
# pair goes to the BACK finger: the front fingers' pocket has no via site (s6n REPORT), so only the finger hop stays open.
GROUPS = {
    # The buses are chains, not stars: a part's two pins take one pair in and one pair out, never three pairs (the
    # star at J5.4, U37.14 and U3.14 of s6n defs.ALL left the second and third pair no way into the pins: runs d3, p1
    # to p8). Pull-ups last, they tee onto the bus lines; but R89 / R88 sit 1.7 mm from the mux pins and go first: their
    # pads widen the end the battery pairs can reach (run p12: with them last U33's pair found no way in).
    "I2C1": ("i2c", ("SCL1", "SDA1"), [("U15.1", "U18.15"), ("U18.15", "J5.4"), ("IC3.8", "J5.4"), ("U7.13", "IC3.8"), ("R39.1", "U15.1")],
             [("U15.16", "U18.16"), ("U18.16", "J5.3"), ("IC3.2", "J5.3"), ("U7.14", "IC3.2"), ("R41.1", "U15.16")]),
    "I2C0": ("i2c", ("SCL0", "SDA0"), [("U50.13", "U3.22"), ("U3.22", "U18.92"), ("U18.92", "U37.14"), ("U37.14", "U8.5"), ("U16.5", "U50.13"), ("R6.1", "U8.5")],
             [("U50.14", "U3.23"), ("U3.23", "U18.93"), ("U18.93", "U37.15"), ("U37.15", "U8.6"), ("U16.6", "U50.14"), ("R25.1", "U8.6")]),
    "BATT": ("i2c", ("BATT_SCL", "BATT_SDA"), [("R89.1", "U3.14"), ("U33.1", "U3.14"), ("U32.1", "U3.14"), ("U34.1", "U33.1"), ("U35.1", "U34.1"), ("U35.4", "U35.1")],
             [("R88.1", "U3.13"), ("U33.6", "U3.13"), ("U32.6", "U3.13"), ("U34.6", "U33.6"), ("U35.6", "U34.6"), ("U34.4", "U34.6")]),
    "F0": ("i2c", ("F0_SCL", "F0_SDA"), [("J40.5b", "J40.5", M4), ("U3.5", "J40.5"), ("R44.1", "U3.5")], [("J40.6b", "J40.6", M4), ("U3.4", "J40.6"), ("R62.1", "U3.4")]),
    "F5": ("i2c", ("F5_SCL", "F5_SDA"), [("J2.5", "U3.18"), ("R72.1", "U3.18")], [("J2.6", "U3.17"), ("R73.1", "U3.17")]),
    "TOP": ("i2c", ("SCL_Top", "SDA_Top"), [("U3.20", "J16.7")], [("U3.19", "J16.5")]),
    "F1": ("i2c", ("F1_SCL", "F1_SDA"), [("J41.5b", "J41.5", M4), ("U3.7", "J41.5"), ("R45.1", "U3.7")], [("J41.6b", "J41.6", M4), ("U3.6", "J41.6"), ("R61.1", "U3.6")]),
    "F2": ("i2c", ("F2_SCL", "F2_SDA"), [("U3.9", "J42.5b"), ("R53.1", "U3.9"), ("J42.5", "J42.5b", M4)], [("U3.8", "J42.6b"), ("R60.1", "U3.8"), ("J42.6", "J42.6b", M4)]),
    "F3": ("i2c", ("F3_SCL", "F3_SDA"), [("J43.5b", "J43.5", M4), ("U3.11", "J43.5"), ("R56.1", "U3.11")], [("J43.6b", "J43.6", M4), ("U3.10", "J43.6"), ("R59.1", "U3.10")]),
    "F4": ("i2c", ("F4_SCL", "F4_SDA"), [("U3.16", "J1.5"), ("R57.1", "J1.5")], [("U3.15", "J1.6"), ("R58.1", "J1.6")]),
    "MUXRST": ("ctl", ("~{MUX_RESET}",), [("U18.51", "U3.3")], []),
}
