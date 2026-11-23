"""Signal buses of the bulk-signal stages (stage 6): what maze_route.py routes together and bus_report.py measures.

One entry per bus: nets by short name, the clock first where the bus has one, and the most vias one net may hold.
The limit is on the vias the signal stages add: the drawn (locked) vias of a net, its escape at the MCU and its
landing at the far end, are counted on the board and LOCKED_VIAS counts the ones the tile stages laid. Clocks and
data hold two (one layer change out and back); control lines and lines that also feed a test point hold four.
BOOT0 is routed as a bus of one net. FC_RESET is not: the stage joins it whole, but on 104 mm of top-layer track.
"""
BUSES = {
    "OSPI": dict(clock="OSPI_CLK", nets=("OSPI_CLK", "OSPI_IO0", "OSPI_IO1", "OSPI_IO2", "OSPI_IO3", "OSPI_NCS"), vias=2,
                 data=("OSPI_IO0", "OSPI_IO1", "OSPI_IO2", "OSPI_IO3")),
    "SDMMC": dict(clock="SDMMC1_CK", nets=("SDMMC1_CK", "SDMMC1_CMD", "SDMMC1_D0", "SDMMC1_D1", "SDMMC1_D2", "SDMMC1_D3"), vias=2,
                  data=("SDMMC1_D0", "SDMMC1_D1", "SDMMC1_D2", "SDMMC1_D3")),
    "SPI0": dict(clock="SPI0_SCK", nets=("SPI0_SCK", "SPI0_MOSI", "SPI0_MISO", "SPI0_CS0"), vias=2, data=("SPI0_MOSI", "SPI0_MISO")),
    "RADIO": dict(clock=None, nets=("RF1_IO0", "RF1_IO1", "RF1_RST", "RF_CE"), vias=4, data=()),
    "SWD": dict(clock="SWCLK", nets=("SWCLK", "SWDIO"), vias=2, data=("SWDIO",)),
    "BOOT": dict(clock=None, nets=("BOOT0",), vias=4, data=()),
}
# Vias the tile stages laid on a bus net before the signal stages (not locked, so not counted on the board): the two
# of SDMMC1_D1's pull-up hop at the SD NAND, measured at 1dab3c5. A net may hold its bus's limit on top of these and of
# its drawn vias.
LOCKED_VIAS = {"SDMMC1_D1": 2}
# Bus nets the mcubus stage does not route yet: net -> why. bus_report.py lists them as left open and does not fail on
# them. A bus is routed whole or left whole.
_WEST = ("eight nets leave the MCU's south-west corner and pin 2 for the radio module 20 to 45 mm west. With the drawn fan-out "
         "and the escape class the searches join 4 of the 8 (trials of 2026-11-23: SCK, MISO, RF1_RST and RF_CE; MOSI, CS0, "
         "RF1_IO1 and RF1_IO0's branch to TP8 do not), on up to 26 mm of top-layer track. West of the MCU the BM run on L3 "
         "(x 146.5 and its diagonal), PAYLOAD_BATT on B.Cu (x 148.3 to 150) and Dir_Chrg_In on the top layer close all "
         "three layers. Measured ways across: 6 L3 lanes between the MCU's corner vias and the PACK- via at x 155.65; on L3 "
         "south of the end of BM 6 lanes at x 144 (y 172.6 to 174.9) that narrow to 2 at x 141.4, between the B- via at "
         "(141.65, 171.08) and PAYLOAD_PWR; 5 via sites between BM and PAYLOAD_BATT (x 147.3 to 147.9, y 160.8 to 163.6 "
         "and 166.0 to 167.2). The searches fill them in the order they come; the two buses need the crossing and the "
         "module's end drawn, as the PSRAM's are (recipes.psram_landing)")
LEFT_OPEN = {n_: _WEST for n_ in BUSES["SPI0"]["nets"] + BUSES["RADIO"]["nets"]}
FAN = "U18"      # the part the buses fan out from: its pin order sets the routing order (maze_route.n_river)
BUS_OF = {n: k for k, v in BUSES.items() for n in v["nets"]}
PARALLEL_GAP = 0.3       # two tracks run "beside" each other when their copper is closer than this
CLOCK_PARALLEL_MAX = 5.0  # mm a clock may run beside a data line of another bus
