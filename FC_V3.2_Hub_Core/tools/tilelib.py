"""Shared helpers for the subsystem tiles: netlist view, rotation in KiCad's convention, footprint geometry.

A tile is one subsystem floor-planned on its own in local coordinates (anchor IC origin at (0, 0), rotation 0).
Part pose = footprint origin (x, y) in mm plus KiCad orientation in degrees. A tile placed on the board with
pose (X, Y, T) puts each part at (X, Y) + rot((x, y), T) with orientation rot + T.
"""
import math
import xml.etree.ElementTree as ET

RAIL_MIN = 10          # a net with this many nodes or more is a rail, not a local net
PLANES = ("GND", "+3V3")  # carried on planes: never counted as a tile exit or a placement pull


def rot(x, y, deg):
    """KiCad orientation: positive degrees turn the footprint counter-clockwise on screen (y down)."""
    d = deg % 360
    if d == 0:
        return x, y
    if d == 90:
        return y, -x
    if d == 180:
        return -x, -y
    if d == 270:
        return -y, x
    c, s = math.cos(math.radians(d)), math.sin(math.radians(d))
    return x * c + y * s, -x * s + y * c


def rot_box(box, deg):
    xs, ys = zip(*(rot(x, y, deg) for x in (box[0], box[2]) for y in (box[1], box[3])))
    return (min(xs), min(ys), max(xs), max(ys))


def short(net):
    return net.split("/")[-1]


class Netlist:
    def __init__(self, path, placed_as=None):
        """placed_as (tiles.PLACED_AS): nets the placement record was made with on other pins. The floor plans and the tile
        placer see such a net as it was then (its old name, its old pins), so a pin change that moves no part leaves
        every part where the record has it; the board and the routers read the netlist as it is."""
        nl = ET.parse(path)
        self.members, self.pinnet, self.pinfn = {}, {}, {}
        for n in nl.iter("net"):
            name = n.get("name")
            self.members[name] = [(d.get("ref"), d.get("pin")) for d in n.iter("node")]
            for d in n.iter("node"):
                self.pinnet[(d.get("ref"), d.get("pin"))] = name
                self.pinfn[(d.get("ref"), d.get("pin"))] = (d.get("pinfunction") or "").upper()
        self.as_placed = {}      # (ref, pin) -> the net the placement record knew on that pad, for the pads it differs on
        for name, (old, off, on) in (placed_as or {}).items():
            if name not in self.members:
                continue      # the schematic does not hold the change (an older sheet): nothing to see otherwise
            assert all(self.pinnet.get(p) == name for p in off) and all(self.is_nc(self.pinnet.get(p)) for p in on), f"PLACED_AS {name}: the netlist does not hold the pins named"
            pins = [p for p in self.members.pop(name) if p not in off] + list(on)
            for p, was in off.items():
                self.members[was] = [p]
                self.pinnet[p] = self.as_placed[p] = was
            for p in on:
                self.members.pop(self.pinnet[p])
            self.members[old] = sorted(pins)
            for p in pins:
                self.pinnet[p] = self.as_placed[p] = old
        self.sheet = {c.get("ref"): c.find("sheetpath").get("names") for c in nl.iter("comp")}
        self.value = {c.get("ref"): c.findtext("value") or "" for c in nl.iter("comp")}

    def is_nc(self, net):
        return not net or net.startswith("unconnected-")

    def is_rail(self, net):
        return len(self.members.get(net, ())) >= RAIL_MIN

    def is_plane(self, net):
        return short(net) in PLANES


def footprint_geom(f):
    """Geometry of a pcbnew footprint at orientation 0, relative to its origin: body box (courtyard united
    with every pad plus 0.2 mm, the placer's convention) and pads (number, net, x, y, half-w, half-h)."""
    import pcbnew
    keep = f.GetOrientationDegrees()
    f.SetOrientationDegrees(0)
    o = f.GetPosition()
    mmv = pcbnew.ToMM
    c = f.GetCourtyard(pcbnew.B_CrtYd if f.IsFlipped() else pcbnew.F_CrtYd)
    bb = c.BBox() if c.OutlineCount() else f.GetBoundingBox(False)
    l, t, r, b = mmv(bb.GetLeft() - o.x), mmv(bb.GetTop() - o.y), mmv(bb.GetRight() - o.x), mmv(bb.GetBottom() - o.y)
    pads = []
    for p in f.Pads():
        pb = p.GetBoundingBox()
        pl, pt, pr, pbm = mmv(pb.GetLeft() - o.x), mmv(pb.GetTop() - o.y), mmv(pb.GetRight() - o.x), mmv(pb.GetBottom() - o.y)
        l, t, r, b = min(l, pl - 0.2), min(t, pt - 0.2), max(r, pr + 0.2), max(b, pbm + 0.2)
        pp = p.GetPosition()
        pads.append(dict(num=p.GetNumber(), net=p.GetNetname(), x=round(mmv(pp.x - o.x), 4), y=round(mmv(pp.y - o.y), 4),
                         hw=round((pr - pl) / 2, 4), hh=round((pbm - pt) / 2, 4),
                         th=p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH)))
    f.SetOrientationDegrees(keep)
    return dict(box=[round(v, 4) for v in (l, t, r, b)], pads=pads)


def posed(geom, x, y, deg):
    """Body box and pads of a part at pose (x, y, deg): (box, [(num, net, px, py, hw, hh)])."""
    bx = rot_box(geom["box"], deg)
    box = (bx[0] + x, bx[1] + y, bx[2] + x, bx[3] + y)
    pads = []
    for p in geom["pads"]:
        px, py = rot(p["x"], p["y"], deg)
        hw, hh = (p["hw"], p["hh"]) if deg % 180 == 0 else (p["hh"], p["hw"])
        pads.append((p["num"], p["net"], px + x, py + y, hw, hh))
    return box, pads


def mst_length(pts):
    """Minimum spanning tree over points: (total length, edges)."""
    n = len(pts)
    if n < 2:
        return 0.0, []
    best = [math.inf] * n
    link = [0] * n
    done = [False] * n
    best[0] = 0.0
    total, edges = 0.0, []
    for _ in range(n):
        i = min((k for k in range(n) if not done[k]), key=best.__getitem__)
        done[i] = True
        if best[i] > 0:
            total += best[i]
            edges.append((pts[link[i]], pts[i]))
        xi, yi = pts[i]
        for k in range(n):
            if not done[k]:
                d = math.hypot(pts[k][0] - xi, pts[k][1] - yi)
                if d < best[k]:
                    best[k], link[k] = d, i
    return total, edges
