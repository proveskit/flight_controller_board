"""Review 2 (aaac765) schematic fixes, idempotent. Usage: review2_sch.py <board_dir>

D2  RTC: 100 nF C114 on the VBACKUP pin side of R64 (RV-3032-C7 manual p141 application figure).
D3  LSM6DSO U7: SDx/SCx (pins 2, 3) tied to VDDIO instead of left open (datasheet pin table: VDDIO or GND).
P4  U25 TPS2HB50A RILIM R83/R84 10k -> 24.9k, the top of the allowed 5k-25k range (datasheet 9.3.1.2 Eq 1):
    2.0 A typ, 3.2 A max. The sheet's "2.4 A including tolerance" cannot be met by version A; note updated.
Notes: charger firmware requirements (P2, P5, P6), J16 pin 8 raw battery (P3), Qwiic J5 back-power (D4).
"""
import re
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from sch import Sheet, fmt, label, new_uuid, text_note, unq, wire  # noqa: E402

B = sys.argv[1]
ROOT, EPS, LOADS = f"{B}/FC_V3.2_Hub_Core.kicad_sch", f"{B}/eps_side.kicad_sch", f"{B}/load_switches.kicad_sch"


def junction(x, y):
    return f'(junction\n\t\t(at {fmt(x)} {fmt(y)})\n\t\t(diameter 0)\n\t\t(color 0 0 0 0)\n\t\t(uuid "{new_uuid()}")\n\t)'


def clone(sh, src_ref, ref, value, fp, x, y, rot=None):
    """Copy an existing symbol instance to (x, y) with a new reference, value and footprint."""
    s = sh.sym(src_ref)
    t = sh.src(s)
    ox, oy = float(s.get("at")[1]), float(s.get("at")[2])
    t = re.sub(r"\(at ([\d\.\-]+) ([\d\.\-]+)( [\d\.\-]+)?\)",
               lambda m: f"(at {fmt(float(m.group(1)) - ox + x)} {fmt(float(m.group(2)) - oy + y)}{m.group(3) or ''})", t)
    t = re.sub(r'\(uuid "[^"]+"\)', lambda m: f'(uuid "{new_uuid()}")', t)
    t = t.replace(f'(property "Reference" "{src_ref}"', f'(property "Reference" "{ref}"').replace(f'(reference "{src_ref}")', f'(reference "{ref}")')
    t = re.sub(r'\(property "Value" "[^"]*"', f'(property "Value" "{value}"', t, count=1)
    t = re.sub(r'\(property "Footprint" "[^"]*"', f'(property "Footprint" "{fp}"', t, count=1)
    sh.append_top(t)


# --- root sheet: C114 at VBACKUP, U7 SDx/SCx to VDDIO ---
sh = Sheet(ROOT)
if "C114" not in {s.prop("Reference") for s in sh.symbols()}:
    # VBACKUP pin and R64 pin 1 meet at (147.32, 232.41); every IC3 pin end shares x = 147.32, so C114 hangs
    # off a net label placed on that point and sits beside C26 with its own label
    sh.append_top(label("RTC_VBACKUP", 147.32, 232.41, 90))
    cx, cy = 144.78, 248.92            # C26 is a vertical 100 nF: clone it, pins at cy -/+ 2.54..5.08
    clone(sh, "C26", "C114", "100nF", "Capacitor_SMD:C_0402_1005Metric", cx, cy)
    c26 = sh.sym("C26")
    dy_top = 233.68 - float(c26.get("at")[2])   # C26 pin 1 offset from its origin (measured: -5.08)
    dy_bot = 241.3 - float(c26.get("at")[2])
    top, bot = (cx, cy + dy_top), (cx, cy + dy_bot)
    sh.append_top(wire(top[0], top[1], top[0], top[1] - 2.54))
    sh.append_top(label("RTC_VBACKUP", top[0], top[1] - 2.54, 90))
    g = next(q for q in sh.symbols() if unq(q.get("lib_id")[1]) == "power:GND")
    gt = sh.src(g)
    gx, gy = float(g.get("at")[1]), float(g.get("at")[2])
    gt = re.sub(r"\(at ([\d\.\-]+) ([\d\.\-]+)( [\d\.\-]+)?\)",
                lambda m: f"(at {fmt(float(m.group(1)) - gx + bot[0])} {fmt(float(m.group(2)) - gy + bot[1])}{m.group(3) or ''})", gt)
    gt = re.sub(r'\(uuid "[^"]+"\)', lambda m: f'(uuid "{new_uuid()}")', gt).replace(f'"{g.prop("Reference")}"', '"#PWR0901"')
    sh.append_top(gt)
    for n in sh.items("no_connect"):
        x, y = float(n.get("at")[1]), float(n.get("at")[2])
        if abs(x - 234.95) < 0.01 and (abs(y - 40.64) < 0.01 or abs(y - 43.18) < 0.01):
            sh.delete(n)
    for y in (40.64, 43.18):
        sh.append_top(wire(234.95, y, 232.41, y))
        sh.append_top(junction(232.41, y))
    sh.append_top(text_note("U7 SDx/SCx tied to VDDIO (unused aux I2C, LSM6DSO pin table).", 205.74, 58.42))
    sh.append_top(text_note(
        "J16 pin 8 (Dir_Chrg_In) is raw battery plus after F5, ahead of the J8 and J29 inhibits\n"
        "(battery sheet note). Ground charging only; nothing may be connected to J16 in flight.", 140.97, 280.67))
    sh.append_top(text_note(
        "J5 Qwiic: power is switched (PAYLOAD_PWR) but SDA1/SCL1 are pulled to +3V3. An unpowered Qwiic\n"
        "board is back-powered through its I2C pins: only fit boards that tolerate it, or keep PAYLOAD_PWR on.", 20.32, 284.48))
    sh.commit()

# --- load switches: U25 RILIM to the top of the allowed range ---
sh = Sheet(LOADS)
for ref in ("R83", "R84"):
    s = sh.sym(ref)
    if s.prop("Value") != "24.9k":
        t = re.sub(r'\(property "Value" "[^"]*"', '(property "Value" "24.9k"', sh.src(s), count=1)
        sh.queue(s.start, s.end, t)
for n in sh.items("text"):
    if unq(n[1]).startswith("Open: confirm RLIM (R83, R84)"):
        sh.queue(n.start, n.end, sh.src(n).replace(
            unq(n[1]).replace("\n", "\\n"),
            "R83/R84 24.9k: top of the 5k-25k RILIM range (TPS2HB50-Q1 Eq 1, 9.3.1.2):\\n"
            "2.0 A typ, 1.325 A min, 3.2 A max. Version A cannot hold 2.4 A worst case: open."))
sh.commit()

# --- power sheet: charger firmware requirements ---
sh = Sheet(EPS)
if not any(unq(n[1]).startswith("Charger firmware") for n in sh.items("text")):
    sh.append_top(text_note(
        "Charger firmware (BQ25798 defaults after POR and every I2C watchdog expiry, SLUSDV2C p25):\n"
        "- precharge 120 mA below VBAT_LOWV (6.0 V): the board load is on BAT, so raise IPRECHG at boot.\n"
        "- VSYSMIN 7 V: below 7 V the BATFET runs as an LDO and MPPT is refused; set VSYSMIN about 6.0 V.\n"
        "- after termination the cells carry the load until VBAT falls 200 mV: choose VRECHG / keep charging.\n"
        "- kick the watchdog or disable it; ILIM_HIZ hardware cap about 1.5 A stays regardless.", 64.77, 172.72))
    sh.commit()
print("review2 schematic fixes applied")
