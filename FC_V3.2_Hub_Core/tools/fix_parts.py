"""Variant E fix pass, parts: U6 TPS4H160B (JLC stock 0) -> TPS4H160A (C485918; same HTSSOP-28 pinout, its
extra pins 7-10 stay open here with DIAG_EN low), and the U5 PSRAM symbol LCSC field C18214056 (APS1604M, 2 MB)
-> C5333729 (APS6404L, 8 MB) to match project.db. Board footprint LCSC fields are synced to project.db by
build_board.py. Idempotent. Usage: fix_parts.py <board_dir>
"""
import re
import sys

B = sys.argv[1]
# sheet, ref, {property: new value}
EDITS = [("load_switches", "U6", {"Value": "TPS4H160AQPWPRQ1", "LCSC Part": "C485918"}),
         ("RP2350", "U5", {"LCSC Part": "C5333729"})]
for sheet, ref, props in EDITS:
    p = f"{B}/{sheet}.kicad_sch"
    s = open(p).read()
    i = s.index(f'(property "Reference" "{ref}"')
    st = s.rindex("(symbol\n", 0, i)
    en = s.index("(instances", st)
    seg = s[st:en]
    for k, v in props.items():
        seg = re.sub(rf'\(property "{re.escape(k)}" "[^"]*"', f'(property "{k}" "{v}"', seg, count=1)
    s = s[:st] + seg + s[en:]
    open(p, "w").write(s)
    print(ref, props)
