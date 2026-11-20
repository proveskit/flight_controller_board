"""3V3 buck U10 (TPS54225) RF precautions from the desense review of 2026-11-20, on eps_side.kicad_sch:
  C141  100 nF 0402 from VIN to GND at the VIN pins (also the datasheet's 0.1 uF at the input)
  R187  0 ohm 0402 in series with the bootstrap capacitor C27 (fitted: the circuit works as before; a few ohms here
        slow the high-side turn-on if the switch node rings near 437 MHz)
  R188  2.2 ohm + C142 470 pF 0402 snubber from the switch node to ground, both DNP (fit on the bench if needed)
The wire from C27 pin 2 to U10 VBST is replaced by two labels so R187 sits between them. Idempotent.
Usage: add_buck_precautions.py <board_dir>"""
import re
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from sch import Sheet, fmt, label, lib_pins, new_uuid, parse, pin_out_dir, pin_world, text_note, unq, wire  # noqa: E402

B = sys.argv[1]
F = f"{B}/eps_side.kicad_sch"
CAP_FP, RES_FP = "Capacitor_SMD:C_0402_1005Metric", "Resistor_SMD:R_0402_1005Metric"
# ref, clone_from, value, footprint, (x, y), {pin: net}, dnp
PARTS = [
    ("C141", "C27", "100nF", CAP_FP, (322.58, 111.76), {"1": "VBUSP", "2": "GND"}, False),
    ("R187", "R155", "0R", RES_FP, (337.82, 111.76), {"1": "BST_C27", "2": "U10_VBST"}, False),
    ("R188", "R155", "2.2R DNP", RES_FP, (353.06, 111.76), {"1": "3v3SW", "2": "SNUB_3V3"}, True),
    ("C142", "C27", "470pF DNP", CAP_FP, (368.3, 111.76), {"1": "SNUB_3V3", "2": "GND"}, True),
]
s = open(F).read()
if '(property "Reference" "R187"' in s:
    print("already applied")
    sys.exit(0)
old = re.search(r"\t\(wire\s*\(pts\s*\(xy 302\.26 82\.55\)\s*\(xy 304\.8 82\.55\)\s*\).*?\n\t\)\n", s, re.S)
assert old, "the C27 to VBST wire is not where it was"
s = s[:old.start()] + s[old.end():]
open(F, "w").write(s)
sh = Sheet(F)
globals_ = {unq(n[1]) for n in sh.items("global_label")}
sh.append_top(label("BST_C27", 302.26, 82.55, 0))
sh.append_top(label("U10_VBST", 304.8, 82.55, 180))
for ref, src, value, fp, (x, y), nets, dnp in PARTS:
    sy = sh.sym(src)
    t = sh.src(sy)
    ox, oy = float(sy.get("at")[1]), float(sy.get("at")[2])
    t = re.sub(r"\(at ([\d\.\-]+) ([\d\.\-]+)( [\d\.\-]+)?\)",
               lambda m: f"(at {fmt(float(m.group(1)) - ox + x)} {fmt(float(m.group(2)) - oy + y)}{m.group(3) or ''})", t)
    t = re.sub(r'\(uuid "[^"]+"\)', lambda m: f'(uuid "{new_uuid()}")', t)
    t = t.replace(f'(property "Reference" "{src}"', f'(property "Reference" "{ref}"').replace(f'(reference "{src}")', f'(reference "{ref}")')
    t = re.sub(r'\(property "Value" "[^"]*"', f'(property "Value" "{value}"', t, count=1)
    t = re.sub(r'\(property "Footprint" "[^"]*"', f'(property "Footprint" "{fp}"', t, count=1)
    if dnp:
        t = t.replace("(dnp no)", "(dnp yes)", 1)
    sh.append_top(t)
    node = parse(t)
    lib = sh.lib_symbol(unq(node.get("lib_id")[1]))
    for num, name, px, py, ang, ln, et in lib_pins(lib):
        wx, wy = pin_world(node, px, py)
        dx, dy = pin_out_dir(node, ang)
        ex, ey = wx + dx * 2.54, wy + dy * 2.54
        sh.append_top(wire(wx, wy, ex, ey))
        net = nets[num]
        a = {(1, 0): 0, (-1, 0): 180, (0, -1): 90, (0, 1): 270}[(round(dx), round(dy))]
        if net == "GND":
            g = next(q for q in sh.symbols() if unq(q.get("lib_id")[1]) == "power:GND")
            gt = sh.src(g)
            gx, gy = float(g.get("at")[1]), float(g.get("at")[2])
            gt = re.sub(r"\(at ([\d\.\-]+) ([\d\.\-]+)( [\d\.\-]+)?\)",
                        lambda m: f"(at {fmt(float(m.group(1)) - gx + ex)} {fmt(float(m.group(2)) - gy + ey)}{m.group(3) or ''})", gt)
            gt = re.sub(r'\(uuid "[^"]+"\)', lambda m: f'(uuid "{new_uuid()}")', gt)
            gt = gt.replace(f'"{g.prop("Reference")}"', f'"#PWR08{ref[1:]}"')
            sh.append_top(gt)
        else:
            sh.append_top(label(net, ex, ey, a, kind="global_label" if net in globals_ else "label", shape="bidirectional"))
    print("added", ref)
sh.append_top(text_note(
    "3V3 BUCK RF PRECAUTIONS (desense review 2026-11-20): C141 100 nF at VIN. R187 0 ohm in series with the\n"
    "bootstrap capacitor C27 (fitted; raise to a few ohms if the switch node rings near 437 MHz). R188 2.2 ohm +\n"
    "C142 470 pF switch-node snubber: DNP, fit on the bench if needed.\n"
    "BRING-UP TEST: read the LR1121 noise floor at 437 MHz and 2.44 GHz (50 ohm load, then the flight antenna) with\n"
    "the 5 V buck U12 in burst mode and with the charger U37 running, against a linear bench supply. Pass: under\n"
    "1 dB of floor change.", 318, 122))
sh.commit()
