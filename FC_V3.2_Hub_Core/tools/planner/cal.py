"""cal.py: the planner's static margins, as stock (the values of grid.py) or at the gates' own reading (F9_CAL=gate; set after reading the gates)."""
import os
# F9_WIDE "net=mm,...": planned nets whose lines are laid wider than 0.2 mm, all at one width (run s9b: PACK- at 0.25 mm, the tap width of the pack stage). The
# search reads static maps made for that width (mkbase.sh: gate_w.npz), keeps its own distance from the other planned nets (occ_wide, a frozen plan only) and stays out of the 0.15 mm
# region inside the MCU's escape area; the copper is stamped, checked (check.py, the virtual board) and written (emit_recipes.py) at its width. Set it for
# every step of the plan, mkbase.sh too, like F9_EXTRA.
WIDE = {x.split("=")[0]: float(x.split("=")[1]) for x in os.environ.get("F9_WIDE", "").split(",") if x}
assert all(0.2 < w < 0.3 for w in WIDE.values()) and len(set(WIDE.values())) <= 1, "F9_WIDE: one width over 0.2 and under 0.3 mm"
import sys as _sys; _sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import buses as _buses      # noqa: E402
NARROW = set(_buses.NARROW_NETS)      # run s10b: the named open nets of the 0.15 mm rule (buses.NARROW_NETS, the .kicad_dru rule)
assert not (NARROW & set(WIDE)), "F9_WIDE names a net of buses.NARROW_NETS"
linew = lambda net: WIDE.get(net, _buses.NARROW_WIDTH if net in NARROW else 0.2)
STOCK = dict(ct=0.2030, cvv=0.2040, clr=0.2030, padx=0.006, mcu_pad=0.1525, mcu_trk=0.1530, web=2 * 0.25 + 0.1999, gndweb=0.25 + 0.05, edge_trk=0.62, edge_via=0.53,
             xtal_l3=0.12, hiz_box=0.58, hiz_trk=0.31)
# F9 replay, the gates' own reading (no looser than any gate; each line names the gate):
GATE = dict(STOCK,
            ct=0.2 - 1e-7, cvv=0.2 - 1e-7, clr=0.2 - 1e-7,      # KiCad DRC, netclass clearance 0.2 mm (0.1 nm under, for the float compare: KiCad's unit is 1 nm, so a gap of 199999 nm is shut; the planner's own lines use 0.1999)
            padx=0.0, padx_round=0.006,             # a rounded pad's outline polygon is drawn inside its true shape: the 0.006 stays there only
            mcu_pad=0.15 - 1e-7, mcu_trk=0.15 - 1e-7,         # .kicad_dru "MCU escape under U18": 0.15 mm between items wholly inside the area
            web=0.2 - 1e-7,
            narrow=0.15 - 1e-7)      # .kicad_dru NARROW_RULE (run s10b): a line of buses.NARROW_NETS to copper that is not a pour, 0.15 mm      # a via's centre to another net's land or through-hole pad: KiCad DRC, 0.2 mm of copper (0.80 mm between two 0.6 mm vias). The stock
                                 # 0.6999 (1.30 mm: both antipads and a 0.2 mm web) kept a slot from forming in a plane; plane_slot_check.py and
                                 # l5_leg_check.py now judge every new via on the virtual board, in the loop (f9joint.py) and in vcheck.sh (run s7z)
STOCK["padx_round"] = STOCK["padx"]; STOCK["narrow"] = STOCK["ct"]
def arcs(p, l):
    """The chords of a pad outline's round corners (or of a round pad): the outline polygon lies up to 0.005 mm inside the true shape there, and
    only there. Edges under 0.3 of the outline's shorter side are chords."""
    from shapely.geometry import MultiLineString
    k = l if l in p["poly"] else next(iter(p["poly"])); out = []
    for o, hs in p["poly"][k]:
        if len(o) < 3: continue
        xs = [q[0] for q in o]; ys = [q[1] for q in o]; lim = 0.3 * min(max(xs) - min(xs), max(ys) - min(ys))
        import math
        for a_, e_ in zip(o, o[1:] + o[:1]):
            if 1e-9 < math.dist(a_, e_) < lim: out.append((tuple(a_), tuple(e_)))
    return MultiLineString(out) if out else None
# dynamic bars of planlib / indkeep / keepsapply
STOCKX = dict(xtal=0.01, padkeep=0.3025, padround=0.0, exits_open_only=False, occv=0.203, occvia=0.203, mcu_occ=False, grandfather=False, gf=(), minrun=6,
              keepspot=0.01, keepway=0.43, ind_all=True, ind_court=0.06, hizvia=0.03, ownkeep=0.26)
GATEX = dict(xtal=0.002,                           # crystal_keepout_check.py KEEP 1.0 / 0.8 mm, land or track edge to the courtyard
             padkeep=0.3 - 1e-7, padround=0.006,        # DRC 0.2 mm to a pad of another planned net
             exits_open_only=True,                  # the 0.5 mm exit lane out of a pad is no gate: held only for pads of nets with an open link (escape_check.py judges the rest)
             occv=0.2 - 1e-7, occvia=0.2 - 1e-7,            # DRC 0.2 mm, via land to a planned line
             mcu_occ=True,                          # .kicad_dru: 0.15 / 0.15 between planned nets inside mcu_escape
             minrun=3,                              # routing_debt.py angle gate, near-ends rule: a piece shorter than half a line + 0.02 mm (0.12) next to a
                                                    # turn fails (build b3 of run s7j: the 0.05 to 0.1 mm pieces of minrun 2). 3 nodes: 0.15 mm straight, 0.21 on a diagonal
             keepspot=0.001, keepway=0.4,       # escape_check.py: via land 0.5 mm from foreign copper, a 0.2 mm line's centre 0.3 mm
             ind_all=False, ind_court=0.25 + 0.1 + 0.002,      # fire_keepout_check.py: FIRE_KEEP_NETS only; keep zone = courtyard + FIRE_COURT_MARGIN 0.25 (copper)
             hizvia=0.002,                         # tile_rule_check.py hiz track_keep 0.3 mm copper to copper
             ownkeep=0.26,                         # routing_debt.py angle gate: a line keeps 0.3 mm (centre to centre, 0.1 mm of air) from its own net's copper, but on a land or at a T
                                                    # (build b3 of run s7j: 62 joints of links laid on top of or a grid step beside their own net's copper)
             # inside a reviewed net's own old copper (it passes every gate there, by measure or by a named entry) these bars are not asked again:
             grandfather=True, gf=("R:indcourt", "R:swnode", "T:gndth", "R:viabar", "R:reserve", "V:u13", "R:keepspot", "R:keepway", "R:hizvia", "padexit"))
MODE = os.environ.get("F9_CAL", "gate"); C = STOCK if MODE == "stock" else GATE
if os.environ.get("F9_GF") == "0": GATEX["grandfather"] = False; GATEX["gf"] = ()
if os.environ.get("F9_MINRUN"): GATEX["minrun"] = STOCKX["minrun"] = int(os.environ["F9_MINRUN"])


def stamp_exact(M, g, grow, val=True):
    """stamp_poly by TRUE distance: a node is shut when it lies closer than grow to the shape. (A buffered polygon rounds its corners with chords,
    up to 0.6 um inside the true round at 0.5 mm: the stock margins of 3 um covered that; a margin of 1 nm does not.)"""
    import numpy as np, shapely
    from grid import win, XS, YS
    if g is None or g.is_empty: return
    if MODE == "stock":
        from grid import stamp_poly
        return stamp_poly(M, g, grow, val)
    for p in (g.geoms if hasattr(g, "geoms") else [g]):
        if p.is_empty or p.geom_type != "Polygon": continue
        x0, y0, x1, y1 = p.bounds; i0, i1, j0, j1 = win(x0 - grow - 0.02, y0 - grow - 0.02, x1 + grow + 0.02, y1 + grow + 0.02)
        if i0 >= i1 or j0 >= j1: continue
        XX, YY = np.meshgrid(XS[i0:i1], YS[j0:j1]); big = p.buffer(grow + 0.01); small = p.buffer(max(grow - 0.01, 0.0)) if grow > 0.01 else p
        mb = shapely.contains_xy(big, XX, YY); ms = shapely.contains_xy(small, XX, YY); ring = mb & ~ms
        m = ms.copy()
        if ring.any():
            shapely.prepare(p); dd = shapely.distance(p, shapely.points(XX[ring], YY[ring])); m[ring] = dd < grow
        if M.dtype == bool: M[j0:j1, i0:i1] |= m
        else: M[j0:j1, i0:i1][m] |= val
if os.environ.get("F9_GFDROP"): GATEX["gf"] = tuple(x for x in GATEX["gf"] if x not in os.environ["F9_GFDROP"].split(","))


def sag(r, h=0.03536):
    """A planned line is tested at its grid nodes only (0.05 mm apart, 0.0707 on a diagonal). Past a ROUND obstacle (a track end, a via, a corner) it comes
    closer between two nodes than at either: by r - sqrt(r2 - h2), 2.1 um at r 0.3. Past a straight side the nearest point is a node, so no margin there.
    This is what most of the stock 3 um was for (grid.py: 'the self-check measures the real gap')."""
    import math
    return 0.0 if MODE == "stock" else r - math.sqrt(max(r * r - h * h, 0.0)) + 1e-5

def stamp_seg_sag(M, a, e, r, val=True):
    """stamp_seg with the sag margin at the two round ends (and all round for a point)."""
    import numpy as np
    from grid import win, XS, YS
    R = r + sag(r); i0, i1, j0, j1 = win(min(a[0], e[0]) - R, min(a[1], e[1]) - R, max(a[0], e[0]) + R, max(a[1], e[1]) + R)
    if i0 >= i1 or j0 >= j1: return
    XX, YY = np.meshgrid(XS[i0:i1], YS[j0:j1]); dx, dy = e[0] - a[0], e[1] - a[1]; L2 = dx * dx + dy * dy
    if L2 == 0: m = np.hypot(XX - a[0], YY - a[1]) < R
    else:
        u0 = ((XX - a[0]) * dx + (YY - a[1]) * dy) / L2; u = np.clip(u0, 0, 1); dist = np.hypot(XX - a[0] - u * dx, YY - a[1] - u * dy)
        m = np.where((u0 <= 0) | (u0 >= 1), dist < R, dist < r)
    if M.dtype == bool: M[j0:j1, i0:i1] |= m
    else: M[j0:j1, i0:i1][m] |= val
