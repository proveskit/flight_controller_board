"""List wire clusters on a sheet that carry a given label name, with pins on each. Usage: clusters.py sheet NAME"""
import sys
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from sch import Sheet, at_of, lib_pins, pin_world, unq
sh = Sheet(sys.argv[1]); name = sys.argv[2]
R = lambda x, y: (round(x, 3), round(y, 3))
def on_seg(p, a, b):
    (x, y), (x1, y1), (x2, y2) = p, a, b
    return abs((x2-x1)*(y-y1)-(y2-y1)*(x-x1)) < 1e-6 and min(x1,x2)-1e-6 <= x <= max(x1,x2)+1e-6 and min(y1,y2)-1e-6 <= y <= max(y1,y2)+1e-6
wires = [tuple(R(float(p[1]), float(p[2])) for p in w.get("pts").all("xy")) for w in sh.items("wire")]
pins = {}
for s in sh.symbols():
    lib = sh.lib_symbol(unq(s.get("lib_id")[1])); unit = int(s.get("unit")[1]) if s.get("unit") else 1
    for num, nm, px, py, a, ln, et in lib_pins(lib, unit):
        pins.setdefault(R(*pin_world(s, px, py)), []).append(f'{s.prop("Reference")}.{num}')
labs = []
for k in ("label", "global_label", "hierarchical_label"):
    for n in sh.items(k):
        x, y, _ = at_of(n); labs.append((k, unq(n[1]), R(x, y)))
for k, nm, p in labs:
    if nm != name: continue
    pts, ws = {p}, set(); ch = True
    while ch:
        ch = False
        for i, (a, b) in enumerate(wires):
            if i in ws: continue
            if any(q in (a, b) or on_seg(q, a, b) for q in pts) or any(on_seg(e, *wires[j]) for e in (a, b) for j in ws):
                ws.add(i); pts |= {a, b}; ch = True
    print(k, nm, p, "pins:", sorted(x for q in pts for x in pins.get(q, [])), "labels:", sorted({l[1] for l in labs if l[2] in pts or any(on_seg(l[2], *wires[j]) for j in ws)}))
