"""Repo CLAUDE.md rule 7: "J4 shunt removed on flight units. An installed J4 shorts WDT_DISABLE to ground.
Needs an assembly note and an ATP line." This adds the assembly note on the watchdog sheet, in the notes column.
Idempotent. Usage: j4_note.py <board_dir>"""
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from sch import Sheet, text_note, unq  # noqa: E402

P = f"{sys.argv[1]}/watchdog.kicad_sch"
sh = Sheet(P)
if any("J4 shunt" in unq(t[1]) for t in sh.items("text")):
    print("already applied")
    sys.exit(0)
sh.append_top(text_note("FLIGHT: remove the J4 shunt. Installed, J4 shorts WDT_DISABLE to GND\n"
                        "(watchdog off). ATP: confirm J4 open before flight.", 15.24, 185.42))
sh.commit()
print("J4 flight note added")
