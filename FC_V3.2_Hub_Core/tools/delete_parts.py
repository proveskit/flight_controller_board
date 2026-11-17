"""Delete symbols from a sheet together with the wiring that only served them.

A wire cluster (wires joined at endpoints or T-joins) touching a deleted pin is removed with its
labels, power symbols, junctions and no-connects when no surviving real pin is on it.
Otherwise the wire segments that end on a deleted pin are trimmed back until the cluster has no
dangling end. Usage: delete_parts.py sheet.kicad_sch REF [REF...] [--dry]
"""
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from sch import Sheet, at_of, lib_pins, pin_world, unq

path, refs = sys.argv[1], [a for a in sys.argv[2:] if not a.startswith("--")]
dry = "--dry" in sys.argv
sh = Sheet(path)
R = lambda x, y: (round(x, 3), round(y, 3))


def on_seg(p, a, b):
    (x, y), (x1, y1), (x2, y2) = p, a, b
    if abs((x2 - x1) * (y - y1) - (y2 - y1) * (x - x1)) > 1e-6:
        return False
    return min(x1, x2) - 1e-6 <= x <= max(x1, x2) + 1e-6 and min(y1, y2) - 1e-6 <= y <= max(y1, y2) + 1e-6


wires = []
for w in sh.items("wire"):
    a, b = [R(float(p[1]), float(p[2])) for p in w.get("pts").all("xy")]
    wires.append((w, a, b))

pins = {}  # point -> list of (ref, is_power, sym)
for s in sh.symbols():
    ref = s.prop("Reference")
    lib = sh.lib_symbol(unq(s.get("lib_id")[1]))
    unit = int(s.get("unit")[1]) if s.get("unit") else 1
    for num, name, px, py, a, ln, et in lib_pins(lib, unit):
        pins.setdefault(R(*pin_world(s, px, py)), []).append((ref, ref.startswith("#"), s))

marks = {}
for k in ("label", "global_label", "hierarchical_label", "junction", "no_connect"):
    for n in sh.items(k):
        x, y, _ = at_of(n)
        marks.setdefault(R(x, y), []).append(n)


def touches(p, w):
    return p in (w[1], w[2]) or on_seg(p, w[1], w[2])


def cluster(start_pts):
    pts, ws = set(start_pts), set()
    changed = True
    while changed:
        changed = False
        for i, w in enumerate(wires):
            if i in ws:
                continue
            if any(touches(p, w) for p in pts) or any(on_seg(q, *other) for q in (w[1], w[2]) for j, other in [(j, (wires[j][1], wires[j][2])) for j in ws]):
                ws.add(i)
                pts |= {w[1], w[2]}
                changed = True
    return pts, ws


dead = set(refs)
deleted_nodes = []
report = []
for ref in refs:
    s = sh.sym(ref)
    deleted_nodes.append(s)
    lib = sh.lib_symbol(unq(s.get("lib_id")[1]))
    for num, name, px, py, a, ln, et in lib_pins(lib):
        p = R(*pin_world(s, px, py))
        pts, ws = cluster([p])
        live = [r for q in pts for (r, isp, _) in pins.get(q, []) if r not in dead and not isp]
        if not live:
            for i in ws:
                deleted_nodes.append(wires[i][0])
            for q in pts:
                deleted_nodes += marks.get(q, [])
                deleted_nodes += [sy for (r, isp, sy) in pins.get(q, []) if isp]
        else:
            # trim segments hanging off the deleted pin
            tip, trimmed = p, True
            while trimmed:
                trimmed = False
                hits = [i for i in ws if tip in (wires[i][1], wires[i][2])]
                others = [i for i in ws if i not in hits and touches(tip, wires[i])]
                tip_pins = [r for (r, isp, _) in pins.get(tip, []) if r not in dead]
                if len(hits) == 1 and not others and not tip_pins:
                    w = wires[hits[0]]
                    deleted_nodes.append(w[0])
                    ws.discard(hits[0])
                    deleted_nodes += [m for m in marks.get(tip, []) if m.head == "junction"]
                    tip = w[2] if w[1] == tip else w[1]
                    trimmed = True
            report.append(f"{ref}.{num} {name}: kept cluster with {sorted(set(live))}, trimmed to {tip}")

seen = set()
for n in deleted_nodes:
    if id(n) in seen:
        continue
    seen.add(id(n))
    if not dry:
        sh.delete(n)
print("\n".join(report))
print(f"{'would delete' if dry else 'deleted'} {len(seen)} nodes")
if not dry:
    sh.commit()
