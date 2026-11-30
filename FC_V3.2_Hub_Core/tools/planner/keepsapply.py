"""keepsapply.py: the via spots of keepspots.py held on the maps (SWQ_KEEPS = keeps.json): no planned line within 0.61 mm of a core on any layer
(0.5 mm via land clearance of the escape gate + half a line + margin; 0.53 in the MCU area), no planned via within 0.81; the straight way from the
cluster's copper to its core is kept free of lines on every layer (0.43 mm from its centre line)."""
import os, json
from grid import VR
from planlib import CALX
from shapely.geometry import Polygon, LineString
def apply(pl):
    f = os.environ.get("SWQ_KEEPS")
    if not f or not os.path.exists(f): return
    ks = json.load(open(f))
    from shapely.geometry import box as _box
    for k in ks:
        if "box" in k:      # a named F.Cu pocket: no planned line on F.Cu, no planned via
            pl.cur = "keepbox"; pl.bar(0, _box(*k["box"])); pl.bar(None, _box(*k["box"]), VR); continue
        g = Polygon(k["core"]); vr = 0.40 if k.get("mcu") else 0.5; pl.cur = "keepspot"
        for l in range(3): pl.bar(l, g, vr + 0.1 + CALX["keepspot"])
        pl.bar(None, g, vr + VR + CALX["keepspot"])
        if k.get("way"):
            w = LineString(k["way"]); pl.cur = "keepway"
            for l in range(3): pl.bar(l, w, CALX["keepway"])
            pl.bar(None, w, VR + 0.33)
    print("keeps: %d via spots held (%s)" % (len(ks), f), flush=True)
    pl.cur = "reserve"
