"""Move symbol pins to another net: trim the wire run hanging off each pin, then add a stub + label.

Usage: repin.py sheet.kicad_sch REF.PIN=NET[:global] [...]
Trimming walks from the pin along single wires and stops at a branch, junction, label or pin,
so the trunk that still serves other pins stays. The new stub is checked not to land on wiring.
"""
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from sch import Sheet, at_of, label, lib_pins, pin_out_dir, pin_world, unq, wire

sh = Sheet(sys.argv[1])
R = lambda x, y: (round(x, 3), round(y, 3))


def on_seg(p, a, b):
    (x, y), (x1, y1), (x2, y2) = p, a, b
    return (abs((x2 - x1) * (y - y1) - (y2 - y1) * (x - x1)) < 1e-6 and min(x1, x2) - 1e-6 <= x <= max(x1, x2) + 1e-6
            and min(y1, y2) - 1e-6 <= y <= max(y1, y2) + 1e-6)


wires = [(w, *[R(float(p[1]), float(p[2])) for p in w.get("pts").all("xy")]) for w in sh.items("wire")]
pinpts = {}
for s in sh.symbols():
    lib = sh.lib_symbol(unq(s.get("lib_id")[1]))
    unit = int(s.get("unit")[1]) if s.get("unit") else 1
    for num, nm, px, py, a, ln, et in lib_pins(lib, unit):
        pinpts.setdefault(R(*pin_world(s, px, py)), []).append((s.prop("Reference"), num))
marks = {}
for k in ("label", "global_label", "hierarchical_label", "junction"):
    for n in sh.items(k):
        x, y, _ = at_of(n)
        marks.setdefault(R(x, y), []).append(n)

removed = set()
out = []
for arg in sys.argv[2:]:
    pinref, net = arg.split("=")
    kind = "global_label" if net.endswith(":global") else "label"
    net = net.split(":")[0]
    ref, num = pinref.split(".")
    s = sh.sym(ref)
    lib = sh.lib_symbol(unq(s.get("lib_id")[1]))
    pin = [p for p in lib_pins(lib) if p[0] == num][0]
    p0 = R(*pin_world(s, pin[2], pin[3]))
    tip = p0
    while True:
        live = [i for i, w in enumerate(wires) if i not in removed]
        hits = [i for i in live if tip in (wires[i][1], wires[i][2])]
        tees = [i for i in live if i not in hits and on_seg(tip, wires[i][1], wires[i][2])]
        others_here = [x for x in pinpts.get(tip, []) if x != (ref, num)]
        if tip != p0 and (others_here or marks.get(tip) or tees or len(hits) != 1):
            break
        if tip == p0 and (len(hits) != 1 or tees):
            if not hits and not tees:
                break
            raise SystemExit(f"{pinref}: pin sits on a branch, edit by hand")
        i = hits[0]
        removed.add(i)
        tip = wires[i][2] if wires[i][1] == tip else wires[i][1]
    if tip == p0:  # label sitting directly on the pin: it is the pin's old net, drop it
        for m in marks.get(p0, []):
            if m.head in ("label", "global_label", "hierarchical_label"):
                sh.delete(m)
                print(f"  dropped label {unq(m[1])} on the pin")
    if tip != p0:  # a label left alone at the trimmed tip only served this pin: drop it
        live_w = [i for i in range(len(wires)) if i not in removed and (tip in (wires[i][1], wires[i][2]) or on_seg(tip, wires[i][1], wires[i][2]))]
        if not live_w and not [x for x in pinpts.get(tip, []) if x != (ref, num)]:
            for m in marks.get(tip, []):
                if m.head in ("label", "global_label", "hierarchical_label"):
                    sh.delete(m)
                    print(f"  dropped label {unq(m[1])} at {tip}")
    dx, dy = pin_out_dir(s, pin[4])
    live = [wires[i] for i in range(len(wires)) if i not in removed]
    for ln in (2.54, 1.27, 0):
        e = R(p0[0] + dx * ln, p0[1] + dy * ln)
        clash = any(on_seg(e, w[1], w[2]) for w in live) or (ln and e in pinpts)
        if not clash:
            break
    if ln:
        out.append(wire(*p0, *e))
    ang = {(1, 0): 0, (-1, 0): 180, (0, -1): 90, (0, 1): 270}[(round(dx), round(dy))]
    out.append(label(net, e[0], e[1], ang, kind=kind, shape="bidirectional"))
    print(f"{pinref} -> {net} ({kind}), trimmed to {tip}, stub {ln} mm")

for i in removed:
    sh.delete(wires[i][0])
for t in out:
    sh.append_top(t)
sh.commit()
