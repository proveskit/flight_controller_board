"""Add parts to an existing sheet by cloning another symbol's lib_id, with stub + label per pin.

Usage: add_parts.py <board_dir>   (the PARTS list below is the spec)
Rerunnable: refs that already exist are skipped.
"""
import glob
import re
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from sch import Sheet, fmt, label, lib_pins, new_uuid, parse, pin_out_dir, pin_world, text_note, unq, wire

B = sys.argv[1]
FACE_FP = "FC_DEV_BOARD:FaceEdge_6P_SpringPin_or_RA2mm"
# sheet, ref, clone_from, value, footprint, (x, y), {pin: net}
PARTS = [
    ("eps_side.kicad_sch", "J40", "J6", "FACE0_BLINDMATE", FACE_FP, (280, 150),
     {"1": "VSOLAR", "2": "VSOLAR", "3": "GND", "4": "F0_PWR", "5": "F0_SCL", "6": "F0_SDA"}),
    ("eps_side.kicad_sch", "J41", "J6", "FACE1_BLINDMATE", FACE_FP, (280, 175),
     {"1": "VSOLAR", "2": "VSOLAR", "3": "GND", "4": "F1_PWR", "5": "F1_SCL", "6": "F1_SDA"}),
    ("eps_side.kicad_sch", "J42", "J6", "FACE2_BLINDMATE", FACE_FP, (280, 200),
     {"1": "VSOLAR", "2": "VSOLAR", "3": "GND", "4": "F2_PWR", "5": "F2_SCL", "6": "F2_SDA"}),
    ("eps_side.kicad_sch", "J43", "J6", "FACE3_BLINDMATE", FACE_FP, (280, 225),
     {"1": "VSOLAR", "2": "VSOLAR", "3": "GND", "4": "F3_PWR", "5": "F3_SCL", "6": "F3_SDA"}),
    ("FC_V3.2_Hub_Core.kicad_sch", "H3", "H1", None, None, (60, 250), {}),
    ("FC_V3.2_Hub_Core.kicad_sch", "H4", "H1", None, None, (75, 250), {}),
]
NOTES = {"eps_side.kicad_sch": (
    "V3.2 BLIND-MATE FACE CONNECTORS J40-J43 (XY faces F0-F3), in parallel with the Pico-Lock\n"
    "fallback J6/J9/J11/J13. Footprint carries both a 2.54 mm right-angle spring-pin row\n"
    "(Mill-Max 810-22-006 class) and a 2.0 mm right-angle socket row: populate one.\n"
    "Pad geometry is APPROXIMATE until the chosen part's drawing is checked.", 255, 135)}

globals_ = set()
for f in glob.glob(f"{B}/*.kicad_sch"):
    globals_ |= {unq(n[1]) for n in Sheet(f).items("global_label")}

for sheet in sorted({p[0] for p in PARTS}):
    sh = Sheet(f"{B}/{sheet}")
    have = {s.prop("Reference") for s in sh.symbols()}
    for _, ref, src, value, fp, (x, y), nets in [p for p in PARTS if p[0] == sheet]:
        if ref in have:
            continue
        s = sh.sym(src)
        t = sh.src(s)
        ox, oy = float(s.get("at")[1]), float(s.get("at")[2])
        import re
        t = re.sub(r"\(at ([\d\.\-]+) ([\d\.\-]+)( [\d\.\-]+)?\)",
                   lambda m: f"(at {fmt(float(m.group(1)) - ox + x)} {fmt(float(m.group(2)) - oy + y)}{m.group(3) or ''})", t)
        t = re.sub(r'\(uuid "[^"]+"\)', lambda m: f'(uuid "{new_uuid()}")', t)
        t = t.replace(f'(property "Reference" "{src}"', f'(property "Reference" "{ref}"').replace(f'(reference "{src}")', f'(reference "{ref}")')
        if value:
            t = re.sub(r'\(property "Value" "[^"]*"', f'(property "Value" "{value}"', t, count=1)
        if fp:
            t = re.sub(r'\(property "Footprint" "[^"]*"', f'(property "Footprint" "{fp}"', t, count=1)
        sh.append_top(t)
        node = parse(t)
        lib = sh.lib_symbol(unq(node.get("lib_id")[1]))
        for num, name, px, py, ang, ln, et in lib_pins(lib):
            if num not in nets:
                continue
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
                gref = g.prop("Reference")
                nref = f"#PWR07{ref[1:]}"
                gt = gt.replace(f'"{gref}"', f'"{nref}"')
                sh.append_top(gt)
            else:
                sh.append_top(label(net, ex, ey, a, kind="global_label" if net in globals_ else "label", shape="bidirectional"))
        print("added", ref, "on", sheet)
    if sheet in NOTES and not any("BLIND-MATE" in unq(n[1]) for n in sh.items("text")):
        body, nx, ny = NOTES[sheet]
        sh.append_top(text_note(body, nx, ny))
    sh.commit()
