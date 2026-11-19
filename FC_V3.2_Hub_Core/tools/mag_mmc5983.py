"""Magnetometer swap (Michael, 2026-11-19): U15 LIS2MDL (C919695, 0 at JLC) -> MEMSIC MMC5983MA (C404329).

MMC5983MA datasheet rev A: pin table p9, I2C dual-supply application p10, pin descriptions p11, package and land
pattern p20 (LGA-16 3 x 3, pads 0.30 x 0.45 on a 2.55 mm grid = KiCad LGA-16_3x3mm_P0.5mm rotated 90 deg).
The sheet symbol keeps its graphics and wires; pins are renumbered by function into a new library symbol:
  SCL 1, VDD 2, NC 3, SPI_CS 4 (tied high through R107 for I2C), SPI_SDO 5 (open), NC 6 7 8, GND 9 11,
  CAP 10 (C31 10 uF low ESR, p11), NC 12 14, VDDIO 13, INT 15 (open, hi-Z until enabled), SDA 16.
C32 becomes the 1 uF VDD capacitor (p10). C115 (added for the LIS2MDL Vdd) is removed. I2C address 0x30 on I2C1.
Idempotent. Usage: mag_mmc5983.py <board_dir>
"""
import re
import subprocess
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from sch import Sheet, new_uuid, text_note, unq  # noqa: E402

B = sys.argv[1]
ROOT = f"{B}/FC_V3.2_Hub_Core.kicad_sch"
OLD, NEW = "Sensor_Magnetic:LIS2MDL", "Sensor_Magnetic:MMC5983MA"
# LIS2MDL pin number -> (MMC5983MA pin number, name, electrical type)
MAP = {"1": ("1", "SCL/SPI_SCK", "input"), "2": ("5", "SPI_SDO", "no_connect"), "3": ("4", "~{SPI_CS}", "input"),
       "4": ("16", "SDA/SPI_SDI", "bidirectional"), "5": ("10", "CAP", "passive"), "6": ("9", "GND", "power_in"),
       "7": ("15", "INT", "output"), "8": ("11", "GND", "passive"), "9": ("2", "VDD", "power_in"),
       "10": ("13", "VDDIO", "power_in"), "11": ("3", "NC", "no_connect"), "12": ("6", "NC", "no_connect")}
EXTRA_NC = ("7", "8", "12", "14")

s = open(ROOT).read()
if f'(lib_id "{NEW}")' in s:
    print("already applied")
    sys.exit(0)
if "C115" in s:
    subprocess.run([sys.executable, f"{B}/tools/delete_parts.py", ROOT, "C115"], check=True)
sh = Sheet(ROOT)
old = sh.src(sh.lib_symbol(OLD))
new = old.replace(f'(symbol "{OLD}"', f'(symbol "{NEW}"', 1).replace('(symbol "LIS2MDL_', '(symbol "MMC5983MA_')


def pin_sub(m):
    blk = m.group(0)
    num = re.search(r'\(number "(\d+)"', blk).group(1)
    nn, name, et = MAP[num]
    blk = re.sub(r'\(number "\d+"', f'(number "{nn}"', blk, count=1)
    blk = re.sub(r'\(name "[^"]*"', f'(name "{name}"', blk, count=1)
    return re.sub(r"^\(pin \S+", f"(pin {et}", blk, count=1)


pins = list(re.finditer(r"\(pin \S+ \S+\s*\(at[\s\S]*?\(number \"\d+\"[\s\S]*?\)\s*\)\s*\)", new))
assert len(pins) == 12, len(pins)
for m in reversed(pins):
    new = new[:m.start()] + pin_sub(m) + new[m.end():]
eff = '(effects (font (size 1.27 1.27)))'
extra = "".join(f'(pin no_connect line (at -10.16 -7.62 0) (length 2.54) (hide yes) (name "NC" {eff}) (number "{n}" {eff}))\n\t\t\t\t'
                for n in EXTRA_NC)
k = new.index("(pin ")
new = new[:k] + extra + new[k:]
new = re.sub(r'\(property "Value" "[^"]*"', '(property "Value" "MMC5983MA"', new, count=1)
new = re.sub(r'\(property "Footprint" "[^"]*"', '(property "Footprint" "Package_LGA:LGA-16_3x3mm_P0.5mm"', new, count=1)
ls = sh.root.get("lib_symbols")
sh.queue(ls.end - 1, ls.end - 1, "\t" + new + "\n\t")
u = sh.sym("U15")
t = sh.src(u).replace(f'(lib_id "{OLD}")', f'(lib_id "{NEW}")')
t = re.sub(r'\(property "Value" "[^"]*"', '(property "Value" "MMC5983MA"', t, count=1)
t = re.sub(r'\(property "Footprint" "[^"]*"', '(property "Footprint" "Package_LGA:LGA-16_3x3mm_P0.5mm"', t, count=1)
t = re.sub(r'\t\t\(pin "\d+"\n\t\t\t\(uuid "[^"]+"\)\n\t\t\)\n', "", t)
pin_entries = "".join(f'\t\t(pin "{n}"\n\t\t\t(uuid "{new_uuid()}")\n\t\t)\n' for n in [str(i) for i in range(1, 17)])
t = t.replace("\t\t(instances", pin_entries + "\t\t(instances", 1)
sh.queue(u.start, u.end, t)
for ref, val, fp in (("C31", "10uF", "Capacitor_SMD:C_0805_2012Metric"), ("C32", "1uF", "Capacitor_SMD:C_0402_1005Metric")):
    c = sh.sym(ref)
    ct = re.sub(r'\(property "Value" "[^"]*"', f'(property "Value" "{val}"', sh.src(c), count=1)
    ct = re.sub(r'\(property "Footprint" "[^"]*"', f'(property "Footprint" "{fp}"', ct, count=1)
    sh.queue(c.start, c.end, ct)
x, y = float(u.get("at")[1]), float(u.get("at")[2])
sh.append_top(text_note(
    "U15 MEMSIC MMC5983MA (C404329): AMR, 18-bit at +/-8 G, about 0.4 mG RMS, SET/RESET degaussing.\n"
    "I2C1 address 0x30. C31 10 uF low ESR at CAP (SET/RESET supply), C32 1 uF at VDD (datasheet p10-11).\n"
    "Firmware: needs an mmc5983ma driver (Zephyr upstream has mmc56x3 only); run SET/RESET before each\n"
    "measurement after a magnetorquer pulse. Keep U15 10 mm from inductors, D15 and high-current parts.",
    x - 25.4, y + 17.78))
sh.commit()
print("U15 -> MMC5983MA")
