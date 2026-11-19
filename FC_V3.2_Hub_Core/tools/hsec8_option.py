"""HSEC8 fit-check branch: face links J40-J43 become tongues for Samtec HSEC8-110-01-S-DV-A vertical slots.

Tongue (origin at the tip centre, runs toward +y into the core): 9.0 mm wide in the 9.40 mm card cavity, so it
floats +/-0.2 mm along the edge. 10 fingers per face at 0.80 mm pitch, 0.50 mm wide, 3.5 mm long from 0.3 mm
behind the tip (card travel 3.5 mm past the slot mouth). The finger width and the tongue width are this
check's choice; Samtec's card layout guide was not retrieved. Both faces carry the same nets at the same
positions, so the tongue works either way round and every net is doubled:
  position  1  2      3      4   5    6    7   8    9    10
  net       GND VSOLAR VSOLAR GND SCL SDA GND PWR  PWR  GND      (x2 faces: GND 8, VSOLAR 4, PWR 4, SCL 2, SDA 2)
Pad numbers are the J40-J43 symbol pins (1/2 VSOLAR, 3 GND, 4 PWR, 5 SCL, 6 SDA), so no schematic pin change.
Hard gold fingers (~30 uin) with a bevelled edge (fab note). Idempotent. Usage: hsec8_option.py <board_dir>
"""
import re
import sys
import uuid

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from sch import Sheet, unq  # noqa: E402

B = sys.argv[1]
U = lambda: str(uuid.uuid4())  # noqa: E731
W, PITCH, FW, FL, F0 = 9.25, 0.80, 0.55, 2.80, 1.00   # Samtec mating card Fig 13: pads 1.00-3.80 from the tip
L = 5.98   # tip to the notch floor (slot_geom: tip - notch_in)
MAP = ["3", "1", "2", "3", "5", "6", "3", "4", "4", "3"]


def line(layer, x1, y1, x2, y2, w=0.1):
    return (f'\t(fp_line\n\t\t(start {x1:.3f} {y1:.3f})\n\t\t(end {x2:.3f} {y2:.3f})\n\t\t(stroke\n\t\t\t(width {w})\n'
            f'\t\t\t(type solid)\n\t\t)\n\t\t(layer "{layer}")\n\t\t(uuid "{U()}")\n\t)')


def rect(layer, x1, y1, x2, y2, w=0.1):
    return "\n".join([line(layer, x1, y1, x2, y1, w), line(layer, x2, y1, x2, y2, w), line(layer, x2, y2, x1, y2, w), line(layer, x1, y2, x1, y1, w)])


def prop(kind, val, x, y, layer, hide=False):
    h = "\n\t\t(hide yes)" if hide else ""
    return (f'\t(property "{kind}" "{val}"\n\t\t(at {x} {y} 0)\n\t\t(layer "{layer}"){h}\n\t\t(uuid "{U()}")\n'
            f'\t\t(effects\n\t\t\t(font\n\t\t\t\t(size 0.8 0.8)\n\t\t\t\t(thickness 0.12)\n\t\t\t)\n\t\t)\n\t)')


def smd(num, x, y, w, h, side):
    return (f'\t(pad "{num}" smd rect\n\t\t(at {x:.3f} {y:.3f})\n\t\t(size {w} {h})\n\t\t(layers "{side}.Cu" "{side}.Mask")\n'
            f'\t\t(uuid "{U()}")\n\t)')


items = [prop("Reference", "REF**", 0, 5.0, "F.SilkS"), prop("Value", "CardEdge_HSEC8_110", 0, 6.2, "F.Fab"),
         prop("Footprint", "", 0, 0, "F.Fab", True), prop("Datasheet", "", 0, 0, "F.Fab", True),
         prop("Description", "Tongue for Samtec HSEC8-110-01-L-DV-A: 9.25 wide, 10 fingers per face 0.55 x 2.80 at 0.8 mm from 1.00 behind the tip, both faces same nets, 30 uin hard gold, 30 deg bevel", 0, 0, "F.Fab", True)]
for i, num in enumerate(MAP):
    x = (i - 4.5) * PITCH
    for side in ("F", "B"):
        items.append(smd(num, x, F0 + FL / 2, FW, FL, side))
items.append(rect("F.Fab", -W / 2, 0, W / 2, L))
items.append(rect("F.CrtYd", -W / 2 - 0.25, -0.25, W / 2 + 0.25, L + 0.25, 0.05))
items.append(line("Dwgs.User", -W / 2, 0.97, W / 2, 0.97, 0.05))  # 30 deg bevel, 0.45 flat on 1.57: 0.97 deep, no copper
fp = ('(footprint "CardEdge_Tongue_HSEC8_110"\n\t(version 20260206)\n\t(generator "hub_core")\n\t(layer "F.Cu")\n'
      '\t(descr "Core tongue for Samtec HSEC8-110-01-S-DV-A vertical slot")\n\t(attr smd)\n' + "\n".join(items) + "\n\t(embedded_fonts no)\n)\n")
open(f"{B}/footprints.pretty/CardEdge_Tongue_HSEC8_110.kicad_mod", "w").write(fp)

P = f"{B}/eps_side.kicad_sch"
sh = Sheet(P)
for r in ("J40", "J41", "J42", "J43"):
    for p in sh.sym(r).all("property"):
        if unq(p[1]) == "Footprint":
            sh.queue(p.start, p.end, re.sub(r'^\(property "Footprint" "[^"]*"', '(property "Footprint" "FC_DEV_BOARD:CardEdge_Tongue_HSEC8_110"', sh.src(p)))
sh.commit()
s = open(P).read()
old = ("edge midpoints enter Kyocera AVX 00-9159-006-551-906 vertical slots (C597784, 5.0 mm tall) on the faces.\\n"
       "6 single-sided ENIG fingers on F.Cu (the slot's spring side): VSOLAR VSOLAR GND PWR SCL SDA.\\n"
       "Tongue 0.8 mm under the 13.0 mm slot floats +/-0.4 mm. Slot rated 10 mating cycles.")
new = ("edge midpoints enter Samtec HSEC8-110-01-S-DV-A vertical slots (C4572809, 7.98 mm tall) on the faces (HSEC8 fit check).\\n"
       "10 fingers per face at 0.8 mm, both faces same nets: GND VSOLAR VSOLAR GND SCL SDA GND PWR PWR GND.\\n"
       "9.0 mm tongue in the 9.40 mm card cavity floats +/-0.2 mm. Slot tested to 100 cycles (Samtec report 218304).")
if old in s:
    s = s.replace(old, new)
    s = s.replace("12.2 mm tongues at the four", "9.0 mm tongues at the four")
    open(P, "w").write(s)
print("HSEC8 tongue written, J40-J43 retargeted")
