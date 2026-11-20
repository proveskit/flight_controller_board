"""U13 underside pads are GND (Michael, 2026-11-20): regenerate the footprint (swap_lr1121.py --footprint) and add
the sheet note. Idempotent. Usage: u13_gnd.py <board_dir>"""
import subprocess
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from sch import Sheet, unq  # noqa: E402

B = sys.argv[1]
subprocess.run([sys.executable, f"{B}/tools/swap_lr1121.py", B, "--footprint"], check=True)
NOTE = "U13 underside pads = GND thermal path; solid via array to inner GND required."
sh = Sheet(f"{B}/FC_V3.2_Hub_Core.kicad_sch")
n = next(n for n in sh.items("text") if unq(n[1]).startswith("U13 must be NiceRF"))
if NOTE not in unq(n[1]):
    old = "Open: footprint pad x positions are approximate."
    assert old in sh.src(n)
    sh.queue(n.start, n.end, sh.src(n).replace(old, old + "\\n" + NOTE + "\\nFootprint: pads A/B numbered 2 (GND), 40 x 0.3 mm via-in-pad, epoxy filled and capped, solid zone connection."))
    sh.commit()
print("U13 GND pads + note")
