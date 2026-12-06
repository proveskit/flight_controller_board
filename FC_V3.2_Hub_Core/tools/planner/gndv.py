"""gndv.py <tag>: the ground vias a plan's re-laid I2C nets need (recipes_i2c.py: one within 3 mm of each layer change at the end of a B.Cu run
longer than 20 mm, where one fits; stage 6 review A2, m2). Reads runs/<tag>.rep.json and the virtual board vb/<tag>/vb.json (vcheck.sh first), writes
runs/<tag>.gnd.json: the new via sites, and the ends with no place. Ground vias that stand (any GND via within reach) are counted and none is taken off.
vb.py puts the sites on the virtual board and emit_recipes.py into the GND block of recipes_i2c.py, so run vcheck.sh again after this.
A site is on the 0.05 mm grid, 0.9 to 3.0 mm from the end, nearest first, and holds: the static via map of the base (basef/gate.npz: pads, edge,
crystal, radio, fingers, high-impedance tracks); land 0.21 mm from every pad and from other nets' lines and lands on F.Cu / L3 / B.Cu; centre 1.30 mm
from another net's barrel and 0.9 mm from a ground barrel; land 0.5 mm from other nets' pours on the signal layers; centre 1.0 mm from the VBUSP and
RF_VCC pours of L5 (l5_leg_check.py); outside the via bars of viabar.txt and the MCU's escape area; centre 0.81 mm from a kept via spot's core and
0.63 mm from its way (the spots the plan held, and SWQ_KEEPS). Running it twice gives the same file."""
import sys, os, json, math
import numpy as np
from shapely.geometry import Point, LineString, Polygon, box
from shapely.ops import unary_union
from shapely.strtree import STRtree
from rv import poly, pad_geom, seg_geom
from grid import P, X0, Y0, NX, NY
import f9nets, viabar

HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.environ["PLANNER_WORK"]; tag = sys.argv[1]
viabar.hold(WORK + "/base0")      # before anything is read: the sites keep out of leg boxes measured on this copper, or none is found
MIN_RUN, REACH, NEAR, VR, GAP = 20.0, 3.0, 0.9, 0.3, 0.21
SIG = ("F.Cu", "L3_SIG", "B.Cu"); sh = lambda n: n.split("/")[-1]
rep = json.load(open("%s/runs/%s.rep.json" % (WORK, tag))); d = json.load(open("%s/vb/%s/vb.json" % (WORK, tag)))
out = "%s/runs/%s.gnd.json" % (WORK, tag)
mine = {(round(x, 4), round(y, 4)) for x, y in (json.load(open(out))["vias"] if os.path.exists(out) else [])}
vias = [v for v in d["vias"] if not (sh(v["net"]) == "GND" and (round(v["x"], 4), round(v["y"], 4)) in mine)]
S = np.load(WORK + "/basef/gate.npz"); V = S["V"] | S["mcuV"]

foreign = []
for t in d["tracks"]:
    if t["layer"] in SIG and sh(t["net"]) != "GND": foreign.append(seg_geom(t))
for p in d["pads"]:
    for l in SIG:
        g = pad_geom(p, l) if (l in p["layers"] or p["pth"] or p["npth"]) else None
        if g is None and (p["pth"] or p["npth"]): g = poly(next(iter(p["poly"].values())))
        if g is not None and not g.is_empty: foreign.append(g)
for v in vias:
    if sh(v["net"]) != "GND": foreign.append(Point(v["x"], v["y"]).buffer(v["d"] / 2))
tree = STRtree(foreign)
pours = unary_union([poly(z["outline"]) for z in d["zones"] if not z["keepout"] and sh(z["net"]) != "GND" and set(z["layers"]) & set(SIG)])
l5 = unary_union([poly(z["outline"]) for z in d["zones"] if not z["keepout"] and sh(z["net"]) in ("VBUSP", "RF_VCC") and "L5_PWR" in z["layers"]])
mcu = unary_union([poly(z["outline"]) for z in d["zones"] if z["keepout"] and z["name"] == "mcu_escape"])
bars = unary_union([box(*q) for q in viabar.boxes()])
keeps = []
for k in json.load(open(WORK + "/runs/%s.rep.json" % tag)).get("held", []) + (json.load(open(os.environ["SWQ_KEEPS"])) if os.environ.get("SWQ_KEEPS") else []):
    if "box" in k: keeps.append(box(*k["box"]).buffer(VR)); continue
    keeps.append(Polygon(k["core"]).buffer(0.81))
    if k.get("way"): keeps.append(LineString(k["way"]).buffer(0.63))
keeps = unary_union(keeps)
barrels = [(v["x"], v["y"], sh(v["net"]) == "GND") for v in vias]


def fits(x, y):
    j, i = int(round((y - Y0) / P)), int(round((x - X0) / P))
    if not (0 <= j < NY and 0 <= i < NX) or V[j, i]: return False
    c = Point(x, y); land = c.buffer(VR)
    if any(math.hypot(x - bx, y - by) < (0.9 if g else 1.30) for bx, by, g in barrels): return False
    if any(foreign[q].distance(land) < GAP for q in tree.query(land.buffer(GAP))): return False
    return pours.distance(land) >= 0.5 and l5.distance(c) >= 1.0 and not bars.intersects(land) and not mcu.intersects(land) and not keeps.intersects(c)


new, none, stand = [], [], 0
for n in sorted(rep.get("relaid", [])):
    if n not in f9nets.I2C: continue
    e = rep["plan"][n]; vs = {(round(x, 4), round(y, 4)) for x, y in e["vias"]}
    for k, pl in e["tracks"]:
        if k != 2 or sum(math.dist(a, c) for a, c in zip(pl, pl[1:])) < MIN_RUN: continue
        for end in (pl[0], pl[-1]):
            ex, ey = round(end[0], 4), round(end[1], 4)
            if (ex, ey) not in vs: continue      # the run ends on a pad or on standing copper: no layer change of the plan
            if any(g and math.hypot(ex - bx, ey - by) <= REACH for bx, by, g in barrels): stand += 1; continue
            R = int(round(REACH / P)); cand = sorted((math.hypot(a, b) * P, b, a) for a in range(-R, R + 1) for b in range(-R, R + 1) if NEAR <= math.hypot(a, b) * P <= REACH)
            site = next(((round(ex + a * P, 4), round(ey + b * P, 4)) for dist, b, a in cand if fits(round(ex + a * P, 4), round(ey + b * P, 4))), None)
            if site is None: none.append([n, [ex, ey]]); continue
            new.append(list(site)); barrels.append((site[0], site[1], True))
            print("%-14s end (%.2f, %.2f): ground via at (%.2f, %.2f), %.2f mm" % (n, ex, ey, site[0], site[1], math.hypot(site[0] - ex, site[1] - ey)))
json.dump(dict(vias=new, none=none), open(out, "w"))
print("ground vias at the ends of long B.Cu runs of the re-laid nets: %d ends have one standing, %d new, %d ends with no place within %.0f mm %s" % (stand, len(new), len(none), REACH, none))
