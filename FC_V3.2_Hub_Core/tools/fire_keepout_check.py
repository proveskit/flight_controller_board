"""Fail the build when a FIRE line runs through an inductor's courtyard or beside switch-node copper.

python with shapely: fire_keepout_check.py <board.json from escape_dump.py> [the stages the board holds, one argument]
The burn-wire lines, the switch enables and current-monitor lines, the inhibit lines, the charger's interrupt line and the e-fuse fault line
(buses.FIRE_KEEP_NETS; the last three and INH_EN3 since stage 6 review I, F3) end on high-impedance inputs; a buck
inductor and its switch node are the board's strongest field sources (review C2, C2-3; ruling of the project's
coordinator session, 2026-11-29 00:42Z). Per net, on every copper layer:
  courtyard    no track and no via land inside the courtyard of an inductor (a footprint whose reference is L and a
               number) or within buses.FIRE_COURT_MARGIN of it (the keep zone: the courtyard line is a drawing line
               and no edge of the field, so a run just outside it is measured like one just inside; review F, F1) on
               any layer that has no solid ground plane between it and the inductor's field: the length in the keep
               zone, the vias and the least distance of the run's copper to the courtyard line (0 for a run that
               reaches inside) are counted per inductor and layer. The field's layers are the inductor's own side
               and every layer that holds copper of its switch-node net inside the courtyard; those layers are always
               covered. A run on another layer (the net's tracks on that layer inside the courtyard; a via land the
               same) is beyond a ground plane when, towards each of the field's layers, ONE plane layer
               (buses.FIRE_PLANES) between is solid where the run is (coordinator ruling 2026-11-29 02:33Z: one solid
               continuous plane is enough): the filled GND pours of that layer, as the board holds them (ruling
               01:17Z: measured, never assumed), have no antipad, slot or void over buses.FIRE_PLANE_VOID mm2
               within buses.FIRE_PLANE_MARGIN of the run's copper in the keep zone, inside the courtyard or outside
               it (review E, E1: the voids are not cut off at the courtyard line). Solid is read per run and not over
               the whole courtyard: a hole lets the field through where it is, so a void far from the run leaves the
               plane whole between the run and the inductor, and a void beside the run is a window on the inductor
               wherever else the plane is whole; the margin is the distance the FIRE lines keep from switch-node
               copper. A "plane" line gives the measure for each inductor with a FIRE line in its keep zone: the
               voids of each plane as far as a run there can see (the keep zone and FIRE_PLANE_MARGIN round it),
               their area, what stands in each, and per run the planes between and what is open near it;
  switch node  no track or via land within buses.FIRE_SW_GAP of copper of a switch-node net (buses.SW_NOISY's second
               tuple: tracks, vias, pads, pours) on a layer they share: the length inside that distance and the least
               distance are measured per switch-node net.
buses.FIRE_KEEP_NAMED names the runs that break a rule on reviewed copper, each with the bounds it may not pass (length
and vias in the keep zone, least distance to the courtyard line; length beside the switch node, least distance) and the reason. A run no entry names fails,
a named run worse than a bound fails, and an entry that is not needed fails on a board that holds the entry's stage
(the stages are the second argument; without them, or with "?", every entry is expected). One FAIL line each, exit 1.
"""
import json
import os
import re
import sys

from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from buses import FIRE_COURT_MARGIN, FIRE_KEEP_NAMED, FIRE_KEEP_NETS, FIRE_PLANE_MARGIN, FIRE_PLANE_VOID, FIRE_PLANES, FIRE_SW_GAP, SW_NOISY  # noqa: E402
from escape_check import LAYERS, pad_geom, poly, seg_geom  # noqa: E402

sh = lambda n: n.split("/")[-1]
TOL = 0.005      # mm: a measure this much past its bound is the same run
TOL_COURT = 0.001      # mm: the same for the distance to a courtyard line, which is bounded in micrometres


def via_layers(v):
    return LAYERS[LAYERS.index(v["top"]):LAYERS.index(v["bot"]) + 1]


def plane_voids(d, keep):
    """{plane layer: [(the void, what stands in it)]}: where the filled GND pours of the layer are open as far as a run in the inductor's keep
    zone can see, that is in the keep zone and FIRE_PLANE_MARGIN round it (shield() looks no further). Nothing is cut off at the courtyard line."""
    seen = keep.buffer(FIRE_PLANE_MARGIN)
    out = {}
    for l in FIRE_PLANES:
        fill = unary_union([poly(z["fill"][l]) for z in d["zones"] if not z["keepout"] and sh(z["net"]) == "GND" and l in z["fill"]] or [Polygon()])
        holes = seen.buffer(2.0).difference(fill)      # each void whole, so that an antipad cut by the edge of what is seen still names its via
        out[l] = []
        for g in (list(holes.geoms) if hasattr(holes, "geoms") else [holes]):
            inside = g.intersection(seen)
            if inside.area <= 0:
                continue
            near = g.buffer(0.01)
            who = ["%s via at (%.2f, %.2f)" % (sh(v["net"]), v["x"], v["y"]) for v in d["vias"] if l in via_layers(v) and sh(v["net"]) != "GND" and near.contains(Point(v["x"], v["y"]))]
            who += ["pad %s.%s [%s]" % (p["ref"], p["pin"], sh(p["net"])) for p in d["pads"] if (p["pth"] or p["npth"]) and sh(p["net"]) != "GND" and near.contains(Point(p["x"], p["y"]))]
            c = inside.centroid
            out[l].append((inside, "antipad of " + ", ".join(who) if who else "void at (%.2f, %.2f)" % (c.x, c.y)))
    return out


def field_layers(d, ref, side, court):
    """The layers that hold the inductor's field: its own side and every layer with copper of its switch-node net inside the courtyard."""
    nets = {sh(p["net"]) for p in d["pads"] if p["ref"] == ref} & set(SW_NOISY[1])
    field = {side}
    field |= {t["layer"] for t in d["tracks"] if sh(t["net"]) in nets and seg_geom(t).intersects(court)}
    field |= {l for v in d["vias"] if sh(v["net"]) in nets and Point(v["x"], v["y"]).buffer(v["d"] / 2).intersects(court) for l in via_layers(v)}
    field |= {l for z in d["zones"] if not z["keepout"] and sh(z["net"]) in nets for l, f in z["fill"].items() if poly(f).intersects(court)}
    return sorted(field, key=LAYERS.index)


def shield(ind, layer, copper):
    """(counted, why) for copper of a FIRE net on a layer in the inductor's keep zone: counted unless, towards every layer of the
    field, one plane between is solid within FIRE_PLANE_MARGIN of the copper."""
    if layer in ind["field"]:
        return True, "a layer of the field"
    near = copper.intersection(ind["keep"]).buffer(FIRE_PLANE_MARGIN)
    opened = {l: [(g.intersection(near).area, who) for g, who in vs if g.intersects(near)] for l, vs in ind["voids"].items()}
    solid = {l for l, vs in opened.items() if sum(a for a, _ in vs) <= FIRE_PLANE_VOID}
    txt = lambda ls: "; ".join("%s open by %.4f mm2 within %g mm of the run (%s)" % (l, sum(a for a, _ in opened[l]), FIRE_PLANE_MARGIN, ", ".join(w for _, w in sorted(opened[l], reverse=True))) for l in ls)
    behind = []
    for s in ind["field"]:
        between = [l for l in FIRE_PLANES if min(LAYERS.index(layer), LAYERS.index(s)) < LAYERS.index(l) < max(LAYERS.index(layer), LAYERS.index(s))]
        if not any(l in solid for l in between):
            return True, "no solid plane between it and %s: %s" % (s, txt(between) or "no plane layer between")
        behind += [l for l in between if l in solid and l not in behind]
    return False, "beyond %s, solid within %g mm of the run" % (" and ".join(sorted(behind, key=LAYERS.index)), FIRE_PLANE_MARGIN)


def measure(d):
    """{(net, "courtyard", inductor, layer) or (net, "switch node", switch-node net): dict(length, vias, gap, court)} for every run that breaks a
    rule, and per inductor the plane measure (side, courtyard, keep zone, voids, field layers, the FIRE runs in the keep zone per net and layer:
    length, counted or not, why). court: the least distance of a courtyard run's copper to the courtyard line, 0 when it reaches inside."""
    planes = {}
    for f in d["fps"]:
        if re.fullmatch(r"L\d+", f["ref"]) and f["court"]:
            c = poly(f["court"])
            keep = c.buffer(FIRE_COURT_MARGIN)
            planes[f["ref"]] = dict(side=f["side"], court=c, keep=keep, voids=plane_voids(d, keep), field=field_layers(d, f["ref"], f["side"], c), under={})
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

    def add(net, rule, *what, length=0.0, vias=0, gap=None, court=None):
        r = out.setdefault((net, rule) + what, dict(length=0.0, vias=0, gap=None, court=None))
        r["length"] += length
        r["vias"] += vias
        for k, x in (("gap", gap), ("court", court)):
            r[k] = x if r[k] is None else r[k] if x is None else min(x, r[k])
    for t in d["tracks"]:
        if sh(t["net"]) not in FIRE_KEEP_NETS:
            continue
        g, line = seg_geom(t), LineString([(t["x1"], t["y1"]), (t["x2"], t["y2"])])      # lengths are the centre line's
        for ref, ind in planes.items():
            if g.intersects(ind["keep"]):      # the net's tracks on one layer in one inductor's keep zone are one run: judged whole, below
                u = ind["under"].setdefault((sh(t["net"]), t["layer"]), dict(length=0.0, copper=[]))
                u["length"] += line.intersection(ind["keep"]).length
                u["copper"].append(g)
        for n, by in sw.items():
            if t["layer"] in by and g.distance(by[t["layer"]]) < FIRE_SW_GAP:
                add(sh(t["net"]), "switch node", n, length=line.intersection(by[t["layer"]].buffer(FIRE_SW_GAP + t["w"] / 2)).length, gap=g.distance(by[t["layer"]]))
    for v in d["vias"]:
        if sh(v["net"]) not in FIRE_KEEP_NETS:
            continue
        g = Point(v["x"], v["y"]).buffer(v["d"] / 2)
        for ref, ind in planes.items():
            if g.intersects(ind["keep"]):      # a via counts once, on the layer nearest the inductor where its land is not beyond a solid plane
                order = [l for l in (LAYERS if ind["side"] == LAYERS[0] else LAYERS[::-1]) if l in via_layers(v) and l not in FIRE_PLANES]
                on = [l for l in order if shield(ind, l, g)[0]]
                if on:
                    add(sh(v["net"]), "courtyard", ref, on[0], vias=1, court=g.distance(ind["court"]))
        for n, by in sw.items():
            gap = min((g.distance(by[l]) for l in via_layers(v) if l in by), default=FIRE_SW_GAP)
            if gap < FIRE_SW_GAP:
                add(sh(v["net"]), "switch node", n, vias=1, gap=gap)
    for ref, ind in planes.items():
        for (net, layer), u in ind["under"].items():
            copper = unary_union(u.pop("copper"))
            u["counted"], u["why"] = shield(ind, layer, copper)
            u["court"] = copper.distance(ind["court"])
            if u["counted"]:
                add(net, "courtyard", ref, layer, length=u["length"], court=u["court"])
    return out, planes, sorted(sw)


def main():
    d = json.load(open(sys.argv[1]))
    held = sys.argv[2].split() if len(sys.argv) > 2 and "?" not in sys.argv[2] else None
    found, planes, sw = measure(d)
    where = lambda c: "reaching inside it" if c <= 0 else "%.3f mm outside the courtyard line at the least" % c
    fails, used = [], set()
    for ref in sorted(planes):
        p = planes[ref]
        if not p["under"]:
            continue
        for l in FIRE_PLANES:
            vs = p["voids"][l]
            vs = sorted(((g.area, who) for g, who in vs), reverse=True)
            tot = sum(a for a, _ in vs)
            print("    plane: %s (on %s, courtyard %.2f mm2, seen to %g mm round it) %s: %s" % (ref, p["side"], p["court"].area, FIRE_COURT_MARGIN + FIRE_PLANE_MARGIN, l, "SOLID, 0 voids" if tot <= FIRE_PLANE_VOID and not vs else
                  "%s, %d voids, %.4f mm2 open: %s" % ("solid" if tot <= FIRE_PLANE_VOID else "NOT SOLID", len(vs), tot, "; ".join("%.4f mm2 %s" % v for v in vs))))
        print("    plane: %s field on %s" % (ref, " ".join(p["field"])))
        for (n, l), u in sorted(p["under"].items()):
            print("    plane: under %s, %s %.2f mm on %s, %s: %s" % (ref, n, u["length"], l, where(u["court"]), ("counted, " if u["counted"] else "passes, ") + u["why"]))
    for k in sorted(found):
        r, w = found[k], FIRE_KEEP_NAMED.get(k)
        gap = "" if r["gap"] is None else ", %.3f mm from it at the least" % r["gap"]
        txt = "%s: %.2f mm of track and %d vias %s%s" % (k[0], r["length"], r["vias"], "inside the courtyard of inductor %s on %s or within %g mm of it, %s"
                                                         % (k[2:] + (FIRE_COURT_MARGIN, where(r["court"]))) if k[1] == "courtyard" else "within %g mm of %s copper" % (FIRE_SW_GAP, k[2]), gap)
        if w is None:
            fails.append(txt + " (no entry of buses.FIRE_KEEP_NAMED names it)")
            continue
        used.add(k)
        worse = [x for x, bad in (("length over %g mm" % w["length"], r["length"] > w["length"] + TOL), ("more than %d vias" % w["vias"], r["vias"] > w["vias"]),
                                  ("closer than %g mm" % w.get("gap", 0), r["gap"] is not None and r["gap"] < w.get("gap", 0) - TOL),
                                  ("closer to the courtyard line than %g mm" % w.get("court", 0), r["court"] is not None and r["court"] < w.get("court", 0) - TOL_COURT)) if bad]
        if worse:
            fails.append(txt + ": worse than its entry's bound (%s)" % ", ".join(worse))
        else:
            print("    named: %s (bounds %g mm, %d vias%s%s): %s" % (txt, w["length"], w["vias"], ", %g mm" % w["gap"] if "gap" in w else "",
                                                                   ", %g mm outside the courtyard line" % w["court"] if "court" in w else "", w["why"]))
    for k in sorted(FIRE_KEEP_NAMED):
        if k not in used and (held is None or FIRE_KEEP_NAMED[k]["stage"] in held):
            fails.append("the buses.FIRE_KEEP_NAMED entry %s is not needed (the run is gone, or beyond a solid plane)" % (k,))
    for x in fails:
        print("FAIL FIRE keep-out", x)
    print("FIRE keep-out check: %d nets, %d inductor courtyards and %g mm round each, switch-node nets %s, %d named runs, %d failures"
          % (len(FIRE_KEEP_NETS), len(planes), FIRE_COURT_MARGIN, " ".join(sw) or "none", len(used), len(fails)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
