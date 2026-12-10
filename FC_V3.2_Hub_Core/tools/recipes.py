"""Reference layouts for the power parts: fixed satellite positions and locked copper, drawn once per part type from
the manufacturer's layout figure and stamped at every instance.

Each recipe returns (steps, copper, keep):
  steps   tile steps (tiles.py form) whose at= option fixes the part in the frame of the recipe's IC
  copper  ("trk", "REF.PAD", [(x, y), ...], width[, layer])   polyline, net of that pad, F.Cu unless a layer is named
          ("via", "REF.PAD", (x, y)[, diameter[, drill]])      through via on that pad's net, 0.6 / 0.3 mm unless given
          ("zone", "REF.PAD", [(x, y), ...][, layer])          filled polygon on that pad's net
          Coordinates are mm in the footprint frame of REF at rotation 0 (y down), so a recipe turns with its part.
          "REF.PAD@FRAME" takes the net from REF.PAD and the frame from the part FRAME.
  keep    (REF, (x0, y0, x1, y1)) boxes in REF's frame that the tile solver and the tile placer leave free
gen_tiles.py places the at= parts, route_recipes.py lays and locks the copper. Segments are H, V or 45 degrees.
"""


def pad_at(u, xy, other):
    """at= spec for a two-pad part: its pad on the step target's net sits at xy in u's frame, its other pad lies
    toward N, S, E or W."""
    return dict(rel=u, xy=xy, other=other)


FLT_PULL_X = 3.32     # x of a face switch's two I2C pull-ups in the e-fuse's frame (efuse flt=, tiles.py)


def efuse(u, ren, rilm, cin, cout=None, feed="plane", hi=False, out3=False, clamp=None, flt=False):
    """TPS259570 in DSG-8 (SLVSE57C 11.1-11.2 p34-35, Figure 68). Pins 3-4 IN on the west, 5 OUT 6 FLT 7 ILM 8 GND
    on the east, exposed pad 9 GND. Input capacitor from IN straight down to a ground strap that runs under the
    package into the exposed pad (the figure's power ground); RILM and the EN resistor return on a top strap to
    GND pin 8; EN leaves west, FLT and ILM leave east. hi or out3 with an output capacitor: OUT drops to three vias east of
    that capacitor (stage 5: the output pad was closed in on F.Cu wherever the tile stood against other parts). feed="plane": IN drops to its L5 pour (two vias when hi,
    for the 2 A parts); feed="rail": IN is fed by copper the tile adds.
    clamp: a Schottky from OUT to GND for an inductive load (10.1 p33, Figure 67; 11.1 p34: close to the OUT pins, short
    traces; Figure 68 note 1). It lies under the ground strap, south of the input capacitor: the cathode on the south
    end of the three-via OUT exit, the anode straight up into the strap, with two vias of its own to the planes.
    flt: the face switches, whose two I2C pull-ups stand east of the RILM and output capacitor column and closed FLT in
    (stage 5 review 2, X1). FLT is drawn out between the column and the pull-ups, then north of them to the tile's east
    edge. The lane needs 0.6 mm between the pads: the column moves 0.03 mm toward the IC (its courtyard then stands
    0.005 mm from the IC's; the review's 0.2 mm made 12 courtyard overlaps in DRC) and the pull-ups stand at FLT_PULL_X,
    0.07 mm further east, which leaves 0.205 mm each side of the lane. Only the six face tiles take it: the payload 3V3
    switch has a thermometer's capacitor 0.2 mm from the lane's end, and on the 2 A parts the output capacitor fixes
    the exit row and the clamp diode, whose places have no slack."""
    P = f"{u}."
    xe = 2.07 if flt else 2.1        # the RILM and output capacitor column
    xl = xe + 0.32 + 0.305           # FLT's lane: 0.205 mm east of the column's pads
    steps = [
        (cin, P + "3", dict(at=pad_at(u, (-2.1, 0.54), "S"), gnd=P + "9", w=5, max=1.5,
                            rule="input ceramic closest to IN and GND, minimum loop (TPS2595 11.1 p34, Figure 68)")),
        (rilm, P + "7", dict(at=pad_at(u, (xe, -0.42), "N"), gnd=P + "8", w=5, max=1.5,
                             rule="RILM close to ILM, other end to the device GND pin (p34)")),
        (ren, P + "2", dict(at=pad_at(u, (-2.1, -0.42), "N"), w=2, max=1.5, rule="EN resistor close to the EN pin (p34)")),
    ]
    copper = [
        ("trk", P + "4", [(-0.95, 0.75), (-2.1, 0.75)], 0.25),
        ("trk", P + "3", [(-0.95, 0.25), (-1.5, 0.25), (-1.79, 0.54), (-2.1, 0.54)], 0.25),
        ("trk", P + "2", [(-0.95, -0.25), (-2.0, -0.25)], 0.2),
        efuse_rilm(u, xe)[0],
        # top strap: both resistor returns to GND pin 8, pin 8 into the exposed pad
        ("trk", P + "8", [(-2.1, -1.44), (0.26, -1.44), (0.95, -0.75)], 0.25),
        efuse_rilm(u, xe)[1],
        ("trk", P + "8", [(0.95, -0.75), (0.2, -0.75)], 0.25),
        # bottom strap: capacitor returns into the exposed pad, two vias on the strap, two in the pad
        ("via", P + "9", (0.0, -0.4)), ("via", P + "9", (0.0, 0.4)), ("via", P + "9", (-1.0, 1.5)),
    ]
    if cout:
        copper += [("trk", P + "9", [(-2.1, 1.5), (0.0, 1.5)], 0.3), ("trk", P + "9", [(0.0, 1.5), (0.0, 0.6)], 0.3)]
    else:
        copper += [("trk", P + "9", [(-2.1, 1.5), (-0.4, 1.5), (0.0, 1.1), (0.0, 0.6)], 0.3)]
    keep = [(u, (-2.5, -1.95, 2.5, 1.95))]
    if cout:
        steps.append((cout, P + "5", dict(at=pad_at(u, (xe, 0.85), "S"), gnd=P + "9", w=4, max=1.5,
                                          rule="output ceramic at OUT, return on the same ground strap")))
        copper += [("trk", P + "5", [(0.95, 0.75), (xe, 0.75)], 0.25),
                   ("trk", P + "9", [(0.0, 1.5), (xe - 0.31, 1.5), (xe, 1.81)], 0.3), ("via", P + "9", (1.0, 1.5))]
        keep.append((u, (-2.5, 1.9, 2.5, 2.3)))
        if hi or out3 or clamp:      # 2 A output: leaves the tile on three vias east of the output capacitor, clear of FLT's lane
            # (y 0.25); the three are joined on F.Cu and on L3, so they share the current whichever layer the run takes
            # stage 5 review m1, m6: the row stands 0.3 mm off FLT's lane, its vias 1.3 mm apart (their plane antipads keep a web)
            copper += [("trk", P + "5", [(xe, 0.95), (3.1, 0.95)], 0.5), ("trk", P + "5", [(3.1, 0.95), (3.1, 3.55)], 0.6),
                       ("trk", P + "5", [(3.1, 0.95), (3.1, 3.55)], 0.6, "L3"),
                       ("via", P + "5", (3.1, 0.95)), ("via", P + "5", (3.1, 2.25)), ("via", P + "5", (3.1, 3.55))]
            keep.append((u, (2.5, 0.45, 3.6, 4.05)))
        if clamp:           # SOD-123FL, pads 1.1 x 1.5 mm at +-1.4 mm, courtyard 4.4 x 2.1 mm: it stands under the input capacitor
            # and the strap, west of the output capacitor's courtyard (x 1.595), 0.07 mm inside the room the heater has
            # beside the MCU. Cathode pad x 0.24..1.34, anode pad x -2.56..-1.46, both y 2.45..3.95.
            steps.append((clamp, P + "5", dict(at=pad_at(u, (0.79, 3.2), "W"), gnd=P + "9", w=4,
                                               rule="clamp Schottky at OUT, short traces, anode on the capacitors' ground strap (TPS2595 10.1 p33, 11.1 p34)")))
            copper += [("trk", P + "5", [(3.1, 3.2), (0.79, 3.2)], 0.6),            # cathode from the south end of the exit row
                       ("trk", P + "9", [(-2.1, 3.2), (-2.1, 1.5)], 0.4),           # anode up into the strap at the input capacitor's ground pad
                       ("trk", P + "9", [(-2.01, 3.2), (-0.61, 3.2)], 0.4), ("trk", P + "9", [(-0.61, 2.8), (-0.61, 3.6)], 0.4),
                       ("via", P + "9", (-0.61, 2.8)), ("via", P + "9", (-0.61, 3.6))]     # its own two vias, between the pads
    if flt:      # FLT's lane closes ILM in on F.Cu (strap north, IC west, lane south and east): ILM leaves on a via in RILM's pad
        copper += [("trk", P + "6", [(0.95, 0.25), (xl - 0.2, 0.25), (xl, 0.05), (xl, -0.65), (xl + 0.2, -0.85), (FLT_PULL_X + 0.65, -0.85)], 0.2),
                   ("via", P + "7", (xe, -0.42)),
                   # the face rail: output capacitor to both pull-ups (tiles.py pins them at FLT_PULL_X), and the via the run to the
                   # face connector leaves on, between the pull-ups' rail pads: the router found no spot of its own there
                   # once another net's via row stood east of the tile (F1_PWR came in at 0.4 mm)
                   ("trk", P + "5", [(xe, 0.85), (FLT_PULL_X, 0.85)], 0.5), ("trk", P + "5", [(FLT_PULL_X, 0.85), (FLT_PULL_X, 1.42)], 0.5),
                   ("trk", P + "5", [(FLT_PULL_X, 1.42), (FLT_PULL_X, 1.99)], 0.5), ("via", P + "5", (FLT_PULL_X, 1.42))]
    if feed == "plane":
        # flt: the tile is as wide as before. The pull-ups took 0.07 mm on the east, the IN via gives 0.07 mm on the west;
        # 0.07 mm wider, the placer moved fsw1 and ilmadc and the locked sensors stage failed (U15.4, +3V3 pour in two)
        dw = FLT_PULL_X - 3.25 if flt else 0.0
        copper += [("trk", P + "4", [(-2.1, 0.54), (-2.59, 0.54), (-3.0 + dw, 0.95 - dw)], 0.7 if hi else 0.5), ("via", P + "4", (-3.0 + dw, 0.95 - dw))]
        keep.append((u, (-3.4 + dw, 0.2, -2.5, 1.35)))
        if hi:
            copper += [("trk", P + "4", [(-3.0, 0.95), (-3.0, 2.25)], 0.7), ("via", P + "4", (-3.0, 2.25))]
            keep.append((u, (-3.4, 1.35, -2.5, 2.65)))
    return steps, copper, keep


def ina219_kelvin(u, rs, cbyp):
    """INA219 in SOT-23-8 on a 1210 shunt (SBOS448 11.1 p27, Figure 30): the IC stands above the shunt, turned so
    IN+ and IN- face it, and the two sense tracks run down between the shunt pads and turn outward into the pads'
    inside edges, a matched Kelvin pair that carries no load current. GND and VS take a via and the bypass
    capacitor right below their pins. Frame: the shunt at rotation 0 (pad 1 west, pad 2 east). Returns the steps for
    the IC and its capacitor, to follow the shunt's own step."""
    P = f"{u}."
    steps = [
        (u, f"{rs}.1", dict(at=dict(rel=rs, pose=(0.65, -5.0, 90)), w=4, rule="INA219 next to its shunt, Kelvin pair to IN+/IN- (INA219 11.1 p27)")),
        (cbyp, P + "4", dict(at=dict(rel=rs, xy=(2.2, -2.4), other="E"), gnd=P + "3", max=2.0, rule="bypass capacitor at VS/GND (INA219 p27)")),
    ]
    R = f"{rs}."
    copper = [   # coordinates in the shunt's frame; the pad names only pick the net
        ("trk", R + "1", [(-0.325, -3.8625), (-0.325, -1.7), (-0.9, -1.125)], 0.2),
        ("trk", R + "2", [(0.325, -3.8625), (0.325, -1.7), (0.9, -1.125)], 0.2),
    ]
    return steps, copper, [(rs, (-1.6, -8.8, 4.4, -1.6))], [
        # in the shunt's frame, nets of the IC's pins: GND 3 and 8, VS 4 and A1 7 on +3V3
        ("3", "trk", [(0.975, -3.8625), (0.975, -2.5)], 0.25), ("3", "via", (0.975, -2.5)),
        ("4", "trk", [(1.625, -3.8625), (1.625, -2.9), (2.0, -2.525), (2.2, -2.525)], 0.25),
        ("4", "trk", [(2.2, -2.4), (2.2, -3.3)], 0.25), ("4", "via", (2.2, -3.3)),
        ("3", "trk", [(3.16, -2.4), (3.9, -2.4)], 0.25), ("3", "via", (3.9, -2.4)),
        ("8", "trk", [(-0.325, -6.1375), (-0.325, -7.2)], 0.25), ("8", "via", (-0.325, -7.2)),
        ("7", "trk", [(0.325, -6.1375), (0.325, -8.3)], 0.25), ("7", "via", (0.325, -8.3)),
    ]


def efuse_rilm(u, xe=2.1):
    """The two tracks of a TPS259570's RILM where efuse() places it: ILM pin 7 to its pad 1, and its ground pad into GND
    pin 8 (the top strap). A function of their own because a part moved after placement (tiles.LATE_MOVE) has them taken
    off again in the late pass and drawn by efuse_rilm_late()."""
    P = f"{u}."
    return [("trk", P + "7", [(0.95, -0.25), (xe - 0.1, -0.25)], 0.2), ("trk", P + "8", [(xe, -1.44), (1.64, -1.44), (0.95, -0.75)], 0.25)]


def efuse_rilm_late(u, s, xe=2.1):
    """The two tracks of a TPS259570's RILM that stands s mm further along the package than efuse() places it (its pads
    at (xe, -0.42 - s) and (xe, -1.44 - s)): ILM pin 7 to its pad 1 by a 45-degree step of s, and its ground pad on the
    same diagonal into GND pin 8 as before, s longer. Same nets and widths as efuse_rilm(). Laid in the late pass, after
    tiles.LATE_MOVE moved the part and the tracks of efuse_rilm() were taken off (stage 6 step 5c, U45: the move opens a
    via site beside the ILM pad for FLT)."""
    P = f"{u}."
    return [
        ("trk", P + "7", [(0.95, -0.25), (1.3, -0.25), (round(1.3 + s, 4), round(-0.25 - s, 4)), (round(xe - 0.15, 4), round(-0.25 - s, 4))], 0.2),
        ("trk", P + "8", [(xe, round(-1.44 - s, 4)), (round(1.64 + s, 4), round(-1.44 - s, 4)), (0.95, -0.75)], 0.25),
    ]


def efuse_rpw(u, ren, rilm, cin, cout, clamp=None):
    """TPS25947 in RPW-10 (SLVSFC9C 8.4.1-8.4.2 p62-63, Figure 8-22). IN (5) and OUT (6) are the two long centre
    pads; each is entered from one end only, IN from the north, OUT from the south, as in the figure. Input
    capacitor on the IN end, output capacitor on the OUT end. RILM sits between ILM (9) and GND (8), the EN resistor
    between EN (1) and GND (2): the quiet returns the datasheet asks for, each with its own via."""
    P = f"{u}."
    steps = [
        (cin, P + "5", dict(at=pad_at(u, (-0.25, -2.02), "E"), gnd=P + "8", w=8, max=2.1,
                            rule="0.1 uF from IN to GND closest to the pins, on the IN end of the pad (p62); 2.02 mm is the IN pad centre to the capacitor pad, 0.5 mm copper between them")),
        (rilm, P + "9", dict(at=pad_at(u, (2.05, -0.5), "S"), gnd=P + "8", w=5, max=1.5,
                             rule="RILM close to ILM, return to the device GND pin (p63)")),
        (ren, P + "1", dict(at=pad_at(u, (-2.05, -0.7), "S"), w=2, max=1.5, rule="EN resistor close to the pin (p63)")),
        (cout, P + "6", dict(at=pad_at(u, (0.25, 2.02), "W"), w=2, rule="output ceramic on the OUT end of the pad")),
    ]
    copper = [
        ("trk", P + "5", [(-0.25, -1.0), (-0.25, -2.02)], 0.25),
        ("zone", P + "5", [(-3.1, -2.47), (0.05, -2.47), (0.05, -1.6), (-3.1, -1.6)]),
        ("via", P + "5", (-0.95, -2.03)), ("via", P + "5", (-1.85, -2.03)), ("via", P + "5", (-2.75, -2.03)),
        ("zone", P + "6", [(-0.05, 1.6), (1.6, 1.6), (1.6, 2.45), (-0.05, 2.45)]),
        ("trk", P + "8", [(0.71, -2.02), (1.6, -2.02)], 0.4), ("via", P + "8", (1.6, -2.02)),
        ("trk", P + "8", [(0.71, -2.02), (0.71, -2.95)], 0.4), ("via", P + "8", (0.71, -2.95)),
        ("trk", P + "6", [(0.25, 1.0), (0.25, 2.02)], 0.25),
        ("trk", P + "8", [(-0.71, 2.02), (-1.6, 2.02)], 0.4), ("via", P + "8", (-1.6, 2.02)),
        ("trk", P + "9", [(0.9, -0.225), (1.5, -0.225), (1.775, -0.5), (2.05, -0.5)], 0.2),
        ("trk", P + "8", [(0.9, 0.225), (1.5, 0.225), (1.795, 0.52), (2.05, 0.52)], 0.2),
        ("trk", P + "8", [(2.05, 0.52), (2.95, 0.52)], 0.3), ("via", P + "8", (2.95, 0.52)),
        ("trk", P + "1", [(-0.9, -0.7), (-2.05, -0.7)], 0.2),
        ("trk", P + "2", [(-0.9, -0.225), (-1.4, -0.225), (-1.945, 0.32), (-2.05, 0.32)], 0.2),
        ("trk", P + "2", [(-2.05, 0.32), (-2.95, 0.32)], 0.3), ("via", P + "2", (-2.95, 0.32)),
    ]
    if clamp:      # output clamp (SLVSFC9C 8.3.1): SOD-123FL south of the output capacitor, cathode under the OUT copper, anode on the capacitor's ground
        steps.append((clamp, P + "6", dict(at=pad_at(u, (0.55, 3.65), "W"), gnd=P + "8", w=4,
                                            rule="clamp Schottky at OUT, short traces (SLVSFC9C 8.3.1 p60-61, 8.4.1 p63)")))
        copper += [("trk", P + "6", [(0.25, 2.02), (0.55, 2.32), (0.55, 3.65)], 0.6),
                   ("trk", P + "8", [(-2.25, 3.65), (-2.25, 2.02), (-1.6, 2.02)], 0.4), ("trk", P + "2", [(-2.25, 2.02), (-2.25, 0.52), (-2.05, 0.32)], 0.4),
                   ("trk", P + "8", [(-2.25, 3.65), (-1.0, 3.65)], 0.4), ("trk", P + "8", [(-1.0, 3.25), (-1.0, 4.05)], 0.4),
                   ("via", P + "8", (-1.0, 3.25)), ("via", P + "8", (-1.0, 4.05))]
        return steps, copper, [(u, (-3.1, -3.3, 3.3, 4.75))]
    return steps, copper, [(u, (-3.1, -3.3, 3.3, 2.6))]


def buck_tps54225(u, cin, cbst, ind, cout1, cout2, c_vreg, r_fb_lo, r_fb_hi, r_pg, r_bst, c_vin, r_snub, c_snub):
    """TPS54225 in HTSSOP-14 (SLVSA15C Layout Considerations and Figure 15, p15). East side top to bottom: VCC 14,
    VIN 13, VBST 12, SW 11-10, PGND 9-8. VIN pour and input capacitor north-east, SW pour straight east into the
    inductor, the inductor turned so its output pad comes back under the IC, where both output capacitors return
    to the PGND pins on one short pour (items 1, 2, 6, 9, 13). Pours instead of tracks for VIN, SW, PGND and VOUT;
    VOUT drops to the +3V3 plane on four vias, VIN rises from VBUSP on two (item 12).
    West side top to bottom: VO 1, VFB 2, VREG5 3, SS 4, GND 5, PG 6, EN 7. The VREG5 capacitor stands straight west
    of pins 3 and 5 (item 8), so both of its pads are fed by a straight lane; SS drops to a via between the pins and
    that capacitor; the feedback divider is on a lane round the north-west corner (item 10); VO and EN take a via
    at their pin, PG leaves south-west to its pull-up, which returns to VREG5 on a lane round the capacitor.
    RF precautions (desense review 2026-11-20), all inside the same outline: r_bst in series with the bootstrap
    capacitor, at VBST where the capacitor stood, the capacitor one place further along; c_vin 100 nF on the VIN
    pour beside pins 13/14 with its own ground via; r_snub + c_snub (not fitted) from the far end of
    the SW pour to a ground via, beside the inductor."""
    P = f"{u}."
    steps = [
        (cin, P + "14", dict(at=pad_at(u, (4.725, -2.0), "E"), w=6, max=2.0,
                             rule="VIN capacitor as near as possible to VIN/VCC, above the SW pins as in Figure 15 (p15 items 1, 14, 15)")),
        (r_bst, P + "12", dict(at=pad_at(u, (4.45, -0.65), "E"), w=8, max=1.8, rule="bootstrap series resistor at VBST (0 ohm fitted)")),
        (cbst, f"{r_bst}.1", dict(at=pad_at(u, (6.45, -0.65), "E"), w=8, max=1.8, rule="bootstrap capacitor between the series resistor and SW (p14)")),
        (c_vin, P + "14", dict(at=pad_at(u, (1.95, -3.3), "W"), gnd=P + "8", w=6, max=2.5, rule="100 nF at VIN/VCC pins 13/14 (p15 item 1; RF hot-loop bypass)")),
        (r_snub, P + "10", dict(at=pad_at(u, (8.6, -0.5), "N"), w=2, rule="snubber resistor on the SW pour (not fitted)")),
        (c_snub, f"{r_snub}.2", dict(at=pad_at(u, (8.6, -2.5), "N"), w=2, rule="snubber capacitor to ground (not fitted)")),
        (ind, P + "10", dict(at=pad_at(u, (7.6, 1.1), "S"), w=6, rule="inductor at SW, SW node small (p15 item 2)")),
        (cout1, f"{ind}.1", dict(at=pad_at(u, (3.2, 5.15), "N"), gnd=P + "8", w=3,
                                 rule="output capacitor returns to PGND next to the input capacitor return (p15 item 9)")),
        (cout2, f"{ind}.1", dict(at=pad_at(u, (1.6, 5.15), "N"), gnd=P + "8", w=3, rule="output capacitor on the same PGND pour")),
        (c_vreg, P + "3", dict(at=pad_at(u, (-5.25, -0.775), "S"), gnd=P + "5", max=2.6, rule="VREG5 capacitor at the pin (p15 item 8)")),
        (r_fb_lo, P + "2", dict(at=pad_at(u, (-3.9, -4.6), "E"), gnd=P + "5", away=[("3v3SW", 4.0)], max=4.0,
                                rule="FB divider at the pin, away from SW (p15 items 2, 3, 10)")),
        (r_fb_hi, P + "2", dict(at=pad_at(u, (-3.9, -6.2), "E"), away=[("3v3SW", 4.0)], max=5.5, rule="FB divider at the pin, sense from the output")),
        (r_pg, P + "6", dict(at=pad_at(u, (-4.2, 3.9), "W"), away=[("3v3SW", 3.0)])),
    ]
    copper = [
        ("zone", P + "13", [(1.6, -3.75), (5.25, -3.75), (5.25, -1.2), (2.2, -1.2), (2.2, -2.85), (1.6, -2.85)]),
        ("trk", P + "8", [(0.99, -3.3), (0.15, -3.3)], 0.3), ("via", P + "8", (0.15, -3.3)),                 # c_vin ground
        ("trk", f"{r_bst}.1@{u}", [(5.47, -0.65), (6.45, -0.65)], 0.25),
        ("trk", P + "10", [(8.6, -0.5), (8.6, 0.3)], 0.25),                                                # snubber: SW pour
        ("trk", f"{r_snub}.2@{u}", [(8.6, -1.52), (8.6, -2.5)], 0.25),
        ("trk", P + "8", [(8.6, -3.46), (9.45, -3.46)], 0.25), ("via", P + "8", (9.45, -3.46)),            # snubber: ground
        ("via", P + "13", (2.9, -3.2)), ("via", P + "13", (4.4, -3.2)),
        ("trk", P + "8", [(6.275, -2.0), (7.3, -2.0)], 0.4), ("via", P + "8", (7.3, -2.0)),
        ("trk", P + "8", [(6.275, -2.0), (6.275, -3.0)], 0.4), ("via", P + "8", (6.275, -3.0)),
        ("trk", P + "12", [(2.8625, -0.65), (4.45, -0.65)], 0.25),
        ("zone", P + "10", [(2.2, -0.15), (7.0, -0.15), (7.0, -0.96), (7.85, -0.96), (7.85, -0.15), (9.3, -0.15), (9.3, 2.1),
                            (5.9, 2.1), (5.9, 0.9), (2.2, 0.9)]),
        ("zone", P + "8", [(2.2, 1.1), (3.9, 1.1), (3.9, 4.1), (1.0, 4.1), (1.0, 3.1), (2.2, 3.1)]),
        ("via", P + "8", (2.5, 2.65)), ("via", P + "8", (3.5, 2.65)),
        ("trk", P + "8", [(2.8625, 1.95), (1.4, 1.95)], 0.3), ("trk", P + "9", [(2.8625, 1.3), (1.4, 1.3)], 0.3),
        ("trk", P + "5", [(-2.8625, 0.65), (-1.4, 0.65)], 0.3),
        ("zone", P + "1", [(-0.2, 4.65), (3.9, 4.65), (3.9, 5.7), (9.3, 5.7), (9.3, 7.7), (-0.2, 7.7)]),
        ("via", P + "1", (0.3, 6.9)), ("via", P + "1", (1.5, 6.9)), ("via", P + "1", (2.7, 6.9)), ("via", P + "1", (3.9, 6.9)),
        # west side
        ("trk", P + "1", [(-3.1, -1.95), (-3.1, -2.75)], 0.25), ("via", P + "1", (-3.1, -2.75)),      # VO senses the +3V3 plane
        ("trk", P + "7", [(-3.1, 1.95), (-3.1, 2.75)], 0.25), ("via", P + "7", (-3.1, 2.75)),         # EN
        ("trk", P + "3", [(-2.8625, -0.65), (-5.25, -0.65)], 0.25), ("trk", P + "5", [(-2.8625, 0.65), (-5.25, 0.65)], 0.25),
        ("trk", P + "5", [(-5.25, 0.775), (-5.25, 1.6)], 0.3), ("via", P + "5", (-5.25, 1.6)),
        ("trk", P + "4", [(-2.8625, 0.0), (-4.25, 0.0)], 0.2), ("via", P + "4", (-4.25, 0.0)),        # SS
        ("trk", P + "2", [(-2.8625, -1.3), (-4.0, -1.3), (-4.2, -1.5), (-4.2, -4.6)], 0.2),
        ("trk", P + "2", [(-3.9, -4.6), (-3.9, -6.2)], 0.2),
        ("trk", P + "5", [(-2.35, -4.6), (-2.35, -3.75)], 0.3), ("via", P + "5", (-2.35, -3.75)),     # divider foot to SGND
        ("trk", P + "1", [(-2.35, -6.2), (-1.4, -6.2)], 0.25), ("via", P + "1", (-1.4, -6.2)),
        ("trk", P + "6", [(-2.8625, 1.3), (-4.0, 1.3), (-4.2, 1.5), (-4.2, 3.9)], 0.2),
        ("trk", P + "3", [(-5.75, 3.9), (-6.05, 3.6), (-6.05, -0.35), (-5.7, -0.7), (-5.25, -0.7)], 0.25),   # PG pulls up to VREG5
    ]
    return steps, copper, [(u, (-0.3, 4.5, 0.9, 7.9)), (u, (0.9, -3.85, 11.2, 7.9)), (u, (-0.3, -3.85, 0.9, -2.8)), (u, (-4.7, -3.2, -3.75, -1.6)), (u, (-6.25, -1.6, -3.9, 1.95)), (u, (-4.7, -7.0, -1.0, -3.2)),
                           (u, (-6.6, 1.95, -2.7, 4.8))]


def buck_lt8610(u, cin, cbst, ind, cout, cvcc, cbulk, r_rt, c_ss, r_fb_lo, r_fb_hi, c_ff):
    """LT8610AB in MSOP-16E (Rev C PCB Layout p19-20, Figure 4). Bottom row 1-8: SYNC, TR/SS, RT, EN, VIN, VIN, NC,
    GND. Top row 16-9: FB, PG, BIAS, INTVCC, BST, SW, SW, SW. Input capacitor straight under VIN and GND pin 8 on
    one local ground pour that also takes the bulk and output capacitor returns; SW pour from the three SW pins
    east into the inductor; BST and INTVCC capacitors above their pins; BIAS on a via to the RF_VCC pour. The RT
    resistor and SS capacitor hang under their pins on short lanes, the feedback divider and its feed-forward
    capacitor sit west of FB, all kept on the far side of the IC from SW and BST (p20)."""
    P = f"{u}."
    steps = [
        (cin, P + "5", dict(at=pad_at(u, (0.5, 3.9), "E"), gnd=P + "8", w=6, max=2.2,
                            rule="input capacitor adjacent to VIN and GND pins, smallest loop, same layer (p19, Fig 4 C1)")),
        (cbst, P + "12", dict(at=pad_at(u, (0.9, -3.7), "E"), w=5, max=2.0, rule="BST capacitor at BST and SW: BOOST node as small as possible (p20)")),
        (ind, P + "10", dict(at=pad_at(u, (3.5, -2.4), "E"), w=6, max=2.6, rule="inductor at the SW pins: SW node as small as possible (p20)")),
        (cout, f"{ind}.2", dict(at=pad_at(u, (9.1, 2.03), "S"), gnd=P + "8", w=3,
                                rule="output capacitor same side, its GND on the local ground pour with the input capacitor GND (p19, Fig 4)")),
        (cvcc, P + "13", dict(at=pad_at(u, (-0.36, -4.0), "N"), gnd=P + "8", w=4, max=2.2, rule="INTVCC capacitor at the pin (Fig 4)")),
        (cbulk, f"{cin}.1", dict(at=pad_at(u, (0.45, 6.32), "E"), w=1.5, rule="bulk input capacitor behind the small ceramic, on the same pours (p19)")),
        (r_rt, P + "3", dict(at=pad_at(u, (-1.15, 4.4), "S"), away=[("5vSW", 3.5)], max=2.5, rule="RT node small, shielded from SW/BOOST by ground (p20)")),
        (c_ss, P + "2", dict(at=pad_at(u, (-2.4, 4.0), "S"), away=[("5vSW", 3.5)])),
        (r_fb_lo, P + "16", dict(at=pad_at(u, (-3.4, -2.6), "W"), away=[("5vSW", 3.5)], max=3.5, rule="FB node small, shielded from SW/BOOST by ground (p20)")),
        (r_fb_hi, P + "16", dict(at=pad_at(u, (-3.4, -1.0), "W"), away=[("5vSW", 3.5)], max=3.5, rule="FB divider at the FB pin (p20)")),
        (c_ff, P + "16", dict(at=pad_at(u, (-3.3, -4.2), "W"), away=[("5vSW", 3.5)], max=3.5)),
    ]
    copper = [
        ("zone", P + "5", [(-0.4, 2.3), (0.9, 2.3), (0.9, 4.9), (1.1, 4.9), (1.1, 8.85), (-1.9, 8.85), (-1.9, 7.75), (-0.4, 7.75)]),
        ("via", P + "5", (0.3, 8.3)), ("via", P + "5", (-1.0, 8.3)),
        ("zone", P + "8", [(1.6, 1.4), (2.6, 1.4), (2.6, 3.3), (10.45, 3.3), (10.45, 5.6), (4.1, 5.6), (4.1, 7.7), (2.7, 7.7),
                           (2.7, 5.6), (1.6, 5.6)]),
        ("via", P + "8", (3.5, 4.45)), ("via", P + "8", (4.9, 4.45)), ("via", P + "8", (6.3, 4.45)), ("via", P + "8", (2.1, 4.95)),
        ("trk", P + "8", [(1.75, 2.1), (1.75, 1.05), (1.45, 0.75), (1.2, 0.75)], 0.25),
        ("trk", P + "1", [(-1.75, 2.1), (-1.75, 1.05), (-1.45, 0.75), (-1.2, 0.75)], 0.25),
        ("zone", P + "10", [(0.62, -1.45), (0.62, -4.1), (4.5, -4.1), (4.5, -0.7), (2.45, -0.7), (2.45, -1.45)]),
        ("trk", P + "12", [(0.25, -2.1), (0.25, -3.05), (0.9, -3.7)], 0.2),
        ("trk", P + "13", [(-0.25, -2.1), (-0.25, -4.0)], 0.2),
        ("trk", P + "14", [(-0.75, -2.1), (-0.75, -3.05), (-1.12, -3.42), (-1.25, -3.42)], 0.2), ("via", P + "14", (-1.25, -3.42)),
        ("trk", P + "8", [(-1.3, -5.55), (0.6, -5.55)], 0.3), ("via", P + "8", (-1.3, -5.55)), ("via", P + "8", (0.6, -5.55)),
        ("zone", P + "14", [(8.1, -0.75), (10.1, -0.75), (10.1, 1.5), (10.45, 1.5), (10.45, 2.6), (6.65, 2.6), (6.65, 0.3), (7.65, 0.3), (7.65, 1.5), (8.1, 1.5)]),
        ("via", P + "14", (7.15, 2.05)), ("via", P + "14", (7.15, 0.8)),
        # RT and SS under their pins
        ("trk", P + "3", [(-0.75, 2.1), (-0.75, 3.2), (-1.0, 3.45), (-1.0, 4.1)], 0.2),
        ("trk", P + "8", [(-1.15, 5.95), (-1.15, 6.9)], 0.3), ("via", P + "8", (-1.15, 6.9)),
        ("trk", P + "2", [(-1.25, 2.1), (-1.25, 3.05), (-2.1, 3.9), (-2.4, 3.9)], 0.2),
        ("trk", P + "8", [(-2.4, 4.96), (-3.15, 4.96)], 0.3), ("via", P + "8", (-3.15, 4.96)),
        # feedback: divider foot on a GND via, divider top and feed-forward capacitor on RF_VCC vias
        ("trk", P + "16", [(-1.75, -2.6), (-3.4, -2.6)], 0.2), ("trk", P + "16", [(-3.4, -2.6), (-3.4, -1.0)], 0.2),
        ("trk", P + "16", [(-3.4, -2.6), (-3.4, -4.2)], 0.2),
        ("trk", P + "8", [(-4.95, -2.6), (-5.9, -2.6)], 0.3), ("via", P + "8", (-5.9, -2.6)),
        ("trk", P + "14", [(-4.95, -1.0), (-5.9, -1.0)], 0.25), ("via", P + "14", (-5.9, -1.0)),
        ("trk", P + "14", [(-4.26, -4.2), (-5.0, -4.2)], 0.25), ("via", P + "14", (-5.0, -4.2)),
    ]
    return steps, copper, [(u, (-1.9, -6.2, 10.55, -3.1)), (u, (1.5, -3.1, 10.55, 5.7)), (u, (-2.0, 2.9, 4.3, 8.9)),
                           (u, (-6.3, -4.8, -2.6, -0.1)), (u, (-3.6, 2.9, -0.5, 7.3))]


def charger_bq25798(u, c_pmid, c_sys, c_vbus, c_bt1, c_bt2, r_prog, c_sdrv, r_ce, cb_pmid, cb_sys, ind, c_regn, cb_bat, r_batp, cb_vbus):
    """BQ25798 in RQM-29 (SLUSDV2C 8.4.1 p139, Figure 8-21 p140), frame with the power pins on top: PMID 29, SW1 28,
    GND 27, SW2 26, SYS 25 from west to east; VBUS, BTST1, REGN on the west side; BAT, INT, PROG, BTST2, BATP, ILIM
    on the east; GND, CE, SCL, SDA on the south.
    Item 1: the PMID and SYS 0.1 uF sit straight above their pins and share GND pin 27. Every 10 uF bulk capacitor
    stands in a row beside them, PMID to the west and SYS to the east, on one pour each, and all return to one
    ground bar above the rows with a via at each capacitor.
    Item 2: SW1 and SW2 turn inward to two 0.5 / 0.3 mm vias each under the IC, set 2.2 mm apart so 1.2 mm of L2/L4
    ground stays between their antipads (review round 1 measured 0.7 mm with three 0.6 mm vias per node), and run on
    B.Cu (0.8 mm) south to three vias at each inductor pad. At 2.2 A rms each under-IC via carries 1.1 A. Two GND
    vias sit on the web between them. The BTST capacitors return
    to those B.Cu tracks on a via of their own.
    Item 3: REGN capacitor on a short lane, two GND vias. Item 4: VBUS 0.1 uF on the two VBUS lanes, a VBUS strip
    west to the bulk capacitors. Item 5: BAT pour east with its capacitors and three vias to the VBUSP plane.
    The fine-pitch pins leave on straight 0.2 mm lanes; each capacitor pad is offset so its neighbours' lanes pass.
    East side: INT runs straight out under the BAT strip to a via; PROG, BTST2, BATP and ILIM fan south-east on
    parallel 45-degree lanes 0.4 mm apart, each to its own part, which is why the BTST2 capacitor sits 2.5 mm from
    its pin (the datasheet gives no distance). TS, SDA and SCL leave south-east to a via each, clear of the B.Cu
    switch-node tracks."""
    P = f"{u}."
    pm = [-2.5 - 2.1 * k for k in range(len(cb_pmid))]          # x of each bulk capacitor
    sy = [2.5 + 2.1 * k for k in range(len(cb_sys))]
    ba = [7.7 + 2.1 * k for k in range(len(cb_bat))]
    vb = [-7.6 - 2.1 * k for k in range(len(cb_vbus))]
    west, east, bat_e, vb_w = pm[-1] - 1.0, sy[-1] + 1.0, ba[-1] + 1.9, vb[-1] - 0.9
    steps = [
        (c_pmid, P + "29", dict(at=pad_at(u, (-0.96, -3.0), "E"), gnd=P + "27", w=8, max=1.5,
                                rule="0.1 uF small cap on top of the IC at PMID/GND, short traces (p139 item 1)")),
        (c_sys, P + "25", dict(at=pad_at(u, (0.96, -4.02), "W"), gnd=P + "27", w=8, max=2.5,
                               rule="0.1 uF at SYS/GND on the IC's layer (p139 item 1)")),
        (c_vbus, P + "2", dict(at=pad_at(u, (-3.45, -1.0), "N"), gnd=P + "27", w=8, max=1.6, rule="0.1 uF close to the VBUS pin (p139 item 4)")),
        (c_bt1, P + "4", dict(at=pad_at(u, (-3.6, -0.03), "W"), w=8, max=1.8,
                              rule="BTST1 47 nF between BTST1 and SW1, SW1 side on a via (Table 5-1 p4, p139 item 2)")),
        (c_bt2, P + "19", dict(at=pad_at(u, (4.15, 1.34), "E"), w=8, max=2.5,
                               rule="BTST2 47 nF between BTST2 and SW2, SW2 side on a via (Table 5-1 p5, p139 item 2)")),
        (r_prog, P + "20", dict(at=pad_at(u, (3.6, 0.3), "E"), w=3, max=1.8, rule="PROG resistor at the pin (Table 5-1 p5)")),
        (c_sdrv, P + "24", dict(at=pad_at(u, (3.02, -1.85), "E"), w=3, max=1.8, rule="SDRV 1 nF to GND, no ship FET, at the pin (Table 5-1 p5)")),
        (r_ce, P + "13", dict(at=pad_at(u, (0.0, 3.3), "W"), w=2, max=2.0)),
        (r_batp, P + "18", dict(at=pad_at(u, (4.6, 2.4), "E"), rule="BATP and TS traces away from SW1/SW2 (p139 item 7)")),
        (ind, P + "28", dict(at=pad_at(u, (-2.8, 9.3), "E"), w=12,
                             rule="inductor between SW1 and SW2 on vias under the IC, minimum switch-node copper (p139 item 2, Figure 8-21)")),
        (c_regn, P + "5", dict(at=pad_at(u, (-3.255, 1.3), "W"), gnd=P + "27", w=5, max=2.0, rule="REGN 4.7 uF close to the pin, short trace (p139 item 3)")),
    ]
    steps += [(c, P + "29", dict(at=pad_at(u, (x, -3.3), "N"), gnd=P + "27", w=6,
                                 rule="10 uF bulk in parallel with the PMID 0.1 uF, same layer, one pour (p139 item 1)")) for c, x in zip(cb_pmid, pm)]
    steps += [(c, P + "25", dict(at=pad_at(u, (x, -3.3), "N"), gnd=P + "27", w=6,
                                 rule="10 uF bulk in parallel with the SYS 0.1 uF, same layer, one pour (p139 item 1)")) for c, x in zip(cb_sys, sy)]
    steps += [(c, P + "22", dict(at=pad_at(u, (x, -1.0), "S"), gnd=P + "27", w=5, rule="BAT 10 uF close to BAT and GND (p139 item 5)"))
              for c, x in zip(cb_bat, ba)]
    steps += [(c, P + "2", dict(at=pad_at(u, (x, -1.05), "S"), gnd=P + "27", w=2, rule="VBUS 10 uF bulk on the VBUS strip, further out than the 0.1 uF (p139 item 4)"))
              for c, x in zip(cb_vbus, vb)]
    copper = [
        # item 1: 0.1 uF at the pins, bulk rows on their pours, one ground bar
        ("trk", P + "29", [(-0.9, -1.725), (-0.9, -3.0)], 0.2), ("trk", P + "27", [(0.0, -1.7), (0.0, -4.02)], 0.2),
        ("trk", P + "25", [(0.9, -1.7), (0.9, -4.02)], 0.2), ("trk", P + "27", [(0.0, -4.02), (0.0, -4.95)], 0.3),
        ("zone", P + "29", [(west, -3.85), (-0.6, -3.85), (-0.6, -2.65), (west, -2.65)]),
        ("zone", P + "25", [(0.6, -3.85), (east, -3.85), (east, -2.65), (0.6, -2.65)]),
        ("zone", P + "27", [(west, -6.5), (east, -6.5), (east, -4.65), (west, -4.65)]),
        ("via", P + "27", (0.0, -4.95)),
    ] + [("via", P + "27", (x + d, -6.05)) for x in pm + sy for d in (0.0, 1.05 if x > 0 else -1.05)] + [
        # item 2: switch nodes
        ("trk", P + "28", [(-0.45, -1.7), (-0.45, -0.95)], 0.2), ("trk", P + "28", [(-0.45, -0.95), (-1.15, -0.25), (-1.15, 0.8)], 0.3),
        ("via", P + "28", (-1.15, -0.1), 0.5), ("via", P + "28", (-1.15, 0.8), 0.5),
        ("trk", P + "28", [(-1.15, -0.1), (-1.15, 0.8)], 0.8, "B"),
        ("trk", P + "28", [(-1.15, 0.8), (-1.15, 7.7), (-1.35, 7.9), (-1.35, 10.1)], 0.8, "B"),
        ("zone", P + "28", [(-3.8, 7.6), (-1.0, 7.6), (-1.0, 11.0), (-3.8, 11.0)]),
        ("via", P + "28", (-1.35, 8.5)), ("via", P + "28", (-1.35, 9.3)), ("via", P + "28", (-1.35, 10.1)),
        ("trk", P + "26", [(0.45, -1.7), (0.45, -0.95)], 0.2), ("trk", P + "26", [(0.45, -0.95), (1.05, -0.35), (1.05, 0.8)], 0.3),
        # 1.05, not 1.15: the east pins reach 0.1 mm further in than the west ones
        ("via", P + "26", (1.05, -0.1), 0.5), ("via", P + "26", (1.05, 0.8), 0.5),
        ("trk", P + "26", [(1.05, -0.1), (1.05, 0.8)], 0.8, "B"),
        ("trk", P + "26", [(1.05, 0.8), (1.05, 7.6), (1.35, 7.9), (1.35, 10.1)], 0.8, "B"),
        ("zone", P + "26", [(3.8, 7.6), (1.0, 7.6), (1.0, 11.0), (3.8, 11.0)]),
        ("via", P + "26", (1.35, 8.5)), ("via", P + "26", (1.35, 9.3)), ("via", P + "26", (1.35, 10.1)),
        ("trk", P + "27", [(0.0, -1.7), (0.0, 0.75)], 0.2), ("via", P + "27", (0.0, -0.15)), ("via", P + "27", (0.0, 0.75)),
        # bootstraps: lane to the capacitor, its switch-node side on a via and B.Cu to the middle via under the IC
        ("trk", P + "4", [(-1.9, -0.4), (-3.0, -0.4), (-3.23, -0.17), (-3.5, -0.17)], 0.2),
        ("trk", P + "28", [(-4.56, -0.03), (-5.3, -0.03)], 0.25), ("via", P + "28", (-5.3, -0.03)),
        ("trk", P + "28", [(-5.3, -0.03), (-4.47, 0.8), (-1.15, 0.8)], 0.3, "B"),
        ("trk", P + "19", [(1.8625, 0.4), (2.69, 0.4), (3.63, 1.34), (4.05, 1.34)], 0.2),
        ("trk", P + "26", [(5.11, 1.34), (5.8, 1.34)], 0.25), ("via", P + "26", (5.8, 1.34)),
        ("trk", P + "26", [(5.8, 1.34), (2.3, 1.34), (1.76, 0.8), (1.05, 0.8)], 0.3, "B"),
        # item 4: VBUS lanes into the 0.1 uF, strip west to the bulk capacitors; STAT on a via so the strip is free
        ("trk", P + "2", [(-1.9, -1.2), (-3.45, -1.2)], 0.2), ("trk", P + "3", [(-1.9, -0.8), (-3.45, -0.8)], 0.2),
        ("zone", P + "2", [(vb_w, -1.38), (-3.3, -1.38), (-3.3, -0.72), (vb_w, -0.72)]),
        ("trk", P + "27", [(-3.45, -1.96), (-5.0, -1.96)], 0.3), ("via", P + "27", (-4.2, -1.96)), ("via", P + "27", (-5.0, -1.96)),
        ("trk", P + "1", [(-1.9, -1.6), (-2.15, -1.85), (-2.6, -1.85)], 0.2), ("via", P + "1", (-2.6, -1.85)),
        ("trk", P + "8", [(-1.9, 1.2), (-1.9, 1.35), (-1.4, 1.85)], 0.2), ("trk", P + "9", [(-1.4, 1.85), (-1.4, 2.0), (-2.3, 2.9)], 0.2), ("via", P + "8", (-2.3, 2.9)),
        # item 3: REGN
        ("trk", P + "5", [(-1.9, 0.0), (-2.45, 0.0), (-3.1, 0.65), (-3.1, 1.0)], 0.2),
        ("trk", P + "27", [(-4.805, 1.3), (-4.805, 2.3)], 0.4), ("via", P + "27", (-4.805, 2.3)),
        ("trk", P + "27", [(-4.805, 1.3), (-5.75, 1.3)], 0.4), ("via", P + "27", (-5.75, 1.3)),
        # south: the two grounded ACDRV pins into the CE resistor's GND pad, CE lane
        ("trk", P + "10", [(-1.0, 1.9), (-0.6, 1.9)], 0.2), ("trk", P + "10", [(-1.0, 1.9), (-1.0, 3.3)], 0.2),
        ("trk", P + "10", [(-1.02, 3.3), (-1.4, 3.3), (-2.2, 4.1)], 0.3), ("via", P + "10", (-2.2, 4.1)),
        ("trk", P + "13", [(0.2, 1.9), (0.2, 2.6), (0.0, 2.8), (0.0, 3.3)], 0.2),
        # east: SDRV, BAT pour with its capacitors and vias to the VBUSP plane, PROG
        ("trk", P + "24", [(1.8625, -1.6), (2.1125, -1.85), (3.02, -1.85)], 0.2),
        ("trk", P + "27", [(3.98, -1.85), (4.8, -1.85)], 0.25), ("via", P + "27", (4.8, -1.85)),
        ("zone", P + "22", [(1.7, -1.32), (5.25, -1.32), (5.25, -2.45), (6.15, -2.45), (6.15, -1.32), (bat_e, -1.32), (bat_e, -0.7), (1.7, -0.7)]),
        ("via", P + "22", (5.7, -1.01)), ("via", P + "22", (5.7, -2.1)), ("via", P + "22", (bat_e - 0.45, -1.01)),
        ("trk", P + "20", [(1.9, 0.0), (2.9, 0.0), (3.2, 0.3), (3.5, 0.3)], 0.2),
        ("trk", P + "27", [(4.62, 0.3), (5.45, 0.3)], 0.25), ("via", P + "27", (5.45, 0.3)),
        ("trk", P + "21", [(1.9, -0.4), (5.95, -0.4), (6.45, 0.1), (6.45, 2.5)], 0.2), ("via", P + "21", (6.45, 2.5)),      # INT
        ("trk", P + "18", [(1.875, 0.8), (2.52, 0.8), (4.12, 2.4), (4.5, 2.4)], 0.2),                                       # BATP
        ("trk", P + "22", [(5.62, 2.4), (5.62, 3.6)], 0.25), ("via", P + "22", (5.62, 3.6)),
        ("trk", P + "17", [(1.85, 1.2), (2.35, 1.2), (4.35, 3.2), (4.6, 3.2)], 0.2),                                         # ILIM
        ("trk", P + "16", [(1.85, 1.6), (1.85, 2.8), (2.05, 3.0), (3.0, 3.0)], 0.2), ("via", P + "16", (3.0, 3.0)),        # TS
        ("trk", P + "15", [(1.0, 1.9), (1.0, 3.0), (2.0, 4.0), (2.1, 4.0)], 0.2), ("via", P + "15", (2.1, 4.0)),            # SDA
        ("trk", P + "14", [(0.6, 1.9), (0.6, 3.9), (1.6, 4.9), (3.3, 4.9)], 0.2), ("via", P + "14", (3.3, 4.9)),            # SCL
    ] + [it for x in ba for it in (("trk", P + "27", [(x, 0.9), (x, 2.55)], 0.4), ("via", P + "27", (x, 1.75)), ("via", P + "27", (x, 2.55)))] \
      + [it for x in vb for it in (("trk", P + "27", [(x, 0.85), (x, 2.5)], 0.4), ("via", P + "27", (x, 1.7)), ("via", P + "27", (x, 2.5)))]
    return steps, copper, [(u, (west - 0.1, -6.6, east + 0.1, -2.5)), (u, (-6.6, -2.5, bat_e + 0.1, 4.7)), (u, (-4.1, 4.7, 4.1, 13.0)), (u, (vb_w - 0.2, -1.9, -6.6, 2.95))]


def radio_lora1121f33(u, c_bulk, c_hf, r_cs, r_rst, r_io0, r_io1):
    """NiceRF LoRa1121F33 module (pin table p5; LR1121 4.8 Fig 4-2 p28: no layout figure for the module itself).
    Frame: the module at rotation 0, VCC pin 1 at (-15.72, 9.85) with GND pin 2 beside it at (-11.79, 9.85); the
    signal row 12-18 on the opposite edge at y -9.85. TX draws up to 1.2 A from RF_VCC:
      - the 100 uF bulk and the 10 uF sit just outside the module beside pin 1, on one RF_VCC pour that runs
        into the pin; three vias to the L5 RF_VCC pour and the bulk capacitor's two ground vias are in the pads
        (the strip between the module and the 5 V buck is 4 mm tall and has no room for a via field)
      - the 10 uF returns on a top link into GND pin 2 and a via in its pad
      - the CS and RST pull-ups and the IO0 / IO1 pull-downs sit on their pins, 1.6 mm outside the module, each with
        its own via to its plane, so no stub hangs on those lines."""
    P = f"{u}."
    steps = [
        (c_bulk, P + "1", dict(at=pad_at(u, (-17.505, 12.275), "S"), gnd=P + "2", w=8, max=3.5,
                               rule="bulk capacitor at VCC pin 1, TX up to 1.2 A (LoRa1121F33 p4-5)")),
        (c_hf, P + "1", dict(at=pad_at(u, (-15.025, 12.255), "E"), gnd=P + "2", w=8, max=3.5,
                             rule="10 uF at VCC pin 1, return into GND pin 2")),
        (r_cs, P + "13", dict(at=pad_at(u, (3.93, -12.105), "N"), rule="CS pull-up on the pin")),
        (r_rst, P + "17", dict(at=pad_at(u, (-11.79, -12.105), "N"), rule="RST pull-up on the pin")),
        (r_io0, P + "14", dict(at=pad_at(u, (0.0, -12.105), "N"), rule="IO0 pull-down on the pin")),
        (r_io1, P + "18", dict(at=pad_at(u, (-15.72, -12.105), "N"), rule="IO1 pull-down on the pin")),
    ]
    cu = [
        ("zone", P + "1", [(-14.505, 12.895), (-18.905, 12.895), (-18.905, 11.595), (-16.505, 11.595), (-16.505, 8.995), (-14.905, 8.995),
                           (-14.905, 11.595), (-14.505, 11.595)]),
        # plane vias inside the capacitor pads and between them (filled and capped): the block takes no room of its own
        # vias of one group stand 1.4 mm apart, so their antipads stay separate holes in the planes they pass
        ("via", P + "1", (-16.805, 12.275)), ("via", P + "1", (-18.205, 12.275)), ("via", P + "1", (-15.72, 9.85)),     # the third in the pin 1 pad
        ("via", P + "2", (-16.805, 15.225)), ("via", P + "2", (-18.205, 15.225)),
        ("via", P + "2", (-11.79, 9.85)),                                # GND pin 2 straight into the planes
        # 10 uF ground: a via in its pad and a top link into GND pin 2
        ("via", P + "2", (-13.475, 12.255)),
        ("trk", P + "2", [(-13.475, 12.255), (-13.475, 11.495), (-12.505, 10.525)], 0.4),
    ]
    keep = [(u, (-19.005, 11.295, -14.405, 12.995))]
    for r, pin, x, y_far, y_via in ((r_cs, "13", 3.93, -13.125, -14.05), (r_rst, "17", -11.79, -13.125, -14.05),     # all four are 0402 since 2026-11-20
                                    (r_io0, "14", 0.0, -13.125, -14.05), (r_io1, "18", -15.72, -13.125, -14.05)):
        y_pad = -12.605 if y_far < -14 else -12.105
        cu += [("trk", P + pin, [(x, -9.85), (x, y_pad)], 0.25),
               ("trk", f"{r}.1@{u}", [(x, y_far), (x, y_via)], 0.25), ("via", f"{r}.1@{u}", (x, y_via))]
        keep.append((u, (x - 0.95, -15.75, x + 0.95, -11.3)))
    # RF feeds (pins 9 and 10, 0.376 mm on F.Cu, laid by place_cardedge.py and never touched here): the grounded
    # coplanar line the width was computed for needs its ground beside it. A top GND pour on both sides at the 0.2 mm
    # gap (design rule "RF feed GCPW gap"), running 1.4 mm under the module edge so the pin end has ground beside it
    # and GND pin 8 or 11 joins it, and a via fence to L2 along both sides, 0.8 mm from the centre line at
    # 1.5 mm pitch (a twentieth of a wavelength at 2.4 GHz in FR-4 is about 3.4 mm). m = +1: RF2 (pin 9), -1: RF1.
    for m in (1, -1):
        cu.append(("zone", P + "2", [(11.6, 9.695 * m), (26.495, 9.695 * m), (26.495, 14.345 * m), (11.6, 14.345 * m)]))
        for x, y in ((20.095, 12.88), (18.595, 12.88), (17.095, 12.88), (20.095, 11.28), (18.595, 11.28), (17.095, 11.28),
                     (15.645, 12.145), (14.195, 11.395)):
            cu.append(("via", P + "2", (x, y * m)))
    for x in (7.86, -3.93, -7.86):          # SCK 12, MOSI 15, MISO 16: the same column stays free for their escape via
        keep.append((u, (x - 0.95, -15.75, x + 0.95, -11.3)))
    return steps, cu, keep


def adc_ads7128(u, c_avdd, c_dvdd, c_decap):
    """ADS7128 in WQFN-16 3 x 3 (SBAS868A 11.1-11.2 p78; pin table p4). Frame, rotation 0: AIN on the west side
    and pins 5-6 of the south side, AVDD 7 and DECAP 8 on the south, GND 9, DVDD 10, ADDR 11, ALERT 12 down the
    east side from south to north, SCL 13 and SDA 14 on the north. AVDD and DECAP capacitors stand straight out
    south of their pins and the DVDD capacitor straight out east of its pin, each on a direct track with no via
    between pin and capacitor (p78); supply and ground vias are in the capacitor pads. GND pin 9 runs round the
    DVDD capacitor into its ground pad. ADDR is strapped to DECAP in the schematic: a static level, so it takes a via beside the pin and
    an L3 link under the package edge to the via in the DECAP capacitor's pad."""
    P = f"{u}."
    steps = [
        (c_avdd, P + "7", dict(at=pad_at(u, (0.25, 2.7), "S"), gnd=P + "9", w=5, max=1.5, rule="1 uF in close proximity to AVDD, the reference, no via between (p78)")),
        (c_decap, P + "8", dict(at=pad_at(u, (1.65, 2.7), "S"), gnd=P + "9", w=4, max=2.0, rule="1 uF at DECAP (pin table p4)")),
        (c_dvdd, P + "10", dict(at=pad_at(u, (2.7, 0.25), "E"), gnd=P + "9", w=5, max=1.5, rule="1 uF in close proximity to DVDD (p78)")),
    ]
    cu = [
        ("trk", P + "7", [(0.25, 1.46), (0.25, 2.7)], 0.25), ("via", P + "7", (0.25, 2.7)), ("via", P + "9", (0.25, 3.66)),
        ("trk", P + "8", [(0.75, 1.46), (0.75, 1.8), (1.65, 2.7)], 0.2), ("via", P + "8", (1.65, 2.7)), ("via", P + "9", (1.65, 3.66)),
        ("trk", P + "10", [(1.46, 0.25), (2.7, 0.25)], 0.25), ("via", P + "10", (2.7, 0.25)), ("via", P + "9", (3.66, 0.25)),
        # GND pin 9 round the DVDD capacitor into that capacitor's ground pad (the gap to the exposed pad is too narrow for a track)
        ("trk", P + "9", [(1.46, 0.75), (1.95, 0.75), (2.3, 1.1), (3.31, 1.1), (3.66, 0.75), (3.66, 0.5)], 0.25),
        ("via", P + "17", (0.0, 0.0)),
        ("trk", P + "11", [(1.46, -0.25), (1.9, -0.25), (2.4, -0.75)], 0.2), ("via", P + "11", (2.4, -0.75)),
        ("trk", P + "11", [(2.4, -0.75), (1.65, 0.0), (1.65, 2.7)], 0.2, "L3"),
    ]
    return steps, cu, [(u, (-0.4, 1.9, 2.3, 4.3)), (u, (1.9, -1.2, 4.3, 1.4))]


def rtc_rv3032(u, r_int, r_evi, c_vdd=None):
    """RV-3032-C7 (application manual rev 1.3, pin description p10): the INT pull-up and the EVI pull-up (EVI must
    not float) sit on their pins. Frame: pins 1-4 along the south side from west to east at y 0.6, 0.9 mm pitch,
    INT 3 at x 0.45, EVI 4 at x 1.35."""
    P = f"{u}."
    steps = [(r_evi, P + "4", dict(at=pad_at(u, (3.0, 0.6), "N"), rule="EVI must not float: pull-up at the pin (p10)")),
             (r_int, P + "3", dict(at=pad_at(u, (1.5, 2.4), "S"), rule="INT pull-up at the pin"))]
    cu = [("trk", P + "4", [(1.35, 0.6), (3.0, 0.6)], 0.2),
          ("trk", P + "3", [(0.45, 0.6), (0.45, 1.35), (1.5, 2.4)], 0.2)]
    if c_vdd:       # the VDD capacitor straight out from pins 6 and 5 (not used yet: see the stage 4 notes)
        steps.insert(0, (c_vdd, P + "6", dict(at=pad_at(u, (0.45, -1.95), "E"), gnd=P + "5", max=1.6, rule="100 nF at VDD/VSS, straight out from pins 6 and 5")))
        cu += [("trk", P + "6", [(0.45, -0.6), (0.45, -1.95)], 0.25), ("via", P + "6", (0.45, -1.95)),
               ("trk", P + "5", [(1.35, -0.6), (1.35, -1.95)], 0.25), ("via", P + "5", (1.41, -1.95))]
    return steps, cu, []


def tmp112_sot563(u, c):
    """TMP112 in SOT-563 (SBOS473L 8.3.1 p29: bypass capacitor as close as possible to the supply and ground
    pins). Frame: pins 1-3 down the west side (SCL 1, GND 2, ALERT 3), 4-6 up the east side (ADD0 4, V+ 5, SDA 6),
    0.5 mm pitch, pad ends at x 1.05. V+ and GND are the middle pin of each side, walled in by their neighbours, so
    the capacitor lies straight out east of V+ on a direct track, with the supply via and the ground via in its
    pads, and GND pin 2 takes a via straight out west: the same ground plane 0.21 mm below joins them."""
    P = f"{u}."
    steps = [(c, P + "5", dict(at=pad_at(u, (1.8, 0.0), "E"), gnd=P + "2", max=1.5, rule="bypass capacitor as close as possible to the supply pin (p29)"))]
    cu = [("trk", P + "5", [(0.71, 0.0), (1.8, 0.0)], 0.2), ("via", P + "5", (1.8, 0.0)), ("via", P + "2", (2.76, 0.0)),
          ("trk", P + "2", [(-0.71, 0.0), (-1.7, 0.0)], 0.2), ("via", P + "2", (-1.7, 0.0))]
    return steps, cu, [(u, (1.35, -0.6, 3.3, 0.6)), (u, (-2.1, -0.4, -1.1, 0.4))]


MCU_VIA = (0.5, 0.2)      # under-package via of the MCU (pad, hole): 0.15 mm annular ring; the one number the fan-out is drawn from


def lqfp100_geo(k):
    """LQFP-100 pad k: (pad centre, outward normal n, along-row direction a toward higher pin numbers). Pin 1 top-left,
    1-25 down the west side, 26-50 along the south, 51-75 up the east, 76-100 along the north; pad row 7.675 mm from
    the centre, 0.5 mm pitch, pad 1.6 x 0.3 (outer end 0.8 past the row)."""
    if k <= 25:
        return (-7.675, -6.0 + 0.5 * (k - 1)), (-1, 0), (0, 1)
    if k <= 50:
        return (-6.0 + 0.5 * (k - 26), 7.675), (0, 1), (1, 0)
    if k <= 75:
        return (7.675, 6.0 - 0.5 * (k - 51)), (1, 0), (0, -1)
    return (6.0 - 0.5 * (k - 76), -7.675), (0, -1), (-1, 0)


def mcu_stm32u575(u, y_lse, c_lse_in, c_lse_out, y_hse, c_hse_in, c_hse_out, c_1011, c_vbat, c_nrst, c_vdda, c_vref,
                  c_28, c_28b, c_vcap, c_50, c_usb, c_75, c_100, c_100b, via=MCU_VIA, far=()):
    """STM32U575 in LQFP-100 (DS13737 5.1.6 p151, 5.3.8 p213-214; AN2867; AN5373). U18 frame, rotation 0.

    Crystals: both west of their pins on the top layer, no via on any of the four nets. LSE_OUT (9) jogs north and
    runs straight into the near pad of Y3, LSE_IN (8) is one diagonal into the far pad; HSE_IN (12) passes between
    the pad rows of Y2 into its far pad, HSE_OUT (13) takes the near pad. Each load capacitor sits on its crystal
    pad and returns to ground beside it; the crystal case pads take a ground via in the pad.
    Decoupling: one capacitor across each VSS/VDD pair, lying along the pad row 0.8 mm outside the pad ends, each
    pin stepping 0.23 mm sideways into its pad; at the two triples (VCAP 48 / VSS 49 / VDD 50 and VDDUSB 73 / VSS
    74 / VDD 75) the first capacitor sits at the pins and the second right behind it. A capacitor beside the row
    blocks the straight lane of its neighbours, and so do the crystal lanes, so those pins and every supply pin
    drop inward to a via under the package (NRST 14 instead leaves outward to its capacitor), in two staggered rows 1.3 and 2.3 mm inside the pad row.
    far: drawn copper at the far end of a bus (psram_landing), laid with the tile's.
    via: (diameter, drill) of those vias. 0.45 / 0.2 lets any run of neighbours escape; with 0.6 / 0.3 a track no
    longer passes between two vias of the outer row."""
    vd, vdr = via
    P_ = f"{u}."

    # leads start 0.1 mm inside the pad end, not on its edge: a track end exactly on the edge is not reliably "on the pad"
    def P(k, d, t=0.0):          # d mm outward from the pad row centre (negative: under the package), t along the row
        (x, y), n, a = lqfp100_geo(k)
        return (round(x + n[0] * d + a[0] * t, 4), round(y + n[1] * d + a[1] * t, 4))

    def toward(p, q):
        dx, dy = q[0] - p[0], q[1] - p[1]
        return ("E" if dx > 0 else "W") if abs(dx) > abs(dy) else ("S" if dy > 0 else "N")

    steps, cu = [], []

    def inward(runs, w_sig=0.15):
        for first, last, row0, supply in runs:
            for k in range(first, last + 1):
                d = -1.3 if (k - first + row0) % 2 == 0 else -2.3
                cu.append(("trk", f"{P_}{k}", [P(k, -0.7), P(k, d)], w_sig))
                cu.append(("via", f"{P_}{k}", P(k, d), vd, vdr))

    def pair(k_g, k_v, cap, d=1.625):
        """One capacitor across a VSS/VDD pair, along the row, pads d outside the row centre. Returns its pad points."""
        s = 1 if k_v > k_g else -1
        g, v = P(k_g, d, -0.23 * s), P(k_v, d, 0.23 * s)
        steps.append((cap, f"{P_}{k_v}", dict(at=pad_at(u, v, toward(v, g)), gnd=f"{P_}{k_g}", w=6, max=2.0,
                                               rule="100 nF across the VDD/VSS pair, at the pins (DS13737 5.1.6 p151)")))
        cu.append(("trk", f"{P_}{k_g}", [P(k_g, 0.7), P(k_g, 1.0), P(k_g, 1.23, -0.23 * s), g], 0.25))
        cu.append(("trk", f"{P_}{k_v}", [P(k_v, 0.7), P(k_v, 1.0), P(k_v, 1.23, 0.23 * s), v], 0.25))
        return g, v

    def triple(k_o, k_g, k_v, cap1, cap2, rule1):
        """Other supply pin / VSS / VDD, VDD the last pin of its side: cap1 (other to VSS) at the pins, cap2 (VDD to
        VSS) behind it, VDD stepping 0.3 mm toward the corner to pass cap1."""
        s = 1 if k_v > k_g else -1
        o, g = P(k_o, 1.625, -0.46 * s), P(k_g, 1.625)
        steps.append((cap1, f"{P_}{k_o}", dict(at=pad_at(u, o, toward(o, g)), gnd=f"{P_}{k_g}", w=8, max=2.0, rule=rule1)))
        cu.append(("trk", f"{P_}{k_o}", [P(k_o, 0.7), P(k_o, 0.925), P(k_o, 1.385, -0.46 * s), o], 0.25))
        cu.append(("trk", f"{P_}{k_g}", [P(k_g, 0.7), g], 0.25))
        v, g2 = P(k_v, 2.775, 0.3 * s), P(k_g, 2.775)
        steps.append((cap2, f"{P_}{k_v}", dict(at=pad_at(u, v, toward(v, g2)), gnd=f"{P_}{k_g}", w=6, max=3.2,
                                                rule="100 nF across the VDD/VSS pair, behind the first capacitor (DS13737 5.1.6 p151)")))
        cu.append(("trk", f"{P_}{k_v}", [P(k_v, 0.7), P(k_v, 0.925), P(k_v, 1.225, 0.3 * s), v], 0.25))
        cu.append(("trk", f"{P_}{k_g}", [g, P(k_g, 3.6)], 0.25))
        cu.append(("via", f"{P_}{k_g}", P(k_g, 3.6)))
        cu.append(("trk", f"{P_}{k_v}", [v, P(k_v, 3.3, 0.3 * s), P(k_v, 3.6, 0.6 * s)], 0.25))
        cu.append(("via", f"{P_}{k_v}", P(k_v, 3.6, 0.6 * s)))

    # every pin that drops under the package: (first, last, row of the first, supply pins)
    inward([(2, 7, 0, {6}), (10, 11, 0, {10, 11}), (15, 22, 1, {19, 20, 21, 22}), (26, 29, 0, {27, 28}),
            (47, 47, 1, ()), (49, 50, 1, {49, 50}), (73, 75, 1, {73, 74, 75})])     # 99 and 100: their capacitor's vias; an inward via would crowd pin 2's

    # INTENTIONAL, do not remove (coordinator 2026-11-29 11:15Z; run s7q took it off as a loop at the pad and it was put back): the double
    # escape is the tolerance to one cracked via.
    # a second barrel in parallel for the lines that must not fail on one cracked via: the three deploy lines (pins 3-5)
    # and the radio reset (pin 2). The lane runs on from the pin's first via to a second one deeper under the package,
    # on F.Cu and again on L3, so top layer and L3 are joined by two barrels. (RF_CE, pin 26, has no room for one:
    # the spot is 0.4 mm from the via of pin 22.)
    first = {2: -1.3, 3: -2.3, 4: -1.3, 5: -2.3}
    for k, d2 in ((2, -4.3), (3, -3.3), (4, -4.3), (5, -3.3)):
        cu += [("trk", f"{P_}{k}", [P(k, first[k]), P(k, d2)], 0.15), ("via", f"{P_}{k}", P(k, d2), vd, vdr),
               ("trk", f"{P_}{k}", [P(k, first[k]), P(k, d2)], 0.15, "L3")]

    # --- crystal corner, west side -------------------------------------------------------------------------------
    steps.append((c_1011, P_ + "11", dict(at=pad_at(u, (-9.85, -1.1), "N"), gnd=P_ + "10", w=6, max=2.5,
                                           rule="100 nF across VDD 11 / VSS 10 at the pins, between the two crystal lane pairs (DS13737 5.1.6 p151)")))
    cu += [("trk", P_ + "11", [(-8.375, -1.0), (-9.85, -1.0), (-9.85, -1.1)], 0.25), ("via", P_ + "11", (-9.85, -1.1)),     # in the pad (filled and capped)
           ("trk", P_ + "10", [(-8.375, -1.5), (-9.0, -1.5), (-9.56, -2.06), (-9.85, -2.06)], 0.25)]
    # LSE: Y3 3215 upright, LSE_OUT pad near (south), LSE_IN pad far (north)
    steps += [(y_lse, P_ + "8", dict(at=pad_at(u, (-11.55, -5.25), "S"), w=6, max=5.0,
                                     rule="LSE crystal as close as possible to OSC32_IN/OUT, top layer, no via (DS13737 p214, AN2867)")),
              (c_lse_out, P_ + "9", dict(at=pad_at(u, (-13.25, -2.75), "W"), w=6, rule="load capacitor at the crystal pad, short return to ground (AN2867)")),
              (c_lse_in, P_ + "8", dict(at=pad_at(u, (-13.25, -5.25), "W"), w=6, rule="load capacitor at the crystal pad"))]
    cu += [("trk", P_ + "9", [(-8.375, -2.0), (-8.75, -2.0), (-9.5, -2.75), (-11.55, -2.75), (-13.25, -2.75)], 0.2),
           ("trk", P_ + "8", [(-8.375, -2.5), (-8.6, -2.5), (-11.1, -5.0), (-11.3, -5.0), (-11.55, -5.25), (-13.25, -5.25)], 0.2),
           ("trk", P_ + "10", [(-14.21, -5.25), (-14.21, -2.75)], 0.25),
           ("trk", P_ + "10", [(-14.21, -5.25), (-15.0, -5.25)], 0.25), ("via", P_ + "10", (-15.0, -5.25)),
           ("trk", P_ + "10", [(-14.21, -2.75), (-15.0, -2.75)], 0.25), ("via", P_ + "10", (-15.0, -2.75))]
    # HSE: Y2 3225 upright at (-12.15, 0.2): HSE_IN far-upper pad, HSE_OUT near-lower pad, case pads on the other diagonal
    steps += [(y_hse, P_ + "12", dict(at=dict(rel=u, pose=(-12.15, 0.2, 270)), w=6, max=6.5,
                                      rule="HSE crystal as close as possible to OSC_IN/OUT, top layer, no via (DS13737 p213, AN2867)")),
              (c_hse_in, P_ + "12", dict(at=pad_at(u, (-14.45, -0.9), "W"), w=6, rule="load capacitor at the crystal pad, short return to ground (AN2867)")),
              (c_hse_out, P_ + "13", dict(at=pad_at(u, (-11.55, 2.9), "W"), w=6, rule="load capacitor at the crystal pad"))]
    cu += [("trk", P_ + "12", [(-8.375, -0.5), (-8.85, -0.5), (-9.55, 0.2), (-12.6, 0.2), (-13.0, -0.2), (-13.0, -0.9), (-14.45, -0.9)], 0.2),
           ("trk", P_ + "13", [(-8.375, 0.0), (-8.7, 0.0), (-9.6, 0.9), (-11.3, 0.9), (-11.3, 1.3)], 0.2),
           ("trk", P_ + "13", [(-11.55, 2.9), (-11.55, 1.3), (-11.3, 1.3)], 0.2),
           ("trk", P_ + "10", [(-12.51, 2.9), (-12.51, 2.3), (-12.8, 2.01), (-12.8, 1.3), (-13.0, 1.3)], 0.25),
           ("via", P_ + "10", (-13.0, 1.3)), ("via", P_ + "10", (-11.3, -0.9)),      # in the case pads (filled and capped)
           ("trk", P_ + "10", [(-15.41, -0.9), (-16.2, -0.9)], 0.25), ("via", P_ + "10", (-16.2, -0.9))]
    # VSSA/VREF- 19-20, VREF+/VDDA 21-22: 100 nF at the pins, 1 uF beside it
    steps += [(c_vdda, P_ + "22", dict(at=pad_at(u, (-9.3, 4.33), "N"), gnd=P_ + "20", w=6, max=2.0, rule="VDDA 100 nF at the pins (DS13737 p245)")),
              (c_vref, P_ + "21", dict(at=pad_at(u, (-10.4, 4.33), "N"), gnd=P_ + "20", w=5, max=3.2, rule="VDDA/VREF+ 1 uF beside the 100 nF (AN5373)"))]
    cu += [("trk", P_ + "20", [(-8.375, 3.5), (-8.7, 3.5), (-8.83, 3.37), (-9.3, 3.37), (-9.85, 3.37), (-10.4, 3.37)], 0.25),
           ("trk", P_ + "21", [(-8.375, 4.0), (-8.7, 4.0), (-9.03, 4.33), (-9.3, 4.33), (-10.4, 4.33)], 0.25),
           ("trk", P_ + "20", [(-9.85, 3.37), (-9.85, 2.48)], 0.25), ("via", P_ + "20", (-9.85, 2.48)),
           ("via", P_ + "21", (-9.3, 4.33))]                    # in the pad: a via beside it would close pin 23's lane
    # NRST 14: its 100 nF right outside the pin, between the HSE_OUT lane and the VDDA capacitors, ground on their via
    steps.append((c_nrst, P_ + "14", dict(at=pad_at(u, (-9.3, 1.52), "S"), gnd=P_ + "20", w=6, max=2.5,
                                          rule="NRST 100 nF capacitor as close as possible to the pin (DS13737 Figure 38 p239)")))
    cu += [("trk", P_ + "14", [(-8.375, 0.5), (-8.55, 0.5), (-9.05, 1.0), (-9.05, 1.52)], 0.2),
           ("trk", P_ + "20", [(-9.3, 2.48), (-9.85, 2.48)], 0.25)]
    # VBAT 6 (tied to +3V3): its 100 nF outside the pin, east of the LSE_IN diagonal
    steps.append((c_vbat, P_ + "6", dict(at=pad_at(u, (-9.3, -4.25), "N"), gnd=P_ + "10", w=6, max=2.5,
                                         rule="VBAT 100 nF capacitor at the pin (owner rule; AN5373)")))
    cu += [("trk", P_ + "6", [(-8.375, -3.5), (-8.6, -3.5), (-9.3, -4.2)], 0.2),
           ("trk", P_ + "10", [(-9.3, -5.21), (-9.3, -5.95)], 0.25), ("via", P_ + "10", (-9.3, -5.95))]
    keep = [(u, (-16.7, -6.2, -8.6, 4.85)),
            # escape lanes of the east pins (51-72 leave outward): 1.6 mm outside the pad row stays free of other tiles
            (u, (8.6, -4.1, 10.2, 6.2))]

    # --- the other supply pins -----------------------------------------------------------------------------------
    g, v = pair(27, 28, c_28)                                   # south-west: 100 nF, then the small bulk capacitor
    steps.append((c_28b, P_ + "28", dict(at=pad_at(u, (v[0] + 0.04, v[1] + 1.1), "W"), gnd=P_ + "27", w=2, max=3.2, rule="bulk capacitor on the VDD ring, behind the 100 nF")))
    cu += [("trk", P_ + "27", [g, (g[0], g[1] + 2.05)], 0.25), ("via", P_ + "27", (g[0], g[1] + 2.05)),
           ("trk", P_ + "28", [v, (v[0], v[1] + 2.05)], 0.25), ("via", P_ + "28", (v[0], v[1] + 2.05))]
    keep.append((u, (-6.4, 8.6, -4.1, 11.75)))
    triple(48, 49, 50, c_vcap, c_50, "VCAP capacitor at the pin, return to VSS 49 (DS13737 p152)")
    keep.append((u, (4.1, 8.6, 7.0, 11.7)))
    triple(73, 74, 75, c_usb, c_75, "VDDUSB 100 nF at the pin")
    keep.append((u, (8.6, -7.0, 11.7, -4.1)))
    g, v = pair(99, 100, c_100)                                 # north-west: 100 nF, then the 0805 bulk capacitor
    steps.append((c_100b, P_ + "100", dict(at=pad_at(u, (v[0] - 0.47, v[1] - 1.75), "E"), gnd=P_ + "99", w=2, max=3.5, rule="bulk capacitor on the VDD ring, behind the 100 nF")))
    cu += [("trk", P_ + "100", [v, (v[0], v[1] - 0.7), (v[0] - 0.47, v[1] - 1.17), (v[0] - 0.47, v[1] - 3.1)], 0.25), ("via", P_ + "100", (v[0] - 0.47, v[1] - 3.1)),
           ("trk", P_ + "99", [g, (g[0], g[1] - 0.7), (g[0] + 0.47, g[1] - 1.17), (g[0] + 0.47, g[1] - 3.1)], 0.25), ("via", P_ + "99", (g[0] + 0.47, g[1] - 3.1))]
    keep.append((u, (-7.4, -12.9, -4.1, -8.6)))
    return steps, cu + mcu_fanout(u) + mcu_usb_pair(u) + list(far), keep


# --- fan-out of the signal pins (stage 6) ---------------------------------------------------------------------------
# One escape per signal pin that the stage 2 layout left on its pad: a 0.15 mm stub and a via at a planned place, so
# that the signal stages start from a via with a free lane and not from a 0.5 mm pitch pad.
# Inward escapes stand on three rows 1.3 / 2.3 / 3.3 mm inside the pad row (the first two are the rows of the stage 2
# vias). Neighbours take different rows and a row repeats every third pin: neighbours are 1.118 mm apart and vias of one
# row 1.5 mm, so with the 0.4 mm antipad of the mcu_escape area the ground planes keep a web of 0.32 mm or more between
# any two of them, and a 0.15 mm track passes a neighbour's via at 0.175 mm. Every via can leave straight outward
# under its own pad on L3 or B.Cu, or inward to the middle of the package, which no escape uses.
# Pin 24 stands 1.125 mm inside, not on the first row: at 1.225 its antipad left a web of 0.18 mm to pin 26's in the
# ground planes and merged with the pin 27 ground via's in the L5 pour. Pin 45 leaves outward, straight south to a
# 0.6 mm via past the PACK- run on L3 (under the package it is closed in by the lanes of pins 44 and 46). It was placed
# 1.3 mm from C93's ground via so that the two antipads stayed apart in the L5 pour; that via is gone since run s10c (C93
# returns through C73's pad, mcu_vcap_shared), and the spacing no longer has a reason.
# Each entry: pin -> (route, layer the net continues on, group, where it goes). route is a depth in mm (straight
# inward on MCU_VIA) or (points, via size): a top-layer polyline in the pin's frame, (mm outward from the pad row
# centre, mm along the row toward higher pin numbers), ending at the via.
MCU_ROWS = (1.3, 2.3, 3.3)
_A, _B, _C = MCU_ROWS
_BIG = (0.6, 0.3)
MCU_FAN = {
    # west side
    1: ((((-0.7, 0.0), (-1.875, 0.0), (-2.075, -0.2)), MCU_VIA), "L3", "watchdog", "north: R21 / C20 at the watchdog"),
    23: ((((0.7, 0.0), (1.05, 0.0), (1.25, 0.2), (1.25, 1.65)), _BIG), "B.Cu", "UART", "south: J18.9"),
    24: (1.125, "B.Cu", "UART", "south: J18.10"),
    25: ((((0.1, 0.0), (0.1, 0.85)), MCU_VIA), "L3", "ILM / ADC", "west: U45 / R169"),
    # south side
    30: (_C, "L3", "SPI0", "west: U13.12"), 31: (_A, "L3", "SPI0", "west: U13.16"), 32: (_B, "L3", "SPI0", "west: U13.15"),
    33: (_C, "L3", "SPI0", "west: U13.13 / R13"), 34: (_A, "L3", "radio control", "west: U13.14 / R110, TP8"),
    35: (_B, "L3", "radio control", "west: U13.18 / R111"), 36: (_C, "B.Cu", "RTC", "west: IC3.3 / R5 (recipes.rtc_int)"),
    38: (_B, "B.Cu", "switch control", "east: U38 / R174"), 39: (_A, "B.Cu", "switch control", "north-west: U39 / R175"),
    40: (_C, "B.Cu", "switch control", "south-west: U40 / R176"),
    41: (_B, "L3", "OSPI", "east: U5.6"), 42: (_A, "B.Cu", "OSPI", "south-east: R37 / U5.1"), 43: (_C, "L3", "OSPI", "east: U5.5"),
    44: (_B, "L3", "OSPI", "east: U5.2"), 45: ((((0.7, 0.0), (3.175, 0.0)), _BIG), "L3", "OSPI", "south-east: U5.3"), 46: (_C, "L3", "OSPI", "east: U5.7"),
    # east side
    51: ((((-0.525, 0.0), (-0.525, -1.05), (-0.925, -1.45)), MCU_VIA), "B.Cu", "switch control", "west: U3.3 / R15"),
    59: (_A, "B.Cu", "switch control", "south-west: U41 / R177"), 60: (_C, "B.Cu", "switch control", "north-west: U42 / R178"),
    61: (_B, "L3", "switch control", "north: U43 / R179"), 62: (_A, "L3", "switch control", "east: U48.2 / R184"),
    63: (_C, "L3", "switch control", "west: U44 / R180"), 64: (_B, "B.Cu", "switch control", "north-west: U49.1 / R185"),
    65: (_A, "L3", "SDMMC", "north: U2.6 / R144"), 66: (_C, "L3", "SDMMC", "north: U2.7 / R145"),
    68: (_A, "B.Cu", "UART", "south: J18.5; north-east: D1"), 69: (_C, "B.Cu", "UART", "south: J18.6; north-east: D2"),
    70: (_B, "L3", "USB", "north-east: R7"), 71: (_A, "L3", "USB", "north-east: R8"),
    72: (_C, "L3", "debug", "north-east: J22.3"),
    # north side
    84: (_A, "L3", "switch control", "all e-fuse fault pins"),
    92: (_B, "L3", "I2C", "north: U37, U8; south: U16"), 93: (_A, "L3", "I2C", "north: U37, U8; south: U16"),
    94: ((((0.7, 0.0), (1.0, 0.0), (1.6, -0.6), (2.6, -0.6)), _BIG), "L3", "debug", "north-east: R142 / Q12"),
    95: ((((0.7, 0.0), (1.85, 0.0)), _BIG), "L3", "CAN", "north-east: TP44"),
    96: (_A, "B.Cu", "CAN", "north-east: TP45"),
}


def mcu_fan_points(k):
    """Escape of pin k (MCU_FAN) in the footprint frame: (track points, via position, (via pad, via hole))."""
    route = MCU_FAN[k][0]
    (x, y), n, a = lqfp100_geo(k)
    pts, size = route if isinstance(route, tuple) else (((-0.7, 0.0), (-route, 0.0)), MCU_VIA)
    xy = [(round(x + n[0] * d + a[0] * t, 4), round(y + n[1] * d + a[1] * t, 4)) for d, t in pts]
    return xy, xy[-1], size


def mcu_fanout(u):
    """Reference copper of MCU_FAN for the part u."""
    cu = []
    for k in sorted(MCU_FAN):
        xy, at, (vd, vdr) = mcu_fan_points(k)
        cu += [("trk", f"{u}.{k}", xy, 0.15 if vd < 0.6 else 0.2), ("via", f"{u}.{k}", at, vd, vdr)]
    return cu


USB_PAIR = (70, 71)      # USB_DM, USB_DP
USB_PAIR_MAX = 2.0       # mm the two lines may differ by, pad to pad (the skew of buses.PAIRS: full-speed USB)


def mcu_usb_pair(u):
    """The USB pair's way out of the package (pins 70 and 71, U18 frame): both lines on L3 from their escape vias, east
    under their own pads. The two vias stand in neighbouring rows, 1.118 mm apart (two 0.5 mm vias do not fit at the
    0.5 mm pitch, and the stubs of pins 69 and 72 pass on either side), so DM's via is 1.0 mm deeper and DM is 2.0 mm
    longer at the pad row. DP steps 0.1 mm south from its via to run beside DM from there on, 0.4 mm centre to centre
    (DM 0.15 mm wide inside the courtyard, DP 0.2 mm: 0.225 mm between them there, 0.2 mm outside): DM is alone for
    2.8 mm from its pad and DP for 0.8 mm,
    within the 4 mm of buses.PAIRS. The 2.0 mm stay in the pair and are taken back in part at the resistors
    (usb_pair_run). Until stage 6's USB run DP made the length up on a 1.45 mm bump north, which left both lines alone
    for the whole escape (6.4 and 5.9 mm); the vias and the top-layer stubs are as they were.
    It ends 1.9 mm outside the courtyard; usb_pair_run takes it from there."""
    return [
        ("trk", f"{u}.70", [(5.375, -3.5), (8.45, -3.5)], 0.15, "L3"), ("trk", f"{u}.70", [(8.45, -3.5), (10.65, -3.5)], 0.2, "L3"),
        ("trk", f"{u}.71", [(6.375, -4.0), (6.475, -3.9), (10.65, -3.9)], 0.2, "L3"),
    ]


def usb_pair_run(u):
    """USB_DM / USB_DP from the end of the drawn escape (mcu_usb_pair, which is left as it is) to the series resistors
    R8 and R7, drawn whole for the placement of those parts on this board (frame of u at rotation 0) and laid late
    (tiles copper_late=), before the ground drops and the buses at the MCU, which go round it. On L3 between both ground
    planes, 0.2 mm lines at 0.2 mm: north-east out of the pocket between the vias at x 173.5 and x 175.3, north-west
    along the F5_PWR trunk and north beside it (west of its vertical run, east of the supply vias at x 171.45), then
    north-east past the trunk's end to a place south of the resistors. One via per line there, 1.05 mm apart; on the
    top layer DP goes 2.6 mm round to R8's pad 1 and DM 0.74 mm to R7's pad 1 (R7 stands where tiles.LATE_MOVE puts it),
    which takes back most of the 2.0 mm DM is longer by at the package. Each line ends on the centre of its pad, so
    the length across the resistor is the same 1.02 mm for both. Vias pad to pad: 2 per line with the escape's.
    The STM32U575's USB is full speed only (12 Mbit/s; DS13737 Rev 10, 3.47 p88: "On-chip full-speed PHY"), so the
    pair rule is the one of buses.PAIRS: 4 mm alone at an end, 2 mm of skew."""
    return [
        # USB_DM
        ("trk", f"{u}.70", [(10.65, -3.5), (10.8156, -3.5), (12.35, -5.0344), (12.35, -9.4328), (10.25, -11.5328), (10.25, -14.4328), (9.85, -14.8328), (9.85, -36.0672), (12.7328, -38.95), (14.6328, -38.95), (19.35, -43.6672), (19.35, -44.35), (19.35, -44.85), (19.7, -45.2), (19.7, -45.35)], 0.2, "L3"),
        ("trk", f"{u}.70", [(19.7, -45.35), (20.44, -45.35)], 0.2),
        ("via", f"{u}.70", (19.7, -45.35)),
        # USB_DP
        ("trk", f"{u}.71", [(10.65, -3.9), (11.95, -5.2), (11.95, -9.2672), (9.85, -11.3672), (9.85, -14.2672), (9.45, -14.6672), (9.45, -36.2328), (12.5672, -39.35), (14.4672, -39.35), (18.95, -43.8328), (18.95, -44.35), (18.95, -44.85), (18.65, -45.15), (18.65, -45.45)], 0.2, "L3"),
        ("trk", f"{u}.71", [(18.65, -45.45), (17.45, -45.45), (17.2, -45.7), (17.2, -46.015), (17.74, -46.555)], 0.2),
        ("via", f"{u}.71", (18.65, -45.45)),
    ]


def usb_connector(j):
    """The USB-C receptacle's side (frame of j, the receptacle, at rotation 0; drawn for the placement of U36, R8, R26,
    R27, SW1 and the late place of R7 on this board, laid late like usb_pair_run). Every track ends on the centre of
    its pad, so the pair gate's pad-to-pad lengths are those of the copper.
    USB_D+ / USB_D-: from the resistors' pad 2 on the top layer to the south pins of the ESD array U36 (pin 1 D+, pin 3
    D-); each line goes on through its pad, under the package to the via between the part's two pins of that line and
    to the north pin (pins 6 and 4, the same node inside the part), so the array sits in the line with no branch.
    The north pins cannot take the line onward: pin 6 is closed in by the VBUS track to pin 5, the battery slot BT14.2
    and VBUS on L3. From the two vias on L3 between both ground planes, joined to a pair 0.85 mm on: north, west
    between the receptacle's shield pads, south-west past its east peg and west along the north of the pad row.
    Each line has its via on a 0.2 mm step out of the pair (D- north of it, above the gap between A7 and B7; D+ south
    of it, 1.1 mm further west, above B6), 0.2 mm from the other line. The pads of a line are not neighbours (B6, A7,
    A6, B7 at 0.5 mm): D- reaches A7 and B7 from its via on two equal tracks, D+ lands on B6 and reaches A6 round the
    south end of A7 (1.4 mm outside the pads; the difference between the two plug orientations is that loop).
    Vias pad to pad: 2 per line.
    The branch to the debug header J16 (pins 3 D+ and 4 D-; the stub waiver "J16 USB" of buses.PAIRS): the L3 pair
    runs on west through the two vias, so each line has one tee, at its via. North-west between the west peg and
    the shield pads, west to two vias 0.8 mm apart east of the +3V3 feed that closes L3 there (x 169.6), then on
    the top layer over the L2 plane: north-west past J16's east end and west along the north of its pad row, D-
    the north line. D+ turns into pin 3 at the pad's west flank; D- goes on round it through the gap between the
    pin columns 1 / 2 and 3 / 4 into pin 4. That way round is 4.9 mm longer, which D+ takes up in two bumps of
    1.3 mm on the diagonal, to the free side. The gap between the columns 3 / 4 and 5 / 6 stays free: it is pin 5's
    (SDA_Top) only way out on the top layer; the bottom layer round J16 holds nothing but USBBOOT's line.
    CC1 and CC2 to their 5.1 k resistors R26 and R27 on the top layer, north of the pad row and of the pegs.
    USBBOOT from R141 to the button SW1 and between the button's two pads, and to J16's pin 1: one via between Q12's
    pin 1 and R141, then on the bottom layer west of U36's vias, north of the battery slot, under the receptacle
    (0.27 mm from the pair's two vias there), and along the board's north edge, 1.5 mm north of J16's pads, into
    pin 1 from the north (40 mm; a static strap, low while the button is held)."""
    return [
        # USB_D+
        ("trk", f"U36.1@{j}", [(-4.01, -10), (-4.6875, -10), (-5.55, -9.1375)], 0.2),
        ("trk", f"U36.1@{j}", [(-5.55, -9.1375), (-5.55, -8.005)], 0.2),
        ("trk", f"U36.1@{j}", [(-5.55, -8.005), (-5.55, -6.8625)], 0.2),
        ("trk", f"U36.1@{j}", [(-5.55, -8.005), (-6.4, -7.155), (-6.4, -1.7878), (-5.9172, -1.305), (-2.4828, -1.305), (-1.1828, -2.605), (0.55, -2.605), (0.75, -2.805), (0.85, -2.805)], 0.2, "L3"),
        ("trk", f"U36.1@{j}", [(0.85, -2.805), (0.75, -2.905), (0.75, -4.045)], 0.2),
        ("trk", f"U36.1@{j}", [(0.75, -4.045), (0.75, -4.855), (0.52, -5.085), (-0.02, -5.085), (-0.25, -4.855), (-0.25, -4.045)], 0.2),
        ("trk", f"U36.1@{j}", [(0.85, -2.805), (0.95, -2.805), (1.15, -2.605), (1.6328, -2.605), (2.9328, -1.305), (5.9, -1.305), (6.1, -1.505), (6.4, -1.505)], 0.2, "L3"),
        ("trk", f"U36.1@{j}", [(6.4, -1.505), (6.7828, -1.505), (7.4828, -0.805), (7.7828, -0.805), (8.3828, -1.405), (8.6828, -1.405), (8.8328, -1.255), (8.8328, -0.955), (8.2328, -0.355), (8.2328, -0.055), (8.6328, 0.345), (8.9328, 0.345), (9.5328, -0.255), (9.8328, -0.255), (9.9828, -0.105), (9.9828, 0.195), (9.3828, 0.795), (9.3828, 1.095), (10.5828, 2.295), (19.15, 2.295), (19.4, 2.045), (19.4, 1.595), (18.955, 1.15)], 0.2),
        ("via", f"U36.1@{j}", (-5.55, -8.005)), ("via", f"U36.1@{j}", (0.85, -2.805)), ("via", f"U36.1@{j}", (6.4, -1.505)),
        # USB_D-
        ("trk", f"U36.3@{j}", [(-6.71, -11.205), (-7.45, -10.465), (-7.45, -9.1375)], 0.2),
        ("trk", f"U36.3@{j}", [(-7.45, -9.1375), (-7.45, -8.005)], 0.2),
        ("trk", f"U36.3@{j}", [(-7.45, -8.005), (-7.45, -6.8625)], 0.2),
        ("trk", f"U36.3@{j}", [(-7.45, -8.005), (-6.8, -7.355), (-6.8, -1.6222), (-6.0828, -0.905), (-2.3172, -0.905), (-1.0172, -2.205), (-0.55, -2.205), (-0.35, -2.005), (-0.25, -2.005)], 0.2, "L3"),
        ("trk", f"U36.3@{j}", [(-0.25, -2.005), (0.25, -2.505), (0.25, -4.045)], 0.2),
        ("trk", f"U36.3@{j}", [(-0.25, -2.005), (-0.75, -2.505), (-0.75, -4.045)], 0.2),
        ("trk", f"U36.3@{j}", [(-0.25, -2.005), (-0.15, -2.005), (0.05, -2.205), (1.4672, -2.205), (2.7672, -0.905), (5.9, -0.905), (6.1, -0.705), (6.4, -0.705)], 0.2, "L3"),
        ("trk", f"U36.3@{j}", [(6.4, -0.705), (7.0172, -0.705), (10.4172, 2.695), (19.555, 2.695), (19.955, 2.295), (19.955, 0.15), (18.955, -0.85)], 0.2),
        ("via", f"U36.3@{j}", (-7.45, -8.005)), ("via", f"U36.3@{j}", (-0.25, -2.005)), ("via", f"U36.3@{j}", (6.4, -0.705)),
        # Net-(J12-CC1)
        ("trk", f"{j}.A5", [(-1.25, -3.405), (-1.25, -2.305), (-1.85, -1.705), (-4.9, -1.705), (-5.455, -2.26), (-5.9, -2.26)], 0.2),
        # Net-(J12-CC2)
        ("trk", f"{j}.B5", [(1.75, -3.405), (1.75, -2.205), (2.25, -1.705), (5, -1.705), (5.25, -1.955), (5.25, -3.76), (5.5, -4.01), (5.9, -4.01)], 0.2),
        # USBBOOT
        ("trk", f"SW1.A@{j}", [(-7.25, -12.795), (-8.95, -12.795), (-9.85, -13.695)], 0.2),
        ("trk", f"SW1.A@{j}", [(-9.9, -14.205), (-9.9, -17.755)], 0.2),
        ("trk", f"SW1.A@{j}", [(20.955, 1.15), (20.955, 3.095), (20.555, 3.495), (8.3, 3.495), (3.1, -1.705), (1, -1.705), (-2.4, -5.105), (-4.7, -5.105), (-5.1, -5.505), (-5.1, -7.605), (-4.9, -7.805), (-4.9, -10.305), (-5.85, -11.255), (-5.85, -12.18), (-6.465, -12.795)], 0.2, "B"),
        ("via", f"SW1.A@{j}", (-6.465, -12.795)),
    ]


def mcu_vcap_shared(u):
    """Run s10c (study r1 SE-B, Michael 2026-12-10 06:43Z): C73 (VDD 50 to VSS 49) stands 0.16 mm further east than triple() places it
    (tiles.LATE_MOVE), so its ground pad lies on C93's ground line from VSS 49; that line now ends on C73's pad and C93's ground via at
    P(49, 3.6) comes off. Both capacitors return through pin 49 and C73's pad. (copper_late_off, copper_late) in the U18 frame."""
    def P(k, d, t=0.0):
        (x, y), n, a = lqfp100_geo(k)
        return (round(x + n[0] * d + a[0] * t, 4), round(y + n[1] * d + a[1] * t, 4))
    g = P(49, 1.625)
    return ([("trk", f"{u}.49", [g, P(49, 3.6)], 0.25), ("via", f"{u}.49", P(49, 3.6))], [("trk", f"{u}.49", [g, P(49, 2.775)], 0.25)])


def r136_late(q):
    """Run s10c (study r1 SE-A): R136 moved after placement (tiles.LATE_MOVE) from the strip between Q41 and Q3 to (150.00, 174.25). The PACK-
    reference chain ran Q3.1 - R136.2 - (147.16, 172.6) through R136.2's first place (pack stage, 0.25 mm, Q41's frame at rotation 180). Run
    s10d (review X, X3): the late pass takes off the pack stage's 45-degree line from R136.2's first place, (146.26, 173.50) to (147.16, 172.60),
    and draws the line from Q3.1 on straight north to (146.16, 173.60) and at 45 degrees on the same centre line to (147.16, 172.60): every joint
    is two ends on one point (run s10c's stub ended in that line's round end 0.112 mm off its centre, a 0.224 mm neck the angle gate now fails).
    R136.2 at its new place takes a line (R136's frame) north-east between the I2C plan's two ground vias at (150.40, 173.25) and (151.55, 173.90),
    0.211 mm of gap to each, and north into the chain's F.Cu run at y 172.9 as a right-angle T (r1's line straight north crossed the first via).
    (copper_late_off, copper_late)."""
    return ([("trk", f"R136.2@{q}", [(-4.01, 1.5), (-4.91, 2.4)], 0.25)],
            [("trk", f"R136.2@{q}", [(-3.91, 1.2), (-3.91, 1.4), (-4.91, 2.4)], 0.25), ("trk", "R136.2", [(0.4, -0.1), (1.4, -1.1), (1.4, -1.35)], 0.25)])


def psram_landing(u):
    """The far end of the OSPI bus at the PSRAM (APS6404L, SOIC-8, frame of u at rotation 0: pins 1-4 along the south
    row from the west, 5-8 along the north row from the east): each line leaves its pad on the top layer to a via the
    MCU's escapes can reach, so that the bus is joined via to via.
    The ground planes' neighbours close the part in: PACK- on L3 runs along its north-west and VBATT_SENSE on B.Cu
    under its west end, and the capacitors of the MCU's VCAP corner and the part's own stand to the west. From the
    north, where L3 is open to the MCU: IO3 (pin 7) and IO1 (pin 2, down between pins 7 and 6) on vias right above
    the row, CLK (pin 6) and IO0 (pin 5) on two lanes past those vias from vias further west. NCS (pin 1) joins its
    pull-up from a via west of it, reached on B.Cu. IO2 (pin 3) has its via between the two rows, south of PACK-,
    where L3 is not reached from under the MCU: its escape (MCU_FAN, pin 45) is a top-layer stub to a via south of
    that run.
    The lanes from the MCU's escape vias (recipes.MCU_FAN, pins 41 to 46) to those vias are drawn too, for the placement
    of the two parts on this board (the points are in u's frame; route_recipes.py and the bus gate show a lane that
    no longer meets its via): 0.15 mm inside the mcu_escape area, 0.2 mm outside. On L3, under the MCU's south pad
    row and round its south-east corner, in the order that needs no crossing: IO3 between the vias of pins 49 and
    50 and north of the landing vias, IO1 beside it and down between the CLK and IO3 vias to its own from the
    south-west, IO0 straight to the first via, CLK south of that one. NCS on B.Cu, south under the pad row and
    across to its via. IO2 on L3 from its escape via 1.2 mm south of PACK-, past the capacitors' vias to its via
    between the rows. Two vias on every line."""
    return [
        ("trk", f"{u}.7", [(-7.75, -7.625), (-6.1, -7.625), (-5.6, -7.125), (-5.6, -6.35), (-4.8, -5.55), (-3.4, -5.55)], 0.15, "L3"),
        ("trk", f"{u}.7", [(-3.4, -5.55), (-1.8, -5.55), (-1.3, -5.05), (-1.3, -4.25)], 0.2, "L3"),
        ("trk", f"{u}.2", [(-8.75, -6.625), (-8.75, -5.4), (-8.45, -5.1), (-3.4, -5.1)], 0.15, "L3"),
        ("trk", f"{u}.2", [(-3.4, -5.1), (-2.3, -5.1), (-1.95, -4.75), (-1.95, -4), (-1.55, -3.6), (-1, -3.6), (-0.35, -4.25), (0, -4.25)], 0.2, "L3"),
        ("trk", f"{u}.5", [(-9.25, -7.625), (-9.25, -4.3), (-8.95, -4), (-3.9, -4)], 0.15, "L3"),
        ("trk", f"{u}.6", [(-10.25, -6.625), (-10.25, -3.7), (-9.95, -3.4), (-3.6, -3.4)], 0.15, "L3"),
        ("trk", f"{u}.6", [(-3.6, -3.4), (-3.3, -3.4), (-2.6, -4.1), (-2.6, -4.45)], 0.2, "L3"),
        ("trk", f"{u}.1", [(-9.75, -5.625), (-9.75, -3.55)], 0.15, "B"),
        ("trk", f"{u}.1", [(-9.75, -3.55), (-9.75, -1.75), (-7.1, 0.9), (-5.4, 0.9), (-4.9, 1.4)], 0.2, "B"),
        ("trk", f"{u}.3", [(-8.25, -1.15), (-6.32, 0.78), (-4.1, 0.78), (-3.8, 0.48), (0.82, 0.48), (1.3, 0)], 0.2, "L3"),
        ("trk", f"{u}.5", [(-3.9, -4), (-3.9, -4.5), (-3.15, -5.25), (1.6, -5.25), (1.9, -4.95), (1.9, -3.55)], 0.2), ("via", f"{u}.5", (-3.9, -4)),
        ("trk", f"{u}.6", [(-2.6, -4.45), (-2.2, -4.85), (0.33, -4.85), (0.63, -4.55), (0.63, -3.55)], 0.2), ("via", f"{u}.6", (-2.6, -4.45)),
        ("trk", f"{u}.7", [(-1.3, -4.25), (-1.12, -4.25), (-0.63, -3.76), (-0.63, -3.45)], 0.2), ("via", f"{u}.7", (-1.3, -4.25)),
        ("trk", f"{u}.2", [(0, -4.25), (0, 1.02), (-0.63, 1.65), (-0.63, 2)], 0.2), ("via", f"{u}.2", (0, -4.25)),
        ("trk", f"{u}.1", [(-4.9, 1.4), (-4.27, 2.03), (-3.44, 2.03), (-3.24, 2.23), (-3.24, 2.75)], 0.2), ("via", f"{u}.1", (-4.9, 1.4)),
        ("trk", f"{u}.1", [(-3.24, 2.75), (-1.95, 2.75)], 0.2),          # the pull-up's pad to pin 1
        ("trk", f"{u}.3", [(1.3, 0), (1.3, 0.55), (0.63, 1.22), (0.63, 1.95)], 0.2), ("via", f"{u}.3", (1.3, 0)),
    ]


def spi0_bus(u):
    """SPI0 from the MCU (pins 30 to 33, frame of u at rotation 0) to the radio module 25 to 45 mm west, drawn whole for
    the placement of the two parts on this board and laid after the pack, output and feed stages (tiles copper_late=,
    route_recipes.py --late): the lines cross three of their trunks. West of the MCU the BM tap closes L3 (x 146.6, y
    160 to 171), PAYLOAD_BATT closes B.Cu (x 148.3 to 150) and Dir_Chrg_In the top layer. The module's pins lie in
    the reverse order of the MCU's (SCK the westmost there, the eastmost here), so the bus is split:
      - MISO and MOSI leave on L3 under the south pad row, rise east of PAYLOAD_BATT's edge to two of the five via
        sites between BM and PAYLOAD_BATT (x 147.3 and 147.9), pass under BM and Dir_Chrg_In on 3.2 and 3.8 mm of
        B.Cu to vias west of them, and run on L3 to a via in the kept column below their pin.
      - CS0 and SCK leave their escape vias on B.Cu, under those L3 lanes, come up east of PAYLOAD_BATT and take the
        two L3 lanes round the south end of BM (between the B- via at (141.65, 171.08) and PAYLOAD_PWR: exactly two
        fit), then north and west as the two southern lanes, so that each line turns north at its own pin without
        crossing another. CS0 ends on a via beside its pull-up's pad, outside the module's courtyard.
    Vias pad to pad: MISO and MOSI 4, CS0 and SCK 3 (buses.py: 4). SCK runs beside CS0 only. The top layer carries
    1.6 mm at each module pin and nothing else; the lanes at y 168.05 and 169.2 (169.6) out of the MCU's corner, the
    via sites at (147.3, 160.75), (147.3, 166.05) and (147.3, 167.35) and the lane at y 160.85 west of BM stay free
    for the radio's control lines."""
    return [
        # SPI0_SCK
        ("trk", f"{u}.30", [(-4, 4.375), (-4, 8.3), (-4.3, 8.6), (-8.55, 8.6)], 0.15, "B"),
        ("trk", f"{u}.30", [(-8.55, 8.6), (-9.9, 8.6), (-11.17, 9.87), (-11.65, 9.87)], 0.2, "B"),
        ("trk", f"{u}.30", [(-11.65, 9.87), (-13.724, 9.87), (-16.454, 12.6), (-19.75, 12.6), (-24.35, 8), (-24.35, 1.2), (-24.65, 0.9), (-44.315, 0.9), (-44.615, 0.6), (-44.615, -4.15)], 0.2, "L3"),
        ("trk", f"{u}.30", [(-44.615, -4.15), (-44.615, -5.75)], 0.2),
        ("via", f"{u}.30", (-11.65, 9.87)), ("via", f"{u}.30", (-44.615, -4.15)),
        # SPI0_MISO
        ("trk", f"{u}.31", [(-3.5, 6.375), (-3.5, 7.4), (-3.75, 7.65), (-8.55, 7.65)], 0.15, "L3"),
        ("trk", f"{u}.31", [(-8.55, 7.65), (-11.1, 7.65), (-12.35, 6.4), (-12.35, 0.95), (-12.65, 0.65), (-14.3, 0.65), (-14.95, 1.3)], 0.2, "L3"),
        ("trk", f"{u}.31", [(-14.95, 1.3), (-18.15, 1.3)], 0.2, "B"),
        ("trk", f"{u}.31", [(-18.15, 1.3), (-18.55, 1.3), (-21.6, -1.75), (-28.595, -1.75), (-28.895, -2.05), (-28.895, -4.15)], 0.2, "L3"),
        ("trk", f"{u}.31", [(-28.895, -4.15), (-28.895, -5.75)], 0.2),
        ("via", f"{u}.31", (-14.95, 1.3)), ("via", f"{u}.31", (-18.15, 1.3)), ("via", f"{u}.31", (-28.895, -4.15)),
        # SPI0_MOSI
        ("trk", f"{u}.32", [(-3, 5.375), (-3, 7.7), (-3.35, 8.05), (-8.55, 8.05)], 0.15, "L3"),
        ("trk", f"{u}.32", [(-8.55, 8.05), (-12.5, 8.05), (-13.75, 6.8), (-13.75, 2.9), (-14.05, 2.6), (-14.35, 2.6)], 0.2, "L3"),
        ("trk", f"{u}.32", [(-14.35, 2.6), (-18.15, 2.6)], 0.2, "B"),
        ("trk", f"{u}.32", [(-18.15, 2.6), (-18.5, 2.6), (-22.4, -1.3), (-32.525, -1.3), (-32.825, -1.6), (-32.825, -4.15)], 0.2, "L3"),
        ("trk", f"{u}.32", [(-32.825, -4.15), (-32.825, -5.75)], 0.2),
        ("via", f"{u}.32", (-14.35, 2.6)), ("via", f"{u}.32", (-18.15, 2.6)), ("via", f"{u}.32", (-32.825, -4.15)),
        # SPI0_CS0
        ("trk", f"{u}.33", [(-2.5, 4.375), (-2.5, 8.45)], 0.15, "B"),
        ("trk", f"{u}.33", [(-2.5, 8.45), (-2.5, 8.7), (-2.8, 9), (-8.9, 9), (-9.95, 10.05), (-10.25, 10.05)], 0.2, "B"),
        ("trk", f"{u}.33", [(-10.25, 10.05), (-11.05, 9.25), (-13.67, 9.25), (-16.62, 12.2), (-19.58, 12.2), (-23.95, 7.83), (-23.95, 0.8), (-24.25, 0.5), (-39.535, 0.5), (-39.835, 0.2), (-39.835, -4.35)], 0.2, "L3"),
        ("trk", f"{u}.33", [(-39.835, -4.35), (-40.685, -4.35)], 0.2),
        ("via", f"{u}.33", (-10.25, 10.05)), ("via", f"{u}.33", (-39.835, -4.35)),
    ]


def radio_control(u):
    """The radio module's control lines from the MCU (frame of u at rotation 0), drawn whole and laid late like SPI0
    (tiles copper_late=). Two ways across the trunks west of the MCU:
      - RF_CE (pin 26) and RF1_RST (pin 2) go north on L3 under the west pad row (x 153.9 and 154.9 on the board), cross
        BM where it runs north-south on 1.6 and 3.1 mm of top layer (over solid L2; RST's hop passes over RF_CE's
        lane), and run west on L3 at y 145.6 and 148.6 under Dir_Chrg_In and the module. RF_CE ends on a via in its
        own pad (pin 5, like the module's ground pins: filled and capped), RST on a via beside its pull-up's pad.
      - RF1_IO0 (pin 34) and RF1_IO1 (pin 35) take the two L3 lanes south of MOSI out of the MCU's corner to the via
        sites (147.3, 166.05) and (147.3, 167.35), pass under BM on 3.3 and 2.0 mm of B.Cu to vias west of it, run north
        on L3 between SPI0's vias and BM and end on vias beside their pull-downs, outside the module's courtyard.
        IO0 passes south of the RST and IO1 landings and north of the MISO and MOSI ones.
    The test point TP8 stands beside IO0's landing (tiles.LATE_MOVE): its branch is 1.6 mm of top layer.
    Vias pad to pad: 4 on each line (buses.py: 4). The top layer carries the two hops, 0.85 mm at each landing and the
    branch; nothing inside the module's courtyard but the via in pin 5. Left free: the L3 lane at x 154.5 between the
    two northern lanes, the lane at y 168.05 with the via site (147.3, 160.75)."""
    return [
        # RF_CE
        ("trk", f"{u}.26", [(-6, 6.375), (-6.85, 6.375), (-8.35, 4.875), (-8.35, -8.55)], 0.15, "L3"),
        ("trk", f"{u}.26", [(-8.35, -8.55), (-8.35, -14.75)], 0.2, "L3"),
        ("trk", f"{u}.26", [(-8.35, -14.75), (-9.9, -14.75)], 0.2),
        ("trk", f"{u}.26", [(-9.9, -14.75), (-10.3, -15.15), (-26.6, -15.15), (-36.755, -25.305), (-36.755, -26.305)], 0.2, "L3"),
        ("via", f"{u}.26", (-8.35, -14.75)), ("via", f"{u}.26", (-9.9, -14.75)), ("via", f"{u}.26", (-36.755, -26.305)),
        # RF1_RST
        ("trk", f"{u}.2", [(-6.375, -5.5), (-7.35, -6.475), (-7.35, -8.55)], 0.15, "L3"),
        ("trk", f"{u}.2", [(-7.35, -8.55), (-7.35, -13.55)], 0.2, "L3"),
        ("trk", f"{u}.2", [(-7.35, -13.55), (-8.75, -12.15), (-9.85, -12.15)], 0.2),
        ("trk", f"{u}.2", [(-9.85, -12.15), (-16.315, -12.15), (-24.115, -4.35)], 0.2, "L3"),
        ("trk", f"{u}.2", [(-24.115, -4.35), (-24.965, -4.35)], 0.2),
        ("via", f"{u}.2", (-7.35, -13.55)), ("via", f"{u}.2", (-9.85, -12.15)), ("via", f"{u}.2", (-24.115, -4.35)),
        # RF1_IO0
        ("trk", f"{u}.34", [(-2, 6.375), (-2, 7.8), (-2.65, 8.45), (-8.55, 8.45)], 0.15, "L3"),
        ("trk", f"{u}.34", [(-8.55, 8.45), (-12.666, 8.45), (-14.25, 6.866), (-14.25, 6), (-14.95, 5.3)], 0.2, "L3"),
        ("trk", f"{u}.34", [(-14.95, 5.3), (-16.25, 4), (-17.75, 4)], 0.2, "B"),
        ("trk", f"{u}.34", [(-17.75, 4), (-17.5, 3.75), (-17.5, 0.25), (-21.1, -3.35), (-25.25, -3.35), (-26.75, -4.85), (-35.405, -4.85), (-35.905, -4.35)], 0.2, "L3"),
        ("trk", f"{u}.34", [(-35.905, -4.35), (-36.755, -4.35)], 0.2),
        ("trk", f"{u}.34", [(-35.905, -4.35), (-34.79, -3.235)], 0.2),
        ("via", f"{u}.34", (-14.95, 5.3)), ("via", f"{u}.34", (-17.75, 4)), ("via", f"{u}.34", (-35.905, -4.35)),
        # RF1_IO1
        ("trk", f"{u}.35", [(-1.5, 5.375), (-1.5, 8.2)], 0.15, "L3"),
        ("trk", f"{u}.35", [(-1.5, 8.2), (-2.15, 8.85), (-12.85, 8.85), (-14.95, 6.75), (-14.95, 6.6)], 0.2, "L3"),
        ("trk", f"{u}.35", [(-14.95, 6.6), (-16.35, 5.2)], 0.2, "B"),
        ("trk", f"{u}.35", [(-16.35, 5.2), (-16.9, 4.65), (-16.9, -1.065), (-20.185, -4.35)], 0.2, "L3"),
        ("trk", f"{u}.35", [(-20.185, -4.35), (-21.035, -4.35)], 0.2),
        ("via", f"{u}.35", (-14.95, 6.6)), ("via", f"{u}.35", (-16.35, 5.2)), ("via", f"{u}.35", (-20.185, -4.35)),
    ]


def rtc_int(u):
    """RTC_INT from the MCU's pin 36 (frame of u at rotation 0) to the RTC's pull-up R5, 44 mm west, drawn whole for the
    placement of the two parts on this board and laid late like SPI0 (tiles copper_late=). The line stays on B.Cu from
    its escape via to a via beside R5: north-west under the package between the vias of the supply pins, north under
    the west pad row, west through the gap north of PAYLOAD_BATT's end at (150.3, 152.0) as the southmost line there,
    south between that trunk and the ground vias at x 148.5, then south-west and west along y 160.975. It takes the
    place against PAYLOAD_BATT, so every other line through the gap passes north and west of it, and it lays no via between
    BM and PAYLOAD_BATT, though its diagonal covers the via site at (146.0 to 146.7, 156.7 to 157.6) and half of the
    one at (146.0, 158.4) (review A3, R2). It runs beside PAYLOAD_BATT for 6.2 mm within 0.30 mm (least gap 0.205 mm).
    No via stands near the crystals; B.Cu passes 1.29 mm under the LSE load capacitor C91 (not C92; Y3's courtyard is
    0.51 mm away) with both ground planes and the L5 pour between. Its 24 mm run on y 160.975 leaves 9 north-south
    B.Cu lanes across y 161 west of the wall, where there were 51. Vias pad to pad: 2 (buses.py: 4). A slow line: the RV-3032 pulls it
    low on an alarm and holds it until the flag is cleared."""
    return [
        ("trk", f"{u}.36", [(-1, 4.375), (-1, 2.625), (-8.45, -4.825), (-8.45, -6.2)], 0.15, "B"),
        ("trk", f"{u}.36", [(-8.45, -6.2), (-8.45, -8.925), (-9.35, -9.825), (-12.35, -9.825), (-13.15, -9.025), (-13.15, -6.225), (-19.6, 0.225), (-43.75, 0.225)], 0.2, "B"),
        ("trk", f"{u}.36", [(-43.75, 0.225), (-43.75, 1.05), (-44.1, 1.4), (-44.1, 1.75)], 0.2),
        ("via", f"{u}.36", (-43.75, 0.225)),
    ]


def watchdog_tlv1704(u, ser7=None, ser10=None, keep=()):
    """External watchdog on a TLV1704 in TSSOP-14 (TLV170x 11.1-11.2 p15: input networks at the pins, short leads), drawn
    whole: every part of the sheet at a fixed place and every net of the tile as locked copper. The arrangement follows
    the flown V5e board (FC_V5e_Production_Rev1), compacted for 0402 parts. Frame: the package at rotation 0, pins 1-7
    down the west side (1 OUT B, 2 OUT A, 3 V+, 4 A-, 5 A+, 6 B-, 7 B+), pins 8-14 up the east side (8 C- the timer,
    9 C+, 10 D-, 11 D+, 12 GND, 13 OUT D the reset, 14 OUT C on the D+ node).
    West of the package: the divider taps R19 / R20 on pins 5 and 6, the pulse detector R28 / R22 / C20 on pin 4, and at
    pin 7 the place of a series resistor with R30 and C21 on its far side. East of the package: R31 and the timer
    capacitors at pin 8, R32 at pin 9, at pin 10 the place of a series resistor with C24, R17 and R18 on its far side.
    ser7, ser10: the two 1 k series resistors (input clamp current limit, hub-core-evidence/routing/watchdog/c24/NOTE.md),
    pad 2 on the pin, pad 1 on the capacitor node. Not fitted (None, as flown): the place stays free (a keep box) and
    a straight track joins the two pad positions, so fitting one later moves nothing else.
    Under the package: both outputs leave on lanes to the south end (R29, R31), the timer and C+ on lanes to the north
    end (R35, R33, R34), pin 11 joins pin 14, V+ drops to the L5 pour on a via at its pin.
    Two links are on L3, both low impedance: B- from a via at pin 6 to R18 (a ladder tap; the flown V5e hops this net
    too), and V+ from the via at pin 3 to R36, which stands over the +3V3 pour. The timer node leaves on a via between
    R31 and the timer capacitors, the reset output on a via beside C24, WDT_WDI at R21 / C20. No bypass capacitor
    (owner decision 2026-11-22).
    High-impedance nodes (tiles.py hiz=): 0.3 mm or more to every other net but GND along their tracks, 0.5 mm or more
    from V+ and BM at their pads; tile_rule_check.py measures both."""
    P = f"{u}."
    n7, n10 = (f"{ser7}.1" if ser7 else P + "7"), (f"{ser10}.1" if ser10 else P + "10")      # the capacitor nodes
    steps = [
        ("C24", n10, dict(at=dict(rel=u, pose=(4.875, -1.475, 270)), gnd=P + "12", max=1.4 if ser10 else 2.6, rule="C24 on its node at pin 10, behind the series resistor when one is fitted (V5e: at the pin)")),      # 1.27 mm
        ("C21", n7, dict(at=dict(rel=u, pose=(-6.13, 4.6, 270)), gnd=P + "12", max=3.5 if ser7 else 4.9, rule="C21 on its node at pin 7, behind the series resistor when one is fitted")),      # 3.33 mm
        ("R30", n7, dict(at=dict(rel=u, pose=(-4.35, 3.35, 180)))),      # 1.28 mm
        ("R29", P + "2", dict(at=dict(rel=u, pose=(-0.4, 4.32, 270)))),      # 5.39 mm
        ("R19", P + "6", dict(at=dict(rel=u, pose=(-4.79, 1.2, 180)), max=1.6, rule="input networks at the input pins, short leads (TLV170x 11.1 p15)")),      # 1.42 mm
        ("R20", P + "5", dict(at=dict(rel=u, pose=(-6.34, -0.01, 90)))),      # 3.48 mm
        ("R28", P + "4", dict(at=dict(rel=u, pose=(-4.79, -0.45, 0)), max=1.6, rule="input resistor at the pin (p15)")),      # 1.49 mm
        ("R22", "R28.1", dict(at=dict(rel=u, pose=(-4.8, -2.1, 90)))),      # 1.24 mm
        ("C20", "R28.1", dict(at=dict(rel=u, pose=(-6.13, -3.075, 270)), max=2.2, rule="DC-block capacitor at the R28 / R22 node, as on V5e")),      # 2.03 mm
        ("R21", "C20.1", dict(at=dict(rel=u, pose=(-0.4, -4.4, 90)))),      # 5.73 mm
        ("D6", "R21.2", dict(at=dict(rel=u, pose=(-0.4, -6.9, 270)))),      # 1.20 mm
        ("C22", P + "8", dict(at=dict(rel=u, pose=(4.95, 3.575, 180)), gnd=P + "12", max=2.2, rule="timer capacitor at pin 8, as on V5e")),      # 2.09 mm
        ("C23", P + "8", dict(at=dict(rel=u, pose=(4.95, 5.175, 180)), gnd=P + "12", max=3.6, rule="timer capacitor at pin 8, as on V5e")),      # 3.48 mm
        ("R31", P + "8", dict(at=dict(rel=u, pose=(1.85, 4.35, 90)), max=2.0, rule="timer discharge resistor at pin 8, as on V5e")),      # 1.87 mm
        ("R32", P + "9", dict(at=dict(rel=u, pose=(4.79, 1.5, 0)), max=1.6, rule="C+ threshold resistor at pin 9")),      # 1.43 mm
        ("R17", n10, dict(at=dict(rel=u, pose=(6.35, 1.6, 90)))),      # 1.20 mm
        ("R16", "R17.1", dict(at=dict(rel=u, pose=(7.95, 2.85, 180)))),      # 1.32 mm
        ("R18", n10, dict(at=dict(rel=u, pose=(7.9, 1.15, 0)))),      # 2.19 mm
        ("R34", P + "9", dict(at=dict(rel=u, pose=(1.86, -3.4, 0)), max=5.1, rule="C+ feedback resistor: beyond the package end, on the lane under it")),      # 4.94 mm
        ("R35", P + "11", dict(at=dict(rel=u, pose=(1.86, -4.6, 180)), max=4.8, rule="4.7 M timer charge resistor on the D+ node")),      # 4.63 mm
        ("R36", P + "11", dict(at=dict(rel=u, pose=(5.4, -5.9, 90)))),      # 5.96 mm
        ("D7", P + "11", dict(at=dict(rel=u, pose=(3.9, -5.3, 90)), max=4.5, rule="D7 on the D+ node")),      # 4.37 mm
        ("R33", "D7.2", dict(at=dict(rel=u, pose=(1.86, -5.8, 180)))),      # 1.63 mm
    ]
    if ser7:
        steps.insert(0, (ser7, P + "7", dict(at=dict(rel=u, pose=(-4.79, 2.15, 0)), max=1.6, rule="series resistor at pin 7, between the C21 node and the pin: input clamp current limit (SBOS589D 7.1)")))
    if ser10:
        steps.insert(0, (ser10, P + "10", dict(at=dict(rel=u, pose=(4.79, 0.5, 180)), max=1.6, rule="series resistor at pin 10, between the C24 node and the pin: input clamp current limit (SBOS589D 7.1)")))
#NODE7
    copper = [
        ("trk", P + "7", [(-3.5, 2.0), (-3.65, 2.15), (-4.28, 2.15)], 0.2),
        ("trk", "C21.2@" + u, [(-4.86, 3.35), (-4.86, 3.95), (-4.66, 4.15), (-1.45, 4.15), (-0.7, 4.9)], 0.2),
        ("trk", "C21.2@" + u, [(-5.85, 5.2), (-5.3, 4.65), (-5.3, 3.79), (-4.86, 3.35)], 0.2),
        ("trk", P + "10", [(3.5, 0.65), (3.65, 0.5), (4.28, 0.5)], 0.2),
        ("trk", "C24.2@" + u, [(5.3, 0.5), (5.3, 0.1), (5.05, -0.15), (5.05, -0.4)], 0.2),
        ("trk", "C24.2@" + u, [(5.3, 0.5), (5.75, 0.5), (6.15, 0.9), (6.15, 1.05)], 0.2),
        ("trk", "R16.2@" + u, [(5.3, 1.5), (5.85, 2.05), (6.15, 2.05)], 0.2),
        ("trk", "C20.2@" + u, [(-4.85, -1.6), (-5.25, -2.0), (-5.85, -2.0)], 0.2),
        ("trk", P + "3", [(-2.35, -0.65), (-1.6, -0.65)], 0.25),
        ("via", P + "3", (-1.6, -0.65)),
        ("trk", P + "6", [(-2.35, 1.3), (-1.6, 1.3)], 0.2),
        ("via", P + "6", (-1.6, 1.3)),
        ("trk", P + "2", [(-2.25, -1.3), (-1.35, -1.3), (-1.0, -0.95), (-1.0, 2.6), (-0.5, 3.1), (-0.5, 3.5)], 0.2),
        ("trk", P + "1", [(-2.25, -1.95), (-0.95, -1.95), (-0.6, -1.6), (-0.6, 2.1), (-0.05, 2.65), (0.4, 2.65), (0.75, 3.0), (0.75, 4.9), (1.025, 5.175), (1.65, 5.175)], 0.2),
        ("trk", P + "8", [(2.25, 1.95), (0.95, 1.95), (0.65, 1.65), (0.65, -5.4), (1.05, -5.8), (1.25, -5.8)], 0.2),
        ("trk", P + "8", [(0.65, -4.6), (1.25, -4.6)], 0.2),
        ("trk", P + "9", [(2.25, 1.3), (1.45, 1.3), (1.15, 1.0), (1.15, -3.0), (1.35, -3.2), (1.35, -3.4)], 0.2),
        ("trk", P + "14", [(2.25, -0.0), (1.95, -0.0), (1.65, -0.3), (1.65, -1.65), (1.95, -1.95), (2.25, -1.95)], 0.2),
        ("via", P + "12", (3.9, -0.65)),
        ("trk", P + "12", [(3.45, -0.65), (3.9, -0.65)], 0.25),
        ("via", P + "6", (9.55, 1.15)),
        ("trk", P + "6", [(8.41, 1.15), (9.55, 1.15)], 0.2),
        ("trk", P + "6", [(-1.6, 1.3), (9.4, 1.3), (9.55, 1.15)], 0.2, "L3"),
        ("trk", P + "3", [(-3.84, 3.35), (-1.4, 3.35)], 0.25),
        ("via", P + "3", (-1.4, 3.35)),
        ("trk", P + "3", [(8.46, 2.85), (9.55, 2.85)], 0.25),
        ("via", P + "3", (9.55, 2.85)),
        ("trk", P + "3", [(5.4, -6.41), (6.25, -6.41)], 0.25),
        ("via", P + "3", (6.25, -6.41)),
        ("trk", P + "3", [(-1.6, -0.65), (0.49, -0.65), (6.25, -6.41)], 0.3, "L3"),
        ("trk", P + "13", [(3.45, -1.3), (3.8, -1.3), (4.0, -1.5), (4.0, -3.0), (4.25, -3.25)], 0.2),
        ("via", P + "13", (4.25, -3.25)),
        ("via", P + "8", (3.05, 4.35)),
        ("via", P + "12", (-6.34, -1.25)),
        ("trk", P + "12", [(-6.34, -0.52), (-6.34, -1.25)], 0.25),
        ("via", P + "12", (-5.05, -3.4)),
        ("trk", P + "12", [(-4.8, -2.61), (-4.8, -3.15), (-5.05, -3.4)], 0.25),
        ("via", P + "12", (-5.95, 2.85)),
        ("trk", P + "12", [(-5.95, 3.825), (-5.95, 2.85)], 0.25),
        ("via", P + "12", (6.0, 4.375)),
        ("trk", P + "12", [(6.0, 5.175), (6.0, 3.575)], 0.25),
        ("via", P + "12", (5.4, -3.05)),
        ("trk", P + "12", [(5.15, -2.25), (5.15, -2.8), (5.4, -3.05)], 0.25),
        ("via", P + "12", (0.45, -7.7)),
        ("trk", P + "12", [(-0.4, -7.688), (0.45, -7.688)], 0.25),
        ("trk", P + "4", [(-4.05, -0.15), (-3.55, -0.15)], 0.2),
        ("trk", P + "5", [(-5.55, 0.9), (-5.9, 0.9), (-6.05, 0.75)], 0.2),
        ("trk", P + "5", [(-5.05, 0.9), (-4.7, 0.55), (-3.55, 0.55)], 0.2),
        ("trk", P + "6", [(-4.05, 1.4), (-3.55, 1.4)], 0.2),
        ("trk", "C20.2@" + u, [(-5.1, -0.75), (-5.1, -1.35)], 0.2),
        ("trk", "C24.2@" + u, [(6.65, 1.35), (7.15, 1.35)], 0.2),
        ("trk", "R16.2@" + u, [(6.65, 2.35), (7.0, 2.35), (7.2, 2.55)], 0.2),
        ("trk", "D7.2@" + u, [(2.6, -6.05), (3.7, -6.05)], 0.2),
        ("trk", P + "9", [(4.05, 1.45), (3.55, 1.45)], 0.2),
        ("trk", P + "14", [(2.15, -3.7), (2.15, -4.3)], 0.2),
        ("trk", P + "14", [(2.15, -3.1), (2.15, -2.1)], 0.2),
        ("trk", P + "14", [(2.6, -4.3), (3.7, -4.3)], 0.2),
        ("trk", P + "14", [(4.1, -4.5), (4.75, -5.15), (5.1, -5.15)], 0.2),
        ("trk", P + "8", [(2.3, 3.9), (2.75, 4.35)], 0.2),
        ("trk", P + "8", [(3.3, 4.2), (3.5, 4.0), (3.75, 4.0)], 0.2),
        ("trk", P + "8", [(3.3, 4.5), (3.5, 4.5), (3.75, 4.75)], 0.2),
        ("trk", P + "8", [(2.15, 3.15), (2.15, 2.1)], 0.2),
        ("trk", "D6.2@" + u, [(-0.7, -5.15), (-0.7, -5.7)], 0.2),
        ("trk", "C20.1@" + u, [(-5.7, -4.0), (-0.7, -4.0)], 0.2),
    ]
    # ground guard on the margin beyond the timer capacitors, between them and the pack stage's BM and cell lanes; its
    # foot toward the fuses stands where the ground pad of C23 stood before the tile was drawn (the BM run was laid against it)
    copper += [("zone", P + "12", [(-0.3, 7.5), (-0.3, 6.2), (4.25, 6.2), (4.25, 7.2), (0.65, 7.2), (0.65, 7.5)]), ("via", P + "12", (3.55, 6.7))]
    # The timer node's two legs off the tile, on L3 between the ground planes, 0.3 mm or more from every other net but
    # ground: from its via beside R31 north to the debug header (J16 pin 9), passing between the tile's B- via and the
    # VBUSP via, round the east end of DEPLOY1's L3 run and up between J16 pins 10 and 12; and west under the fuses'
    # margin to the disable jumper (J4 pin 1). Drawn for the board's placement of J16 and J4: the points are in U1's
    # frame, and a tile that moves takes them along (route_recipes.py then reports the ends that miss their pads).
    copper += [("trk", P + "8", [(3.05, 4.35), (1.85, 4.35), (-0.2, 2.3), (-2.85, 2.3), (-5.35, -0.2), (-7.65, -0.2), (-8.3, 0.45), (-10.75, 0.45), (-11.25, 0.95)], 0.2, "L3"),
               ("trk", P + "8", [(3.05, 4.35), (1.85, 5.55), (0.25, 5.55), (-0.25, 6.05), (-0.25, 10.3), (-1.45, 11.5), (-1.45, 13), (0.25, 14.7), (0.25, 16.5), (-2.75, 19.5), (-5.05, 19.5), (-6.75, 21.2)], 0.2, "L3")]
    keep = list(keep)
    if ser7:          # pad 1 to the node at R30
        copper.append(("trk", f"{ser7}.1@{u}", [(-5.3, 2.15), (-5.3, 2.91), (-4.86, 3.35)], 0.2))
    else:             # the resistor's place: its courtyard kept free, the pad 2 position joined to the node in one run
        copper.append(("trk", P + "7", [(-4.28, 2.15), (-5.0, 2.15), (-5.3, 2.45), (-5.3, 2.91), (-4.86, 3.35)], 0.2))
        keep.append((u, (-5.77, 1.63, -3.81, 2.67)))
    if not ser10:     # pad 2 to pad 1, straight
        copper.append(("trk", P + "10", [(4.28, 0.5), (5.3, 0.5)], 0.2))
        keep.append((u, (3.81, -0.02, 5.77, 1.02)))
    return steps, copper, keep
