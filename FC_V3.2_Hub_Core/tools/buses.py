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
LR1121 node yet). At either a 50 mm line with four barrels is electrically short.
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
_RADIO = ("not drawn yet. SPI0 is (recipes.spi0_bus) and keeps their ways free: L3 lanes at y 168.05, 169.2 and 169.6 out of "
          "the MCU's south-west corner, the via sites (147.3, 160.75), (147.3, 166.05) and (147.3, 167.35) between BM and "
          "PAYLOAD_BATT, the L3 lane at y 160.85 west of BM. Not solved: RF1_IO1 and RF1_RST have their module pins east of "
          "MISO's and must reach them from the north or on the top layer (RF1_RST leaves the MCU at pin 2, north of the "
          "crystals), RF_CE goes to the module's north row, and RF1_IO0's branch to TP8 runs 50 mm north through the charger")
LEFT_OPEN = {n_: _RADIO for n_ in BUSES["RADIO"]["nets"]}
FAN = "U18"      # the part the buses fan out from: its pin order sets the routing order (maze_route.n_river)
BUS_OF = {n: k for k, v in BUSES.items() for n in v["nets"]}
PARALLEL_GAP = 0.3       # two tracks run "beside" each other when their copper is closer than this
CLOCK_PARALLEL_MAX = 5.0  # mm a clock may run beside a data line of another bus
