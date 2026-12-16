"""laymap.py <now.json> <x0,y0,x1,y1> <out.png> [plan rep.json]: the copper of a region per layer with every net named on its tracks, pads with ref.pin, vias; a plan's lines in black."""
import sys, json, math, hashlib
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from matplotlib.patches import Polygon as MP, Circle
d = json.load(open(sys.argv[1])); x0, y0, x1, y1 = map(float, sys.argv[2].split(",")); sh = lambda n: n.split("/")[-1]
rep = json.load(open(sys.argv[4])) if len(sys.argv) > 4 else None
col = lambda n: "#" + hashlib.md5(n.encode()).hexdigest()[:6]; inb = lambda x, y, m=1: x0 - m <= x <= x1 + m and y0 - m <= y <= y1 + m
S = 72 * 20 / (x1 - x0)      # points per mm at a 20 inch panel
fig, ax = plt.subplots(1, 3, figsize=(60, 20 * (y1 - y0) / (x1 - x0) + 0.5))
for a, (k, L) in zip(ax, enumerate(["F.Cu", "L3_SIG", "B.Cu"])):
    a.set_xlim(x0, x1); a.set_ylim(y1, y0); a.set_aspect("equal"); a.set_title(L, fontsize=22)
    for z in d["zones"]:
        for poly in z.get("fill", {}).get(L, []):
            if any(inb(*p, 3) for p in poly[0][::8]): a.add_patch(MP(poly[0], closed=True, fc=col(sh(z["net"])), alpha=0.12, ec="none"))
    for t in d["tracks"]:
        if t["layer"] == L and (inb(t["x1"], t["y1"]) or inb(t["x2"], t["y2"])):
            a.plot([t["x1"], t["x2"]], [t["y1"], t["y2"]], color=col(sh(t["net"])), lw=t["w"] * S, solid_capstyle="round", alpha=0.6)
            ln = math.hypot(t["x2"] - t["x1"], t["y2"] - t["y1"])
            if ln > 1.2: a.text((t["x1"] + t["x2"]) / 2, (t["y1"] + t["y2"]) / 2, sh(t["net"]), fontsize=8, ha="center", va="center", rotation=-math.degrees(math.atan2(t["y2"] - t["y1"], t["x2"] - t["x1"])) % 180 - (180 if 90 < -math.degrees(math.atan2(t["y2"] - t["y1"], t["x2"] - t["x1"])) % 180 else 0))
    for p in d["pads"]:
        if inb(p["x"], p["y"]) and (L in p.get("poly", {}) or p["pth"]):
            for poly in p["poly"].get(L, p["poly"].get("F.Cu", [])): a.add_patch(MP(poly[0], closed=True, fc=col(sh(p["net"])) if p["net"] else "#ccc", ec="k", lw=0.5, alpha=0.8))
            if L == "F.Cu" or p["pth"]: a.text(p["x"], p["y"], "%s.%s" % (p["ref"], p["pin"]), fontsize=6, ha="center", va="center")
    for v in d["vias"]:
        if inb(v["x"], v["y"]): a.add_patch(Circle((v["x"], v["y"]), v["d"] / 2, fc=col(sh(v["net"])), ec="k", lw=0.8)); a.text(v["x"], v["y"] - 0.38, sh(v["net"]), fontsize=6, ha="center")
    if rep:
        for n, e in rep["plan"].items():
            for kk, pts in e["tracks"]:
                if kk == k: a.plot([q[0] for q in pts], [q[1] for q in pts], color="k", lw=0.17 * S); a.text(pts[len(pts) // 2][0], pts[len(pts) // 2][1], n, fontsize=9, color="k", weight="bold")
            for v in e["vias"]: a.add_patch(Circle((v[0], v[1]), 0.3, fc="k"))
    a.grid(True, lw=0.3); a.set_xticks([x0 + i for i in range(int(x1 - x0) + 1)]); a.set_yticks([y0 + i for i in range(int(y1 - y0) + 1)])
fig.tight_layout(); fig.savefig(sys.argv[3], dpi=50); print("ok")
