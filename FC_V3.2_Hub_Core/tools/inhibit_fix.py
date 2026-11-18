"""Variant E fix pass: three independent inhibits on both the battery and the solar path.

Before: battery = Q1+Q2 back to back (Q1 on J8, Q2 on J29) + Q3 low side (J15); Q2's body diode passes
discharge, so J29 alone did not inhibit. Solar = Q4 only, gated by Q9-Q11 in series (one FET).
After (each switch drives its own back-to-back pair, so one open switch blocks discharge AND charge):
  J8  (INH_EN1): Q1 + Q2   high side, VBATT_SENSE -Q1- INHIB_MID -Q2- INHIB_B   (Q7, Q8 drive the gates)
  J29 (INH_EN2): Q37 + Q38 high side, INHIB_B -Q37- INHIB_MID2 -Q38- VBUSP     (Q42, Q43 drive the gates)
  J15 (INH_EN3): Q41 + Q3  low side, PACK_LS -Q41- PACK- -Q3- GND, common source PACK-
  Solar: VSOLAR -Q4- SOL_M1 -Q39- SOL_M2 -Q40- VSOLAR_INH, one P-FET per switch (Q9, Q10, Q11 drive the
  gates separately). A P-FET with source toward the panel blocks panel-to-charger; its body diode only
  passes charger-to-panel, which cannot charge the cells, so single FETs suffice there.
J30 RBF stays in series with the common switch feed. Idempotent. Usage: inhibit_fix.py <board_dir>
"""
import glob
import re
import subprocess
import sys

T = __file__.rsplit("/", 1)[0]
sys.path.insert(0, T)
from sch import Sheet, fmt, label, lib_pins, new_uuid, parse, pin_out_dir, pin_world, unq, wire  # noqa: E402

B = sys.argv[1]
SHEET = f"{B}/battery_pack_v2.kicad_sch"
S3 = ("1", "2", "3")
D4 = ("5", "6", "7", "8")


def nets(**groups):
    out = {}
    for pins, net in groups.values():
        for p in pins:
            out[p] = net
    return out


# ref, clone_from, (x, y), {pin: net}
PARTS = [
    ("Q37", "Q1", (240, 262), nets(s=(S3, "INHIB_B"), g=(("4",), "HS3_G"), d=(D4, "INHIB_MID2"))),
    ("Q38", "Q1", (262, 262), nets(s=(S3, "VBUSP"), g=(("4",), "HS4_G"), d=(D4, "INHIB_MID2"))),
    ("R147", "R137", (282, 262), {"1": "INHIB_B", "2": "HS3_G"}),
    ("R148", "R137", (296, 262), {"1": "VBUSP", "2": "HS4_G"}),
    ("Q42", "Q7", (312, 262), {"1": "INH_EN2", "2": "PACK-", "3": "HS3_G"}),
    ("Q43", "Q7", (332, 262), {"1": "INH_EN2", "2": "PACK-", "3": "HS4_G"}),
    ("Q41", "Q3", (356, 262), nets(s=(S3, "PACK-"), g=(("4",), "INH_EN3"), d=(D4, "PACK_LS"))),
    ("Q39", "Q4", (240, 280), nets(s=(S3, "SOL_M1"), g=(("4",), "SOL_G2"), d=(D4, "SOL_M2"))),
    ("D17", "D16", (262, 280), {"1": "SOL_M1", "2": "SOL_G2"}),
    ("R149", "R139", (280, 280), {"1": "SOL_M1", "2": "SOL_G2"}),
    ("R151", "R140", (294, 280), {"1": "SOL_G2", "2": "SOL_PD2"}),
    ("Q40", "Q4", (316, 280), nets(s=(S3, "SOL_M2"), g=(("4",), "SOL_G3"), d=(D4, "VSOLAR_INH"))),
    ("D18", "D16", (338, 280), {"1": "SOL_M2", "2": "SOL_G3"}),
    ("R150", "R139", (356, 280), {"1": "SOL_M2", "2": "SOL_G3"}),
    ("R152", "R140", (370, 280), {"1": "SOL_G3", "2": "SOL_PD3"}),
]
# existing pins that move to another net (tools/repin.py trims the old run and adds stub + label)
REPIN = ["Q8.1=INH_EN1", "Q2.1=INHIB_B", "R138.1=INHIB_B", "Q6.1=PACK_LS", "R132.1=PACK_LS", "C84.2=PACK_LS",
         "Q4.5=SOL_M1", "Q9.2=PACK-", "Q10.2=PACK-", "Q10.3=SOL_PD2", "Q11.3=SOL_PD3"]
NOTE_SWAPS = [
    ("HIGH-SIDE INHIBITS Q1, Q2 (back to back)", "HIGH-SIDE INHIBITS: Q1+Q2 pair on J8, Q37+Q38 pair on J29"),
    ("LOW-SIDE INHIBIT Q3", "LOW-SIDE INHIBIT: Q41+Q3 pair on J15 (common source PACK-)"),
    ("SOLAR INHIBIT Q4 (on only when all three switches closed)", "SOLAR INHIBITS: Q4 on J8, Q39 on J29, Q40 on J15 (in series)"),
    ("INHIBITS: battery path = Q1 HS + Q2 HS + Q3 LS, each with its own switch (J8, J29, J15).\\n"
     "J30 RBF is in series with the common switch feed: RBF out = every inhibit off.\\n"
     "Q1/Q2 are back to back so neither body diode conducts: no discharge and no charge path when off.\\n"
     "Solar path: Q4 on only when J8, J29 and J15 are all closed (Q9-Q11 in series), and charger BAT sits\\n"
     "on VBUSP, behind Q1+Q2. USB VBUS (D15) can feed VBUSP for bench work; Q2 blocks it from the cells.\\n"
     "OPEN ITEM: solar-to-load path has one FET inhibit (Q4, gated by all three switches). UNP asks for three.",
     "INHIBITS (variant E fix): three independent inhibits, each a back-to-back FET pair on its own switch, so\\n"
     "any one open switch blocks both discharge and charge: J8 -> Q1+Q2 (high side), J29 -> Q37+Q38 (high side),\\n"
     "J15 -> Q41+Q3 (low side). J30 RBF is in series with the common switch feed: RBF out = every inhibit off.\\n"
     "Solar: VSOLAR -> Q4 (J8) -> Q39 (J29) -> Q40 (J15) -> VSOLAR_INH -> LT3652, three series P-FETs, source\\n"
     "toward the panel; body diodes only pass charger-to-panel. Charger BAT sits on VBUSP behind all battery\\n"
     "inhibits. USB VBUS (D15) can feed VBUSP for bench work; the J29 and J8 pairs block it from the cells.\\n"
     "Proof: tools/inhibit_walk.py walks the netlist for every single open switch."),
]


def add_parts(sh):
    globals_ = set()
    for f in glob.glob(f"{B}/*.kicad_sch"):
        globals_ |= {unq(n[1]) for n in Sheet(f).items("global_label")}
    have = {s.prop("Reference") for s in sh.symbols()}
    for ref, src, (x, y), pmap in PARTS:
        if ref in have:
            continue
        s = sh.sym(src)
        t = sh.src(s)
        ox, oy = float(s.get("at")[1]), float(s.get("at")[2])
        t = re.sub(r"\(at ([\d\.\-]+) ([\d\.\-]+)( [\d\.\-]+)?\)",
                   lambda m: f"(at {fmt(float(m.group(1)) - ox + x)} {fmt(float(m.group(2)) - oy + y)}{m.group(3) or ''})", t)
        t = re.sub(r'\(uuid "[^"]+"\)', lambda m: f'(uuid "{new_uuid()}")', t)
        t = t.replace(f'(property "Reference" "{src}"', f'(property "Reference" "{ref}"').replace(f'(reference "{src}")', f'(reference "{ref}")')
        sh.append_top(t)
        node = parse(t)
        lib = sh.lib_symbol(unq(node.get("lib_id")[1]))
        done = set()
        for num, name, px, py, ang, ln, et in lib_pins(lib):
            if num not in pmap:
                continue
            wx, wy = pin_world(node, px, py)
            if (round(wx, 3), round(wy, 3)) in done:
                continue  # stacked pins share one stub
            done.add((round(wx, 3), round(wy, 3)))
            dx, dy = pin_out_dir(node, ang)
            ex, ey = wx + dx * 2.54, wy + dy * 2.54
            sh.append_top(wire(wx, wy, ex, ey))
            net = pmap[num]
            a = {(1, 0): 0, (-1, 0): 180, (0, -1): 90, (0, 1): 270}[(round(dx), round(dy))]
            sh.append_top(label(net, ex, ey, a, kind="global_label" if net in globals_ else "label", shape="bidirectional"))
        print("added", ref)
    sh.commit()


txt = open(SHEET).read()
if '"Reference" "Q37"' in txt:
    print("already applied")
    sys.exit(0)
subprocess.run([sys.executable, f"{T}/repin.py", SHEET, *REPIN], check=True)
add_parts(Sheet(SHEET))
txt = open(SHEET).read()
for a, b in NOTE_SWAPS:
    assert a in txt, a[:50]
    txt = txt.replace(a, b)
open(SHEET, "w").write(txt)
print("inhibit fix applied")
