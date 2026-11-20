"""Variant E: one G-NiceRF LoRa1121F33-2G4-433MHz (LR1121) replaces the E22-400M30S + E28-2G4M27S pair.

Pinout from the NiceRF datasheet V1.3 section 7: 1 VCC, 2-4/6-8/11 GND, 5 CE, 9 ANT_2G4, 10 ANT (sub-GHz),
12 SCK, 13 NSS, 14 BUSY, 15 MOSI, 16 MISO, 17 RESET, 18 IRQ.
- Root sheet: delete U30 (E28) with its pull resistors R90/R92/R95/R96 and the old U13 (E22); place U13 =
  LoRa1121F33 on SPI0 (BUSY -> RF1_IO0, IRQ -> RF1_IO1, RESET -> RF1_RST, CE -> RF_CE, VCC -> RF_VCC);
  ANT -> RF1 (existing MMCX), ANT_2G4 -> RF2 (clone of RF1; ufl_rf2.py then makes it an SMT U.FL).
- MCU sheet: pins of the removed nets get no-connect flags; PA3 (was RF1_RX_EN) becomes RF_CE.
- Footprint FC_DEV_BOARD:NiceRF_LoRa1121F33 from the datasheet section 9 drawing: 39.0 x 21.0 mm, 9 castellated
  pads per long edge at 3.93 mm pitch, 3.78 mm from each end, pads 1.60 x 1.80. The drawing's other callouts
  (15.36, 5.50, 8.44, 4.09) are not reconciled: APPROXIMATE until checked against NiceRF's PADS footprint.
Usage: swap_lr1121.py <board_dir>
"""
import re
import subprocess
import sys
import uuid as _u

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from sch import Sheet, at_of, fmt, label, lib_pins, new_uuid, no_connect, parse, pin_out_dir, pin_world, text_note, unq, wire

B = sys.argv[1]
T = __file__.rsplit("/", 1)[0]
ROOT = f"{B}/FC_V3.2_Hub_Core.kicad_sch"
MCU = f"{B}/RP2350.kicad_sch"
REMOVED = ["SPI1_SCK", "SPI1_MISO", "SPI1_MOSI", "SPI1_CS0", "RF2_RST", "RF2_IO0", "RF2_IO1", "RF2_TX_EN",
           "RF2_RX_EN", "RF1_TX_EN"]
PINS = [  # number, name, type, side(-1 left / +1 right), slot, net
    ("1", "VCC", "power_in", -1, 0, "RF_VCC"), ("5", "CE", "input", -1, 2, "RF_CE"),
    ("12", "SCK", "input", 1, 0, "SPI0_SCK"), ("13", "NSS", "input", 1, 1, "SPI0_CS0"),
    ("15", "MOSI", "input", 1, 2, "SPI0_MOSI"), ("16", "MISO", "output", 1, 3, "SPI0_MISO"),
    ("14", "BUSY", "output", 1, 4, "RF1_IO0"), ("17", "RESET", "input", 1, 5, "RF1_RST"),
    ("18", "IRQ", "output", 1, 6, "RF1_IO1"), ("10", "ANT", "passive", 1, 8, "RF1_ANT"),
    ("9", "ANT_2G4", "passive", 1, 9, "RF2_ANT")]
GNDS = ["2", "3", "4", "6", "7", "8", "11"]


def pin_txt(num, name, etype, x, y, ang, hide=False):
    h = "\n\t\t\t\t(hide yes)" if hide else ""
    return (f'(pin {etype} line\n\t\t\t\t(at {fmt(x)} {fmt(y)} {ang})\n\t\t\t\t(length 2.54){h}\n'
            f'\t\t\t\t(name "{name}"\n\t\t\t\t\t(effects\n\t\t\t\t\t\t(font\n\t\t\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t\t\t)\n\t\t\t\t\t)\n\t\t\t\t)\n'
            f'\t\t\t\t(number "{num}"\n\t\t\t\t\t(effects\n\t\t\t\t\t\t(font\n\t\t\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t\t\t)\n\t\t\t\t\t)\n\t\t\t\t)\n\t\t\t)')


def lib_symbol(name):
    pins = []
    for num, nm, et, side, slot, _ in PINS:
        y = 11.43 - slot * 2.54
        pins.append(pin_txt(num, nm, et, side * 12.7, y, 0 if side < 0 else 180))
    for i, g in enumerate(GNDS):  # stacked ground pins, one visible
        pins.append(pin_txt(g, "GND", "power_in" if i == 0 else "passive", 0, -15.24, 90, hide=i > 0))
    props = "".join(
        f'\t\t(property "{k}" "{v}"\n\t\t\t(at 0 {fmt(y)} 0)\n{"			(hide yes)" + chr(10) if h else ""}\t\t\t(effects\n\t\t\t\t(font\n\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t)\n\t\t\t)\n\t\t)\n'
        for k, v, y, h in (("Reference", "U", 16.51, False), ("Value", "LoRa1121F33-2G4-433MHz", -17.78, False),
                           ("Footprint", "FC_DEV_BOARD:NiceRF_LoRa1121F33", -20.32, True),
                           ("Datasheet", "https://www.nicerf.com/pdf/lora1121f33-2g4-2w-high-power-lr1121-module-v1.3.pdf", -22.86, True),
                           ("Description", "G-NiceRF LR1121 module, sub-GHz 2 W + 2.4 GHz 1 W, SPI, castellated", -25.4, True)))
    body = f'\t\t(symbol "{name.split(":")[-1]}_0_1"\n\t\t\t(rectangle\n\t\t\t\t(start -10.16 13.97)\n\t\t\t\t(end 10.16 -12.7)\n\t\t\t\t(stroke\n\t\t\t\t\t(width 0.254)\n\t\t\t\t\t(type default)\n\t\t\t\t)\n\t\t\t\t(fill\n\t\t\t\t\t(type background)\n\t\t\t\t)\n\t\t\t)\n\t\t)\n'
    return (f'(symbol "{name}"\n\t\t(exclude_from_sim no)\n\t\t(in_bom yes)\n\t\t(on_board yes)\n{props}{body}'
            f'\t\t(symbol "{name.split(":")[-1]}_1_1"\n\t\t\t' + "\n\t\t\t".join(pins) + "\n\t\t)\n\t)")


# 3D body from tools/3d/gen_lora1121f33_3d.py --no-text (datasheet V1.3 p.6; castellations checked against these pads)
MODEL = ('\t(model "${KIPRJMOD}/3dmodels/NiceRF_LoRa1121F33.step"\n\t\t(offset\n\t\t\t(xyz 0 0 0)\n\t\t)\n'
         '\t\t(scale\n\t\t\t(xyz 1 1 1)\n\t\t)\n\t\t(rotate\n\t\t\t(xyz 0 0 0)\n\t\t)\n\t)\n')


def footprint():
    U = lambda: str(_u.uuid4())
    items = []
    for k, v, y, h in (("Reference", "REF**", -12.2, False), ("Value", "LoRa1121F33", 12.2, False),
                       ("Footprint", "", 0, True), ("Datasheet", "", 0, True),
                       ("Description", "NiceRF LoRa1121F33-2G4, 39.0 x 21.0 mm, 18 castellated pads; underside pads A/B are GND (pad 2) with filled via-in-pad", 0, True)):
        hide = "\n\t\t(hide yes)" if h else ""
        items.append(f'\t(property "{k}" "{v}"\n\t\t(at 0 {y} 0)\n\t\t(layer "F.{"SilkS" if k == "Reference" else "Fab"}"){hide}\n\t\t(uuid "{U()}")\n'
                     f'\t\t(effects\n\t\t\t(font\n\t\t\t\t(size 1 1)\n\t\t\t\t(thickness 0.15)\n\t\t\t)\n\t\t)\n\t)')
    for k in range(9):
        x = -19.5 + 3.78 + k * 3.93
        for num, y in ((str(k + 1), 9.85), (str(18 - k), -9.85)):
            items.append(f'\t(pad "{num}" smd rect\n\t\t(at {x:.3f} {y})\n\t\t(size 1.6 2.3)\n\t\t(layers "F.Cu" "F.Mask" "F.Paste")\n\t\t(uuid "{U()}")\n\t)')

    def ln(layer, x1, y1, x2, y2, w):
        return (f'\t(fp_line\n\t\t(start {x1} {y1})\n\t\t(end {x2} {y2})\n\t\t(stroke\n\t\t\t(width {w})\n\t\t\t(type solid)\n\t\t)\n'
                f'\t\t(layer "{layer}")\n\t\t(uuid "{U()}")\n\t)')
    for layer, e, w in (("F.Fab", (19.5, 10.5), 0.1), ("F.CrtYd", (19.75, 11.25), 0.05)):
        X, Y = e
        items += [ln(layer, -X, -Y, X, -Y, w), ln(layer, X, -Y, X, Y, w), ln(layer, X, Y, -X, Y, w), ln(layer, -X, Y, -X, -Y, w)]
    # underside exposed pads (datasheet V1.3 p.6) are GND, the module's heat path (Michael, 2026-11-20). Printed and
    # drawn sizes disagree: the copper is the union of both (the old keep-out less its 0.25 mm margin), paste 60 %.
    # Numbered "2" (a GND pin) so they join GND with no new symbol pin. Each carries a 1.2 mm grid of 0.3 / 0.6 mm
    # vias (board minimum hole), epoxy-filled and capped (via-in-pad), solid zone connection, no spokes.
    for name, (x1, y1, x2, y2) in (("A", (-1.36, -7.28, 4.14, -1.77)), ("B", (4.85, 2.97, 11.06, 6.02))):
        cx, cy, w, h = (x1 + x2) / 2, (y1 + y2) / 2, x2 - x1, y2 - y1
        items.append(f'\t(pad "2" smd rect\n\t\t(at {cx:.3f} {cy:.3f})\n\t\t(size {w:.2f} {h:.2f})\n\t\t(layers "F.Cu" "F.Mask" "F.Paste")\n'
                     f'\t\t(solder_paste_margin_ratio -0.2)\n\t\t(zone_connect 2)\n\t\t(uuid "{U()}")\n\t)')
        nx, ny = int((w - 0.6) // 1.2) + 1, int((h - 0.6) // 1.2) + 1
        for i in range(nx):
            for j in range(ny):
                vx, vy = cx + (i - (nx - 1) / 2) * 1.2, cy + (j - (ny - 1) / 2) * 1.2
                items.append(f'\t(pad "2" thru_hole circle\n\t\t(at {vx:.3f} {vy:.3f})\n\t\t(size 0.6 0.6)\n\t\t(drill 0.3)\n'
                             f'\t\t(layers "*.Cu")\n\t\t(remove_unused_layers no)\n\t\t(zone_connect 2)\n\t\t(uuid "{U()}")\n\t)')
    items.append(f'\t(fp_text user "underside pads = GND, filled via-in-pad"\n\t\t(at 1.4 0 0)\n\t\t(layer "F.Fab")\n\t\t(uuid "{U()}")\n'
                 f'\t\t(effects\n\t\t\t(font\n\t\t\t\t(size 0.8 0.8)\n\t\t\t\t(thickness 0.12)\n\t\t\t)\n\t\t)\n\t)')
    items.append(f'\t(fp_circle\n\t\t(center -17.6 11.3)\n\t\t(end -17.3 11.3)\n\t\t(stroke\n\t\t\t(width 0.2)\n\t\t\t(type solid)\n\t\t)\n'
                 f'\t\t(fill yes)\n\t\t(layer "F.SilkS")\n\t\t(uuid "{U()}")\n\t)')
    return ('(footprint "NiceRF_LoRa1121F33"\n\t(version 20260206)\n\t(generator "hub_core")\n\t(layer "F.Cu")\n'
            '\t(descr "NiceRF LoRa1121F33-2G4 (LR1121), from datasheet V1.3 section 9")\n\t(attr smd)\n' + "\n".join(items) + "\n" + MODEL + "\t(embedded_fonts no)\n)\n")


def main():
    open(f"{B}/footprints.pretty/NiceRF_LoRa1121F33.kicad_mod", "w").write(footprint())
    root = Sheet(ROOT)
    old = root.sym("U13")
    ox, oy, _ = at_of(old)
    rf1 = root.src(root.sym("RF1"))
    gnd_src = root.src(next(s for s in root.symbols() if unq(s.get("lib_id")[1]) == "power:GND"))
    path = unq(old.get("instances").get("project").get("path")[1])
    subprocess.run([sys.executable, f"{T}/delete_parts.py", ROOT, "U13", "U30", "R90", "R92", "R95", "R96"], check=True)

    root = Sheet(ROOT)
    root.append_top(wire(375.92, 228.6, 382.27, 228.6))  # re-join RF1 pin 5 to its RF1_ANT label (trim took the joint)
    glob = set()
    import glob as g_
    for f in g_.glob(f"{B}/*.kicad_sch"):
        glob |= {unq(n[1]) for n in Sheet(f).items("global_label")}
    glob |= {"RF_CE"}
    lid = "hub_core:LoRa1121F33"
    lt = lib_symbol(lid)
    ls = root.root.get("lib_symbols")
    root.queue(ls.end - 1, ls.end - 1, "\t" + lt + "\n\t")
    hk = open(f"{B}/symbols/hub_core.kicad_sym").read()
    if '"LoRa1121F33"' not in hk:
        hk = hk.rstrip().rstrip(")") + "\t" + lt.replace(f'"{lid}"', '"LoRa1121F33"', 1) + "\n)\n"
        open(f"{B}/symbols/hub_core.kicad_sym", "w").write(hk)
    node_lib = parse(lt)
    pins_txt = "".join(f'\t\t(pin "{p}"\n\t\t\t(uuid "{new_uuid()}")\n\t\t)\n' for p in [p[0] for p in PINS] + GNDS)
    inst = (f'(symbol\n\t\t(lib_id "{lid}")\n\t\t(at {fmt(ox)} {fmt(oy)} 0)\n\t\t(unit 1)\n\t\t(body_style 1)\n\t\t(exclude_from_sim no)\n'
            f'\t\t(in_bom yes)\n\t\t(on_board yes)\n\t\t(in_pos_files yes)\n\t\t(dnp no)\n\t\t(uuid "{new_uuid()}")\n'
            + "".join(f'\t\t(property "{k}" "{v}"\n\t\t\t(at {fmt(ox + 12)} {fmt(oy + dy)} 0)\n{"			(hide yes)" + chr(10) if h else ""}'
                      f'\t\t\t(effects\n\t\t\t\t(font\n\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t)\n\t\t\t\t(justify left)\n\t\t\t)\n\t\t)\n'
                      for k, v, dy, h in (("Reference", "U13", -17.78, False), ("Value", "LoRa1121F33-2G4-433MHz", -15.24, False),
                                          ("Footprint", "FC_DEV_BOARD:NiceRF_LoRa1121F33", 0, True), ("Datasheet", "", 0, True)))
            + pins_txt + f'\t\t(instances\n\t\t\t(project "FC_V3.2_Hub_Core"\n\t\t\t\t(path "{path}"\n\t\t\t\t\t(reference "U13")\n'
            f'\t\t\t\t\t(unit 1)\n\t\t\t\t)\n\t\t\t)\n\t\t)\n\t)')
    out = [inst]
    node = parse(inst)
    netfor = {p[0]: p[5] for p in PINS}
    pw = [900]

    def gnd(x, y):
        pw[0] += 1
        gx, gy = [float(v) for v in re.search(r"\(at ([\d\.\-]+) ([\d\.\-]+)", gnd_src).groups()]
        t = re.sub(r"\(at ([\d\.\-]+) ([\d\.\-]+)( [\d\.\-]+)?\)", lambda m: f"(at {fmt(float(m.group(1)) - gx + x)} {fmt(float(m.group(2)) - gy + y)}{m.group(3) or ''})", gnd_src)
        t = re.sub(r'\(uuid "[^"]+"\)', lambda m: f'(uuid "{new_uuid()}")', t)
        ref = re.search(r'\(property "Reference" "([^"]+)"', t).group(1)
        return t.replace(f'"{ref}"', f'"#PWR0{pw[0]}"')

    done = set()
    for num, nm, px, py, ang, ln_, et in lib_pins(node_lib):
        wx, wy = pin_world(node, px, py)
        if (wx, wy) in done:
            continue
        done.add((wx, wy))
        dx, dy = pin_out_dir(node, ang)
        ex, ey = wx + dx * 2.54, wy + dy * 2.54
        out.append(wire(wx, wy, ex, ey))
        if nm == "GND":
            out.append(gnd(ex, ey))
            continue
        net = netfor[num]
        a = {(1, 0): 0, (-1, 0): 180, (0, -1): 90, (0, 1): 270}[(round(dx), round(dy))]
        out.append(label(net, ex, ey, a, kind="global_label" if net in glob else "label", shape="bidirectional"))

    # RF2: clone RF1 (MMCX) for the 2.4 GHz port
    rx = float(re.search(r"\(at ([\d\.\-]+) ([\d\.\-]+)", rf1).group(1))
    ry = float(re.search(r"\(at ([\d\.\-]+) ([\d\.\-]+)", rf1).group(2))
    t2 = re.sub(r"\(at ([\d\.\-]+) ([\d\.\-]+)( [\d\.\-]+)?\)", lambda m: f"(at {fmt(float(m.group(1)))} {fmt(float(m.group(2)) + 22.86)}{m.group(3) or ''})", rf1)
    t2 = re.sub(r'\(uuid "[^"]+"\)', lambda m: f'(uuid "{new_uuid()}")', t2)
    t2 = t2.replace('(property "Reference" "RF1"', '(property "Reference" "RF2"').replace('(reference "RF1")', '(reference "RF2")')
    out.append(t2)
    rnode = parse(t2)
    rlib = root.lib_symbol(unq(rnode.get("lib_id")[1]))
    seen = set()
    for num, nm, px, py, ang, ln_, et in lib_pins(rlib):
        wx, wy = pin_world(rnode, px, py)
        if (wx, wy) in seen:
            continue
        seen.add((wx, wy))
        dx, dy = pin_out_dir(rnode, ang)
        ex, ey = wx + dx * 2.54, wy + dy * 2.54
        out.append(wire(wx, wy, ex, ey))
        if num == "5":
            out.append(label("RF2_ANT", ex, ey, {(1, 0): 0, (-1, 0): 180, (0, -1): 90, (0, 1): 270}[(round(dx), round(dy))]))
        else:
            out.append(gnd(ex, ey))
    out.append(text_note(
        "V3.2 VARIANT E RADIO: U13 = G-NiceRF LoRa1121F33-2G4-433MHz (Semtech LR1121), LCSC C53243927.\n"
        "One module, one band at a time: sub-GHz ANT (pin 10) -> RF1 MMCX, ANT_2G4 (pin 9) -> RF2 MMCX.\n"
        "Supply RF_VCC 5 V from U12 LT8610AB (2.5 A): module peak <1.2 A at 2.4 GHz TxPower 5 (1.4 A at 13).\n"
        "Firmware caps 433 MHz output at 30 dBm unless the licence allows more; 2.4 GHz TxPower <= 5 (NiceRF note).\n"
        "CE (pin 5, LDO enable, internal pull-up) on MCU RF_CE: low = sleep. Footprint pad x positions APPROXIMATE.", ox - 30, oy + 26))
    for t in out:
        root.append_top(t)
    root.commit()

    # MCU sheet: no-connect the freed pins, PA3 becomes RF_CE
    sh = Sheet(MCU)
    u = sh.sym("U18")
    lib = sh.lib_symbol(unq(u.get("lib_id")[1]))
    pts = {}
    for num, nm, px, py, ang, ln_, et in lib_pins(lib):
        pts[tuple(round(v, 3) for v in pin_world(u, px, py))] = nm
    R = lambda x, y: (round(x, 3), round(y, 3))
    wires = [(w, *[R(float(p[1]), float(p[2])) for p in w.get("pts").all("xy")]) for w in sh.items("wire")]
    for lb in sh.items("global_label"):
        name = unq(lb[1])
        if name not in REMOVED and name != "RF1_RX_EN":
            continue
        lp = R(*at_of(lb)[:2])
        for w, a, bb in wires:
            other = bb if a == lp else a if bb == lp else None
            if other is None or other not in pts:
                continue
            if name == "RF1_RX_EN":
                sh.queue(lb.start, lb.end, sh.src(lb).replace('"RF1_RX_EN"', '"RF_CE"', 1))
            else:
                sh.delete(lb)
                sh.delete(w)
                sh.append_top(no_connect(*other))
            break
    sh.commit()
    print("LR1121 swap done")


if "--footprint" in sys.argv:   # regenerate only the footprint file
    open(f"{B}/footprints.pretty/NiceRF_LoRa1121F33.kicad_mod", "w").write(footprint())
else:
    main()
