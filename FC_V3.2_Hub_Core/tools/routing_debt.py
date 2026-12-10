"""Routing-debt scorecard: the same numbers after every routing stage, so complexity is tracked like debt.

KiCad python: routing_debt.py <board.kicad_pcb> [--json out.json] [--nets REGEX] [--require NET,NET]
Per routed net (at least one track): vias, layer changes, routed length against the minimum spanning tree of its
pads (ratsnest), width changes (neck-downs). Board-wide:
  vias, layer changes, routed / ratsnest length, detours (nets over 1.5x their ratsnest), neck-downs,
  cross-subsystem nets (a track crossing the outline of a tile that owns none of the net's pads),
  plane debt: any track on a solid GND layer (SOLID_GND), and each extra filled island of a GND zone there.
Unrouted connections are not debt here; DRC counts them.
Exits 1 on a segment off the 45-degree multiples, a joint the angle gate fails or a --require net that is not whole,
with one FAIL line each (the angle gate's capped at FAIL_CAP, then the number left out).
"""
import json
import math
import os
import re
import sys
from collections import defaultdict

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tiles as T  # noqa: E402

SOLID_GND = ("In1.Cu", "In3.Cu")     # layer plan F: L2 and L4 are solid GND, never cut
DETOUR = 1.5
FAIL_CAP = 20            # FAIL lines the angle gate prints before it gives the number left out
mm = pcbnew.ToMM

b = pcbnew.LoadBoard(sys.argv[1])
pat = re.compile(sys.argv[sys.argv.index("--nets") + 1]) if "--nets" in sys.argv else None
owner = {r: t["name"] for t in T.TILES for r in T.members(t)}
fps = {f.GetReference(): f for f in b.GetFootprints()}
tbox = defaultdict(lambda: [1e9, 1e9, -1e9, -1e9])
for r, f in fps.items():
    if r in owner and not f.IsFlipped():
        bb = f.GetBoundingBox(False)
        t = tbox[owner[r]]
        t[0], t[1] = min(t[0], mm(bb.GetLeft())), min(t[1], mm(bb.GetTop()))
        t[2], t[3] = max(t[2], mm(bb.GetRight())), max(t[3], mm(bb.GetBottom()))

pads = defaultdict(list)          # net -> [(x, y, owner tile)]
for r, f in fps.items():
    for p in f.Pads():
        if p.GetNetname():
            pads[p.GetNetname()].append((mm(p.GetPosition().x), mm(p.GetPosition().y), owner.get(r)))


def mst(pts):
    if len(pts) < 2:
        return 0.0
    left, tot = set(range(1, len(pts))), 0.0
    best = {i: math.dist(pts[0][:2], pts[i][:2]) for i in left}
    while left:
        i = min(left, key=best.get)
        tot += best[i]
        left.remove(i)
        for j in left:
            best[j] = min(best[j], math.dist(pts[i][:2], pts[j][:2]))
    return tot


def crosses(seg, box):
    (x1, y1), (x2, y2) = seg
    for k in range(11):
        x, y = x1 + (x2 - x1) * k / 10, y1 + (y2 - y1) * k / 10
        if box[0] < x < box[2] and box[1] < y < box[3]:
            return True
    return False


net = defaultdict(lambda: dict(len=0.0, vias=0, layers=set(), widths=set(), segs=[], on=[], gnd_layer_tracks=0))
for t in b.GetTracks():
    n = t.GetNetname()
    if not n or (pat and not pat.search(n)):
        continue
    d = net[n]
    if t.GetClass() == "PCB_VIA":
        d["vias"] += 1
        continue
    a, e = (mm(t.GetStart().x), mm(t.GetStart().y)), (mm(t.GetEnd().x), mm(t.GetEnd().y))
    d["len"] += math.dist(a, e)
    d["layers"].add(t.GetLayerName())
    d["widths"].add(round(mm(t.GetWidth()), 3))
    d["segs"].append((a, e))
    d["on"].append(t.GetLayer())
    if t.GetLayerName() in SOLID_GND and n != "GND":
        d["gnd_layer_tracks"] += 1

# ratsnest of the pads this net's tracks actually reach, so a partly routed net is scored on what is laid
padobj = defaultdict(list)
for f in fps.values():
    for p in f.Pads():
        if p.GetNetname():
            padobj[p.GetNetname()].append(p)


def reached(n, segs):
    out = []
    for p in padobj.get(n, []):
        if any(p.HitTest(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))) for s in segs for x, y in s):
            out.append((mm(p.GetPosition().x), mm(p.GetPosition().y), None))
    return out


def fragments(segs, on):
    """Groups of segments joined end to end, or by an end that lies on the run of another segment of its layer (a T
    joint: the face rail F0_PWR left its trunk that way, was scored as two fragments, and its 22.9 mm ratsnest read
    4.4 mm). Each fragment is scored against the pads it joins."""
    par = list(range(len(segs)))

    def find(i):
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i
    ends = defaultdict(list)
    for i, (a, e) in enumerate(segs):
        for q in (a, e):
            ends[(round(q[0], 3), round(q[1], 3))].append(i)
    for idx in ends.values():
        for j in idx[1:]:
            par[find(j)] = find(idx[0])
    for i, (a, e) in enumerate(segs):
        L2 = (e[0] - a[0]) ** 2 + (e[1] - a[1]) ** 2
        if L2 < 1e-9:
            continue
        for j, sg in enumerate(segs):
            if j == i or on[j] != on[i] or find(i) == find(j):
                continue
            for q in sg:
                u = ((q[0] - a[0]) * (e[0] - a[0]) + (q[1] - a[1]) * (e[1] - a[1])) / L2
                if 0.0 < u < 1.0 and math.hypot(q[0] - a[0] - u * (e[0] - a[0]), q[1] - a[1] - u * (e[1] - a[1])) < 0.02:
                    par[find(j)] = find(i)
                    break
    grp = defaultdict(list)
    for i, sg in enumerate(segs):
        grp[find(i)].append(sg)
    return list(grp.values())


rows = {}
for n, d in net.items():
    rat, stub = 0.0, 0.0
    for fr in fragments(d["segs"], d["on"]):
        rp = reached(n, fr)
        if len(rp) >= 2:
            rat += mst(rp)
        else:          # a pad-to-via stub (plane drop): its length is reported, not scored as detour
            stub += sum(math.dist(*sg) for sg in fr)
    d["len"] -= stub
    d["stub"] = stub
    mine = {o for _, _, o in pads.get(n, []) if o}
    cross = sorted({tn for tn, box in tbox.items() if tn not in mine for s in d["segs"] if crosses(s, box)})
    rows[n] = dict(stub=round(d["stub"], 2), len=round(d["len"], 2), ratsnest=round(rat, 2), ratio=round(d["len"] / rat, 2) if rat > 0 else None,
                   vias=d["vias"], layer_changes=max(0, len(d["layers"]) - 1), neckdowns=max(0, len(d["widths"]) - 1),
                   crosses=cross, gnd_layer_tracks=d["gnd_layer_tracks"])

islands = 0
for z in b.Zones():
    if z.GetLayerName() in SOLID_GND and z.GetNetname() == "GND" and z.IsFilled():
        islands += max(0, z.GetFilledPolysList(z.GetLayer()).OutlineCount() - 1)

# angle gate: every segment at a multiple of 45 degrees, and no acute angle where two segments of a net meet
bad_angle, acute = [], []
fail_lines = []         # one per segment or joint the gate fails: what, where, net (printed as FAIL lines)
ends = defaultdict(list)
for t in b.GetTracks():
    if t.GetClass() == "PCB_VIA" or not t.GetNetname():
        continue
    a_, e_ = (mm(t.GetStart().x), mm(t.GetStart().y)), (mm(t.GetEnd().x), mm(t.GetEnd().y))
    L = math.dist(a_, e_)
    if L < 1e-4:
        continue
    ang = math.degrees(math.atan2(e_[1] - a_[1], e_[0] - a_[0])) % 45
    if min(ang, 45 - ang) > 0.5 and L > 0.05:
        bad_angle.append(f"{t.GetNetname().split('/')[-1]} {t.GetLayerName()} ({a_[0]:.2f},{a_[1]:.2f})-({e_[0]:.2f},{e_[1]:.2f})")
        fail_lines.append(f"segment off a 45-degree multiple at ({a_[0]:.2f}, {a_[1]:.2f}) net {t.GetNetname().split('/')[-1]} on {t.GetLayerName()}")
    for p_, q_ in ((a_, e_), (e_, a_)):
        ends[(t.GetNetname(), t.GetLayerName(), round(p_[0], 3), round(p_[1], 3))].append((q_[0] - p_[0], q_[1] - p_[1]))
via_at = defaultdict(list)
for t in b.GetTracks():
    if t.GetClass() == "PCB_VIA":
        via_at[t.GetNetname()].append((mm(t.GetPosition().x), mm(t.GetPosition().y), mm(t.GetWidth(pcbnew.F_Cu)) / 2))


def on_via(n, x, y):
    """Inside the land of a via of this net (a joint there is covered by the land)."""
    return any(math.hypot(x - vx, y - vy) <= r - 0.1 for vx, vy, r in via_at.get(n, ()))


for k, vs in ends.items():
    if any(p_.HitTest(pcbnew.VECTOR2I(pcbnew.FromMM(k[2]), pcbnew.FromMM(k[3]))) for p_ in padobj.get(k[0], [])):
        continue          # tracks meeting on a pad are separate connections, not a corner
    if on_via(k[0], k[2], k[3]):
        continue          # nor on a via: its round land covers the joint, so there is no inside corner
    for i in range(len(vs)):
        for j in range(i + 1, len(vs)):
            u, v = vs[i], vs[j]
            cosang = (u[0] * v[0] + u[1] * v[1]) / (math.hypot(*u) * math.hypot(*v) + 1e-12)
            # a corner (two segments) must turn 45 degrees at most: its inside angle is 135 or more; at a T or a
            # star joint only acute angles (under 90 degrees) count
            limit = math.cos(math.radians(134.5)) if len(vs) == 2 else math.cos(math.radians(89.5))
            if cosang > limit:
                acute.append(f"{k[0].split('/')[-1]} {k[1]} at ({k[2]:.2f},{k[3]:.2f})")
                fail_lines.append(f"{'corner sharper than 45 degrees' if len(vs) == 2 else 'acute joint'} at ({k[2]:.2f}, {k[3]:.2f}) net {k[0].split('/')[-1]} on {k[1]}")
# a track that ends on the middle of another track of its net: the two sides must both be 90 degrees or more
segs_of = defaultdict(list)
for t in b.GetTracks():
    if t.GetClass() != "PCB_VIA" and t.GetNetname():
        segs_of[(t.GetNetname(), t.GetLayerName())].append(((mm(t.GetStart().x), mm(t.GetStart().y)), (mm(t.GetEnd().x), mm(t.GetEnd().y)), mm(t.GetWidth())))
for (n_, ln), sg in segs_of.items():
    for a_, e_, _ in sg:
        for p_, q_ in ((a_, e_), (e_, a_)):
            if any(pp.HitTest(pcbnew.VECTOR2I(pcbnew.FromMM(p_[0]), pcbnew.FromMM(p_[1]))) for pp in padobj.get(n_, [])) or on_via(n_, *p_):
                continue
            for c_, d_, w_ in sg:
                if (c_, d_) == (a_, e_):
                    continue
                near = min(math.dist(p_, c_), math.dist(p_, d_))
                if near < w_ / 2 + 0.02:
                    # an end inside the round end of the other track is an end-to-end joint; when the two ends do not
                    # coincide the corner table above never sees it, so its angle is checked here (review B10)
                    if 0.005 < near <= 0.15:        # the router's artefact: two ends a grid step apart
                        h0, h1 = (c_, d_) if math.dist(p_, c_) < math.dist(p_, d_) else (d_, c_)
                        v1, v2 = (q_[0] - p_[0], q_[1] - p_[1]), (h1[0] - h0[0], h1[1] - h0[1])
                        if (v1[0] * v2[0] + v1[1] * v2[1]) / (math.hypot(*v1) * math.hypot(*v2) + 1e-12) > math.cos(math.radians(89.5)):
                            acute.append(f"{n_.split('/')[-1]} {ln} acute joint of near ends at ({p_[0]:.2f},{p_[1]:.2f})")
                            fail_lines.append(f"acute joint of near ends at ({p_[0]:.2f}, {p_[1]:.2f}) net {n_.split('/')[-1]} on {ln}")
                    continue
                L = math.dist(c_, d_)
                if L < 1e-4:
                    continue
                u = ((p_[0] - c_[0]) * (d_[0] - c_[0]) + (p_[1] - c_[1]) * (d_[1] - c_[1])) / (L * L)
                off = abs((p_[0] - c_[0]) * (d_[1] - c_[1]) - (p_[1] - c_[1]) * (d_[0] - c_[0])) / L
                if 0 < u < 1 and off < 0.02:
                    v1, v2 = (q_[0] - p_[0], q_[1] - p_[1]), (d_[0] - c_[0], d_[1] - c_[1])
                    cosang = abs(v1[0] * v2[0] + v1[1] * v2[1]) / (math.hypot(*v1) * math.hypot(*v2) + 1e-12)
                    if math.cos(math.radians(89.5)) < cosang < 0.999:      # collinear overlap is not a joint
                        acute.append(f"{n_.split('/')[-1]} {ln} mid-span join at ({p_[0]:.2f},{p_[1]:.2f})")
                        fail_lines.append(f"acute mid-span join at ({p_[0]:.2f}, {p_[1]:.2f}) net {n_.split('/')[-1]} on {ln}")
# an end that meets no other end, pad or via of its net but whose copper touches another track of it is joined only by
# the overlap of the copper: a T on the other's centre line is a joint (the mid-span rule above judges it); anything else
# (the round ends of two lines overlapping, or an end off the other's centre line) has a neck no gate measures (review X,
# X3: PACK- at R136's first place, two 0.25 mm ends 0.112 mm apart, neck 0.224 mm). Touch is read at (other width + own
# width) / 2 from the other's centre line: an end 0.24 mm off a 0.25 mm run joins in KiCad by a 0.10 mm chord (review Y, Y1)
for (n_, ln), sg in segs_of.items():
    for a_, e_, wo_ in sg:
        for p_ in (a_, e_):
            if len(ends.get((n_, ln, round(p_[0], 3), round(p_[1], 3)), ())) != 1 or on_via(n_, *p_) \
                    or any(pp.HitTest(pcbnew.VECTOR2I(pcbnew.FromMM(p_[0]), pcbnew.FromMM(p_[1]))) for pp in padobj.get(n_, [])):
                continue
            inside, on_line = False, False
            for c_, d_, w_ in sg:
                if (c_, d_) == (a_, e_):
                    continue
                L2 = (d_[0] - c_[0]) ** 2 + (d_[1] - c_[1]) ** 2
                u = 0.0 if L2 < 1e-12 else ((p_[0] - c_[0]) * (d_[0] - c_[0]) + (p_[1] - c_[1]) * (d_[1] - c_[1])) / L2
                k = min(1.0, max(0.0, u))
                if math.dist(p_, (c_[0] + k * (d_[0] - c_[0]), c_[1] + k * (d_[1] - c_[1]))) < (w_ + wo_) / 2 - 1e-6:
                    inside = True
                    on_line |= 0 < u < 1 and abs((p_[0] - c_[0]) * (d_[1] - c_[1]) - (p_[1] - c_[1]) * (d_[0] - c_[0])) / math.sqrt(L2) < 0.02
            if inside and not on_line:
                acute.append(f"{n_.split('/')[-1]} {ln} end joined only by overlap at ({p_[0]:.2f},{p_[1]:.2f})")
                fail_lines.append(f"end joined only by overlap at ({p_[0]:.3f}, {p_[1]:.3f}) net {n_.split('/')[-1]} on {ln}")
b.BuildConnectivity()
unrouted = b.GetConnectivity().GetUnconnectedCount(True)     # true count: kicad-cli DRC lists at most 499
tot_len = sum(r["len"] for r in rows.values())
tot_rat = sum(r["ratsnest"] for r in rows.values() if r["len"] > 0)
card = dict(unrouted=unrouted, nets=len(rows), vias=sum(r["vias"] for r in rows.values()),
            layer_changes=sum(r["layer_changes"] for r in rows.values()),
            stub_mm=round(sum(r["stub"] for r in rows.values()), 1), length_mm=round(tot_len, 1), ratsnest_mm=round(tot_rat, 1), length_ratio=round(tot_len / tot_rat, 3) if tot_rat else None,
            detours=sorted(n for n, r in rows.items() if r["ratio"] and r["ratio"] > DETOUR and r["len"] > 2.0),
            neckdowns=sum(r["neckdowns"] for r in rows.values()),
            cross_subsystem=sorted(n for n, r in rows.items() if r["crosses"]),
            plane_debt=dict(tracks_on_solid_gnd=sum(r["gnd_layer_tracks"] for r in rows.values()), gnd_islands=islands),
            off_45=bad_angle, acute=acute)
print(f"routing debt: {card['unrouted']} unrouted, {card['nets']} nets routed, {card['vias']} vias, {card['layer_changes']} layer changes, "
      f"plane stubs {card['stub_mm']} mm, length {card['length_mm']} / ratsnest {card['ratsnest_mm']} mm = {card['length_ratio']}, "
      f"{len(card['detours'])} detours > {DETOUR}x, {card['neckdowns']} neck-downs, "
      f"{len(card['cross_subsystem'])} cross-subsystem nets, plane debt {card['plane_debt']}")
if "--json" in sys.argv:
    json.dump(dict(card=card, nets=rows), open(sys.argv[sys.argv.index("--json") + 1], "w"), indent=1)
# --require NET,NET,...: these nets must be whole (every pad in one piece of copper). route.sh passes the power
# outputs and solar nets before the bulk-signal stage, so Freerouting never runs ahead of them (review round 1).
open_nets = []
if "--require" in sys.argv:
    for want in sys.argv[sys.argv.index("--require") + 1].split(","):
        for n_ in [k for k in padobj if k.split("/")[-1] == want]:
            its = [("pad", p_) for p_ in padobj[n_]]
            its += [("via", t) if t.GetClass() == "PCB_VIA" else ("trk", t) for t in b.GetTracks() if t.GetNetname() == n_]
            its += [("zone", z) for z in b.Zones() if z.GetNetname() == n_ and z.IsFilled()]
            par = list(range(len(its)))

            def find(i):
                while par[i] != i:
                    par[i] = par[par[i]]
                    i = par[i]
                return i

            def pts(kind, o):
                if kind == "trk":
                    return [(o.GetStart(), o.GetLayer()), (o.GetEnd(), o.GetLayer())]
                if kind == "via":
                    return [(o.GetPosition(), None)]
                bb_ = o.GetBoundingBox()
                return [(bb_.GetCenter(), None)]

            def holds(kind, o, q, layer):
                if kind == "pad":
                    return (layer is None or o.IsOnLayer(layer)) and o.HitTest(q)
                if kind == "via":
                    return (o.GetPosition() - q).EuclideanNorm() <= o.GetWidth(pcbnew.F_Cu) // 2
                if kind == "trk":
                    return (layer is None or layer == o.GetLayer()) and o.HitTest(q)
                return (layer is None or layer == o.GetLayer()) and o.GetFilledPolysList(o.GetLayer()).Contains(q)
            for i, (ki, oi) in enumerate(its):
                for j, (kj, oj) in enumerate(its):
                    if i < j and (any(holds(kj, oj, q, l) for q, l in pts(ki, oi)) or any(holds(ki, oi, q, l) for q, l in pts(kj, oj))):
                        par[find(i)] = find(j)
            pieces = len({find(i) for i, (k_, _) in enumerate(its) if k_ == "pad"})
            if pieces > 1:
                open_nets.append(f"{want} ({pieces} pieces)")
                groups = {}
                for i, (k_, o_) in enumerate(its):
                    if k_ == "pad":
                        groups.setdefault(find(i), []).append(f"{o_.GetParentFootprint().GetReference()}.{o_.GetNumber()}")
                for g_ in sorted(groups.values(), key=len)[:-1]:
                    print(f"  {want}: apart from the main piece: {' '.join(g_[:12])}")
    print(f"required nets: {len(open_nets)} not whole" + (": " + ", ".join(open_nets) if open_nets else ""))
# every way this script exits 1 prints a line that starts with FAIL (route.sh shows and counts those): the nets that
# are not whole, and the angle gate's segments and joints, FAIL_CAP of them and the number left out
for x in open_nets:
    print(f"FAIL required nets: {x.split(' (')[0]} is not whole ({x.split(' (')[1]}")
total = f"{len(bad_angle)} segments off 45-degree multiples and {len(acute)} acute or right-angle joints"
for x in fail_lines[:FAIL_CAP]:
    print(f"FAIL angle gate: {total}: {x}")
if len(fail_lines) > FAIL_CAP:
    print(f"FAIL angle gate: {total}: {len(fail_lines) - FAIL_CAP} more not listed here ({len(fail_lines)} in all)")
print(f"angle gate: {len(bad_angle)} segments off 45-degree multiples, {len(acute)} acute or right-angle joints")
for x in bad_angle[:20] + acute[:20]:
    print("ANGLE", x)
sys.exit(1 if bad_angle or acute or open_nets else 0)
