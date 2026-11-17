"""Replace the RP2350B island with an STM32U575VIT6 island (radio-stick V3 heritage) on the hub core.

- Deletes U18 RP2350B, U11 QSPI flash, the 12 MHz crystal, the 1V1 regulator parts and the boot straps.
- Keeps U5 as the PSRAM, now APS6404L-3SQR-SN (8 MB) on OCTOSPI1 (labels QSPI_*/PSRAM_CS renamed OSPI_*).
- Moves SD NAND U2 from SPI1 to SDMMC1 (4-bit) with pull-ups.
- BOOT0: the USBBOOT line (SW1, J16.1) is active low; Q12 P-FET inverts it so BOOT0 goes high.
- Places STM32U575VITx with a stub and label per pin from u5_pinmap.MAP; unused pins get no-connect flags.
Usage: swap_u5.py <board_dir>
"""
import glob
import re
import subprocess
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from sch import Sheet, at_of, fmt, label, lib_pins, new_uuid, no_connect, parse, pin_out_dir, pin_world, text_note, unq, wire
import gen_pack as G
from u5_pinmap import MAP

B = sys.argv[1]
T = __file__.rsplit("/", 1)[0]
SHEET = f"{B}/RP2350.kicad_sch"
ROOT = f"{B}/FC_V3.2_Hub_Core.kicad_sch"
MCU_AT = (330.2, 152.4)
POWER = {"+3V3": "power:+3V3", "GND": "power:GND"}
PWR_PINS = {"VDD": "+3V3", "VDDA": "+3V3", "VREF+": "+3V3", "VDDUSB": "+3V3", "VBAT": "+3V3",
            "VSS": "GND", "VSSA": "GND", "VREF-": "GND"}
SPECIAL = {"VCAP": "VCAP", "NRST": "FC_RESET", "PH0": "HSE_IN", "PH1": "HSE_OUT", "PC14": "LSE_IN",
           "PC15": "LSE_OUT", "PH3": "BOOT0"}
FP_C = "Capacitor_SMD:C_0402_1005Metric"
FP_R = "Resistor_SMD:R_0402_1005Metric"
ISLAND = [  # ref, lib_id, value, footprint, {pin: net}
    ("Y2", "Device:Crystal_GND24", "16MHz", "Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm", {"1": "HSE_IN", "2": "GND", "3": "HSE_OUT", "4": "GND"}),
    ("C89", "Device:C", "12pF", FP_C, {"1": "HSE_IN", "2": "GND"}),
    ("C90", "Device:C", "12pF", FP_C, {"1": "HSE_OUT", "2": "GND"}),
    ("Y3", "Device:Crystal", "32.768kHz", "Crystal:Crystal_SMD_3215-2Pin_3.2x1.5mm", {"1": "LSE_IN", "2": "LSE_OUT"}),
    ("C91", "Device:C", "10pF", FP_C, {"1": "LSE_IN", "2": "GND"}),
    ("C92", "Device:C", "10pF", FP_C, {"1": "LSE_OUT", "2": "GND"}),
    ("C93", "Device:C", "4.7uF", FP_C, {"1": "VCAP", "2": "GND"}),
    ("C94", "Device:C", "100nF", FP_C, {"1": "FC_RESET", "2": "GND"}),
    ("C95", "Device:C", "1uF", FP_C, {"1": "+3V3", "2": "GND"}),
    ("C96", "Device:C", "1uF", FP_C, {"1": "+3V3", "2": "GND"}),
    ("Q12", "Transistor_FET:AO3401A", "AO3401A", "Package_TO_SOT_SMD:SOT-23", {"1": "USBBOOT", "2": "+3V3", "3": "BOOT0"}),
    ("R141", "Device:R", "10k", FP_R, {"1": "+3V3", "2": "USBBOOT"}),
    ("R142", "Device:R", "10k", FP_R, {"1": "BOOT0", "2": "GND"}),
    ("R143", "Device:R", "10k", FP_R, {"1": "+3V3", "2": "SDMMC1_CMD"}),
    ("R144", "Device:R", "10k", FP_R, {"1": "+3V3", "2": "SDMMC1_D0"}),
    ("R145", "Device:R", "10k", FP_R, {"1": "+3V3", "2": "SDMMC1_D1"}),
    ("R146", "Device:R", "10k", FP_R, {"1": "+3V3", "2": "SDMMC1_D2"}),
]
RENAME_LOCAL = {"QSPI_SD0": "OSPI_IO0", "QSPI_SD1": "OSPI_IO1", "QSPI_SD2": "OSPI_IO2", "QSPI_SD3": "OSPI_IO3",
                "QSPI_SCLK": "OSPI_CLK", "PSRAM_CS": "OSPI_NCS", "SPARE_GPIO44_ADC4": "FDCAN1_RX",
                "SPARE_GPIO45_ADC5": "FDCAN1_TX", "SPARE_GPIO46_ADC6": "SPARE_PA4", "SPARE_GPIO47_ADC7": "SPARE_PB10"}
DELETE_MCU_SHEET = ["U18", "U11", "R2", "R9", "R91", "Y1", "C63", "C64", "R93", "L3", "C66", "C67", "C69", "C70", "R94", "C68"]
DELETE_ROOT = ["D4", "R10"]


def run(*a):
    subprocess.run([sys.executable, *a], check=True)


def relabel(path, mapping, kinds=("label", "global_label")):
    sh = Sheet(path)
    for k in kinds:
        for n in sh.items(k):
            new = mapping.get(unq(n[1]))
            if new:
                sh.queue(n.start, n.end, sh.src(n).replace(f'"{unq(n[1])}"', f'"{new}"', 1))
    sh.commit()


def main():
    run(f"{T}/delete_parts.py", SHEET, *DELETE_MCU_SHEET)
    run(f"{T}/delete_parts.py", ROOT, *DELETE_ROOT)
    relabel(SHEET, RENAME_LOCAL)
    for f in glob.glob(f"{B}/*.kicad_sch"):
        relabel(f, {"SPI1_CS1": "SDMMC1_D3"})

    # SD NAND U2 to SDMMC1: drop no-connect flags on DAT1/DAT2, then repin
    root = Sheet(ROOT)
    u2 = root.sym("U2")
    lib = root.lib_symbol(unq(u2.get("lib_id")[1]))
    nc_pts = {tuple(round(v, 3) for v in pin_world(u2, p[2], p[3])) for p in lib_pins(lib) if p[0] in ("1", "7")}
    for n in root.items("no_connect"):
        if tuple(round(v, 3) for v in at_of(n)[:2]) in nc_pts:
            root.delete(n)
    root.commit()
    run(f"{T}/repin.py", ROOT, "U2.3=SDMMC1_CK:global", "U2.5=SDMMC1_CMD:global", "U2.6=SDMMC1_D0:global",
        "U2.1=SDMMC1_D2:global", "U2.7=SDMMC1_D1:global")

    globals_ = {"SDMMC1_CK", "SDMMC1_CMD", "SDMMC1_D0", "SDMMC1_D1", "SDMMC1_D2", "SDMMC1_D3"}
    for f in glob.glob(f"{B}/*.kicad_sch"):
        globals_ |= {unq(n[1]) for n in Sheet(f).items("global_label")}

    sh = Sheet(SHEET)
    path = unq(sh.sym("U5").get("instances").get("project").get("path")[1])
    # U5 is now the 8 MB PSRAM
    u5 = sh.sym("U5")
    for p in u5.all("property"):
        if unq(p[1]) == "Value":
            sh.queue(p.start, p.end, re.sub(r'^\(property "Value" "[^"]*"', '(property "Value" "APS6404L-3SQR-SN"', sh.src(p)))
    for t in sh.items("text"):
        if "RP2350B GPIO MAP" in unq(t[1]):
            sh.delete(t)

    have = {unq(s[1]) for s in sh.root.get("lib_symbols").all("symbol")}
    need = {"MCU_ST_STM32U5:STM32U575VITx", "Device:Crystal", "Transistor_FET:AO3401A", "Device:R", "Device:C", "Device:Crystal_GND24"}
    ls = sh.root.get("lib_symbols")
    add = "".join("\t" + G.lib_text(l) + "\n\t" for l in sorted(need - have))
    sh.queue(ls.end - 1, ls.end - 1, add)
    libnodes = {l: (parse(sh.src(sh.lib_symbol(l))) if l in have else parse(G.lib_text(l))) for l in need}
    pwr = [800]
    out = []

    def inst(lib_id, ref, value, fp, x, y):
        lib = libnodes.get(lib_id) or parse(G.lib_text(lib_id))
        pins = sorted({p[0] for p in lib_pins(lib)}, key=lambda n: int(n) if n.isdigit() else 0)
        hidden = ref.startswith("#")
        props = [("Reference", ref, -5.08, hidden), ("Value", value, 5.08, False), ("Footprint", fp, 0, True), ("Datasheet", "", 0, True)]
        ptxt = "".join(f'\t\t(property "{k}" "{v}"\n\t\t\t(at {fmt(x + 5)} {fmt(y + dy)} 0)\n{"			(hide yes)" + chr(10) if h else ""}'
                       f'\t\t\t(effects\n\t\t\t\t(font\n\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t)\n\t\t\t\t(justify left)\n\t\t\t)\n\t\t)\n'
                       for k, v, dy, h in props)
        pt = "".join(f'\t\t(pin "{n}"\n\t\t\t(uuid "{new_uuid()}")\n\t\t)\n' for n in pins)
        return (f'(symbol\n\t\t(lib_id "{lib_id}")\n\t\t(at {fmt(x)} {fmt(y)} 0)\n\t\t(unit 1)\n\t\t(body_style 1)\n\t\t(exclude_from_sim no)\n'
                f'\t\t(in_bom {"no" if hidden else "yes"})\n\t\t(on_board {"no" if hidden else "yes"})\n\t\t(in_pos_files {"no" if hidden else "yes"})\n'
                f'\t\t(dnp no)\n\t\t(uuid "{new_uuid()}")\n{ptxt}{pt}\t\t(instances\n\t\t\t(project "FC_V3.2_Hub_Core"\n'
                f'\t\t\t\t(path "{path}"\n\t\t\t\t\t(reference "{ref}")\n\t\t\t\t\t(unit 1)\n\t\t\t\t)\n\t\t\t)\n\t\t)\n\t)')

    def terminal(net, x, y, dx, dy):
        if net in POWER:
            pwr[0] += 1
            out.append(inst(POWER[net], f"#PWR0{pwr[0]}", net, "", x, y))
            return
        a = {(1, 0): 0, (-1, 0): 180, (0, -1): 90, (0, 1): 270}[(round(dx), round(dy))]
        out.append(label(net, x, y, a, kind="global_label" if net in globals_ else "label", shape="bidirectional"))

    def place(lib_id, ref, value, fp, x, y, netfor):
        t = inst(lib_id, ref, value, fp, x, y)
        out.append(t)
        node = parse(t)
        seen = set()
        for num, name, px, py, ang, ln, et in lib_pins(libnodes[lib_id]):
            wx, wy = pin_world(node, px, py)
            if (wx, wy) in seen:
                continue
            seen.add((wx, wy))
            net = netfor(num, name)
            if net is None:
                out.append(no_connect(wx, wy))
                continue
            dx, dy = pin_out_dir(node, ang)
            ex, ey = wx + dx * 2.54, wy + dy * 2.54
            out.append(wire(wx, wy, ex, ey))
            terminal(net, ex, ey, dx, dy)

    by_pin = {pin: net for net, (pin, fn) in MAP.items()}
    place("MCU_ST_STM32U5:STM32U575VITx", "U18", "STM32U575VIT6", "Package_QFP:LQFP-100_14x14mm_P0.5mm", *MCU_AT,
          lambda num, name: PWR_PINS.get(name) or SPECIAL.get(name) or by_pin.get(name))
    for i, (ref, lib_id, value, fp, nets) in enumerate(ISLAND):
        place(lib_id, ref, value, fp, 225 + (i % 6) * 22.86, 240 + (i // 6) * 17.78, lambda num, name, n=nets: n.get(num))

    rows = sorted(MAP.items(), key=lambda kv: (kv[1][0][:2], int(re.sub(r"\D", "", kv[1][0]))))
    half = (len(rows) + 1) // 2
    cols = [rows[:half], rows[half:]]
    for c, col in enumerate(cols):
        body = ("STM32U575VIT6 PIN MAP (checked by tools/u5_pinmap.py against ST STM32_open_pin_data)\n" if c == 0 else "\n") + \
            "\n".join(f"{pin:<5} {fn:<17} {net}" for net, (pin, fn) in col)
        out.append(text_note(body, 380 if c else 300, 30, 1.0))
    out.append(text_note(
        "MCU ISLAND (radio-stick V3 heritage): HSE 16 MHz Y2, LSE 32.768 kHz Y3, VCAP 4.7 uF, NRST 100 nF,\n"
        "VDDA/VDDUSB 1 uF; VDD decoupling C71-C78 + C75 kept. Never fit a Q-suffix (SMPS) part: pinout differs.\n"
        "Non-Q LQFP-100 U575/U585/U5A5 share this footprint: U5A5VJT6 (2.5 MB SRAM) drops in when stocked.\n"
        "BOOT0: USBBOOT (SW1, J16.1) is active low; Q12 inverts it, R142 holds BOOT0 low.\n"
        "U5 = APS6404L-3SQR-SN 8 MB PSRAM on OCTOSPI1 (memory-mapped). U2 SD NAND on SDMMC1 4-bit.", 225, 228, 1.0))
    for t in out:
        sh.append_top(t)
    sh.commit()
    print("U575 island placed:", len(out), "items")
    run(f"{T}/prune.py", SHEET, "GPIO0", "FLASH_SS", "BOOTSEL", "VREG_LX", "QSPI_SS", "XIN", "XOUT", "VREG_AVDD")
    run(f"{T}/prune.py", ROOT)


main()
