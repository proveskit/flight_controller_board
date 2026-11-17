"""Card-edge variant of the hub core: the core is the card, WingTAT ED08BGFBK slots sit on the faces.

Writes three footprints and retargets the schematic:
- BAT_18650_Tabbed_Slot5: pre-tabbed cell (OreSat style), tabs through plated slots, cradle keep-out.
- CardEdge_Tongue_ED08: gold fingers for ED08BGFBK, 4 per side at 2.54 mm, 1.6 mm wide.
  Tongue is 12.2 mm wide, 0.8 mm under the 13.0 mm card width of the ED08 drawing, so the slot ends stop
  locating it and it floats +/-0.4 mm. Fingers stop 1.0 mm from the tongue sides (JLC rule).
- ED08BGFBK_Face: the face-side slot, 2 x 4 THT at 2.54 x 5.08 mm, body 16.45 x 7.5 mm (reference only).
BT11-BT14 get the clip footprint; J40-J43 become the tongues (8 fingers carry 6 nets: VSOLAR, GND, PWR doubled).
Usage: gen_cardedge.py <board_dir>
"""
import re
import sys
import uuid

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from sch import Sheet, text_note, unq

B = sys.argv[1]
U = lambda: str(uuid.uuid4())
TONGUE_W = 12.2
FINGER_L = 6.5
FIN_PITCH = 2.54
FIN_W = 1.6


def line(layer, x1, y1, x2, y2, w=0.1):
    return (f'\t(fp_line\n\t\t(start {x1:.3f} {y1:.3f})\n\t\t(end {x2:.3f} {y2:.3f})\n\t\t(stroke\n\t\t\t(width {w})\n'
            f'\t\t\t(type solid)\n\t\t)\n\t\t(layer "{layer}")\n\t\t(uuid "{U()}")\n\t)')


def rect(layer, x1, y1, x2, y2, w=0.1):
    return "\n".join([line(layer, x1, y1, x2, y1, w), line(layer, x2, y1, x2, y2, w), line(layer, x2, y2, x1, y2, w), line(layer, x1, y2, x1, y1, w)])


def prop(kind, val, x, y, layer, hide=False):
    h = "\n\t\t(hide yes)" if hide else ""
    return (f'\t(property "{kind}" "{val}"\n\t\t(at {x} {y} 0)\n\t\t(layer "{layer}"){h}\n\t\t(uuid "{U()}")\n'
            f'\t\t(effects\n\t\t\t(font\n\t\t\t\t(size 0.8 0.8)\n\t\t\t\t(thickness 0.12)\n\t\t\t)\n\t\t)\n\t)')


def footprint(name, descr, attr, items, layer="F.Cu"):
    return (f'(footprint "{name}"\n\t(version 20260206)\n\t(generator "hub_core")\n\t(layer "{layer}")\n\t(descr "{descr}")\n'
            f'\t(attr {attr})\n' + "\n".join(items) + '\n\t(embedded_fonts no)\n)\n')


def tht(num, x, y, drill, size):
    return (f'\t(pad "{num}" thru_hole circle\n\t\t(at {x:.3f} {y:.3f})\n\t\t(size {size} {size})\n\t\t(drill {drill})\n'
            f'\t\t(layers "*.Cu" "*.Mask")\n\t\t(remove_unused_layers no)\n\t\t(uuid "{U()}")\n\t)')


def smd(num, x, y, w, h, layer):
    side = "F" if layer == "F.Cu" else "B"
    return (f'\t(pad "{num}" smd rect\n\t\t(at {x:.3f} {y:.3f})\n\t\t(size {w} {h})\n\t\t(layers "{side}.Cu" "{side}.Mask")\n'
            f'\t\t(uuid "{U()}")\n\t)')


def tab_cell():
    """Pre-tabbed 18650 (Molicel M35A, welded 0.15 x 5 mm nickel tabs) in a 3D-printed cradle bonded with 3M 2216.
    Each tab folds up through a plated slot and is soldered on top. Slot 8.6 x 0.6 mm: fits 0.15 x 8 mm strip, also 5-6 mm.
    Pad 1 (+) at +y, pad 2 (-) at -y, 34.0 mm from the cell centre (cell 65.2 long plus the tab fold).
    Courtyard = cell envelope plus a 1.5 mm cradle wall share (20.1 mm cell pitch)."""
    items = [prop("Reference", "REF**", 0, -2, "F.SilkS"), prop("Value", "18650 tabbed", 0, 2, "F.Fab"),
             prop("Footprint", "", 0, 0, "F.Fab", True), prop("Datasheet", "", 0, 0, "F.Fab", True),
             prop("Description", "Pre-tabbed 18650, 0.15 x 5-8 mm Ni tabs through plated slots, 2216-bonded cradle", 0, 0, "F.Fab", True)]
    for num, s_ in (("1", 1), ("2", -1)):
        items.append(f'\t(pad "{num}" thru_hole oval\n\t\t(at 0 {s_ * 34.0:.3f})\n\t\t(size 10.6 2.6)\n\t\t(drill oval 8.6 0.6)\n'
                     f'\t\t(layers "*.Cu" "*.Mask")\n\t\t(remove_unused_layers no)\n\t\t(uuid "{U()}")\n\t)')
    items.append(rect("F.Fab", -9.3, -32.6, 9.3, 32.6))  # cell envelope
    items.append(rect("F.CrtYd", -10.05, -35.1, 10.05, 35.1, 0.05))  # cradle share: 1.5 mm walls, tab fold room
    for txt, y in (("+", 30.0), ("-", -30.0)):
        items.append(f'\t(fp_text user "{txt}"\n\t\t(at 5.5 {y} 0)\n\t\t(layer "F.SilkS")\n\t\t(uuid "{U()}")\n\t\t(effects\n\t\t\t(font\n\t\t\t\t(size 2 2)\n\t\t\t\t(thickness 0.3)\n\t\t\t)\n\t\t)\n\t)')
    items.append(f'\t(model "${{KIPRJMOD}}/3dmodels/Panasonic_NCR18650B_Battery-Gabriella.STEP"\n\t\t(offset\n\t\t\t(xyz 0 32.5 9.8)\n\t\t)\n'
                 f'\t\t(scale\n\t\t\t(xyz 1 1 1)\n\t\t)\n\t\t(rotate\n\t\t\t(xyz 0 0 0)\n\t\t)\n\t)')
    return footprint("BAT_18650_Tabbed_Slot5", "Pre-tabbed 18650, tabs through plated slots", "through_hole", items)


def tongue():
    """Origin at the tongue tip centre, tongue runs toward +y (into the core). Fingers both sides."""
    nets = ["1", "2", "3", "4"]  # top side: VSOLAR, VSOLAR, GND, PWR ; bottom: GND, PWR, SCL, SDA
    bottom = ["3", "4", "5", "6"]
    items = [prop("Reference", "REF**", 0, FINGER_L + 2.0, "F.SilkS"), prop("Value", "CardEdge_ED08", 0, FINGER_L + 3.2, "F.Fab"),
             prop("Footprint", "", 0, 0, "F.Fab", True), prop("Datasheet", "", 0, 0, "F.Fab", True),
             prop("Description", "Gold fingers for WingTAT ED08BGFBK. JLC gold fingers + 30 deg bevel, fingers 1.0 mm from tongue sides", 0, 0, "F.Fab", True)]
    for i in range(4):
        x = (i - 1.5) * FIN_PITCH
        items.append(smd(nets[i], x, 0.3 + FINGER_L / 2, FIN_W, FINGER_L, "F.Cu"))  # 0.3 mm back from the tip
        items.append(smd(bottom[i], x, 0.3 + FINGER_L / 2, FIN_W, FINGER_L, "B.Cu"))
    w = TONGUE_W / 2
    items.append(rect("F.Fab", -w, 0, w, 7.5))
    items.append(rect("F.CrtYd", -w - 0.25, -0.25, w + 0.25, 7.75, 0.05))
    items.append(line("Dwgs.User", -w, 0.69, w, 0.69, 0.05))  # 30 deg bevel zone, 1.6 mm board, 0.8 mm land left
    return footprint("CardEdge_Tongue_ED08", "Core tongue for ED08BGFBK vertical slot", "smd", items)


def ed08_face():
    items = [prop("Reference", "REF**", 0, -5.5, "F.SilkS"), prop("Value", "ED08BGFBK", 0, 5.5, "F.Fab"),
             prop("Footprint", "", 0, 0, "F.Fab", True), prop("Datasheet", "", 0, 0, "F.Fab", True),
             prop("Description", "WingTAT ED08BGFBK C5173288, 2.54 mm edge slot, vertical THT, 1.57 mm card, body 16.45 x 7.5", 0, 0, "F.Fab", True)]
    for i in range(4):
        x = (i - 1.5) * 2.54
        items += [tht(str(2 * i + 1), x, -2.54, 1.0, 1.6), tht(str(2 * i + 2), x, 2.54, 1.0, 1.6)]
    items.append(rect("F.Fab", -8.225, -3.75, 8.225, 3.75))
    items.append(rect("F.Fab", -6.5, -0.785, 6.5, 0.785, 0.05))  # card opening
    items.append(rect("F.CrtYd", -8.5, -4.0, 8.5, 4.0, 0.05))
    items.append(rect("F.SilkS", -8.3, -3.85, 8.3, 3.85, 0.12))
    return footprint("ED08BGFBK_Face", "Face-side vertical edge slot for the hub core tongue", "through_hole", items)


def tongue_avx():
    """Core tongue for Kyocera AVX 00-9159-006-551-906: 6 contacts at 2.00 mm on ONE card face (the spring
    side, F.Cu here). Contacts touch anywhere from the stop face up to 1.0 mm above it, so fingers run 3.5 mm
    from 0.3 mm behind the tip. Plain ENIG pads, no hard-gold finger process: the outer fingers sit 0.5 mm from
    the 12.2 mm tongue sides, inside JLC's 1.0 mm gold-finger rule, and the slot is rated for 10 cycles anyway."""
    items = [prop("Reference", "REF**", 0, 6.0, "F.SilkS"), prop("Value", "CardEdge_AVX9159_6", 0, 7.2, "F.Fab"),
             prop("Footprint", "", 0, 0, "F.Fab", True), prop("Datasheet", "", 0, 0, "F.Fab", True),
             prop("Description", "Tongue for Kyocera AVX 9159-551 6-way, single-sided ENIG fingers", 0, 0, "F.Fab", True)]
    for i in range(6):
        items.append(smd(str(i + 1), (i - 2.5) * 2.0, 0.3 + 1.75, 1.2, 3.5, "F.Cu"))
    w = TONGUE_W / 2
    items.append(rect("F.Fab", -w, 0, w, 4.7))
    items.append(rect("F.CrtYd", -w - 0.25, -0.25, w + 0.25, 4.95, 0.05))
    return footprint("CardEdge_Tongue_AVX9159_6", "Core tongue for AVX 9159-551 vertical slot", "smd", items)


def avx_face():
    """Face-side AVX 00-9159-006-551-906 (C597784): suggested layout 12 pads (6 per row, 2 rows) at 2.00 mm,
    rows 4.30 inner / 7.90 outer, body 14.00 x 7.50, 5.00 high."""
    items = [prop("Reference", "REF**", 0, -5.0, "F.SilkS"), prop("Value", "AVX 9159-551 6P", 0, 5.0, "F.Fab"),
             prop("Footprint", "", 0, 0, "F.Fab", True), prop("Datasheet", "", 0, 0, "F.Fab", True),
             prop("Description", "Kyocera AVX 00-9159-006-551-906, vertical top-entry card edge, 6 way, 2.00 mm, 0.8/1.6 mm card", 0, 0, "F.Fab", True)]
    for i in range(6):
        x = (i - 2.5) * 2.0
        items += [smd(str(i + 1), x, -3.05, 1.0, 1.8, "F.Cu"), smd(str(i + 1), x, 3.05, 1.0, 1.8, "F.Cu")]
    items.append(rect("F.Fab", -7.0, -3.75, 7.0, 3.75))
    items.append(rect("F.CrtYd", -7.25, -4.2, 7.25, 4.2, 0.05))
    items.append(rect("F.SilkS", -7.1, -3.85, 7.1, 3.85, 0.12))
    return footprint("AVX9159_551_6P_Face", "Face-side AVX 9159-551 6-way slot", "smd", items)


lib = f"{B}/footprints.pretty"
for name, body in (("BAT_18650_Tabbed_Slot5", tab_cell()), ("CardEdge_Tongue_ED08", tongue()), ("ED08BGFBK_Face", ed08_face()),
                   ("CardEdge_Tongue_AVX9159_6", tongue_avx()), ("AVX9159_551_6P_Face", avx_face())):
    open(f"{lib}/{name}.kicad_mod", "w").write(body)


def set_props(path, refs, fp, value):
    sh = Sheet(path)
    for r in refs:
        s = sh.sym(r)
        for p in s.all("property"):
            k = unq(p[1])
            if k == "Footprint":
                sh.queue(p.start, p.end, re.sub(r'^\(property "Footprint" "[^"]*"', f'(property "Footprint" "{fp}"', sh.src(p)))
            if k == "Value" and value:
                sh.queue(p.start, p.end, re.sub(r'^\(property "Value" "[^"]*"', f'(property "Value" "{value(r)}"', sh.src(p)))
    sh.commit()


set_props(f"{B}/battery_pack_v2.kicad_sch", ["BT11", "BT12", "BT13", "BT14"], "FC_DEV_BOARD:BAT_18650_Tabbed_Slot5",
          lambda r: "18650 M35A tabbed")
set_props(f"{B}/eps_side.kicad_sch", ["J40", "J41", "J42", "J43"], "FC_DEV_BOARD:CardEdge_Tongue_AVX9159_6",
          lambda r: f"FACE{int(r[1:]) - 40}_CARDEDGE")
sh = Sheet(f"{B}/eps_side.kicad_sch")
for t in sh.items("text"):
    if "BLIND-MATE" in unq(t[1]) or "CARD-EDGE FACE LINKS" in unq(t[1]):
        sh.delete(t)
sh.append_top(text_note(
    "V3.2 CARD-EDGE FACE LINKS J40-J43 (XY faces F0-F3): the core is the card. 12.2 mm tongues at the four\n"
    "edge midpoints enter Kyocera AVX 00-9159-006-551-906 vertical slots (C597784, 5.0 mm tall) on the faces.\n"
    "6 single-sided ENIG fingers on F.Cu (the slot's spring side): VSOLAR VSOLAR GND PWR SCL SDA.\n"
    "Tongue 0.8 mm under the 13.0 mm slot floats +/-0.4 mm. Slot rated 10 mating cycles. Pico-Locks stay as fallback.", 255, 135))
sh.commit()
print("card-edge footprints written; BT11-14 and J40-43 retargeted")
