"""Inhibit gate clamp (Michael, 2026-11-19): with the panel feeding the gate bias (D20/R161), INH_EN would reach
0.77 x (VSOLAR - 0.6 V) = 16.5 V at a 22 V panel and about 20 V at the SMAJ22A clamp level, at the 20 V gate
rating of Q3/Q41 (AON7400A) and the 2N7002 drivers. D21 BZT52C12 (C173429, the part D16-D18 already use) from
SW_COM to PACK- holds every inhibit gate near 12 V; at 22 V the zener carries (22 - 0.6 - 12) / 10k = 0.94 mA.
It sits after J30, so with the RBF out it sees no bias; on battery bias (8.4 V max) it never conducts.
Idempotent. Usage: gate_clamp.py <board_dir>
"""
import re
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from sch import Sheet, fmt, label, new_uuid, unq, wire  # noqa: E402

B = sys.argv[1]
sh = Sheet(f"{B}/battery_pack_v2.kicad_sch")
if any(s.prop("Reference") == "D21" for s in sh.symbols()):
    print("already applied")
    sys.exit(0)
X, Y = 55.88, 170.18          # rot 270 like D16: cathode at Y - 3.81, anode at Y + 3.81
src = sh.sym("D16")
t = sh.src(src)
ox, oy = float(src.get("at")[1]), float(src.get("at")[2])
t = re.sub(r"\(at ([\d\.\-]+) ([\d\.\-]+)( [\d\.\-]+)?\)",
           lambda m: f"(at {fmt(float(m.group(1)) - ox + X)} {fmt(float(m.group(2)) - oy + Y)}{m.group(3) or ''})", t)
t = re.sub(r'\(uuid "[^"]+"\)', lambda m: f'(uuid "{new_uuid()}")', t)
t = t.replace('(property "Reference" "D16"', '(property "Reference" "D21"').replace('(reference "D16")', '(reference "D21")')
sh.append_top(t)
k, a = (X, Y - 3.81), (X, Y + 3.81)
sh.append_top(wire(k[0], k[1], k[0], k[1] - 2.54))
sh.append_top(label("SW_COM", k[0], k[1] - 2.54, 90))
sh.append_top(wire(a[0], a[1], a[0], a[1] + 2.54))
sh.append_top(label("PACK-", a[0], a[1] + 2.54, 270))
note = next(n for n in sh.items("text") if "Gate bias: D20 ORs" in unq(n[1]))
s = sh.src(note)
old = "inside the 20 V gate rating of Q3, Q41 and the 2N7002 drivers.\\n"
assert old in s
sh.queue(note.start, note.end, s.replace(old, (
    "at the 20 V gate rating of Q3, Q41 (AON7400A) and the 2N7002 drivers, so D21 (BZT52C12, SW_COM to PACK-)\\n"
    "clamps every inhibit gate near 12 V: 0.94 mA at a 22 V panel, off on battery bias. Requirement: no inhibit\\n"
    "gate may exceed 15 V for any panel voltage up to the 24.4 V TVS breakdown.\\n")))
sh.commit()
import json  # noqa: E402
j = f"{B}/tools/inhibit_bias_lcsc.json"
m = json.load(open(j))
m["D21"] = "C173429"
json.dump(m, open(j, "w"), indent=1, sort_keys=True)
print("D21 gate clamp drawn")
