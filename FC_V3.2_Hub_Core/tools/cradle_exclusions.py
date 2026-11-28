"""Write the allowed through-hole-over-cradle overlaps as commented DRC exclusions into the board's .kicad_pro.

KiCad python: cradle_exclusions.py <board.kicad_pcb> <drc.json> [VALLEY_REF ...]
<drc.json> is kicad-cli's report of that very board (--severity-all, so excluded violations are listed too).
KiCad's pth/npth_inside_courtyard check takes no custom-rule severity, so the per-item exclusion list is the waiver
mechanism, and this rule is the only owner of that list: route.sh runs it on the final board, after the last copper
change, and the whole drc_exclusions list of the project file beside the board is written from it. An exclusion that
the rule does not make is dropped (and counted on the output line). Only these pairs are excluded, each with its reason:
- U10, U12 thermal-via arrays and the U13 underside GND via-in-pad arrays: plated, tented and flush on the bottom.
- J12 (USB-C) shield pins and pegs: cradle relief pocket at the west edge, about 1 mm deep.
- Parts in VALLEY (pins over the gap between two cells, tiles/valley_relief.txt): cradle wall relief pocket.
Anything else stays an error, and drc_gate.py fails the build for it.
An exclusion is keyed type|x|y|pad uuid|footprint uuid, x and y the pad's place in nm. Every rebuild makes new UUIDs,
so the project file fits one build's board only: the two travel as a pair (exclusion_pairs.py). The report names a
pad by its UUID alone; U12's six thermal vias are copies of one pad and share a UUID (build_board.py), so the report
gives one place for all six. The key of each is therefore made from the board: one for every pad that carries the UUID.
"""
import json
import re
import sys

import pcbnew

TYPES = ("pth_inside_courtyard", "npth_inside_courtyard")
REASON = {"U10": "tented thermal via over the cell cradle, flush, allowed",
          "U12": "tented thermal via over the cell cradle, flush, allowed",
          "U13": "U13 underside GND via-in-pad over the cell cradle: epoxy filled, capped, tented on the bottom, flush, allowed",
          "J12": "USB-C shield pin / peg over the cradle: cradle relief pocket at the west edge"}


def rule(report, places, valley=()):
    """[[key, reason]] of every violation in the report that the rule allows, sorted. places: pad uuid -> [(x nm, y nm)]."""
    reason = dict(REASON, **{r: "%s pins over the valley between two cells: cradle wall relief pocket" % r for r in valley})
    out = {}
    for v in report["violations"]:
        if v["type"] not in TYPES:
            continue
        a, b = v["items"][0], v["items"][1]
        m = re.search(r"of (\S+)$", a["description"])
        if not m or m.group(1) not in reason or not re.match(r"Footprint BT1[1-4]$", b["description"]):
            continue
        for x, y in places[a["uuid"]]:
            out["|".join([v["type"], str(x), str(y), a["uuid"], b["uuid"]])] = reason[m.group(1)]
    return [[k, out[k]] for k in sorted(out)]


def pad_places(board):
    places = {}
    for fp in board.GetFootprints():
        for p in fp.Pads():
            places.setdefault(p.m_Uuid.AsString(), []).append((p.GetPosition().x, p.GetPosition().y))
    return places


if __name__ == "__main__":
    pcb, drc, valley = sys.argv[1], sys.argv[2], sys.argv[3:]
    pro = pcb[:-len("kicad_pcb")] + "kicad_pro"
    with open(drc) as f:
        report = json.load(f)
    with open(pro) as f:
        cfg = json.load(f)
    design = cfg.setdefault("board", {}).setdefault("design_settings", {})
    new = rule(report, pad_places(pcbnew.LoadBoard(pcb)), valley)
    reasons = {r for _, r in new}
    dropped = sum(1 for e in design.get("drc_exclusions", []) if not (isinstance(e, list) and e[1] in reasons))
    design["drc_exclusions"] = new
    with open(pro, "w") as f:
        json.dump(cfg, f, indent=2)
    print("cradle exclusions: %d written by rule (valley parts: %s), %d not made by the rule dropped" % (len(new), " ".join(valley) or "none", dropped))
