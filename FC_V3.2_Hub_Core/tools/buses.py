"""Signal buses of the bulk-signal stages (stage 6): what maze_route.py routes together and bus_report.py measures.

One entry per bus: nets by short name, the clock first where the bus has one, and the most vias one net may hold on
the copper path from the MCU's pad to any other of its pads. Every via on that path counts, the drawn escape at the
MCU and the landing at the far end included; bus_report.py counts them on the board. Clocks and data hold two (one
layer change out and back); control lines and lines that also feed a test point hold four. A net that needs more
is named in VIA_WAIVER with the count it may hold and the reason.
SPI0 and the radio's control lines hold four (owner's decision, stage 6 review A, M2: they cross the BM, PAYLOAD_BATT
and Dir_Chrg_In trunks, which takes two layer changes more). The LR1121 takes an SPI clock of up to 16 MHz (SCK
period t2 61.5 ns minimum, LR1121 data sheet v2.0 p23, SPI timing); the flight software's radio node runs its
bus at 125 kHz today (proves-core-reference de87c83, proves_flight_control_board_v5.dtsi, an SX1276: there is no
LR1121 node yet). Stage 6 review A2 (ed20b53) measured SPI0_SCK at 64.2 mm, 439 ps one way, 53 ohm on L3, with no
series resistor and no footprint for one: the line is electrically short only for edges of about 2.6 ns or slower.
CONDITION OF THE WAIVER, for firmware: the SPI0 pins (PA5 to PA7 and the chip select) are set to OSPEEDR 01 (medium:
4.2 ns maximum at 10 pF, rated to 55 MHz, STM32U575 data sheet DS13737 Rev 10 table 96 as read by the reviewer).
Speed 00 is rated to 12.5 MHz only, so not for 16 MHz; speeds 10 and 11 (2.0 ns or less) make it an unterminated
line with overshoot. Worst crosstalk by the reviewer's field solve, both ends open, 1 ns edge: 254 mV on CS0 from
SCK, 71 mV on RF1_IO0 from MOSI.
CRYSTAL KEEP-OUT WAIVER (same review, F2): drawn (late) copper is not checked against the router's rule of no via
within 1.0 mm of a crystal's courtyard, nor the stage 6 plan's "no track on L3 under a crystal". Recorded as built at
ed20b53: the SPI0_MOSI via at (147.9, 163.35) has its land 0.25 mm from Y2's courtyard outline (HSE), by the measure of crystal_keepout_check.py (0.18 mm to the
courtyard's bounding box, which KiCad draws 0.05 mm larger per side: review A3, G4); SPI0_MISO's centre line runs
3.01 mm on L3 inside Y2's courtyard and 0.91 mm inside that of its load capacitor C90. L2 is solid between L3 and
the crystal; the nearest new barrel to the
HSE_IN side is about 1.4 mm from C89's courtyard. Accepted on those grounds; the free via site at (147.3, 160.75)
beside Y2 is not to be used without a new entry here.
BOOT0 is routed as a bus of one net. FC_RESET is not: the stage joins it whole, but on 104 mm of top-layer track.
"""
BUSES = {
    "OSPI": dict(clock="OSPI_CLK", nets=("OSPI_CLK", "OSPI_IO0", "OSPI_IO1", "OSPI_IO2", "OSPI_IO3", "OSPI_NCS"), vias=2,
                 data=("OSPI_IO0", "OSPI_IO1", "OSPI_IO2", "OSPI_IO3")),
    "SDMMC": dict(clock="SDMMC1_CK", nets=("SDMMC1_CK", "SDMMC1_CMD", "SDMMC1_D0", "SDMMC1_D1", "SDMMC1_D2", "SDMMC1_D3"), vias=2,
                  data=("SDMMC1_D0", "SDMMC1_D1", "SDMMC1_D2", "SDMMC1_D3")),
    "SPI0": dict(clock="SPI0_SCK", nets=("SPI0_SCK", "SPI0_MOSI", "SPI0_MISO", "SPI0_CS0"), vias=4, data=("SPI0_MOSI", "SPI0_MISO")),
    "RADIO": dict(clock=None, nets=("RF1_IO0", "RF1_IO1", "RF1_RST", "RF_CE"), vias=4, data=()),
    "SWD": dict(clock="SWCLK", nets=("SWCLK", "SWDIO"), vias=2, data=("SWDIO",)),
    "BOOT": dict(clock=None, nets=("BOOT0",), vias=4, data=()),
    "RTC": dict(clock=None, nets=("RTC_INT",), vias=4, data=()),      # drawn whole (recipes.rtc_int): a control line
}
# Vias the tile stages laid on a bus net before the signal stages (not locked): the two of SDMMC1_D1's pull-up hop at
# the SD NAND, measured at 1dab3c5. The router's budget only (maze_route.n_viamax): a signal stage may add its bus's
# limit on top of these and of the net's drawn vias. What a net ends up with is checked on the board, pad to pad.
LOCKED_VIAS = {"SDMMC1_D1": 2}
# Nets that may hold more vias pad to pad than their bus: net -> (count allowed, reason). bus_report.py prints each
# one and fails on a waiver the board no longer needs.
VIA_WAIVER = {
    "SDMMC1_D1": (4, "the data path U18.66 to U2.7 holds 2; the other 2 are the hop of its pull-up R145 from the U2.7 pad (3.1 mm on L3, "
                     "laid by the SD NAND's tile stage): a stub behind the receiver, not on the path the data takes"),
}
# Bus nets the mcubus stage does not route yet: net -> why. bus_report.py lists them as left open and does not fail on
# them. A bus is routed whole or left whole.
LEFT_OPEN = {}
# Differential pairs: the two nets, the gap their copper keeps where they run as a pair (edge to edge, with the
# tolerance bus_report.py allows), the longest run one line may make away from the other at one place by the track
# measure of one net (the split to two parts that do not stand side by side is such a run), the vias one line may
# hold pad to pad, and via_pair: every via of one line has a via of the other within that distance (the lines change
# layer together, by position). bus_report.py measures them and fails on a breach; a pair named in PAIR_OPEN is
# listed with its reason while it is not whole and fails once it is whole and out of rule.
# No stub (stage 6 review A4, U2): every end of a pair net's copper lies in a pad of the net; a track end in no pad,
# via or track is a stub and fails, and so does a via one track reaches. A tee fails unless its branch is named in
# branches (pad -> reason): real copper that ends in a pad, measured from that pad's edge back to where it leaves the
# line, at most branch_max. BRANCH_MAX is the longest such branch on the board at 8cee107 (2.04 mm, the via under J12
# to B7; 1.52 mm since the trim) and 0.16 mm more: a branch of 2.2 mm is 31 ps there and back, against edges of 4 ns
# or slower.
# Copper in a pad: every track of the pair ends on the centre of its pad (the pad-to-pad lengths are then those of the
# copper). The piece of a track that lies inside a pad of its own net is the pad, not track: the alone measure of
# PAIRS and a branch's length leave it out, as they did while the tracks stopped at the pads' edges. The chain
# measure (PAIR_CHAINS) counts it: its lengths run from pad centre to pad centre.
# The skew is not a figure of one net: it is measured pad to pad over the chain of PAIR_CHAINS.
# USB: alone 4.0 and skew 2.0 (owner's layout decision, relayed 2026-11-23 20:18Z; the stage 6 plan first said 2.0
# and 1.0). Reason: the STM32U575's USB is full speed only, 12 Mbit/s with edges of 4 to 20 ns (DS13737 Rev 10: 3.47
# p88-89 "USB on-the-go full-speed (OTG_FS)", "On-chip full-speed PHY"; features p2 "1 USB OTG 2.0 full-speed
# controller"; Table 150 p303-304; the data sheet names no high-speed PHY). 4 mm is 28 ps and 2 mm of skew 14 ps on
# this board, against a 83 ns bit. The locked escape at pins 70 / 71 runs about 3.4 mm alone (recipes.mcu_usb_pair)
# and is not redrawn. The rest of the rule stands: over solid L2 / L4 ground, no stub, the series resistors and the
# ESD array in the line, both lines change layer together.
# USB: MCU to R7 / R8, the escape via and one more per line (limit 3). USB_CONN: R7 / R8 through U36 to the
# receptacle J12, 2 vias per line pad to pad (to J16 as well: the tap via is passed on L3). open_pads: pads of the
# pair's nets that stay unjoined, with the reason; the pair is whole without them, and fails once one of them is
# joined (none on this board since the J16 branch was drawn).
# stubs: a NAMED STUB WAIVER, name -> pads (one per line, in the order of nets), bound, match, why. The one branch
# off each line that ends in the named pad is accepted: each at most bound long (its pad's edge back to the tee),
# the two within match of each other, and the two tees within via_pair of each other (one tap). The gate prints the
# measures and fails on a longer branch, a worse match, a second tap place and on a waiver whose pads no branch ends
# in. Every other stub and tee on the pair still fails.
# J16 USB (owner's decision relayed 2026-11-23 22:58Z): the debug header's pins 3 / 4 are on USB_D+ / USB_D-. The
# branch leaves the pair at the two vias north of J12's pad row, where the L3 pair simply runs on west (one tee per
# line, 1.36 mm apart; the vias at U36 give no pair: the branch lines would lie one on each side of the main pair),
# 6.3 / 7.4 mm on L3 between both ground planes, two vias 0.8 mm apart, then on the top layer over L2 along the
# north of J16; D+ carries two 1.3 mm length bumps because D- goes round pin 3 to pin 4. Measured: 25.28 mm D+ and
# 25.29 mm D- from the tee to the pad's edge (bound 25.5), 0.01 mm apart (limit 1.0).
_J16_USB = ("the branch to the debug header J16 (pins 3 / 4), tapped at the two vias north of J12's pad row. Accepted for full speed only "
            "(DS13737 Rev 10 section 3.47 p88): the branch is about 350 ps there and back against a fastest edge of 4 ns (stage 6 review A4). "
            "Condition of use, on the sheet at J12 and at J16: only one of J12 and J16 may carry a USB cable at a time")
BRANCH_MAX = 2.2
_SECOND = "the second pad of the line at the receptacle (the plug turned over): real copper that ends in a pad"
_ESD = "the second pin of the line at the ESD array U36 (pins 1 / 6 and 3 / 4 are one line through the part): 0.55 mm from the via between the two pins, ends in a pad"
PAIRS = {
    "USB": dict(nets=("USB_DM", "USB_DP"), gap=0.2, tol=0.03, alone=4.0, vias=3, via_pair=2.5),
    "USB_CONN": dict(nets=("USB_D-", "USB_D+"), gap=0.2, tol=0.03, alone=4.0, vias=2, via_pair=2.5,
                     branches={"J12.A6": _SECOND, "J12.B7": _SECOND, "U36.6": _ESD, "U36.4": _ESD}, branch_max=BRANCH_MAX,
                     stubs={"J16 USB": dict(pads=("J16.4", "J16.3"), bound=25.5, match=1.0, why=_J16_USB)}),
}
PAIR_OPEN = {}
# A pair as the signal runs it, from the MCU's pad to the connector's pad, across the nets its series parts split it
# into (stage 6 review A4, U3 to U5). Per line: a, the net, pad and pad of the section MCU to series resistor; b, the
# same for the resistor to the connector, {} standing for the plug's side; mid, the pad of the ESD part the line runs
# through (splits b for the printed sections). plugs: the connector's two orientations. bus_report.py measures every
# length from the track end in one pad to the track end in the other, a pad or part crossed on the way as the
# straight line between the track ends in it, and gates per plug: skew overall (the limit that holds: "pair matched
# within 2 mm" is MCU pad to J12 pad, layout call relayed 2026-11-23 20:18Z), skew of the sections MCU to R and R to
# J12, the vias on the path (vias: the escape and two more), and alone: the length a line runs away from the other
# as one place through the series part, its body and the pad crossings counted. A figure over its limit that the
# owner has accepted is in PAIR_WAIVER as (chain, kind, which) -> (bound, reason): the gate prints it, fails on a
# board worse than the bound and on a waiver the board no longer needs. The uncoupled 4.0 per section by the track
# measure and the vias per section stay gated in PAIRS.
# After the trim of 2026-11-24 (measured by this gate): overall skew 1.24 mm with the plug on A6 / A7 and 1.57 mm
# turned over (2.0 gated), MCU to R 0.65, R to J12 1.89 / 0.92 (2.0 gated; the waiver of 2.13 for plug A is gone).
# Waived with a bound: alone through R7 / R8 and U36 and the 4 vias of the whole chain.
PAIR_CHAINS = {
    "USB": dict(pairs=("USB", "USB_CONN"), gap=0.2, tol=0.03, skew=2.0, alone=4.0, vias=3,
                lines={"D+": dict(a=("USB_DP", "U18.71", "R8.1"), b=("USB_D+", "R8.2", "J12.{}6"), mid="U36.1"),
                       "D-": dict(a=("USB_DM", "U18.70", "R7.1"), b=("USB_D-", "R7.2", "J12.{}7"), mid="U36.3")},
                plugs={"A": "the plug on J12's A6 / A7", "B": "the plug turned over, on B6 / B7"}),
}
_FS = ("accepted for full speed (layout call relayed 2026-11-23 21:53Z): the port is full speed only (DS13737 Rev 10 section 3.47 p88) and the "
       "rule is conservative by about 10 times at 12 Mbit/s (stage 6 review A4)")
PAIR_WAIVER = {
    ("USB", "alone", "D+"): (8.7, "R8, the hop to U36 and U36's pin as one place, 8.61 mm with the pad crossings and the resistor's body; " + _FS),
    ("USB", "alone", "D-"): (6.9, "R7, the hop to U36 and U36's pin as one place, 6.83 mm with the pad crossings and the resistor's body; " + _FS),
    ("USB", "vias", "D+"): (4, "2 per section: the escape and one more to R8, 2 from U36 to J12; " + _FS),
    ("USB", "vias", "D-"): (4, "2 per section: the escape and one more to R7, 2 from U36 to J12; " + _FS),
}
FAN = "U18"      # the part the buses fan out from: its pin order sets the routing order (maze_route.n_river)
BUS_OF = {n: k for k, v in BUSES.items() for n in v["nets"]}
PARALLEL_GAP = 0.3       # two tracks run "beside" each other when their copper is closer than this
CLOCK_PARALLEL_MAX = 5.0  # mm a clock may run beside a data line of another bus
# Copper of another net inside the crystals' keep-out (crystal_keepout_check.py, every net on the board but the
# crystals' own): (net, part, kind) -> (bound, reason) or (bound, reason, count). kind "via" and "F.Cu": the smallest
# distance to the part's courtyard the board may show, mm, and how many vias or track segments may be inside the
# keep-out (1 when not given); "L3": the longest run under it, mm. The entries below the SPI0 ones are the board as
# stage 6 review A3 found it (G1), measured at d25add2: accepted as they stand, each to go when its net is redrawn.
_SPI0_XTAL = "SPI0 crosses the BM trunk beside the HSE crystal (recipes.spi0_bus, stage 6 review A2, F2): the L2 ground plane lies between L3 and the crystal"
CRYSTAL_WAIVER = {
    ("SPI0_MOSI", "Y2", "via"): (0.24, _SPI0_XTAL + "; the via site (147.9, 163.35)"),
    ("SPI0_MISO", "Y2", "via"): (0.75, _SPI0_XTAL + "; the via site (147.3, 162.05)"),
    ("SPI0_MISO", "Y2", "L3"): (3.05, _SPI0_XTAL),
    ("SPI0_MISO", "C90", "L3"): (0.95, _SPI0_XTAL + "; under the HSE_OUT load capacitor"),
    ("+3V3", "Y2", "via"): (0.255, "the drawn escape of the MCU's supply pin at its south-west corner (recipes.MCU_FAN): a DC rail, the via at (152.4, 159.65)"),
    ("+3V3", "Y2", "F.Cu"): (0.43, "the top-layer stub of that supply escape, 0.25 mm wide: DC", 2),
    ("+3V3", "Y3", "via"): (0.76, "the same supply via, seen from the LSE crystal"),
    ("+3V3", "Y3", "F.Cu"): (0.935, "the same supply stub, seen from the LSE crystal"),
    ("FC_RESET", "Y2", "via"): (0.06, "laid by the mcu tile stage at (152.21, 162.45), before the router held the keep-out; FC_RESET is open and is "
                                      "to be drawn after the west crossing (stage 6 plan): the via moves then and this entry goes"),
    ("FC_RESET", "Y2", "F.Cu"): (0.26, "the 0.5 mm top-layer stub to that via; goes with it"),
    ("FC_RESET", "Y2", "L3"): (0.31, "the L3 lane from that via, 0.29 mm under the courtyard's corner; goes with it"),
    ("BM", "Y3", "L3"): (3.26, "the cell-midpoint trunk of the pack stage, 0.25 mm on L3 diagonally under the LSE crystal: DC, the L2 ground plane "
                               "lies between L3 and the crystal; the router leaves L3 under the crystals open (stage 6 review A3, G1: rule to be decided once)"),
    ("BM", "C89", "L3"): (1.25, "the same BM trunk under the LSE load capacitor"),
    ("BM", "C92", "L3"): (1.31, "the same BM trunk under the LSE load capacitor"),
}
# I2C buses (stage 6 step 4), drawn (recipes_i2c.py, laid by route_recipes.py --i2c after the mcubus stage: first the
# mux U3's fan-out, FAN, in the mux's frame, then the plan, I2C). Rules for this run, a layout call relayed by the
# project's coordinator session on 2026-11-28 (not the owner's own words; a later hand sketch of his wins), measured by
# bus_report.py --check:
# - 0.2 mm lines at 0.2 mm, a hard limit (0.15 only inside the mcu_escape rule area under U18);
# - SCL and SDA of a bus need NOT run as a pair (the side-by-side length is printed, not gated);
# - at most I2C_VIAS vias on the copper path between pads of any two parts of a net, drawn vias counted; the one named
#   waiver above it is I2C_VIA_WAIVER (net -> bound, the two pads, reason): the gate fails when the net holds more than
#   its bound, when the worst pair is another pair than the one named, and when the entry is not needed;
# - not beside a fast or switching line (I2C_FAST: names that hold one of the first tuple, or are one of the second:
#   SPI0 SCK and data, the OSPI lines, the SD card clock, the USB pair, switch nodes, VSOLAR, the FIRE lines; review B
#   F11 added USB, SDMMC1_CK and the SPI0 data lines) closer than I2C_FAST_GAP for more than I2C_FAST_MAX
#   mm, gated on every I2C net, SDA included;
# - no I2C copper in the lanes kept for the FIRE lines, the inhibit lines and FC_RESET (I2C_RESERVED: layer or "via",
#   box in board mm = the lane grown by its 0.2 mm clearance; tested on the copper: a track's edge or a via's land
#   reaching into a box fails, reserved_hits(); crossing/PLAN_SUMMARY.md), which are not routed yet;
# - solid L2 / L4 ground beneath: plane_slot_check.py (no track over a merged-antipad slot);
# - bus capacitance estimate under I2C_PF_MAX (I2C_PF_MM per mm of routed length, about the figure of a 0.2 mm line
#   on L3 between both ground planes, plus I2C_PF_PIN per device pin: an estimate, not a field solve); the rise time
#   printed is 0.8473 x I2C_PULLUP x C (30 % to 70 %), against 300 ns (400 kHz) and 1000 ns (100 kHz).
# No mux channel swap and no pull-up change in this run.
I2C_VIAS = 6
I2C_PAIR_GAP = (0.2, 0.4)
I2C_FAST = (("FIRE", "ENABLE_Heater", "Heater Output", "PWM", "VSOLAR", "BST", "SDRV", "SPI0_SCK", "SPI0_MOSI", "SPI0_MISO", "OSPI", "SDMMC1_CK",
             "USB_DP", "USB_DM", "USB_D+", "USB_D-"), ("SW1", "SW2", "3v3SW", "5vSW"))
I2C_FAST_GAP = 0.31
I2C_FAST_MAX = 5.0
I2C_PF_MM, I2C_PF_PIN, I2C_PF_MAX = 0.13, 10, 400
I2C_PULLUP = 4700.0
I2C_RESERVED = (
    ("L3", (140.0, 141.0, 156.0, 144.8), "FIRE_DEPLOY1_A / 1_B / 2_B + ILM_ARM: L3 lanes y 141.2 to 144.6"),
    ("L3", (153.2, 141.0, 155.7, 152.0), "the door at x 153.4 to 155.5"),
    ("via", (145.5, 141.8, 153.0, 147.5), "the north pocket's via sites"),
    ("L3", (112.0, 184.5, 188.0, 185.5), "INH_EN1 / INH_EN2: L3 y 184.7 to 185.3"),
    ("F", (154.3, 100.4, 171.0, 101.3), "FC_RESET's one F.Cu lane north of USB D- (J16.2 to TP2, review A5)"),
    ("F", (154.3, 100.4, 155.3, 105.3), "FC_RESET's way from J16.2 west of J16.1 up to that lane"),
)


def _seg_box_gap(p, q, x0, y0, x1, y1):
    """Least distance from the segment p-q to the box, 0 when they meet."""
    import math
    t0, t1, inside = 0.0, 1.0, True
    for d, lo, hi, o in ((q[0] - p[0], x0, x1, p[0]), (q[1] - p[1], y0, y1, p[1])):
        if abs(d) < 1e-12:
            inside = inside and lo <= o <= hi
            continue
        a_, b_ = sorted(((lo - o) / d, (hi - o) / d))
        t0, t1 = max(t0, a_), min(t1, b_)
    if inside and t0 <= t1:
        return 0.0

    def pt_seg(c, a, b):
        vx, vy = b[0] - a[0], b[1] - a[1]
        L = vx * vx + vy * vy
        t = 0.0 if L < 1e-18 else max(0.0, min(1.0, ((c[0] - a[0]) * vx + (c[1] - a[1]) * vy) / L))
        return math.hypot(c[0] - a[0] - t * vx, c[1] - a[1] - t * vy)
    cs = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
    pt_box = lambda c: math.hypot(max(x0 - c[0], 0.0, c[0] - x1), max(y0 - c[1], 0.0, c[1] - y1))
    return min([pt_box(p), pt_box(q)] + [pt_seg(c, p, q) for c in cs])


def reserved_hits(tracks, vias, reserved=None):
    """The I2C copper inside a lane kept for later nets, by its copper and not its centre line (stage 6 review B, F4: three
    via lands with their centres just outside the inhibit lane cut it from two lanes to one and the centre test passed).
    A box of I2C_RESERVED is the lane with its 0.2 mm clearance already added: a track of the box's layer whose copper
    (centre line grown by half its width) reaches into it is a hit; a via's land reaching into any box is a hit (a via
    stands on every layer). tracks: (net, "F" / "L3" / "B", (x, y), (x, y), width); vias: (net, x, y, land diameter).
    Returns [(net, what, "track" / "via", how far inside mm)]."""
    out = []
    for lay, (x0, y0, x1, y1), what in (I2C_RESERVED if reserved is None else reserved):
        for n, l, p, q, w in tracks:
            if l == lay:
                g = _seg_box_gap(p, q, x0, y0, x1, y1)
                if g < w / 2 - 1e-6:
                    out.append((n, what, "track", w / 2 - g))
        for n, x, y, d in vias:
            g = _seg_box_gap((x, y), (x, y), x0, y0, x1, y1)
            if g < d / 2 - 1e-6:
                out.append((n, what, "via", d / 2 - g))
    return out


I2C = {
    "I2C1": dict(nets=("SCL1", "SDA1")),
    "I2C0": dict(nets=("SCL0", "SDA0")),
    "BATT": dict(nets=("BATT_SCL", "BATT_SDA")),
    "F0": dict(nets=("F0_SCL", "F0_SDA")),
    "F1": dict(nets=("F1_SCL", "F1_SDA")),
    "F2": dict(nets=("F2_SCL", "F2_SDA")),
    "F3": dict(nets=("F3_SCL", "F3_SDA")),
    "F4": dict(nets=("F4_SCL", "F4_SDA")),
    "F5": dict(nets=("F5_SCL", "F5_SDA")),
    "TOP": dict(nets=("SCL_Top", "SDA_Top")),
    "MUX": dict(nets=("~{MUX_RESET}",)),
}
# I2C nets that are not whole: net -> (the pads left open, why). Each named pad must stand alone and every other pad of
# the net must be in one piece: any other break fails (stage 6 review B, F6: a second break of F2_SCL between the mux and
# the back finger passed while the entry named only the net). An entry for a net that is whole fails. A pad is named
# ref.pin@layer (F.Cu or B.Cu; * for a pad on both).
_J42_FRONT = ("the front finger of J42 (pin 5 F2_SCL, pin 6 F2_SDA) is left off: the two fingers stand in a pocket on F.Cu (the F.Cu track on x 103.2 "
              "with its via at (103.18, 145.48) to the east, ground fingers and their vias north and south) with no legal via site, since a via "
              "there would stand under 1.29 mm from that via (plane web) or in the finger. The bus is whole from the mux to the BACK finger of "
              "the same pin, the pull-up included. Joining the front finger needs earlier copper moved (the F2_PWR via), which this run may not do")
I2C_OPEN = {"F2_SCL": (("J42.5@F.Cu",), _J42_FRONT), "F2_SDA": (("J42.6@F.Cu",), _J42_FRONT)}
# The named waivers above I2C_VIAS: net -> (the most vias it may hold between two parts, the two pads of that worst pair,
# why). Gated in bus_report.py: more vias than the bound fails, a worst pair other than the one named fails, an entry
# for a net that is within I2C_VIAS fails, an entry for a net that is no I2C net fails.
_SDA0_7 = ("SDA0 holds 7 vias between the mux U3.23 and the pull-up R25.1 (limit 6). Layout call of the project's coordinator session, "
           "2026-11-28 19:28Z, recorded as such (not the owner's own words): 7 vias on SDA0, a 100 kHz I2C net, is electrically harmless "
           "and is accepted because it opens the L3 pocket kept for the FIRE lines (stage 6 review B2-3: SDA0's L3 trunk and RF_CE "
           "closed its west apex). SDA0's 53.7 mm L3 trunk (136.4, 155.9)-(150.75, 136.6) is gone; the net goes 35.9 mm round the "
           "east of the radio module instead (B.Cu, L3, then F.Cu west of U49 to its via at (156.65, 143.75)), 2 vias more and 1 less. "
           "Scorecard of stage 6 step 5a (routing/stage6/fire/SCORECARD.tsv): with the trunk moved the three FIRE lines close with 5 / 6 / 5 "
           "vias and 228 mm; with the I2C copper as reviewed none closes within 6 vias once the VBUSP leg is kept (2 of 3 with the leg "
           "cut to 2.1 mm). Needs the short re-review of the I2C change before it lands on main")
I2C_VIA_WAIVER = {"SDA0": (7, ("R25.1", "U3.23"), _SDA0_7)}
# Via keep-clear rules (via_keepout_check.py; stage 6 review B, F7 / F8; layout calls relayed by the project's coordinator
# session on 2026-11-28): a via's land (its copper) keeps VIA_CLEAR mm from the pads of the parts named in VIA_BODY and
# stays out from under their body, never stands between the two pads of a two-pad part closer than VIA_CLEAR to both,
# and keeps VIA_CLEAR from a card-edge finger of another net.
VIA_CLEAR = 0.3
VIA_BODY = ("U13",)      # the radio module: castellation pads under and round the body, lands face the module
CARD_EDGE = ("J40", "J41", "J42", "J43")
# Vias of earlier, reviewed copper that break a rule: (rule, net, x, y) -> (the least distance it may have, the stage
# that lays the via, why). An entry is expected only on a board that holds its stage (as ESCAPE_NAMED below).
VIA_EARLIER = {
    ("finger", "GND", 102.3, 146.3): (0.21, "drops", "the ground via beside J42's finger 5 (F2_SCL), 0.215 mm from it: card-edge copper of stage 5, "
                                            "there before the I2C buses and not moved by them"),
}
# Pads the escape flood (escape_check.py) finds under its least via spot, each a named open item with a way forward:
# pad -> (net, the via spot in mm2 it may not fall under, the stage whose copper makes the entry needed, why). An entry
# is expected only on a board that holds its stage; there, one that is not needed fails the gate.
ESCAPE_NAMED = {
    "J42.5": ("F2_SCL", 0.0, "drops", "the named open item of buses.I2C_OPEN: J42's front finger 5 has no legal via site (owner asked whether the face "
                                      "board ties both rows); with a via kept 0.3 mm from the neighbouring fingers no spot is left at all"),
    "J42.6": ("F2_SDA", 0.036, "i2c", "the named open item of buses.I2C_OPEN: J42's front finger 6, largest via spot 0.0361 mm2 with a via kept 0.3 mm "
                                      "from the neighbouring fingers"),
}
# Pads that ARE walled in by earlier, reviewed copper. Not a waiver and not shown routable: each is an open item that
# needs earlier copper moved. pad -> (net, the via spot in mm2 it may not fall under, the stage whose copper closes the
# wall, what walls it and what would free it). The escape gate prints each as a WALLED-EARLIER line, does not fail the
# build for it, and fails when the pad's via spot falls under the bound, when any pad not listed here is walled in, or
# when a listed pad is no longer walled on a board that holds its stage (the list stays true).
# Islands of a net that reach only each other are walled in together and each is listed (review C2-2).
# (Q11.1, INH_EN3, stood here until the PACK- taps at Q11.2 were laid again round a named via spot north-west of the
# gate: maze_route.N_SPOT, N_DRAWN, N_PAD_KEEP. It passes the escape gate as an ordinary pad.)
# RUN s10c: R136 stands 4.25 mm east (tiles.LATE_MOVE, study r1 SE-A, Michael 2026-12-10 06:43Z), the pocket opened and the gate tie Q3.4 to Q41.4
# is laid, so Q41.4's entry is gone from WALLED_EARLIER. The text below describes the board before that move, which gates_test.py rebuilds
# (r136_back) for the pocket cases; its "No place of R136 changes that" holds for the places run s6y tried, not for this one.
_Q41_POCKET = ("INH_EN3's low-side end: Q41.4 and R136.1 reach only each other in a closed F.Cu pocket, 5.62 mm2 since run s9a (7.27 mm2 before it; PACK_LS pad west, the PACK- pour and source "
               "pads south, the PACK- reference chain's root Q3.1 - R136.2 - (147.16, 172.6) east, R131 / C82 and the BM vias north); a via centre fits only "
               "in a 0.018 mm band between SPI0_SCK on L3 (y 173.35) and the PACK- pour's edge (y 174.468), x 144.480 to 144.775, y 173.950 to 173.968: 0.0051 mm2 with the via's land "
               "clear of the net's own pads (ruling 04:27Z), before run s9a and after it (review S, S2; review C2-2 read 0.027 mm2 with the land on those pads). No place of R136 changes that (late move tried, "
               "stage 6 step s6y); no via in the FET's pad (coordinator ruling 2026-11-29 00:42Z). Freed by earlier copper: the option list in "
               "HANDOFF.md (STATE of the s6y run) and routing/stage6/inh/, waiting for the coordinator's call")
# Run s9a (study step C): THE BOUND OF Q41.4 IS 0.004, THE OWNER'S DECISION (Michael, typed in the project thread 2026-12-08 20:17Z: yes to step C of the
# open-links study, relayed to the run by the lead). It was 0.008, under the 0.0084 mm2 the pocket's largest via spot held. With the protector's three links at U31 laid
# (plan c2: PROT_COUT, PROT_DOUT, PROT_VM) the gate reads 0.0051 mm2 here; run s7x read the same figure with PROT_VM's link U31.3 to C83.1 alone, and
# with the bound at 0.008 the gate refused that link.
# CORRECTED BY REVIEW S (S2, 2026-12-08; text only, run s9c): the 0.0084 mm2 never stood in the band at Q41. It was a sliver 0.065 mm wide between U31's pad
# rows 4.3 mm north of Q41.4 (x 145.935 to 146.000, y 169.571 to 169.879), with a second of 0.0065 mm2 (y 168.716 to 168.929), both reached through a
# 1.65 mm2 F.Cu corridor round (145.35, 168.80). PROT_VM's 1.0 mm line shuts that corridor and the two PROT vias stand where the slivers were. The band at
# Q41 held 0.0051 mm2 before and holds it now: step C did not halve it, and the pocket went from 7.27 to 5.62 mm2. No other bound moved, and this one is no way out for INH_EN3: its links Q3.4 to Q41.4 and
# Q11.1 to R136.1 stay open (SW_OPEN) until earlier copper is laid again.
_Q41_BOUND = ("; bound 0.004 since run s9a by the owner's decision of 2026-12-08 20:17Z (study step C): with the protector's links at U31 laid the pocket's "
              "largest via spot is the band's 0.0051 mm2; the 0.0084 mm2 before them was a sliver between U31's pad rows 4.3 mm north of Q41.4 "
              "(x 145.935 to 146.000, y 169.571 to 169.879), which PROT_VM's line and the two PROT vias took (review S, S2)")
_OWN_PAD = ("no via spot clear of its own pad on earlier copper: %s. Free on the board before the I2C pass and with the I2C copper taken off, walled with it "
            "(%s); coordinator ruling 2026-11-29 04:27Z (a via spot on the net's own surface-mount pad does not count), no copper moved")
WALLED_EARLIER = {
    # (U31.1, PROT_DOUT, stood here until run s9a laid Q5.4 to U31.1: the net is whole and the gate asked for the entry to go.)
    "R177.1": ("FACE3_ENABLE", 0.0, "i2c", _OWN_PAD % ("R177.1 and U41.2, joined, passed by a 0.18 mm2 spot that needs the via's land on a pad; clear of the pads none is left. Since run s7q "
                                                       "(placement proposal C) 0.0056 mm2 of that spot is left: ILM_F3's L3 lane passes 0.64 mm from its centre (measured by run s7q3 with item B, INH_EN3's link, taken off again: B's B.Cu run 0.15 mm from the centre took the rest)",
                                                       "BATT_SCL on L3, BATT_SDA on B.Cu and F0_SDA on F.Cu beside the +3V3 and GND copper round U41")),
}

# Switch control and fault lines (stage 6 step 5), drawn (recipes_sw.py, laid by route_recipes.py --sw after the I2C
# pass, group by group). Rules, measured by bus_report.py --check:
# - 0.2 mm lines at 0.2 mm, a hard limit in the plan (0.15 only inside the mcu_escape rule area under U18);
# - every net whole (SW_OPEN names the ones that are not, with the reason; an entry for a whole net fails);
# - at most SW_VIAS vias on the copper path between pads of any two parts of a net, drawn vias and the MCU's escape
#   vias counted (4 or fewer is preferred and printed, not gated). A net in SW_CHAIN is a shared line over many parts
#   (the open-drain fault line over the e-fuses, a slow wired-AND): there the limit holds for every link of the chain,
#   that is for each edge of the tree that joins all its parts with the fewest vias, and the count from the MCU's
#   pin to the farthest part is printed;
# - an ILM line (an analog current-monitor output into the ADC U50 or the MCU) does not run beside a switching or
#   clocked line (SW_NOISY: names that hold one of the first tuple, or are one of the second; ILM lines themselves
#   excepted) closer than SW_NOISY_GAP for more than SW_NOISY_MAX mm, summed per neighbour;
# - solid L2 / L4 ground beneath: plane_slot_check.py; no I2C rule is loosened: a FIRE line or the heater enable beside
#   an I2C line is still measured by the I2C gate above (I2C_FAST).
# The FIRE lines run in their reserved way (crossing/PLAN_SUMMARY.md: the north pocket's via sites, L3 lanes west
# under the radio module): SDA0's L3 trunk was moved off the pocket's west apex for it (I2C_VIA_WAIVER above; stage 6
# step 5a, variant (b) of the coordinator's ruling of 2026-11-28 19:28Z, chosen by the scorecard in
# routing/stage6/fire/SCORECARD.tsv). The top-layer way west out of U18's pins 3 to 5 is shut by a capacitor pad and a
# ground via, so each line leaves by the MCU's fan-out vias, changes to the pocket by two vias, runs on L3 to the
# void in the VBUSP L5 pour at (131..133, 128), and goes on to its driver on B.Cu. The I2C gate still keeps I2C
# copper out of the reserved boxes.
# Step 5b (stage 6 review C): the FIRE lines were planned again TOGETHER with PAYLOAD_BATT_ENABLE and ILM_PAYBATT, whose
# short ways through the MCU's west door the first FIRE plan had taken (C-1); those two are laid with them (group
# PAYBATT). The three vias in the pour's void stand at (130.55, 128.35), (131.75, 127.85) and (133.05, 127.95): the L5
# leg north of them is 2.9 mm again (C-5); a FIRE line is planned dearer within 0.56 mm of another FIRE line, so
# FIRE_DEPLOY1_B and 2_B keep 0.35 mm or more wherever they run side by side (C-6). PAYLOAD_PWR_ENABLE was tried with
# them and has no way within 6 vias, with or without the FIRE lines (7 vias alone on the board without them).
# Step 5c: ILM_ARM and the link U45.6 to U46.6 of ~{EFUSE_FLT} are planned with them (seven nets, one plan:
# routing/stage6/fire/plans/door_e3.json) on the board with R169 moved. The void holds FIRE_DEPLOY2_B at (131.75, 127.85),
# FIRE_DEPLOY1_B at (133.05, 127.95) and ILM_ARM at (130.55, 128.35); FIRE_DEPLOY1_A is kept out of it and goes round.
# A FIRE line is planned dearer within 0.61 mm of another, so two of them keep 0.45 mm outside the MCU's escape area.
# Run s6z (the remaining enables and fault lines, planned together: FACE0 to FACE4_ENABLE, PAYLOAD_PWR_ENABLE, ENABLE_Heater, INH_EN1 / 2 and
# the whole fault chain): three whole nets are laid as group ENABLES (plan routing/stage6/sw/plans/enables_zA.json): FACE0_ENABLE, ENABLE_Heater
# and FACE4_ENABLE. The rest stays open, measured on the planner's maps (HANDOFF.md, STATE of the s6z run): west of the MCU a line of these nets
# crosses within 8 vias only by the single-file way north of the board (via sites (168.8, 102.0), (163.7, 108.8), (148.7, 107.7), (141.75,
# 104.0)), which holds ONE line: FACE4_ENABLE has it; the fault chain's link from its west half to its east half wants the same way (4 vias).
SW_VIAS = 6
# A slow DC or logic line may hold more than SW_VIAS vias between two parts only with a named, bounded entry here (ruling of the project's
# coordinator session, 2026-11-29 00:42Z: the remaining enables and fault lines are DC or slow logic; their limit is raised to SW_VIAS_MOST as
# named waivers per net, recorded as routing debt with the count, rather than moving parts): net -> (the most vias it may hold between two
# parts, never over SW_VIAS_MOST; the count measured when it was laid; why). An entry for a net that holds SW_VIAS or fewer fails, and so does
# an entry for a net of no group in SW.
SW_VIAS_MOST = 8
# Michael's ruling of 2026-12-10 (relayed by the project's coordinator session as his): 0.15 mm track and 0.15 mm clearance for the NAMED OPEN NETS
# ONLY; 0.2 mm stays for every other net. NARROW_NETS are the nets with an open link after run s10b's unit 2 (the ground fingers' GND left out: they
# stay open by the agreement of 12-08, and the rule would reach every ground via and pad). FC_V3.2_Hub_Core.kicad_dru names exactly these nets in its
# rule NARROW_RULE (track width 0.15 mm; clearance 0.15 mm to any copper but a pour, whose own clearance stands), and bus_report.py --check fails
# when the two differ. The planner lays a planned line of these nets 0.15 mm wide at 0.15 mm (planner/cal.py, gridr.py, check.py).
NARROW_NETS = ("BIAS_BAT", "INH_EN1", "INH_EN2", "INH_EN3", "SW_COM", "ILM_F0", "ILM_F1", "ILM_F4", "TS", "FDCAN1_RX", "FDCAN1_TX", "SPARE_PA4", "F2_SCL", "F2_SDA", "FACE2_ENABLE", "FACE3_ENABLE", "FC_RESET", "ILM_HEATER", "Net-(IC3-EVI)", "PAYLOAD_PWR_ENABLE", "RX0", "TX0", "TX1", "WDT_WDI", "~{3v3_RESET}", "~{CHG_INT}", "~{EFUSE_FLT}")
NARROW_WIDTH = 0.15
NARROW_RULE = "open nets at 0.15 mm (Michael 2026-12-10)"
NARROW_ZONE = "A.Type != 'Zone' && B.Type != 'Zone'"      # the clearance rule's condition begins with this (review W, W1)
SW_VIA_WAIVER = {
    # run s7q (placement proposal D): the solar-side inhibit gate Q9.1 joined to Q8.1 round the north-east of the board
    "INH_EN1": (8, 8, "slow logic, coordinator 00:42Z; placement proposal D. Q7.1 to Q9.1, 83.7 mm new: six vias of the link Q9.1 to Q8.1 and the two of "
                      "Q8.1 to Q7.1. A static inhibit drive (DC); routing debt, 8 vias; the 46 mm F.Cu way walls four SOL_G pads (run s7r, build b3)"),
    # run s7w (plan pe on the board of plan pb): the MCU's pin U18.84 joined to the fault pin of the face 5 e-fuse U43.6, the first link of the chain's MCU end
    "~{EFUSE_FLT}": (7, 8, "slow open-drain logic with a 10 k pull-up, coordinator 00:42Z. U18.84 to U43.6: 7 vias on the chain's worst link (measured, run s7u build b1 and "
                           "run s7w), the MCU's escape via and six more; every other laid link of the chain holds 6 or fewer; routing debt, 7 vias. Run s10b: the link U49.4 to "
                           "U18.84 (plan e1, 2 vias) joins the pull-up's piece to the MCU's; the chain's worst link is still U18.84 to U43.6 at 7, under Michael's "
                           "allowance of 11-30 (8 vias on enable and fault lines). Run s11b: U48.6 joins the chain at its south-west end (plan p2, 67.2 mm, 5 new vias, "
                           "6 on the link); the worst link is still U18.84 to U43.6 at 7; from U18.84 to the farthest part, now U48.6, 23 vias in series (19 to U41.6 before)"),
    "FACE4_ENABLE": (8, 8, "U18.60 to R178.1 / U42.2, 155.7 mm: the MCU's escape via and seven more, round the north of the board (the only way "
                           "within 8 the planner's maps hold). A static enable of the face 4 e-fuse; routing debt, 8 vias"),
}
SW_NOISY = (("FIRE", "ENABLE", "INH_EN", "Heater Output", "DEPLOY", "PWM", "VSOLAR", "BST", "SDRV", "SPI0_SCK", "OSPI", "SCL"), ("SW1", "SW2", "3v3SW", "5vSW"))
SW_NOISY_GAP = 0.31
SW_NOISY_MAX = 5.0
# The FIRE lines and the ARM current-limit line keep out of every inductor's courtyard and FIRE_SW_GAP mm from switch-node
# copper (SW_NOISY's second tuple) on a shared layer: fire_keepout_check.py, run by escape_gate.sh (review C2, C2-3; rulings
# of the project's coordinator session, 2026-11-29 00:42Z and 01:17Z). The courtyard rule holds on the inductor's own side
# always, and on any other layer unless every ground plane layer (FIRE_PLANES) between it and the inductor's field is solid
# under the footprint: the gate measures the filled GND pours inside the courtyard and takes a plane as solid only when
# no more than FIRE_PLANE_VOID mm2 of it is open there (0: any antipad, slot or void counts).
# The enables of run s6z are held to the same rule (coordinator's note of 2026-11-29 02:33Z: no new run under an inductor or by a switch node
# without a solid plane between); their plan keeps them out of every inductor's courtyard on all layers, so none needs a named entry.
# INH_EN3, ~{CHG_INT} and ~{EFUSE_FLT} are held to it since run s7q3 (review I, F3; coordinator 2026-11-29 12:20Z): the fault line's link of run
# s7q was planned with the inductor bar off and no gate saw it under L5. What they break today is named and bounded in FIRE_KEEP_NAMED.
FIRE_KEEP_NETS = ("FIRE_DEPLOY1_A", "FIRE_DEPLOY1_B", "FIRE_DEPLOY2_B", "FACE0_ENABLE", "ENABLE_Heater", "FACE4_ENABLE", "FACE1_ENABLE", "FACE5_ENABLE", "ILM_PAY3V3", "ILM_F5", "ILM_F3", "ILM_F2", "INH_EN1", "INH_EN2", "INH_EN3", "~{CHG_INT}", "~{EFUSE_FLT}")
FIRE_SW_GAP = 1.0
FIRE_PLANES = ("L2_GND", "L4_GND")
FIRE_PLANE_VOID = 0.0
# The keep zone of an inductor is its courtyard and FIRE_COURT_MARGIN mm round it (review F, F1: a run 0.005 mm outside the line was no run to the
# gate). 0.25 mm is a policy figure: the courtyard line of these inductors is a drawing clearance and no edge of the field. Measured on the board
# (review G, G5), it stands 0.215 to 0.365 mm outside the nominal body, per side from the least: L1 0.215 / 0.295 / 0.295 / 0.345, L4 0.295 / 0.315 /
# 0.315 / 0.365, L5 0.285 / 0.295 / 0.315 / 0.345. The body is an estimate: the footprints draw no body outline, so it is the size in the footprint's
# name (7.1 x 6.5 mm) centred on the pads. The zone so ends about as far outside the line as the body stands inside it; 0.25 mm is also the gap
# of a neighbouring FIRE lane, so a run in the first lane beside a courtyard is counted and one a lane further is not. The plane voids are measured
# as far as a run in the zone can see (FIRE_PLANE_MARGIN round the zone) and are not cut off at the courtyard line (review E, E1).
FIRE_COURT_MARGIN = 0.25
FIRE_PLANE_MARGIN = 1.0      # mm round a run's copper in which a plane must be whole to stand between the run and an inductor: FIRE_SW_GAP, a void being a window on the switch node
# Runs of reviewed copper that break the rule: (net, "courtyard", inductor, layer) or (net, "switch node", switch-node net) ->
# the bounds the run may not pass (mm of track and vias in the keep zone; court: the least distance in mm the run's copper keeps outside the
# courtyard line, without it the run may reach inside; gap: the least distance to switch-node copper), the stage that lays it, the reason.
_FIRE_L4 = ("FIRE_DEPLOY1_A's F.Cu way past buck inductor L4 and its via there, 0.250 mm from switch node pad L4.2 (0.028 pF, 14 to 28 mV on the "
            "high-impedance input, computed): to be re-laid at the next FIRE re-plan, review C2 C2-3, coordinator ruling 2026-11-29 00:42Z")
_FIRE_L4_UNDER = ("under buck inductor L4 with no solid ground plane between (one solid plane within FIRE_PLANE_MARGIN of the run is enough, coordinator ruling "
                  "2026-11-29 02:33Z; FIRE_DEPLOY2_B's B.Cu run there has both and needs no entry): %s; held until the FIRE re-plan, ruling 01:17Z")
_FLT_L5 = "pending the owner's yes (review I F2): coupled noise under 10 mV against 2.3 V margin, estimate"
FIRE_KEEP_NAMED = {
    # measured 8.23 mm in the keep zone (7.73 mm of it inside the courtyard line), the planes open by 0.4237 mm2 within 1 mm of the run
    ("FIRE_DEPLOY1_B", "courtyard", "L4", "B.Cu"): dict(length=8.24, vias=0, stage="sw", why="FIRE_DEPLOY1_B's B.Cu run " + _FIRE_L4_UNDER % "L2 and L4 are both open 0.50 mm "
                                                        "from it, at the joined antipads of three +3V3 vias at the courtyard's north-west corner"),
    # review F, F1 (coordinator's instruction of 2026-11-29 08:29Z: a named entry). Measured: 8.18 mm in the keep zone, none of it inside the
    # courtyard line, copper 0.005 mm outside the line, the planes open by 1.2846 mm2 within 1 mm of the run. It cannot move south: VSOLAR runs
    # 0.25 mm from it there.
    ("FIRE_DEPLOY1_A", "courtyard", "L4", "B.Cu"): dict(length=8.19, vias=0, court=0.005, stage="sw", why="FIRE_DEPLOY1_A's B.Cu run at y 132.0 clears L4's courtyard by 5 um "
                                                        "(courtyard edge y 131.895) with no solid ground plane between: L2 and L4 are both open 0.30 mm from it, at the antipads of two "
                                                        "F1_SCL vias; re-lay at the next FIRE re-plan"),
    # review I, F2 / F3 (coordinator 2026-11-29 12:20Z): the inductor rule now holds INH_EN3, ~{CHG_INT} and ~{EFUSE_FLT} too. The fault line's link
    # U42.6 to U39.6 (run s7q, group S7PD) was planned with the inductor bar off and breaks it four times at L5: named and bounded at what stands, so
    # the board passes today and anything new or worse fails. Measured (run s7q3): 1.64 mm on B.Cu and 9.38 mm on L3 in L5's keep zone (1.28 and
    # 9.08 mm inside the courtyard line), and the via at (139.25, 120.65), whose F.Cu land stands inside L5's courtyard 0.550 mm from 5vSW copper.
    # Its 8.23 mm on B.Cu under L4 needs no entry: L2 and L4 are solid within 1 mm of it (one-plane reading).
    ("~{EFUSE_FLT}", "courtyard", "L5", "B.Cu"): dict(length=1.65, vias=0, stage="sw", why=_FLT_L5),
    ("~{EFUSE_FLT}", "courtyard", "L5", "L3_SIG"): dict(length=9.39, vias=0, stage="sw", why=_FLT_L5),
    ("~{EFUSE_FLT}", "courtyard", "L5", "F.Cu"): dict(length=0.0, vias=1, stage="sw", why=_FLT_L5),
    ("~{EFUSE_FLT}", "switch node", "5vSW"): dict(length=0.0, vias=1, gap=0.55, stage="sw", why=_FLT_L5),
    # the other run the wider rule counts, on the reviewed copper of main and of every board since the charger tile was drawn: the charger's
    # interrupt line leaves U37.21 beside the charger's own switch node SW2. Not accepted by anyone yet: named so the gate holds it where it is.
    ("~{CHG_INT}", "switch node", "SW2"): dict(length=5.51, vias=1, gap=0.243, stage="power", why="the charger's open-drain interrupt line runs 5.50 mm and holds one via within 1 mm of "
                                               "SW2 copper, 0.243 mm at the least, from U37.21 to its pull-up R153 inside the charger's tile (earlier, reviewed copper; counted since "
                                               "the inductor rule was widened, review I F3; routing debt, no owner's call yet)"),
}
# ILM_ARM left the group on 2026-11-29: it stays local (U45.7 to R169.1, the tile's own 1.15 mm link) and no longer goes to the MCU (owner's
# decision relayed 07:07Z, tools/ilm_arm_local.py). FIRE_DEPLOY1_A was planned again on the board without ILM_ARM's run (run s7r, plan
# routing/stage6/sw/plans/s7r_f13.json): 6 vias, 0.45 mm or more from the other FIRE lines outside the MCU's escape area. It is outside every
# inductor's courtyard line, but only just (review F, F1): its B.Cu run at y 132.0 clears L4's courtyard edge (y 131.895) by 0.005 mm, 8.18 mm of it
# lie within 0.25 mm of the line, and L2 / L4 have voids within 1 mm of it, so the gate counts it as a run in L4's keep zone (FIRE_KEEP_NAMED). It
# also runs 9.2 mm beside the VSOLAR trunk at 0.25 mm (review F, F2): 146 mV onto the line when it is Hi-Z for an instant 20 V step of VSOLAR,
# 7.8 times under the 1.13 V EN threshold (an estimate, by the field solver of the review).
# The three FIRE lines and RF1_RST hold a double escape at their MCU pads (recipes.py, mcu_stm32u575: a second barrel joined on F.Cu and L3).
# INTENTIONAL: tolerance to one cracked via (coordinator 2026-11-29 11:15Z). The loop at the pad is no fault and the second barrel is not to
# be taken off; the vias on the net are 7 / 7 / 6 for the FIRE lines and 5 for RF1_RST.
# Gate (review I, F5; bus_report.py --check, double_escape): each net here keeps two escape barrels at its MCU pad, joined on F.Cu and again
# off it (the L3 strap). Run s7q's first board (98c2627) had taken the second barrel off all four and no gate saw it.
# net -> None when either barrel alone carries the line, or the reason why the line hangs on one of them. Measured by the gate (run s7q3):
# FIRE_DEPLOY2_B and RF1_RST run on from the strap's layer, so either barrel carries them. FIRE_DEPLOY1_A and FIRE_DEPLOY1_B leave on B.Cu
# from the deeper barrel, below the strap: the pair covers a crack between F.Cu and L3, and a crack of the deeper barrel between L3 and
# B.Cu opens the line. That is the reviewed copper of main (recipes.py), not a change of this run; whether the two lines should leave
# on L3 or the first barrel be joined on B.Cu too is a call for the next FIRE re-plan.
_B_LEAVE = ("the line leaves on B.Cu from the deeper barrel, below the L3 strap: the two barrels cover a crack between F.Cu and L3 only (reviewed copper of main; "
            "open item for the next FIRE re-plan, review I F5)")
DOUBLE_ESCAPE = {"FIRE_DEPLOY1_A": _B_LEAVE, "FIRE_DEPLOY1_B": _B_LEAVE, "FIRE_DEPLOY2_B": None, "RF1_RST": None}
SW = {
    "FIRE": dict(nets=("FIRE_DEPLOY1_A", "FIRE_DEPLOY1_B", "FIRE_DEPLOY2_B")),
    "PAYBATT": dict(nets=("PAYLOAD_BATT_ENABLE", "ILM_PAYBATT")),      # the nets of the payload battery switch U49 that share the MCU's west door with the FIRE lines: planned with them (review C-1)
    # run s6z: the enables that close whole within the via bounds; run s7r: FACE1_ENABLE, through the via site in the VBUSP pour's void at
    # (130.55, 128.35) that ILM_ARM's run to the MCU held
    "ENABLES": dict(nets=("FACE0_ENABLE", "ENABLE_Heater", "FACE4_ENABLE", "FACE1_ENABLE", "FACE5_ENABLE")),      # FACE5_ENABLE: run s7q, placement proposal A (TP47 beside R153, tiles.LATE_MOVE)
    # run s7r: the links of the inhibit drives that close beside their parts (Q7 / Q8 / R134; Q42 / Q43 / Q10 / R135); the long links to the
    # inhibit connectors J8.2 and J29.2 have no way within 8 vias yet (SW_OPEN)
    # run s7u: INH_EN3 joins the group with its one laid link (Q41.4 to R136.1, inside the pocket both pads share); its other pads are named in SW_OPEN
    "INH": dict(nets=("INH_EN1", "INH_EN2", "INH_EN3")),
    # runs s7a / s7r: the current-monitor lines that close whole within SW_VIAS. ILM_PAY3V3 with BATT_SDA's via moved and R168 moved 0.1 mm
    # (tiles.R168_IN); ILM_F5 from the MCU's PD11 (pin set B, tools/ilm_f5_pd11.py: FIRMWARE reads face 5's current on ADC4 channel 15).
    # ILM_F2: run s7u (plan pa on Package 2, BATT_SCL, BATT_SDA and F4_SDA laid again for it): U50.1 to U40.7 with FACE2_ENABLE's via spot and R186.2's held.
    "ILM": dict(nets=("ILM_PAY3V3", "ILM_F5", "ILM_F3", "ILM_F2")),      # ILM_F3: run s7q, placement proposal C (R165.1 to U50.2 by the L3 lane the fault link U41.6 to R186.2 would want)
    # review F, F5: the e-fuses' shared open-drain fault line, a chain (SW_CHAIN), in a group so that its via rule is held by the gate: at most
    # SW_VIAS vias on every link of the chain, up to SW_VIAS_MOST only with an entry of SW_VIA_WAIVER (coordinator, 2026-11-29 00:42Z). Its laid
    # links (U39 / U42 / U45 / U46 / U47) hold 3 vias at most (U39.6 to U45.6); the pads not yet joined are named in SW_OPEN.
    "FAULT": dict(nets=("~{EFUSE_FLT}",)),
    # run s7x (plan a2 on the board of run s7w, that copper frozen): the gate, bias, sense and inhibit-switch nets of the pack, inhibit and solar sheets that
    # the planner laid (stage 6 step 5, second half: PLAN.md). In a group so that the gate holds each to "whole, or open only at the pads SW_OPEN names" and to
    # SW_VIAS between two parts; they are no switch control lines and none of the beside-rules names them. Laid: 24 links of 16 nets, 155 mm, 13 vias; the most
    # between two parts is 4 (RBF_IN J30.1 to D20.3), then 3 (SW_COM), 2 (HS2_G, HS3_G, SOL_G2). Not laid, so in no group yet: BIAS_BAT, TS.
    # Run s9a (plan c2, every other net's copper frozen, the bound of Q41.4 at 0.004): the protector's three links at U31 join the group: PROT_COUT
    # U31.2 to Q6.4 (13.9 mm, 2 vias), PROT_DOUT Q5.4 to U31.1 (7.9 mm, 2 vias) and PROT_VM C83.1 to U31.3 (1.0 mm of F.Cu). All three nets are whole.
    # Run s9b (plan f1): HS4_G Q38.4 to Q43.3 (9.4 mm, 2 vias) and SOL_G3 R152.1 to Q40.4 and R150.2 to Q40.4 (4.0 and 8.1 mm of F.Cu) are laid where PACK-'s
    # north-east L3 run stood (SW_WHOLE below). Both nets are whole.
    # Run s11b (plan p2, group S11B, on a base with the F.Cu pieces of F0_SDA and BATT_SDA in the neck north of BT13.1 taken off and laid again by the same
    # plan; Michael's typed call of 2026-12-12 04:02Z: BIAS_BAT first): BIAS_BAT R133.2 to D20.1, the battery leg of the diode-OR that biases the RBF and
    # inhibit chain (tools/inhibit_bias_or.py), 17.3 mm of F.Cu at 0.15 mm, no via. The net is whole. Still not laid, so in no group yet: TS.
    "SENSE": dict(nets=("BIAS_BAT", "BIAS_SOL", "HS1_G", "HS2_G", "HS3_G", "HS4_G", "PROT_COUT", "PROT_DOUT", "PROT_VC", "PROT_VDD", "PROT_VM", "RBF_IN", "SOL_G", "SOL_G2", "SOL_G3",
                        "SOL_PD", "SOL_PD2", "SOL_PD3", "SW_COM")),
    # run s7x (plan c1, every other net's copper frozen): FC_RESET from the button SW2 to the test point TP2 and the debug header J16.2, by the F.Cu way
    # kept for it since review A5 (I2C_RESERVED) and 50.2 mm on L3. In a group so that the gate holds it to its one named open piece and to SW_VIAS.
    "RESET": dict(nets=("FC_RESET",)),
    # run s7z (plan a1, every other net's copper frozen): the four links the open-links study found to close on the frozen board with the bars as
    # they stood: the LED links D1.1 to R4.1, R3.1 to D2.1 and R80.2 to D3.2 (0.95 mm of F.Cu each) and the charger's status line ~{CHARGE} from its
    # pull-up R70.2 to the MCU's pin U18.7 (45.9 mm, 3 new vias; 6 between U18 and U37, the limit). In a group so that the gate holds each to
    # "whole" and to SW_VIAS between two parts; they are no switch control lines and none of the beside-rules names them.
    "STATUS": dict(nets=("Net-(D1-K)", "Net-(D2-K)", "Net-(D3-A)", "~{CHARGE}")),
    # run s9b (plan f1: every other net's copper frozen but PACK-'s north-east L3 run, which the plan lays again, SW_WHOLE below): RX0 from the MCU's pin U18.69
    # to the LED D2.2 (67.5 mm, 6 new vias; 6 between U18 and D2, the limit, so no entry). In a group so that the gate holds it to its one named open pad
    # and to SW_VIAS; it is a UART line and none of the beside-rules names it. ROUTING DEBT (review T, T2): an LED tap, the first copper to take off if room is needed
    # (SW_OPEN's entry carries the note).
    # Run s10a (plan a4, joint: SDA1 and ~{MUX_RESET} of the I2C plan laid again, every other net's copper as it stood): RX1 from the MCU's pin U18.24 to the
    # payload connector's pin J18.10 (36.9 mm, 3 vias; 4 between U18 and J18) joins the group, whole.
    # Run s10b (plan n2, the 0.15 mm class of NARROW_NETS, frozen): TX0 from the MCU's pin U18.68 to the payload connector's pin J18.5 (86.6 mm at 0.15 mm,
    # 2 vias; 3 between U18 and J18) joins the group; its LED tap D1.2 stays open (SW_OPEN).
    # Run s10c (plan p1, frozen, Michael's calls of 12-10 06:43Z: the UART LEDs D1 / R4 and D2 / R3 under J18): RX0's LED route U18.69 to D2.2 (67.5 mm,
    # 6 vias, review T's debt) is off; RX0 J18.6 to D2.2 and TX0 J18.5 to D1.2 are laid (0 and 4 vias between two parts; TX0 is whole). RX0's MCU pin
    # U18.69 is open (SW_OPEN).
    # Run s10e (plan r1, group S10E, frozen, RX0 alone beside TX0 as laid; Michael's typed ruling of 2026-12-10 21:14Z): RX0 from the MCU's pin U18.69 to the
    # payload connector's pin J18.6 (93.3 mm at 0.15 mm: F.Cu 7.8, L3 32.7, B.Cu 52.8; 4 vias, 4 between U18 and J18, no via entry), so RX0 is whole and
    # UART0 reaches J18 in both directions. Its via at (174.85, 163.70) joins four ground vias' antipads into one L5 slot of 4.61 mm2, over the 4.0 mm2
    # bound: the one slot named for a plan, the owner's exception (plane_slot_check.NAMED). Run s10d's ten plans without that entry found no way.
    "UART": dict(nets=("RX0", "RX1", "TX0")),
    # run s10c (plan p1): the spare test pads TP44, TP45, TP46, moved beside the MCU (tiles.LATE_MOVE), joined to U18.95, U18.96, U18.29 (0, 5 and 0 vias
    # between two parts). In a group so that the gate holds each whole and to SW_VIAS.
    "TESTPADS": dict(nets=("FDCAN1_RX", "FDCAN1_TX", "SPARE_PA4")),
    # run s10b (plan n2): the charger's interrupt ~{CHG_INT} from its pull-up R153.2 to the MCU's pin U18.47 (31.8 mm at 0.15 mm, 3 vias; 6 between U18 and U37,
    # the limit). In a group so that the gate holds it whole and to SW_VIAS; a slow open-drain line.
    "CHG": dict(nets=("~{CHG_INT}",)),
}
# Nets that a group of recipes_sw.py lays copper of and that stand in no group of SW: net -> (the vias on the net, why). The via walk of bus_report.py reads
# track ends only, and such a net holds copper of an earlier stage that the walk cannot read (a pour over several pads), so the gate holds the net whole by
# KiCad's own connectivity and holds the count of its vias to the figure here: more fails, and fewer fails too until the entry names the new count (review T,
# T3: the count was printed and not held). An entry for a net of a group in SW fails. recipes_sw.OFF may name copper only of a net here or in a group of SW
# (route_recipes.py, review T, T1).
SW_WHOLE = {
    "PACK-": (6, "run s9b (study step D, the owner's decision of 2026-12-08 20:17Z): the pack stage's L3 run from Q11.2 to Q43.2 (14.4 mm, 2 vias) walled HS4_G and SOL_G3. recipes_sw.OFF takes it off with its F.Cu ends (32.1 mm, 2 vias) and group S9B lays the two links again: Q11.2 to Q10.2 (26.6 mm, 4 vias) and Q43.2 to Q10.2 (9.0 mm of F.Cu). PACK- is the reference of the inhibit drivers; its pour over Q41 and Q3 is no track end, so the via walk cannot hold it. 6 vias between Q11.2 and D21.2, all six in series: 4 new, 2 standing on the south L3 run, which is not moved. Any one open inhibits the solar input (review T, T5): a later plan adds no seventh"),
}
SW_CHAIN = ("~{EFUSE_FLT}",)
# An enable that switches a load (a face e-fuse, the payload rail, the heater) does not run beside an ILM line or an I2C clock closer than
# SW_NOISY_GAP for more than SW_NOISY_MAX mm, summed per neighbour: its edge would couple into the analog current monitor or the clock.
SW_LOAD = lambda n: (n.startswith("FACE") and n.endswith("_ENABLE")) or n in ("PAYLOAD_PWR_ENABLE", "ENABLE_Heater")
SW_LOAD_QUIET = ("ILM", "SCL")
# Nets of SW that are not whole: net -> (the pads left open, why), as I2C_OPEN: each named pad must stand alone and every other
# pad of the net must be in one piece, so any other break fails (stage 6 review C-3: with the entry naming only the net, a
# second break of ILM_ARM between U45.7 and R169.1 passed). An entry for a net that is whole fails. A pad is named
# ref.pin@layer. A tuple of pads in place of a pad names a laid piece that is not joined to the rest yet (run s7j: the plan for the
# fault chain and INH_EN3 holds several): those pads must be one piece by themselves, no more and no fewer. No entry uses it yet.
# Empty since stage 6 step 5c: ILM_ARM, the one entry, is laid. It was open at U18.25 because at the e-fuse U45 it shared the
# one 0.73 mm F.Cu lane north of R169 with U45.6 ~{EFUSE_FLT} (planned together the two did not close: review C-4, planner
# run d3). R169 now stands 0.35 mm further west (tiles.R169_SHIFT, a late move; coordinator's ruling of 2026-11-28 22:04Z):
# ~{EFUSE_FLT} leaves pin 6 by a via between R169's pad 1 and the ARM_RAIL track, ILM_ARM takes the lane. ILM_ARM's 5-via
# way of step 5a through the VBUSP L5 leg never was a way (it cuts the leg to 2.3 mm, limit 2.8: review C-2): the line now
# takes the third via site in the pour's void, and FIRE_DEPLOY1_A goes round the void on F.Cu with 6 vias instead of 5.
SW_OPEN = {
    "INH_EN1": (("J8.2@F.Cu",), "run s7r: the link from R134.1 to the inhibit connector J8.2 has no way within 8 vias on this copper (the crossing west of the MCU); "
                                "run s7q: the link Q9.1 to Q8.1 is laid round the north-east (83.7 mm, SW_VIA_WAIVER)"),
    "INH_EN2": (("J29.2@F.Cu",), "run s7r: the link from R135.1 to the inhibit connector J29.2 has no way within 8 vias on this copper (the crossing west of the MCU)"),
    "~{EFUSE_FLT}": (("U38.6@F.Cu",),
                     "runs s6z / s7r / s7q: the links U39.6 / U42.6 / U45.6 / U46.6 / U47.6 are laid (one piece); run s7u: the pull-up R186 with U40 / U41 / U44 / U49 is a second laid "
                     "piece; run s7w: the MCU's pin U18.84 with U43.6 is a third (its via stands at (177.50, 131.20): at (177.50, 131.35), build b1, it cut the VBUSP leg on L5 to 2.6 mm; the planner's "
                     "loop now reads the leg gate); run s7z: U39.6 to U43.6 is laid (56.3 mm, 3 vias, plan b1 with the via web at DRC's reading and plan pa's ten via boxes "
                     "off), so the MCU's piece and the first are one. The two pieces, U38.6 and U48.6 are not joined yet (3 links open: U49.4 to U18.84, U48.6 to U18.84, U38.6 to U48.6): "
                     "the chain's west and east halves want the single-file way north of the board that FACE4_ENABLE holds (HANDOFF.md, STATE of the s6z run). "
                     "Run s10b (plan e1, group S10B; review V, V1): U49.4 to U18.84 is laid (77.4 mm, 2 vias; L3 43.4, B.Cu 34.0) in the corridor the TP6 link of "
                     "run s10a held, so the pull-up's piece and the MCU's are one; 2 links open: U48.6 to U18.84, U38.6 to U48.6. "
                     "Run s11b (plan p2, group S11B, laid after BIAS_BAT; Michael's typed call of 2026-12-12 04:02Z): U48.6 is joined to the MCU's piece; 1 link open: U38.6 to U48.6"),
    # run s7x, plan a2: the links of group SENSE the planner found no way for (frozen copper, 6 vias at most); run s9b laid HS4_G's and SOL_G3's
    "SW_COM": (("J15.1@F.Cu",), "run s7x: J8.1, J29.1 and J30.2 are one laid piece; run s10a (plan a4): J30.2 to D21.1 is laid (71.0 mm, 3 vias; F.Cu 56.2, L3 14.9), so D21.1 is "
                                "part of that piece; the link J15.1 to D21.1 (26.4 mm apart) has no way on this copper, also across other lines"),
    "FC_RESET": ((("C94.1@F.Cu", "R1.2@F.Cu", "U18.14@F.Cu"),),
                 "run s7x: SW2.A, SW2.A', TP2.1 and J16.2 are one laid piece (2 vias between SW2 and TP2); the MCU's pin U18.14 with its pull-up R1 and capacitor C94 "
                 "is the other. The link between them (40.9 mm apart, across the MCU's west side) has no way within 6 vias on this copper, and none within 8 "
                 "(plans c1 and c2): THE BUTTON, THE TEST POINT AND THE HEADER DO NOT REACH THE MCU YET"),
    "INH_EN3": (("J15.2@F.Cu", "Q11.1@F.Cu"), "run s10c (plan p1): R136 stands out of the strip between the series FETs (tiles.LATE_MOVE, study r1 SE-A) and the "
                                               "gate tie Q3.4 to Q41.4 and R136.1 to Q3.4 are laid (3 vias between Q3 and R136); J15.2 and Q11.1 have no way on this "
                                               "copper, also at 8 vias (plan p2)"),
}
