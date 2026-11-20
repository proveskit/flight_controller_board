"""Routing-debt scorecard: the same numbers after every routing stage, so complexity is tracked like debt.

KiCad python: routing_debt.py <board.kicad_pcb> [--json out.json] [--nets REGEX]
Per routed net (at least one track): vias, layer changes, routed length against the minimum spanning tree of its
pads (ratsnest), width changes (neck-downs). Board-wide:
  vias, layer changes, routed / ratsnest length, detours (nets over 1.5x their ratsnest), neck-downs,
  cross-subsystem nets (a track crossing the outline of a tile that owns none of the net's pads),
  plane debt: any track on a solid GND layer (SOLID_GND), and each extra filled island of a GND zone there.
Unrouted connections are not debt here; DRC counts them.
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


net = defaultdict(lambda: dict(len=0.0, vias=0, layers=set(), widths=set(), segs=[], gnd_layer_tracks=0))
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


def fragments(segs):
    """Groups of segments joined end to end (each fragment is scored against the pads it joins)."""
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
    grp = defaultdict(list)
    for i, sg in enumerate(segs):
        grp[find(i)].append(sg)
    return list(grp.values())


rows = {}
for n, d in net.items():
    rat = sum(mst(reached(n, fr)) for fr in fragments(d["segs"]))
    mine = {o for _, _, o in pads.get(n, []) if o}
    cross = sorted({tn for tn, box in tbox.items() if tn not in mine for s in d["segs"] if crosses(s, box)})
    rows[n] = dict(len=round(d["len"], 2), ratsnest=round(rat, 2), ratio=round(d["len"] / rat, 2) if rat > 0 else None,
                   vias=d["vias"], layer_changes=max(0, len(d["layers"]) - 1), neckdowns=max(0, len(d["widths"]) - 1),
                   crosses=cross, gnd_layer_tracks=d["gnd_layer_tracks"])

islands = 0
for z in b.Zones():
    if z.GetLayerName() in SOLID_GND and z.GetNetname() == "GND" and z.IsFilled():
        islands += max(0, z.GetFilledPolysList(z.GetLayer()).OutlineCount() - 1)

tot_len = sum(r["len"] for r in rows.values())
tot_rat = sum(r["ratsnest"] for r in rows.values() if r["len"] > 0)
card = dict(nets=len(rows), vias=sum(r["vias"] for r in rows.values()),
            layer_changes=sum(r["layer_changes"] for r in rows.values()),
            length_mm=round(tot_len, 1), ratsnest_mm=round(tot_rat, 1), length_ratio=round(tot_len / tot_rat, 3) if tot_rat else None,
            detours=sorted(n for n, r in rows.items() if r["ratio"] and r["ratio"] > DETOUR and r["len"] > 2.0),
            neckdowns=sum(r["neckdowns"] for r in rows.values()),
            cross_subsystem=sorted(n for n, r in rows.items() if r["crosses"]),
            plane_debt=dict(tracks_on_solid_gnd=sum(r["gnd_layer_tracks"] for r in rows.values()), gnd_islands=islands))
print(f"routing debt: {card['nets']} nets routed, {card['vias']} vias, {card['layer_changes']} layer changes, "
      f"length {card['length_mm']} / ratsnest {card['ratsnest_mm']} mm = {card['length_ratio']}, "
      f"{len(card['detours'])} detours > {DETOUR}x, {card['neckdowns']} neck-downs, "
      f"{len(card['cross_subsystem'])} cross-subsystem nets, plane debt {card['plane_debt']}")
if "--json" in sys.argv:
    json.dump(dict(card=card, nets=rows), open(sys.argv[sys.argv.index("--json") + 1], "w"), indent=1)
