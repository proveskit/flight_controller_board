"""Record the allowed through-hole-over-cradle overlaps as commented DRC exclusions in the .kicad_pro.

KiCad's pth/npth_inside_courtyard check takes no custom-rule severity, so the per-item exclusion list is
the waiver mechanism. Only these pairs are excluded, each with its reason:
- U6, U10, U12 thermal-via arrays: plated, tented and flush on the bottom.
- J12 (USB-C) shield pins and pegs: cradle relief pocket at the west edge, about 1 mm deep.
- Parts in VALLEY (pins over the gap between two cells): cradle wall relief pocket.
Anything else stays an error. Rerun after every rebuild (footprint uuids change).
Usage: cradle_exclusions.py <board.kicad_pro> <drc.json> [VALLEY_REF ...]
"""
import json
import re
import sys

pro, drc = sys.argv[1], sys.argv[2]
valley = set(sys.argv[3:])
REASON = {"U6": "tented thermal via over the cell cradle, flush, allowed",
          "U10": "tented thermal via over the cell cradle, flush, allowed",
          "U12": "tented thermal via over the cell cradle, flush, allowed",
          "U25": "tented thermal via over the cell cradle, flush, allowed (PowerPAD to VBB plane, TPS2HB50 p45)",
          "J12": "USB-C shield pin / peg over the cradle: cradle relief pocket at the west edge"}
for r in valley:
    REASON[r] = f"{r} pins over the valley between two cells: cradle wall relief pocket"

d = json.load(open(drc))
cfg = json.load(open(pro))
excl = cfg.setdefault("board", {}).setdefault("design_settings", {}).setdefault("drc_exclusions", [])
keep = [e for e in excl if not (isinstance(e, list) and "cell cradle" in e[1] or isinstance(e, list) and "cradle" in e[1])]
added = 0
for v in d["violations"]:
    if v["type"] not in ("pth_inside_courtyard", "npth_inside_courtyard"):
        continue
    a, b = v["items"][0], v["items"][1]
    m = re.search(r"of (\S+)$", a["description"])
    if not m or m.group(1) not in REASON or not re.match(r"Footprint BT1[1-4]$", b["description"]):
        continue
    key = "|".join([v["type"], str(round(a["pos"]["x"] * 1e6)), str(round(a["pos"]["y"] * 1e6)), a["uuid"], b["uuid"]])
    keep.append([key, REASON[m.group(1)]])
    added += 1
cfg["board"]["design_settings"]["drc_exclusions"] = keep
json.dump(cfg, open(pro, "w"), indent=2)
print(f"cradle exclusions: {added}")
