"""Output clamp diodes on the four e-fuse outputs that drive off-board loads, on load_switches.kicad_sch:
  D22  DEPLOY1 (U46 FIRE1)      D23  DEPLOY2 (U47 FIRE2)      D24  Heater Output (U48)      D25  PAYLOAD_BATT (U49)
and the PAYLOAD_BATT output capacitor C136 raised from 220 nF to 1 uF (CAPS; stage 5 review 2, X6: TI SLVSFC9C 8.3.1
p60-61 and 8.4.1 p63 ask for 1 uF or more and a Schottky at the TPS25947's OUT). The script adds any part of PARTS
that is not on the sheet yet and brings the two sheet notes to the text below.
Each diode is a DSK24 Schottky (Hongjiacheng, SOD-123FL, 40 V 2 A, JLC C22466352), cathode on the output, anode on GND,
fitted. TI SLVSE57C 10.1 p33 and 11.1 p34: a Schottky across the output absorbs the negative spike the load
inductance makes when the e-fuse opens, and it must sit close to the OUT pins.
The script also writes the footprint footprints.pretty/D_SOD-123FL_DSK24.kicad_mod (KiCad's Diode_SMD:D_SOD-123F
with the pads 1.5 mm high instead of 1.1: the DSK24 datasheet's suggested pad layout asks J >= 1.00, K <= 1.90,
M >= 1.50 mm, and the lead is up to 1.10 mm wide; courtyard 2.1 mm across instead of 2.3: the body is 1.90 mm at most,
0.1 mm excess each side, which is what lets the diode stand between the heater's output capacitor and the MCU) and
the rows of jlcpcb/project.db. Idempotent: a part that is on the sheet already is left alone.
Usage: add_output_clamps.py <board_dir>"""
import glob
import re
import sqlite3
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from sch import Sheet, fmt, label, lib_pins, new_uuid, parse, pin_out_dir, pin_world, text_note, unq, wire  # noqa: E402

B = sys.argv[1]
F = f"{B}/load_switches.kicad_sch"
KLIB = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints/Diode_SMD.pretty/D_SOD-123F.kicad_mod"
FP_NAME = "D_SOD-123FL_DSK24"
LCSC, STOCK = "C22466352", 2423207      # stock as read from the JLC parts API on 2026-11-22
DATASHEET = "https://datasheet.lcsc.com/datasheet/pdf/9bfcfb61be82dd0a0795b8336c9e8faf.pdf?productCode=C22466352"
# ref, net on the cathode, (x, y) on the sheet: 10.16 mm right of that channel's output capacitor
PARTS = [("D22", "DEPLOY1", (256.54, 175.26)), ("D23", "DEPLOY2", (388.62, 175.26)), ("D24", "Heater Output", (520.7, 114.3)), ("D25", "PAYLOAD_BATT", (520.7, 175.26))]
# capacitors changed: ref -> (old value, new value, project.db footprint, LCSC, stock as read from the JLC parts API 2026-11-22).
# C52923: Samsung CL05A105KA5NQNC, 1 uF 25 V X5R +-10 % 0402, JLC Basic, already six times on this board
CAPS = {"C136": ("220nF", "1uF", "C_0402_1005Metric", "C52923", 9141262)}
FIELDS = {"Value": "DSK24", "Footprint": f"FC_DEV_BOARD:{FP_NAME}", "Datasheet": DATASHEET, "Flight": "DSK24",
          "Manufacturer_Name": "Hongjiacheng", "Manufacturer_Part_Number": "DSK24", "Proto": "DSK24"}
NOTE = (
    "OUTPUT CLAMP DIODES (required, fitted): D22 on DEPLOY1, D23 on DEPLOY2, D24 on Heater Output (D25 on PAYLOAD_BATT:\n"
    "see the note below). DSK24 Schottky,\n"
    "SOD-123FL, 40 V 2 A, 0.55 V at 2 A, JLC C22466352. Cathode on the e-fuse output, anode on GND.\n"
    "Why: the burn wires and the heater hang on harness inductance. When a TPS259570 opens under load (current limit,\n"
    "short circuit, thermal shutdown, EN low) that inductance pulls OUT below ground. OUT may go to -0.3 V, or -1.2 V\n"
    "for under 1 us (SLVSE57C 7.1 p5). TI SLVSE57C 10.1 Transient Protection p33, Figure 67: \"Use a Schottky diode\n"
    "across the output to absorb negative spikes.\" 11.1 Layout Guidelines p34: the diode \"must be physically close to\n"
    "the OUT pins\", on short traces; Figure 68 p35 draws it at OUT.\n"
    "Layout: inside the e-fuse reference layout, under the capacitors' ground strap. Cathode on the south end of the\n"
    "OUT exit via row, anode straight into the strap at the input capacitor's ground pad, two GND vias between the\n"
    "diode's pads (tools/recipes.py efuse(clamp=); tools/clamp_loop.py measures the loop on the board).\n"
    "ARM (U45) has no diode: ARM_RAIL ends on the board at the FIRE1 / FIRE2 inputs, under 10 mm of copper away.\n"
    "Leakage: a diode's reverse leakage flows only while its e-fuse output is on. At 8.4 V and 85 C it is about\n"
    "0.8 mA typical. This is a curve reading: Hongjiacheng DSK22 THRU DSK220 datasheet Rev 2.0, Fig.4 Typical Reverse\n"
    "Characteristics, at 21 % of rated voltage, 0.0065 mA on the 25 C curve and 2.8 mA on the 100 C curve, taken\n"
    "between them on the log scale (the figure has no 85 C curve). Table limits at 40 V: 0.2 mA at 25 C, 20 mA at 100 C.")


NOTE_PAYBATT = (
    "PAYLOAD_BATT OUTPUT (U49 TPS259470A): C136 is 1 uF 25 V X5R 0402 (JLC C52923); it was 220 nF (layout review 2 of\n"
    "stage 5, finding X6). D25 (DSK24 Schottky, as D22 to D24) clamps OUT to GND: cathode on PAYLOAD_BATT, anode on GND, fitted.\n"
    "Why: TI SLVSFC9C 8.3.1 Transient Protection p60-61: when the device interrupts the current, the output inductance\n"
    "makes a negative spike on OUT. \"Connect a Schottky diode from the OUT pin ground to absorb negative spikes.\"\n"
    "\"Connect a low ESR capacitor larger than 1uF at the OUT pin very close to the device.\" 8.4.1 Layout Guidelines p63:\n"
    "a protection Schottky and \"a ceramic decoupling capacitor of 1uF or greater between OUT and GND\", \"physically close\n"
    "to the OUT pins\". OUT may go to -0.3 V, or -0.8 V for under 1 us (6.1 Absolute Maximum Ratings p7).\n"
    "Layout: D25 stands inside U49's reference layout, south of C136, cathode under the OUT copper, anode on the\n"
    "capacitor's ground with two GND vias of its own (tools/recipes.py efuse_rpw(clamp=); tools/clamp_loop.py measures it).\n"
    "Start-up: the dVdt pin is open, so the output rises at 12.1 V/ms (2.7 V in) to 28.1 V/ms (12 V in) (6.7 p11), about\n"
    "22 V/ms at 8.4 V. Inrush = slew rate x capacitance (7.3.5.1 equation 3, p29): C136 alone draws 22 to 28 mA. The\n"
    "current limit is 1.8 A minimum with RILM 1.65k (6.5 p9); a payload's input capacitance reaches it at about 64 uF\n"
    "(28.1 V/ms). Above that the output starts up in current limit: fit a dVdt capacitor (equation 4, p30:\n"
    "C pF = 2000 / slew rate in V/ms) before a payload with more input capacitance is connected.")


def footprint():
    """KiCad's D_SOD-123F with the pad height the DSK24 datasheet asks for."""
    t = open(KLIB).read()
    assert t.count("(size 1.1 1.1)") == 2, "KiCad's D_SOD-123F pads are not 1.1 x 1.1 mm any more"
    assert t.count("1.15)") == 8, "KiCad's D_SOD-123F courtyard is not +-1.15 mm any more"
    t = t.replace("-1.15)", "-1.05)").replace(" 1.15)", " 1.05)")
    t = t.replace("(size 1.1 1.1)", "(size 1.1 1.5)").replace('(footprint "D_SOD-123F"', f'(footprint "{FP_NAME}"', 1)
    t = t.replace('(descr "D_SOD-123F")', '(descr "SOD-123FL for Hongjiacheng DSK24 (C22466352): KiCad D_SOD-123F with pads 1.1 x 1.5 mm '
                  '(datasheet Rev 2.0 p3 suggested pad layout: J >= 1.00, K <= 1.90, M >= 1.50 mm), courtyard 4.4 x 2.1 mm")', 1)
    path = f"{B}/footprints.pretty/{FP_NAME}.kicad_mod"
    try:
        same = open(path).read() == t
    except FileNotFoundError:
        same = False
    if not same:
        open(path, "w").write(t)
        print("wrote", path)


def project_db():
    db = sqlite3.connect(f"{B}/jlcpcb/project.db")
    rows = [(ref, FIELDS["Value"], FP_NAME, LCSC, STOCK, 0, 0) for ref, _, _ in PARTS]
    rows += [(ref, new, fp, lcsc, stock, 0, 0) for ref, (_, new, fp, lcsc, stock) in CAPS.items()]
    for row in rows:
        if db.execute("select * from part_info where reference=?", (row[0],)).fetchone() != row:
            db.execute("insert or replace into part_info values (?,?,?,?,?,?,?)", row)
            print("project.db row", row[0])
    db.commit()


def schematic():
    s = open(F).read()
    for note in (NOTE, NOTE_PAYBATT):      # a note whose text changed is rewritten in place
        esc = lambda b: b.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
        head = '(text "' + esc(note.split(":")[0])
        if head in s and '(text "' + esc(note) + '"' not in s:
            i = s.index(head)
            j = s.index('"\n\t\t(exclude_from_sim', i)
            s = s[:i] + '(text "' + esc(note) + s[j:]
            open(F, "w").write(s)
            print("rewrote note", note.split(":")[0])
    todo = [p for p in PARTS if f'(property "Reference" "{p[0]}"' not in s]
    refs = set()
    for f in glob.glob(f"{B}/*.kicad_sch"):
        refs |= set(re.findall(r'\(property "Reference" "([^"]+)"', open(f).read()))
    assert not refs & {p[0] for p in todo}, "a clamp diode reference is taken on another sheet"
    eps = Sheet(f"{B}/eps_side.kicad_sch")
    sh = Sheet(F)
    for ref, (old, new, _, _, _) in CAPS.items():
        node = sh.sym(ref)
        t = sh.src(node)
        if f'(property "Value" "{new}"' not in t:
            assert t.count(f'(property "Value" "{old}"') == 1, f"{ref} is not {old}"
            sh.queue(node.start, node.end, t.replace(f'(property "Value" "{old}"', f'(property "Value" "{new}"'))
            sh.commit()
            print("changed", ref, old, "->", new)
    if not todo and "PAYLOAD_BATT OUTPUT (U49" in s:
        print("schematic: already applied")
        return
    # the sheet has no diode symbol yet: bring the library symbol over from eps_side
    lib = sh.root.get("lib_symbols")
    if not any(unq(x[1]) == "Device:D_Schottky" for x in lib.all("symbol")):
        sh.queue(lib.end - 1, lib.end - 1, "\t" + eps.src(eps.lib_symbol("Device:D_Schottky")) + "\n\t")
        sh.commit()
    path = re.search(r'\(path "([^"]+)"', sh.src(sh.sym("C134"))).group(1)
    globals_ = {unq(n[1]) for n in sh.items("global_label")}
    src = eps.sym("D15")
    ox, oy = float(src.get("at")[1]), float(src.get("at")[2])
    pwr = 0
    for ref, net, (x, y) in todo:
        t = eps.src(src)
        t = re.sub(r"\(at ([\d\.\-]+) ([\d\.\-]+)( [\d\.\-]+)?\)",
                   lambda m: f"(at {fmt(float(m.group(1)) - ox + x)} {fmt(float(m.group(2)) - oy + y)}{m.group(3) or ''})", t)
        t = t.replace(f"(at {fmt(x)} {fmt(y)} 90)", f"(at {fmt(x)} {fmt(y)} 270)", 1)     # cathode up, anode down
        t = re.sub(r'\(uuid "[^"]+"\)', lambda m: f'(uuid "{new_uuid()}")', t)
        t = t.replace('(property "Reference" "D15"', f'(property "Reference" "{ref}"').replace('(reference "D15")', f'(reference "{ref}")')
        for key, value in FIELDS.items():
            t, n = re.subn(rf'\(property "{key}" "[^"]*"', f'(property "{key}" "{value}"', t, count=1)
            assert n == 1, key
        t, n = re.subn(r'\t\t\(property "DNI" "DNI".*?\n\t\t\)\n', "", t, count=1, flags=re.S)     # D15's leftover field: these are fitted
        assert n == 1 and "(dnp no)" in t
        t, n = re.subn(r'\(path "[^"]+"', f'(path "{path}"', t, count=1)
        assert n == 1
        sh.append_top(t)
        node = parse(t)
        for num, name, px, py, ang, ln, et in lib_pins(eps.lib_symbol("Device:D_Schottky")):
            wx, wy = pin_world(node, px, py)
            dx, dy = pin_out_dir(node, ang)
            ex, ey = wx + dx * 2.54, wy + dy * 2.54
            sh.append_top(wire(wx, wy, ex, ey))
            if name == "A":
                g = next(q for q in sh.symbols() if unq(q.get("lib_id")[1]) == "power:GND")
                gt = sh.src(g)
                gx, gy = float(g.get("at")[1]), float(g.get("at")[2])
                gt = re.sub(r"\(at ([\d\.\-]+) ([\d\.\-]+)( [\d\.\-]+)?\)",
                            lambda m: f"(at {fmt(float(m.group(1)) - gx + ex)} {fmt(float(m.group(2)) - gy + ey)}{m.group(3) or ''})", gt)
                gt = re.sub(r'\(uuid "[^"]+"\)', lambda m: f'(uuid "{new_uuid()}")', gt)
                while f"#PWR{pwr:04d}" in refs:
                    pwr += 1
                refs.add(f"#PWR{pwr:04d}")
                gt = gt.replace(f'"{g.prop("Reference")}"', f'"#PWR{pwr:04d}"')
                sh.append_top(gt)
            else:
                a = {(1, 0): 0, (-1, 0): 180, (0, -1): 90, (0, 1): 270}[(round(dx), round(dy))]
                sh.append_top(label(net, ex, ey, a, kind="global_label" if net in globals_ else "label", shape="passive"))
        print("added", ref)
    if "OUTPUT CLAMP DIODES (required, fitted)" not in s:
        sh.append_top(text_note(NOTE, 320.04, 228.6))
    if "PAYLOAD_BATT OUTPUT (U49" not in s:
        sh.append_top(text_note(NOTE_PAYBATT, 320.04, 292.1))
    sh.commit()


footprint()
schematic()
project_db()
