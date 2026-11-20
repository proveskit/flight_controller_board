"""Load switch option A (Michael, 2026-11-19, study artifact MQrERyENEQXyyxpTsnBFf7): one e-fuse per channel.

Removes U6 (TPS4H160A), U25 (TPS2HB50A), the seven AP22653A face/payload switches and all their parts, and
redraws the load-switch sheet with 12 e-fuses, an ADS7128 for the 3V3 channel currents and one fault line.

  F0..F5, PAYLOAD 3V3  TPS259570DSGR on +3V3, RILM 4.42k: 0.46-0.52 A (SLVSE57C p6 table point)
  ARM                  TPS259570DSGR on VBUSP -> ARM_RAIL, RILM 1.00k (FIRE_DEPLOY1_A, PE4)
  FIRE1, FIRE2         TPS259570DSGR on ARM_RAIL -> DEPLOY1 / DEPLOY2, RILM 1.00k (FIRE_DEPLOY1_B / FIRE_DEPLOY2_B)
  HEATER               TPS259570DSGR on VBUSP, RILM 1.00k, its own enable only (no longer behind the deploy ARM)
  PAYLOAD_BATT         TPS259470ARPWR on VBUSP, RILM 1.65k: 1.80-2.20 A (SLVSFC9C p8 table point), true reverse
                       blocking so a payload with its own battery cannot drive VBUSP around the battery inhibits
TPS2595 limit between the datasheet points: I = 2014 / RILM + 0.034 A (fit to the 487, 1780, 4420 ohm rows), +/-7 %.
ILM is the limit and the monitor (TPS2595 276 uA/A, TPS25947 182 uA/A, times RILM). The seven 3V3 ILM lines go to
ADS7128 AIN0-6 (I2C bus 0, ADDR tied to DECAP: 0x17); ARM, HEATER and PAYLOAD_BATT ILM go to MCU ADC pins PA2,
PC2, PC3. Every FLT is wired-OR on ~{EFUSE_FLT} with one 10k pull-up to PD3 (EXTI3). Each EN has a 100k pull-down.
dVdt open (fastest slew, SLVSE57C pin table). No hardware hold line on any EN.
Pin numbers: TPS2595 SLVSE57C p4 (1 dVdt, 2 EN/UVLO, 3-4 IN, 5 OUT, 6 FLT, 7 ILM, 8 GND, pad GND);
TPS25947 SLVSFC9C table 5-1 p5-6 (1 EN/UVLO, 2 OVLO, 3 AUXOFF, 4 FLT, 5 IN, 6 OUT, 7 DVDT, 8 GND, 9 ILM, 10 ITIMER);
ADS7128 SBAS868A p4 (AIN0 15, AIN1 16, AIN2-7 1-6, AVDD 7, DECAP 8, GND 9, DVDD 10, ADDR 11, ALERT 12, SCL 13,
SDA 14, pad GND); address table 2 p16.
Idempotent. Usage: efuse_option_a.py <board_dir>
"""
import json
import re
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from u5_pinmap import MAP  # noqa: E402
from sch import Sheet, fmt, label, lib_pins, new_uuid, no_connect, parse, pin_world, text_note, unq, wire  # noqa: E402

B = sys.argv[1]
LOADS, MCU, ROOT = f"{B}/load_switches.kicad_sch", f"{B}/RP2350.kicad_sch", f"{B}/FC_V3.2_Hub_Core.kicad_sch"
SYMS = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols"
R0402, C0402 = "Resistor_SMD:R_0402_1005Metric", "Capacitor_SMD:C_0402_1005Metric"
FP_2595 = "Package_SON:Texas_DSG0008A_WSON-8-1EP_2x2mm_P0.5mm_EP0.9x1.6mm"
FP_25947 = "FC_DEV_BOARD:TI_RPW0010A_VQFN-HR-10_2x2mm"
FP_ADC = "Package_DFN_QFN:WQFN-16-1EP_3x3mm_P0.5mm_EP1.68x1.68mm"
L2595, L25947, LADC = "Power_Management:TPS259570DSG", "Power_Management:TPS259470ARPW", "Analog_ADC:ADS7128IRTE"

# (value, footprint, LCSC)
R442 = ("4.42k", R0402, "C52269")
R1K = ("1k", R0402, "C11702")
R165 = ("1.65k", R0402, "C25869")
R100K = ("100k", R0402, "C25741")
R10K = ("10k", R0402, "C25744")
C100N = ("100nF", C0402, "C1525")
C220N = ("220nF", C0402, "C16772")
C1U = ("1uF", C0402, "C52923")

# channel: (ref, part, input rail, EN net, OUT net, OUT global?, ILM net, ILM global?, RILM, RILM ref, EN pull-down,
#           CIN, COUT or None, COUT spec)
CH = [
    ("F0", "U38", "2595", "+3V3", "FACE0_ENABLE", "F0_PWR", True, "ILM_F0", False, R442, "R162", "R174", "C115", "C127", C100N),
    ("F1", "U39", "2595", "+3V3", "FACE1_ENABLE", "F1_PWR", True, "ILM_F1", False, R442, "R163", "R175", "C116", "C128", C100N),
    ("F2", "U40", "2595", "+3V3", "FACE2_ENABLE", "F2_PWR", True, "ILM_F2", False, R442, "R164", "R176", "C117", "C129", C100N),
    ("F3", "U41", "2595", "+3V3", "FACE3_ENABLE", "F3_PWR", True, "ILM_F3", False, R442, "R165", "R177", "C118", "C130", C100N),
    ("F4", "U42", "2595", "+3V3", "FACE4_ENABLE", "F4_PWR", True, "ILM_F4", False, R442, "R166", "R178", "C119", "C131", C100N),
    ("F5", "U43", "2595", "+3V3", "FACE5_ENABLE", "F5_PWR", True, "ILM_F5", False, R442, "R167", "R179", "C120", "C132", C100N),
    ("PAYLOAD 3V3", "U44", "2595", "+3V3", "PAYLOAD_PWR_ENABLE", "PAYLOAD_PWR", True, "ILM_PAY3V3", False, R442, "R168", "R180", "C121", "C133", C100N),
    ("HEATER", "U48", "2595", "VBUSP", "ENABLE_Heater", "Heater Output", True, "ILM_HEATER", True, R1K, "R172", "R184", "C125", "C137", C220N),
    ("ARM", "U45", "2595", "VBUSP", "FIRE_DEPLOY1_A", "ARM_RAIL", False, "ILM_ARM", True, R1K, "R169", "R181", "C122", None, None),
    ("FIRE1", "U46", "2595", "ARM_RAIL", "FIRE_DEPLOY1_B", "DEPLOY1", True, "ILM_FIRE1", False, R1K, "R170", "R182", "C123", "C134", C220N),
    ("FIRE2", "U47", "2595", "ARM_RAIL", "FIRE_DEPLOY2_B", "DEPLOY2", True, "ILM_FIRE2", False, R1K, "R171", "R183", "C124", "C135", C220N),
    ("PAYLOAD_BATT", "U49", "25947", "VBUSP", "PAYLOAD_BATT_ENABLE", "PAYLOAD_BATT", True, "ILM_PAYBATT", True, R165, "R173", "R185", "C126", "C136", C220N),
]
ADC_REF, ADC_CAPS, FLT_PU = "U50", ("C138", "C139", "C140"), "R186"
OLD_LIBS = ("Power_Management:AP22652", "easyeda2kicad:TPS2HB50AQPWPRQ1", "easyeda2kicad:TPS4H160BQPWPRQ1",
            "Adafruit ItsyBitsy RP2040-eagle-import:CAP_CERAMIC_0402NO", "mainboard:RESISTOR0603", "mainboard:R-US_R0603",
            "Device:R_Small_US")
MCU_PINS = {"ILM_ARM": (276.86, 68.58, 0), "ILM_HEATER": (276.86, 152.4, 0), "ILM_PAYBATT": (276.86, 154.94, 0),
            "~{EFUSE_FLT}": (231.14, 137.16, 180)}   # PA2, PC2, PC3 (right side), PD3 (left side) pin ends on U18


def pin(et, num, name, x, y, ang):
    e = "(effects\n\t\t\t\t\t\t\t(font\n\t\t\t\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t\t\t\t)\n\t\t\t\t\t\t)"
    return (f'\t\t\t\t(pin {et} line\n\t\t\t\t\t(at {fmt(x)} {fmt(y)} {ang})\n\t\t\t\t\t(length 2.54)\n'
            f'\t\t\t\t\t(name "{name}"\n\t\t\t\t\t\t{e}\n\t\t\t\t\t)\n\t\t\t\t\t(number "{num}"\n\t\t\t\t\t\t{e}\n\t\t\t\t\t)\n\t\t\t\t)\n')


def libsym(lid, value, fp, desc, pins, top, bottom):
    """Rectangle symbol, x from -10.16 to 10.16. pins: (type, number, name, side, y or x)."""
    name = lid.split(":")[1]

    def prop(k, v, y, hide):
        h = "\t\t\t\t(hide yes)\n" if hide else ""
        return (f'\t\t\t(property "{k}" "{v}"\n\t\t\t\t(at 0 {fmt(y)} 0)\n{h}\t\t\t\t(effects\n\t\t\t\t\t(font\n'
                f'\t\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t\t)\n\t\t\t\t)\n\t\t\t)\n')
    body = "".join(pin(et, n, nm, -12.7 if s == "L" else 12.7 if s == "R" else c, c if s in "LR" else bottom - 2.54,
                       0 if s == "L" else 180 if s == "R" else 90) for et, n, nm, s, c in pins)
    return (f'(symbol "{lid}"\n\t\t\t(exclude_from_sim no)\n\t\t\t(in_bom yes)\n\t\t\t(on_board yes)\n\t\t\t(in_pos_files yes)\n'
            f'\t\t\t(duplicate_pin_numbers_are_jumpers no)\n'
            + prop("Reference", "U", top + 1.27, False) + prop("Value", value, bottom - 5.08, False)
            + prop("Footprint", fp, 0, True) + prop("Datasheet", "", 0, True) + prop("Description", desc, 0, True)
            + f'\t\t\t(symbol "{name}_0_1"\n\t\t\t\t(rectangle\n\t\t\t\t\t(start -10.16 {fmt(top)})\n\t\t\t\t\t(end 10.16 {fmt(bottom)})\n'
            f'\t\t\t\t\t(stroke\n\t\t\t\t\t\t(width 0.254)\n\t\t\t\t\t\t(type default)\n\t\t\t\t\t)\n\t\t\t\t\t(fill\n'
            f'\t\t\t\t\t\t(type background)\n\t\t\t\t\t)\n\t\t\t\t)\n\t\t\t)\n'
            f'\t\t\t(symbol "{name}_1_1"\n{body}\t\t\t)\n\t\t\t(embedded_fonts no)\n\t\t)')


SYM_2595 = libsym(L2595, "TPS259570DSGR", FP_2595, "2.7-18 V 4 A eFuse, latch-off, ILM limit + monitor (TI SLVSE57C)", [
    ("input", "2", "EN/UVLO", "L", 5.08), ("passive", "1", "dVdt", "L", 2.54),
    ("power_in", "3", "IN", "L", -2.54), ("power_in", "4", "IN", "L", -5.08),
    ("power_out", "5", "OUT", "R", 5.08), ("open_collector", "6", "~{FLT}", "R", 0), ("passive", "7", "ILM", "R", -5.08),
    ("power_in", "8", "GND", "B", -1.27), ("passive", "9", "PAD", "B", 1.27)], 7.62, -7.62)
SYM_25947 = libsym(L25947, "TPS259470ARPWR", FP_25947, "2.7-23 V 5.5 A eFuse, true reverse blocking, auto-retry (TI SLVSFC9C)", [
    ("input", "1", "EN/UVLO", "L", 5.08), ("input", "2", "OVLO", "L", 2.54), ("passive", "7", "DVDT", "L", -2.54),
    ("power_in", "5", "IN", "L", -5.08), ("power_out", "6", "OUT", "R", 5.08), ("open_collector", "4", "~{FLT}", "R", 2.54),
    ("passive", "9", "ILM", "R", 0), ("open_collector", "3", "AUXOFF", "R", -2.54), ("passive", "10", "ITIMER", "R", -5.08),
    ("power_in", "8", "GND", "B", 0)], 7.62, -7.62)
SYM_ADC = libsym(LADC, "ADS7128IRTER", FP_ADC, "12-bit 8-channel I2C ADC with GPIOs (TI SBAS868A)", [
    ("power_in", "7", "AVDD", "L", 7.62), ("power_in", "10", "DVDD", "L", 5.08), ("power_out", "8", "DECAP", "L", 2.54),
    ("input", "11", "ADDR", "L", 0), ("input", "13", "SCL", "L", -2.54), ("bidirectional", "14", "SDA", "L", -5.08),
    ("open_collector", "12", "ALERT", "L", -7.62),
    ("passive", "15", "AIN0", "R", 7.62), ("passive", "16", "AIN1", "R", 5.08), ("passive", "1", "AIN2", "R", 2.54),
    ("passive", "2", "AIN3", "R", 0), ("passive", "3", "AIN4", "R", -2.54), ("passive", "4", "AIN5", "R", -5.08),
    ("passive", "5", "AIN6", "R", -7.62), ("passive", "6", "AIN7", "R", -10.16),
    ("power_in", "9", "GND", "B", -1.27), ("passive", "17", "PAD", "B", 1.27)], 10.16, -12.7)


def block(s, name):
    i = s.index(f'(symbol "{name}"')
    d = 0
    for j in range(i, len(s)):
        d += {"(": 1, ")": -1}.get(s[j], 0)
        if d == 0:
            return s[i:j + 1]


def librow(lib_file, name, lid):
    return block(open(f"{SYMS}/{lib_file}").read(), name).replace(f'(symbol "{name}"', f'(symbol "{lid}"', 1)


sh = Sheet(LOADS)
if any(s.prop("Reference") == "U38" for s in sh.symbols()):
    print("already applied")
    sys.exit(0)
PATH = unq(sh.sym("U6").get("instances").get("project").get("path")[1])

# --- 1. wipe the sheet: every part, wire, label, mark and note; drop the old library symbols ---
for kind in ("symbol", "wire", "label", "global_label", "junction", "no_connect", "text", "rectangle", "polyline", "text_box"):
    for n in sh.items(kind):
        sh.delete(n)
for lid in OLD_LIBS:
    sh.delete(sh.lib_symbol(lid))
sh.commit()

# --- 2. library symbols ---
sh = Sheet(LOADS)
ls = sh.root.get("lib_symbols")
LIBTXT = {L2595: SYM_2595, L25947: SYM_25947, LADC: SYM_ADC,
          "Device:R": librow("Device.kicad_sym", "R", "Device:R"), "Device:C": librow("Device.kicad_sym", "C", "Device:C")}
for t in LIBTXT.values():
    sh.queue(ls.end - 1, ls.end - 1, "\t" + t + "\n\t")
LIBTXT["power:GND"] = sh.src(sh.lib_symbol("power:GND"))
LIBTXT["power:+3V3"] = sh.src(sh.lib_symbol("power:+3V3"))
pwr_n = [950]
LCSC = {}


def fields(ref, value, fp, x, y, rot, side, power=False, hide_val=False):
    off = {"right": ((2.54, -1.27, "left"), (2.54, 1.27, "left")), "top": ((0, -10.16, "center"), (0, 16.51, "center")),
           "topadc": ((0, -12.7, "center"), (0, 20.32, "center")),
           "gnd": ((0, 3.81, "center"), (0, 3.81, "center")), "p3": ((0, -3.81, "center"), (0, -3.81, "center"))}[side]
    rows = [("Reference", ref, *off[0], power), ("Value", value, *off[1], hide_val), ("Footprint", fp, 0, 0, "", True),
            ("Datasheet", "", 0, 0, "", True)]
    out = ""
    for k, v, dx, dy, just, hide in rows:
        j = f"\n\t\t\t\t(justify {just})" if just and just != "center" else ""
        out += (f'\t\t(property "{k}" "{v}"\n\t\t\t(at {fmt(x + dx)} {fmt(y + dy)} 0)\n'
                + ("\t\t\t(hide yes)\n" if hide else "")
                + f'\t\t\t(effects\n\t\t\t\t(font\n\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t){j}\n\t\t\t)\n\t\t)\n')
    return out


def instance(lid, ref, x, y, rot, flds, pins, in_bom=True):
    yn = "yes" if in_bom else "no"
    return (f'(symbol\n\t\t(lib_id "{lid}")\n\t\t(at {fmt(x)} {fmt(y)} {rot})\n\t\t(unit 1)\n\t\t(body_style 1)\n\t\t(exclude_from_sim no)\n'
            f'\t\t(in_bom {yn})\n\t\t(on_board {yn})\n\t\t(in_pos_files {yn})\n\t\t(dnp no)\n\t\t(uuid "{new_uuid()}")\n' + flds
            + "".join(f'\t\t(pin "{p}"\n\t\t\t(uuid "{new_uuid()}")\n\t\t)\n' for p in pins)
            + f'\t\t(instances\n\t\t\t(project "FC_V3.2_Hub_Core"\n\t\t\t\t(path "{PATH}"\n\t\t\t\t\t(reference "{ref}")\n'
            f'\t\t\t\t\t(unit 1)\n\t\t\t\t)\n\t\t\t)\n\t\t)\n\t)')


def place(ref, lid, spec, x, y, side="right"):
    value, fp, lcsc = spec
    LCSC[ref] = lcsc
    lp = lib_pins(parse(LIBTXT[lid]))
    t = instance(lid, ref, x, y, 0, fields(ref, value, fp, x, y, 0, side), sorted({p[0] for p in lp}, key=lambda q: int(q)))
    sh.append_top(t)
    node = parse(t)
    return {p[0]: tuple(round(v, 3) for v in pin_world(node, p[2], p[3])) for p in lp}


def power(lid, x, y):
    pwr_n[0] += 1
    gnd = lid == "power:GND"
    ref = f"#PWR0{pwr_n[0]}"
    sh.append_top(instance(lid, ref, x, y, 0, fields(ref, "GND" if gnd else "+3V3", "", x, y, 0, "gnd" if gnd else "p3",
                                                     power=True, hide_val=gnd), ["1"], in_bom=False))


def W(a, b):
    sh.append_top(wire(a[0], a[1], b[0], b[1]))


def net_at(name, x, y, ang, glob, shape="passive"):
    """Attach a net to the point (x, y): power symbol, global label or local label."""
    if name == "+3V3":
        power("power:+3V3", x, y)
    elif name == "GND":
        power("power:GND", x, y)
    else:
        sh.append_top(label(name, x, y, ang, kind="global_label" if glob else "label", shape=shape))


def stub(p, side, name, glob, shape="passive"):
    """2.54 mm stub out of a pin end, then the net: L goes left, R right, U up, D down."""
    dx, dy, ang = {"L": (-2.54, 0, 180), "R": (2.54, 0, 0), "U": (0, -2.54, 90), "D": (0, 2.54, 270)}[side]
    e = (p[0] + dx, p[1] + dy)
    W(p, e)
    net_at(name, e[0], e[1], ang, glob, shape)


def hang(ref, lid, spec, x, y, top_net, top_glob, bottom="GND", bottom_glob=False):
    """Vertical two-terminal part centred at (x, y): pin 1 up to top_net, pin 2 to bottom (GND symbol by default)."""
    p = place(ref, lid, spec, x, y)
    stub(p["1"], "U", top_net, top_glob)
    if bottom == "GND":
        power("power:GND", *p["2"])
    else:
        stub(p["2"], "D", bottom, bottom_glob)


GLOBAL_RAILS = {"VBUSP"}
for i, (name, ref, kind, rail, en, out, out_g, ilm, ilm_g, rilm, rr, rpd, cin, cout, cspec) in enumerate(CH):
    X, Y = 50.8 + 132.08 * (i % 4), 50.8 + 60.96 * (i // 4)
    sh.append_top(text_note(f"{name}", X - 10.16, Y - 15.24, 1.8))
    if kind == "2595":
        p = place(ref, L2595, ("TPS259570DSGR", FP_2595, "C1849463"), X, Y, "top")
        W(p["4"], p["3"])
        stub(p["3"], "L", rail, rail in GLOBAL_RAILS, "input")
        sh.append_top(no_connect(*p["1"]))
        stub(p["2"], "L", en, True, "input")
        stub(p["5"], "R", out, out_g, "output")
        stub(p["6"], "R", "~{EFUSE_FLT}", True, "output")
        stub(p["7"], "R", ilm, ilm_g, "output")
        power("power:GND", *p["8"]), power("power:GND", *p["9"])
    else:
        p = place(ref, L25947, ("TPS259470ARPWR", FP_25947, "C3662799"), X, Y, "top")
        stub(p["5"], "L", rail, rail in GLOBAL_RAILS, "input")
        stub(p["1"], "L", en, True, "input")
        stub(p["2"], "L", "GND", False)          # OVLO to GND: no overvoltage lockout, never disables
        sh.append_top(no_connect(*p["7"]))       # DVDT open: fastest slew
        stub(p["6"], "R", out, out_g, "output")
        stub(p["4"], "R", "~{EFUSE_FLT}", True, "output")
        stub(p["9"], "R", ilm, ilm_g, "output")
        sh.append_top(no_connect(*p["3"]))       # AUXOFF unused (no power MUX)
        sh.append_top(no_connect(*p["10"]))      # ITIMER open: fastest overcurrent response (p40)
        power("power:GND", *p["8"])
    px = X + 33.02
    hang(rr, "Device:R", rilm, px, Y + 2.54, ilm, ilm_g)
    hang(rpd, "Device:R", R100K, px + 10.16, Y + 2.54, en, True)
    hang(cin, "Device:C", C100N, px + 20.32, Y + 2.54, rail, rail in GLOBAL_RAILS)
    if cout:
        hang(cout, "Device:C", cspec, px + 30.48, Y + 2.54, out, out_g)

# --- ADS7128 on I2C bus 0 (power bus) at 0x17, fault pull-up ---
AX, AY = 50.8, 254.0
sh.append_top(text_note("3V3 CHANNEL CURRENTS (ADS7128, I2C bus 0, 0x17)", AX - 10.16, AY - 20.32, 1.8))
a = place(ADC_REF, LADC, ("ADS7128IRTER", FP_ADC, "C2867992"), AX, AY, "topadc")
stub(a["7"], "L", "+3V3", False), stub(a["10"], "L", "+3V3", False)
stub(a["8"], "L", "ADC_DECAP", False), stub(a["11"], "L", "ADC_DECAP", False)   # ADDR tied to DECAP: 0x17 (table 2)
stub(a["13"], "L", "SCL0", True, "bidirectional"), stub(a["14"], "L", "SDA0", True, "bidirectional")
sh.append_top(no_connect(*a["12"]))
for pnum, n in zip(("15", "16", "1", "2", "3", "4", "5"), ("ILM_F0", "ILM_F1", "ILM_F2", "ILM_F3", "ILM_F4", "ILM_F5", "ILM_PAY3V3")):
    stub(a[pnum], "R", n, False)
sh.append_top(no_connect(*a["6"]))
power("power:GND", *a["9"]), power("power:GND", *a["17"])
for k, (ref, net) in enumerate(zip(ADC_CAPS, ("+3V3", "+3V3", "ADC_DECAP"))):
    hang(ref, "Device:C", C1U, AX + 35.56 + 10.16 * k, AY + 2.54, net, False)
FX = AX + 88.9
sh.append_top(text_note("FAULT LINE", FX - 5.08, AY - 20.32, 1.8))
hang(FLT_PU, "Device:R", R10K, FX, AY, "+3V3", False, "~{EFUSE_FLT}", True)

# --- notes: current limits, fault line, PAYLOAD_BATT part, burn chain, firmware ---
sh.append_top(text_note("Load switches: one e-fuse per channel (option A)", 25.4, 17.78, 2.5))
sh.queue(sh.root.get("paper").start, sh.root.get("paper").end, '(paper "A2")')
sh.append_top(text_note(
    "CURRENT LIMITS (RILM from ILM to GND, at the pin, return to the device GND pin: SLVSE57C 11.1 p34)\n"
    "channel        part        RILM    ILIM min / typ / max       ILM readout\n"
    "F0-F5, PAY3V3  TPS259570   4.42k   0.46 / 0.49 / 0.52 A  (ds)  ADS7128 AIN0-6, 1.22 V/A\n"
    "ARM            TPS259570   1.00k   1.90 / 2.05 / 2.19 A (est)  PA2  ADC1_IN7, 0.276 V/A\n"
    "FIRE1, FIRE2   TPS259570   1.00k   1.90 / 2.05 / 2.19 A (est)  not read (ARM reads the burn)\n"
    "HEATER         TPS259570   1.00k   1.90 / 2.05 / 2.19 A (est)  PC2  ADC1_IN3, 0.276 V/A\n"
    "PAYLOAD_BATT   TPS259470A  1.65k   1.80 / 2.03 / 2.20 A  (ds)  PC3  ADC1_IN4, 0.300 V/A\n"
    "(ds) = datasheet table row (SLVSE57C p6, SLVSFC9C p8). (est) = I = 2014 / RILM + 0.034 A, the fit to the\n"
    "487, 1780 and 4420 ohm rows, +/-7 % (the spread at 487 ohm). VBUSP channels stay under the 2.4 A rule.\n"
    "Burn wires and heater keep today's 2 A setting (U6 R102). RULE: each burn wire and the heater must draw\n"
    "under 1.9 A (the low end of the limit) at VBUSP 8.4 V, so 4.5 ohm or more including harness. A heavier load\n"
    "makes the e-fuse limit, heat and latch off mid-burn.", 182.88, 228.6))
sh.append_top(text_note(
    "~{EFUSE_FLT}: all 12 FLT pins wired-OR, R186 10k to +3V3, MCU PD3 (EXTI3, falling edge).\n"
    "TPS259570 pulls FLT low on thermal shutdown (latched until EN toggles) and an ILM short above 3 A.\n"
    "It does not flag current limiting: a channel that is on, reads near 0 mA and has FLT low tripped.\n"
    "TPS259470A pulls FLT low on its faults and retries on its own (tRST): FLT releases on each retry.\n"
    "An open RILM gives a 0 A limit: a broken resistor fails safe.", 182.88, 279.4))
sh.append_top(text_note(
    "PAYLOAD_BATT is TPS259470A, not TPS259570: the payload connector is user-defined, so a payload may carry\n"
    "its own battery or panel. The TPS2595 has one FET; its body diode would carry that payload source back onto\n"
    "VBUSP with the channel off, powering the bus around the J8/J29/J15 battery inhibits. TPS25947 has\n"
    "back-to-back FETs (true reverse blocking, SLVSFC9C p1). OVLO tied low: no overvoltage lockout.", 182.88, 307.34))
sh.append_top(text_note(
    "Burn wires: two independent series switches. VBUSP -> ARM (U45, FIRE_DEPLOY1_A PE4) -> ARM_RAIL\n"
    "-> FIRE1 (U46, FIRE_DEPLOY1_B PE5) -> DEPLOY1 J16.10, FIRE2 (U47, FIRE_DEPLOY2_B PE6) -> DEPLOY2 J24.\n"
    "HEATER (U48, ENABLE_Heater PD15) is on VBUSP directly: heating no longer needs the deploy path armed.\n"
    "Every EN has a 100k pull-down (off through MCU reset). dVdt open on all TPS259570.", 182.88, 330.2))
sh.commit()

# --- MCU sheet: labels on PA2, PC2, PC3, PD3; pin map note ---
m = Sheet(MCU)
for n in m.items("no_connect"):
    x, y = float(n.get("at")[1]), float(n.get("at")[2])
    if any(abs(x - px) < 0.01 and abs(y - py) < 0.01 for px, py, _ in MCU_PINS.values()):
        m.delete(n)
for net, (x, y, ang) in MCU_PINS.items():
    e = (x + (2.54 if ang == 0 else -2.54), y)
    m.append_top(wire(x, y, *e))
    m.append_top(label(net, e[0], e[1], ang, kind="global_label", shape="input"))
rows = sorted(MAP.items(), key=lambda kv: (kv[1][0][1], int(kv[1][0][2:])))
NL = "\\n"   # unq() keeps the file's escaped newlines
cols = {"PA0" + NL: NL.join(v[0] for _, v in rows), "UART4_TX" + NL: NL.join(v[1] for _, v in rows),
        "TX1" + NL: NL.join(k for k, _ in rows)}
for n in m.items("text"):
    b = unq(n[1])
    for head, body in cols.items():
        if b.startswith(head):
            m.queue(n.start, n.end, m.src(n).replace(b, body, 1))
m.commit()

# --- root sheet: the ADS7128 joins the addresses every face sees ---
r = Sheet(ROOT)
for n in r.items("text"):
    s = r.src(n)
    if "0x40, 0x41, 0x6B, 0x77 are seen" in s:
        r.queue(n.start, n.end, s.replace("0x40, 0x41, 0x6B, 0x77 are seen", "0x17, 0x40, 0x41, 0x6B, 0x77 are seen"))
r.commit()

json.dump(LCSC, open(f"{B}/tools/efuse_lcsc.json", "w"), indent=1, sort_keys=True)
print(f"option A drawn: {len(CH)} e-fuses, ADS7128, {len(LCSC)} parts")
