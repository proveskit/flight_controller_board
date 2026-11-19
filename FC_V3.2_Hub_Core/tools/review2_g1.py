"""Review 2 (aaac765) open items, group 1: values, one capacitor, a footprint and the firmware/ops notes.
Idempotent. Usage: review2_g1.py <board_dir>

D8  LSE load caps C91/C92 10 pF -> 6.8 pF (Seiko SC-32S CL 7 pF: 2 x (7 - stray ~2-3) pF)
L7  C115 10 uF on +3V3 beside U15 pin 9 (LIS2MDL Fig 5 / p19 "10 uF should be placed near")
L10 TP6 sits on the RTC EVI net: value RESET -> RTC_EVI (TP8 RF_BUSY is on U13 BUSY: correct)
L11 U25 footprint -> KiCad HTSSOP-16 PowerPAD with thermal vias, TI land pattern PWP0016M (2.78 x 3.37 pad,
    0.2 mm vias on 1.2 mm; TPS2HB50-Q1 12.1 p45: pad to a VBB pour with vias to a VBB plane)
Notes: D1 radio sleep order, D6 no CAN PHY, D7 USART1 sharing, D9 reserved I2C addresses, P7 leakage, P10/P11/
P13/P14 charger and budget rules, P12 TH1 beta, M8 hard gold confirmation, M9 face orientation.
"""
import re
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from sch import Sheet, fmt, label, lib_pins, new_uuid, parse, pin_world, unq, wire  # noqa: E402

B = sys.argv[1]
U25_FP = "FC_DEV_BOARD:HTSSOP-16-1EP_4.4x5mm_P0.65mm_EP3.4x5mm_Mask2.78x3.37mm_ThermalVias0.3"   # 0.3 mm drill vias (board minimum hole)


def set_prop(sh, ref, key, val):
    s = sh.sym(ref)
    t = re.sub(rf'\(property "{key}" "[^"]*"', f'(property "{key}" "{val}"', sh.src(s), count=1)
    sh.queue(s.start, s.end, t)


def append_note(sh, starts, extra):
    n = next(n for n in sh.items("text") if unq(n[1]).startswith(starts))
    if extra.split("\n")[0] in unq(n[1]):
        return
    body = unq(n[1]).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    add = extra.replace('"', '\\"').replace("\n", "\\n")
    sh.queue(n.start, n.end, sh.src(n).replace(f'(text "{body}"', f'(text "{body}\\n{add}"', 1))


# --- MCU sheet: LSE load caps ---
sh = Sheet(f"{B}/RP2350.kicad_sch")
for r in ("C91", "C92"):
    if sh.sym(r).prop("Value") != "6.8pF":
        set_prop(sh, r, "Value", "6.8pF")
sh.commit()

# --- root sheet: C115 at U15, TP6 value, notes ---
sh = Sheet(f"{B}/FC_V3.2_Hub_Core.kicad_sch")
if "C115" not in {s.prop("Reference") for s in sh.symbols()}:
    src = sh.sym("C32")                              # 100 nF on U15 pin 9: clone it 7.62 mm to the right
    t = sh.src(src)
    ox, oy = float(src.get("at")[1]), float(src.get("at")[2])
    x, y = ox + 7.62, oy
    t = re.sub(r"\(at ([\d\.\-]+) ([\d\.\-]+)( [\d\.\-]+)?\)",
               lambda m: f"(at {fmt(float(m.group(1)) + 7.62)} {m.group(2)}{m.group(3) or ''})", t)
    t = re.sub(r'\(uuid "[^"]+"\)', lambda m: f'(uuid "{new_uuid()}")', t)
    t = t.replace('(property "Reference" "C32"', '(property "Reference" "C115"').replace('(reference "C32")', '(reference "C115")')
    t = re.sub(r'\(property "Value" "[^"]*"', '(property "Value" "10uF"', t, count=1)
    t = re.sub(r'\(property "Footprint" "[^"]*"', '(property "Footprint" "Capacitor_SMD:C_0805_2012Metric"', t, count=1)
    sh.append_top(t)
    node = parse(t)
    lib = sh.lib_symbol(unq(node.get("lib_id")[1]))
    for num, _, px, py, ang, _, _ in lib_pins(lib):
        wx, wy = pin_world(node, px, py)
        net = "+3V3" if num == "1" else "GND"
        dy = -2.54 if wy < y else 2.54
        sh.append_top(wire(wx, wy, wx, wy + dy))
        sh.append_top(label(net, wx, wy + dy, 90 if dy < 0 else 270, kind="global_label", shape="passive"))
if sh.sym("TP6").prop("Value") != "RTC_EVI":
    set_prop(sh, "TP6", "Value", "RTC_EVI")
append_note(sh, "U13 must be NiceRF LoRa1121F33",
            "Sleep order (D1): drive NSS, NRESET, SCK, MOSI low or high-Z before RF_CE low; R13/R97 pull to the\n"
            "always-on +3V3 and would back-power the module's logic through its pins while CE cuts its supply.")
append_note(sh, "Firmware: deselect a face's mux channel",
            "I2C1 addresses 0x40, 0x41, 0x6B, 0x77 are seen on every mux channel: face designs must avoid them (D9).\n"
            "FDCAN1 (PB8/PB9) ends at TP44/TP45: no CAN transceiver on variant E (D6).\n"
            "USART1 TX0/RX0 is shared by J3 and J18: use one at a time; enable the PA10 pull-up in pinctrl (D7).")
sh.commit()

# --- load switches: U25 thermal-via footprint ---
sh = Sheet(f"{B}/load_switches.kicad_sch")
if sh.sym("U25").prop("Footprint") != U25_FP:
    set_prop(sh, "U25", "Footprint", U25_FP)
sh.commit()

# --- battery sheet: P7 leakage, P11 protector codes ---
sh = Sheet(f"{B}/battery_pack_v2.kicad_sch")
append_note(sh, "U31 must be R5460N208AA",
            "With only J15 open and a lit panel, the solar gate pull-downs (R140/R151 to PACK-) pass about 0.26 mA\n"
            "per branch into the cells (estimate, P7): within the range-safety leakage budget, recorded here.\n"
            "R5460N208AA codes (datasheet p33): VDET1 4.250 V, VDET2 2.400 V, VREL2 3.000 V, VDET3 0.200 V (P11).")
sh.commit()

# --- power sheet: charger and budget rules, TH1, tongue orientation, hard gold ---
sh = Sheet(f"{B}/eps_side.kicad_sch")
append_note(sh, "Charger firmware (BQ25798",
            "- VINDPM starts at VOC - 1.4 V each attach; a failed poor-source check waits 7 min: on VBUS present\n"
            "  without power-good, toggle EN_HIZ to retry now and set VINDPM explicitly (P10).\n"
            "- consider VREG 8.3 V: the 8.4 V default leaves 25-50 mV per cell before the 4.250 V trip (P11).\n"
            "- gate EN_CHG on the TMP112 cell temperatures first; TS/TH1 is the backup cold-charge guard (P14).\n"
            "- TH1 must stay a 10k B3380-3435 NTC: the TS divider is sized for it (P12).\n"
            "- keep simultaneous loads (transmit, burn, heater, payload) under about 3.5 A for the 5 A F5 (P13).")
append_note(sh, "J40-J43 are the card-edge tongues",
            "The -10 card has no key and the finger order is not symmetric: a face fitted 180 deg round swaps\n"
            "VSOLAR with PWR and SCL with SDA. The face fastener pattern must make that impossible (M9).\n"
            "Before ordering, get JLC's written yes for 30 uin electroplated hard gold on four-edge fingers\n"
            "0.65-0.75 mm from the tongue sides (M8).")
sh.commit()
print("review2 group 1 applied")
