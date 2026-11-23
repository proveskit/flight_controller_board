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
# tolerance bus_report.py allows), the most they may differ in length pad to pad, the longest run one line may make
# away from the other at one place (the split to two parts that do not stand side by side is such a run), and the
# vias one line may hold pad to pad: the drawn escape at the MCU and two more (stage 6 plan: at most 2 per line, both
# lines change layer together). bus_report.py measures them; a pair named in PAIR_OPEN is listed with its reason
# while it is not whole and fails once it is whole and out of rule.
PAIRS = {"USB": dict(nets=("USB_DM", "USB_DP"), gap=0.2, tol=0.03, skew=1.0, alone=2.0, vias=3)}
PAIR_OPEN = {"USB": "the pair is drawn from the MCU to the end of its escape only (recipes.mcu_usb_pair): the run to R7 / R8 is not laid yet"}
FAN = "U18"      # the part the buses fan out from: its pin order sets the routing order (maze_route.n_river)
BUS_OF = {n: k for k, v in BUSES.items() for n in v["nets"]}
PARALLEL_GAP = 0.3       # two tracks run "beside" each other when their copper is closer than this
CLOCK_PARALLEL_MAX = 5.0  # mm a clock may run beside a data line of another bus
# Late copper inside the crystals' keep-out (crystal_keepout_check.py): (net, part, kind) -> (bound, reason). kind "via" and
# "F.Cu": the smallest distance to the part's courtyard the board may show, mm; "L3": the longest run under it, mm.
_SPI0_XTAL = "SPI0 crosses the BM trunk beside the HSE crystal (recipes.spi0_bus, stage 6 review A2, F2): the L2 ground plane lies between L3 and the crystal"
CRYSTAL_WAIVER = {
    ("SPI0_MOSI", "Y2", "via"): (0.24, _SPI0_XTAL + "; the via site (147.9, 163.35)"),
    ("SPI0_MISO", "Y2", "via"): (0.75, _SPI0_XTAL + "; the via site (147.3, 162.05)"),
    ("SPI0_MISO", "Y2", "L3"): (3.05, _SPI0_XTAL),
    ("SPI0_MISO", "C90", "L3"): (0.95, _SPI0_XTAL + "; under the HSE_OUT load capacitor"),
}
