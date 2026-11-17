"""Delete named labels on a sheet, then prune wires left with a dangling end (shortening segments that still
carry a branch). Usage: prune.py sheet.kicad_sch [LABEL ...]"""
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from sch import Sheet, at_of, lib_pins, pin_world, unq, wire

path = sys.argv[1]
names = set(sys.argv[2:])
sh = Sheet(path)
for k in ("label", "global_label"):
    for n in sh.items(k):
        if unq(n[1]) in names:
            sh.delete(n)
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
