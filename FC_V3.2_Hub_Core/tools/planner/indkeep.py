"""indkeep.py: no planned line in an inductor's courtyard on any layer, none within 1 mm of switch-node copper on its layer; no via land in either
(coordinator rulings 2026-11-29 00:42Z, 01:17Z, 02:33Z, taken at their strictest: no plane is assumed solid)."""
import re, shapely.geometry as sg
from rv import poly, pad_geom, seg_geom
from grid import RL, VR
from planlib import CALX
SWN = ("SW1", "SW2", "3v3SW", "5vSW")
def apply(pl):
    n = 0
    for f in pl.b.fps:
        if re.fullmatch(r"L\d+", f["ref"]):
            g = poly(f["court"]); n += 1; pl.cur = "indcourt"
            for k in range(3): pl.bar(k, g, CALX["ind_court"])
            pl.bar(None, g, VR + CALX["ind_court"] - (0.0 if CALX["ind_all"] else 0.1))
    for net in pl.b.bynet:
        if net.split("/")[-1] not in SWN: continue
        e = pl.b.bynet[net]
        gs = [(RL.index(t["layer"]), seg_geom(t)) for t in e["tracks"] if t["layer"] in RL] + [(k, pad_geom(p, l)) for p in e["pads"] for k, l in enumerate(RL) if l in p["layers"]]
        gs += [(k, poly(z["fill"][l])) for z in e["zones"] for k, l in enumerate(RL) if l in z["fill"]]
        gs += [(k, sg.Point(v["x"], v["y"]).buffer(v["d"] / 2)) for v in e["vias"] for k in range(3)]
        pl.cur = "swnode"
        for k, g in gs:
            pl.bar(k, g, 1.0 + 0.11); pl.bar(None, g, 1.0 + VR + 0.01)
    print("inductor keep-out: %d inductors barred" % n, flush=True)
    # the watchdog's high-impedance nets: a via land keeps 0.3 mm from their tracks too (tile_rule_check.py; grid.py holds the rule for lines only)
    HIZ = ("WDT_DISABLE", "Net-(U1B-+)", "Net-(U1D--)", "Net-(U1C-+)", "Net-(U1D-+)", "Net-(C21-Pad2)", "Net-(C24-Pad2)")
    for t in pl.b.tracks:
        pl.cur = "hizvia"
        if t["net"].split("/")[-1] in HIZ: pl.bar(None, seg_geom(t), 0.3 + VR + CALX["hizvia"])
    pl.cur = "reserve"
