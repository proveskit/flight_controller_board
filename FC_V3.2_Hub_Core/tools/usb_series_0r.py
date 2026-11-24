"""USB series resistors R7 (USB_DM / USB_D-) and R8 (USB_DP / USB_D+) from 22 ohm to 0 ohm (stage 6 review A4, U1;
owner's decision relayed 2026-11-23 21:53Z). The STM32U575's full-speed driver has its matching impedance inside
(DS13737 Rev 10, Table 150 note 2, p303-304: no external series resistors); with 22 ohm outside, the source stands
above the window the bus asks for. The footprints stay, so 22 ohm can be fitted again.
The part is the 0 ohm 0402 this board already holds as R187: value "0R", Resistor_SMD:R_0402_1005Metric, the LCSC
number of R187's row in jlcpcb/project.db (read from that row, not written here). The script sets the two values on
the root sheet, writes the two rows of jlcpcb/project.db (stock as R187's row has it) and adds the sheet note in the
SWD and USB block. Nets, footprints and copper are as they were. Idempotent.
Usage: usb_series_0r.py <board_dir>"""
import glob
import re
import sqlite3
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from sch import Sheet, text_note, unq  # noqa: E402

B = sys.argv[1]
REFS, LIKE, OLD = ("R7", "R8"), "R187", "22"
FP = "R_0402_1005Metric"
NOTE = ("R7 / R8 are 0 ohm: the STM32U575's full-speed\n"
        "driver has its matching impedance inside\n"
        "(DS13737 Rev 10, Table 150 note 2, p303-304).\n"
        "The footprints remain so 22 ohm can be fitted\n"
        "if ever needed.")
NOTE_AT = (96.52, 55.88)

db = sqlite3.connect(f"{B}/jlcpcb/project.db")
like = db.execute("select value, footprint, lcsc, stock from part_info where reference=?", (LIKE,)).fetchone()
assert like and like[1] == FP and like[2], f"{LIKE} is not a 0402 part with an LCSC number in project.db: {like}"
value, _, lcsc, stock = like
on_sheet = [m.group(1) for f in sorted(glob.glob(f"{B}/*.kicad_sch")) for m in re.finditer(
    r'\(property "Reference" "%s"(?:(?!\(property "Reference").)*?\(property "Value" "([^"]*)"' % LIKE, open(f).read(), re.S)]
assert on_sheet == [value], f"{LIKE}'s value on its sheet is {on_sheet}, in project.db {value}"
sh = Sheet(f"{B}/FC_V3.2_Hub_Core.kicad_sch")
done = []
for ref in REFS:
    node = sh.sym(ref)
    t = sh.src(node)
    assert f'(property "Footprint" "Resistor_SMD:{FP}"' in t, f"{ref} is not a {FP}"
    if f'(property "Value" "{value}"' not in t:
        assert t.count(f'(property "Value" "{OLD}"') == 1, f"{ref} is not {OLD}"
        sh.queue(node.start, node.end, t.replace(f'(property "Value" "{OLD}"', f'(property "Value" "{value}"'))
        done.append(f"{ref} {OLD} -> {value}")
    row = (ref, value, FP, lcsc, stock, 0, 0)
    if db.execute("select * from part_info where reference=?", (ref,)).fetchone() != row:
        db.execute("insert or replace into part_info values (?,?,?,?,?,?,?)", row)
        done.append(f"{ref} row {lcsc}")
db.commit()
if not any(unq(t[1]).startswith("R7 / R8 are 0 ohm") for t in sh.items("text")):
    sh.append_top(text_note(NOTE, *NOTE_AT))
    done.append("sheet note")
sh.commit()
print("; ".join(done) if done else "already applied")
