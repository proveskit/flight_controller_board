"""Render each tile (tiles/<name>.json) beside the manufacturer layout page it was checked against.

python with matplotlib + PIL: render_tiles.py <tiles_dir> <datasheets_dir> <out_dir> [tile ...]
Left: the tile in local coordinates (parts, pads, the pull of every rule step, exit nets on their edge).
Right: the datasheet layout page(s) named in datasheets/rules.json, or a note when none could be fetched.
"""
import glob
import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402
from PIL import Image  # noqa: E402

NET_COL = {"GND": "#7a7a7a", "+3V3": "#d08a00"}
PAD, BODY, TXT = "#b5433a", "#f4efe6", "#222222"


def short(n):
    return n.split("/")[-1]


def draw_tile(ax, t, labels=True):
    x0, y0, x1, y1 = t["bbox"]
    for ref, p in t["parts"].items():
        b = p["box"]
        ax.add_patch(Rectangle((b[0], b[1]), b[2] - b[0], b[3] - b[1], fc=BODY, ec="#8a6fb0" if ref != t["anchor"] else "#2b5fa8",
                               lw=1.2 if ref == t["anchor"] else 0.7, zorder=1))
        for n, net, px, py, hw, hh in p["pads"]:
            ax.add_patch(Rectangle((px - hw, py - hh), 2 * hw, 2 * hh, fc=NET_COL.get(short(net), PAD), ec="none", zorder=2))
        if labels:
            small = min(b[2] - b[0], b[3] - b[1]) < 1.6
            ax.text((b[0] + b[2]) / 2, (b[1] + b[3]) / 2, ref, ha="center", va="center", fontsize=5 if small else 7,
                    color=TXT, zorder=4, rotation=90 if (b[3] - b[1]) > 1.6 * (b[2] - b[0]) else 0)
    pad = {(r, q[0]): (q[2], q[3]) for r, p in t["parts"].items() for q in p["pads"]}
    for s in t["rules"]:
        r, n = s["target"].split(".")
        if (r, n) not in pad:
            continue
        tx, ty = pad[(r, n)]
        b = t["parts"][s["ref"]]["box"]
        ax.plot([tx, (b[0] + b[2]) / 2], [ty, (b[1] + b[3]) / 2], color="#1f8a4c", lw=0.6, alpha=0.7, zorder=3)
    for e in t["exits"]:
        cx, cy = e["at"]
        ex, ey = {"W": (x0 - 1.2, cy), "E": (x1 + 1.2, cy), "N": (cx, y0 - 1.2), "S": (cx, y1 + 1.2)}[e["edge"]]
        ax.annotate("", xy=(ex, ey), xytext=(cx, cy), arrowprops=dict(arrowstyle="->", color="#c2571a", lw=0.5, alpha=0.6), zorder=3)
    ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fc="none", ec="#2b5fa8", lw=0.8, ls="--", zorder=0))
    ax.set_xlim(x0 - 2, x1 + 2)
    ax.set_ylim(y1 + 2, y0 - 2)
    ax.set_aspect("equal")
    ax.tick_params(labelsize=6)


def main():
    tdir, ddir, out = sys.argv[1:4]
    only = set(sys.argv[4:])
    os.makedirs(out, exist_ok=True)
    rules = json.load(open(os.path.join(ddir, "rules.json"))) if os.path.exists(os.path.join(ddir, "rules.json")) else {}
    for fn in sorted(glob.glob(os.path.join(tdir, "*.json"))):
        t = json.load(open(fn))
        if "parts" not in t or "bbox" not in t or (only and t["name"] not in only):
            continue
        imgs = []
        for key, _ in t["source"]:
            for im in rules.get(key, {}).get("layout_images", [])[:1]:
                p = os.path.join(ddir, im)
                if os.path.exists(p):
                    imgs.append((key, Image.open(p)))
        imgs = imgs[:2]
        fig, axes = plt.subplots(1, 1 + max(1, len(imgs)), figsize=(6 + 5.2 * max(1, len(imgs)), 6.4),
                                 gridspec_kw=dict(width_ratios=[1.15] + [1] * max(1, len(imgs))))
        draw_tile(axes[0], t)
        n_ok = sum(1 for s in t["rules"] if s["mm"] is not None and s["mm"] < 3)
        axes[0].set_title(f"{t['name']} ({t['subsystem']}): {len(t['parts'])} parts, {t['size'][0]} x {t['size'][1]} mm, "
                          f"{len(t['exits'])} exit nets, {n_ok}/{len(t['rules'])} steps under 3 mm", fontsize=8)
        if imgs:
            for ax, (key, im) in zip(axes[1:], imgs):
                ax.imshow(im)
                ax.axis("off")
                ax.set_title(next(c for k, c in t["source"] if k == key), fontsize=7)
        else:
            axes[1].axis("off")
            axes[1].text(0.5, 0.5, "\n".join(c for _, c in t["source"]) + "\n\nno layout figure available;\nrules applied from the text",
                         ha="center", va="center", fontsize=9, wrap=True)
        fig.tight_layout()
        fig.savefig(os.path.join(out, f"tile-{t['name']}.png"), dpi=110)
        plt.close(fig)


if __name__ == "__main__":
    main()
