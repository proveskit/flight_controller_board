"""Report what touches each pin endpoint of a symbol. Usage: attach.py sheet.kicad_sch REF"""
import sys; sys.path.insert(0, __file__.rsplit('/', 1)[0])
from sch import *
sh = Sheet(sys.argv[1]); u = sh.sym(sys.argv[2])
lib = sh.lib_symbol(unq(u.get("lib_id")[1]))
pts = {}
for w in sh.items("wire"):
    xy = w.get("pts").all("xy")
    for p in xy: pts.setdefault((round(float(p[1]),3), round(float(p[2]),3)), []).append("wire")
for k in ("label", "global_label", "hierarchical_label", "no_connect", "junction"):
    for n in sh.items(k):
        x, y, _ = at_of(n); pts.setdefault((round(x,3), round(y,3)), []).append(k + ":" + (unq(n[1]) if k.endswith("label") else ""))
for s in sh.symbols():
    if s is u: continue
    l2 = sh.lib_symbol(unq(s.get("lib_id")[1]))
    for num, name, px, py, a, ln, et in lib_pins(l2):
        wx, wy = pin_world(s, px, py); pts.setdefault((round(wx,3), round(wy,3)), []).append("pin:" + s.prop("Reference") + "." + num)
miss = 0
for num, name, px, py, a, ln, et in lib_pins(lib):
    wx, wy = pin_world(u, px, py); t = pts.get((round(wx,3), round(wy,3)), [])
    if not t: miss += 1
    print(num, name, wx, wy, t)
print("unattached", miss)
