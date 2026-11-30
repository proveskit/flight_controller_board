"""Layer plan F zones (JLC06161H-7628; Michael 2026-11-20): GND planes on L2 (In1), L4 (In3) and L6 (B.Cu) over the
whole outline, tongues included (the 0.5 mm copper-to-edge rule pulls them back from the edges and bevels);
L5 (In4) power pours: +3V3 background, with VBUSP, RF_VCC and VSOLAR islands.

KiCad python: layer_plan.py <board.kicad_pcb> [--check]
An island is a rectangle around each cluster of a net's pads and vias (a lone test point gets none: it is reached
by a track). For the nets in JOIN the clusters are then joined into one pour by corridors along their minimum
spanning tree. A corridor is found on a 0.5 mm grid: it may not cross a pour of another island net, and it pays for
every via and pad of the other L5 nets it would bury, so it runs where it strands the least. VSOLAR has no pour: its pads sit at the four faces, 200 mm of spanning tree, and corridors that long would
cut the +3V3 background apart, so it is routed as tracks in the connector stage. Resistors (dividers and pull-ups
that draw microamps) do not earn an island or a corridor either: they reach their rail by a track.
After the fill the pieces of every L5 net are counted: a net is whole when one piece holds all of its vias and
through-hole pads. Idempotent: zones named plan:* are replaced and refilled. --check only counts.
"""
import math
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tiles as T  # noqa: E402

# net, priority over the +3V3 background. RF_VCC goes first: its run from the 5 V buck to the radio is short, and VBUSP,
# which reaches everywhere, then finds its way around it instead of forcing RF_VCC into a ring
ISLANDS = [("RF_VCC", 3), ("VBUSP", 2)]
JOIN = {"VBUSP": 4.0, "RF_VCC": 4.0}                      # corridor width, mm (review round 1: 3 A and 1.2 A on 0.5 oz)
# what a corridor pays per drilled pad or via of another net it would swallow (8 unless named). VBUSP: with the
# magnetometer's box shut, the cheapest way from the battery entry Q38 to the rest led along the charger's row of
# ground vias (minimum cut 2.0 mm, tools/l5_leg_check.py); at 25 it goes north-west between the solar FETs instead
# (2.9 mm at the narrowest, 3.5 mm on the trunk). At 40 and over it takes a longer way round Q40 (2.8 mm).
HOLE = {"VBUSP": 25.0}
LINK, GROW = 6.0, 1.2                                     # pads within LINK mm form one island; island margin, mm
P = sys.argv[1]
CHECK = "--check" in sys.argv
b = pcbnew.LoadBoard(P)
mm, MM = pcbnew.ToMM, pcbnew.FromMM
bb = b.GetBoardEdgesBoundingBox()
X0, Y0, X1, Y1 = mm(bb.GetLeft()), mm(bb.GetTop()), mm(bb.GetRight()), mm(bb.GetBottom())
L5_NETS = ["+3V3"] + [n for n, _ in ISLANDS]
# no leg within T.MAG_KEEP of the magnetometer's body, in plan (stage 5 review 3, M2): the box a corridor stays out of
_mag = [p.GetBoundingBox() for p in b.FindFootprintByReference(T.MAG).Pads()]
MAG_BOX = (min(mm(q.GetLeft()) for q in _mag) - T.MAG_KEEP, min(mm(q.GetTop()) for q in _mag) - T.MAG_KEEP,
           max(mm(q.GetRight()) for q in _mag) + T.MAG_KEEP, max(mm(q.GetBottom()) for q in _mag) + T.MAG_KEEP)


def short(n):
    return n.split("/")[-1]


def zone(name, layer, net, box, prio):
    z = pcbnew.ZONE(b)
    z.SetZoneName(name)
    z.SetLayer(layer)
    z.SetNet(b.FindNet(net))
    z.SetAssignedPriority(prio)
    z.SetLocalClearance(MM(0.25))
    z.SetMinThickness(MM(0.2))
    z.SetThermalReliefGap(MM(0.3))
    z.SetThermalReliefSpokeWidth(MM(0.4))
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    o = z.Outline()
    o.NewOutline()
    for x, y in ((box[0], box[1]), (box[2], box[1]), (box[2], box[3]), (box[0], box[3])):
        o.Append(MM(x), MM(y))
    b.Add(z)
    return z


# access points: where a net can reach L5 (vias, through-hole pads) and where it will want to (SMD pads)
access, smd, lone = {}, {}, set()
for f in b.GetFootprints():
    for p in f.Pads():
        n = short(p.GetNetname())
        if n in L5_NETS:
            q = (mm(p.GetPosition().x), mm(p.GetPosition().y))
            (access if p.GetDrillSize().x > 0 else smd).setdefault(n, []).append(q)
            if f.GetReference().startswith(("TP", "R")):
                lone.add(q)
# a via with tracks on two layers is a routing via that only passes through L5; the others are drops to the pour
ends_at = {}
for t in b.GetTracks():
    if t.GetClass() != "PCB_VIA":
        for q in (t.GetStart(), t.GetEnd()):
            ends_at.setdefault((t.GetNetname(), round(mm(q.x), 2), round(mm(q.y), 2)), set()).add(t.GetLayer())
for t in b.GetTracks():
    if t.GetClass() == "PCB_VIA" and short(t.GetNetname()) in L5_NETS:
        q = (mm(t.GetPosition().x), mm(t.GetPosition().y))
        if len(ends_at.get((t.GetNetname(), round(q[0], 2), round(q[1], 2)), ())) < 2:
            access.setdefault(short(t.GetNetname()), []).append(q)


def inside(q, box, m=0.0):
    return box[0] - m <= q[0] <= box[2] + m and box[1] - m <= q[1] <= box[3] + m


HOLES = [(mm(p.GetPosition().x), mm(p.GetPosition().y), short(p.GetNetname())) for f in b.GetFootprints() for p in f.Pads() if p.GetDrillSize().x > 0] + \
    [(mm(t.GetPosition().x), mm(t.GetPosition().y), short(t.GetNetname())) for t in b.GetTracks() if t.GetClass() == "PCB_VIA"]


def walled(net, q, r):
    """Two pads do not share an island across a row of other nets' drilled pads or vias: the fill between them would be cut."""
    (ax, ay), (cx, cy) = q, r
    L2 = (cx - ax) ** 2 + (cy - ay) ** 2 or 1e-9
    n = 0
    for x, y, hn in HOLES:
        if hn != net:
            t = max(0.0, min(1.0, ((x - ax) * (cx - ax) + (y - ay) * (cy - ay)) / L2))
            n += math.hypot(x - ax - t * (cx - ax), y - ay - t * (cy - ay)) < 0.9
    return n >= 2


CELL = 0.5
NXC, NYC = int((X1 - X0) / CELL) + 1, int((Y1 - Y0) / CELL) + 1
taken = []          # boxes of island nets already poured: a later net's corridor may not cross them


def corridor(net, hw, a, c):
    """Boxes of a corridor of half-width hw from box a to box c: cheapest rectilinear path on the grid."""
    import heapq
    cost = [1.0] * (NXC * NYC)
    r = int((hw + 0.6) / CELL) + 1
    for other in L5_NETS:
        if other == net:
            continue
        for w, pts in ((30.0 if other != "+3V3" else 12.0, access.get(other, ())), (15.0 if other != "+3V3" else 2.0, smd.get(other, ()))):
            for x, y in pts:
                i0, j0 = int((x - X0) / CELL), int((y - Y0) / CELL)
                for i in range(max(0, i0 - r), min(NXC, i0 + r + 1)):
                    for j in range(max(0, j0 - r), min(NYC, j0 + r + 1)):
                        cost[j * NXC + i] += w
    # a drilled pad or via of any other net is a hole in the pour: one is harmless in a corridor, a row of them (a cell
    # holder, a header) cuts it, so every hole the corridor would swallow adds cost and a row becomes a wall
    rh = int((hw + 0.5) / CELL) + 1
    for x, y, hn in HOLES:
        if hn == net:
            continue
        i0, j0 = int((x - X0) / CELL), int((y - Y0) / CELL)
        for i in range(max(0, i0 - rh), min(NXC, i0 + rh + 1)):
            for j in range(max(0, j0 - rh), min(NYC, j0 + rh + 1)):
                cost[j * NXC + i] += HOLE.get(net, 8.0)
    for bx in taken:
        for i in range(max(0, int((bx[0] - hw - 0.5 - X0) / CELL)), min(NXC, int((bx[2] + hw + 0.5 - X0) / CELL) + 2)):
            for j in range(max(0, int((bx[1] - hw - 0.5 - Y0) / CELL)), min(NYC, int((bx[3] + hw + 0.5 - Y0) / CELL) + 2)):
                cost[j * NXC + i] = 1e9

    # the two islands themselves stay open even where they stand inside another pour's margin: a corridor has to be
    # able to leave and enter them
    for bx in (a, c):
        for i in range(max(0, int((bx[0] - X0) / CELL)), min(NXC, int((bx[2] - X0) / CELL) + 1)):
            for j in range(max(0, int((bx[1] - Y0) / CELL)), min(NYC, int((bx[3] - Y0) / CELL) + 1)):
                if cost[j * NXC + i] >= 1e9 and not any(t[0] <= X0 + i * CELL <= t[2] and t[1] <= Y0 + j * CELL <= t[3] for t in taken):
                    cost[j * NXC + i] = 40.0

    # the magnetometer's box is shut to the corridor's whole width, the two islands' own ground included: an island
    # that stands in the box finds no corridor, and the build fails on a pour that is not whole
    for i in range(max(0, int((MAG_BOX[0] - hw - X0) / CELL)), min(NXC, int((MAG_BOX[2] + hw - X0) / CELL) + 2)):
        for j in range(max(0, int((MAG_BOX[1] - hw - Y0) / CELL)), min(NYC, int((MAG_BOX[3] + hw - Y0) / CELL) + 2)):
            cost[j * NXC + i] = 1e9

    def cells(bx):
        return {(i, j) for i in range(int((bx[0] + hw - X0) / CELL) + 1, int((bx[2] - hw - X0) / CELL) + 1)
                for j in range(int((bx[1] + hw - Y0) / CELL) + 1, int((bx[3] - hw - Y0) / CELL) + 1)} or \
            {(int(((bx[0] + bx[2]) / 2 - X0) / CELL), int(((bx[1] + bx[3]) / 2 - Y0) / CELL))}
    goal = cells(c)
    edge_m = int((hw + 0.6) / CELL) + 1
    best, prev, q = {}, {}, []
    for s_ in cells(a):
        best[(s_, 4)] = 0.0
        heapq.heappush(q, (0.0, s_, 4))
    end = None
    while q:
        g, (i, j), d = heapq.heappop(q)
        if g > best.get(((i, j), d), 1e18):
            continue
        if (i, j) in goal:
            end = ((i, j), d)
            break
        for k, (di, dj) in enumerate(((1, 0), (0, 1), (-1, 0), (0, -1))):
            ii, jj = i + di, j + dj
            if not (edge_m <= ii < NXC - edge_m and edge_m <= jj < NYC - edge_m) or cost[jj * NXC + ii] >= 1e9:
                continue
            ng = g + cost[jj * NXC + ii] + (6.0 if d not in (4, k) else 0.0)
            if ng < best.get(((ii, jj), k), 1e18):
                best[((ii, jj), k)] = ng
                prev[((ii, jj), k)] = ((i, j), d)
                heapq.heappush(q, (ng, (ii, jj), k))
    if end is None:
        return []
    path = [end]
    while path[-1] in prev:
        path.append(prev[path[-1]])
    pts = [(X0 + i * CELL, Y0 + j * CELL) for (i, j), _ in path]
    out, k0 = [], 0
    for k in range(1, len(pts) + 1):       # one box per straight run
        if k == len(pts) or (pts[k][0] != pts[k0][0] and pts[k][1] != pts[k0][1]):
            (xa, ya), (xb, yb) = pts[k0], pts[k - 1]
            out.append((min(xa, xb) - hw, min(ya, yb) - hw, max(xa, xb) + hw, max(ya, yb) + hw))
            k0 = k - 1
    return out


if not CHECK:
    # the removed zones stay referenced: when their proxies are collected, KiCad 10's python stops wrapping
    # ZONE.Outline() and every new zone fails
    removed = [z for z in b.Zones() if z.GetZoneName().startswith("plan:")]
    for z in removed:
        b.Remove(z)
    full = (X0, Y0, X1, Y1)
    for layer, nm in ((pcbnew.In1_Cu, "L2"), (pcbnew.In3_Cu, "L4"), (pcbnew.B_Cu, "L6")):
        zone(f"plan:{nm} GND", layer, "GND", full, 0)
    zone("plan:L5 +3V3", pcbnew.In4_Cu, "+3V3", full, 0)
    for net, prio in ISLANDS:
        pts = [q for q in access.get(net, []) + smd.get(net, []) if q not in lone]
        groups = []
        for q in pts:                                       # single-linkage clusters
            near = [g for g in groups if any(math.dist(q, r) < LINK and not walled(net, q, r) for r in g)]
            merged = [q] + [r for g in near for r in g]
            groups = [g for g in groups if g not in near] + [merged]
        groups.sort(key=lambda g: (min(x for x, _ in g), min(y for _, y in g)))
        boxes = [(max(X0, min(x for x, _ in g) - GROW), max(Y0, min(y for _, y in g) - GROW),
                  min(X1, max(x for x, _ in g) + GROW), min(Y1, max(y for _, y in g) + GROW)) for g in groups]
        mine = list(boxes)
        if net in JOIN and len(boxes) > 1:
            hw = JOIN[net] / 2

            def gap(i, j):
                a, c = boxes[i], boxes[j]
                return math.hypot(max(a[0] - c[2], c[0] - a[2], 0), max(a[1] - c[3], c[1] - a[3], 0))
            done, left = {0}, set(range(1, len(boxes)))
            while left:
                i, j = min(((i, j) for i in done for j in left), key=lambda e: gap(*e))
                legs = corridor(net, hw, boxes[i], boxes[j])
                if not legs:
                    print(f"L5 {net}: no corridor from island {i + 1} to island {j + 1}")
                mine += legs
                done.add(j)
                left.discard(j)
        # one zone per connected outline: overlapping zones of one priority are a DRC error
        u = pcbnew.SHAPE_POLY_SET()
        for bx in mine:
            r_ = pcbnew.SHAPE_POLY_SET()
            r_.NewOutline()
            for x, y in ((bx[0], bx[1]), (bx[2], bx[1]), (bx[2], bx[3]), (bx[0], bx[3])):
                r_.Append(MM(x), MM(y))
            u.BooleanAdd(r_)
        u.Simplify()
        for k in range(u.OutlineCount()):
            z = zone(f"plan:L5 {net} {k + 1}", pcbnew.In4_Cu, net, mine[0], prio)
            o = z.Outline()
            o.RemoveAllContours()
            o.AddOutline(u.Outline(k))
            for h in range(u.HoleCount(k)):
                o.AddHole(u.Hole(k, h), 0)
        taken += mine
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.Save(P)

# --- count the pieces of every L5 net: one piece must hold all of the net's vias and through-hole pads ---
bad = 0
for net in L5_NETS:
    u = pcbnew.SHAPE_POLY_SET()
    for z in b.Zones():
        if z.GetLayer() == pcbnew.In4_Cu and short(z.GetNetname()) == net and z.IsFilled():
            u.BooleanAdd(z.GetFilledPolysList(pcbnew.In4_Cu))
    u.Simplify()
    held = {}
    out = []
    for q in access.get(net, []):
        if q in lone:
            continue
        # a through-hole pad sits in its thermal relief: test a ring around it as well as the centre
        probe = [q] + [(q[0] + 1.3 * math.cos(a_), q[1] + 1.3 * math.sin(a_)) for a_ in (0.4, 1.2, 2.0, 2.8, 3.6, 4.4, 5.2, 6.0)]
        k = next((i for i in range(u.OutlineCount()) for x, y in probe if u.Contains(pcbnew.VECTOR2I(MM(x), MM(y)), i)), None)
        if k is None:
            out.append(q)
        else:
            held[k] = held.get(k, 0) + 1
    main = max(held.values()) if held else 0
    stray = sum(held.values()) - main
    bad += stray + len(out)
    print(f"L5 {net}: {u.OutlineCount()} pieces; {len(access.get(net, []))} vias and through-hole pads, {main} in the main piece, "
          f"{stray} in other pieces, {len(out)} outside the pour" + (": " + " ".join(f"({x:.1f},{y:.1f})" for x, y in out[:8]) if out else ""))
    if stray + len(out):
        print(f"FAIL L5 pour {net}: not whole: {stray} vias and through-hole pads in other pieces, {len(out)} outside the pour")
if not CHECK:
    print(f"layer plan F zones: {sum(1 for z in b.Zones() if z.GetZoneName().startswith('plan:'))} (GND L2/L4/L6, L5 power)")
sys.exit(1 if bad else 0)     # a split pour fails the rebuild as well as the check
