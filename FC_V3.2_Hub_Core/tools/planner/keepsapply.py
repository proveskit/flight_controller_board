"""keepsapply.py: the via spots of keepspots.py held on the maps (SWQ_KEEPS = a list from the start, keeps_j2.json or keeps_f1.json by plan.sh; f9joint.py holds more as links press on pads): no planned line within 0.61 mm of a core on any layer
(0.5 mm via land clearance of the escape gate + half a line + margin; 0.53 in the MCU area), no planned via within 0.81; the straight way from the
cluster's copper to its core is kept free of lines on every layer (0.43 mm from its centre line)."""
import os, json
from grid import VR
from planlib import CALX
from shapely.geometry import Polygon, LineString
def apply(pl):
    f = os.environ.get("SWQ_KEEPS")
    if not f or not os.path.exists(f): return
    ks = json.load(open(f)); hold(pl, ks, ("keepspot", "keepway"))
    print("keeps: %d via spots held (%s)" % (len(ks), f), flush=True)


def hold(pl, ks, reason=("held", "held")):
    """Bars the plan's lines and vias from each keep. A keep of a net of the plan itself (own) is a lane: shut to the other nets, open to its own.
    reason: the names the bars of a core and of a way go by on the maps. A spot held while the plan runs is "held": no reviewed net is let
    through it where its old copper stood (cal.GATEX gf lets one through "keepspot" and "keepway", the spots of a list made on the base board)."""
    import numpy as np
    from grid import NX, NY, stamp_poly
    from shapely.geometry import box as _box
    for k in ks:
        if k.get("own"):
            g = Polygon(k["core"]); vr = 0.40 if k.get("mcu") else 0.5; mt = np.zeros((NY, NX), bool); mv = np.zeros((NY, NX), bool)
            stamp_poly(mt, g, vr + 0.1 + CALX["keepspot"]); stamp_poly(mv, g, vr + VR + CALX["keepspot"]); mw = None
            if k.get("way"): w = LineString(k["way"]); mw = np.zeros((NY, NX), bool); stamp_poly(mw, w, CALX["keepway"] + 0.04); stamp_poly(mv, w, VR + 0.33 + 0.04)
            for l in range(3): pl.lanes.append((l, (mt | mw) if (mw is not None and l == k.get("wayk", l)) else mt, {k["net"]})); pl.lane_names.append("keepown")
            pl.lanes.append((None, mv, {k["net"]})); pl.lane_names.append("keepown"); continue
        if "box" in k:      # a named F.Cu pocket: no planned line on F.Cu, no planned via
            pl.cur = "keepbox"; pl.bar(0, _box(*k["box"])); pl.bar(None, _box(*k["box"]), VR); continue
        g = Polygon(k["core"]); vr = 0.40 if k.get("mcu") else 0.5; pl.cur = reason[0]
        for l in range(3): pl.bar(l, g, vr + 0.1 + CALX["keepspot"])
        pl.bar(None, g, vr + VR + CALX["keepspot"])
        if k.get("way"):
            w = LineString(k["way"]); pl.cur = reason[1]; sl = 0.04 if "wayk" in k else 0.0      # a way of keepspots.py: on the layer it was found on, its nodes up to 0.036 mm off the gate's region
            for l in ([k["wayk"]] if "wayk" in k else range(3)): pl.bar(l, w, CALX["keepway"] + sl)
            pl.bar(None, w, VR + 0.33 + sl)
    pl.cur = "reserve"
