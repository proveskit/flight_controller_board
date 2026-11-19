"""Inhibit gate bias from the battery OR the panel bus, so a lit panel can recharge a pack whose protector
has tripped on undervoltage (review finding P1).

Before: Dir_Chrg_In - R133 10k - RBF_IN - J30 - SW_COM - J8/J29/J15 - INH_ENx, drivers returning through PACK-.
PACK- reaches B- only through Q5, so after U31 opens Q5 (cell under 2.40 V) no gate can be biased and the
panel can never reach the charger.
After: D20 BAV70 (common cathode on RBF_IN) with R133 on the battery anode and R161 10k on the panel anode.
Panel bias returns PACK- -> Q3 body diode -> GND, which does not need Q5. Each resistor sits on the anode
side of its diode, so one shorted diode leaves 20k between panel and cells.
The source must be VSOLAR, ahead of the solar inhibits: VSOLAR_INH is dead until the gates are already
biased (inhibit_walk.py fails that variant on the undervoltage row).
LCSC codes go to inhibit_bias_lcsc.json, which update_projectdb.py reads once the board has the footprints.
Idempotent. Usage: inhibit_bias_or.py <board_dir>
"""
import json
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from sch import Sheet, fmt, label, new_uuid, unq, wire  # noqa: E402

B = sys.argv[1]
SHEET = f"{B}/battery_pack_v2.kicad_sch"
DIODE_LIB = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols/Diode.kicad_sym"
LCSC = {"D20": "C2501", "R161": "C25744"}   # Nexperia BAV70,215; Uniroyal 0402 10k 1% (same as R133)
Y, YB = 147.32, 152.4                       # anode row, RBF_IN row
DX, RX = 62.23, 86.36                       # D20 and R161 centres

sh = Sheet(SHEET)
if any(s.prop("Reference") == "D20" for s in sh.symbols()):
    print("already applied")
    sys.exit(0)


def lib_block(path, name):
    s = open(path).read()
    i = s.index(f'(symbol "{name}"\n')
    d = 0
    for j in range(i, len(s)):
        d += {"(": 1, ")": -1}.get(s[j], 0)
        if d == 0:
            return s[i:j + 1].strip().replace(f'(symbol "{name}"', f'(symbol "Diode:{name}"', 1)


def field(key, value, x, y, hide=False, ang=0):
    return (f'\t\t(property "{key}" "{value}"\n\t\t\t(at {fmt(x)} {fmt(y)} {ang})\n' + ("\t\t\t(hide yes)\n" if hide else "")
            + '\t\t\t(effects\n\t\t\t\t(font\n\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t)\n\t\t\t)\n\t\t)\n')


def part(lid, ref, value, fp, desc, x, y, rot, ref_at, val_at, pins):
    path = unq(sh.sym("R133").get("instances").get("project").get("path")[1])
    return (f'(symbol\n\t\t(lib_id "{lid}")\n\t\t(at {fmt(x)} {fmt(y)} {rot})\n\t\t(unit 1)\n\t\t(body_style 1)\n'
            '\t\t(exclude_from_sim no)\n\t\t(in_bom yes)\n\t\t(on_board yes)\n\t\t(in_pos_files yes)\n\t\t(dnp no)\n'
            f'\t\t(uuid "{new_uuid()}")\n'
            + field("Reference", ref, *ref_at, ang=rot) + field("Value", value, *val_at, ang=rot)
            + field("Footprint", fp, x, y, True)
            + field("Datasheet", "", x, y, True) + field("Description", desc, x, y, True)
            + "".join(f'\t\t(pin "{p}"\n\t\t\t(uuid "{new_uuid()}")\n\t\t)\n' for p in pins)
            + f'\t\t(instances\n\t\t\t(project "FC_V3.2_Hub_Core"\n\t\t\t\t(path "{path}"\n\t\t\t\t\t(reference "{ref}")\n'
            '\t\t\t\t\t(unit 1)\n\t\t\t\t)\n\t\t\t)\n\t\t)\n\t)')


def global_label(name, x, y):
    like = next(n for n in sh.items("global_label") if unq(n[1]) == "VSOLAR_INH")   # same shape, pointing right
    return label(name, x, y, 0, kind="global_label", shape=like.get("shape")[1])


ls = sh.root.get("lib_symbols")
if "Diode:BAV70" not in {unq(x[1]) for x in ls.all("symbol")}:
    sh.queue(ls.end - 1, ls.end - 1, "\t" + lib_block(DIODE_LIB, "BAV70") + "\n\t")

# R133 pin 2 leaves RBF_IN for D20 anode 1; the D20 cathode takes over the RBF_IN wire into J30
old = [n for n in sh.items("wire")
       if [(float(q[1]), float(q[2])) for q in n.get("pts").all("xy")] == [(54.61, YB), (68.58, YB)]]
tag = [n for n in sh.items("label") if unq(n[1]) == "RBF_IN"]
assert len(old) == 1 and len(tag) == 1, "R133 to J30 wire or its RBF_IN label is not where this script expects it"
sh.delete(old[0])
sh.delete(tag[0])

add = sh.append_top
add(part("Diode:BAV70", "D20", "BAV70", "Package_TO_SOT_SMD:SOT-23",
         "Dual switching diode, common cathode, 100 V, 500 nA at 80 V (Nexperia BAV70,215)",
         DX, Y, 0, (DX, Y - 5.08), (DX, Y - 3.175), "123"))
add(part("Device:R", "R161", "10k", "Resistor_SMD:R_0402_1005Metric", "1% 0402",
         RX, Y, 90, (RX, Y - 4.445), (RX, Y - 2.54), "12"))
add(wire(54.61, YB, DX - 7.62, Y)), add(label("BIAS_BAT", 54.61, YB - 1.27, 90))   # R133.2 -> anode 1
add(wire(DX, YB, 68.58, YB)), add(label("RBF_IN", DX + 0.3, YB, 0))               # cathode -> J30.1
add(wire(DX + 7.62, Y, RX - 3.81, Y)), add(label("BIAS_SOL", DX + 8.255, Y, 0))   # anode 2 -> R161
add(wire(RX + 3.81, Y, RX + 6.35, Y)), add(global_label("VSOLAR", RX + 6.35, Y))

note = next(n for n in sh.items("text") if unq(n[1]).startswith("U31 must be R5460N208AA"))
proof = "Proof: tools/inhibit_walk.py walks the netlist for every single open switch."
src = sh.src(note)
assert proof in src
sh.queue(note.start, note.end, src.replace(proof, (
    "Gate bias: D20 ORs the battery (Dir_Chrg_In, R133) and the panel bus (VSOLAR, R161) into RBF_IN.\\n"
    "A lit panel then closes the inhibits and recharges the pack after U31 has tripped on undervoltage:\\n"
    "panel bias returns PACK- -> Q3 body diode -> GND, charge returns through the Q5 body diode (R5460 p9).\\n"
    "The bias still passes J30 and each switch, so any one open switch blocks as before.\\n"
    "D20 must be a low-leakage switching diode (BAV70), not a Schottky. R133 and R161 stay on the anode side:\\n"
    "one shorted diode leaves 20k between panel and cells. INH_EN reaches 0.77 x (VSOLAR - 0.6 V): 16.5 V at 22 V,\\n"
    "inside the 20 V gate rating of Q3, Q41 and the 2N7002 drivers.\\n"
    "Proof: tools/inhibit_walk.py walks the netlist for every single open switch, with U31 normal and tripped.")))
sh.commit()

json.dump(LCSC, open(f"{B}/tools/inhibit_bias_lcsc.json", "w"), indent=1, sort_keys=True)
print("D20 + R161 drawn")
