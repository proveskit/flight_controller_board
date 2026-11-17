"""Replayable V3.2 edits to eps_side.kicad_sch (run on the Rev3-derived sheet with U9 already removed).

1. Delete the DF11 inhibit family (J7 J10 J20 J19), the J14 pack harness, and the Pico-Lock
   inhibit connectors J8 J29 J30 J15 (they move to the battery_pack_v2 sheet).
2. Cut the LT3652 output node (BAT, D12, R71, R75, C42) off VBATT_SENSE and put it on VBUSP.
3. Make VBATT_SENSE global; rename the U8/R108 VSOLAR label to VSOLAR_INH (solar inhibit output).
4. Prune wires left with a dangling end, repeatedly.
Usage: edit_eps.py <board_dir>
"""
import subprocess
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from sch import Sheet, at_of, label, lib_pins, pin_world, text_note, unq, wire

TOOLS = __file__.rsplit("/", 1)[0]
path = f"{sys.argv[1]}/eps_side.kicad_sch"
subprocess.run([sys.executable, f"{TOOLS}/delete_parts.py", path,
                "J7", "J10", "J20", "J19", "J14", "J8", "J29", "J30", "J15"], check=True)

sh = Sheet(path)
cut = {((162.56, 86.36), (165.1, 86.36)), ((148.59, 99.06), (165.1, 99.06))}
for w in sh.items("wire"):
    a, b = [(float(p[1]), float(p[2])) for p in w.get("pts").all("xy")]
    if (a, b) in cut:
        sh.delete(w)
for j in sh.items("junction"):
    x, y, _ = at_of(j)
    if abs(x - 165.1) < .01 and (abs(y - 86.36) < .01 or abs(y - 99.06) < .01):
        sh.delete(j)
sh.append_top(wire(162.56, 86.36, 162.56, 83.82))
sh.append_top(label("VBUSP", 162.56, 83.82, 90, kind="global_label", shape="bidirectional"))
sh.append_top(wire(148.59, 99.06, 153.67, 99.06))
sh.append_top(label("VBUSP", 153.67, 99.06, 0, kind="global_label", shape="bidirectional"))
sh.append_top(text_note(
    "V3.2: LT3652 BAT (IC6.9), sense resistor R75, VFB divider top R71, boost diode D12\n"
    "and C42 sit on VBUSP, behind both high-side inhibits (battery_pack_v2 sheet).\n"
    "VFB reads VBUSP: float-voltage error = inhibit FETs + shunt drop (~40 mV at 1 A).\n"
    "U8/R108 now measure VSOLAR_INH, the output of the solar inhibit Q4.", 100, 40))
for n in sh.items("label"):
    if unq(n[1]) in ("VBATT_SENSE",):
        sh.queue(n.start, n.end, sh.src(n).replace('(label "VBATT_SENSE"',
                 '(global_label "VBATT_SENSE"\n\t\t(shape bidirectional)', 1))
    if unq(n[1]) in ("B-", "INHIB_1", "INHIB_2", "IN_RBF"):
        sh.delete(n)
for n in sh.items("global_label"):
    x, y, _ = at_of(n)
    if unq(n[1]) == "VSOLAR" and abs(x - 27.94) < .01 and abs(y - 63.5) < .01:
        sh.queue(n.start, n.end, sh.src(n).replace('"VSOLAR"', '"VSOLAR_INH"', 1))
sh.commit()

R = lambda x, y: (round(x, 3), round(y, 3))


def on_seg(p, a, b):
    (x, y), (x1, y1), (x2, y2) = p, a, b
    return (abs((x2 - x1) * (y - y1) - (y2 - y1) * (x - x1)) < 1e-6 and min(x1, x2) - 1e-6 <= x <= max(x1, x2) + 1e-6
            and min(y1, y2) - 1e-6 <= y <= max(y1, y2) + 1e-6)


pruned = 0
while True:
    sh = Sheet(path)
    anchors = set()
    for s in sh.symbols():
        lib = sh.lib_symbol(unq(s.get("lib_id")[1]))
        unit = int(s.get("unit")[1]) if s.get("unit") else 1
        for p in lib_pins(lib, unit):
            anchors.add(R(*pin_world(s, p[2], p[3])))
    for k in ("label", "global_label", "hierarchical_label", "no_connect"):
        for n in sh.items(k):
            anchors.add(R(*at_of(n)[:2]))
    for n in sh.items("sheet"):
        for p in n.all("pin"):
            anchors.add(R(*at_of(p)[:2]))
    ws = [(w, *[R(float(p[1]), float(p[2])) for p in w.get("pts").all("xy")]) for w in sh.items("wire")]
    dead, shorten = [w for (w, a, b) in ws if a == b], []
    ws = [x for x in ws if x[1] != x[2]]
    for i, (w, a, b) in enumerate(ws):
        for e, other in ((a, b), (b, a)):
            if e in anchors:
                continue
            if any(j != i and (e in (o[1], o[2]) or on_seg(e, o[1], o[2])) for j, o in enumerate(ws)):
                continue
            inner = [q for q in anchors if q != e and on_seg(q, a, b)]
            inner += [q for j, o in enumerate(ws) if j != i for q in (o[1], o[2]) if q != e and on_seg(q, a, b)]
            if not inner:
                dead.append(w)
            else:
                q = min(inner, key=lambda q: abs(q[0] - e[0]) + abs(q[1] - e[1]))
                if q != other:
                    shorten.append((w, other, q))
                else:
                    dead.append(w)
            break
    juncs = []
    if not dead and not shorten:
        for j in sh.items("junction"):
            p = R(*at_of(j)[:2])
            n = sum(1 for (_, a, b) in ws if p in (a, b)) + sum(1 for (_, a, b) in ws if p not in (a, b) and on_seg(p, a, b)) * 2
            if n + (1 if p in anchors else 0) < 3:
                juncs.append(j)
    if not dead and not juncs and not shorten:
        break
    for w in dead + juncs:
        sh.delete(w)
    for w, keep, q in shorten:
        if w in dead:
            continue
        sh.queue(w.start, w.end, wire(*keep, *q))
    pruned += len(dead) + len(juncs)
    sh.commit()
print("pruned", pruned)
