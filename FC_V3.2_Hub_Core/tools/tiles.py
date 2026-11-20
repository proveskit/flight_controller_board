"""Subsystem tile definitions for the V3.2 hub core: which parts form each subsystem, and the manufacturer
placement rules each tile follows. gen_tiles.py turns this into tiles/<name>.json (local coordinates);
tile_place.py tiles them onto the board. No part coordinate is written here: the only board numbers are the
floor-plan zones (ZONE) a few tiles are held to.

Per tile:
  subsystem  group name (one colour on the subsystem map)
  anchor     first part, at the tile origin, rotation 0. With fixed=True the anchor is a part the card-edge
             placer has already fixed (module, USB-C) and the tile follows it.
  steps      ordered (ref, target, options): the part's pad that shares a net with `target` ("U10.13" = pin 13
             of U10) is pulled to that pin. Options: gnd="U10.9" pulls the part's GND pad to that pin (the
             return side of a loop); away=[("3v3SW", 4.0)] keeps the part at least 4 mm from every pad on that
             net; w=weight; rule=the manufacturer rule this step implements.
  rest       further members, placed after the steps by netlist pull alone (every pad to the nearest pad of
             the same net already in the tile; local nets pull hardest).
  source     the manufacturer layout the tile was checked against (key into datasheets/rules.json, pages).
  region     allowed board area for the tile, mm from the board's north-west corner (x0, y0, x1, y1).
  kind       "switcher" (kept away from the RF feeds, the crystals and the magnetometer), "sensitive", or None.
  halo       extra clearance in mm around the anchor for pin escape.
  maxsize    (w, h) the tile outline may not outgrow, so it fits its zone.
  copper     locked reference copper in a part's own frame, and keep, the boxes it needs free (recipes.py).
             A step with at= is a part of that reference layout: its position is fixed, not solved.
  over       cell (BT11..BT14) the tile must sit over.
"""

# The rules cite datasheets/rules.json. "text" marks a datasheet that could not be downloaded: the rule is
# the datasheet's layout text as generally published, without a page number.
# Floor-plan zones, mm from the board's north-west corner: the free areas the fixed items leave on the top side.
# A: north-west, between J11 and the J16 valley header. B: north centre, above the module's VCC end.
# C: the east half. D1: south-west below the module. D2: south centre, below and just east of the module.
# SW: everything below the module, by the B- tabs. SE: the south-east, by the C13P/C14P (+) tabs.
# RTC: east of the BT1 coin cell holder on the west edge, so the backup line stays short.
# FE, FN, FW, FS: the band behind the east, north, west and south face connectors, for that face's switch.
ZONE = dict(A=(7.9, 12.9, 22.0, 36.6), B=(28.4, 12.9, 46.5, 38.0), C=(45.5, 12.9, 85.6, 78.0),
            D1=(13.5, 59.9, 30.0, 78.0), D2=(28.4, 59.9, 56.0, 78.0),
            SW=(0.6, 59.9, 56.0, 83.0), SE=(46.0, 55.0, 85.6, 83.0),
            RTC=(13.0, 58.0, 30.0, 77.4), FE=(62.0, 12.9, 90.4, 78.0), FN=(8.0, 0.6, 83.0, 32.0), FW=(0.6, 8.0, 30.0, 83.0), FS=(22.0, 60.0, 83.0, 90.4))
import recipes as R  # noqa: E402


def _recipe_tile(name, subsystem, anchor, recipe, steps, **more):
    """A tile built on a reference layout (recipes.py): the recipe's fixed parts first, then the tile's own steps."""
    r_steps, copper, keep = recipe
    return dict(name=name, subsystem=subsystem, anchor=anchor, steps=list(r_steps) + list(steps), rest=[], copper=copper, keep=keep, **more)


def _with_ina(tile, u, rs, cbyp):
    """Add the INA219 Kelvin layout (recipes.ina219_kelvin) to a tile whose steps already place the shunt rs."""
    st, cu, keep, pins = R.ina219_kelvin(u, rs, cbyp)
    tile["steps"] += st
    tile["copper"] = list(tile["copper"]) + cu + [(kind, f"{u}.{pin}@{rs}") + tuple(rest) for pin, kind, *rest in pins]
    tile["keep"] = list(tile["keep"]) + keep
    return tile


def _efuse_tile(name, units, copper=(), keep=()):
    """A load-switch tile from the TPS2595 reference layout (recipes.efuse): units = (IC, EN resistor, RILM, input
    capacitor, output capacitor or None, options). The first IC is the anchor; a later one sits at options pose=
    (x, y, rotation) in the anchor's frame."""
    steps, c, k = [], [], []
    for u, ren, rilm, cin, cout, o in units:
        o = dict(o)
        pose = o.pop("pose", None)
        if pose:
            steps.append((u, f"{units[0][0]}.5", dict(at=dict(rel=units[0][0], pose=pose), w=3,
                                                     rule="FIRE inputs on the ARM output: short ARM_RAIL power path (p34)")))
        s_, c_, k_ = R.efuse(u, ren, rilm, cin, cout, **o)
        steps += s_
        c += c_
        k += k_
    return dict(name=name, subsystem="Load switches", anchor=units[0][0], steps=steps, rest=[], copper=c + list(copper), keep=k + list(keep),
                source=[("tps2595", "TPS2595 SLVSE57C 11.1-11.2 p34-35, Figure 68")])


TILES = [
    dict(name="mcu", subsystem="MCU", anchor="U18", halo=0.4, region=ZONE["C"],
         source=[("stm32u575", "DS13737 5.1.6 p151, 5.3.8 p213-214, 5.3.16 p239"), ("an2867", "text"), ("an5373", "text")],
         steps=[
             # the two decoupling capacitors that share the crystal corner go down first, end-on to their pins,
             # so the crystals close up beside them instead of pushing them out
             ("C71", "U18.11", dict(gnd="U18.10", rule="100 nF per VDD/VSS pair at the pins (DS13737 p151)")),
             ("C2", "U18.6", dict(gnd="U18.10", rule="VBAT 100 nF at the pin")),
             ("Y2", "U18.12", dict(w=6, rule="HSE crystal as close as possible to OSC_IN/OSC_OUT (DS13737 p213)")),
             ("C89", "Y2.1", dict(w=6, rule="load capacitor at the crystal, short return to VSS (AN2867 text)")),
             ("C90", "Y2.3", dict(w=6, rule="load capacitor at the crystal")),
             ("Y3", "U18.8", dict(w=6, rule="LSE crystal as close as possible to OSC32 pins (DS13737 p214)")),
             ("C91", "Y3.1", dict(w=6, rule="LSE load capacitor at the crystal")),
             ("C92", "Y3.2", dict(w=6, rule="LSE load capacitor at the crystal")),
             ("C93", "U18.48", dict(gnd="U18.49", rule="VCAP capacitor at the pin (DS13737 p152)")),
             ("C72", "U18.28", dict(gnd="U18.27", rule="100 nF per VDD/VSS pair")),
             ("C73", "U18.50", dict(gnd="U18.49", rule="100 nF per VDD/VSS pair")),
             ("C74", "U18.75", dict(gnd="U18.74", rule="100 nF per VDD/VSS pair")),
             ("C76", "U18.100", dict(gnd="U18.99", rule="100 nF per VDD/VSS pair")),
             ("C77", "U18.22", dict(gnd="U18.19", rule="VDDA 100 nF at the pin (DS13737 p245)")),
             ("C95", "U18.21", dict(gnd="U18.20", rule="VDDA/VREF+ 1 uF beside the 100 nF (AN5373 text)")),
             ("C78", "U18.73", dict(gnd="U18.74", rule="VDDUSB 100 nF at the pin")),
             ("C94", "U18.14", dict(rule="NRST capacitor at the pin (DS13737 p239)")),
             ("R1", "U18.14", {}),
             ("C65", "U18.50", dict(w=1, rule="bulk capacitor on the VDD ring")),
             ("C75", "U18.100", dict(w=1, rule="bulk capacitor on the VDD ring")),
         ],
         rest=[],
         # supply pins: VBAT 6; VSS/VDD 10/11, 27/28, 49/50, 74/75 (+ VDDUSB 73), 99/100; VSSA/VREF- 19-20, VREF+/VDDA 21-22
         copper=R.lqfp100_supply("U18", [(6, 0), (10, -1), (11, 1), ("19-20", -1), ("21-22", 1), (27, -1), (28, 1), (49, -1), (50, 0),
                                         (74, -1), (75, 0), (99, -1), (100, 0)])[1]),   # the last pin of a side goes straight in:
         # a step toward the corner would meet the next side's pins; VDDUSB 73 is fed at its capacitor
    dict(name="mcu_aux", subsystem="MCU", anchor="Q12",
         source=[("-", "boot strap, I2C pull-ups, radio IO pull-downs and spare test pads: no manufacturer layout rule")],
         steps=[("R141", "Q12.1", {}), ("R142", "Q12.3", {})],
         rest=["R6", "R25", "R39", "R41", "R110", "R111", "TP44", "TP45", "TP46", "TP47"]),
    dict(name="psram", subsystem="Memory", anchor="U5", region=ZONE["C"],   # beside the MCU: OSPI lines stay short
         source=[("aps6404l", "APS6404L 14.3 p21 (text only, no layout figure)")],
         steps=[("C96", "U5.8", dict(gnd="U5.4", rule="1 uF low-ESR as close to VDD as possible (p21)")),
                ("C10", "U5.8", dict(gnd="U5.4", rule="optional 100 nF beside it (p21)")),
                ("R37", "U5.1", {})], rest=[]),
    dict(name="sdnand", subsystem="Memory", anchor="U2", region=ZONE["C"],   # beside the MCU: SDMMC lines stay short
         source=[("zdsd02g", "ZDSD02G pin table p4, land pattern p16 (no layout text)")],
         steps=[("C28", "U2.8", dict(gnd="U2.4", rule="decoupling at VDD/GND (generic SD NAND practice)")),
                ("R143", "U2.5", dict(rule="CMD/DAT pull-ups at the card")), ("R144", "U2.6", {}),
                ("R145", "U2.7", {}), ("R146", "U2.1", {}), ("R11", "U2.2", {})], rest=[]),
    dict(name="radio", subsystem="Radio", anchor="U13", fixed=True,
         source=[("lora1121f33", "LoRa1121F33 pin table p5, mechanical p6 (no layout guidance)"), ("lr1121", "LR1121 4.8 Fig 4-2 p28")],
         steps=[("C14", "U13.1", dict(gnd="U13.2", rule="bulk decoupling at VCC pin 1, TX up to 1.2 A (p4-5)")),
                ("C11", "U13.1", dict(gnd="U13.2", rule="bulk decoupling at VCC pin 1")),
                ("R13", "U13.13", {}), ("R97", "U13.17", {})], rest=[]),
    _recipe_tile("buck3v3", "3V3 buck", "U10", R.buck_tps54225("U10", "C1", "C27", "L4", "C15", "C16", "C37", "R40", "R38", "R43"), [
        ("C36", "U10.4", dict(gnd="U10.5", away=[("3v3SW", 4.0)], rule="SS capacitor away from switching parts (p15 item 3)")),
        ("R124", "U10.7", dict(away=[("3v3SW", 3.0)], rule="EN parts away from switching parts (p15 item 3)")),
        ("C19", "C1.1", dict(w=1.5, rule="bulk input capacitor behind the ceramic")),
    ], kind="switcher", region=ZONE["D2"], maxsize=(17.8, 16.6),
        source=[("tps54225", "TPS54225 Layout Considerations and Figure 15, p15; bootstrap p14")]),
    _recipe_tile("buck5v", "5 V RF buck", "U12",
                 R.buck_lt8610("U12", "C3", "C5", "L5", "C8", "C4", "C25", "R42", "C6", "R23", "R63", "C12"), [],
                 kind="switcher", region=ZONE["B"], ep_vias=6,   # Figure 4: thermal vias under the exposed pad (12 shown)
                 source=[("lt8610ab", "LT8610A/AB Rev C: PCB Layout p19-20, Figure 4 p20; pins p12 (GND 8 + EP 17, SW 9-11, BST 12)")]),
    _with_ina(_recipe_tile("charger", "Solar charger", "U37",
                 R.charger_bq25798("U37", "C99", "C106", "C97", "C103", "C104", "R157", "C113", "R154", ["C100", "C101", "C102"],
                                   ["C107", "C108", "C109", "C110", "C111"], "L1", "C105", ["C42", "C112"], "R160", ["C40", "C98"]), [
        ("D19", "C40.1", dict(w=2, rule="input TVS at the VBUS capacitors")),
        # item 7: BATP and TS away from SW1/SW2
        ("R158", "U37.16", dict(away=[("SW1", 4.0), ("SW2", 4.0)], rule="TS divider away from the switch nodes (p139 item 7)")),
        ("R159", "U37.16", dict(away=[("SW1", 4.0), ("SW2", 4.0)])),
        ("R155", "U37.17", dict(away=[("SW1", 4.0), ("SW2", 4.0)])), ("R156", "U37.17", dict(away=[("SW1", 4.0), ("SW2", 4.0)])),
        ("R153", "U37.21", {}), ("R70", "U37.1", {}),
        ("R108", "U37.2", dict(w=3, rule="solar shunt in line ahead of the charger input")),
    ], kind="switcher", region=(40.0, 24.0, 72.0, 54.0),   # north of the battery sense / inhibit zone SE
        source=[("bq25798", "BQ25798 SLUSDV2C 8.4.1 Layout Guidelines p139, Figure 8-21 p140, Table 5-1 p4-6"), ("ina219", "INA219 11.1 p27")]),
                 "U8", "R108", "C29"),
    dict(name="protector", subsystem="Battery protector", anchor="U31", netw={"B-": 1.0}, region=ZONE["SW"],
         source=[("r5460", "R5460 technical notes p18 (no layout figure)")],
         steps=[
             ("C81", "U31.5", dict(rule="VDD filter R1/C1 at the IC (R5460 p18)")), ("R130", "U31.5", {}),
             ("C82", "U31.4", dict(rule="VC filter R2/C2 at the IC (p18)")), ("R131", "U31.4", {}),
             ("C83", "U31.3", dict(rule="C3 at the IC (p18)")), ("R132", "U31.3", {}),
             ("Q5", "U31.1", dict(w=3, rule="discharge FET gate short; B- source beside the IC VSS")),
             ("Q6", "Q5.5", dict(w=3, rule="back-to-back FETs drain to drain, shortest high-current path")),
             ("C84", "Q6.1", {}),
         ], rest=[]),
    dict(name="inh_ls", subsystem="Inhibits", anchor="Q41", region=ZONE["SW"],
         source=[("-", "no manufacturer layout; low-side inhibit FETs in line after the protector FETs")],
         steps=[("Q3", "Q41.1", dict(w=4, rule="series FETs abut source to source")), ("R136", "Q41.4", {})], rest=[]),
    dict(name="fuse_n", subsystem="Battery protector", anchor="F1",
         source=[("-", "no manufacturer layout; cell fuses between the + tabs and the series link")],
         steps=[("F2", "F1.2", dict(w=2))], rest=[]),
    dict(name="battsense", subsystem="Battery protector", anchor="F5", netw={"PACK_RAW": 1.0}, region=ZONE["SE"],
         source=[("ina219", "INA219 11.1-11.2 Fig 30 p27")],
         steps=[
             ("F3", "F5.1", dict(w=2)), ("F4", "F5.1", dict(w=2)),
             ("R109", "F5.2", dict(w=3, rule="battery shunt in line after the pack fuse")),
             ("U16", "R109.1", dict(w=4, rule="INA219 next to its shunt, Kelvin pair to IN+/IN- (INA219 p27)")),
             ("C30", "U16.4", dict(gnd="U16.3", rule="bypass capacitor as close as possible to VS/GND (INA219 p27)")),
             ("R133", "F5.2", {}),
             ("D20", "R133.2", {}), ("R161", "D20.2", {}),   # inhibit gate bias OR (battery / panel)
         ], rest=["D21"]),
    dict(name="inh_batt", subsystem="Inhibits", anchor="Q1", netw={"PACK-": 0.5}, region=(40.0, 40.0, 88.0, 88.0),
         source=[("-", "no manufacturer layout; shortest series path Q1-Q2-Q37-Q38, drivers at the gates")],
         steps=[
             ("Q2", "Q1.5", dict(w=4, rule="series FETs abut drain to drain / source to source")),
             ("Q37", "Q2.1", dict(w=4)), ("Q38", "Q37.5", dict(w=4)),
             ("R137", "Q1.4", {}), ("R138", "Q2.4", {}), ("R147", "Q37.4", {}), ("R148", "Q38.4", {}),
             ("Q7", "Q1.4", {}), ("Q8", "Q2.4", {}), ("Q42", "Q37.4", {}), ("Q43", "Q38.4", {}),
             ("R134", "Q7.1", {}), ("R135", "Q42.1", {}),
         ], rest=[]),
    dict(name="inh_solar", subsystem="Inhibits", anchor="Q4", netw={"PACK-": 0.5},
         source=[("-", "no manufacturer layout; shortest series path Q4-Q39-Q40, gate clamps at the gates")],
         steps=[
             ("Q39", "Q4.5", dict(w=4, rule="series FETs abut")), ("Q40", "Q39.5", dict(w=4)),
             ("D16", "Q4.4", dict(rule="gate clamp zener at the gate")), ("R139", "Q4.4", {}),
             ("D17", "Q39.4", {}), ("R149", "Q39.4", {}), ("D18", "Q40.4", {}), ("R150", "Q40.4", {}),
             ("R140", "Q4.4", {}), ("R151", "Q39.4", {}), ("R152", "Q40.4", {}),
             ("Q9", "R140.2", {}), ("Q10", "R151.2", {}), ("Q11", "R152.2", {}),
         ], rest=[]),
    _efuse_tile("deploy", [("U45", "R181", "R169", "C122", None, dict(hi=True)),      # ARM, then FIRE1 / FIRE2 on ARM_RAIL
                           ("U46", "R182", "R170", "C123", "C134", dict(feed="rail", pose=(7.3, 0.0, 0))),
                           ("U47", "R183", "R171", "C124", "C135", dict(feed="rail", pose=(7.3, 4.5, 0)))],
                copper=[   # ARM_RAIL: U45 OUT to both FIRE input capacitors on F.Cu; the trunk walls off the FIRE EN
                           # pins on the west, so each gets its via beside the EN resistor
                    ("trk", "U45.5", [(0.95, 0.75), (1.4, 0.75), (1.65, 1.0)], 0.25),
                    ("trk", "U45.5", [(1.65, 1.0), (3.0, 1.0)], 0.8),          # 0.8 mm, forking at 135 degrees (review B4)
                    ("trk", "U45.5", [(3.0, 1.0), (3.46, 0.54), (5.2, 0.54)], 0.8),
                    ("trk", "U45.5", [(3.0, 1.0), (3.55, 1.55), (3.55, 4.58), (4.01, 5.04), (5.2, 5.04)], 0.8),
                    ("trk", "U46.2", [(-2.1, -0.42), (-2.8, -0.42)], 0.2), ("via", "U46.2", (-2.8, -0.42)),
                    ("trk", "U47.2", [(-2.1, -0.42), (-2.8, -0.42)], 0.2), ("via", "U47.2", (-2.8, -0.42))],
                keep=[("U45", (2.5, -0.9, 4.8, 5.4))]),
    _efuse_tile("heater", [("U48", "R184", "R172", "C125", "C137", dict(hi=True))]),
    _recipe_tile("paybatt", "Load switches", "U49", R.efuse_rpw("U49", "R185", "R173", "C126", "C136"), [],
                 source=[("tps25947", "TPS25947 SLVSFC9C 8.4.1-8.4.2 p62-63, Figure 8-22, land pattern p73")]),
    dict(name="ilmadc", subsystem="Load switches", anchor="U50", kind="sensitive",
         source=[("ads7128", "ADS7128 SBAS868A 11.1-11.2 p78")],
         steps=[
             ("C138", "U50.7", dict(gnd="U50.9", w=5, rule="1 uF in close proximity to AVDD, the reference, no via between (p78)")),
             ("C139", "U50.10", dict(gnd="U50.9", w=5, rule="1 uF in close proximity to DVDD (p78)")),
             ("C140", "U50.8", dict(gnd="U50.9", w=4, tol=2.5, rule="1 uF at DECAP (pin table p4)")),   # no distance given
             ("R186", "U50.10", dict(w=1)),   # ~{EFUSE_FLT} pull-up, +3V3 side
         ], rest=[]),
    dict(name="watchdog", subsystem="Watchdog", anchor="U1",
         source=[("tlv1704", "TLV170x 11.1-11.2 Fig 22 p15")],
         steps=[
             ("R30", "U1.7", dict(rule="input networks at the input pins, short leads (p15)")), ("R29", "U1.7", {}), ("C21", "U1.7", {}),
             ("R18", "U1.6", {}), ("R19", "U1.5", {}), ("R20", "U1.5", {}),
             ("R17", "U1.10", {}), ("C24", "U1.10", {}), ("R16", "R17.1", {}),
             ("R34", "U1.9", {}), ("R32", "U1.9", {}), ("R36", "U1.11", {}), ("R35", "U1.11", {}), ("D7", "U1.11", {}),
             ("R33", "D7.2", {}), ("R31", "U1.1", {}), ("C22", "U1.8", {}), ("C23", "U1.8", {}),
             ("R28", "U1.4", {}), ("R22", "R28.1", {}), ("C20", "R28.1", {}), ("R21", "C20.1", {}), ("D6", "R21.2", {}),
         ], rest=[]),
    dict(name="i2cmux", subsystem="I2C mux", anchor="U3",
         source=[("tca9548a", "TCA9548A 8.4.1 p24, 8.4.2 Fig 8-8 p25")],
         steps=[("C43", "U3.24", dict(gnd="U3.12", rule="bypass capacitor at VCC (p24)")),
                ("R15", "U3.3", {}), ("R88", "U3.13", dict(rule="pull-ups beside their channel pair (Fig 8-8 p25)")),
                ("R89", "U3.14", {}), ("R106", "U3.19", {}), ("R105", "U3.20", {})], rest=[]),
    dict(name="imu", subsystem="IMU + magnetometer", anchor="U7", kind="sensitive",
         source=[("lsm6dso", "LSM6DSO 7.1 p35, 4.6.2 p16")],
         steps=[("C35", "U7.8", dict(gnd="U7.7", rule="100 nF as near as possible to Vdd (p35)")),
                ("C34", "U7.5", dict(gnd="U7.6", rule="100 nF as near as possible to Vdd_IO (p35)"))], rest=[]),
    dict(name="mag", subsystem="IMU + magnetometer", anchor="U15", kind="sensitive", region=(80.0, 7.5, 90.6, 31.0),
         source=[("mmc5983ma", "MMC5983MA rev A: application p10, pin descriptions p11, land pattern p20")],
         steps=[("C31", "U15.10", dict(gnd="U15.9", w=6, rule="10 uF low-ESR capacitor in close proximity to CAP (p11)")),
                ("C32", "U15.2", dict(gnd="U15.11", rule="1 uF at VDD (application circuit p10)")),
                ("R107", "U15.4", {})], rest=[]),
    dict(name="rtc", subsystem="RTC", anchor="IC3", kind="sensitive", region=ZONE["RTC"],
         source=[("rv3032c7", "RV-3032-C7 application manual rev 1.3: pin description p10, backup switchover p58")],
         steps=[("C18", "IC3.6", dict(gnd="IC3.5", rule="100 nF at VDD/VSS")),
                ("R64", "IC3.1", dict(rule="VBACKUP series resistor at the pin, short line to BT1 (p10)")),
                ("C114", "IC3.1", dict(gnd="IC3.5", rule="100 nF on the VBACKUP pin side of the series resistor (application figure p141)")),
                ("R5", "IC3.3", {}), ("R14", "IC3.4", dict(rule="EVI must not float: pull-up at the pin (p10)")),
                ], rest=[]),
    dict(name="coin", subsystem="RTC", anchor="BT1", fixed=True,
         source=[("my1220", "MY-1220-03 drawing MY-CP-0210 sheet 1: cell slides in at the curved end, stop flange at the chamfered end")],
         steps=[("C26", "BT1.1", {})], rest=[]),
    dict(name="usb", subsystem="USB-C", anchor="J12", fixed=True,
         source=[("usb_c", "TI SLLA414A 4.2 p12, 4.14 p22; Type-C Rd rule (spec text); ST USBLC6-2 layout")],
         steps=[("U36", "J12.A6", dict(w=8, rule="ESD array first on the pair, right at the receptacle, before the series resistors; short GND pin to vias (ST USBLC6-2 datasheet, PCB layout)")),
                ("R26", "J12.A5", dict(w=5, rule="separate 5.1k Rd on CC1 and CC2 at the receptacle (Type-C spec text)")),
                ("R27", "J12.B5", dict(w=5, rule="Rd at the receptacle")),
                ("R8", "U36.6", dict(rule="series resistors after the ESD array on the pair, no stubs")), ("R7", "U36.4", {}),
                ("D15", "J12.A4", dict(w=2, rule="VBUS diode at the receptacle"))], rest=[]),
    dict(name="ui", subsystem="Buttons + LEDs", anchor="SW2",
         source=[("-", "no manufacturer layout")],
         steps=[("SW1", "SW2.B", dict(w=0.5)), ("D1", "SW1.B", dict(w=0.2)), ("R4", "D1.1", {}), ("D2", "D1.1", dict(w=0.2)),
                ("R3", "D2.1", {}), ("D3", "D2.1", dict(w=0.2)), ("R80", "D3.2", {})], rest=[]),
    dict(name="swd", subsystem="MCU", anchor="J22", source=[("-", "connector")], steps=[], rest=[]),
    dict(name="qwiic", subsystem="Load switches", anchor="J5", source=[("-", "connector")], steps=[], rest=[]),
]

# One tile per face switch: the TPS259570 reference layout plus the two I2C pull-ups of that face (they hang off the
# switched face rail).
_FACE = [("fsw0", "U38", "C115", "C127", "R162", "R174", "R44", "R62", "FE"), ("fsw1", "U39", "C116", "C128", "R163", "R175", "R45", "R61", "FN"),
         ("fsw2", "U40", "C117", "C129", "R164", "R176", "R53", "R60", "FW"), ("fsw3", "U41", "C118", "C130", "R165", "R177", "R56", "R59", "FS"),
         ("fsw4", "U42", "C119", "C131", "R166", "R178", "R57", "R58", "FN"), ("fsw5", "U43", "C120", "C132", "R167", "R179", "R72", "R73", "FE"),
         ("fswp", "U44", "C121", "C133", "R168", "R180", None, None, None)]
for _n, _u, _ci, _co, _rl, _re, _p1, _p2, _z in _FACE:
    _t = _efuse_tile(_n, [(_u, _re, _rl, _ci, _co, {})])
    if _p1:
        _t["steps"] += [(_p1, f"{_co}.1", dict(w=1)), (_p2, f"{_co}.1", dict(w=1))]
    if _z:
        _t["region"] = ZONE[_z]
    TILES.append(_t)

# Cell thermometers read the cell, not a neighbour's heat: each stays KEEP_T mm (centre to centre) from the VBUSP
# e-fuses, which carry up to about 2.2 A (0.15 W at 34 mOhm) for burns, the heater and the payload. tile_place.py
# scores it, tile_rule_check.py fails the build below it.
TEMP = ("U32", "U33", "U34", "U35")
HOT = ("U45", "U46", "U47", "U48", "U49")
KEEP_T = 15.0

# One tile per cell thermometer, each over its own cell (battery sheet note).
for _u, _c, _cell in (("U32", "C85", "BT11"), ("U33", "C86", "BT12"), ("U34", "C87", "BT13"), ("U35", "C88", "BT14")):
    TILES.append(dict(name=f"tmp_{_cell.lower()}", subsystem="Cell thermometers", anchor=_u, over=_cell,
                      source=[("tmp112", "TMP112 8.2.2 p28, 8.3.1 p29, Fig 8-5 p30")],
                      steps=[(_c, f"{_u}.5", dict(gnd=f"{_u}.2", rule="bypass capacitor at V+/GND; sensor over the heat source (p28-29)"))], rest=[]))

TILES.append(dict(name="ntc_bt11", subsystem="Solar charger", anchor="TH1", over="BT11",  # BT12 lies under the 5 V buck (Review 2 L3)
                  source=[("bq25798", "TS NTC on the battery (Table 5-1 p5 TS pin, Figure 8-1 p130)")], steps=[], rest=[]))

# Parts the card-edge placer fixes itself (edges, cradle, module, feeds, through-hole strips): not tile members.
FIXED = {"J40", "J41", "J42", "J43", "J1", "J2", "J6", "J9", "J11", "J13", "J21", "J24", "J8", "J29", "J30", "J15",
         "J12", "U13", "J16", "J18", "J3", "J4", "TP2", "TP5", "TP6", "TP8", "BT11", "BT12", "BT13", "BT14",
         "H1", "H2", "H3", "H4", "RF1", "RF2", "BT1"}

# Parts a person plugs, inserts or pulls by hand after assembly. ring: clear mm around the part's outline, so a
# plug, a latch, a shunt or fingers fit. mouth: the side the plug or cell goes in, as a unit vector in the
# footprint's own frame; that side must face the nearest board edge, within REACH mm of Edge.Cuts, with nothing
# between it and the edge. mouth "any" (vertical MMCX): the cable leaves toward the nearest edge.
# tools/access_check.py fails the build when a part breaks its entry.
REACH = 2.0
_PICO = dict(ring=0.0, mouth=(0, 1))   # Pico-Lock 504050 right angle: MP tabs flank the mouth, signal tails behind
ACCESS = {
    "BT1": dict(ring=0.0, mouth=(0, -1), why="CR1220 backup cell (MY-1220-03: curved open end at local -y)"),
    "J12": dict(ring=0.0, mouth=(0, 1), why="USB-C (shield front pads at local +y, signal row behind)"),
    "J22": dict(ring=0.5, mouth=None, why="SWD, JST SH vertical"),
    "J16": dict(ring=0.5, mouth=None, why="debug, DF11 vertical"),
    "J18": dict(ring=0.5, mouth=None, why="payload, DF11 vertical"),
    "J3": dict(ring=0.5, mouth=None, why="payload header, 2.54 mm vertical"),
    "J5": dict(ring=0.5, mouth=None, why="Qwiic payload I2C, JST SH vertical"),
    "J4": dict(ring=1.0, mouth=None, why="WDT_DISABLE shunt, removed for flight"),
    "SW1": dict(ring=0.5, mouth=None, why="USBBOOT button, pressed by hand"),
    "SW2": dict(ring=0.5, mouth=None, why="FC_RESET button, pressed by hand"),
    "RF1": dict(ring=0.15, mouth="any", why="sub-GHz MMCX, vertical: the plug is narrower than the jack; cable off the edge"),
    "RF2": dict(ring=0.15, mouth="any", why="2.4 GHz MMCX, vertical: the plug is narrower than the jack; cable off the edge"),
    **{r: dict(_PICO, why=w) for r, w in (
        ("J30", "RBF"), ("J8", "inhibit S1"), ("J29", "inhibit S2"), ("J15", "inhibit S3 low side"),
        ("J1", "Z- face"), ("J2", "Z+ face"),
        ("J21", "heater harness"), ("J24", "deploy 2 harness"))},
}


def members(t):
    return [t["anchor"]] + [s[0] for s in t["steps"]] + list(t.get("rest", []))


def check(refs):
    """Every part on the board is either fixed or in exactly one tile. Returns the unassigned refs."""
    seen = {}
    for t in TILES:
        for r in members(t):
            if r in seen and not (t.get("fixed") and r == t["anchor"]):
                raise SystemExit(f"{r} is in tiles {seen[r]} and {t['name']}")
            seen[r] = t["name"]
    return sorted(r for r in refs if r not in seen and r not in FIXED and not r.startswith("FID"))

# The big tiles and the battery chain take their zones first. The load switches carry reference copper and keep their
# shape, so they go down before the small tiles the placer may re-solve on the board; the cell thermometers go before
# the hot e-fuses, which then keep their distance.
ORDER = ["radio", "usb", "coin", "rtc", "qwiic", "tmp_bt13", "mag", "mcu", "psram", "sdnand", "swd", "protector", "inh_ls", "buck5v", "buck3v3", "charger", "battsense", "inh_batt", "inh_solar", "i2cmux", "tmp_bt11", "tmp_bt12", "tmp_bt14", "deploy", "heater", "paybatt", "fsw0", "fsw1", "fsw2", "fsw3", "fsw4", "fsw5", "fswp", "ilmadc", "watchdog", "mcu_aux", "ui", "fuse_n", "imu", "ntc_bt11"]
import os as _os  # noqa: E402
if _os.environ.get("TILE_ORDER"):      # tune_order.py tries other orders through this
    ORDER = _os.environ["TILE_ORDER"].split(",")
assert sorted(ORDER) == sorted(t["name"] for t in TILES), sorted(set(ORDER) ^ {t["name"] for t in TILES})
TILES.sort(key=lambda t: ORDER.index(t["name"]))
