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
  rot        the tile's only allowed rotation on the board (optional; tile_place.py best_pose).
  rule_area  (name, part): route_recipes.py draws a rule area of that name on the part's courtyard, for a design
             rule scoped with enclosedByArea (the fine-pitch escape under the MCU).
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

# The watchdog's two 1 k series resistors, R190 at U1 pin 7 and R189 at pin 10 (input clamp current at a supply collapse,
# hub-core-evidence/routing/watchdog/c24/NOTE.md). False: as flown, the circuit of the V5e boards, with each
# resistor's place kept free in the drawn tile and its two pads' positions joined by a straight track. True: fitted;
# tools/add_watchdog_series_r.py adds them to the schematic, the BOM data base and the pin gate, and sets this.
WATCHDOG_SERIES_R = False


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
    steps, c, k, late, off = [], [], [], [], []
    for u, ren, rilm, cin, cout, o in units:
        o = dict(o)
        s = o.pop("rilm_late", None)      # RILM is moved after placement by s mm along the package (LATE_MOVE): the late pass takes its two tracks off and draws them for the new place
        if s:
            off += R.efuse_rilm(u)
            late += R.efuse_rilm_late(u, s)
        s = o.pop("rilm_in", None)      # RILM is moved after placement by s mm towards the package (LATE_MOVE): its two tracks come off and are drawn for the new place (recipes.efuse_rilm with the nearer column)
        if s:
            off += R.efuse_rilm(u)
            late += R.efuse_rilm(u, xe=round(2.1 - s, 4))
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
                source=[("tps2595", "TPS2595 SLVSE57C 11.1-11.2 p34-35, Figure 68")], **({"copper_late": late, "copper_late_off": off} if late else {}))


# R169 (1 k, the current-limit set resistor RILM of the ARM e-fuse U45, between ILM pin 7 and GND) is moved after
# placement by this many mm along the package, away from the output side (on the board: west). Ruling of the project's
# coordinator session, 2026-11-28 22:04Z, recorded as such: ILM_ARM and U45.6 ~{EFUSE_FLT} shared the one 0.73 mm F.Cu lane
# north of R169 between its pads and the ARM_RAIL track, which may not move (burn-wire power copper). 0.35 mm is the
# least step on the planner's 0.05 mm grid that fits a 0.6 mm via between R169's pad 1 and the ARM_RAIL track into pin 5
# (0.25 mm each side; 0.303 mm is the bare minimum at the planner's 0.203 mm). Same nets, same value. The tile draws its
# two tracks for its first place as before, so the power, pack, output and feed stages are routed on the same board as
# before; the late pass moves it, takes those two tracks off (copper_late_off) and draws them for the new place
# (recipes.efuse_rilm_late). RILM to ILM pin: 1.16 -> 1.26 mm pad to pin (limit 1.5).
R169_SHIFT = 0.35
# R168 (4.42 k, RILM of the payload 3V3 e-fuse U44) is moved after placement by this many mm towards the package (on the
# board: north). Call of the project's coordinator session, 2026-11-29 06:44Z, recorded as such: U44.6 ~{EFUSE_FLT} and
# R168.1 / U44.7 ILM_PAY3V3 stand in one F.Cu pocket whose only mouth is under R168's ground pad, 0.98 mm between that pad
# and BATT_SDA's F.Cu run at y 166.75, and two 0.2 mm lines need 1.00 (measured by run s7a); 0.1 mm more lets ILM_PAY3V3
# out and leaves U44.6 its via spot (escape gate). Same nets, same value; done like R169 (the tile draws the two tracks for
# the first place, the late pass takes them off and draws them for the new one). RILM to ILM pin: 0.1 mm shorter.
R168_IN = 0.1

TILES = [
    _recipe_tile("mcu", "MCU", "U18",
                 R.mcu_stm32u575("U18", y_lse="Y3", c_lse_in="C91", c_lse_out="C92", y_hse="Y2", c_hse_in="C89", c_hse_out="C90",
                                 c_1011="C71", c_vbat="C2", c_nrst="C94", c_vdda="C77", c_vref="C95", c_28="C72", c_28b="C65", c_vcap="C93", c_50="C73",
                                 c_usb="C78", c_75="C74", c_100="C76", c_100b="C75", far=R.psram_landing("U5")),
                 [("R1", "U18.14", {})],
                 halo=0.4, region=ZONE["C"], rot=0, rule_area=("mcu_escape", "U18"), copper_late=R.spi0_bus("U18") + R.radio_control("U18") + R.rtc_int("U18") + R.usb_pair_run("U18") + R.mcu_vcap_shared("U18")[1],
                 copper_late_off=R.mcu_vcap_shared("U18")[0],
                 source=[("stm32u575", "DS13737 5.1.6 p151, 5.3.8 p213-214, 5.3.16 p239"), ("an2867", "text"), ("an5373", "text")]),
    dict(name="mcu_aux", subsystem="MCU", anchor="Q12",
         source=[("-", "boot strap, I2C pull-ups, radio IO pull-downs and spare test pads: no manufacturer layout rule")],
         steps=[("R141", "Q12.1", {}), ("R142", "Q12.3", {})],
         rest=["R6", "R25", "R39", "R41", "TP44", "TP45", "TP46", "TP47"]),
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
    _recipe_tile("radio", "Radio", "U13", R.radio_lora1121f33("U13", "C11", "C14", "R13", "R97", "R110", "R111"), [], fixed=True,
                 source=[("lora1121f33", "LoRa1121F33 pin table p5, mechanical p6 (no layout guidance)"), ("lr1121", "LR1121 4.8 Fig 4-2 p28")]),
    _recipe_tile("buck3v3", "3V3 buck", "U10", R.buck_tps54225("U10", "C1", "C27", "L4", "C15", "C16", "C37", "R40", "R38", "R43", "R187", "C141", "R188", "C142"), [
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
         steps=[("Q3", "Q41.1", dict(w=4, rule="series FETs abut source to source")),
                ("R136", "Q41.4", {})], rest=[],
         copper_late=R.r136_late("Q41")[1], copper_late_off=R.r136_late("Q41")[0]),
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
    # FIRE1 stands 2.25 mm north of ARM and FIRE2 4.0 mm south (6.25 mm apart): FIRE1's clamp diode lies between them,
    # and FIRE2's ends where its exit row's room ended before. 7.35 mm east, not 7.3: with the 0.95 and 3.1 mm of the
    # recipe the exit rows then stand on the router's 0.1 mm lattice at the pose the placer gives the tile (x .5, y .25).
    # 0.05 mm off it, DEPLOY1 ended at J16 on a second via row that closed in the watchdog's R35 / R36 (VBUSP R36.2 failed)
    _efuse_tile("deploy", [("U45", "R181", "R169", "C122", None, dict(hi=True, rilm_late=R169_SHIFT)),      # ARM, then FIRE1 / FIRE2 on ARM_RAIL
                           ("U46", "R182", "R170", "C123", "C134", dict(feed="rail", clamp="D22", pose=(7.35, -2.25, 0))),
                           ("U47", "R183", "R171", "C124", "C135", dict(feed="rail", clamp="D23", pose=(7.35, 4.0, 0)))],
                copper=[   # ARM_RAIL: U45 OUT to both FIRE input capacitors on F.Cu; the trunk walls off the FIRE EN
                           # pins on the west, so each gets its via beside the EN resistor
                    ("trk", "U45.5", [(0.95, 0.75), (1.4, 0.75), (1.65, 1.0)], 0.25),
                    ("trk", "U45.5", [(1.65, 1.0), (3.0, 1.0)], 0.8),          # 0.8 mm, forking at 135 degrees (review B4)
                    ("trk", "U45.5", [(3.0, 1.0), (3.55, 0.45), (3.55, -1.25), (4.01, -1.71), (5.25, -1.71)], 0.8),
                    ("trk", "U45.5", [(3.0, 1.0), (3.55, 1.55), (3.55, 4.08), (4.01, 4.54), (5.25, 4.54)], 0.8),
                    ("trk", "U46.2", [(-2.1, -0.42), (-2.8, -0.42)], 0.2), ("via", "U46.2", (-2.8, -0.42)),
                    ("trk", "U47.2", [(-2.1, -0.42), (-2.8, -0.42)], 0.2), ("via", "U47.2", (-2.8, -0.42))],
                keep=[("U45", (2.5, -2.65, 4.8, 4.9))]),
    dict(_efuse_tile("heater", [("U48", "R184", "R172", "C125", "C137", dict(hi=True, clamp="D24"))]), rot=270),
    # PAYLOAD_BATT's output clamp diode D25 (stage 5 review 2, X6) is drawn into the layout, south of the output capacitor
    _recipe_tile("paybatt", "Load switches", "U49", R.efuse_rpw("U49", "R185", "R173", "C126", "C136", clamp="D25"), [],
                 source=[("tps25947", "TPS25947 SLVSFC9C 8.4.1-8.4.2 p62-63, Figure 8-22, land pattern p73")]),
    _recipe_tile("ilmadc", "Load switches", "U50", R.adc_ads7128("U50", "C138", "C139", "C140"),
                 [("R186", "U50.10", dict(w=1))],   # ~{EFUSE_FLT} pull-up, +3V3 side
                 kind="sensitive", source=[("ads7128", "ADS7128 SBAS868A 11.1-11.2 p78")]),
    # The watchdog is drawn whole (recipes.watchdog_tlv1704): every part of the sheet at a fixed place round U1 and every
    # net of the tile as locked copper. It stands in the one pocket that holds it, between the two BM cell tabs (BT13.2,
    # BT14.2: BM copper on every layer), the debug connector, the charger's inductor and INA219 and the face 5 switch:
    # region is that pocket to 0.2 mm, so the placer has one pose (tile_place.best_pose steps 0.25 mm in a region this
    # tight), and rot is the pocket's (pins 8-14 toward the charger). Keep boxes: the vias that stand outside the parts'
    # own boxes, and the margin beyond the timer capacitors (its ground guard, and the neighbour the cell fuses F1 / F2
    # stand against: without it the placer moved them 2.4 mm and the pack stage's BM and cell runs with them).
    # WATCHDOG_SERIES_R (below the table) says whether the two 1 k series resistors are fitted.
    # hiz: the high-impedance timing nodes (the timer WDT_DISABLE on 4.7 M, the comparator inputs on pins 7 and 10 with
    # their capacitor nodes, the C+ and D+ feedback nodes). maze_route.py keeps every net stage N_HIZ_CLR off their pads
    # and N_GUARD_CLR off their tracks, and lays no L3 track of a net foreign to the tile under the parts named in l3
    # (grown by l3_grow mm); tile_rule_check.py measures the clearances on the board (pads to V+ and BM, tracks to any
    # net but GND) and fails the build on an L3 track of a foreign net under them.
    _recipe_tile("watchdog", "Watchdog", "U1",
                 R.watchdog_tlv1704("U1", *(("R190", "R189") if WATCHDOG_SERIES_R else ()),
                                    keep=[("U1", (8.85, 0.65, 9.9, 3.3)), ("U1", (0.35, -8.1, 0.8, -7.3)), ("U1", (-0.6, 5.9, 0.95, 7.85)),
                                          ("U1", (5.85, -6.8, 6.6, -6.0)), ("U1", (3.9, -3.6, 5.75, -2.7))]), [],
                 region=(57.6, 7.8, 74.0, 24.7), rot=270,
                 hiz=dict(nets=("WDT_DISABLE", "Net-(U1B-+)", "Net-(U1D--)", "Net-(U1C-+)", "Net-(U1D-+)", "Net-(C21-Pad2)", "Net-(C24-Pad2)"),
                          pad_keep={"VBUSP": 0.5, "BM": 0.5}, track_keep=0.3,
                          l3=("U1", "R32", "R34", "R35", "R33", "D7", "R36", "R31", "C22", "C23") + (("R190", "R189") if WATCHDOG_SERIES_R else ()),
                          l3_grow=0.5),
                 source=[("tlv1704", "TLV170x 11.1-11.2 Fig 22 p15"), ("v5e", "flown layout FC_V5e_Production_Rev1, same circuit and references")]),
    dict(name="i2cmux", subsystem="I2C mux", anchor="U3",
         source=[("tca9548a", "TCA9548A 8.4.1 p24, 8.4.2 Fig 8-8 p25")],
         steps=[("C43", "U3.24", dict(gnd="U3.12", rule="bypass capacitor at VCC (p24)")),
                ("R15", "U3.3", {}), ("R88", "U3.13", dict(rule="pull-ups beside their channel pair (Fig 8-8 p25)")),
                ("R89", "U3.14", {}), ("R106", "U3.19", {}), ("R105", "U3.20", {})], rest=[]),
    dict(name="imu", subsystem="IMU + magnetometer", anchor="U7", kind="sensitive",
         source=[("lsm6dso", "LSM6DSO 7.1 p35, 4.6.2 p16")],
         steps=[("C35", "U7.8", dict(gnd="U7.7", rule="100 nF as near as possible to Vdd (p35)")),
                ("C34", "U7.5", dict(gnd="U7.6", rule="100 nF as near as possible to Vdd_IO (p35)"))], rest=[]),
    # SDA1 (pin 16) and SCL1 (pin 1) stand in the package's north-west corner and leave the tile for the bus: each is
    # drawn out to a via of its own (stage 5 review 3, M2: the sensors stage ran +3V3 from pin 13 round that corner
    # and left SDA1 1.86 mm2 of reach). The three parts stand where the solver had put them, now drawn (at=), so the
    # escapes have fixed room. The SCL1 via stands in the pocket between the package and the VDD capacitor, inside the
    # tile's outline; the SDA1 via 0.25 mm off its pad, in the 1.04 mm the tile has to its neighbour (D17 of the solar
    # inhibit). No keep box: one that held the neighbour off the via changed the tile's outline, and with it the pose
    # the placer gives this tile and 13 to 29 others (the neighbour's one pose beside it is found on a 1 mm grid). A
    # part on the via would be a short in DRC and a drawing error in route_recipes.py.
    # straps: the router still straps the capacitors of this tile itself.
    dict(name="mag", subsystem="IMU + magnetometer", anchor="U15", kind="sensitive", region=(80.0, 7.5, 90.6, 31.0),
         source=[("mmc5983ma", "MMC5983MA rev A: application p10, pin descriptions p11, land pattern p20")],
         steps=[("C31", "U15.10", dict(at=dict(rel="U15", pose=(3.0, 0.5, 270)), gnd="U15.9", w=6, rule="10 uF low-ESR capacitor in close proximity to CAP (p11)")),
                ("C32", "U15.2", dict(at=dict(rel="U15", pose=(-2.5, 0.0, 270)), gnd="U15.11", rule="1 uF at VDD (application circuit p10)")),
                ("R107", "U15.4", dict(at=dict(rel="U15", pose=(-2.5, 2.0, 270))))], rest=[], straps=True,
         copper=[("trk", "U15.16", [(-0.75, -1.275), (-0.75, -2.05)], 0.2), ("via", "U15.16", (-0.75, -2.05)),
                 ("trk", "U15.1", [(-1.275, -0.75), (-1.65, -0.75), (-2.25, -1.35)], 0.2), ("via", "U15.1", (-2.25, -1.35))],
         keep=[]),
    _recipe_tile("rtc", "RTC", "IC3", R.rtc_rv3032("IC3", "R5", "R14", "C18"),
                 [("R64", "IC3.1", dict(rule="VBACKUP series resistor at the pin, short line to BT1 (p10)")),
                  ("C114", "IC3.1", dict(gnd="IC3.5", rule="100 nF on the VBACKUP pin side of the series resistor (application figure p141)"))],
                 kind="sensitive", region=ZONE["RTC"],
                 source=[("rv3032c7", "RV-3032-C7 application manual rev 1.3: pin description p10, backup switchover p58")]),
    dict(name="coin", subsystem="RTC", anchor="BT1", fixed=True,
         source=[("my1220", "MY-1220-03 drawing MY-CP-0210 sheet 1: cell slides in at the curved end, stop flange at the chamfered end")],
         steps=[("C26", "BT1.1", {})], rest=[],
         copper=[("via", "BT1.3", (0.0, 2.5))], keep=[]),   # the negative contact pad goes straight to the planes (no ground track toward the RF1 feed pour)
    dict(name="usb", subsystem="USB-C", anchor="J12", fixed=True,
         source=[("usb_c", "TI SLLA414A 4.2 p12, 4.14 p22; Type-C Rd rule (spec text); ST USBLC6-2 layout")],
         steps=[("U36", "J12.A6", dict(w=8, rule="ESD array first on the pair, right at the receptacle, before the series resistors; short GND pin to vias (ST USBLC6-2 datasheet, PCB layout)")),
                ("R26", "J12.A5", dict(w=5, rule="separate 5.1k Rd on CC1 and CC2 at the receptacle (Type-C spec text)")),
                ("R27", "J12.B5", dict(w=5, rule="Rd at the receptacle")),
                ("R8", "U36.6", dict(rule="series resistors after the ESD array on the pair, no stubs")), ("R7", "U36.4", {}),
                ("D15", "J12.A4", dict(w=2, rule="VBUS diode at the receptacle"))], rest=[], copper_late=R.usb_connector("J12")),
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
    _t = _efuse_tile(_n, [(_u, _re, _rl, _ci, _co, dict(flt=bool(_p1), **({"rilm_in": R168_IN} if _rl == "R168" else {})))])
    if _p1:      # the pull-ups stand 0.07 mm east of where the solver had put them, now as part of the drawn layout: FLT's
        # lane (recipes.efuse flt) passes 0.205 mm west and 0.22 mm north of the first one (stage 5 review 2, X1)
        _t["steps"] += [(_p1, f"{_co}.1", dict(at=R.pad_at(_u, (R.FLT_PULL_X, 0.76), "N"), w=1)),
                        (_p2, f"{_co}.1", dict(at=R.pad_at(_u, (R.FLT_PULL_X, 1.99), "S"), w=1))]
    if _z:
        _t["region"] = ZONE[_z]
    TILES.append(_t)

# The magnetometer keeps MAG_KEEP mm, in plan, from the VBUSP pour on L5 and from net-stage copper of the 1.5 mm class
# (stage 5 review 3, M2: U15 stood over the pour's east leg, 148 uT at 3.49 A by the review's Biot-Savart estimate;
# 29 uT with the leg 6.55 mm away). Measured from the box of U15's pads, which is its body. layer_plan.py routes the legs round the box,
# maze_route.py keeps the wide nets out of it (N_NOGO), tile_rule_check.py fails the build on a pour inside it.
MAG, MAG_KEEP = "U15", 6.0

# The L5 power pours, each from its source to its loads: pour -> (source part, heavy loads, loads measured only).
# VBUSP: the battery entry FET Q38; the ARM, payload and heater e-fuses (2.2 A each), the two bucks and the charger;
# D15, the USB input diode, is measured and not gated. RF_VCC: the 5 V buck's inductor to the radio module. tools/l5_leg_check.py gates the
# minimum cut of copper from the source to each heavy load, maze_route.py keeps net-stage vias out of the copper that
# carries that current (its leg rule), and lets them be in a dead end behind a load.
L5_FEED = {"VBUSP": ("Q38", ("U45", "U49", "U48", "U10", "U12", "U37"), ("D15",)),
           "RF_VCC": ("L5", ("U13",), ())}

# Cell thermometers read the cell, not a neighbour's heat: each stays KEEP_T mm (centre to centre) from the VBUSP
# e-fuses, which carry up to about 2.2 A (0.15 W at 34 mOhm) for burns, the heater and the payload. tile_place.py
# scores it, tile_rule_check.py fails the build below it.
TEMP = ("U32", "U33", "U34", "U35", "TH1")       # TH1: the charger's NTC must read its cell, not the buck inductor (stage 4 review)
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
         "J12", "U13", "J16", "J18", "J4", "TP2", "TP5", "TP6", "TP8", "BT11", "BT12", "BT13", "BT14",
         "H1", "H2", "H3", "H4", "RF1", "RF2", "BT1"}

# Nets the placement record (tiles/placement.tsv) was made with on other pins: net as the schematic names it now ->
# (the name the record knew, {pin it has now and had not: that pin's net then}, pins it had then and has no more).
# gen_tiles.py and the tile placer read the netlist through this table (tilelib.Netlist, placed_as), so the floor plans,
# the tile exits and every part's place are what they were: a pin change that is meant to move no part moves none.
# The board, the routers and every gate read the netlist as it is. Take an entry out only together with a meant new
# placement (HUBCORE_PLACEMENT=new and a new record).
# ILM_F5: pin set B of the stage 6 pin study (tools/ilm_f5_pd11.py): the line left the ADS7128 U50.4 (AIN5) for the MCU's
# PD11 (U18.58, ADC4_IN15); with the net read as it is the placer finds no room for the watchdog tile (run s7r, build setB).
PLACED_AS = {
    "ILM_F5": ("/Power Systems/Load Switches/ILM_F5", {("U18", "58"): "unconnected-(U18-PD11-Pad58)"}, (("U50", "4"),)),
    "ILM_ARM": ("ILM_ARM", {}, (("U18", "25"),)),      # ILM_ARM stays local (tools/ilm_arm_local.py): PA2 came off the net
}
# Test points that leave their strip for the pin they probe: ref -> (part, (x, y) of the pad in that part's frame at
# rotation 0). route_recipes.py --late moves them, with the late copper: the power, pack, output and feed stages are
# routed with the test point in its strip, so their copper is what it was (a trial with TP8 placed in the radio tile
# from the start re-routed VSOLAR, DEPLOY1 and F1_PWR at the charger and left two ground drops of J41 open). TP8
# (RF1_IO0, the LR1121's BUSY) stands between the keep columns of R110 and MOSI, 3.4 mm south of the module's pin 14
# and 2 mm outside the module: its branch is 1.6 mm (recipes.radio_control), not 50 mm through the charger.
# A third field turns the part: its orientation relative to the anchor part's, degrees. R7 (USB_DM / USB_D-) leaves the
# place the tile placer gave it east of U36, 6.9 mm from R8, for the row south of U36: its pad 1 is 2.7 mm from R8's
# and its pad 2 1.8 mm of track from U36's pin 3, so neither line of the USB pair runs more than 4 mm alone at the
# resistors (buses.PAIRS). Directly under R8 its pad 2 would be 4 mm from pin 3. As a tile member beside R8 it moved
# 74 other parts (stage 6, trial pB2).
LATE_MOVE = {
    "TP8": ("U13", (-1.965, -13.22)),
    "R7": ("U36", (-3.205, -0.3), -90),
    "R169": ("U45", (2.1, round(-0.93 - R169_SHIFT, 4))),      # RILM of U45, R169_SHIFT further along the package: see R169_SHIFT
    "R168": ("U44", (round(2.1 - R168_IN, 4), -0.93)),      # RILM of U44, R168_IN nearer the package: see R168_IN
    # run s7q, placement proposal A (a side branch for review until the owner picks): FACE5_ENABLE and TP47's ~{CHG_INT} branch share one 0.97 mm F.Cu gap
    # between R179.2 and BOOT0's via. TP47 leaves the strip for the charger's interrupt pull-up R153 (2.1 mm of F.Cu to R153.2).
    "TP47": ("R153", (3.41, -0.58)),
    # run s10c, Michael's typed calls of 2026-12-10 06:43Z on study r1 (routing/stage6/r1/SUMMARY.md):
    # NE-A: the spare test pads TP44 (FDCAN1_RX), TP45 (FDCAN1_TX) and TP46 (SPARE_PA4) leave the north-east strip, whose links crossed the L2 slot row
    # at (174.15..181.05, 119.59..128.15), for spots beside the MCU (TP46 stood 0.2 mm north of its strip place since run s7q; that place is gone).
    "TP44": ("U18", (-2.75, -11.43)),
    "TP45": ("U18", (0.75, -17.43)),
    "TP46": ("U18", (-7.5, 8.43)),
    # NE-B: the UART debug LEDs (D1 / R4 on TX0, D2 / R3 on RX0) leave the north-east corner for the strip under the payload connector J18, so
    # RX0's 67.5 mm, 6-via LED route comes off. J18's own label (PAYLOAD) stands on that strip at x 157.7..164.4, and no pad may lie under it
    # (late_move_check.py, probe): R3 / D2 stand west of it (x 152.8..157.6, inside the board's notch at x 152.5), D1 / R4 east of it (x 164.5..169.6,
    # J15's courtyard at 170.97), y 189.45: J18's 0.5 mm access ring above (188.64), the board edge 0.3 mm below (191.0). Same parts, same values;
    # each cathode link is one straight 1.2 mm line, and D1's anode stands 0.6 mm under TX0's run at y 188.25. R3 stands west of D2: its ground
    # pad's drop via then keeps clear of F5_SCL's L3 line (154.25, 186.40)-(158.00, 190.15) of the I2C plan, laid after the drops stage (Build A
    # of run s10c: with R3 east of D2 the drop via stood 0.049 mm from it).
    "R3": ("J18", (-2.27, 5.355), 180),
    "D2": ("J18", (0.23, 5.355), 0),
    "D1": ("J18", (9.955, 5.355)),
    "R4": ("J18", (12.555, 5.355), 0),
    # SE-A: R136 (100 k pull-down of INH_EN3) leaves the 1 mm strip between the series FETs Q41 / Q3 and R131 / C82, where Q41.4 and R136.1 were
    # walled in together (buses.WALLED_EARLIER until this run), for r1's (150.00, 174.25), between Q3's and U34's courtyards; its tile rule to
    # Q41.4 is about 6 mm (tiles inh_ls, Michael's call).
    "R136": ("Q41", (-7.75, 0.75)),
    # SE-B: C73 (VDD 50 to VSS 49, behind C93) stands 0.16 mm east, its ground pad on C93's ground line; C93's own ground via comes off
    # (recipes.mcu_vcap_shared): the two capacitors share one ground (pin 49's drop and the drops stage's via of C73's pad).
    "C73": ("U18", (5.98, 10.45)),
}

# Run s10c: the rules of parts moved after placement, read by tile_rule_check.py on the routed board: ref -> (target pin, mm, why). The floor plan
# (tiles/<tile>.json) keeps the distance of the part's first place, which the tile solver made.
LATE_RULE = {
    "R136": ("Q41.4", 6.0, "100 k pull-down of INH_EN3 at Q41's gate: no timing, no manufacturer rule; 1.64 mm in the floor plan, about 6 mm since "
                           "run s10c (Michael 2026-12-10 06:43Z, study r1 SE-A)"),
}


def late_pose(ref):
    """(anchor part, offset in its frame at rotation 0, orientation relative to the anchor or None: as placed)."""
    u, at, *turn = LATE_MOVE[ref]
    return u, at, (turn[0] if turn else None)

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

# Silkscreen (tools/silk.py): no reference designator is printed (the reference field stays, hidden, and every part
# has ${REFERENCE} on its Fab layer for the assembly drawing). A part a person plugs, probes, presses or reads gets its
# function instead, taken from the schematic: the symbol value, or the net on its pin. Each entry lists the label and
# shorter forms of it, tried in turn; the label goes within SILK_REACH mm of its part or not at all.
SILK_REACH = 3.0
SILK_USER = ("J", "JP", "TP", "SW", "RF", "BT")     # reference prefixes that need an entry below, as does every LED
SILK_NO_LABEL = {"BT11", "BT12", "BT13", "BT14"}    # welded cells: their footprint prints + and -
# parts a person plugs, pulls or presses (ACCESS and the other connectors): a missing label fails the build
SILK_LABELS = {
    "J40": ("FACE0",), "J41": ("FACE1",), "J42": ("FACE2",), "J43": ("FACE3",),     # values FACEn_CARDEDGE
    "J1": ("FACE4",), "J2": ("FACE5",),                                             # nets F4_PWR, F5_PWR
    "J12": ("USB",),                                                                # nets USB_D+, USB_D-
    "J16": ("DEBUG",), "J18": ("PAYLOAD",), "J21": ("HEATER",), "J24": ("DEPLOY 2",), "J22": ("SWD",),    # values
    "J5": ("I2C1",),                                                                # nets SDA1, SCL1 (Qwiic)
    "J30": ("RBF",),                                                                # value RBF_Picolock
    "J8": ("INHIBIT S1", "INH S1"), "J29": ("INHIBIT S2", "INH S2"), "J15": ("INHIBIT S3 LS", "INH S3 LS"),   # values
    "J4": ("WDT_DISABLE", "WDT DIS"),                                               # net; shunt removed for flight
    "SW1": ("USBBOOT", "BOOT"), "SW2": ("FC_RESET", "RESET", "RST"),                # nets
    "RF1": ("SUB-GHZ",), "RF2": ("2.4 GHZ",),                                       # bands as in ACCESS
    "BT1": ("CR1220",),                                                             # the cell the MY-1220-03 holder takes
}
# test points and LEDs: labelled where the placement leaves room (the Fab drawing names the rest)
SILK_LABELS_IF_ROOM = {
    "TP2": ("FC_RESET", "RESET"), "TP5": ("RF_VCC",), "TP6": ("RTC_EVI",), "TP8": ("RF_BUSY",),   # nets and values
    "TP44": ("FDCAN1_RX",), "TP45": ("FDCAN1_TX",), "TP46": ("SPARE_PA4",), "TP47": ("CHG_INT",),  # nets
    "D1": ("TX0",), "D2": ("RX0",), "D3": ("+3V3",), "D6": ("WDT_WDI",),                          # the net each LED shows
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
ORDER = ["radio", "usb", "coin", "rtc", "qwiic", "tmp_bt13", "mag", "mcu", "psram", "sdnand", "swd", "protector", "inh_ls", "buck5v", "buck3v3", "charger", "paybatt", "heater", "battsense", "inh_batt", "inh_solar", "i2cmux", "tmp_bt11", "tmp_bt12", "tmp_bt14", "deploy", "fsw0", "fsw1", "fsw2", "fsw3", "fsw4", "fsw5", "fswp", "ilmadc", "watchdog", "mcu_aux", "ui", "fuse_n", "imu", "ntc_bt11"]
import os as _os  # noqa: E402
if _os.environ.get("TILE_ORDER"):      # tune_order.py tries other orders through this
    ORDER = _os.environ["TILE_ORDER"].split(",")
assert sorted(ORDER) == sorted(t["name"] for t in TILES), sorted(set(ORDER) ^ {t["name"] for t in TILES})
TILES.sort(key=lambda t: ORDER.index(t["name"]))
