"""Fit the two series resistors at the watchdog comparator's capacitor-loaded inputs (OFF by default: the committed
board is as flown, tiles.WATCHDOG_SERIES_R = False, and this script has not been run on it):
  R189  1 k  between the node of C24 / R17 / R18 and U1 pin 10
  R190  1 k  between the node of C21 / R29 / R30 and U1 pin 7
Pad 1 of each is on the node, pad 2 on the pin; the capacitors stay on their nodes. Pin 8 (the timer, C22 || C23)
stays as flown: 1 k there moved the timeout corners (hub-core-evidence/routing/watchdog/c24/NOTE.md).
Why: when VBUSP collapses, each capacitor pushes its charge into the TLV1704's input clamp diodes, whose limit is
10 mA (SBOS589D 7.1 p6, note 2).
Part: UNI-ROYAL 0402WGF1001TCE, 1 kohm 1 % 62.5 mW 50 V 0402, JLC C11702, already on this board as R3, R4 and R64
(the project.db row is copied from R3).
The script adds a part that is not on the sheet yet, the sheet note, the rows of jlcpcb/project.db and the two
references of watchdog_timing.WD_REFS, puts the 27-part pin file (tools/watchdog_pins_fitted.json) in the place of
tools/watchdog_pins.json and sets tiles.WATCHDOG_SERIES_R = True: the drawn tile then places them where it kept their
room. Idempotent. Rebuild afterwards (rebuild_cardedge.sh, route.sh) and write the new tiles/board.hash.
Usage: add_watchdog_series_r.py <board_dir>"""
import glob
import re
import shutil
import sqlite3
import sys

B = sys.argv[1]
sys.path.insert(0, f"{B}/tools")
from sch import Sheet, fmt, new_uuid, text_note, wire  # noqa: E402

F = f"{B}/watchdog.kicad_sch"
LIKE = "R3"       # the part R189 and R190 are: same LCSC number, value and footprint
# ref, symbol to copy (its rotation is the one wanted), centre on the sheet, the wire it is cut into (two ends)
PARTS = [("R189", "R17", (229.87, 111.76), ((229.87, 93.98), (229.87, 127.0))),      # vertical: pin 1 up (node), pin 2 down (U1.10)
         ("R190", "R29", (140.97, 121.92), ((135.89, 121.92), (147.32, 121.92)))]    # horizontal: pin 1 left (node), pin 2 right (U1.7)
NOTE = ("R189, R190 (1 k): input clamp current limit at U1 pins 10 and 7. When VBUSP collapses, C24 and C21 discharge\n"
        "into the TLV1704's input clamp diodes; absolute maximum 10 mA (SBOS589D 7.1). Each resistor stands between its\n"
        "capacitor node and the pin. Pin 8 (timer, C22 || C23) is deliberately left as flown: 1 k there moves the timeout.\n"
        "Bench test pending (supply collapse at 0.2 / 1 / 3.5 A, pin currents, 1000 cycles).\n"
        "Basis: hub-core-evidence/routing/watchdog/c24/NOTE.md. The finding applies to the V5e boards as well.")
NOTE_AT = (15.24, 193.04)
FIELDS = {"Value": "1k", "Footprint": "Resistor_SMD:R_0402_1005Metric", "Datasheet": "",
          "Description": "1 kOhms ±1% 62.5mW Chip Resistor 0402 (1005 Metric) Thick Film", "DPN": "", "DST": "JLCPCB",
          "MFR": "UNI-ROYAL", "MPN": "0402WGF1001TCE"}


def schematic():
    refs = set()
    for f in glob.glob(f"{B}/*.kicad_sch"):
        refs |= set(re.findall(r'\(property "Reference" "([^"]+)"', open(f).read()))
    sh = Sheet(F)
    for ref, like, (x, y), (a, e) in PARTS:
        if ref in refs:
            print("schematic:", ref, "is on the sheet already")
            continue
        src = sh.sym(like)
        ox, oy = float(src.get("at")[1]), float(src.get("at")[2])
        t = sh.src(src)
        t = re.sub(r"\(at ([\d\.\-]+) ([\d\.\-]+)( [\d\.\-]+)?\)",
                   lambda m: f"(at {fmt(float(m.group(1)) - ox + x)} {fmt(float(m.group(2)) - oy + y)}{m.group(3) or ''})", t)
        t = re.sub(r'\(uuid "[^"]+"\)', lambda m: f'(uuid "{new_uuid()}")', t)
        t = t.replace(f'(property "Reference" "{like}"', f'(property "Reference" "{ref}"').replace(f'(reference "{like}")', f'(reference "{ref}")')
        assert t.count(f'"{ref}"') == 2
        for key, value in FIELDS.items():
            t = re.sub(rf'\(property "{key}" "[^"]*"', lambda m: f'(property "{key}" "{value}"', t, count=1)
        vertical = a[0] == e[0]
        ends = ((x, y - 2.54), (x, y + 2.54)) if vertical else ((x - 2.54, y), (x + 2.54, y))
        cut = [w for w in sh.items("wire")
               if sorted((float(p[1]), float(p[2])) for p in w.get("pts").all("xy")) == sorted((a, e))]
        assert len(cut) == 1, f"{ref}: the wire {a} - {e} is not on the sheet"
        lo, hi = sorted((a, e))
        sh.queue(cut[0].start, cut[0].end, wire(*lo, *ends[0]) + "\n\t" + wire(*ends[1], *hi))
        sh.commit()
        sh.append_top(t)
        sh.commit()
        print("schematic: added", ref, "at", (x, y))
    if '(text "' + NOTE.split(":")[0] not in open(F).read():
        sh = Sheet(F)
        sh.append_top(text_note(NOTE, *NOTE_AT))
        sh.commit()
        print("schematic: sheet note added")


def project_db():
    db = sqlite3.connect(f"{B}/jlcpcb/project.db")
    like = db.execute("select * from part_info where reference=?", (LIKE,)).fetchone()
    for ref, _, _, _ in PARTS:
        row = (ref,) + tuple(like[1:])
        if db.execute("select * from part_info where reference=?", (ref,)).fetchone() != row:
            db.execute("insert or replace into part_info values (?,?,?,?,?,?,?)", row)
            print("project.db row", ref)
    db.commit()


def timing_refs():
    p = f"{B}/tools/watchdog_timing.py"
    s = open(p).read()
    if '"R189"' not in s:
        a = '"R31", "R32", "R33", "R34", "R35", "R36", "R124", "U1"]'
        assert s.count(a) == 1
        open(p, "w").write(s.replace(a, a[:-len('"U1"]')] + '"R189", "R190", "U1"]'))
        print("watchdog_timing.WD_REFS: R189, R190 added")


schematic()
project_db()
timing_refs()


def switch():
    shutil.copyfile(f"{B}/tools/watchdog_pins_fitted.json", f"{B}/tools/watchdog_pins.json")
    p = f"{B}/tools/tiles.py"
    s = open(p).read()
    if "WATCHDOG_SERIES_R = False" in s:
        open(p, "w").write(s.replace("WATCHDOG_SERIES_R = False", "WATCHDOG_SERIES_R = True"))
        print("tiles.WATCHDOG_SERIES_R = True; watchdog_pins.json is the 27-part file")


switch()
