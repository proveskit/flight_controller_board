"""view.py <plan.json> <out.png> x0 y0 x1 y1 [board.json]: the plan over the board's copper, one panel per signal layer."""
import sys, json, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection, PatchCollection
from matplotlib.patches import Circle, Polygon as MP
from rv import *
plan = json.load(open(sys.argv[1])); x0, y0, x1, y1 = map(float, sys.argv[3:7])
import os; b = Board(os.path.abspath(sys.argv[7])); RL = ["F.Cu", "L3_SIG", "B.Cu"]; sh = lambda n: n.split("/")[-1]
inw = lambda x, y: x0 - 2 < x < x1 + 2 and y0 - 2 < y < y1 + 2
COL = plt.cm.tab20.colors
fig, axs = plt.subplots(1, 3, figsize=(27, 9 * (y1 - y0) / (x1 - x0) * 1.0 + 0.5))
sc = 72 * 9 / (x1 - x0) * 0.98      # points per mm
for k, ax in enumerate(axs):
    l = RL[k]
    for p in b.pads:
        if l in p["layers"] and inw(p["x"], p["y"]):
            g = pad_geom(p, l)
            for q in (g.geoms if hasattr(g, "geoms") else [g]):
                ax.add_patch(MP(list(q.exterior.coords), fc="#c9a227" if not p["pth"] else "#999", ec="none", alpha=0.6))
            if k == 0 and (x1 - x0) < 30: ax.text(p["x"], p["y"], p["ref"] + "." + p["pin"], fontsize=3, ha="center")
    for z in b.zones:
        if not z["keepout"] and l in z["fill"] and sh(z["net"]) not in ("GND", "+3V3"):
            g = poly(z["fill"][l])
            for q in (g.geoms if hasattr(g, "geoms") else [g]):
                if q.intersects(box(x0, y0, x1, y1)): ax.add_patch(MP(list(q.exterior.coords), fc="#bbb", ec="none", alpha=0.6))
    for t in b.tracks:
        if t["layer"] == l and (inw(t["x1"], t["y1"]) or inw(t["x2"], t["y2"])):
            ax.plot([t["x1"], t["x2"]], [t["y1"], t["y2"]], color="#777" if not any(s in t["net"] for s in ("SCL", "SDA")) else "#3a3", lw=t["w"] * sc, solid_capstyle="round", alpha=0.7)
    for v in b.vias:
        if inw(v["x"], v["y"]): ax.add_patch(Circle((v["x"], v["y"]), v["d"] / 2, fc="#555" if sh(v["net"]) != "GND" else "#99c", ec="none", alpha=0.7))
    for i, (n, e) in enumerate(sorted(plan.items())):
        c = COL[i % 20]
        for kk, pl in e["tracks"]:
            if kk == k: ax.plot([q[0] for q in pl], [q[1] for q in pl], color=c, lw=0.2 * sc, solid_capstyle="round")
        for x, y in e["vias"]:
            if inw(x, y): ax.add_patch(Circle((x, y), 0.3, fc=c, ec="k", lw=0.3))
        if k == 1 and (e["tracks"] or e["vias"]): ax.plot([], [], color=c, label=n)
    ax.set_xlim(x0, x1); ax.set_ylim(y1, y0); ax.set_aspect("equal"); ax.set_title(l); ax.grid(True, lw=0.2)
for q in json.load(open(sys.argv[8])) if len(sys.argv) > 8 else []:      # open legs: [x, y, label]
    for ax in axs: ax.plot(q[0], q[1], "x", color="red", ms=9, mew=2)
    axs[0].text(q[0] + 0.4, q[1], q[2], color="red", fontsize=6)
axs[1].legend(fontsize=6, ncol=4, loc="lower center")
plt.tight_layout(); plt.savefig(sys.argv[2], dpi=110)
