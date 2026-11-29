"""Fail the build when a FIRE line runs through an inductor's courtyard or beside switch-node copper.

python with shapely: fire_keepout_check.py <board.json from escape_dump.py> [the stages the board holds, one argument]
The burn-wire lines and the ARM current-limit line (buses.FIRE_KEEP_NETS) end on high-impedance inputs; a buck
inductor and its switch node are the board's strongest field sources (review C2, C2-3; ruling of the project's
coordinator session, 2026-11-29 00:42Z). Per net, on every copper layer:
  courtyard    no track on the inductor's side of the board and no via land inside the courtyard of an inductor (a
               footprint whose reference is L and a number): the length inside and the vias are counted per inductor.
               Tracks on the other layers under it lie beyond a ground plane and are not counted;
  switch node  no track or via land within buses.FIRE_SW_GAP of copper of a switch-node net (buses.SW_NOISY's second
               tuple: tracks, vias, pads, pours) on a layer they share: the length inside that distance and the least
               distance are measured per switch-node net.
buses.FIRE_KEEP_NAMED names the runs that break a rule on reviewed copper, each with the bounds it may not pass (length
and vias in the courtyard, length beside the switch node, least distance) and the reason. A run no entry names fails,
a named run worse than a bound fails, and an entry that is not needed fails on a board that holds the entry's stage
(the stages are the second argument; without them, or with "?", every entry is expected). One FAIL line each, exit 1.
"""
import json
import os
import re
import sys

from shapely.geometry import LineString, Point
from shapely.ops import unary_union

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from buses import FIRE_KEEP_NAMED, FIRE_KEEP_NETS, FIRE_SW_GAP, SW_NOISY  # noqa: E402
from escape_check import LAYERS, pad_geom, poly, seg_geom  # noqa: E402

sh = lambda n: n.split("/")[-1]
TOL = 0.005      # mm: a measure this much past its bound is the same run


def via_layers(v):
    return LAYERS[LAYERS.index(v["top"]):LAYERS.index(v["bot"]) + 1]


def measure(d):
    """{(net, "courtyard" or "switch node", inductor or switch-node net): dict(length, vias, gap)} for every run that breaks a rule."""
    courts = {f["ref"]: (f["side"], poly(f["court"])) for f in d["fps"] if re.fullmatch(r"L\d+", f["ref"]) and f["court"]}
    sw = {}      # switch-node net -> {layer: copper}
    for t in d["tracks"]:
        if sh(t["net"]) in SW_NOISY[1]:
            sw.setdefault(sh(t["net"]), {}).setdefault(t["layer"], []).append(seg_geom(t))
    for v in d["vias"]:
        if sh(v["net"]) in SW_NOISY[1]:
            for l in via_layers(v):
                sw.setdefault(sh(v["net"]), {}).setdefault(l, []).append(Point(v["x"], v["y"]).buffer(v["d"] / 2))
    for p in d["pads"]:
        if sh(p["net"]) in SW_NOISY[1]:
            for l in (LAYERS if p["pth"] else p["layers"]):
                sw.setdefault(sh(p["net"]), {}).setdefault(l, []).append(pad_geom(p, l))
    for z in d["zones"]:
        if not z["keepout"] and sh(z["net"]) in SW_NOISY[1]:
            for l, f in z["fill"].items():
                sw.setdefault(sh(z["net"]), {}).setdefault(l, []).append(poly(f))
    sw = {n: {l: unary_union(g) for l, g in by.items()} for n, by in sw.items()}
    out = {}

    def add(net, rule, what, length=0.0, vias=0, gap=None):
        r = out.setdefault((net, rule, what), dict(length=0.0, vias=0, gap=None))
        r["length"] += length
        r["vias"] += vias
        r["gap"] = gap if r["gap"] is None else r["gap"] if gap is None else min(gap, r["gap"])
    for t in d["tracks"]:
        if sh(t["net"]) not in FIRE_KEEP_NETS:
            continue
        g, line = seg_geom(t), LineString([(t["x1"], t["y1"]), (t["x2"], t["y2"])])      # lengths are the centre line's
        for ref, (side, c) in courts.items():
            if t["layer"] == side and g.intersects(c):
                add(sh(t["net"]), "courtyard", ref, length=line.intersection(c).length)
        for n, by in sw.items():
            if t["layer"] in by and g.distance(by[t["layer"]]) < FIRE_SW_GAP:
                add(sh(t["net"]), "switch node", n, length=line.intersection(by[t["layer"]].buffer(FIRE_SW_GAP + t["w"] / 2)).length, gap=g.distance(by[t["layer"]]))
    for v in d["vias"]:
        if sh(v["net"]) not in FIRE_KEEP_NETS:
            continue
        g = Point(v["x"], v["y"]).buffer(v["d"] / 2)
        for ref, (side, c) in courts.items():
            if side in via_layers(v) and g.intersects(c):
                add(sh(v["net"]), "courtyard", ref, vias=1)
        for n, by in sw.items():
            gap = min((g.distance(by[l]) for l in via_layers(v) if l in by), default=FIRE_SW_GAP)
            if gap < FIRE_SW_GAP:
                add(sh(v["net"]), "switch node", n, vias=1, gap=gap)
    return out, len(courts), sorted(sw)


def main():
    d = json.load(open(sys.argv[1]))
    held = sys.argv[2].split() if len(sys.argv) > 2 and "?" not in sys.argv[2] else None
    found, n_l, sw = measure(d)
    fails, used = [], set()
    for k in sorted(found):
        r, w = found[k], FIRE_KEEP_NAMED.get(k)
        gap = "" if r["gap"] is None else ", %.3f mm from it at the least" % r["gap"]
        txt = "%s: %.2f mm of track and %d vias %s%s" % (k[0], r["length"], r["vias"], "inside the courtyard of inductor " + k[2] if k[1] == "courtyard" else
                                                         "within %g mm of %s copper" % (FIRE_SW_GAP, k[2]), gap)
        if w is None:
            fails.append(txt + " (no entry of buses.FIRE_KEEP_NAMED names it)")
            continue
        used.add(k)
        worse = [x for x, bad in (("length over %g mm" % w["length"], r["length"] > w["length"] + TOL), ("more than %d vias" % w["vias"], r["vias"] > w["vias"]),
                                  ("closer than %g mm" % w.get("gap", 0), r["gap"] is not None and r["gap"] < w.get("gap", 0) - TOL)) if bad]
        if worse:
            fails.append(txt + ": worse than its entry's bound (%s)" % ", ".join(worse))
        else:
            print("    named: %s (bounds %g mm, %d vias%s): %s" % (txt, w["length"], w["vias"], ", %g mm" % w["gap"] if "gap" in w else "", w["why"]))
    for k in sorted(FIRE_KEEP_NAMED):
        if k not in used and (held is None or FIRE_KEEP_NAMED[k]["stage"] in held):
            fails.append("the buses.FIRE_KEEP_NAMED entry %s is not needed (the run is gone)" % (k,))
    for x in fails:
        print("FAIL FIRE keep-out", x)
    print("FIRE keep-out check: %d nets, %d inductor courtyards, switch-node nets %s, %d named runs, %d failures"
          % (len(FIRE_KEEP_NETS), n_l, " ".join(sw) or "none", len(used), len(fails)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
