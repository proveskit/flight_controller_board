"""Replace U18 RP2350A (RP2350_60QFN) with RP2350B (KiCad lib) on RP2350.kicad_sch.

Old pin endpoints keep their wiring; each wired endpoint gets a label/power symbol carrying the
old net so nothing dangles. The new symbol sits in fresh space with a stub + label per pin.
Usage: swap_mcu.py <board_dir> <netlist.xml of the pre-change board>
"""
import re
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from sch import (Sheet, at_of, label, lib_pins, new_uuid, no_connect, parse, pin_out_dir, pin_world,
                 text_note, unq, wire, fmt)

BOARD, NETLIST = sys.argv[1], sys.argv[2]
LIB = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols/MCU_RaspberryPi.kicad_sym"
NEW_AT = (340.36, 124.46)
POWER = {"+3V3": "power:+3V3", "+1V1": "power:+1V1", "GND": "power:GND"}

# New-GPIO assignments (expander lines moved onto RP2350B bank 1). GPIO0-29 keep V5e nets.
NEW_GPIO = {
    "GPIO20": "PAYLOAD_BATT_ENABLE",
    "GPIO30": "FACE0_ENABLE", "GPIO31": "FACE1_ENABLE", "GPIO32": "FACE2_ENABLE",
    "GPIO33": "FACE3_ENABLE", "GPIO34": "FACE4_ENABLE", "GPIO35": "FACE5_ENABLE",
    "GPIO36": "~{CHARGE}", "GPIO37": "ENABLE_Heater", "GPIO38": "PAYLOAD_PWR_ENABLE",
    "GPIO39": "FIRE_DEPLOY2_B",
    "GPIO40/ADC0": "RF2_RX_EN", "GPIO41/ADC1": "RF2_IO1", "GPIO42/ADC2": "RF2_IO0",
    "GPIO43/ADC3": "RF2_TX_EN",
    "GPIO44/ADC4": "SPARE_GPIO44_ADC4", "GPIO45/ADC5": "SPARE_GPIO45_ADC5",
    "GPIO46/ADC6": "SPARE_GPIO46_ADC6", "GPIO47/ADC7": "SPARE_GPIO47_ADC7",
}
RENAME = {"SWD": "SWDIO", "QSPI_SS": "~{QSPI_SS}"}


def norm_old(name):
    name = re.sub(r"_ADC\d$", "", name)
    return RENAME.get(name, name)


def short(net):
    return net.rsplit("/", 1)[-1]


def main():
    nl = ET.parse(NETLIST)
    pinnet = {}
    for n in nl.iter("net"):
        for nd in n.iter("node"):
            if nd.get("ref") == "U18":
                pinnet[nd.get("pin")] = n.get("name")

    sh = Sheet(f"{BOARD}/RP2350.kicad_sch")
    u = sh.sym("U18")
    old_lib_id = unq(u.get("lib_id")[1])
    old_lib = sh.lib_symbol(old_lib_id)

    # what kind of label carries each net on this sheet
    import glob
    gl = set()
    for f in glob.glob(f"{BOARD}/*.kicad_sch"):
        gl |= {unq(n[1]) for n in Sheet(f).items("global_label")}

    # endpoint occupancy
    wired = set()
    for w in sh.items("wire"):
        for p in w.get("pts").all("xy"):
            wired.add((round(float(p[1]), 3), round(float(p[2]), 3)))
    labels_at = {}
    for k in ("label", "global_label"):
        for n in sh.items(k):
            x, y, _ = at_of(n)
            labels_at.setdefault((round(x, 3), round(y, 3)), []).append(n)

    pwr_n = [400]
    instance_path = u.get("instances").get("project").get("path")
    path = unq(instance_path[1])
    proj = unq(u.get("instances").get("project")[1])

    def power_sym(lib_id, x, y, rot):
        pwr_n[0] += 1
        ref = f"#PWR0{pwr_n[0]}"
        val = lib_id.split(":")[1]
        return (f'(symbol\n\t\t(lib_id "{lib_id}")\n\t\t(at {fmt(x)} {fmt(y)} {fmt(rot)})\n\t\t(unit 1)\n'
                f'\t\t(exclude_from_sim no)\n\t\t(in_bom yes)\n\t\t(on_board yes)\n\t\t(dnp no)\n'
                f'\t\t(uuid "{new_uuid()}")\n'
                f'\t\t(property "Reference" "{ref}"\n\t\t\t(at {fmt(x)} {fmt(y)} 0)\n\t\t\t(hide yes)\n'
                f'\t\t\t(effects\n\t\t\t\t(font\n\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t)\n\t\t\t)\n\t\t)\n'
                f'\t\t(property "Value" "{val}"\n\t\t\t(at {fmt(x)} {fmt(y - 3.81)} 0)\n'
                f'\t\t\t(effects\n\t\t\t\t(font\n\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t)\n\t\t\t)\n\t\t)\n'
                f'\t\t(property "Footprint" ""\n\t\t\t(at {fmt(x)} {fmt(y)} 0)\n\t\t\t(hide yes)\n'
                f'\t\t\t(effects\n\t\t\t\t(font\n\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t)\n\t\t\t)\n\t\t)\n'
                f'\t\t(pin "1"\n\t\t\t(uuid "{new_uuid()}")\n\t\t)\n'
                f'\t\t(instances\n\t\t\t(project "{proj}"\n\t\t\t\t(path "{path}"\n'
                f'\t\t\t\t\t(reference "{ref}")\n\t\t\t\t\t(unit 1)\n\t\t\t\t)\n\t\t\t)\n\t\t)\n\t)')

    def terminate(net, x, y, dx, dy):
        """Text for a net terminal at (x,y) whose wire leaves in direction (dx,dy)."""
        if net in POWER:
            # power symbols point up for supplies, down for GND
            return power_sym(POWER[net], x, y, 0 if net != "GND" else 0)
        name = short(net)
        ang = {(1, 0): 0, (-1, 0): 180, (0, -1): 90, (0, 1): 270}[(round(dx), round(dy))]
        kind = "global_label" if name in gl else "label"
        return label(name, x, y, ang, kind=kind, shape="bidirectional")

    out = []
    # 1. old endpoints
    done = set()
    for num, name, px, py, ang, ln, et in lib_pins(old_lib):
        wx, wy = pin_world(u, px, py)
        key = (round(wx, 3), round(wy, 3))
        if key in done:
            continue
        done.add(key)
        net = pinnet[num]
        if key in wired and key not in labels_at:
            dx, dy = pin_out_dir(u, ang)
            out.append(terminate(net, wx, wy, -dx, -dy) if net not in POWER else terminate(net, wx, wy, 0, -1))
        for lab in labels_at.get(key, []):
            if key not in wired:
                sh.delete(lab)

    # 2. new symbol
    libtxt = open(LIB).read()
    lroot = parse(libtxt)
    B = [s for s in lroot.all("symbol") if unq(s[1]) == "RP2350B"][0]
    btxt = libtxt[B.start:B.end].replace('(symbol "RP2350B"', '(symbol "MCU_RaspberryPi:RP2350B"', 1)
    btxt = re.sub(r'\n\t\t\(property private "KLC[^\n]*\n(?:\t\t\t[^\n]*\n)*?\t\t\)', "", btxt)
    lib_syms = sh.root.get("lib_symbols")
    sh.queue(old_lib.start, old_lib.end, btxt.replace("\n\t", "\n\t\t").replace("\n)", "\n\t)") if False else btxt)

    inst = sh.src(u)
    inst = inst.replace(f'(lib_id "{old_lib_id}")', '(lib_id "MCU_RaspberryPi:RP2350B")')
    ox, oy, _ = at_of(u)
    nx, ny = NEW_AT
    inst = re.sub(r"\(at ([\d\.\-]+) ([\d\.\-]+)( [\d\.\-]+)?\)",
                  lambda m: f"(at {fmt(float(m.group(1)) - ox + nx)} {fmt(float(m.group(2)) - oy + ny)}{m.group(3) or ''})",
                  inst)
    inst = inst.replace('"RP2350_60QFN"', '"RP2350B"')
    inst = re.sub(r'\(property "Footprint" "[^"]*"', '(property "Footprint" "Package_DFN_QFN:QFN-80-1EP_10x10mm_P0.4mm_EP3.4x3.4mm"', inst)
    inst = re.sub(r'\(uuid "[^"]+"\)', lambda m: f'(uuid "{new_uuid()}")', inst, count=1)
    pins_txt = "".join(f'\t\t(pin "{n}"\n\t\t\t(uuid "{new_uuid()}")\n\t\t)\n' for n in range(1, 82))
    inst = re.sub(r'(\t*\(pin "\d+"\n\t*\(uuid "[^"]+"\)\n\t*\)\n)+', pins_txt, inst)
    sh.delete(u)
    out.append(inst.strip())

    # 3. new pin terminals
    newsym = parse(inst)
    by_old = {}
    for num, name, *_ in lib_pins(old_lib):
        by_old.setdefault(norm_old(name), pinnet[num])
    seen = set()
    nc = []
    for num, name, px, py, ang, ln, et in lib_pins(B):
        wx, wy = pin_world(newsym, px, py)
        if (wx, wy) in seen:
            continue
        seen.add((wx, wy))
        net = NEW_GPIO.get(name) or by_old.get(name)
        if net is None:
            raise SystemExit(f"no net for RP2350B pin {num} {name}")
        if net.startswith("SPARE_"):
            dx, dy = pin_out_dir(newsym, ang)
            ex, ey = wx + dx * 5.08, wy + dy * 5.08
            out.append(wire(wx, wy, ex, ey))
            out.append(label(net, ex, ey, 0 if dx > 0 else 180))
            continue
        dx, dy = pin_out_dir(newsym, ang)
        ex, ey = wx + dx * 5.08, wy + dy * 5.08
        out.append(wire(wx, wy, ex, ey))
        if net in POWER:
            out.append(power_sym(POWER[net], ex, ey, 0 if net != "GND" else 0))
        else:
            out.append(terminate(net, ex, ey, dx, dy))

    note = ("RP2350B GPIO MAP (V3.2 hub core). GPIO0-29 unchanged from V5e.\n"
            "GPIO20 PAYLOAD_BATT_ENABLE (was ~GPIO_EXPANDER_RESET).\n"
            "GPIO30-35 FACE0..FACE5_ENABLE, GPIO36 ~CHARGE, GPIO37 ENABLE_Heater,\n"
            "GPIO38 PAYLOAD_PWR_ENABLE, GPIO39 FIRE_DEPLOY2_B,\n"
            "GPIO40 RF2_RX_EN, GPIO41 RF2_IO1, GPIO42 RF2_IO0, GPIO43 RF2_TX_EN,\n"
            "GPIO44-47 (ADC4-7) spare, test points TP44-TP47 on this sheet.\n"
            "Former MCP23017 U9 lines; GPB6 ~5V_RESET dropped (was orphaned).\n"
            "GPIO26-29 lose ADC on RP2350B (ADC moves to GPIO40-47): none of their V5e nets use ADC.")
    out.append(text_note(note, 300.0, 40.0))

    for t in out:
        sh.append_top(t)
    sh.text = sh.text.replace('(paper "A4")', '(paper "A3")', 1)
    sh.commit()
    print("ok", len(out), "items")


main()
