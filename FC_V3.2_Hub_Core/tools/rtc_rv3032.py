"""RTC swap: IC3 RV-3028-C7 -> RV-3032-C7-32.768kHz-2.5ppm-TA-QA (LCSC C5366550). RV-3028 stock collapsed.

Same C7 ceramic land pattern (3.2 x 1.5 mm, 8 pads), different pin functions (RV-3032-C7 application manual
rev 1.3, 2.2 PIN DESCRIPTION p10): 1 VBACKUP, 2 SDA, 3 INT, 4 EVI, 5 VSS, 6 VDD, 7 CLKOUT, 8 SCL.
The sheet symbol keeps its graphics and every wire: its pins are renumbered by function into a new library
symbol, so each net follows its function to the new pad. Idempotent. Usage: rtc_rv3032.py <board_dir>
"""
import re
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from sch import Sheet, text_note, unq  # noqa: E402

ROOT = f"{sys.argv[1]}/FC_V3.2_Hub_Core.kicad_sch"
OLD_LID = "RV-3028-C7:RV-3028-C7_32.768kHz_1ppm_TA_QC"
NEW_LID = "RV-3032-C7:RV-3032-C7_32.768kHz_2.5ppm_TA_QA"
VALUE = "RV-3032-C7-32.768kHz-2.5ppm-TA-QA"
BY_NAME = {"VBACKUP": "1", "SDA": "2", "~INT": "3", "EVI": "4", "VSS": "5", "VDD": "6", "CLKOUT": "7", "SCL": "8"}

sh = Sheet(ROOT)
if f'(lib_id "{NEW_LID}")' in open(ROOT).read():
    print("already applied")
    sys.exit(0)
old = sh.src(sh.lib_symbol(OLD_LID))
new = old.replace(f'(symbol "{OLD_LID}"', f'(symbol "{NEW_LID}"', 1).replace("RV-3028-C7_32.768kHz_1ppm_TA_QC_", "RV-3032-C7_32.768kHz_2.5ppm_TA_QA_")


new, n = re.subn(r'(\(name "([^"]+)"[\s\S]*?\(number ")(\d+)(")', lambda m: m.group(1) + BY_NAME[m.group(2)] + m.group(4), new)
assert n == 8, n
new = re.sub(r'\(property "Value" "[^"]*"', f'(property "Value" "{VALUE}"', new, count=1)
ls = sh.root.get("lib_symbols")
sh.queue(ls.end - 1, ls.end - 1, "\t" + new + "\n\t")
ic3 = sh.sym("IC3")
t = sh.src(ic3).replace(f'(lib_id "{OLD_LID}")', f'(lib_id "{NEW_LID}")')
t = re.sub(r'\(property "Value" "[^"]*"', f'(property "Value" "{VALUE}"', t, count=1)
sh.queue(ic3.start, ic3.end, t)
x, y = float(ic3.get("at")[1]), float(ic3.get("at")[2])
sh.append_top(text_note(
    "IC3 RV-3032-C7: DTCXO, +/-2.5 ppm -40..85 C,\n"
    "AEC-Q200, hermetic ceramic C7 (manual p10, p150).\n"
    "Firmware: ships with backup switchover OFF\n"
    "(BSM = 00, EEPROM C0h, manual p58). Set level\n"
    "switching or the CR1220 never takes over.\n"
    "Zephyr: microcrystal,rv3032 (+ rv3032-mfd\n"
    "backup-switch-mode). I2C 0x51 (RV-3028: 0x52).\n"
    "CLKOUT unused, drives 32.768 kHz by default:\n"
    "set NCLKE = 1.", x + 76.2, y - 6.35))
sh.commit()
print("IC3 -> RV-3032-C7")
