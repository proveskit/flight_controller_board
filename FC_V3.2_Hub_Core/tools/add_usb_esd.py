"""USB-C ESD protection (Michael approved 2026-11-18): U36 = ST USBLC6-2SC6 (LCSC C7519) on USB_D+, USB_D-
and VBUS at J12. Flow-through pinout: I/O1 pins 1/6 on USB_D+, I/O2 pins 3/4 on USB_D-, VBUS pin 5, GND pin 2.
The KiCad library symbol extends USBLC6-2P6 (same pinout), so it is flattened into the sheet's lib_symbols.
Placed in the root sheet's SWD and USB block beside J12. Idempotent. Usage: add_usb_esd.py <board_dir>"""
import re
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from sch import Sheet, fmt, label, lib_pins, new_uuid, parse, pin_out_dir, pin_world, unq, wire  # noqa: E402

B = sys.argv[1]
ROOT = f"{B}/FC_V3.2_Hub_Core.kicad_sch"
LIB = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols/Power_Protection.kicad_sym"
LID = "Power_Protection:USBLC6-2SC6"
REF, AT = "U36", (205.74, 66.04)
NETS = {"1": "USB_D+", "6": "USB_D+", "3": "USB_D-", "4": "USB_D-", "5": "VBUS", "2": "GND"}


def block(s, name):
    i = s.index(f'(symbol "{name}"')
    d = 0
    for j in range(i, len(s)):
        d += {"(": 1, ")": -1}.get(s[j], 0)
        if d == 0:
            return s[i:j + 1]


s = open(ROOT).read()
if f'(property "Reference" "{REF}"' in s:
    print("already applied")
    sys.exit(0)
lib = open(LIB).read()
base = block(lib, "USBLC6-2P6")
flat = base.replace('(symbol "USBLC6-2P6"', f'(symbol "{LID}"', 1).replace('(symbol "USBLC6-2P6_', '(symbol "USBLC6-2SC6_')
flat = re.sub(r'\(property "Value" "[^"]*"', '(property "Value" "USBLC6-2SC6"', flat, count=1)
flat = re.sub(r'\(property "Footprint" "[^"]*"', '(property "Footprint" "Package_TO_SOT_SMD:SOT-23-6"', flat, count=1)
sh = Sheet(ROOT)
ls = sh.root.get("lib_symbols")
if f'(symbol "{LID}"' not in s:
    sh.queue(ls.end - 1, ls.end - 1, "\t" + flat + "\n\t")
node_lib = parse(flat)
x, y = AT
path = unq(sh.sym("J12").get("instances").get("project").get("path")[1])
pins = sorted({p[0] for p in lib_pins(node_lib)})
inst = (f'(symbol\n\t\t(lib_id "{LID}")\n\t\t(at {fmt(x)} {fmt(y)} 0)\n\t\t(unit 1)\n\t\t(body_style 1)\n\t\t(exclude_from_sim no)\n'
        f'\t\t(in_bom yes)\n\t\t(on_board yes)\n\t\t(in_pos_files yes)\n\t\t(dnp no)\n\t\t(uuid "{new_uuid()}")\n'
        + "".join(f'\t\t(property "{k}" "{v}"\n\t\t\t(at {fmt(x + dx)} {fmt(y + dy)} 0)\n{"			(hide yes)" + chr(10) if h else ""}'
                  f'\t\t\t(effects\n\t\t\t\t(font\n\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t)\n\t\t\t\t(justify left)\n\t\t\t)\n\t\t)\n'
                  for k, v, dx, dy, h in (("Reference", REF, 1.27, -8.89, False), ("Value", "USBLC6-2SC6", 1.27, -6.35, False),
                                          ("Footprint", "Package_TO_SOT_SMD:SOT-23-6", 0, 0, True), ("Datasheet", "", 0, 0, True)))
        + "".join(f'\t\t(pin "{p}"\n\t\t\t(uuid "{new_uuid()}")\n\t\t)\n' for p in pins)
        + f'\t\t(instances\n\t\t\t(project "FC_V3.2_Hub_Core"\n\t\t\t\t(path "{path}"\n\t\t\t\t\t(reference "{REF}")\n'
        f'\t\t\t\t\t(unit 1)\n\t\t\t\t)\n\t\t\t)\n\t\t)\n\t)')
sh.append_top(inst)
node = parse(inst)
done = set()
for num, name, px, py, ang, ln, et in lib_pins(node_lib):
    wx, wy = pin_world(node, px, py)
    if (round(wx, 2), round(wy, 2)) in done:
        continue
    done.add((round(wx, 2), round(wy, 2)))
    dx, dy = pin_out_dir(node, ang)
    ex, ey = wx + dx * 2.54, wy + dy * 2.54
    sh.append_top(wire(wx, wy, ex, ey))
    a = {(1, 0): 0, (-1, 0): 180, (0, -1): 90, (0, 1): 270}[(round(dx), round(dy))]
    sh.append_top(label(NETS[num], ex, ey, a, kind="global_label", shape="bidirectional"))
sh.commit()
print("added", REF, "at", AT)
