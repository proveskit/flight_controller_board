"""Footprint for TI RPW0010A (VQFN-HR 10, 2 x 2 mm), the TPS25947 package, from TI's land pattern example
(TPS25947 SLVSFC9C, 4225183/A p73). KiCad 10 ships no RPW footprint.

Pads, mm from the package centre (TI drawing, pad 1 top left, 1-4 down the left, 5 IN / 6 OUT in the middle,
7-10 up the right):
  side pads 0.6 x 0.25 (2, 3, 8, 9) at x = +/-0.9, y = +/-0.225
  corner pads 0.6 x 0.3 at y = +/-0.70, each with a 0.25 mm leg to the package end (y = +/-1.2) on the inner side
  IN and OUT 0.29 x 2.4 at x = -/+0.25 (TI 0.3: 0.29 keeps the 0.2 mm board clearance to the side pads)
Non-solder-mask-defined, 0.05 mm mask expansion (TI preferred). Usage: rpw_fp.py <footprints.pretty>
"""
import sys

OUT = f"{sys.argv[1]}/TI_RPW0010A_VQFN-HR-10_2x2mm.kicad_mod"
SX, LEG = 0.9, 0.725       # side pad centre x; leg centre x (inner edge flush with the side pad's inner edge)
PADS = [  # (number, x, y, w, h)
    ("1", -SX, -0.70, 0.6, 0.3), ("1", -LEG, -0.95, 0.25, 0.5),
    ("2", -SX, -0.225, 0.6, 0.25), ("3", -SX, 0.225, 0.6, 0.25),
    ("4", -SX, 0.70, 0.6, 0.3), ("4", -LEG, 0.95, 0.25, 0.5),
    ("5", -0.25, 0, 0.29, 2.4), ("6", 0.25, 0, 0.29, 2.4),
    ("7", SX, 0.70, 0.6, 0.3), ("7", LEG, 0.95, 0.25, 0.5),
    ("8", SX, 0.225, 0.6, 0.25), ("9", SX, -0.225, 0.6, 0.25),
    ("10", SX, -0.70, 0.6, 0.3), ("10", LEG, -0.95, 0.25, 0.5),
]


def line(x1, y1, x2, y2, layer, w):
    return (f'\t(fp_line\n\t\t(start {x1} {y1})\n\t\t(end {x2} {y2})\n\t\t(stroke\n\t\t\t(width {w})\n\t\t\t(type solid)\n'
            f'\t\t)\n\t\t(layer "{layer}")\n\t)\n')


def rect(x, layer, w):
    return "".join(line(*a, layer, w) for a in ((-x, -x, x, -x), (x, -x, x, x), (x, x, -x, x), (-x, x, -x, -x)))


def text(kind, val, y, layer):
    return (f'\t(property "{kind}" "{val}"\n\t\t(at 0 {y} 0)\n\t\t(layer "{layer}")\n\t\t(effects\n\t\t\t(font\n'
            f'\t\t\t\t(size 0.8 0.8)\n\t\t\t\t(thickness 0.12)\n\t\t\t)\n\t\t)\n\t)\n')


s = ('(footprint "TI_RPW0010A_VQFN-HR-10_2x2mm"\n\t(version 20260206)\n\t(generator "rpw_fp.py")\n\t(layer "F.Cu")\n'
     '\t(descr "TI RPW0010A VQFN-HR 10 pin 2x2 mm, land pattern example 4225183/A (TPS25947 SLVSFC9C p73)")\n'
     '\t(tags "VQFN-HR RPW0010A TPS25947")\n' + text("Reference", "REF**", -2.1, "F.SilkS")
     + text("Value", "TI_RPW0010A_VQFN-HR-10_2x2mm", 2.1, "F.Fab") + '\t(attr smd)\n\t(duplicate_pad_numbers_are_jumpers no)\n'
     + rect(1.0, "F.Fab", 0.1) + rect(1.45, "F.CrtYd", 0.05)
     + line(-1.35, -1.35, -0.95, -1.35, "F.SilkS", 0.12) + line(-1.35, -1.35, -1.35, -0.95, "F.SilkS", 0.12)
     + line(1.35, 1.35, 1.0, 1.35, "F.SilkS", 0.12) + line(-1.35, 1.35, -1.0, 1.35, "F.SilkS", 0.12)
     + line(1.35, -1.35, 1.0, -1.35, "F.SilkS", 0.12))
for num, x, y, w, h in PADS:
    s += (f'\t(pad "{num}" smd roundrect\n\t\t(at {round(x, 4)} {round(y, 4)})\n\t\t(size {w} {h})\n'
          f'\t\t(layers "F.Cu" "F.Mask" "F.Paste")\n\t\t(roundrect_rratio 0.166)\n\t\t(solder_mask_margin 0.05)\n\t)\n')
s += "\t(embedded_fonts no)\n)\n"
open(OUT, "w").write(s)
print("wrote", OUT)
