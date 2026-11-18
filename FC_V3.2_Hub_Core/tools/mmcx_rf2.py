"""Variant E v2: RF2 (LoRa1121F33 ANT_2G4) goes back to a through-hole KH-MMCX-Z, the same part as RF1, at the
west board edge. Undoes ufl_rf2.py: RF2 takes the easyeda2kicad:KH-MMCX-Z lib symbol again (same pin positions,
so its wires, GND symbols and RF2_ANT label stay put), and the hub_core:U.FL-R-SMT-1 symbol is removed from the
sheet's lib_symbols and from symbols/hub_core.kicad_sym. Idempotent. Usage: mmcx_rf2.py <board_dir>
"""
import re
import sys

B = sys.argv[1]
ROOT = f"{B}/FC_V3.2_Hub_Core.kicad_sch"
UFL, MMCX = "hub_core:U.FL-R-SMT-1", "easyeda2kicad:KH-MMCX-Z"


def block(s, start):
    depth = 0
    for i in range(start, len(s)):
        depth += {"(": 1, ")": -1}.get(s[i], 0)
        if depth == 0:
            return s[start:i + 1]
    raise ValueError("unbalanced")


def drop_symbol(s, name):
    if f'(symbol "{name}"' not in s:
        return s
    st = s.index(f'(symbol "{name}"')
    b = block(s, st)
    ws = len(s[:st]) - len(s[:st].rstrip())
    return s[:st - ws] + s[st + len(b):]


s = open(ROOT).read()
rf1 = block(s, s.rindex("(symbol\n", 0, s.index('(property "Reference" "RF1"')))
i = s.index('(property "Reference" "RF2"')
inst = block(s, s.rindex("(symbol\n", 0, i))
if f'(lib_id "{UFL}")' in inst:
    ni = inst.replace(f'(lib_id "{UFL}")', f'(lib_id "{MMCX}")')
    for prop in ("Value", "Footprint", "LCSC Part"):
        m = re.search(rf'\(property "{prop}" "([^"]*)"', rf1)
        if m:
            ni = re.sub(rf'\(property "{prop}" "[^"]*"', f'(property "{prop}" "{m.group(1)}"', ni, count=1)
    # per-pin uuid entries: take RF1's pin numbers in RF1's order (ufl_rf2.py had renumbered them all)
    nums = iter(re.findall(r'\(pin "(\d)"', rf1[:rf1.index("(instances")]))
    head, tail = ni[:ni.index("(instances")], ni[ni.index("(instances"):]
    ni = re.sub(r'\(pin "\d"', lambda m: f'(pin "{next(nums)}"', head) + tail
    s = s.replace(inst, ni, 1)
s = drop_symbol(s, UFL)
open(ROOT, "w").write(s)
hk_path = f"{B}/symbols/hub_core.kicad_sym"
hk = drop_symbol(open(hk_path).read(), "U.FL-R-SMT-1")
open(hk_path, "w").write(hk)
note_old = "ANT_2G4 (pin 9) -> RF2 U.FL (SMT, Hirose U.FL-R-SMT-1, LCSC C88374)."
if note_old in s:
    open(ROOT, "w").write(s.replace(note_old, "ANT_2G4 (pin 9) -> RF2 MMCX (same part as RF1), both at the west board edge."))
print("RF2 ->", MMCX)
