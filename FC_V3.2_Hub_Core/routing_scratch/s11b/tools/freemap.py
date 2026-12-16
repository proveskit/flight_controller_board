"""freemap.py <pw tag> <x0,y0,x1,y1> <out.png>: where the planner's static maps leave room: free line cells on F.Cu / L3 / B.Cu and free via cells, with the pads' refs."""
import sys, os, json, numpy as np
R = os.path.expanduser("~/hub-core-evidence/scratch/s11b"); sys.path.insert(0, R + "/wt/FC_V3.2_Hub_Core/tools/planner"); os.environ.setdefault("SWQ_NETS", "x")
ix = lambda x: int(round((x - 99.0) / 0.05)); iy = lambda y: int(round((y - 96.0) / 0.05))
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
tag = sys.argv[1]; x0, y0, x1, y1 = map(float, sys.argv[2].split(",")); z = np.load(R + "/pw/%s/basef/gate.npz" % tag); d = json.load(open(R + "/pw/%s/base0/now.json" % tag))
fig, ax = plt.subplots(1, 4, figsize=(28, 7.6 * (y1 - y0) / (x1 - x0) + 0.6))
for a, (k, name) in zip(ax, [("T0", "F.Cu lines"), ("T1", "L3 lines"), ("T2", "B.Cu lines"), ("V", "vias")]):
    m = z[k][iy(y0):iy(y1) + 1, ix(x0):ix(x1) + 1]
    a.imshow(~m, extent=(x0, x1, y1, y0), cmap="Greens", vmin=0, vmax=1.6, interpolation="nearest"); a.set_title("%s: free %.0f%%" % (name, 100 * (~m).mean()))
    for f in d["fps"]:
        if x0 < f["x"] < x1 and y0 < f["y"] < y1 and f["side"] == "F.Cu": a.text(f["x"], f["y"], f["ref"], fontsize=7, ha="center", color="#a00")
fig.tight_layout(); fig.savefig(sys.argv[3], dpi=70); print("ok")
