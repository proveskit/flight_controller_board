"""The debug header J16 shares the USB pair with the receptacle J12: J16's pins 3 and 4 are a branch of USB_D+ /
USB_D-, tapped at the two vias north of J12's pad row (recipes.usb_connector, the stub waiver "J16 USB" of
buses.PAIRS; owner's decision relayed 2026-11-23 22:58Z). The branch is accepted for full speed on one condition of
use, which this script writes on the root sheet twice: in the SWD and USB block and beside J16. Idempotent.
Usage: usb_j16_note.py <board_dir>"""
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from sch import Sheet, text_note, unq  # noqa: E402

KEY = "Only one of the USB connector J12"
# (text, x, y): the same sentence, broken for the room it has
NOTES = [("Only one of the USB connector J12 and the debug\n"
          "header J16 may carry a USB cable at a time:\n"
          "J16's D+ / D- are a branch of the same pair.", 96.52, 68.58),
         ("Only one of the USB connector J12 and the debug header J16 may carry a USB cable\n"
          "at a time: J16's D+ / D- are a branch of the same pair.", 187.96, 262.89)]
sh = Sheet(f"{sys.argv[1]}/FC_V3.2_Hub_Core.kicad_sch")
have = [unq(t[1]) for t in sh.items("text") if unq(t[1]).startswith(KEY)]
todo = [n for n in NOTES if not any(h.replace("\\n", "\n") == n[0] for h in have)]
if not todo:
    print("already applied")
    sys.exit(0)
assert not have or len(todo) < len(NOTES), "a note with other wording stands on the sheet"
for body, x, y in todo:
    sh.append_top(text_note(body, x, y))
sh.commit()
print(f"{len(todo)} USB cable notes added")
