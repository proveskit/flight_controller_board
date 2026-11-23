"""Signal buses of the bulk-signal stages (stage 6): what maze_route.py routes together and bus_report.py measures.

One entry per bus: nets by short name, the clock first where the bus has one, and the most vias one net may hold.
The limit is on the vias the signal stages add (LOCKED_VIAS counts the ones a net had). Clocks and data hold two
(one layer change out and back); control lines and lines that also feed a test point hold four.
"""
BUSES = {
    "OSPI": dict(clock="OSPI_CLK", nets=("OSPI_CLK", "OSPI_IO0", "OSPI_IO1", "OSPI_IO2", "OSPI_IO3", "OSPI_NCS"), vias=2,
                 data=("OSPI_IO0", "OSPI_IO1", "OSPI_IO2", "OSPI_IO3")),
    "SDMMC": dict(clock="SDMMC1_CK", nets=("SDMMC1_CK", "SDMMC1_CMD", "SDMMC1_D0", "SDMMC1_D1", "SDMMC1_D2", "SDMMC1_D3"), vias=2,
                  data=("SDMMC1_D0", "SDMMC1_D1", "SDMMC1_D2", "SDMMC1_D3")),
    "SPI0": dict(clock="SPI0_SCK", nets=("SPI0_SCK", "SPI0_MOSI", "SPI0_MISO", "SPI0_CS0"), vias=2, data=("SPI0_MOSI", "SPI0_MISO")),
    "RADIO": dict(clock=None, nets=("RF1_IO0", "RF1_IO1", "RF1_RST", "RF_CE"), vias=4, data=()),
    "SWD": dict(clock="SWCLK", nets=("SWCLK", "SWDIO"), vias=2, data=("SWDIO",)),
}
# Vias the tile stages (mcu, sdnand) laid on a bus net before the signal stages, measured at 1dab3c5. They stand on
# branches: SDMMC1_D1's pull-up hop at the SD NAND, RF1_RST's escape pair under the MCU, RF_CE's escape via. A net may
# hold its bus's limit on top of these.
LOCKED_VIAS = {"SDMMC1_D1": 2, "RF1_RST": 2, "RF_CE": 1}
# Bus nets the mcubus stage does not route yet: net -> why (trials of 2026-11-23 on the board of 1dab3c5 plus the drops
# stage; logs in the stage 6 evidence). bus_report.py lists them as left open and does not fail on them.
_OSPI = ("six orders tried, 3 to 5 of the 6 lines route: the capacitors C93, C73, C96 and C10 stand between pins 41-46 and "
         "U5, so most lines hop to L3 on vias 1.3 mm apart; the best order left OSPI_CLK closed in at pin 41 and 17.4 mm "
         "between the shortest and the longest data line")
_WEST = ("eight nets leave pins 2, 26 and 30-35 for the radio module 20 to 40 mm west; the searches end near (148,168), "
         "between the crystals' keep-out and the pack stage's via rows, and 3 of the 8 get through in any order")
LEFT_OPEN = dict([(n_, _OSPI) for n_ in BUSES["OSPI"]["nets"]] + [(n_, _WEST) for n_ in BUSES["SPI0"]["nets"] + BUSES["RADIO"]["nets"]] +
                 [("SWDIO", "pin 72 is closed in at 0.2 mm (pin 73's track to C78 passes its tip, pin 73's via stands at its inner end): "
                            "it needs the 0.15 mm track and 0.5 mm via of the mcu_escape rule area, which maze_route.py does not lay")])
FAN = "U18"      # the part the buses fan out from: its pin order sets the routing order (maze_route.n_river)
BUS_OF = {n: k for k, v in BUSES.items() for n in v["nets"]}
PARALLEL_GAP = 0.3       # two tracks run "beside" each other when their copper is closer than this
CLOCK_PARALLEL_MAX = 5.0  # mm a clock may run beside a data line of another bus
