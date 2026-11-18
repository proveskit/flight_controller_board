"""Layout stage for RP2350.kicad_sch (the STM32U575 sheet): the sheet is redrawn from its own netlist.

The old sheet was script-placed around the previous MCU: support parts in rows that ran off the bottom
edge and over the title block, test points on top of U18's pins, and wire stubs left from the RP2350
that joined nothing. Every part keeps its nets; only where it sits and how it is wired changes.

  left      decoupling row, pull-ups, pull-downs, boot, reset, clocks, PSRAM
  middle    U18, signals labelled at the pins, supplies up and grounds down
  right     the pin map and the U18 part note
"""
import os

from layout import Layout, pin_nets, transform
from sch import lib_pins, unq

SHEET = "/RP2350AHHHHHHHHH/"
DECOUPLING = ("C75", "C65", "C95", "C96", "C71", "C72", "C73", "C74", "C76", "C77", "C78", "C2")
PULL_UPS = (("R39", "SCL1"), ("R41", "SDA1"), ("R6", "SCL0"), ("R25", "SDA0"), ("R143", "SDMMC1_CMD"),
            ("R144", "SDMMC1_D0"), ("R145", "SDMMC1_D1"), ("R146", "SDMMC1_D2"))
PULL_DOWNS = (("R110", "RF1_IO0"), ("R111", "RF1_IO1"))
TEST_POINTS = {"FDCAN1_RX": "TP44", "FDCAN1_TX": "TP45", "SPARE_PA4": "TP46", "SPARE_PB10": "TP47"}
POWER = ("+3V3", "GND")


class Mcu(Layout):
    power_base = 92

    def hres(self, ref, x, y, rail_net, nets):
        """A resistor lying on row y, centred at x, turned so its rail pin is on the left. Returns (left, right)."""
        n = self.by_ref(ref).node
        lib = self.sheet.lib_symbol(unq((n.get("lib_name") or n.get("lib_id"))[1]))
        rail_pin = next(p for p in ("1", "2") if nets[(ref, p)] == rail_net)
        px, py = next((p[2], p[3]) for p in lib_pins(lib, 1) if p[0] == rail_pin)
        rot = next(r for r in (0, 90, 180, 270) if transform(x, y, r, None, px, py)[0] < x and transform(x, y, r, None, px, py)[1] == y)
        self.place(ref, x, y, rot)
        return self.pin(ref, rail_pin), self.pin(ref, "2" if rail_pin == "1" else "1")

    def cap_to_ground(self, ref, x, y):
        """A capacitor hanging from (x, y), pin 1 up, with its own ground."""
        x, y = round(x, 4), round(y, 4)
        self.place(ref, x, round(y + 3.81, 4))
        assert self.pin(ref, 1) == (x, y), (ref, self.pin(ref, 1), (x, y))
        self.power("GND", *self.pin(ref, 2))


def run(board_dir):
    nets = pin_nets(board_dir)
    lay = Mcu(os.path.join(board_dir, "RP2350.kicad_sch"))
    lay.strip_all()
    lay.delete(lay.graphics())  # one stray dot
    pin, route = lay.pin, lay.route

    # U18: every signal pin gets its net name at the pin
    lay.place("U18", 254, 124.46)
    left, right = pin("U18", 14)[0], pin("U18", 23)[0]
    n = lay.by_ref("U18").node
    lib = lay.sheet.lib_symbol(unq((n.get("lib_name") or n.get("lib_id"))[1]))
    rows = {}
    for number, name, *_ in lib_pins(lib, 1):
        net = nets[("U18", number)]
        if net not in POWER and not net.startswith("unconnected-"):
            rows[pin("U18", number)] = net
    for number, name, *_ in lib_pins(lib, 1):
        net = nets[("U18", number)]
        x, y = pin("U18", number)
        if net in POWER:
            continue
        if net.startswith("unconnected-"):
            lay.add_no_connect(x, y)
            continue
        out = 1 if x == right else -1
        local = net.startswith(SHEET)
        short = net[len(SHEET):] if local else net
        # a local label is drawn above its wire, where the row above keeps its global label:
        # start it past the end of that label
        above = rows.get((x, round(y - 2.54, 2)), SHEET)
        clear = 2.54 if above.startswith(SHEET) else 1.27 * round((2.54 + 1.1 * len(above) + 3.5) / 1.27)
        if short == "PH0" or y == pin("U18", 12)[1]:
            clear = 10.16  # HSE_IN sits under the VREF- ground symbol
        if short in TEST_POINTS:
            route((x, y), (x + 27.94, y))
            lay.add_label(short, x + clear, y)
            lay.place(TEST_POINTS[short], x + 27.94, y, 270)
        elif short == "VCAP":
            route((x, y), (x - 7.62, y))
            lay.add_label(short, x - 1.27, y, 180)
            lay.cap_to_ground("C93", x - 7.62, y)
        elif local:
            route((x, y), (x + out * clear, y))
            lay.add_label(short, x + out * clear, y, 0 if out > 0 else 180)
        else:
            route((x, y), (x + out * 2.54, y))
            lay.glabel(short, x + out * 2.54, y, 0 if out > 0 else 180)

    # supplies up: the eight supply pins and VREF+ on one rail; grounds down
    top = pin("U18", 6)[1] - 2.54
    xs = sorted(pin("U18", p)[0] for p in (6, 11, 28, 50, 75, 100, 22, 73))
    vref = pin("U18", 21)
    route(vref, (208.28, vref[1]), (208.28, top), (xs[0], top))
    for a, b in zip(xs, xs[1:]):
        route((a, top), (b, top))
    for x in xs:
        route((x, top + 2.54), (x, top))
    lay.power("+3V3", 254, top)
    bottom = pin("U18", 10)[1] + 2.54
    vss, vssa = pin("U18", 10), pin("U18", 19)
    route(vss, (vss[0], bottom))
    route(vssa, (vssa[0], bottom), (vss[0], bottom))
    lay.power("GND", vss[0], bottom)
    vrefn = pin("U18", 20)
    route(vrefn, (vrefn[0] - 2.54, vrefn[1]))
    lay.power("GND", vrefn[0] - 2.54, vrefn[1], 270)

    # decoupling: one row between the rails
    x0, pitch, rail, ground = 27.94, 12.7, 36.83, 44.45
    for i, ref in enumerate(DECOUPLING):
        lay.place(ref, x0 + i * pitch, 40.64)
        assert nets[(ref, "1")] == "+3V3" and pin(ref, 1)[1] == rail
        if i:
            route((x0 + (i - 1) * pitch, rail), (x0 + i * pitch, rail))
            route((x0 + (i - 1) * pitch, ground), (x0 + i * pitch, ground))
    route((x0, rail), (x0 - 7.62, rail), (x0 - 7.62, rail - 2.54))
    lay.power("+3V3", x0 - 7.62, rail - 2.54)
    route((x0, ground), (x0 - 7.62, ground), (x0 - 7.62, ground + 2.54))
    lay.power("GND", x0 - 7.62, ground + 2.54)

    # pull-ups hang off one +3V3 rail, pull-downs off one ground rail; each row is named by its signal
    for rows, rail_net, y0 in ((PULL_UPS, "+3V3", 81.28), (PULL_DOWNS, "GND", 139.7)):
        ys = [y0 + i * 5.08 for i in range(len(rows))]
        for (ref, net), y in zip(rows, ys):
            a, b = lay.hres(ref, 38.1, y, rail_net, nets)
            route((27.94, y), a)
            route(b, (50.8, y), (53.34, y))
            lay.glabel(net, 53.34, y, 0)
        for a, b in zip(ys, ys[1:]):
            route((27.94, a), (27.94, b))
        if rail_net == "+3V3":
            route((27.94, ys[0]), (27.94, ys[0] - 2.54))
            lay.power("+3V3", 27.94, ys[0] - 2.54)
        else:
            route((27.94, ys[-1]), (27.94, ys[-1] + 2.54))
            lay.power("GND", 27.94, ys[-1] + 2.54)

    # reset: the button net ~{RESET} and the MCU net FC_RESET are one net, joined here
    y = 121.92
    lay.glabel("~{RESET}", 93.98, y, 180)
    lay.glabel("FC_RESET", 127, y, 0)
    route((93.98, y), (104.14, y), (116.84, y), (127, y))
    lay.place("R1", 104.14, 116.84, 270)
    assert nets[("R1", "1")] == "+3V3" and pin("R1", 2) == (104.14, y)
    lay.power("+3V3", *pin("R1", 1))
    lay.cap_to_ground("C94", 116.84, y)

    # boot: USBBOOT low turns Q12 on and lifts BOOT0; R142 holds BOOT0 low otherwise
    lay.place("Q12", 116.84, 96.52, 0, "x")
    gate, source, drain = pin("Q12", 1), pin("Q12", 2), pin("Q12", 3)
    assert source[1] < drain[1]
    lay.place("R141", 101.6, 92.71)
    lay.power("+3V3", *pin("R141", 1))
    lay.glabel("USBBOOT", 93.98, gate[1], 180)
    route((93.98, gate[1]), pin("R141", 2), gate)
    route(source, (source[0], source[1] - 2.54))
    lay.power("+3V3", source[0], source[1] - 2.54)
    lay.place("R142", drain[0], round(drain[1] + 6.35, 4))
    route(drain, pin("R142", 1))
    route(drain, (drain[0] + 2.54, drain[1]))
    lay.add_label("BOOT0", drain[0] + 2.54, drain[1])
    lay.power("GND", *pin("R142", 2))

    # clocks: each crystal between its two load capacitors
    for xtal, cin, cout, name, y in (("Y2", "C89", "C90", "HSE", 152.4), ("Y3", "C91", "C92", "LSE", 177.8)):
        lay.place(xtal, 116.84, y)
        a, b = pin(xtal, 1), pin(xtal, 3 if xtal == "Y2" else 2)
        route((99.06, y), (106.68, y), a)
        lay.add_label(name + "_IN", 99.06, y)
        route(b, (127, y), (129.54, y))
        lay.add_label(name + "_OUT", 129.54, y)
        for ref, x in ((cin, 106.68), (cout, 127)):
            lay.place(ref, x, round(y + 3.81, 4))
        ground = round(y + 7.62, 4)
        route((106.68, ground), (116.84, ground))
        route((116.84, ground), (127, ground))
        lay.power("GND", 116.84, ground)
        if xtal == "Y2":  # the case pins: one straight down, one round the output side
            route(pin("Y2", 4), (116.84, ground))
            case = pin("Y2", 2)
            route(case, (case[0], case[1] - 2.54), (139.7, case[1] - 2.54), (139.7, ground), (127, ground))

    # PSRAM on OCTOSPI1
    lay.place("U5", 55.88, 215.9)
    for number in range(1, 9):
        net = nets[("U5", str(number))]
        x, y = pin("U5", number)
        out = -1 if number <= 4 else 1
        if net.startswith(SHEET) and net != SHEET + "OSPI_NCS":
            route((x, y), (x + out * 2.54, y))
            lay.add_label(net[len(SHEET):], x + out * 2.54, y, 0 if out > 0 else 180)
    ce, vss, vdd = pin("U5", 1), pin("U5", 4), pin("U5", 8)
    route(ce, (20.32, ce[1]))
    lay.add_label("OSPI_NCS", ce[0] - 2.54, ce[1], 180)
    lay.place("R37", 20.32, round(ce[1] - 3.81, 4))
    assert pin("R37", 2) == (20.32, ce[1])
    lay.power("+3V3", *pin("R37", 1))
    route(vss, (vss[0] - 2.54, vss[1]), (vss[0] - 2.54, vss[1] + 5.08))
    lay.power("GND", vss[0] - 2.54, vss[1] + 5.08)
    route(vdd, (96.52, vdd[1]), (96.52, vdd[1] - 2.54))
    lay.power("+3V3", 96.52, vdd[1] - 2.54)
    lay.cap_to_ground("C10", 96.52, vdd[1])

    lay.junctions()
    lay.commit()

    lay.add_title("Decoupling", 17.78, 27.94)
    lay.add_title("Pull-ups", 17.78, 71.12)
    lay.add_title("Pull-downs", 17.78, 134.62)
    lay.add_title("Boot", 88.9, 81.28)
    lay.add_title("Reset", 88.9, 116.84)
    lay.put("Clocks", 88.9, 139.7)
    lay.put("PSRAM (OCTOSPI1)", 17.78, 198.12)
    lay.add_title("MCU", 208.28, 40.64)
    lay.add_title("Pin map", 325.12, 20.32)
    lay.put("STM32U575VIT6 pin map", 325.12, 21.59)
    lay.put("PA0\n", 325.12, 25.4)
    lay.put("UART4_TX\n", 337.82, 25.4)
    lay.put("TX1\n", 370.84, 25.4)
    lay.put("U18: never fit", 325.12, 139.7)
    lay.commit()
