"""Board-level pictures from a dump_board.py JSON.
python with matplotlib: render_board.py <dump.json> <out.png> [--ratsnest rats.json] [--title T] [--density]
Parts are coloured by subsystem (tiles.py); fixed parts are grey; the cell cradle is hatched; with --ratsnest
the minimum-spanning-tree edges are drawn; with --density the 5 mm channel-density map is drawn instead."""
import json
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

sys.path.insert(0, __file__.rsplit("/", 1)[0])
import tiles as T  # noqa: E402

X0, Y0, S = 100.0, 100.0, 91.0
PALETTE = ["#4e79a7", "#f28e2b", "#e15759", "#76b7b2", "#59a14f", "#edc948", "#b07aa1", "#ff9da7", "#9c755f", "#86bcb6",
           "#d37295", "#a0cbe8", "#8cd17d", "#b6992d", "#499894", "#f1ce63"]


def main():
    args = sys.argv[1:]
    dump, out = args[0], args[1]
    rats = json.load(open(args[args.index("--ratsnest") + 1])) if "--ratsnest" in args else None
    title = args[args.index("--title") + 1] if "--title" in args else ""
    d = json.load(open(dump))
    subs = []
    sub_of = {}
    for t in T.TILES:
        if t["subsystem"] not in subs:
            subs.append(t["subsystem"])
        for r in T.members(t):
            if not (t.get("fixed") and r == t["anchor"]):
                sub_of[r] = t["subsystem"]
        if t.get("fixed"):
            sub_of[t["anchor"]] = t["subsystem"]
    col = {s: PALETTE[i % len(PALETTE)] for i, s in enumerate(subs)}
    fig, ax = plt.subplots(figsize=(11.5, 10))
    ax.add_patch(Rectangle((0, 0), S, S, fc="#fbfaf7", ec="#333", lw=1.2))
    if "--density" in args and rats:
        dens, c = rats["density"], rats["cell_mm"]
        peak = max(max(r) for r in dens)
        for j, row in enumerate(dens):
            for i, v in enumerate(row):
                if v > 0:
                    ax.add_patch(Rectangle((i * c, j * c), c, c, fc=plt.cm.YlOrRd(v / peak), ec="none", alpha=0.85, zorder=1))
                    ax.text(i * c + c / 2, j * c + c / 2, f"{v:.0f}", ha="center", va="center", fontsize=5, color="#222", zorder=5)
    for ref, p in d["parts"].items():
        b = [p["box"][0] - X0, p["box"][1] - Y0, p["box"][2] - X0, p["box"][3] - Y0]
        if p["back"]:
            ax.add_patch(Rectangle((b[0], b[1]), b[2] - b[0], b[3] - b[1], fc="none", ec="#999", lw=0.6, ls=":", hatch="///", alpha=0.25, zorder=0))
            for q in p["pads"]:
                ax.add_patch(Rectangle((q[2] - q[4] - X0, q[3] - q[5] - Y0), 2 * q[4], 2 * q[5], fc="#444", ec="none", zorder=2))
            continue
        fc = col.get(sub_of.get(ref), "#c9c9c9")
        dens_mode = "--density" in args
        ax.add_patch(Rectangle((b[0], b[1]), b[2] - b[0], b[3] - b[1], fc="none" if dens_mode else fc, ec="#555" if dens_mode else "#333",
                               lw=0.4, alpha=0.9, zorder=3))
        big = (b[2] - b[0]) * (b[3] - b[1]) > 12
        if big and not dens_mode:
            ax.text((b[0] + b[2]) / 2, (b[1] + b[3]) / 2, ref, ha="center", va="center", fontsize=6, zorder=6)
    for t in d["tracks"]:
        if not t.get("via"):
            ax.plot([t["a"][0] - X0, t["b"][0] - X0], [t["a"][1] - Y0, t["b"][1] - Y0], color="#c00000" if t["layer"] == "F.Cu" else "#1565c0",
                    lw=max(0.6, t["w"] * 2.2), zorder=7, solid_capstyle="round")
    if rats and "--density" not in args:
        for n, a, b in rats["edge_list"]:
            ax.plot([a[0] - X0, b[0] - X0], [a[1] - Y0, b[1] - Y0], color="#111", lw=0.25, alpha=0.55, zorder=8)
    if "--density" not in args:
        ax.legend(handles=[Rectangle((0, 0), 1, 1, fc=col[s], ec="#333") for s in subs] + [Rectangle((0, 0), 1, 1, fc="#c9c9c9", ec="#333")],
                  labels=subs + ["fixed (edges, module, THT)"], loc="center left", bbox_to_anchor=(1.01, 0.5), fontsize=8, frameon=False)
    ax.set_xlim(-1, S + 1)
    ax.set_ylim(S + 1, -1)
    ax.set_aspect("equal")
    ax.set_title(title, fontsize=10)
    fig.tight_layout()
    fig.savefig(out, dpi=95)


if __name__ == "__main__":
    main()
