"""Variant E: RF2 (LoRa1121F33 ANT_2G4) becomes an SMT Hirose U.FL-R-SMT-1 instead of a through-hole MMCX.

Why: the board's top is the cell cradle's back; through-hole pins may only sit in the edge strips, and the
strips near the module hold one MMCX (west strip, south of J11), not two. An SMT U.FL can sit right at the
module's 2.4 GHz pad over the cradle.
How: a lib symbol "hub_core:U.FL-R-SMT-1" is a copy of easyeda2kicad:KH-MMCX-Z with the same pin positions
(so RF2's wires, GND symbols and RF2_ANT label stay put), signal pin numbered 1 and the four ground pins all
numbered 2, which is the U.FL footprint's pad numbering. Idempotent.
Usage: ufl_rf2.py <board_dir>
"""
import re
import sys

B = sys.argv[1]
ROOT = f"{B}/FC_V3.2_Hub_Core.kicad_sch"
OLD, NEW = "easyeda2kicad:KH-MMCX-Z", "hub_core:U.FL-R-SMT-1"
FP = "Connector_Coaxial:U.FL_Hirose_U.FL-R-SMT-1_Vertical"


def block(s, start):
    depth = 0
    for i in range(start, len(s)):
        depth += {"(": 1, ")": -1}.get(s[i], 0)
        if depth == 0:
            return s[start:i + 1]
    raise ValueError("unbalanced")


s = open(ROOT).read()
if f'(symbol "{NEW}"' not in s:
    lib = block(s, s.index(f'(symbol "{OLD}"'))
    new = lib.replace(f'(symbol "{OLD}"', f'(symbol "{NEW}"', 1).replace('(symbol "KH-MMCX-Z_', '(symbol "U.FL-R-SMT-1_')
    new = new.replace("(duplicate_pin_numbers_are_jumpers no)", "(duplicate_pin_numbers_are_jumpers yes)")
    new = re.sub(r'\(property "Value" "[^"]*"', '(property "Value" "U.FL-R-SMT-1"', new, count=1)
    new = re.sub(r'\(property "Footprint" "[^"]*"', f'(property "Footprint" "{FP}"', new, count=1)
    new = re.sub(r'\(property "LCSC Part" "[^"]*"', '(property "LCSC Part" ""', new, count=1)
    new = re.sub(r'\(name "(\d)"', lambda m: '(name "SIG"' if m.group(1) == "5" else '(name "GND"', new)
    new = re.sub(r'\(number "(\d)"', lambda m: '(number "1"' if m.group(1) == "5" else '(number "2"', new)
    s = s.replace(lib, lib + "\n\t\t" + new, 1)
    hk = open(f"{B}/symbols/hub_core.kicad_sym").read()
    if '"U.FL-R-SMT-1"' not in hk:
        hk = hk.rstrip().rstrip(")") + "\t" + new.replace(f'"{NEW}"', '"U.FL-R-SMT-1"', 1) + "\n)\n"
        open(f"{B}/symbols/hub_core.kicad_sym", "w").write(hk)
# the RF2 instance: lib_id, value, footprint, and its per-pin uuid entries renumbered the same way
i = s.index('(property "Reference" "RF2"')
st = s.rindex("(symbol\n", 0, i)
inst = block(s, st)
ni = inst.replace(f'(lib_id "{OLD}")', f'(lib_id "{NEW}")')
ni = re.sub(r'\(property "Value" "[^"]*"', '(property "Value" "U.FL-R-SMT-1"', ni, count=1)
ni = re.sub(r'\(property "Footprint" "[^"]*"', f'(property "Footprint" "{FP}"', ni, count=1)
ni = re.sub(r'\(property "LCSC Part" "[^"]*"', '(property "LCSC Part" ""', ni, count=1)
ni = re.sub(r'\(pin "(\d)"', lambda m: '(pin "1"' if m.group(1) == "5" else '(pin "2"', ni)
s = s.replace(inst, ni, 1)
open(ROOT, "w").write(s)
print("RF2 ->", NEW, FP)
