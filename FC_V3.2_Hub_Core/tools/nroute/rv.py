"""Review 2 shared library (plain python + shapely on the JSON from dump.py)."""
import json, math, os, collections
from shapely.geometry import Polygon, LineString, Point, MultiPolygon, box
from shapely.ops import unary_union
from shapely import prepared
HERE = os.path.dirname(os.path.abspath(__file__))
LAYERS = ["F.Cu", "L2_GND", "L3_SIG", "L4_GND", "L5_PWR", "B.Cu"]
LNAME = {"F.Cu": "L1", "L2_GND": "L2", "L3_SIG": "L3", "L4_GND": "L4", "L5_PWR": "L5", "B.Cu": "L6"}
Z = {"F.Cu": 0.0, "L2_GND": 0.2454, "L3_SIG": 0.6606, "L4_GND": 0.8862, "L5_PWR": 1.3014, "B.Cu": 1.527}
T_CU = {"F.Cu": 0.035, "B.Cu": 0.035, "L2_GND": 0.0152, "L3_SIG": 0.0152, "L4_GND": 0.0152, "L5_PWR": 0.0152}
RHO = 1.72e-5      # ohm mm at 20 C
PLATING = 0.018    # via barrel plating, mm (JLC nominal)
BOARD_T = 1.6


def load(name="now.json"):
    p = name if os.path.isabs(name) else os.path.join(HERE, name)
    return json.load(open(p))


def poly(ps):
    out = []
    for o, hs in ps:
        if len(o) >= 3:
            p = Polygon(o, [h for h in hs if len(h) >= 3])
            if not p.is_valid:
                p = p.buffer(0)
            out.append(p)
    return unary_union(out) if out else Polygon()


def seg_geom(t):
    return LineString([(t["x1"], t["y1"]), (t["x2"], t["y2"])]).buffer(t["w"] / 2, quad_segs=8)


def seg_len(t):
    return math.hypot(t["x2"] - t["x1"], t["y2"] - t["y1"])


def via_layers(v):
    a, c = LAYERS.index(v["top"]), LAYERS.index(v["bot"])
    return LAYERS[a:c + 1]


def pad_geom(p, layer):
    if layer not in p["layers"]:
        return None
    k = layer if layer in p["poly"] else next(iter(p["poly"]))
    return poly(p["poly"][k])


class Board:
    def __init__(self, name="now.json"):
        self.d = load(name)
        self.tracks, self.vias, self.pads, self.zones, self.fps = (self.d[k] for k in ("tracks", "vias", "pads", "zones", "fps"))
        self.fp = {f["ref"]: f for f in self.fps}
        self.padix = {(p["ref"], p["pin"]): p for p in self.pads}
        self.bynet = collections.defaultdict(lambda: dict(tracks=[], vias=[], pads=[], zones=[]))
        for t in self.tracks: self.bynet[t["net"]]["tracks"].append(t)
        for v in self.vias: self.bynet[v["net"]]["vias"].append(v)
        for p in self.pads: self.bynet[p["net"]]["pads"].append(p)
        for z in self.zones:
            if not z["keepout"]: self.bynet[z["net"]]["zones"].append(z)

    def pad(self, s):
        r, n = s.split(".")
        return self.padix[(r, n)]

    def fill(self, net, layer):
        g = [poly(z["fill"][layer]) for z in self.zones if not z["keepout"] and z["net"] == net and layer in z["fill"]]
        return unary_union(g) if g else Polygon()

    def net_copper(self, net, layer, zones=True):
        g = [seg_geom(t) for t in self.bynet[net]["tracks"] if t["layer"] == layer]
        g += [Point(v["x"], v["y"]).buffer(v["d"] / 2) for v in self.bynet[net]["vias"] if layer in via_layers(v)]
        g += [pg for pg in (pad_geom(p, layer) for p in self.bynet[net]["pads"]) if pg is not None]
        if zones:
            g.append(self.fill(net, layer))
        return unary_union(g) if g else Polygon()

    def layer_copper(self, layer, exclude=(), zones=True, only=None):
        g = []
        for n in self.bynet:
            if n in exclude or (only is not None and n not in only):
                continue
            g.append(self.net_copper(n, layer, zones))
        return unary_union(g)


def ipc2221(I, w_mm, t_mm, inner):
    """Temperature rise for current I in a track w x t (IPC-2221: I = k dT^0.44 A^0.725, A in mil^2)."""
    A = (w_mm / 0.0254) * (t_mm / 0.0254)
    k = 0.024 if inner else 0.048
    return (I / (k * A ** 0.725)) ** (1 / 0.44)


def ipc2152(I, w_mm, t_mm):
    """IPC-2152 universal chart fit (no plane or board corrections): dT from I = 0.0647 dT^0.4281 A^0.6732 (A mil^2).
    Same curve for inner and outer (2152 finds inner about equal to outer in still air)."""
    A = (w_mm / 0.0254) * (t_mm / 0.0254)
    return (I / (0.0647 * A ** 0.6732)) ** (1 / 0.4281)


def r_track(L, w, t, T=20):
    return RHO * (1 + 0.0039 * (T - 20)) * L / (w * t)


def r_via(drill=0.3, length=BOARD_T, plating=PLATING):
    a = math.pi * ((drill / 2) ** 2 - (drill / 2 - plating) ** 2)
    return RHO * length / a
