"""heldcheck.py <vb dir> [keeps.json]: the via spots the plan held (keepspots.py; f9joint.py records them in the plan) on the virtual board, by exact geometry (not the planner's maps): no line
or via of the plan within the escape gate's distances of a held core (a via's land 0.5 mm from foreign copper; 0.4 in the mcu area) on any
layer, none within the gate's track distance (0.3 mm from a line's centre; 0.225 in the mcu area) of a held way on the way's layer. A plan
that takes a held spot fails here whatever else the pad still reaches: a later rip-up cannot quietly use up the room of another net's open pad
(run s7j: four re-plans walled R161.1 and left D20's three nets one via site). One FAIL line per spot taken, exit 1."""
import sys, os, json, math
from shapely.geometry import Polygon, LineString, Point
from shapely.ops import unary_union


IN = math.cos(math.pi / 32)      # the gate grows copper by a polygon of 32 sides a circle: copper nearer than its inradius is inside the gate's reading for certain


def taken(plan, keeps):
    """[(keep, net, what, mm, limit)] for every held core or way a planned net's copper comes too near."""
    cu = {}      # net -> per layer copper of the plan
    for n, e in plan.items():
        if n.startswith("_"): continue
        vs = [Point(x, y).buffer(0.3) for x, y in e["vias"]]
        cu[n] = [unary_union([LineString(pl).buffer(0.1) for k, pl in e["tracks"] if k == l and len(pl) > 1] + vs) for l in range(3)]
    out = []
    for k in keeps:
        if "box" in k: continue
        core = Polygon(k["core"]); vr, tr = (0.4, 0.225) if k.get("mcu") else (0.5, 0.3); way = LineString(k["way"]) if k.get("way") else None
        for n, ls in cu.items():
            if n == k["net"]: continue
            d = min((g.distance(core) for g in ls if not g.is_empty), default=99.0)
            if d < vr * IN - 1e-6: out.append((k, n, "core", d, vr)); continue
            if way is not None:
                d = min((g.distance(way) for l, g in enumerate(ls) if not g.is_empty and l == k.get("wayk", l)), default=99.0)
                if d < tr * IN - 0.04: out.append((k, n, "way", d, tr))      # keepspots.NECK: a way's nodes lie up to 0.036 mm off the gate's region
    return out


if __name__ == "__main__":
    d = sys.argv[1]; kf = sys.argv[2] if len(sys.argv) > 2 else d + "/held.json"      # vb.py: the spots the plan held (rep.json)
    keeps = json.load(open(kf)); bad = taken(json.load(open(d + "/plan.json")), keeps)
    for k, n, what, dist, lim in bad: print("FAIL held spot: %s copper lies %.3f mm from the %s kept for %s [%s] (under %g)" % (n, dist, what, ", ".join(k["pads"][:3]), k["net"], lim))
    print("held via spots on the virtual board: %d held, %d taken" % (sum(1 for k in keeps if "box" not in k), len(bad))); sys.exit(1 if bad else 0)
