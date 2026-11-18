"""Layout stage for battery_pack_v2.kicad_sch: the sheet is redrawn from its own netlist.

The old sheet was a grid of parts joined only by net labels, off the 1.27 mm grid, with one block
running off the bottom edge and over the title block. The inhibit topology could not be read from it.
Now the current paths are drawn as wires, left to right:

  top     PACK_RAW -> F5 -> Dir_Chrg_In ... VBATT_SENSE -> Q1 Q2 (J8) -> Q37 Q38 (J29) -> VBUSP
  middle  B- -> protector Q5 Q6 -> PACK_LS -> Q41 Q3 (J15) -> GND
  lower   switch connectors and RBF on the left, the three solar inhibits on the right
  bottom  the four cell temperature sensors

Net labels stay on every named net, so the netlist keeps its names (tools/inhibit_walk.py reads them).
"""
import os

from layout import Layout, pin_nets

SHEET = "/Battery Pack and Inhibits/"


class Battery(Layout):
    power_base = 96

    def vres(self, ref, x, top, up_pin=1):
        """A vertical two-pin part with its upper pin at (x, top). Returns its lower pin."""
        self.orient(ref, x, round(top + 3.81, 2), **{"p%d" % up_pin: "up"})
        assert self.pin(ref, up_pin) == (x, top), (ref, self.pin(ref, up_pin), (x, top))
        return self.pin(ref, 2 if up_pin == 1 else 1)


def pack(lay, net):
    """Cells, fuses, protector and the protector FET pair in the negative line."""
    route, pin = lay.route, lay.pin
    top, mid, neg = 50.8, 76.2, 96.52  # PACK_RAW, BM and B- rails
    for x, lower, f_low, upper, f_up in ((33.02, "BT11", "F1", "BT13", "F3"), (63.5, "BT12", "F2", "BT14", "F4")):
        for cell, fuse, minus, plus in ((lower, f_low, neg, mid), (upper, f_up, mid, top)):
            lay.place(cell, x, round(minus - 2.54 - (2.54 if cell == upper else 0), 2))
            c_minus, c_plus = pin(cell, 2), pin(cell, 1)
            route((x, minus), c_minus)
            lay.orient(fuse, x, round(c_plus[1] - 6.35, 2), p1="down")
            route(c_plus, pin(fuse, 1))
            lay.add_label(net[(cell, "1")], x, round(c_plus[1] - 1.27, 2))
            route(pin(fuse, 2), (x, plus))
    route((33.02, top), (63.5, top), (93.98, top), (156.21, top))
    lay.add_label("PACK_RAW", 76.2, top)
    route((33.02, mid), (63.5, mid), (88.9, mid), (88.9, 68.58))
    lay.add_label("BM", 76.2, mid)
    lay.add_label("B-", 76.2, neg)

    # main fuse, then out to the shunt on the power sheet
    lay.orient("F5", 160.02, top, p1="left")
    assert pin("F5", 1) == (156.21, top)
    route(pin("F5", 2), (171.45, top))
    lay.glabel("Dir_Chrg_In", 171.45, top, 0)

    # protector supply and sense filters
    lay.place("U31", 147.32, 68.58)
    vdd, vc, vss, dout, cout, vm = (pin("U31", n) for n in (5, 4, 6, 1, 2, 3))
    lay.orient("R130", 104.14, 58.42, p1="left")
    route((93.98, top), (93.98, 58.42), pin("R130", 1))
    route(pin("R130", 2), (114.3, 58.42), (121.92, 58.42), (132.08, 58.42), (132.08, vdd[1]), vdd)
    lay.add_label("PROT_VDD", 123.19, 58.42)
    lay.power("PWR_FLAG", 114.3, 58.42)
    route(lay.vres("C81", 121.92, 58.42), (121.92, neg))
    lay.orient("R131", 99.06, 68.58, p1="left")
    route((88.9, 68.58), pin("R131", 1))
    route(pin("R131", 2), (111.76, 68.58), vc)
    lay.add_label("PROT_VC", 124.46, 68.58)
    route(lay.vres("C82", 111.76, 68.58), (111.76, neg))
    route(vss, (134.62, vss[1]), (134.62, neg))
    route(vm, (162.56, vm[1]), (215.9, vm[1]))
    lay.add_label("PROT_VM", 163.83, vm[1])
    route(lay.vres("C83", 162.56, vm[1]), (162.56, neg))

    # protector FETs, back to back in the negative line; C84 across the pair
    lay.orient("Q5", 177.8, 93.98, p4="up", p1="left")
    lay.orient("Q6", 203.2, 93.98, p4="up", p1="right")
    route(dout, (177.8, dout[1]), pin("Q5", 4))
    lay.add_label("PROT_DOUT", 158.75, dout[1])
    route(cout, (203.2, cout[1]), pin("Q6", 4))
    lay.add_label("PROT_COUT", 179.07, cout[1])
    route((33.02, neg), (63.5, neg), (111.76, neg), (121.92, neg), (134.62, neg), (144.78, neg), (162.56, neg),
          (167.64, neg), pin("Q5", 1))
    lay.power("PWR_FLAG", 144.78, neg, 180)
    route(pin("Q5", 5), pin("Q6", 5))
    lay.add_label("PROT_MID", 185.42, neg)
    route(pin("Q6", 1), (213.36, neg), (215.9, neg), (231.14, neg))
    lay.add_label("PACK_LS", 218.44, neg)
    lay.orient("C84", 190.5, 106.68, p1="left")
    route((167.64, neg), (167.64, 106.68), pin("C84", 1))
    route(pin("C84", 2), (213.36, 106.68), (213.36, neg))
    route(lay.vres("R132", 215.9, 77.47, up_pin=2), (215.9, neg))
    route((215.9, vm[1]), pin("R132", 2))


def high_side(lay):
    """VBATT_SENSE -> Q1 Q2 -> INHIB_B -> Q37 Q38 -> VBUSP, each gate with its driver underneath."""
    route, pin = lay.route, lay.pin
    bus, gate_y, rail = 50.8, 66.04, 86.36
    stages = (("Q1", 254, "left", "R137", "Q7", "HS1_G", "INH_EN1"), ("Q2", 284.48, "right", "R138", "Q8", "HS2_G", "INH_EN1"),
              ("Q37", 327.66, "left", "R147", "Q42", "HS3_G", "INH_EN2"), ("Q38", 358.14, "right", "R148", "Q43", "HS4_G", "INH_EN2"))
    for fet, x, side, pull, driver, gate_net, enable in stages:
        lay.orient(fet, x, 53.34, p4="down", p1=side)
        source = pin(fet, 1)
        rx = round(x - 7.62 if side == "left" else x + 7.62, 2)
        route(source, (rx, bus))
        route((rx, bus), (rx, 53.34))
        route(lay.vres(pull, rx, 53.34), (rx, gate_y), (x, gate_y))
        route(pin(fet, 4), (x, gate_y))
        lay.place(driver, round(x - 2.54, 2), 76.2)
        route((x, gate_y), pin(driver, 3))
        lay.add_label(gate_net, x, 68.58)
        gx, gy = pin(driver, 1)
        route((gx, gy), (gx - 2.54, gy))
        lay.add_label(enable, gx - 2.54, gy, 180)
        route(pin(driver, 2), (x, rail))
    route((236.22, bus), (246.38, bus))
    lay.glabel("VBATT_SENSE", 236.22, bus, 180)
    route(pin("Q1", 5), pin("Q2", 5))
    lay.add_label("INHIB_MID", 264.16, bus)
    route((292.1, bus), (320.04, bus))
    lay.add_label("INHIB_B", 302.26, bus)
    route(pin("Q37", 5), pin("Q38", 5))
    lay.add_label("INHIB_MID2", 337.82, bus)
    route((365.76, bus), (373.38, bus))
    lay.glabel("VBUSP", 373.38, bus, 0)
    route((248.92, rail), (254, rail), (284.48, rail), (327.66, rail), (358.14, rail))


def low_side(lay):
    """PACK_LS -> Q41 -> PACK- -> Q3 -> GND, both gates on INH_EN3."""
    route, pin = lay.route, lay.pin
    neg, gates = 96.52, 111.76
    lay.orient("Q41", 236.22, 99.06, p4="down", p5="left")
    lay.orient("Q3", 261.62, 99.06, p4="down", p5="right")
    assert pin("Q41", 5) == (231.14, neg)
    route(pin("Q41", 1), (248.92, neg), pin("Q3", 1))
    lay.add_label("PACK-", 250.19, neg)
    route((248.92, 86.36), (248.92, neg))
    route(pin("Q3", 5), (284.48, neg), (284.48, 99.06))
    lay.power("GND", 284.48, 99.06)
    route(pin("Q41", 4), (236.22, gates), (248.92, gates), (261.62, gates), pin("Q3", 4))
    lay.add_label("INH_EN3", 237.49, gates)
    route((248.92, neg), (248.92, 100.33))
    route(lay.vres("R136", 248.92, 100.33, up_pin=2), (248.92, gates))


def solar(lay):
    """VSOLAR -> Q4 -> Q39 -> Q40 -> VSOLAR_INH: gate held to source by a resistor and zener, pulled low by its driver."""
    route, pin = lay.route, lay.pin
    bus, gate_y, rail = 152.4, 165.1, 190.5
    stages = (("Q4", 259.08, "R139", "D16", "R140", "Q9", "SOL_G", "SOL_PD", "INH_EN1"),
              ("Q39", 309.88, "R149", "D17", "R151", "Q10", "SOL_G2", "SOL_PD2", "INH_EN2"),
              ("Q40", 360.68, "R150", "D18", "R152", "Q11", "SOL_G3", "SOL_PD3", "INH_EN3"))
    for fet, x, pull, zener, series, driver, gate_net, pd_net, enable in stages:
        lay.orient(fet, x, 154.94, p4="down", p1="left")
        zx, rx = round(x - 17.78, 2), round(x - 10.16, 2)
        route((zx, bus), (rx, bus), pin(fet, 1))
        route((zx, bus), (zx, 154.94))
        route((rx, bus), (rx, 154.94))
        route(lay.vres(zener, zx, 154.94), (zx, gate_y), (rx, gate_y), (x, gate_y))
        route(lay.vres(pull, rx, 154.94), (rx, gate_y))
        route(pin(fet, 4), (x, gate_y))
        lay.add_label(gate_net, round(x - 8.89, 2), gate_y)
        route((x, gate_y), (x, 167.64))
        low = lay.vres(series, x, 167.64)
        lay.place(driver, round(x - 2.54, 2), 182.88)
        route(low, pin(driver, 3))
        lay.add_label(pd_net, x, 176.53)
        gx, gy = pin(driver, 1)
        route((gx, gy), (gx - 2.54, gy))
        lay.add_label(enable, gx - 2.54, gy, 180)
        route(pin(driver, 2), (x, rail))
    route((231.14, bus), (241.3, bus))
    lay.glabel("VSOLAR", 231.14, bus, 180)
    route(pin("Q4", 5), (292.1, bus))
    lay.add_label("SOL_M1", 266.7, bus)
    route(pin("Q39", 5), (342.9, bus))
    lay.add_label("SOL_M2", 317.5, bus)
    route(pin("Q40", 5), (373.38, bus))
    lay.glabel("VSOLAR_INH", 373.38, bus, 0)
    route((259.08, rail), (309.88, rail), (360.68, rail))
    lay.add_label("PACK-", 261.62, rail)


def switches(lay):
    """RBF in series with the common feed of the three inhibit switches; each switch output has a pull-down."""
    route, pin = lay.route, lay.pin
    lay.glabel("Dir_Chrg_In", 43.18, 152.4, 180)
    lay.orient("R133", 50.8, 152.4, p1="left")
    route((43.18, 152.4), pin("R133", 1))
    lay.place("J30", 73.66, 152.4)
    route(pin("R133", 2), pin("J30", 1))
    lay.add_label("RBF_IN", 57.15, 152.4)
    feed = pin("J30", 2)
    route(feed, (63.5, feed[1]), (63.5, 162.56), (78.74, 162.56), (78.74, 167.64))
    lay.add_label("SW_COM", 66.04, 162.56)
    rows = (("J8", 167.64, "INH_EN1", "R134"), ("J29", 187.96, "INH_EN2", "R135"), ("J15", 208.28, "INH_EN3", None))
    for (ref, y, enable, pull), nxt in zip(rows, rows[1:] + (None,)):
        lay.place(ref, 101.6, y)
        route((78.74, y), pin(ref, 1))
        if nxt:
            route((78.74, y), (78.74, nxt[1]))
        out = pin(ref, 2)
        route(out, (91.44, out[1]), (88.9, out[1]))
        lay.add_label(enable, 88.9, out[1], 180)
        if pull:
            low = lay.vres(pull, 91.44, out[1])
            route(low, (91.44, low[1] + 2.54))
            lay.add_label("PACK-", 91.44, round(low[1] + 2.54, 2))


def temperature(lay, net):
    """One TMP112 per cell on the BATT bus; ADD0 strapped to GND, V+, SDA and SCL gives 0x48 to 0x4B."""
    route, pin = lay.route, lay.pin
    for (ref, cap), x in zip((("U32", "C85"), ("U33", "C86"), ("U34", "C87"), ("U35", "C88")), (45.72, 96.52, 147.32, 198.12)):
        lay.place(ref, x, 256.54)
        sda, scl, add0, vplus, gnd, alert = (pin(ref, n) for n in (6, 1, 4, 5, 2, 3))
        for p, name in ((sda, "BATT_SDA"), (scl, "BATT_SCL")):
            route(p, (p[0] - 5.08, p[1]))
            lay.glabel(name, p[0] - 5.08, p[1], 180)
        tap = round(add0[0] - 2.54, 2)
        strap = net[(ref, "4")]
        if strap == "GND":
            route(add0, (tap, add0[1]), (tap, add0[1] + 2.54))
            lay.power("GND", tap, round(add0[1] + 2.54, 2))
        elif strap == "+3V3":
            route(add0, (tap, add0[1]))
            lay.power("+3V3", tap, add0[1], 90)
        else:
            route(add0, (tap, add0[1]), (tap, sda[1] if strap == "BATT_SDA" else scl[1]))
        lay.add_no_connect(*alert)
        route(vplus, (x, 243.84), (x + 15.24, 243.84))
        lay.power("+3V3", x, 243.84)
        lay.power("GND", *lay.vres(cap, round(x + 15.24, 2), 243.84))
        lay.power("GND", *gnd)


def run(board_dir):
    nets = pin_nets(board_dir)
    net = {k: (v[len(SHEET):] if v.startswith(SHEET) else v) for k, v in nets.items()}
    lay = Battery(os.path.join(board_dir, "battery_pack_v2.kicad_sch"))
    lay.strip_all()
    pack(lay, net)
    high_side(lay)
    low_side(lay)
    solar(lay)
    switches(lay)
    temperature(lay, net)
    lay.junctions()
    lay.commit()

    lay.put("Pack (2S2P 18650)", 25.4, 40.64)
    lay.put("High-side inhibits", 228.6, 40.64)
    lay.put("Low-side inhibit", 292.1, 106.68)
    lay.put("Inhibit switches and RBF", 25.4, 142.24)
    lay.put("Solar inhibits", 228.6, 142.24)
    lay.put("Cell temperature", 25.4, 233.68)
    lay.put("U31 must be", 228.6, 203.2)
    lay.commit()
