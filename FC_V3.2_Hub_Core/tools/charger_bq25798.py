"""Solar charger cut-over (Michael, 2026-11-19): LT3652 (IC6) -> TI BQ25798 (U37), the Hamilton charger.

Wiring per BQ25798 datasheet SLUSDV2C table 5-1 (p4-6) and figure 8-1 (p130):
  VBUS = VAC1 = VAC2 = V_SOLAR_SENSE (no ACFET/RBFET), ACDRV1/2 to GND, 2x10uF + 0.1uF at VBUS, SMAJ22A TVS
  PMID 3x10uF + 0.1uF, SYS 5x10uF + 0.1uF, BAT 2x10uF, REGN 4.7uF, BTST1/2 47nF, SDRV 1nF (no ship FET)
  L1 2.2uH (750 kHz), PROG 8.2k (750 kHz, 2s: 8.4 V / 1 A defaults, table 7-1 p25)
  ILIM_HIZ 127k/100k from REGN (about 1.5 A input limit), TS 5.23k/30.1k + 10k NTC over a cell
  BAT on VBUSP, behind the battery inhibits; SYS feeds nothing but its capacitors (charger-only use)
  BATP 100R to VBUSP, STAT -> ~{CHARGE} (PC13, R70 pull-up), INT -> ~{CHG_INT} (PB10), CE pulled low, QON open
Deletes IC6 and its parts (delete_parts.py), redraws the block wired, renames PB10's SPARE_PB10 label.
Idempotent. Usage: charger_bq25798.py <board_dir>
"""
import re
import subprocess
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from sch import Sheet, fmt, label, lib_pins, new_uuid, no_connect, parse, pin_world, text_note, unq, wire  # noqa: E402

B = sys.argv[1]
EPS = f"{B}/eps_side.kicad_sch"
MCU = f"{B}/RP2350.kicad_sch"
TOOLS = __file__.rsplit("/", 1)[0]
SYMS = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols"
OLD = ["IC6", "D12", "D13", "L1", "C41", "R75", "R74", "R71", "R66", "R69", "R65", "R70", "C40", "C42"]

C0402, C0603, C0805 = "Capacitor_SMD:C_0402_1005Metric", "Capacitor_SMD:C_0603_1608Metric", "Capacitor_SMD:C_0805_2012Metric"
R0402, R0603 = "Resistor_SMD:R_0402_1005Metric", "Resistor_SMD:R_0603_1608Metric"
# (value shown, description, footprint, LCSC)
C10U = ("10uF", "25V X5R 0805", C0805, "C15850")
C100N = ("100nF", "50V X7R 0402", C0402, "C307331")
C47N = ("47nF", "16V X7R 0402", C0402, "C307434")


def block(s, name):
    i = s.index(f'(symbol "{name}"')
    d = 0
    for j in range(i, len(s)):
        d += {"(": 1, ")": -1}.get(s[j], 0)
        if d == 0:
            return s[i:j + 1]


def librow(lib_file, name, lid):
    b = block(open(f"{SYMS}/{lib_file}").read(), name)
    return b.replace(f'(symbol "{name}"', f'(symbol "{lid}"', 1)


s = open(EPS).read()
if '(property "Reference" "U37"' in s:
    print("already applied")
    sys.exit(0)
subprocess.run([sys.executable, f"{TOOLS}/delete_parts.py", EPS] + OLD, check=True)

sh = Sheet(EPS)
for kind in ("wire", "junction", "no_connect"):
    for n in sh.items(kind):
        pts = [(float(q[1]), float(q[2])) for q in n.get("pts").all("xy")] if kind == "wire" else [(float(n.get("at")[1]), float(n.get("at")[2]))]
        if all(57.0 < x < 175.0 and 48.0 < y < 122.0 for x, y in pts) or pts == [(45.72, 63.5), (67.31, 63.5)]:
            sh.delete(n)
for n in sh.items("label"):
    if unq(n[1]) == "V_SOLAR_SENSE":
        sh.delete(n)
sh.commit()
sh = Sheet(EPS)
ls = sh.root.get("lib_symbols")
have = {unq(x[1]) for x in ls.all("symbol")}
LIBS = {"Battery_Management:BQ25798": ("Battery_Management.kicad_sym", "BQ25798"), "Device:C": ("Device.kicad_sym", "C"),
        "Device:L": ("Device.kicad_sym", "L"), "Device:D_Zener": ("Device.kicad_sym", "D_Zener"),
        "Device:Thermistor_NTC": ("Device.kicad_sym", "Thermistor_NTC")}
LIBTXT = {}
for lid, (f, n) in LIBS.items():
    LIBTXT[lid] = librow(f, n, lid)
    if lid not in have:
        sh.queue(ls.end - 1, ls.end - 1, "\t" + LIBTXT[lid] + "\n\t")
for lid in ("Device:R_US", "power:GND", "Adafruit ItsyBitsy RP2040-eagle-import:+3V3"):
    LIBTXT[lid] = sh.src(sh.lib_symbol(lid))
PATH = unq(sh.sym("U8").get("instances").get("project").get("path")[1])
GND_LIB, P3_LIB = "power:GND", "Adafruit ItsyBitsy RP2040-eagle-import:+3V3"
pwr_n = [800]


def props(ref, value, desc, fp, lcsc, x, y, rot, side, power=False):
    """Fields: reference and value beside the body (side: right, left, above), the rest hidden."""
    off = {"right": ((2.54, -1.27, "left"), (2.54, 1.27, "left")), "left": ((-2.54, -1.27, "right"), (-2.54, 1.27, "right")),
           "above": ((0, -3.81, "center"), (0, -2.54 - 3.81, "center")), "below": ((0, 2.54, "center"), (0, 3.81, "center")),
           "beside": ((8.89, -0.635, "center"), (8.89, 1.27, "center")), "top": ((0, -34.29, "center"), (0, -32.39, "center")),
           "pwr": ((0, -3.81, "center"), (0, -2.54, "center"))}[side]
    rows = [("Reference", ref, *off[0], power), ("Value", value, *off[1], False), ("Footprint", fp, 0, 0, "", True),
            ("Datasheet", "", 0, 0, "", True)] + ([("Description", desc, 0, 0, "", True)] if desc else []) \
        + []  # LCSC codes live in jlcpcb/project.db (CLAUDE.md), see LCSC below
    out = ""
    for k, v, dx, dy, just, hide in rows:
        j = f"\n\t\t\t\t(justify {just})" if just and just != "center" else ""
        out += (f'\t\t(property "{k}" "{v}"\n\t\t\t(at {fmt(x + dx)} {fmt(y + dy)} {rot % 180})\n'
                + ("\t\t\t(hide yes)\n" if hide else "")
                + f'\t\t\t(effects\n\t\t\t\t(font\n\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t){j}\n\t\t\t)\n\t\t)\n')
    return out


def instance(lid, ref, x, y, rot, fields, in_bom=True, pins=("1",)):
    yn = "yes" if in_bom else "no"
    return (f'(symbol\n\t\t(lib_id "{lid}")\n\t\t(at {fmt(x)} {fmt(y)} {rot})\n\t\t(unit 1)\n\t\t(body_style 1)\n\t\t(exclude_from_sim no)\n'
            f'\t\t(in_bom {yn})\n\t\t(on_board {yn})\n\t\t(in_pos_files {yn})\n\t\t(dnp no)\n\t\t(uuid "{new_uuid()}")\n' + fields
            + "".join(f'\t\t(pin "{p}"\n\t\t\t(uuid "{new_uuid()}")\n\t\t)\n' for p in pins)
            + f'\t\t(instances\n\t\t\t(project "FC_V3.2_Hub_Core"\n\t\t\t\t(path "{PATH}"\n\t\t\t\t\t(reference "{ref}")\n'
            f'\t\t\t\t\t(unit 1)\n\t\t\t\t)\n\t\t\t)\n\t\t)\n\t)')


LCSC = {}


def place(ref, lid, spec, x, y, rot=0, side=None):
    value, desc, fp, lcsc = spec
    LCSC[ref] = lcsc
    side = side or ("above" if rot in (90, 270) else "right")
    lp = lib_pins(parse(LIBTXT[lid]))
    t = instance(lid, ref, x, y, rot, props(ref, value, desc, fp, lcsc, x, y, rot, side), pins=sorted({p[0] for p in lp}))
    sh.append_top(t)
    node = parse(t)
    return {p[0]: tuple(round(v, 3) for v in pin_world(node, p[2], p[3])) for p in lp}


def power(lid, x, y):
    """Power symbol whose pin lands on (x, y): GND hangs down, +3V3 stands up. Reference hidden."""
    pwr_n[0] += 1
    gnd = lid == GND_LIB
    ref = f"#PWR0{pwr_n[0]}" if gnd else f"#+3V0{pwr_n[0]}"
    oy = y if gnd else y - 2.54
    f = props(ref, "GND" if gnd else "+3V3", "", "", "", x, oy, 0, "below" if gnd else "pwr", power=True)
    if gnd:
        f = f.replace('(property "Value" "GND"\n', '(property "Value" "GND"\n', 1)
        i = f.index('(property "Value" "GND"')
        j = f.index("(effects", i)
        f = f[:j] + "(hide yes)\n\t\t\t" + f[j:]
    sh.append_top(instance(lid, ref, x, oy, 0, f, in_bom=False))


def W(*pts):
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        sh.append_top(wire(x1, y1, x2, y2))


def J(x, y):
    sh.append_top(f'(junction\n\t\t(at {fmt(x)} {fmt(y)})\n\t\t(diameter 0)\n\t\t(color 0 0 0 0)\n\t\t(uuid "{new_uuid()}")\n\t)')


def gl(name, x, y, ang):
    sh.append_top(label(name, x, y, ang, kind="global_label", shape="bidirectional"))


def ll(name, x, y, ang=0):
    sh.append_top(label(name, x, y, ang))


def hang(ref, spec, x, y, lid="Device:C", side="right"):
    """Two-terminal part standing below (x, y): pin 1 on the net, pin 2 to a GND symbol."""
    p = place(ref, lid, spec, x, y + 3.81, 0, side)
    power(GND_LIB, *p["2"])
    return p


def bank(net, refs_specs, x0, y, pitch=10.16, glob=False, tag=True):
    """Capacitor bank on a short bus: net label at the left end, parts hanging every `pitch` mm."""
    xs = [x0 + 2.54 + pitch * i for i in range(len(refs_specs))]
    W((x0, y), (xs[-1], y))
    if tag:
        (gl if glob else ll)(net, x0, y, 180)
    for (ref, spec), x in zip(refs_specs, xs):
        hang(ref, spec, x, y)
        if x != xs[-1]:
            J(x, y)


def lying(ref, spec, xr, y, lid="Device:R_US", side="beside"):
    """Two-terminal part lying horizontally, right pin at (xr, y). Returns (left pin, right pin)."""
    p = place(ref, lid, spec, xr - 3.81, y, 90, side)
    a, b = sorted(p.values())
    return a, b


R10K = ("10k", "1% 0402", R0402, "C25744")
UX, UY = 105.41, 83.82
u = place("U37", "Battery_Management:BQ25798", ("BQ25798RQMR", "", "Package_DFN_QFN:Texas_RQM0029A_VQFN-29_4x4mm_P0.4mm", "C2876593"),
          UX, UY, 0, "top")
power(GND_LIB, *u["27"])

# --- input: VBUS = VAC1 = VAC2 on the V_SOLAR_SENSE bus with its capacitors and TVS; ACDRV1/2 grounded ---
vb = u["2"]
W(vb, (46.99, vb[1]), (46.99, 63.5), (45.72, 63.5))   # joins R108 / U8 IN-
ll("V_SOLAR_SENSE", 59.69, vb[1], 0)
W(u["9"], (92.71, u["9"][1])), W(u["8"], (92.71, u["8"][1])), W((92.71, vb[1]), (92.71, u["8"][1]))
J(92.71, vb[1]), J(92.71, u["9"][1])
for pin in ("11", "10"):
    power(GND_LIB, *u[pin])
for ref, spec, x in (("C97", C100N, 82.55), ("C40", C10U, 72.39), ("C98", C10U, 62.23)):
    hang(ref, spec, x, vb[1])
    J(x, vb[1])
d = place("D19", "Device:D_Zener", ("SMAJ22A", "TVS 22 V standoff, 24.4 V breakdown, 400 W", "Diode_SMD:D_SMA", "C383697"),
          52.07, vb[1] + 3.81, 270, "right")  # TVS, cathode on the input
power(GND_LIB, *d["2"]), J(52.07, vb[1])
for pin in ("6", "7", "12"):
    sh.append_top(no_connect(*u[pin]))

# --- host side: I2C on the power bus, INT to PB10 with its pull-up, CE held low ---
W(u["14"], (90.17, u["14"][1])), gl("SCL0", 90.17, u["14"][1], 180)
W(u["15"], (90.17, u["15"][1])), gl("SDA0", 90.17, u["15"][1], 180)
W(u["21"], (64.77, u["21"][1])), gl("~{CHG_INT}", 64.77, u["21"][1], 180)
r = place("R153", "Device:R_US", R10K, 72.39, u["21"][1] - 3.81, 0, "left")
power(P3_LIB, *r["1"]), J(72.39, u["21"][1])
a, b = lying("R154", R10K, u["13"][0], u["13"][1], side="below")
power(GND_LIB, *a)

# --- PROG at the pin, ILIM_HIZ divider on a wire, TS divider + NTC as a labelled block ---
a, b = lying("R157", ("8.2k", "1% 0402: 750 kHz, 2s (table 7-1)", R0402, "C25924"), u["20"][0], u["20"][1], side="above")
power(GND_LIB, *a)
il = u["17"]
W(il, (74.93, il[1])), J(74.93, il[1])
r = place("R156", "Device:R_US", ("127k", "1% 0402", R0402, "C25751"), 74.93, il[1] - 3.81, 0, "right")
ll("REGN", *r["1"], 90)
hang("R155", ("100k", "1% 0402", R0402, "C25741"), 74.93, il[1], "Device:R_US", "right")
ts = u["16"]
W(ts, (90.17, ts[1])), ll("TS", 90.17, ts[1], 180)
tx, ty = 62.23, il[1]
r = place("R159", "Device:R_US", ("5.23k", "1% 0603", R0603, "C23068"), tx, ty - 3.81, 0, "left")
ll("REGN", *r["1"], 90)
ll("TS", tx, ty, 180)
hang("R158", ("30.1k", "1% 0402", R0402, "C29402"), tx, ty, "Device:R_US", "left")
W((tx, ty), (67.31, ty)), J(tx, ty)
hang("TH1", ("10k NTC", "B3380 0603, over a cell", R0603, "C13564"), 67.31, ty, "Device:Thermistor_NTC")

# --- power stage: PMID bank, bootstraps, inductor ---
pm = u["29"]
W(pm, (135.89, pm[1]))
bank("PMID", [("C99", C100N), ("C100", C10U), ("C101", C10U), ("C102", C10U)], 135.89, pm[1], tag=False)
ll("PMID", 115.57 + 2.54, pm[1])
sw1, sw2 = u["28"], u["26"]
W(sw1, (130.81, sw1[1]))
lp = place("L1", "Device:L", ("2.2uH", "TDK SPM6530T-2R2M, 8.2 A sat", "easyeda2kicad:IND-SMD_L7.1-W6.5-P5.60", "C76855"),
           130.81, (sw1[1] + sw2[1]) / 2, 0, "right")
top, bot = sorted(lp.values(), key=lambda q: q[1])
W((130.81, sw1[1]), top), W(bot, (130.81, sw2[1])), W(sw2, (130.81, sw2[1]))
ll("SW1", 115.57 + 2.54, sw1[1]), ll("SW2", 115.57 + 2.54, sw2[1])
for ref, bt, sw in (("C103", u["4"], sw1), ("C104", u["19"], sw2)):
    a, b = lying(ref, C47N, 125.73, bt[1], "Device:C")
    W(bt, a), W(b, (125.73, sw[1])), J(125.73, sw[1])

# --- outputs: STAT, REGN, SYS bank (no load), BAT on VBUSP, SDRV, BATP sense ---
st = u["1"]
W(st, (151.13, st[1])), gl("~{CHARGE}", 151.13, st[1], 0)
r = place("R70", "Device:R_US", R10K, 146.05, st[1] - 3.81)
power(P3_LIB, *r["1"]), J(146.05, st[1])
rg = u["5"]
W(rg, (138.43, rg[1]))
hang("C105", ("4.7uF", "16V X5R 0603", C0603, "C19666"), 138.43, rg[1])
ll("REGN", 118.11, rg[1], 0)
sy = u["25"]
W(sy, (123.19, sy[1])), ll("CHG_SYS", 123.19, sy[1], 0)
bank("CHG_SYS", [("C106", C100N)] + [(r_, C10U) for r_ in ("C107", "C108", "C109", "C110", "C111")], 167.64, 73.66)
bt = u["22"]
W(bt, (123.19, bt[1])), gl("VBUSP", 123.19, bt[1], 0)
bank("VBUSP", [("C42", C10U), ("C112", C10U)], 167.64, 96.52, glob=True)
W(u["24"], (143.51, u["24"][1]))
hang("C113", ("1nF", "50V X7R 0402 (no ship FET)", C0402, "C1523"), 143.51, u["24"][1])
a, b = lying("R160", ("100R", "1% 0402", R0402, "C25076"), u["18"][0] + 10.16, u["18"][1], side="below")
W(u["18"], a), W(b, (130.81, b[1])), gl("VBUSP", 130.81, b[1], 0)

# --- notes: replace the LT3652 texts ---
for n in sh.items("text"):
    body = unq(n[1])
    if body.startswith(("VSOLAR: 9 V to 32 V", "Solar charger (2S Li-ion)", "The charger output (IC6")):
        sh.delete(n)
sh.append_top(text_note("Solar charger: TI BQ25798 buck-boost, 2S, MPPT (Hamilton charger)", 64.77, 12.7, 2.0))
sh.append_top(text_note(
    "V_SOLAR_SENSE = (3.6, 7.7, 22) V @ (0, 0.5, 1.5) A after the solar inhibits and R108.\n"
    "BQ25798 VBUS: 24 V operating, 30 V abs max (SLUSDV2C p7). Faces: Vmp 6.2-11.1 V, Voc about 16 V cold (estimate).\n"
    "D19 SMAJ22A clamps a wrong harness or bench supply: 24.4 V breakdown, about 27 V at 1 A.\n"
    "BAT sits on VBUSP, behind the battery inhibits; SYS (CHG_SYS) has only its capacitors: charger-only use.\n"
    "VBUSP = (6.0, 7.4, 8.4) V. PROG 8.2k: 750 kHz, 2s, 8.4 V / 1 A at POR and after a watchdog reset.\n"
    "ILIM_HIZ 127k/100k: about 1.5 A input limit. Firmware MPPT: VOC ratio on chip, P&O through VINDPM (TI SLUAAI1).\n"
    "TH1 sits over a cell (TS window per fig 8-1, 103AT-class NTC). D+/D- unused: clear AUTO_INDET_EN.\n"
    "~{CHARGE} = STAT (low while charging, 1 Hz on fault). ~{CHG_INT} = INT, 256 us low pulses to PB10.\n"
    "QON open (internal pull-up, no ship FET). CE held low: firmware gates charging with EN_CHG.", 64.77, 16.51))
sh.commit()

# --- PB10 spare test point label becomes the charger interrupt ---
m = Sheet(MCU)
for n in m.items("label"):
    if unq(n[1]) == "SPARE_PB10":
        a = n.get("at")
        x, y, ang = float(a[1]), float(a[2]), float(a[3])
        m.delete(n)
        m.append_top(label("~{CHG_INT}", x, y, ang, kind="global_label", shape="input"))
for n in m.items("text"):
    if "SPARE_PB10" in unq(n[1]):
        m.queue(n.start, n.end, m.src(n).replace("SPARE_PB10", "~{CHG_INT}"))
m.commit()
import json  # noqa: E402
json.dump(LCSC, open(f"{B}/tools/charger_lcsc.json", "w"), indent=1, sort_keys=True)
print("BQ25798 block drawn")
