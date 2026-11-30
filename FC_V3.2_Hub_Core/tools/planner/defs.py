"""defs.py: every open I2C link of board_usb as legs per bus. A leg (pad a, pad b, options) joins the piece of the net
that holds a to the piece that holds b (a tee onto b's drawn lines is allowed). Trunk legs first, drops after."""
LONG = dict(lc=(3.0, 1.0, 1.6))
SOFT = dict(fats=())
M4 = dict(margin=4.0)
ALL = {
 "1": ("SCL1", "SDA1", [("U18.15", "J5.4", LONG), ("IC3.8", "J5.4"), ("U7.13", "J5.4"), ("U15.1", "U18.15", LONG), ("R39.1", "U15.1")],
                  [("U18.16", "J5.3", LONG), ("IC3.2", "J5.3"), ("U7.14", "J5.3"), ("U15.16", "U18.16", LONG), ("R41.1", "U15.16")]),
 "0": ("SCL0", "SDA0", [("U50.13", "U3.22"), ("U3.22", "U37.14", LONG), ("U18.92", "U37.14", SOFT), ("U8.5", "U37.14"), ("R6.1", "U8.5", SOFT), ("U16.5", "U18.92", LONG)],
                  [("U50.14", "U3.23"), ("U3.23", "U37.15", LONG), ("U18.93", "U37.15"), ("U8.6", "U37.15"), ("R25.1", "U8.6"), ("U16.6", "U18.93", LONG)]),
 "B": ("BATT_SCL", "BATT_SDA", [("R89.1", "U3.14"), ("U33.1", "U3.14"), ("U32.1", "U3.14"), ("U34.1", "U3.14", LONG), ("U35.1", "U34.1", LONG), ("U35.4", "U35.1")],
                          [("R88.1", "U3.13"), ("U33.6", "U3.13"), ("U32.6", "U3.13"), ("U34.6", "U3.13", LONG), ("U35.6", "U34.6", LONG), ("U34.4", "U34.6")]),
 "F0": ("F0_SCL", "F0_SDA", [("U3.5", "J40.5", LONG), ("R44.1", "U3.5"), ("J40.5b", "J40.5", M4)], [("U3.4", "J40.6", LONG), ("R62.1", "U3.4"), ("J40.6b", "J40.6", M4)]),
 "F5": ("F5_SCL", "F5_SDA", [("U3.18", "R72.1", LONG), ("J2.5", "U3.18", LONG)], [("U3.17", "R73.1", LONG), ("J2.6", "U3.17", LONG)]),
 "T": ("SCL_Top", "SDA_Top", [("U3.20", "J16.7", LONG)], [("U3.19", "J16.5", LONG)]),
 "F1": ("F1_SCL", "F1_SDA", [("U3.7", "J41.5", LONG), ("R45.1", "U3.7"), ("J41.5b", "J41.5", M4)], [("U3.6", "J41.6", LONG), ("R61.1", "U3.6"), ("J41.6b", "J41.6", M4)]),
 "F2": ("F2_SCL", "F2_SDA", [("R53.1", "U3.9"), ("U3.9", "J42.5", LONG), ("J42.5b", "J42.5", M4)], [("R60.1", "U3.8"), ("U3.8", "J42.6", LONG), ("J42.6b", "J42.6", M4)]),
 "F3": ("F3_SCL", "F3_SDA", [("U3.11", "J43.5", LONG), ("R56.1", "U3.11"), ("J43.5b", "J43.5", M4)], [("U3.10", "J43.6", LONG), ("R59.1", "U3.10"), ("J43.6b", "J43.6", M4)]),
 "F4": ("F4_SCL", "F4_SDA", [("U3.16", "J1.5", LONG), ("R57.1", "J1.5")], [("U3.15", "J1.6", LONG), ("R58.1", "J1.6")]),
 "M": ("~{MUX_RESET}", None, [("U18.51", "U3.3", LONG)], []),
}
RES_FIRE = [
    (1, (140.0, 141.0, 156.0, 144.8), True),      # FIRE_DEPLOY1_A / 1_B / 2_B + ILM_ARM: L3 lanes y 141.2 to 144.6 and their via sites
    (1, (153.3, 141.0, 155.6, 152.0), True),      # the door at x 153.4 to 155.5
    (None, (145.5, 141.8, 153.0, 147.5), True),   # the north pocket's via sites
]
RES_INH = [(1, (112.0, 184.5, 188.0, 185.5), True)]      # INH_EN1 / INH_EN2: L3 y 184.7 to 185.3
# FC_RESET (J16.2 to TP2) keeps its one F.Cu way: west of J16.1 up to the lane north of USB D- (centre y 100.6 to 101.1), east to TP2 (review A5)
RES_FCRESET = [(0, (154.3, 100.4, 171.0, 101.3), True), (0, (154.3, 100.4, 155.3, 105.3), True)]
RES_INH = RES_INH + RES_FCRESET      # kept in every variant
# Via spots kept for pads of other nets that the I2C plan would wall in (escape flood, stage5/review2/escape2.py: a pad
# with no via spot in reach and no 4 mm of way): no I2C track or via on any layer in these boxes
KEEP_PADS = [((170.5, 129.0, 172.3, 130.7), "Q11.1 INH_EN3"), ((126.9, 180.0, 128.5, 181.7), "R176.1 / U40.2 FACE2_ENABLE"),
             ((135.9, 174.2, 137.3, 175.8), "U50.2 / U50.3 ILM_F3 / ILM_F4, east of the ADC"), ((133.9, 177.0, 135.6, 178.1), "U50.15 / U50.16 ILM_F0 / ILM_F1, south of the ADC")]
RES_INH = RES_INH + [(k, bx, True) for bx, _ in KEEP_PADS for k in (0, 1, 2)]
# FACE2_ENABLE (R176.1 / U40.2): the B.Cu pour under the e-fuse block leaves no via spot beside the pads; its ratsnest goes east to U18.40.
# Kept: an F.Cu lane east from R176.1 on y 181.55 and the via spot east of the pour at (133.4, 182.4) on every layer (s6p)
KEEP_LANES = [((128.0, 181.1, 134.05, 182.0), (0,), "FACE2_ENABLE lane east of R176.1, F.Cu"), ((132.75, 181.75, 134.05, 183.05), (0, 1, 2), "FACE2_ENABLE via spot east of the B.Cu pour")]
RES_INH = RES_INH + [(k, bx, True) for bx, ks, _ in KEEP_LANES for k in ks]
