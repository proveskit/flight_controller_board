"""Generate battery_pack_v2.kicad_sch (on-board 2S2P pack, protector, FET inhibits) and hook it into the root.

The circuit is the PARTS table below: ref, symbol, value, footprint, {pin: net}. Every pin gets a short
stub and a label, global for nets shared with other sheets. Rerunnable: it rewrites the sheet and
replaces its root sheet symbol.
Usage: gen_pack.py <board_dir>
"""
import re
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from sch import Sheet, Stamper, derived_uuid, fmt, label, lib_pins, new_uuid, no_connect, parse, pin_out_dir, pin_world, text_note, unq, wire

BOARD = sys.argv[1]
SYMDIR = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols"
PROJECT = "FC_V3.2_Hub_Core"
SHEETFILE = "battery_pack_v2.kicad_sch"
SHEETNAME = "Battery Pack and Inhibits"
GLOBAL = {"Dir_Chrg_In", "VBATT_SENSE", "VBUSP", "VSOLAR", "VSOLAR_INH", "BATT_SDA", "BATT_SCL"}
POWER = {"GND": "power:GND", "+3V3": "power:+3V3"}

FP_R = "Resistor_SMD:R_0402_1005Metric"
FP_C = "Capacitor_SMD:C_0402_1005Metric"
FP_PP = "Package_SO:Vishay_PowerPAK_1212-8_Single"
FP_SO8 = "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm"
FP_SOT23 = "Package_TO_SOT_SMD:SOT-23"
FP_FUSE = "Fuse:Fuse_1206_3216Metric"
FP_PICO2 = "Connector_Molex:Molex_Pico-Lock_504050-0291_1x02-1MP_P1.50mm_Horizontal"
FP_HOLDER = "FC_DEV_BOARD:BAT-TH_BH-18650-A6AJ012"

# (block, ref, lib_id, value, footprint, {pin: net}, description)
PARTS = [
    ("cells", "BT11", "Device:Battery_Cell", "18650 BH-18650-A6AJ012", FP_HOLDER, {"1": "C11P", "2": "B-"}, "lower cell A"),
    ("cells", "BT12", "Device:Battery_Cell", "18650 BH-18650-A6AJ012", FP_HOLDER, {"1": "C12P", "2": "B-"}, "lower cell B"),
    ("cells", "BT13", "Device:Battery_Cell", "18650 BH-18650-A6AJ012", FP_HOLDER, {"1": "C13P", "2": "BM"}, "upper cell A"),
    ("cells", "BT14", "Device:Battery_Cell", "18650 BH-18650-A6AJ012", FP_HOLDER, {"1": "C14P", "2": "BM"}, "upper cell B"),
    ("fuses", "F1", "Device:Fuse", "3A 0466003.NRHF", FP_FUSE, {"1": "C11P", "2": "BM"}, ""),
    ("fuses", "F2", "Device:Fuse", "3A 0466003.NRHF", FP_FUSE, {"1": "C12P", "2": "BM"}, ""),
    ("fuses", "F3", "Device:Fuse", "3A 0466003.NRHF", FP_FUSE, {"1": "C13P", "2": "PACK_RAW"}, ""),
    ("fuses", "F4", "Device:Fuse", "3A 0466003.NRHF", FP_FUSE, {"1": "C14P", "2": "PACK_RAW"}, ""),
    ("fuses", "F5", "Device:Fuse", "5A 0466005.NRHF", FP_FUSE, {"1": "PACK_RAW", "2": "Dir_Chrg_In"}, ""),
    ("prot", "U31", "hub_core:R5460N208AA", "R5460N208AA", FP_SOT23 + "-6",
     {"1": "PROT_DOUT", "2": "PROT_COUT", "3": "PROT_VM", "4": "PROT_VC", "5": "PROT_VDD", "6": "B-"}, ""),
    ("prot", "#FLG0601", "power:PWR_FLAG", "PWR_FLAG", "", {"1": "PROT_VDD"}, ""),
    ("prot", "#FLG0602", "power:PWR_FLAG", "PWR_FLAG", "", {"1": "B-"}, ""),
    ("prot", "R130", "Device:R", "330", FP_R, {"1": "PACK_RAW", "2": "PROT_VDD"}, ""),
    ("prot", "C81", "Device:C", "100nF", FP_C, {"1": "PROT_VDD", "2": "B-"}, ""),
    ("prot", "R131", "Device:R", "330", FP_R, {"1": "BM", "2": "PROT_VC"}, ""),
    ("prot", "C82", "Device:C", "100nF", FP_C, {"1": "PROT_VC", "2": "B-"}, ""),
    ("prot", "R132", "Device:R", "1k", FP_R, {"1": "PACK-", "2": "PROT_VM"}, ""),
    ("prot", "C83", "Device:C", "100nF", FP_C, {"1": "PROT_VM", "2": "B-"}, ""),
    ("prot", "C84", "Device:C", "100nF", FP_C, {"1": "B-", "2": "PACK-"}, ""),
    ("prot", "Q5", "Transistor_FET:IRF8721PBF-1", "IRF8736", FP_SO8,
     {"1": "B-", "2": "B-", "3": "B-", "4": "PROT_DOUT", "5": "PROT_MID", "6": "PROT_MID", "7": "PROT_MID", "8": "PROT_MID"}, ""),
    ("prot", "Q6", "Transistor_FET:IRF8721PBF-1", "IRF8736", FP_SO8,
     {"1": "PACK-", "2": "PACK-", "3": "PACK-", "4": "PROT_COUT", "5": "PROT_MID", "6": "PROT_MID", "7": "PROT_MID", "8": "PROT_MID"}, ""),
    ("temp", "U32", "Sensor_Temperature:TMP112xxDRL", "TMP112AIDRLR", "Package_TO_SOT_SMD:SOT-563",
     {"1": "BATT_SCL", "2": "GND", "3": "NC", "4": "GND", "5": "+3V3", "6": "BATT_SDA"}, "BT11 0x48"),
    ("temp", "U33", "Sensor_Temperature:TMP112xxDRL", "TMP112AIDRLR", "Package_TO_SOT_SMD:SOT-563",
     {"1": "BATT_SCL", "2": "GND", "3": "NC", "4": "+3V3", "5": "+3V3", "6": "BATT_SDA"}, "BT12 0x49"),
    ("temp", "U34", "Sensor_Temperature:TMP112xxDRL", "TMP112AIDRLR", "Package_TO_SOT_SMD:SOT-563",
     {"1": "BATT_SCL", "2": "GND", "3": "NC", "4": "BATT_SDA", "5": "+3V3", "6": "BATT_SDA"}, "BT13 0x4A"),
    ("temp", "U35", "Sensor_Temperature:TMP112xxDRL", "TMP112AIDRLR", "Package_TO_SOT_SMD:SOT-563",
     {"1": "BATT_SCL", "2": "GND", "3": "NC", "4": "BATT_SCL", "5": "+3V3", "6": "BATT_SDA"}, "BT14 0x4B"),
    ("temp", "C85", "Device:C", "100nF", FP_C, {"1": "+3V3", "2": "GND"}, ""),
    ("temp", "C86", "Device:C", "100nF", FP_C, {"1": "+3V3", "2": "GND"}, ""),
    ("temp", "C87", "Device:C", "100nF", FP_C, {"1": "+3V3", "2": "GND"}, ""),
    ("temp", "C88", "Device:C", "100nF", FP_C, {"1": "+3V3", "2": "GND"}, ""),
    ("sw", "R133", "Device:R", "10k", FP_R, {"1": "Dir_Chrg_In", "2": "RBF_IN"}, ""),
    ("sw", "J30", "Connector_Generic:Conn_01x02", "RBF_Picolock", FP_PICO2, {"1": "RBF_IN", "2": "SW_COM"}, ""),
    ("sw", "J8", "Connector_Generic:Conn_01x02", "INHIBIT_S1_Picolock", FP_PICO2, {"1": "SW_COM", "2": "INH_EN1"}, ""),
    ("sw", "J29", "Connector_Generic:Conn_01x02", "INHIBIT_S2_Picolock", FP_PICO2, {"1": "SW_COM", "2": "INH_EN2"}, ""),
    ("sw", "J15", "Connector_Generic:Conn_01x02", "INHIBIT_S3_LS_Picolock", FP_PICO2, {"1": "SW_COM", "2": "INH_EN3"}, ""),
    ("sw", "R134", "Device:R", "100k", FP_R, {"1": "INH_EN1", "2": "PACK-"}, ""),
    ("sw", "R135", "Device:R", "100k", FP_R, {"1": "INH_EN2", "2": "PACK-"}, ""),
    ("sw", "R136", "Device:R", "100k", FP_R, {"1": "INH_EN3", "2": "PACK-"}, ""),
    ("hs", "Q7", "Transistor_FET:2N7002", "2N7002", FP_SOT23, {"1": "INH_EN1", "2": "PACK-", "3": "HS1_G"}, ""),
    ("hs", "Q8", "Transistor_FET:2N7002", "2N7002", FP_SOT23, {"1": "INH_EN2", "2": "PACK-", "3": "HS2_G"}, ""),
    ("hs", "R137", "Device:R", "100k", FP_R, {"1": "VBATT_SENSE", "2": "HS1_G"}, ""),
    ("hs", "R138", "Device:R", "100k", FP_R, {"1": "VBUSP", "2": "HS2_G"}, ""),
    ("hs", "Q1", "Transistor_FET:SiS415DNT", "AONR21357", FP_PP,
     {"1": "VBATT_SENSE", "2": "VBATT_SENSE", "3": "VBATT_SENSE", "4": "HS1_G", "5": "INHIB_MID"}, ""),
    ("hs", "Q2", "Transistor_FET:SiS415DNT", "AONR21357", FP_PP,
     {"1": "VBUSP", "2": "VBUSP", "3": "VBUSP", "4": "HS2_G", "5": "INHIB_MID"}, ""),
    ("ls", "Q3", "Transistor_FET:SiS454DN", "AON7400A", FP_PP,
     {"1": "PACK-", "2": "PACK-", "3": "PACK-", "4": "INH_EN3", "5": "GND"}, ""),
    ("sol", "Q4", "Transistor_FET:IRF7404", "SI9407BDY", FP_SO8,
     {"1": "VSOLAR", "2": "VSOLAR", "3": "VSOLAR", "4": "SOL_G", "5": "VSOLAR_INH", "6": "VSOLAR_INH", "7": "VSOLAR_INH", "8": "VSOLAR_INH"}, ""),
    ("sol", "R139", "Device:R", "100k", FP_R, {"1": "VSOLAR", "2": "SOL_G"}, ""),
    ("sol", "D16", "Device:D_Zener", "BZT52C12", "Diode_SMD:D_SOD-123", {"1": "VSOLAR", "2": "SOL_G"}, ""),
    ("sol", "R140", "Device:R", "47k", FP_R, {"1": "SOL_G", "2": "SOL_PD"}, ""),
    ("sol", "Q9", "Transistor_FET:2N7002", "2N7002", FP_SOT23, {"1": "INH_EN1", "2": "SOL_A", "3": "SOL_PD"}, ""),
    ("sol", "Q10", "Transistor_FET:2N7002", "2N7002", FP_SOT23, {"1": "INH_EN2", "2": "SOL_B", "3": "SOL_A"}, ""),
    ("sol", "Q11", "Transistor_FET:2N7002", "2N7002", FP_SOT23, {"1": "INH_EN3", "2": "PACK-", "3": "SOL_B"}, ""),
]

BLOCKS = {  # block: (origin x, y, title, columns)
    "cells": (30, 40, "2S2P 18650 CELLS (back side, through-hole holders)", 4),
    "fuses": (30, 75, "PER-CELL FUSES F1-F4 + MAIN FUSE F5", 5),
    "prot": (30, 112, "PROTECTOR R5460N208AA + IRF8736 (low side)", 5),
    "temp": (30, 208, "CELL TEMPERATURE (TCA9548A ch4 BATT bus)", 4),
    "sw": (230, 40, "INHIBIT SWITCH INPUTS (Pico-Lock) + RBF", 4),
    "hs": (230, 108, "HIGH-SIDE INHIBITS Q1, Q2 (back to back)", 3),
    "ls": (230, 172, "LOW-SIDE INHIBIT Q3", 2),
    "sol": (230, 200, "SOLAR INHIBIT Q4 (on only when all three switches closed)", 4),
}
PITCH = {"prot": 30.48, "temp": 28.0, "sw": 30.48, "hs": 30.48, "sol": 30.48}

NOTE = (
    "BATTERY PACK AND INHIBITS (V3.2 hub core)\n"
    "Pack: 2S2P 18650. BT11/BT12 lower pair (B- to BM), BT13/BT14 upper pair (BM to PACK_RAW).\n"
    "Cell refs start at BT11 because BT1 is the RTC backup cell.\n"
    "F1-F4: one 3 A fuse per cell, opens if a reversed cell shorts its parallel partner.\n"
    "F5: 5 A main fuse, PACK_RAW to Dir_Chrg_In (raw battery +, upstream of all inhibits; U16 shunt R109 follows).\n"
    "Protector U31 must be R5460N208AA (not N233AF). Q5/Q6 IRF8736 replace IRF7458 (22 in stock).\n"
    "TMP112 addresses: U32 0x48 (ADD0=GND), U33 0x49 (V+), U34 0x4A (SDA), U35 0x4B (SCL). Place each over its cell.\n"
    "\n"
    "INHIBITS: battery path = Q1 HS + Q2 HS + Q3 LS, each with its own switch (J8, J29, J15).\n"
    "J30 RBF is in series with the common switch feed: RBF out = every inhibit off.\n"
    "Q1/Q2 are back to back so neither body diode conducts: no discharge and no charge path when off.\n"
    "Solar path: Q4 on only when J8, J29 and J15 are all closed (Q9-Q11 in series), and charger BAT sits\n"
    "on VBUSP, behind Q1+Q2. USB VBUS (D15) can feed VBUSP for bench work; Q2 blocks it from the cells.\n"
    "OPEN ITEM: solar-to-load path has one FET inhibit (Q4, gated by all three switches). UNP asks for three.\n"
    "Switches are normally closed foot switches: pressed (stowed) = open = inhibited. Pins carry < 1 mA.\n"
    "Polarity: silk + and - at every holder; + end is the single 2.4 mm peg hole."
)


def lib_text(lib_id):
    lib, name = lib_id.split(":")
    if lib == "hub_core":
        return R5460
    txt = open(f"{SYMDIR}/{lib}.kicad_sym").read()
    root = parse(txt)
    syms = {unq(s[1]): s for s in root.all("symbol")}
    s = syms[name]
    ext = s.get("extends")
    if ext is None:
        body = txt[s.start:s.end]
    else:
        parent = syms[unq(ext[1])]
        if parent.get("extends") is not None:
            raise SystemExit(f"nested extends for {lib_id}")
        body = txt[parent.start:parent.end]
        pname = unq(ext[1])
        body = body.replace(f'"{pname}_', f'"{name}_')
        # swap property blocks for the child's
        pprops = "".join(txt[p.start:p.end] + "\n\t\t" for p in s.all("property"))
        first = parent.all("property")[0].start - parent.start
        last = parent.all("property")[-1].end - parent.start
        body = body[:first] + pprops.rstrip() + body[last:]
        body = body.replace(f'(symbol "{pname}"', f'(symbol "{name}"', 1)
    return body.replace(f'(symbol "{name}"', f'(symbol "{lib_id}"', 1)


def rect_sym_pin(num, name, etype, x, y, ang):
    return (f'(pin {etype} line\n\t\t\t\t(at {fmt(x)} {fmt(y)} {ang})\n\t\t\t\t(length 2.54)\n'
            f'\t\t\t\t(name "{name}"\n\t\t\t\t\t(effects\n\t\t\t\t\t\t(font\n\t\t\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t\t\t)\n\t\t\t\t\t)\n\t\t\t\t)\n'
            f'\t\t\t\t(number "{num}"\n\t\t\t\t\t(effects\n\t\t\t\t\t\t(font\n\t\t\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t\t\t)\n\t\t\t\t\t)\n\t\t\t\t)\n\t\t\t)')


def make_r5460():
    pins = [("5", "VDD", "power_in", -10.16, 2.54, 0), ("4", "VC", "input", -10.16, 0, 0), ("6", "VSS", "power_in", -10.16, -2.54, 0),
            ("1", "DOUT", "output", 10.16, 2.54, 180), ("2", "COUT", "output", 10.16, 0, 180), ("3", "V-", "input", 10.16, -2.54, 180)]
    props = "".join(
        f'\t\t(property "{k}" "{v}"\n\t\t\t(at 0 {fmt(y)} 0)\n{"			(hide yes)\n" if h else ""}\t\t\t(effects\n\t\t\t\t(font\n\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t)\n\t\t\t)\n\t\t)\n'
        for k, v, y, h in (("Reference", "U", 6.35, False), ("Value", "R5460N208AA", -6.35, False),
                           ("Footprint", "Package_TO_SOT_SMD:SOT-23-6", -8.89, True),
                           ("Datasheet", "https://www.nisshinbo-microdevices.co.jp/en/pdf/datasheet/r5460-ea.pdf", -11.43, True),
                           ("Description", "2-cell Li-ion protector, R5460N208AA: VDET1 4.250 V, VDET2 2.50 V", -13.97, True)))
    return (f'(symbol "hub_core:R5460N208AA"\n\t\t(exclude_from_sim no)\n\t\t(in_bom yes)\n\t\t(on_board yes)\n{props}'
            f'\t\t(symbol "R5460N208AA_0_1"\n\t\t\t(rectangle\n\t\t\t\t(start -7.62 5.08)\n\t\t\t\t(end 7.62 -5.08)\n'
            f'\t\t\t\t(stroke\n\t\t\t\t\t(width 0.254)\n\t\t\t\t\t(type default)\n\t\t\t\t)\n\t\t\t\t(fill\n\t\t\t\t\t(type background)\n\t\t\t\t)\n\t\t\t)\n\t\t)\n'
            f'\t\t(symbol "R5460N208AA_1_1"\n\t\t\t' + "\n\t\t\t".join(rect_sym_pin(*p) for p in pins) + "\n\t\t)\n\t)")


R5460 = make_r5460()


def main():
    root = Sheet(f"{BOARD}/{PROJECT}.kicad_sch")
    root_uuid = unq(root.root.get("uuid")[1])
    sheet_uuid = None
    for s in root.items("sheet"):
        if s.prop("Sheetfile") == SHEETFILE:
            sheet_uuid = unq(s.get("uuid")[1])
            root.delete(s)
    sheet_uuid = sheet_uuid or derived_uuid(SHEETFILE, "sheet")
    path = f"/{root_uuid}/{sheet_uuid}"

    eps = Sheet(f"{BOARD}/RP2350.kicad_sch")
    libs = [eps.src(eps.lib_symbol(p)) for p in POWER.values()]
    lib_ids = sorted({p[2] for p in PARTS})
    libs += [lib_text(l) for l in lib_ids]
    libnodes = {l: parse(lib_text(l)) for l in lib_ids}
    with open(f"{BOARD}/symbols/hub_core.kicad_sym", "w") as f:
        f.write('(kicad_symbol_lib\n\t(version 20251024)\n\t(generator "gen_pack.py")\n\t'
                + R5460.replace('"hub_core:R5460N208AA"', '"R5460N208AA"', 1) + "\n)\n")

    body, pwr = [], [600]

    def sym_inst(lib_id, ref, value, fp, x, y, desc=""):
        lib = libnodes[lib_id] if lib_id in libnodes else parse(lib_text(lib_id))
        pins = sorted({p[0] for p in lib_pins(lib)}, key=lambda n: int(n) if n.isdigit() else 0)
        hidden = ref.startswith("#")
        props = [("Reference", ref, 0, -5.08 if not hidden else 0, hidden), ("Value", value, 0, 5.08, False),
                 ("Footprint", fp, 0, 0, True), ("Datasheet", "", 0, 0, True), ("Description", desc, 0, 7.62, not desc)]
        ptxt = "".join(
            f'\t\t(property "{k}" "{v}"\n\t\t\t(at {fmt(x + dx + 6)} {fmt(y + dy)} 0)\n{"			(hide yes)\n" if h else ""}'
            f'\t\t\t(effects\n\t\t\t\t(font\n\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t)\n\t\t\t\t(justify left)\n\t\t\t)\n\t\t)\n'
            for k, v, dx, dy, h in props)
        pins_txt = "".join(f'\t\t(pin "{n}"\n\t\t\t(uuid "{new_uuid()}")\n\t\t)\n' for n in pins)
        return (f'(symbol\n\t\t(lib_id "{lib_id}")\n\t\t(at {fmt(x)} {fmt(y)} 0)\n\t\t(unit 1)\n\t\t(body_style 1)\n'
                f'\t\t(exclude_from_sim no)\n\t\t(in_bom {"no" if hidden else "yes"})\n\t\t(on_board {"no" if hidden else "yes"})\n'
                f'\t\t(in_pos_files {"no" if hidden else "yes"})\n\t\t(dnp no)\n\t\t(uuid "{new_uuid()}")\n{ptxt}{pins_txt}'
                f'\t\t(instances\n\t\t\t(project "{PROJECT}"\n\t\t\t\t(path "{path}"\n\t\t\t\t\t(reference "{ref}")\n'
                f'\t\t\t\t\t(unit 1)\n\t\t\t\t)\n\t\t\t)\n\t\t)\n\t)')

    def terminal(net, x, y, dx, dy):
        if net in POWER:
            pwr[0] += 1
            body.append(sym_inst(POWER[net], f"#PWR0{pwr[0]}", net, "", x, y))
            return
        ang = {(1, 0): 0, (-1, 0): 180, (0, -1): 90, (0, 1): 270}[(round(dx), round(dy))]
        kind = "global_label" if net in GLOBAL else "label"
        body.append(label(net, x, y, ang, kind=kind, shape="bidirectional"))

    for blk, (bx, by, title, cols) in BLOCKS.items():
        body.append(text_note(title, bx - 8, by - 14, 1.5))
        items = [p for p in PARTS if p[0] == blk]
        for i, (_, ref, lib_id, value, fp, nets, desc) in enumerate(items):
            x = bx + (i % cols) * 40.64
            y = by + (i // cols) * PITCH.get(blk, 30.48)
            inst = sym_inst(lib_id, ref, value, fp, x, y, desc)
            body.append(inst)
            node = parse(inst)
            done = set()
            for num, name, px, py, ang, ln, et in lib_pins(libnodes[lib_id]):
                wx, wy = pin_world(node, px, py)
                if (wx, wy) in done:
                    continue
                done.add((wx, wy))
                net = nets[num]
                if net == "NC":
                    body.append(no_connect(wx, wy))
                    continue
                dx, dy = pin_out_dir(node, ang)
                ex, ey = wx + dx * 2.54, wy + dy * 2.54
                body.append(wire(wx, wy, ex, ey))
                terminal(net, ex, ey, dx, dy)
    body.append(text_note(NOTE, 30, 252, 1.0))

    txt = ('(kicad_sch\n\t(version 20260306)\n\t(generator "eeschema")\n\t(generator_version "10.0")\n'
           f'\t(uuid "{sheet_uuid}")\n\t(paper "A3")\n\t(title_block\n\t\t(title "Battery pack and inhibits")\n\t)\n'
           '\t(lib_symbols\n\t\t' + "\n\t\t".join(libs) + "\n\t)\n\t" + "\n\t".join(map(Stamper(SHEETFILE), body))
           + '\n\t(embedded_fonts no)\n)\n')
    open(f"{BOARD}/{SHEETFILE}", "w").write(txt)

    sheet = (f'(sheet\n\t\t(at 120 33.02)\n\t\t(size 40 30)\n\t\t(exclude_from_sim no)\n\t\t(in_bom yes)\n\t\t(on_board yes)\n'
             f'\t\t(dnp no)\n\t\t(fields_autoplaced yes)\n\t\t(stroke\n\t\t\t(width 0.1524)\n\t\t\t(type solid)\n\t\t)\n'
             f'\t\t(fill\n\t\t\t(color 0 0 0 0)\n\t\t)\n\t\t(uuid "{sheet_uuid}")\n'
             f'\t\t(property "Sheetname" "{SHEETNAME}"\n\t\t\t(at 120 32.3084 0)\n\t\t\t(show_name no)\n\t\t\t(do_not_autoplace no)\n'
             f'\t\t\t(effects\n\t\t\t\t(font\n\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t)\n\t\t\t\t(justify left bottom)\n\t\t\t)\n\t\t)\n'
             f'\t\t(property "Sheetfile" "{SHEETFILE}"\n\t\t\t(at 120 63.6016 0)\n\t\t\t(show_name no)\n\t\t\t(do_not_autoplace no)\n'
             f'\t\t\t(effects\n\t\t\t\t(font\n\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t)\n\t\t\t\t(justify left top)\n\t\t\t)\n\t\t)\n'
             f'\t\t(instances\n\t\t\t(project "{PROJECT}"\n\t\t\t\t(path "/{root_uuid}"\n\t\t\t\t\t(page "7")\n\t\t\t\t)\n\t\t\t)\n\t\t)\n\t)')
    root.append_top(sheet)
    root.commit()
    print("wrote", SHEETFILE, len(PARTS), "parts")


if __name__ == "__main__":
    main()
