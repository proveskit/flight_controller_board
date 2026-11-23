"""Lay the locked reference copper of every tile (tiles.py copper=, drawn in recipes.py) on the board.

KiCad python: route_recipes.py <board.kicad_pcb> [--late]
--late lays the copper a tile names copper_late= and nothing else: buses drawn across the trunks of the pack, output
and feed stages, laid once those stand (route.sh, before the first signal stage). Nothing is removed, and an item
that is on the board already is not laid again.
--late also moves the parts of tiles.LATE_MOVE to their place beside the part they belong to, and turns the ones the
table gives an orientation (a courtyard that then overlaps another part's is a drawing error).
Each item is in the frame of the part its pad names, so it lands wherever the tile placer put and turned that part.
Tracks and vias are locked; zones are named recipe:<tile>. Rerunning replaces them (anything locked or named
recipe:* is removed first). Every polyline is checked to be H, V or 45 degrees, and every track is checked to
start on its pad's copper or on copper of its own net.
"""
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tiles as T  # noqa: E402
from tilelib import rot  # noqa: E402

PCB = sys.argv[1]
b = pcbnew.LoadBoard(PCB)
mm, MM = pcbnew.ToMM, pcbnew.FromMM
LAYER = {"F": pcbnew.F_Cu, "L3": pcbnew.In2_Cu, "B": pcbnew.B_Cu, "L5": pcbnew.In4_Cu}
VIA_D, VIA_DR = 0.6, 0.3
LATE = "--late" in sys.argv
removed_t = [] if LATE else [t for t in b.GetTracks() if t.IsLocked()]      # kept referenced, like the zones below
for t in removed_t:
    b.Remove(t)
AREAS = {t["rule_area"][0]: t["rule_area"][1] for t in T.TILES if t.get("rule_area")}
removed = [] if LATE else [z for z in b.Zones() if z.GetZoneName().startswith("recipe:") or z.GetZoneName() in AREAS]   # kept referenced: see layer_plan.py
for z in removed:
    b.Remove(z)
fps = {f.GetReference(): f for f in b.GetFootprints()}
bad, n_trk, n_via, n_zone = [], 0, 0, 0
have = {(t.GetNetname(), t.GetClass(), t.GetLayer(), t.GetStart().x, t.GetStart().y, t.GetEnd().x, t.GetEnd().y) for t in b.GetTracks() if t.IsLocked()}


def court(f):
    bb = f.GetCourtyard(pcbnew.B_CrtYd if f.IsFlipped() else pcbnew.F_CrtYd).BBox()
    return bb.GetLeft(), bb.GetTop(), bb.GetRight(), bb.GetBottom()


n_moved = 0
for ref in (T.LATE_MOVE if LATE else {}):
    u, at, turn = T.late_pose(ref)
    f, a = fps[ref], fps[u]
    x, y = rot(at[0], at[1], int(round(a.GetOrientationDegrees())) % 360)
    to = pcbnew.VECTOR2I(MM(round(mm(a.GetPosition().x) + x, 4)), MM(round(mm(a.GetPosition().y) + y, 4)))
    deg = f.GetOrientationDegrees() if turn is None else (a.GetOrientationDegrees() + turn) % 360
    if f.GetPosition() != to or abs((f.GetOrientationDegrees() - deg + 180) % 360 - 180) > 1e-6:
        f.SetOrientationDegrees(deg)
        f.SetPosition(to)
        n_moved += 1
    c = court(f)
    for o in b.GetFootprints():
        q = court(o)
        if o is not f and o.GetReference() != ref and o.IsFlipped() == f.IsFlipped() and c[0] < q[2] and q[0] < c[2] and c[1] < q[3] and q[1] < c[3]:
            bad.append(f"{ref} moved to ({mm(to.x):.3f}, {mm(to.y):.3f}) overlaps the courtyard of {o.GetReference()}")


def frame(spec):
    spec, _, other = spec.partition("@")        # "U8.3@R108": net of U8.3, coordinates in R108's frame
    ref, num = spec.split(".")
    pad = next(p for p in fps[ref].Pads() if p.GetNumber() == num)
    f = fps[other or ref]
    ox, oy, deg = mm(f.GetPosition().x), mm(f.GetPosition().y), int(round(f.GetOrientationDegrees())) % 360

    def to_board(q):
        x, y = rot(q[0], q[1], deg)
        return round(ox + x, 4), round(oy + y, 4)
    return pad, to_board


def V(q):
    return pcbnew.VECTOR2I(MM(q[0]), MM(q[1]))


for t in T.TILES:
    for it in t.get("copper_late" if LATE else "copper", ()):
        pad, to_board = frame(it[1])
        net = pad.GetNet()
        if it[0] == "via":
            v = pcbnew.PCB_VIA(b)
            v.SetPosition(V(to_board(it[2])))
            if (net.GetNetname(), "PCB_VIA", v.GetLayer(), v.GetPosition().x, v.GetPosition().y, v.GetPosition().x, v.GetPosition().y) in have:
                continue
            v.SetWidth(MM(it[3] if len(it) > 3 else VIA_D))
            v.SetDrill(MM(it[4] if len(it) > 4 else VIA_DR))
            v.SetNet(net)
            v.SetLocked(True)
            b.Add(v)
            n_via += 1
        elif it[0] == "trk":
            pts = [to_board(q) for q in it[2]]
            layer = LAYER[it[4]] if len(it) > 4 else pcbnew.F_Cu
            for a, e in zip(pts, pts[1:]):
                dx, dy = abs(e[0] - a[0]), abs(e[1] - a[1])
                if min(dx, dy) > 1e-3 and abs(dx - dy) > 1e-3:
                    bad.append(f"{t['name']} {it[1]}: segment {a}-{e} is not H, V or 45 degrees")
                tr = pcbnew.PCB_TRACK(b)
                tr.SetStart(V(a))
                tr.SetEnd(V(e))
                tr.SetWidth(MM(it[3]))
                tr.SetLayer(layer)
                tr.SetNet(net)
                tr.SetLocked(True)
                if (net.GetNetname(), "PCB_TRACK", layer, tr.GetStart().x, tr.GetStart().y, tr.GetEnd().x, tr.GetEnd().y) in have:
                    continue
                b.Add(tr)
                n_trk += 1
        elif it[0] == "zone":
            z = pcbnew.ZONE(b)
            z.SetZoneName(f"recipe:{t['name']}")
            z.SetLayer(LAYER[it[3]] if len(it) > 3 else pcbnew.F_Cu)
            z.SetNet(net)
            # one priority per zone, in drawing order: zones that share a priority and stand side by side are filled
            # in whatever order the filler's threads reach them, and the fills (so the routers' maps) differed run to run
            z.SetAssignedPriority(10 + sum(1 for q in b.Zones() if q.GetZoneName().startswith("recipe:")))
            z.SetLocalClearance(MM(0.2))
            z.SetMinThickness(MM(0.2))
            z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
            z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
            o = z.Outline()
            o.NewOutline()
            for q in it[2]:
                x, y = to_board(q)
                o.Append(MM(x), MM(y))
            b.Add(z)
            n_zone += 1
for name, ref in ({} if LATE else AREAS).items():      # a rule area on the part's courtyard: the scope of a design rule (enclosedByArea)
    bb = fps[ref].GetCourtyard(pcbnew.F_CrtYd).BBox()
    z = pcbnew.ZONE(b)
    z.SetIsRuleArea(True)
    z.SetZoneName(name)
    ls = pcbnew.LSET()
    for layer in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.In3_Cu, pcbnew.In4_Cu, pcbnew.B_Cu):
        ls.AddLayer(layer)
    z.SetLayerSet(ls)
    for f in ("SetDoNotAllowTracks", "SetDoNotAllowVias", "SetDoNotAllowPads", "SetDoNotAllowFootprints", "SetDoNotAllowZoneFills"):
        getattr(z, f)(False)
    o = z.Outline()
    o.NewOutline()
    for x, y in ((bb.GetLeft(), bb.GetTop()), (bb.GetRight(), bb.GetTop()), (bb.GetRight(), bb.GetBottom()), (bb.GetLeft(), bb.GetBottom())):
        o.Append(x, y)
    b.Add(z)
# a scripted track end or via that lands on a pad of another net is a drawing error (KiCad would quietly rename it)
allpads = [(p, p.GetNetname()) for f in b.GetFootprints() for p in f.Pads() if p.GetNumber()]   # paste-only apertures have no number
for t in b.GetTracks():
    if not t.IsLocked():
        continue
    pts = [t.GetPosition()] if t.GetClass() == "PCB_VIA" else [t.GetStart(), t.GetEnd()]
    for q in pts:
        for p, pn in allpads:
            if pn != t.GetNetname() and (t.GetClass() == "PCB_VIA" or p.IsOnLayer(t.GetLayer())) and p.HitTest(q):
                bad.append(f"{t.GetNetname()} copper at ({mm(q.x):.2f}, {mm(q.y):.2f}) lands on {p.GetParentFootprint().GetReference()}.{p.GetNumber()} ({pn})")
pcbnew.ZONE_FILLER(b).Fill([z for z in b.Zones() if not z.GetIsRuleArea()])
b.Save(PCB)
if LATE and T.LATE_MOVE:
    print(f"late moves: {n_moved} of {len(T.LATE_MOVE)} moved now ({', '.join(sorted(T.LATE_MOVE))})")
print(f"reference copper{', late pass' if LATE else ''}: {n_trk} segments, {n_via} vias, {n_zone} zones, all locked; {len(bad)} drawing errors")
for x in bad:
    print("FAIL", x)
sys.exit(1 if bad else 0)
