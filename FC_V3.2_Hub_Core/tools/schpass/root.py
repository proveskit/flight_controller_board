"""Layout stage for the root sheet.

- the radio block ran off the right and bottom edges, sat on the title block, and had labels and
  pins drawn on top of each other: it is redrawn in the free space left of there, wired instead of
  labelled where the parts sit together, and its note takes the vacated corner
- the Battery sheet symbol sat on top of the USB connector: the four sheet symbols become one column
- the dashed partition lines no longer matched the blocks and are removed; titles and space separate blocks
- J5's pin text was drawn at 1.0 mm and comes up to the sheet default
"""
import os

from layout import Layout

G = 1.27
RADIO = ("U13", "RF1", "RF2", "R13", "R97", "C11", "C14")


def radio(lay):
    """U13 with its supply caps on the left, pull-ups above, MCU signals on the right, antennas below right."""
    lay.strip(RADIO)
    lay.place("U13", 273.05, 203.2)
    lay.place("C14", 242.57, 194.31, 180)
    lay.place("C11", 234.95, 194.31, 180)
    lay.place("R13", 234.95, 179.07, 270)
    lay.place("R97", 252.73, 179.07, 270)
    lay.place("RF1", 313.69, 212.09, 180)
    lay.place("RF2", 313.69, 234.95, 180)
    pin = lay.pin

    # supply: RF_VCC in from the left, both caps to one ground
    vcc = pin("U13", 1)
    lay.route(vcc, (227.33, vcc[1]))
    lay.glabel("RF_VCC", 227.33, vcc[1], 180)
    assert pin("C14", 2) == (242.57, vcc[1]) and pin("C11", 2) == (234.95, vcc[1])
    lay.route(pin("C14", 1), (242.57, 199.39), (238.76, 199.39))
    lay.route((238.76, 199.39), pin("C11", 1))
    lay.power("GND", 238.76, 199.39)
    ce = pin("U13", 5)
    lay.route(ce, (ce[0] - 2.54, ce[1]))
    lay.glabel("RF_CE", ce[0] - 2.54, ce[1], 180)

    # pull-ups: each its own +3V3, named by the signal it holds high
    for ref, net in (("R13", "SPI0_CS0"), ("R97", "RF1_RST")):
        top, bottom = pin(ref, 1), pin(ref, 2)
        lay.power("+3V3", *top)
        lay.route(bottom, (bottom[0], bottom[1] + 2.54))
        lay.glabel(net, bottom[0], bottom[1] + 2.54, 0)

    # MCU signals out to the right
    for number, net in ((12, "SPI0_SCK"), (13, "SPI0_CS0"), (15, "SPI0_MOSI"), (16, "SPI0_MISO"),
                        (14, "RF1_IO0"), (17, "RF1_RST"), (18, "RF1_IO1")):
        x, y = pin("U13", number)
        lay.route((x, y), (x + 2.54, y))
        lay.glabel(net, x + 2.54, y, 0)
    gnd = pin("U13", 2)
    lay.route(gnd, (gnd[0], gnd[1] + 2.54))
    lay.power("GND", gnd[0], gnd[1] + 2.54)

    # antennas: sub-GHz to RF1, 2.4 GHz to RF2; each shield returns round the jack to one ground
    ant, ant24 = pin("U13", 10), pin("U13", 9)
    lay.route(ant, pin("RF1", 5))
    lay.add_label("RF1_ANT", ant[0] + 1.27, ant[1])
    feed = pin("RF2", 5)
    lay.route(ant24, (293.37, ant24[1]), (293.37, feed[1]), feed)
    lay.add_label("RF2_ANT", 294.64, feed[1])
    for ref in ("RF1", "RF2"):
        cx, cy = pin(ref, 5)[0] + 10.16, pin(ref, 5)[1]
        top, bottom, right = cy - 10.16, cy + 10.16, cx + 15.24
        lay.route(pin(ref, 3), (cx - 5.08, top), (cx, top))
        lay.route(pin(ref, 4), (cx, top))
        lay.route((cx, top), (right, top), (right, bottom), (cx, bottom))
        lay.route(pin(ref, 1), (cx, bottom))
        lay.route((cx, bottom), (cx - 2.54, bottom))
        lay.route((cx - 2.54, bottom), (cx - 5.08, bottom), pin(ref, 2))
        lay.power("GND", cx - 2.54, bottom)
    lay.junctions()


def run(board_dir):
    lay = Layout(os.path.join(board_dir, "FC_V3.2_Hub_Core.kicad_sch"))
    lay.delete(lay.graphics())
    lay.set_lib_text_size("BM04B-SRSS-TB_LF__SN_:BM04B-SRSS-TB(LF)(SN)")
    lay.stretch(20, 235, 35.6, 237.5, -6 * G, 0)  # SDMMC1_D2 label: R11's lead ran through its text
    lay.power_base = 91
    radio(lay)
    lay.move(lay.island_of("TP8"), 38 * G, -4 * G)
    for i, name in enumerate(("RP2350AHHHHHHHHH", "Power Systems", "Battery Pack and Inhibits", "Watchdog Circuit")):
        lay.place_sheet(name, 31.75, 93.98 + i * 17.78, 40.64, 10.16)
    for i, ref in enumerate(("H1", "H2", "H3", "H4")):
        hole = lay.by_ref(ref)
        lay.move([hole], round((92.71 - hole.box[0]) / G) * G, round((97.79 + i * 7.62 - hole.box[1]) / G) * G)
    lay.commit()

    lay.put("Reset and boot", 16.51, 20.32)
    lay.add_title("SWD and USB", 96.52, 20.32)
    lay.put("IMU and magnetometer", 226.06, 17.78)
    lay.add_title("Sheets", 31.75, 87.63)
    lay.add_title("Mounting holes", 92.71, 87.63)
    lay.add_title("UART and status LEDs", 143.51, 163.83)
    lay.put("Face I2C mux", 226.06, 80.01)
    lay.put("Face I2C pull-ups", 226.06, 81.28)
    lay.put("Firmware: deselect", 233.68, 142.24)
    lay.put("Radio", 226.06, 166.37)
    lay.put("U13 must be", 335.28, 177.8)
    lay.put("SD NAND", 27.94, 210.82)
    lay.add_title("RTC", 106.68, 210.82)
    lay.add_title("Connectors", 27.94, 254)
    lay.commit()
