"""Variant E: correct the V5e heater / deploy-2 enable crossing at U6 (TPS4H160) and note it on the sheet.

V5e Rev3 (and this board until now) wired ENABLE_Heater -> R100 -> U6 IN3, whose output OUT3 is DEPLOY2, and
FIRE_DEPLOY2_B -> R103 -> U6 IN4, whose output OUT4 is Heater Output. The four channels are identical (one
shared current-limit resistor), so the fix swaps the two enable inputs: R100 (Heater_EN) now reaches IN4 and
R103 (Deploy2_EN) reaches IN3. The direct wires R-to-pin are replaced by labels at the U6 pins.
Idempotent. Usage: fix_heater_map.py <board_dir>
"""
import re
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from sch import Sheet, label, text_note, wire  # noqa: E402

B = sys.argv[1]
P = f"{B}/load_switches.kicad_sch"
s = open(P).read()
NOTE = "U6 ENABLE MAP (variant E)"
if NOTE not in s:
    sh = Sheet(P)
    for w in sh.items("wire"):
        xy = [(float(a), float(b)) for a, b in re.findall(r"\(xy ([\d.\-]+) ([\d.\-]+)\)", sh.src(w))]
        if sorted(xy) in ([(223.52, 86.36), (233.68, 86.36)], [(223.52, 88.9), (233.68, 88.9)]):
            sh.delete(w)
    sh.append_top(wire(233.68, 86.36, 228.6, 86.36))   # U6 pin 5 = IN3 -> OUT3 = DEPLOY2
    sh.append_top(label("Deploy2_EN", 228.6, 86.36, 180))
    sh.append_top(wire(233.68, 88.9, 228.6, 88.9))     # U6 pin 6 = IN4 -> OUT4 = Heater Output
    sh.append_top(label("Heater_EN", 228.6, 88.9, 180))
    sh.append_top(text_note(
        f"{NOTE}: V5e Rev3 crossed these. There ENABLE_Heater drove IN3 (OUT3 = DEPLOY2) and FIRE_DEPLOY2_B\n"
        "drove IN4 (OUT4 = Heater Output). Here ENABLE_Heater (MCU PD15) -> R100 -> IN4 -> OUT4 -> J21 heater, and\n"
        "FIRE_DEPLOY2_B (MCU PE6) -> R103 -> IN3 -> OUT3 -> J24 DEPLOY2. Firmware written for V5e must swap these two pins.\n"
        "Aux deploy (OUT2, J23) is removed; IN2 stays tied to IN1 (Deploy1_EN).", 175.26, 66.04))
    sh.commit()
    print("U6 enables swapped, note added")
else:
    print("already applied")
